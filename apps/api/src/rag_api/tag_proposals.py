"""
tag_proposals.py — Đề xuất hashtag (cán bộ tạo, admin duyệt).

Hashtag gắn với phòng ban. Khi admin duyệt, hashtag được thêm vào tags.json
(định nghĩa routing) để dùng chính thức.
JSON-lines tại data/tag_de_xuat.jsonl.
"""

from __future__ import annotations

import re
from typing import Optional

from rag_api import departments as deps
from rag_api.store import JsonlStore, DATA_DIR, now

STORE = JsonlStore(DATA_DIR / "tag_de_xuat.jsonl")
VALID_STATUS = {"cho_duyet", "da_duyet", "tu_choi"}


def _slug(name: str) -> str:
    s = (name or "").strip().lower()
    s = re.sub(r"^#+", "", s)
    s = re.sub(r"[^a-z0-9à-ỹ\s_-]", "", s)
    s = re.sub(r"[\s_]+", "-", s)
    s = re.sub(r"-+", "-", s).strip("-")
    # bỏ dấu tiếng Việt đơn giản cho id
    trans = str.maketrans(
        "àáảãạăằắẳẵặâầấẩẫậđèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵ",
        "aaaaaaaaaaaaaaaaadeeeeeeeeeeeiiiiiooooooooooooooooouuuuuuuuuuuyyyyy",
    )
    s = s.translate(trans)
    s = re.sub(r"[^a-z0-9-]", "", s)
    s = re.sub(r"-+", "-", s).strip("-")
    return s[:48]


def normalize_id(raw: str) -> str:
    raw = (raw or "").strip()
    if not raw:
        return ""
    # nếu người dùng nhập "#hoc-phi" hoặc "hoc phi"
    return _slug(raw)


def propose(*, name: str, phong_ban_id: Optional[str] = None, phong_ban: Optional[str] = None,
            description: Optional[str] = None, user: Optional[str] = None,
            display: Optional[str] = None) -> dict:
    tag_id = normalize_id(name)
    if not tag_id:
        raise ValueError("Tên hashtag không hợp lệ")
    dep = deps.get_department(phong_ban_id) if phong_ban_id else None
    phong_ban_id = (dep or {}).get("id") or (phong_ban_id or "").strip() or None
    phong_ban = (dep or {}).get("name") or (phong_ban or "").strip() or None

    # đã có proposal cùng id + phòng ban?
    existing = STORE.find(lambda r: r.get("tag_id") == tag_id and (r.get("phong_ban_id") or None) == (phong_ban_id or None))
    if existing:
        if existing.get("status") == "tu_choi":
            def _revive(r: dict) -> None:
                r["status"] = "cho_duyet"
                r["name"] = (name or "").strip()[:80]
                r["description"] = (description or r.get("description") or "").strip()[:300] or None
                r["proposed_by"] = user
                r["proposed_display"] = display
                r["updated_at"] = now()
                r["reviewed_by"] = None
                r["reviewed_at"] = None
            return STORE.update(lambda r: r.get("id") == existing["id"], _revive) or existing
        return existing

    rec = {
        "id": __import__("uuid").uuid4().hex[:12],
        "tag_id": tag_id,
        "name": (name or "").strip()[:80],
        "hashtag": f"#{tag_id}",
        "phong_ban_id": phong_ban_id,
        "phong_ban": phong_ban,
        "description": (description or "").strip()[:300] or None,
        "status": "cho_duyet",
        "proposed_by": user,
        "proposed_display": display,
        "reviewed_by": None,
        "created_at": now(),
        "updated_at": None,
        "reviewed_at": None,
    }
    return STORE.append(rec)


def items(status: Optional[str] = None, phong_ban_id: Optional[str] = None, limit: int = 200) -> list[dict]:
    rows = STORE.all()
    if status:
        rows = [r for r in rows if r.get("status") == status]
    if phong_ban_id:
        rows = [r for r in rows if (r.get("phong_ban_id") or None) == phong_ban_id]
    rows.sort(key=lambda r: r.get("created_at") or "", reverse=True)
    return rows[:limit]


def get_by_tag(tag_id: str, phong_ban_id: Optional[str] = None) -> Optional[dict]:
    tag_id = normalize_id(tag_id)
    return STORE.find(lambda r: r.get("tag_id") == tag_id and ((r.get("phong_ban_id") or None) == (phong_ban_id or None)))


def mark_approved(tag_id: str, phong_ban_id: Optional[str], reviewer: Optional[str]) -> Optional[dict]:
    tag_id = normalize_id(tag_id)
    return STORE.update(
        lambda r: r.get("tag_id") == tag_id and (r.get("phong_ban_id") or None) == (phong_ban_id or None) and r.get("status") != "tu_choi",
        lambda r: r.update({"status": "da_duyet", "reviewed_by": reviewer, "reviewed_at": now()}),
    )


def review(proposal_id: str, action: str, reviewer: Optional[str]) -> Optional[dict]:
    if action not in ("duyet", "tu_choi"):
        raise ValueError("action không hợp lệ")
    status = "da_duyet" if action == "duyet" else "tu_choi"
    return STORE.update(
        lambda r: r.get("id") == proposal_id and r.get("status") == "cho_duyet",
        lambda r: r.update({"status": status, "reviewed_by": reviewer, "reviewed_at": now()}),
    )


def pending_for_tag(tag_id: str) -> Optional[dict]:
    tag_id = normalize_id(tag_id)
    return STORE.find(lambda r: r.get("tag_id") == tag_id and r.get("status") == "cho_duyet")
