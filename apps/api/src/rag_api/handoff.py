"""
handoff.py — Tự động chuyển câu hỏi cho cán bộ (nghiệp vụ 3.0).

Dùng khi AI không đủ tin cậy (OUT_OF_SCOPE), không truy xuất được ngữ cảnh,
hoặc LLM lỗi/quá thời gian. Tách khỏi main.py để route chỉ còn điều phối.
"""

from __future__ import annotations

from typing import Optional

from rag_api import hangcho as hq
from rag_api import notifications as nt


def auto_handoff(question: str, session: Optional[dict], reason: str, *,
                 answer_id: Optional[str] = None,
                 session_id: Optional[str] = None,
                 tag: Optional[str] = None,
                 ai_answer: Optional[str] = None) -> Optional[dict]:
    """Đưa câu hỏi vào hàng chờ + báo cán bộ. Bỏ qua nếu trùng trong 10 phút."""
    user = (session or {}).get("username") or "khach"
    display = (session or {}).get("display") or "Khách"
    if hq.find_recent(question, user):
        return None
    rec = hq.add(question=question, user=user, display=display,
                 answer_id=answer_id, session_id=session_id, tag=tag,
                 reason=reason[:300], ai_answer=ai_answer)
    nt.broadcast_staff(
        type="hang_cho_moi",
        title="Câu hỏi mới cần cán bộ xử lý",
        body=(question or "")[:180],
        ref_id=rec["id"], exclude=user,
        meta={"session_id": session_id, "answer_id": answer_id},
    )
    return rec


def handoff_from_meta(meta: dict, question: str, session: Optional[dict],
                      answer_id: Optional[str] = None,
                      session_id: Optional[str] = None) -> Optional[dict]:
    """OUT_OF_SCOPE hoặc không có nguồn → tự động đưa vào hàng chờ."""
    out = meta.get("decision") == "OUT_OF_SCOPE"
    no_context = not meta.get("sources")
    if not (out or no_context):
        return None
    reason = meta.get("why") or ("AI không truy xuất được ngữ cảnh"
                                 if no_context else "Độ tin cậy thấp")
    return auto_handoff(question, session, reason, answer_id=answer_id,
                        session_id=session_id, tag=meta.get("top_tag"))
