"""
history.py — Lịch sử câu hỏi/đáp (nghiệp vụ 1.0 / kho D1).

JSON-lines tại data/lich_su.json — 1 dòng = 1 tin nhắn.
Lưu phía server, theo username trong token (guest = `khach_<guest_id>` riêng từng client).
Không cần DB 13 bảng; migrate sang CAU_HOI/CAU_TRA_LOI sau này chỉ cần
đổi lớp lưu này.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any, Optional

from rag_api.store import JsonlStore, DATA_DIR, now

STORE = JsonlStore(DATA_DIR / "lich_su.json")

# meta.prompt / system_prompt rất dài, không cần cho UI → đừng lưu
_DROP_META_KEYS = ("prompt", "system_prompt")


def _trim(obj: Any) -> Any:
    """Bỏ meta prompt/system_prompt để file không phình."""
    if isinstance(obj, dict):
        return {
            k: _trim(v)
            for k, v in obj.items()
            if k not in _DROP_META_KEYS
        }
    if isinstance(obj, list):
        return [_trim(v) for v in obj]
    return obj


def save_item(user: str, session_id: str, item: dict) -> dict:
    """Lưu 1 tin nhắn. Ghi đè message_id trùng (upsert)."""
    mid = str(item.get("id") or "")[:64]
    if not mid:
        raise ValueError("item.id là bắt buộc")
    sid = str(session_id)[:64]
    if not sid:
        raise ValueError("session_id là bắt buộc")

    rec = {
        "user": user,
        "session_id": sid,
        "id": mid,
        "role": item.get("role"),
        "content": item.get("content") or "",
        "question": item.get("question"),
        "meta": _trim(item.get("meta")),
        "done": _trim(item.get("done")),
        "error": item.get("error"),
        "created_at": now(),
    }

    return STORE.upsert(
        lambda r: (r.get("user") == user
                   and r.get("session_id") == sid
                   and r.get("id") == mid),
        rec,
    )


def sessions(user: str, limit: int = 50) -> list[dict]:
    """Danh sách phiên của user — mới nhất trước."""
    rows = [r for r in STORE.all() if r.get("user") == user]

    grouped: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        grouped[r.get("session_id", "")].append(r)

    out: list[dict] = []
    for sid, msgs in grouped.items():
        if not sid:
            continue
        first_q = next(
            (m for m in msgs if m.get("role") == "user"), None
        )
        out.append({
            "session_id": sid,
            "preview": (first_q or {}).get("content", "")[:160],
            "n_messages": len(msgs),
            "updated_at": max((m.get("created_at") or "" for m in msgs),
                              default=""),
        })
    out.sort(key=lambda x: x["updated_at"], reverse=True)
    return out[:limit]


def load(user: str, session_id: str) -> list[dict]:
    """Tin nhắn của 1 phiên, theo thứ tự lưu."""
    rows = STORE.all()
    return [
        {"id": r.get("id"), "role": r.get("role"),
         "content": r.get("content") or "", "question": r.get("question"),
         "meta": r.get("meta"), "done": r.get("done"),
         "error": r.get("error")}
        for r in rows
        if r.get("user") == user and r.get("session_id") == session_id
    ]


def delete(user: str, session_id: str) -> int:
    return STORE.delete(
        lambda r: r.get("user") == user and r.get("session_id") == session_id
    )


def stats() -> dict:
    """Tổng quan cho admin (báo cáo 6.0)."""
    rows = STORE.all()
    users = {r.get("user") for r in rows}
    return {"n_messages": len(rows),
            "n_sessions": len({r.get("session_id") for r in rows}),
            "n_users": len(users)}


def has(user: Optional[str], session_id: str) -> bool:
    if not user:
        return False
    return STORE.find(
        lambda r: r.get("user") == user and r.get("session_id") == session_id
    ) is not None
