"""
main.py — FastAPI cho RAG Sổ tay sinh viên UTC (Ollama).

Endpoints:
  GET  /health          — trạng thái Ollama + corpus (public)
  POST /api/auth/login  — đăng nhập admin → token
  POST /api/auth/guest  — vào bằng Khách → token guest riêng (guest_id)
  POST /api/ask         — JSON đầy đủ (không stream)
  POST /api/ask/stream  — SSE: event meta → token* → done (hoặc error)
  POST /api/preheat     — [ADMIN] nạp model vào RAM (~60s)
  POST /api/corpus/reload — [ADMIN] nạp lại corpus sau rebuild.py
  POST /api/feedback    — Đánh giá câu trả lời (↑↓ + sao + nhận xét) → D4
  GET  /api/feedback/items — [CÁN BỘ/ADMIN] xem sao + nhận xét sinh viên
  POST /api/feedback/{id}/to-review — [CÁN BỘ/ADMIN] tự đưa feedback vào rà soát
  GET  /api/feedback/stats — [ADMIN] tổng hợp đánh giá, trung bình theo tag
  POST /api/history     — [ĐĂNG NHẬP] lưu 1 tin nhắn vào lịch sử → D1
  GET  /api/history/sessions — danh sách phiên của chính mình
  GET  /api/history/{sid}     — tải lại 1 phiên
  DELETE /api/history/{sid}   — xoá 1 phiên
  POST /api/hangcho     — [ĐĂNG NHẬP] chuyển câu hỏi cho cán bộ → D3
  GET  /api/hangcho     — [CÁN BỘ/ADMIN] xem hàng chờ + số liệu
  POST /api/hangcho/{id}/reply — [CÁN BỘ/ADMIN] trả lời câu hỏi chờ
  GET  /api/notifications     — thông báo của chính mình (đọc/chưa đọc)
  POST /api/notifications/{id}/read — đánh dấu đã đọc
  POST /api/notifications/read-all — đánh dấu tất cả đã đọc
  POST /api/knowledge         — [CÁN BỘ/ADMIN] đề xuất tài liệu → D3
  GET  /api/knowledge         — [CÁN BỘ/ADMIN] danh sách tài liệu/đáp án
  POST /api/knowledge/{id}/review — [ADMIN] duyệt/từ chối → D2 sau reload
  GET  /api/reviews           — [CÁN BỘ/ADMIN] hàng rà soát đáp án (D4)
  POST /api/reviews/{id}/review  — [CÁN BỘ/ADMIN] rà soát chuyên môn
  POST /api/reviews/{id}/decide  — [ADMIN] phê duyệt → đưa ngược vào tri thức
  GET  /api/admin/topics      — [ADMIN] chủ đề / phòng ban (D6)
  POST /api/admin/topics      — [ADMIN] thêm chủ đề
  PUT/DELETE /api/admin/topics/{id} — [ADMIN] sửa / xoá chủ đề
  GET/POST /api/admin/users   — [ADMIN] quản lý người dùng & phân quyền (D5)
  PUT/DELETE /api/admin/users/{username} — [ADMIN] sửa / xoá người dùng
  GET  /api/admin/reports    — [ADMIN/CÁN BỘ] báo cáo tổng hợp (6.0)

  [ADMIN] GET  /api/admin/tags              — danh sách tag (định nghĩa + số chunk)
  [ADMIN] POST /api/admin/tags              — thêm tag mới
  [ADMIN] PUT  /api/admin/tags/{id}         — sửa description / synonyms / examples
  [ADMIN] DELETE /api/admin/tags/{id}       — xoá tag
  [ADMIN] GET  /api/admin/chunks?q=         — danh sách chunk + tag hiện tại
  [ADMIN] PUT  /api/admin/chunks/{id}/tags  — gán tag thủ công (ghi đè rule)
  [ADMIN] DELETE /api/admin/chunks/{id}/tags — khôi phục tag rule

Phân quyền:
  - Khách (và request không token): chat bình thường NHƯNG `params` bị bỏ qua
    (server dùng default). `force_tag` (chọn hashtag khi mơ hồ) vẫn cho khách.
  - Cán bộ (canbo/canbo123): toàn quyền chat như admin về params KHÔNG —
    chỉ xem/trả lời hàng chờ; không chỉnh tham số/tag.
  - Admin: gửi params bình thường + toàn quyền admin.

Chạy:  make dev-api      (hoặc PYTHONPATH=apps/api/src .venv/bin/uvicorn rag_api.main:app --port 8000)
"""

from __future__ import annotations

import asyncio
import json
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Optional
from uuid import uuid4

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from fastapi.responses import StreamingResponse

from rag_api import auth
from rag_api import catalog as ct
from rag_api import departments as deps
from rag_api import tag_proposals as tp
from rag_api import feedback as fb
from rag_api import hangcho as hq
from rag_api import history as hs
from rag_api import knowledge as kn
from rag_api import notifications as nt
from rag_api import rag_engine as eng
from rag_api import reports as rp
from rag_api import reviews as rv
from rag_api.handoff import auto_handoff, handoff_from_meta
from rag_api.schemas import (
    AskRequest,
    ChunkTagsRequest,
    DocProposeRequest,
    DepartmentRequest,
    DocReviewRequest,
    DocUpdateRequest,
    FeedbackRequest,
    GuestRequest,
    HangChoReplyRequest,
    HangChoRequest,
    HistoryItemRequest,
    LoginRequest,
    PreheatRequest,
    ReviewActionRequest,
    ReviewDecideRequest,
    ReviewManualRequest,
    TagDefRequest,
    TagProposalRequest,
    TagProposalReviewRequest,
    TopicRequest,
    UserPatchRequest,
    UserRequest,
)

OLLAMA = "http://localhost:11434"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Nạp corpus + embed cache ở thread nền ngay khi khởi động."""
    threading.Thread(target=eng.ensure_loaded, daemon=True).start()
    yield


app = FastAPI(title="RAG API — Sổ tay sinh viên UTC (Ollama)", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------
# Schema — xem rag_api/schemas.py
# ---------------------------------------------------------------
def _effective_params(req: AskRequest, session: Optional[dict]) -> dict[str, Any]:
    """Chỉ admin được gửi params — guest/request thường bị bỏ qua (dùng default)."""
    if session and session.get("role") == "admin":
        return req.params.model_dump(exclude_none=True)
    return {}


# ---------------------------------------------------------------
# Auth
# ---------------------------------------------------------------
@app.post("/api/auth/login")
def api_login(req: LoginRequest):
    r = auth.login(req.username, req.password)
    if r is None:
        return {"ok": False, "error": "Sai tài khoản hoặc mật khẩu"}
    return {"ok": True, **r}


@app.post("/api/auth/guest")
def api_guest(req: Optional[GuestRequest] = None):
    return {"ok": True, **auth.issue_guest(req.guest_id if req else None)}


# ---------------------------------------------------------------
# Health
# ---------------------------------------------------------------
@app.get("/health")
async def health():
    ollama_ok, models, ollama_err = False, [], None
    try:
        async with httpx.AsyncClient(timeout=3) as c:
            r = await c.get(f"{OLLAMA}/api/tags")
            r.raise_for_status()
            models = [m["name"] for m in r.json().get("models", [])]
            ollama_ok = True
    except Exception as e:
        ollama_err = f"{type(e).__name__}: {e}"

    # nạp corpus ở chế độ không chặn (để /health trả lời ngay)
    eng.ensure_loaded(blocking=False)

    return {
        "ollama": {"ok": ollama_ok, "url": OLLAMA, "models": models, "error": ollama_err},
        "corpus": {
            "loaded": eng.is_loaded(),
            "error": eng.load_error(),
            "loading": (not eng.is_loaded() and eng.load_error() is None),
        },
        "defaults": eng.DEFAULT_PARAMS,
        "time": round(time.time(), 1),
    }


@app.post("/api/corpus/load")
def corpus_load():
    """Ép nạp corpus (block tới khi xong / lỗi) — FE gọi sau khi health báo loading."""
    ok = eng.ensure_loaded(blocking=True)
    return {"loaded": ok, "error": eng.load_error()}


@app.post("/api/corpus/reload")
def corpus_reload(
    x_build_secret: Optional[str] = Header(default=None, alias="X-Build-Secret"),
    admin: Optional[dict] = Depends(auth.optional_admin),
):
    """Nạp lại corpus + embed cache từ disk.
    Cho phép: admin (token) hoặc secret nội bộ (rebuild.py chạy local)."""
    if admin is None and x_build_secret != BUILD_SECRET:
        raise HTTPException(403, "Cần token admin hoặc X-Build-Secret hợp lệ")
    return eng.reload_corpus()


# ---------------------------------------------------------------
# Rebuild từ .md — admin (chạy rebuild.py: chunk → tag → embed → reload)
# ---------------------------------------------------------------
_rebuild_lock = threading.Lock()

# Secret nội bộ: rebuild.py (script local) dùng để gọi /api/corpus/reload
# mà không cần token admin. Lưu trong rag_api/.rebuild_secret.
_BUILD_SECRET_FILE = Path(__file__).resolve().parent / ".rebuild_secret"


def _build_secret() -> str:
    if _BUILD_SECRET_FILE.exists():
        s = _BUILD_SECRET_FILE.read_text(encoding="utf-8").strip()
        if s:
            return s
    import secrets as _secrets
    s = _secrets.token_hex(16)
    _BUILD_SECRET_FILE.write_text(s, encoding="utf-8")
    return s


BUILD_SECRET = _build_secret()


@app.post("/api/admin/rebuild")
def admin_rebuild(_: dict = Depends(auth.require_admin)):
    """Chạy rebuild.py (md → chunks → tag → embed chunk đổi → reload).
    Mất vài giây tới ~1 phút tuỳ số chunk đổi."""
    import subprocess
    import sys as _sys

    if not _rebuild_lock.acquire(blocking=False):
        return {"ok": False, "error": "Rebuild đang chạy — chờ chút"}
    try:
        t0 = time.time()
        try:
            p = subprocess.run(
                [_sys.executable, "rebuild.py"],
                cwd=str(eng.ROOT / "scripts"), capture_output=True, text=True,
                timeout=600,
            )
        except subprocess.TimeoutExpired:
            return {"ok": False, "error": "Rebuild quá 600s — dừng"}
        out = (p.stdout or "") + (("\n" + p.stderr) if p.stderr else "")
        return {
            "ok": p.returncode == 0,
            "seconds": round(time.time() - t0, 1),
            "returncode": p.returncode,
            "output": out[-4000:],       # tail log cho FE hiển thị
        }
    finally:
        _rebuild_lock.release()


# ---------------------------------------------------------------
# Ask — JSON (không stream)
# ---------------------------------------------------------------
@app.post("/api/ask")
def ask(req: AskRequest, session: Optional[dict] = Depends(auth.current_role)):
    try:
        out = eng.ask(req.question, _effective_params(req, session),
                      force_tag=req.force_tag)
        if out.get("ok") is not False and not out.get("error"):
            rec = handoff_from_meta(out, req.question, session,
                                     answer_id=out.get("answer_id"),
                                     session_id=req.session_id)
            if rec:
                out["handoff"] = {"id": rec["id"], "status": rec["status"]}
        return out
    except RuntimeError as e:
        return {"ok": False, "error": str(e)}
    except Exception as e:
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}


# ---------------------------------------------------------------
# Ask — SSE stream
# ---------------------------------------------------------------
def _sse(payload: dict) -> str:
    return f"event: {payload.get('type', 'message')}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"


@app.post("/api/ask/stream")
async def ask_stream(req: AskRequest, session: Optional[dict] = Depends(auth.current_role)):
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue = asyncio.Queue(maxsize=256)
    params = _effective_params(req, session)

    def _producer():
        try:
            for ev in eng.ask_stream(req.question, params,
                                     force_tag=req.force_tag):
                # await từ thread → dùng run_coroutine_threadsafe
                fut = asyncio.run_coroutine_threadsafe(queue.put(ev), loop)
                fut.result(timeout=30)
        except Exception as e:
            asyncio.run_coroutine_threadsafe(
                queue.put({"type": "error", "message": f"{type(e).__name__}: {e}"}), loop)
        finally:
            asyncio.run_coroutine_threadsafe(queue.put(None), loop)

    # chạy pipeline trong thread phụ → request handler vẫn stream được
    loop.run_in_executor(None, _producer)

    async def gen():
        # ID ổn định cho 1 câu trả lời — client gắn đánh giá vào đây
        answer_id = uuid4().hex[:12]
        while True:
            ev = await queue.get()
            if ev is None:
                break
            if isinstance(ev, dict) and ev.get("type") in ("meta", "done"):
                ev = {**ev, "answer_id": answer_id}
            if isinstance(ev, dict) and ev.get("type") == "meta":
                rec = handoff_from_meta(ev, req.question, session, answer_id,
                                        session_id=req.session_id)
                if rec:
                    ev = {**ev, "handoff": {"id": rec["id"],
                                            "status": rec["status"]}}
            elif isinstance(ev, dict) and ev.get("type") == "error":
                # LLM lỗi / quá thời gian → chuyển cho cán bộ
                rec = auto_handoff(
                    req.question, session,
                    f"LLM lỗi/quá thời gian: {ev.get('message', '')}"[:300],
                    answer_id=answer_id,
                    session_id=req.session_id)
                if rec:
                    ev = {**ev, "handoff": {"id": rec["id"],
                                            "status": rec["status"]}}
            yield _sse(ev)

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache",
                 "Connection": "keep-alive",
                 "X-Accel-Buffering": "no"},
    )


# ---------------------------------------------------------------
# Feedback — Đánh giá câu trả lời (nghiệp vụ 4.0 / D4)
# ---------------------------------------------------------------
@app.post("/api/feedback")
def api_feedback(req: FeedbackRequest,
                 session: Optional[dict] = Depends(auth.current_role)):
    """Khách và admin đều đánh giá được (mọi use case include Đăng nhập)."""
    try:
        rec = fb.add_feedback(
            answer_id=req.answer_id,
            question=req.question,
            vote=req.vote,
            so_sao=req.so_sao,
            nhan_xet=req.nhan_xet,
            answer_preview=req.answer_preview,
            answer=req.answer,
            tag=req.tag,
            sources=req.sources,
            role=(session or {}).get("role"),
            user=(session or {}).get("username") or "khach",
            display=(session or {}).get("display"),
        )
    except ValueError as e:
        return {"ok": False, "error": str(e)}
    # tự động đưa vào hàng rà soát chuyên môn khi đánh giá cao (cán bộ → admin)
    review = rv.enqueue_from_feedback(rec)
    # mọi feedback đều thông báo cho cán bộ/admin để kịp xử lý
    stars = rec.get("so_sao") or 0
    vote = rec.get("vote")
    is_high = vote == "up" and int(stars) >= 4
    nt.broadcast_staff(
        type="danh_gia_moi",
        title=("Sinh viên đánh giá cao một câu trả lời"
               if is_high else "Có feedback mới từ sinh viên"),
        body=(f"{stars} sao ({vote}) · {rec.get('question', '')[:120]}\n"
              f"Nhận xét: {(rec.get('nhan_xet') or '—')[:160]}"),
        ref_id=(review["id"] if review else rec.get("id")),
        exclude=(session or {}).get("username"),
        meta={"feedback_id": rec.get("id"), "review_id": review["id"] if review else None,
              "answer_id": rec.get("answer_id"), "question": rec.get("question")},
    )
    return {"ok": True, "feedback": rec,
            "review_id": review["id"] if review else None}


@app.get("/api/feedback/items")
def api_feedback_items(limit: int = 200,
                       _: dict = Depends(auth.require_permission("review_answer"))):
    """Cán bộ/admin xem đầy đủ sao + nhận xét của sinh viên (D4)."""
    return {"ok": True, "items": fb.list_feedback(limit)}


@app.post("/api/feedback/{feedback_id}/to-review")
def api_feedback_to_review(
    feedback_id: str,
    _: dict = Depends(auth.require_permission("review_answer")),
):
    """Cán bộ tự đưa 1 feedback vào hàng rà soát (kể cả <4 sao)."""
    rec = next((r for r in fb.list_feedback(1000)
                if r.get("id") == feedback_id), None)
    if rec is None:
        raise HTTPException(404, "Không tìm thấy đánh giá")
    item = rv.enqueue_from_feedback(rec, force=True)
    if item is None:
        return {"ok": False, "error": "Feedback này đã có trong hàng rà soát hoặc thiếu nội dung"}
    return {"ok": True, "item": item}


@app.get("/api/feedback/stats")
def api_feedback_stats(limit: int = 200,
                       _: dict = Depends(auth.require_admin)):
    """Tổng hợp đánh giá cho admin (báo cáo 6.0)."""
    return {"ok": True, "stats": fb.stats(), "items": fb.list_feedback(limit)}


# ---------------------------------------------------------------
# History — Lịch sử câu hỏi (nghiệp vụ 1.0 / D1)
# ---------------------------------------------------------------
@app.post("/api/history")
def api_history_save(req: HistoryItemRequest,
                     s: dict = Depends(auth.require_login)):
    try:
        rec = hs.save_item(s["username"], req.session_id, req.item)
    except ValueError as e:
        return {"ok": False, "error": str(e)}
    return {"ok": True, "saved": {"id": rec["id"]}}


@app.get("/api/history/sessions")
def api_history_sessions(limit: int = 50,
                         s: dict = Depends(auth.require_login)):
    """PHẢI đặt trước /api/history/{session_id} — nếu không 'sessions'
    sẽ bị bắt làm path param."""
    return {"ok": True, "sessions": hs.sessions(s["username"], limit)}


@app.get("/api/history/{session_id}")
def api_history_load(session_id: str,
                     s: dict = Depends(auth.require_login)):
    return {"ok": True, "session_id": session_id,
            "items": hs.load(s["username"], session_id)}


@app.delete("/api/history/{session_id}")
def api_history_delete(session_id: str,
                       s: dict = Depends(auth.require_login)):
    n = hs.delete(s["username"], session_id)
    return {"ok": True, "removed": n}


# ---------------------------------------------------------------
# Hang chờ — Chuyển câu hỏi cho cán bộ (nghiệp vụ 3.0 / D3)
# ---------------------------------------------------------------
@app.post("/api/hangcho")
def api_hangcho_add(req: HangChoRequest,
                    s: dict = Depends(auth.require_login)):
    """Sinh viên (hoặc hệ thống khi AI thiếu tự tin) đưa vào hàng chờ."""
    try:
        user = s.get("username")
        dep = deps.get_department(req.phong_ban_id) if req.phong_ban_id else None
        phong_ban = (dep or {}).get("name") or (req.phong_ban or "").strip() or None
        phong_ban_id = (dep or {}).get("id") or (req.phong_ban_id or "").strip() or None
        rec = hq.find_recent(req.question, user)
        created = False
        if rec is None:
            rec = hq.add(
                question=req.question,
                user=user,
                display=s.get("display"),
                answer_id=req.answer_id,
                session_id=req.session_id,
                tag=req.tag,
                reason=req.reason,
                ai_answer=req.ai_answer,
                phong_ban_id=phong_ban_id,
                phong_ban=phong_ban,
            )
            created = True
            title = "Câu hỏi mới cần cán bộ xử lý"
            if phong_ban:
                title = f"Câu hỏi mới cho {phong_ban}"
            nt.broadcast_staff(
                type="hang_cho_moi",
                title=title,
                body=(req.question or "")[:180],
                ref_id=rec["id"], exclude=user,
                meta={
                    "session_id": req.session_id,
                    "answer_id": req.answer_id,
                    "phong_ban_id": phong_ban_id,
                    "phong_ban": phong_ban,
                },
            )
    except ValueError as e:
        return {"ok": False, "error": str(e)}
    return {"ok": True, "item": rec, "counts": hq.counts(), "deduped": not created}


@app.get("/api/hangcho")
def api_hangcho_list(status: Optional[str] = None, limit: int = 200,
                     _: dict = Depends(auth.require_staff)):
    if status and status not in hq.VALID_STATUS:
        raise HTTPException(422, "status phải là cho_xu_ly hoặc da_tra_loi")
    return {"ok": True,
            "items": hq.items(status, limit),
            "counts": hq.counts()}


@app.post("/api/hangcho/{item_id}/reply")
def api_hangcho_reply(item_id: str, req: HangChoReplyRequest,
                      s: dict = Depends(auth.require_staff)):
    """Cán bộ trả lời → sinh viên thấy đáp án (D3)."""
    try:
        rec = hq.reply(item_id, req.reply, s.get("display") or s.get("username"))
    except ValueError as e:
        return {"ok": False, "error": str(e)}
    if rec is None:
        raise HTTPException(404, "Không tìm thấy câu hỏi trong hàng chờ")
    # thông báo cho đúng user đã gửi câu hỏi (guest có username riêng khach_<id>)
    owner = rec.get("user") or "khach"
    nt.add(user=owner, type="hang_cho_tra_loi",
           title="Cán bộ tư vấn đã trả lời câu hỏi của bạn",
           body=f"Câu hỏi: {rec.get('question', '')[:120]}\n\n"
                f"Trả lời: {(rec.get('reply') or '')[:800]}",
           ref_id=rec.get("id"),
           meta={
               "session_id": rec.get("session_id"),
               "answer_id": rec.get("answer_id"),
               "question": rec.get("question"),
               "hangcho_id": rec.get("id"),
           })
    return {"ok": True, "item": rec}


# ---------------------------------------------------------------
# Preheat — admin
# ---------------------------------------------------------------
@app.post("/api/preheat")
async def preheat(req: PreheatRequest, _: dict = Depends(auth.require_admin)):
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, lambda: eng.preheat(req.model))


# ===============================================================
# HASHTAG / TAG (cán bộ đề xuất, admin duyệt; gắn phòng ban)
# ===============================================================
@app.get("/api/tags")
def api_tags(phong_ban_id: Optional[str] = None, s: dict = Depends(auth.require_login)):
    """Tag có sẵn + đề xuất hashtag (cho form tri thức)."""
    try:
        approved = eng.admin_list_tags()
    except Exception:
        approved = []
    # nếu là cán bộ, mặc định phòng ban của mình
    dep_id = phong_ban_id
    if s.get("role") == "can_bo":
        dep_id = s.get("phong_ban_id") or dep_id
    proposals = tp.items(phong_ban_id=dep_id, limit=200)
    return {"ok": True, "tags": approved, "proposals": proposals}


@app.post("/api/tags/propose")
def api_tag_propose(req: TagProposalRequest, s: dict = Depends(auth.require_permission("propose_doc"))):
    try:
        dep = deps.get_department(req.phong_ban_id) if req.phong_ban_id else None
        phong_ban_id = (dep or {}).get("id") or req.phong_ban_id or s.get("phong_ban_id")
        phong_ban = (dep or {}).get("name") or req.phong_ban or s.get("phong_ban")
        if s.get("role") == "can_bo":
            phong_ban_id = s.get("phong_ban_id") or phong_ban_id
            phong_ban = s.get("phong_ban") or phong_ban
        # không cho trùng tag đã có chính thức
        tag_id = tp.normalize_id(req.name)
        if tag_id and tag_id in eng.valid_tag_ids():
            return {"ok": True, "item": {"tag_id": tag_id, "status": "da_duyet", "hashtag": f"#{tag_id}"}, "existing": True}
        rec = tp.propose(name=req.name, phong_ban_id=phong_ban_id, phong_ban=phong_ban,
                         description=req.description, user=s.get("username"), display=s.get("display"))
        nt.notify_admins(type="he_thong", title="Hashtag mới chờ duyệt",
                         body=f"#{rec.get('tag_id')} · {rec.get('phong_ban') or 'Chưa rõ phòng ban'}",
                         ref_id=rec.get("id"), meta={"tag_id": rec.get("tag_id"), "phong_ban_id": rec.get("phong_ban_id")})
        return {"ok": True, "item": rec}
    except ValueError as e:
        return {"ok": False, "error": str(e)}


@app.get("/api/admin/tag-proposals")
def admin_tag_proposals(status: Optional[str] = None, phong_ban_id: Optional[str] = None,
                        limit: int = 200, _: dict = Depends(auth.require_permission("manage_topics"))):
    rows = tp.items(status=status, phong_ban_id=phong_ban_id, limit=limit)
    return {"ok": True, "items": rows}


@app.post("/api/admin/tag-proposals/{proposal_id}/review")
def admin_tag_proposal_review(proposal_id: str, req: TagProposalReviewRequest,
                              s: dict = Depends(auth.require_permission("manage_topics"))):
    rows = tp.items(limit=500)
    rec = next((r for r in rows if r.get("id") == proposal_id), None)
    if not rec:
        raise HTTPException(404, "Không tìm thấy đề xuất hashtag")
    if rec.get("status") != "cho_duyet":
        return {"ok": False, "error": "Đề xuất này đã được xử lý"}
    if req.action == "duyet":
        tag_id = rec.get("tag_id")
        if tag_id and tag_id not in eng.valid_tag_ids():
            try:
                eng.admin_add_tag(tag_id, rec.get("description") or f"Hashtag #{tag_id} ({rec.get('phong_ban') or 'chung'})", [], [])
            except Exception as e:
                # nếu đã tồn tại do race thì bỏ qua
                if "đã tồn tại" not in str(e).lower():
                    return {"ok": False, "error": str(e)}
        out = tp.review(proposal_id, "duyet", s.get("username"))
        return {"ok": True, "item": out, "tag_added": tag_id}
    out = tp.review(proposal_id, "tu_choi", s.get("username"))
    return {"ok": True, "item": out}


# ===============================================================
# ADMIN — tag (routing) + tag thủ công theo chunk
# ===============================================================
@app.get("/api/admin/tags")
def admin_tags(_: dict = Depends(auth.require_admin)):
    return {"ok": True, "tags": eng.admin_list_tags()}


@app.post("/api/admin/tags")
def admin_add_tag(req: TagDefRequest, _: dict = Depends(auth.require_admin)):
    try:
        if not req.id or not req.description:
            return {"ok": False, "error": "Cần id + description"}
        return {"ok": True, **eng.admin_add_tag(
            req.id, req.description, req.synonyms, req.examples)}
    except (ValueError, RuntimeError) as e:
        return {"ok": False, "error": str(e)}


@app.put("/api/admin/tags/{tag_id}")
def admin_update_tag(tag_id: str, req: TagDefRequest,
                     _: dict = Depends(auth.require_admin)):
    try:
        return {"ok": True, **eng.admin_update_tag(
            tag_id, req.description, req.synonyms, req.examples)}
    except (ValueError, RuntimeError) as e:
        return {"ok": False, "error": str(e)}


@app.delete("/api/admin/tags/{tag_id}")
def admin_delete_tag(tag_id: str, _: dict = Depends(auth.require_admin)):
    try:
        tid = tp.normalize_id(tag_id)
        # xoá dữ liệu liên quan tới hashtag
        deleted_proposals = tp.STORE.delete(lambda r: (r.get("tag_id") or "") == tid)
        deleted_knowledge = kn.STORE.delete(lambda r: (r.get("tag") or "").strip().lower() == tid)
        deleted_reviews = rv.STORE.delete(lambda r: (r.get("tag") or "").strip().lower() == tid)
        result = eng.admin_delete_tag(tid)
        result.update({
            "deleted_proposals": deleted_proposals,
            "deleted_knowledge": deleted_knowledge,
            "deleted_reviews": deleted_reviews,
        })
        return {"ok": True, **result}
    except (ValueError, RuntimeError) as e:
        return {"ok": False, "error": str(e)}


@app.get("/api/admin/chunks")
def admin_chunks(q: Optional[str] = None, limit: int = 300,
                 _: dict = Depends(auth.require_admin)):
    try:
        return {"ok": True, "chunks": eng.admin_list_chunks(q, limit)}
    except RuntimeError as e:
        return {"ok": False, "error": str(e)}


@app.put("/api/admin/chunks/{chunk_id}/tags")
def admin_set_chunk_tags(chunk_id: str, req: ChunkTagsRequest,
                         _: dict = Depends(auth.require_admin)):
    try:
        return {"ok": True, **eng.admin_set_chunk_tags(chunk_id, req.tags)}
    except (ValueError, RuntimeError) as e:
        return {"ok": False, "error": str(e)}


@app.delete("/api/admin/chunks/{chunk_id}/tags")
def admin_reset_chunk_tags(chunk_id: str,
                           _: dict = Depends(auth.require_admin)):
    try:
        return {"ok": True, **eng.admin_reset_chunk_tags(chunk_id)}
    except (ValueError, RuntimeError) as e:
        return {"ok": False, "error": str(e)}

@app.delete("/api/admin/chunks/{chunk_id}")
def admin_delete_chunk(chunk_id: str, _: dict = Depends(auth.require_admin)):
    try:
        return {"ok": True, **eng.admin_delete_chunk(chunk_id)}
    except (ValueError, RuntimeError) as e:
        return {"ok": False, "error": str(e)}

class ChunkTextRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=8000)


@app.put("/api/admin/chunks/{chunk_id}/text")
def admin_update_chunk_text(chunk_id: str, req: ChunkTextRequest, _: dict = Depends(auth.require_admin)):
    try:
        return {"ok": True, **eng.admin_update_chunk_text(chunk_id, req.text)}
    except (ValueError, RuntimeError) as e:
        return {"ok": False, "error": str(e)}


# ===============================================================
# THÔNG BÁO (kho THONG_BAO / D5)
# ===============================================================
@app.get("/api/notifications")
def api_notifications(unread_only: bool = False, limit: int = 50,
                      s: dict = Depends(auth.require_login)):
    user = s.get("username") or "khach"
    return {"ok": True, "items": nt.for_user(user, unread_only, limit),
            "counts": nt.counts(user)}


@app.post("/api/notifications/read-all")
def api_notifications_read_all(s: dict = Depends(auth.require_login)):
    user = s.get("username") or "khach"
    return {"ok": True, "marked": nt.mark_all(user), "counts": nt.counts(user)}


@app.post("/api/notifications/{nid}/read")
def api_notification_read(nid: str, s: dict = Depends(auth.require_login)):
    user = s.get("username") or "khach"
    if not nt.mark_read(user, nid):
        raise HTTPException(404, "Không tìm thấy thông báo")
    return {"ok": True, "counts": nt.counts(user)}


# ===============================================================
# TRI THỨC — đề xuất / phê duyệt tài liệu (nghiệp vụ 5.0 / D3 → D2)
# ===============================================================
@app.post("/api/knowledge")
def api_knowledge_propose(req: DocProposeRequest,
                          s: dict = Depends(auth.require_permission("propose_doc"))):
    try:
        dep = deps.get_department(req.phong_ban_id) if req.phong_ban_id else None
        phong_ban_id = (dep or {}).get("id") or req.phong_ban_id or s.get("phong_ban_id")
        phong_ban = (dep or {}).get("name") or req.phong_ban or s.get("phong_ban")
        # cán bộ chỉ được đề xuất cho phòng ban của mình
        if s.get("role") == "can_bo":
            phong_ban_id = s.get("phong_ban_id") or phong_ban_id
            phong_ban = s.get("phong_ban") or phong_ban

        tag = tp.normalize_id(req.tag)
        if not tag:
            return {"ok": False, "error": "Hashtag là bắt buộc"}
        # nếu tag chưa có chính thức -> tạo đề xuất hashtag (chờ admin duyệt)
        tag_status = "da_duyet" if tag in eng.valid_tag_ids() else "cho_duyet"
        tag_proposal = None
        if tag_status == "cho_duyet":
            tag_proposal = tp.propose(name=req.tag, phong_ban_id=phong_ban_id, phong_ban=phong_ban,
                                      description=f"Hashtag đề xuất khi tạo tri thức: {req.title[:120]}",
                                      user=s.get("username"), display=s.get("display"))
            nt.notify_admins(type="he_thong", title="Hashtag mới chờ duyệt",
                             body=f"#{tag} · {phong_ban or 'Chưa rõ phòng ban'}",
                             ref_id=(tag_proposal or {}).get("id"),
                             meta={"tag_id": tag, "phong_ban_id": phong_ban_id, "phong_ban": phong_ban})

        rec = kn.propose_doc(
            title=req.title, text=req.text, tag=tag, source=req.source,
            user=s.get("username"), display=s.get("display"),
            phong_ban_id=phong_ban_id, phong_ban=phong_ban)
    except ValueError as e:
        return {"ok": False, "error": str(e)}
    nt.broadcast_staff(type="he_thong",
                       title="Có tài liệu mới đề xuất",
                       body=f"{req.title[:140]} · #{tag}{' · ' + rec['phong_ban'] if rec.get('phong_ban') else ''}",
                       ref_id=rec["id"], exclude=s.get("username"),
                       meta={"phong_ban_id": rec.get("phong_ban_id"), "phong_ban": rec.get("phong_ban"), "tag": tag})
    return {"ok": True, "item": rec, "tag_status": tag_status, "tag_proposal": tag_proposal}


@app.get("/api/knowledge")
def api_knowledge_list(status: Optional[str] = None,
                       kind: Optional[str] = None, limit: int = 200,
                       phong_ban_id: Optional[str] = None,
                       tag: Optional[str] = None,
                       _: dict = Depends(auth.require_permission("propose_doc"))):
    if status and status not in kn.VALID_STATUS:
        raise HTTPException(422, "status không hợp lệ")
    return {"ok": True, "items": kn.items(status, kind, limit, phong_ban_id=phong_ban_id, tag=tag),
            "counts": kn.counts(phong_ban_id=phong_ban_id)}


@app.get("/api/knowledge/{entry_id}")
def api_knowledge_get(entry_id: str, _: dict = Depends(auth.require_permission("propose_doc"))):
    rec = kn.get(entry_id)
    if not rec:
        raise HTTPException(404, "Không tìm thấy tài liệu")
    return {"ok": True, "item": rec}


@app.put("/api/knowledge/{entry_id}")
def api_knowledge_update(entry_id: str, req: DocUpdateRequest,
                         _: dict = Depends(auth.require_permission("propose_doc"))):
    """Cán bộ/admin sửa tài liệu (đề xuất hoặc đã duyệt). Tự nạp lại nếu đã duyệt."""
    try:
        tag = tp.normalize_id(req.tag) if req.tag is not None else None
        rec = kn.update_doc(entry_id, title=req.title, text=req.text,
                            tag=tag, source=req.source)
    except ValueError as e:
        return {"ok": False, "error": str(e)}
    if rec is None:
        raise HTTPException(404, "Không tìm thấy tài liệu để sửa")
    result = {"ok": True, "item": rec}
    if rec.get("status") == "da_duyet":
        r = eng.reload_corpus()
        result["reloaded"] = r["loaded"]
        result["reload_error"] = r["error"]
    return result


@app.delete("/api/knowledge/{entry_id}")
def api_knowledge_delete(entry_id: str, _: dict = Depends(auth.require_permission("propose_doc"))):
    """Xoá bản ghi tri thức. Nếu bản ghi đã duyệt, nạp lại corpus để loại khỏi AI."""
    rec = kn.get(entry_id)
    if not rec:
        raise HTTPException(404, "Không tìm thấy tài liệu")
    ok = kn.delete(entry_id)
    if not ok:
        raise HTTPException(404, "Không tìm thấy tài liệu")
    result = {"ok": True, "deleted": entry_id}
    if rec.get("status") == "da_duyet":
        r = eng.reload_corpus()
        result["reloaded"] = r["loaded"]
        result["reload_error"] = r["error"]
    return result


@app.post("/api/knowledge/{entry_id}/review")
def api_knowledge_review(entry_id: str, req: DocReviewRequest,
                         s: dict = Depends(auth.require_permission("approve_doc"))):
    try:
        # nếu duyệt: tự duyệt hashtag chờ (nếu có) trước khi nạp corpus
        pending = kn.get(entry_id)
        if req.action == "duyet" and pending and pending.get("tag"):
            tag_id = tp.normalize_id(pending.get("tag"))
            if tag_id and tag_id not in eng.valid_tag_ids():
                try:
                    eng.admin_add_tag(tag_id, f"Hashtag #{tag_id} ({pending.get('phong_ban') or 'chung'})", [], [])
                except Exception as e:
                    if "đã tồn tại" not in str(e).lower():
                        return {"ok": False, "error": f"Không thêm được hashtag: {e}"}
            tp.mark_approved(tag_id, pending.get("phong_ban_id"), s.get("username"))
        rec = kn.review(entry_id, req.action,
                        s.get("display") or s.get("username"), req.note)
    except ValueError as e:
        return {"ok": False, "error": str(e)}
    if rec is None:
        raise HTTPException(404, "Không tìm thấy tài liệu chờ duyệt")
    reload_info = None
    if req.action == "duyet":
        try:
            reload_info = eng.reload_corpus()   # embed + index vào D2 ngay
        except Exception as e:
            reload_info = {"loaded": False, "error": str(e)}
    return {"ok": True, "item": rec, "reload": reload_info}


# ===============================================================
# RÀ SOÁT & PHÊ DUYỆT CÂU TRẢ LỜI (nghiệp vụ 4.0 / D4)
# ===============================================================
@app.get("/api/reviews")
def api_reviews_list(status: Optional[str] = None, limit: int = 200,
                     _: dict = Depends(auth.require_permission("review_answer"))):
    if status and status not in rv.VALID_STATUS:
        raise HTTPException(422, "status không hợp lệ")
    return {"ok": True, "items": rv.items(status, limit), "counts": rv.counts()}


@app.post("/api/reviews")
def api_reviews_manual(req: ReviewManualRequest,
                       s: dict = Depends(auth.require_permission("review_answer"))):
    try:
        tag = tp.normalize_id(req.tag)
        if not tag:
            return {"ok": False, "error": "Hashtag là bắt buộc"}
        phong_ban_id = s.get("phong_ban_id")
        phong_ban = s.get("phong_ban")
        if tag not in eng.valid_tag_ids():
            tp.propose(name=req.tag, phong_ban_id=phong_ban_id, phong_ban=phong_ban,
                       description=f"Hashtag đề xuất khi tạo Q&A rà soát: {req.question[:120]}",
                       user=s.get("username"), display=s.get("display"))
        rec = rv.add_manual(question=req.question, answer=req.answer,
                            tag=tag, user=s.get("username"),
                            phong_ban_id=phong_ban_id, phong_ban=phong_ban)
    except ValueError as e:
        return {"ok": False, "error": str(e)}
    return {"ok": True, "item": rec}


@app.post("/api/reviews/{item_id}/review")
def api_reviews_review(item_id: str, req: ReviewActionRequest,
                       s: dict = Depends(auth.require_permission("review_answer"))):
    rec = rv.review(item_id, s.get("display") or s.get("username"),
                    req.note, req.edited_answer, huu_ich=req.huu_ich)
    if rec is None:
        raise HTTPException(404, "Không tìm thấy đáp án cần rà soát")
    return {"ok": True, "item": rec}


@app.post("/api/reviews/{item_id}/decide")
def api_reviews_decide(item_id: str, req: ReviewDecideRequest,
                       s: dict = Depends(auth.require_permission("approve_answer"))):
    try:
        # nếu duyệt: cần tag và tự duyệt hashtag chờ
        if req.action == "duyet":
            row = rv.get(item_id)
            if not row:
                raise HTTPException(404, "Không tìm thấy đáp án đã rà soát")
            tag_id = tp.normalize_id(row.get("tag") or "")
            if not tag_id:
                return {"ok": False, "error": "Cần gắn hashtag trước khi duyệt vào tri thức"}
            if tag_id not in eng.valid_tag_ids():
                try:
                    eng.admin_add_tag(tag_id, f"Hashtag #{tag_id} ({row.get('phong_ban') or 'chung'})", [], [])
                except Exception as e:
                    if "đã tồn tại" not in str(e).lower():
                        return {"ok": False, "error": f"Không thêm được hashtag: {e}"}
            tp.mark_approved(tag_id, row.get("phong_ban_id"), s.get("username"))
        rec = rv.decide(item_id, req.action,
                        s.get("display") or s.get("username"), req.note)
    except ValueError as e:
        return {"ok": False, "error": str(e)}
    if rec is None:
        raise HTTPException(404, "Không tìm thấy đáp án đã rà soát")
    reload_info = None
    if req.action == "duyet":
        try:
            reload_info = eng.reload_corpus()
        except Exception as e:
            reload_info = {"loaded": False, "error": str(e)}
    return {"ok": True, "item": rec, "reload": reload_info}


# ===============================================================
# PHÒNG BAN (danh mục dùng cho chuyển tiếp câu hỏi)
# ===============================================================
@app.get("/api/departments")
def api_departments():
    """Danh sách phòng ban (cho sinh viên/khách chọn khi chuyển tiếp)."""
    return {"ok": True, "departments": deps.list_departments()}


@app.get("/api/admin/departments")
def admin_departments(_: dict = Depends(auth.require_permission("manage_topics"))):
    return {"ok": True, "departments": deps.list_departments()}


@app.post("/api/admin/departments")
def admin_add_department(req: DepartmentRequest,
                         _: dict = Depends(auth.require_permission("manage_topics"))):
    try:
        return {"ok": True, "department": deps.create(req.name, req.description or "")}
    except ValueError as e:
        return {"ok": False, "error": str(e)}


@app.put("/api/admin/departments/{dep_id}")
def admin_update_department(dep_id: str, req: DepartmentRequest,
                            _: dict = Depends(auth.require_permission("manage_topics"))):
    try:
        rec = deps.update(dep_id, name=req.name, description=req.description)
    except ValueError as e:
        return {"ok": False, "error": str(e)}
    if rec is None:
        raise HTTPException(404, "Không tìm thấy phòng ban")
    return {"ok": True, "department": rec}


@app.delete("/api/admin/departments/{dep_id}")
def admin_delete_department(dep_id: str,
                            _: dict = Depends(auth.require_permission("manage_topics"))):
    if not deps.remove(dep_id):
        raise HTTPException(404, "Không tìm thấy phòng ban")
    return {"ok": True}


# ===============================================================
# CHỦ ĐỀ / PHÒNG BAN (kho D6)
# ===============================================================
@app.get("/api/admin/topics")
def admin_topics(_: dict = Depends(auth.require_permission("manage_topics"))):
    return {"ok": True, "topics": ct.list_topics()}


@app.post("/api/admin/topics")
def admin_add_topic(req: TopicRequest,
                    _: dict = Depends(auth.require_permission("manage_topics"))):
    if not req.name:
        return {"ok": False, "error": "Cần tên chủ đề"}
    import re
    tid = req.tag_id or re.sub(r"[^a-z0-9]+", "-", req.name.lower()).strip("-")[:64]
    try:
        return {"ok": True, "topic": ct.upsert(tid, req.model_dump(), create=True)}
    except ValueError as e:
        return {"ok": False, "error": str(e)}


@app.put("/api/admin/topics/{topic_id}")
def admin_update_topic(topic_id: str, req: TopicRequest,
                       _: dict = Depends(auth.require_permission("manage_topics"))):
    try:
        return {"ok": True, "topic": ct.upsert(topic_id, req.model_dump(exclude_none=True))}
    except ValueError as e:
        return {"ok": False, "error": str(e)}


@app.delete("/api/admin/topics/{topic_id}")
def admin_delete_topic(topic_id: str,
                       _: dict = Depends(auth.require_permission("manage_topics"))):
    if not ct.delete(topic_id):
        return {"ok": False, "error": "Chỉ xoá được chủ đề tự thêm"}
    return {"ok": True}


# ===============================================================
# QUẢN LÝ NGƯỜI DÙNG & PHÂN QUYỀN (kho D5)
# ===============================================================
@app.get("/api/admin/users")
def admin_users(_: dict = Depends(auth.require_permission("manage_users"))):
    return {"ok": True, "users": auth.list_users(), "roles": auth.public_roles()}


@app.post("/api/admin/users")
def admin_add_user(req: UserRequest,
                   s: dict = Depends(auth.require_permission("manage_users"))):
    try:
        dep = deps.get_department(req.phong_ban_id) if req.phong_ban_id else None
        return {"ok": True, "user": auth.add_user(
            req.username, req.password, req.role, req.display,
            phong_ban_id=(dep or {}).get("id") or req.phong_ban_id,
            phong_ban=(dep or {}).get("name") or req.phong_ban)}
    except ValueError as e:
        return {"ok": False, "error": str(e)}


@app.put("/api/admin/users/{username}")
def admin_update_user(username: str, req: UserPatchRequest,
                      s: dict = Depends(auth.require_permission("manage_users"))):
    try:
        patch = req.model_dump(exclude_none=True)
        if "phong_ban_id" in patch:
            dep = deps.get_department(patch.get("phong_ban_id")) if patch.get("phong_ban_id") else None
            patch["phong_ban_id"] = (dep or {}).get("id") or patch.get("phong_ban_id")
            patch["phong_ban"] = (dep or {}).get("name") or patch.get("phong_ban")
        return {"ok": True, "user": auth.update_user(
            username, patch, current=s.get("username"))}
    except ValueError as e:
        return {"ok": False, "error": str(e)}


@app.delete("/api/admin/users/{username}")
def admin_delete_user(username: str,
                      s: dict = Depends(auth.require_permission("manage_users"))):
    try:
        removed = auth.delete_user(username, current=s.get("username"))
    except ValueError as e:
        return {"ok": False, "error": str(e)}
    if not removed:
        raise HTTPException(404, "Không tìm thấy người dùng")
    return {"ok": True}


# ===============================================================
# BÁO CÁO TỔNG HỢP (nghiệp vụ 6.0)
# ===============================================================
@app.get("/api/admin/reports")
def admin_reports(days: int = 7,
                  _: dict = Depends(auth.require_permission("view_reports"))):
    return {"ok": True, "report": rp.build(max(1, min(days, 30)))}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("rag_api.main:app", host="127.0.0.1", port=8000)

#uvicorn rag_api.main:app --host 0.0.0.0 --port 8000