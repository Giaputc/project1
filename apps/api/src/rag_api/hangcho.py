"""
hangcho.py — Chuyển câu hỏi cho cán bộ tư vấn (nghiệp vụ 3.0 / kho D3).

JSON-lines tại data/hang_cho.json.
Trạng thái: "cho_xu_ly" → "da_tra_loi".

Xảy ra khi: AI không đủ tin cậy (decision OUT_OF_SCOPE), hỏi lại quá lâu
(ASK_BACK), LLM lỗi/quá thời gian — hoặc sinh viên tự bấm chuyển.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional
from uuid import uuid4

from rag_api.store import JsonlStore, DATA_DIR, now

STORE = JsonlStore(DATA_DIR / "hang_cho.json")

VALID_STATUS = {"cho_xu_ly", "da_tra_loi"}


def add(
    *,
    question: str,
    user: Optional[str] = None,
    display: Optional[str] = None,
    answer_id: Optional[str] = None,
    session_id: Optional[str] = None,
    tag: Optional[str] = None,
    reason: Optional[str] = None,
    ai_answer: Optional[str] = None,
    phong_ban_id: Optional[str] = None,
    phong_ban: Optional[str] = None,
) -> dict:
    """Đưa 1 câu hỏi vào hàng chờ chờ cán bộ."""
    q = (question or "").strip()
    if not q:
        raise ValueError("question là bắt buộc")

    rec = {
        "id": uuid4().hex[:12],
        "question": q[:2000],
        "user": user,
        "display": display,
        "answer_id": answer_id,
        "session_id": session_id,
        "tag": tag,
        "reason": reason,
        "ai_answer": (ai_answer or "")[:1000] or None,
        "phong_ban_id": (phong_ban_id or "").strip()[:64] or None,
        "phong_ban": (phong_ban or "").strip()[:120] or None,
        "status": "cho_xu_ly",
        "reply": None,
        "replied_by": None,
        "replied_at": None,
        "created_at": now(),
    }
    return STORE.append(rec)


def items(status: Optional[str] = None, limit: int = 200) -> list[dict]:
    """Danh sách hàng chờ — mới nhất trước."""
    rows = STORE.all()
    if status:
        rows = [r for r in rows if r.get("status") == status]
    rows.sort(key=lambda r: r.get("created_at") or "", reverse=True)
    return rows[:limit]


def reply(item_id: str, reply_text: str, replied_by: str) -> Optional[dict]:
    """Cán bộ trả lời → chuyển sang 'da_tra_loi'."""
    text = (reply_text or "").strip()
    if not text:
        raise ValueError("reply là bắt buộc")

    def _mutate(r: dict) -> None:
        r.update({
            "status": "da_tra_loi",
            "reply": text[:4000],
            "replied_by": replied_by,
            "replied_at": now(),
        })

    return STORE.update(lambda r: r.get("id") == item_id, _mutate)


def get(item_id: str) -> Optional[dict]:
    return STORE.find(lambda r: r.get("id") == item_id)


def find_recent(question: str, user: Optional[str] = None,
                within_s: int = 600) -> Optional[dict]:
    """Chống tự động chuyển trùng lặp cho cùng 1 câu hỏi trong 1 phiên ngắn."""
    rows = STORE.all()
    q = (question or "").strip()
    cutoff = datetime.now(timezone.utc) - timedelta(seconds=within_s)
    for r in reversed(rows):
        if (r.get("question") or "").strip() != q:
            continue
        if user and r.get("user") != user:
            continue
        try:
            created = datetime.fromisoformat(r.get("created_at") or "")
        except ValueError:
            continue
        if created >= cutoff:
            return r
    return None


def counts() -> dict:
    rows = STORE.all()
    cho = sum(1 for r in rows if r.get("status") == "cho_xu_ly")
    return {
        "cho_xu_ly": cho,
        "da_tra_loi": len(rows) - cho,
        "tong": len(rows),
    }
