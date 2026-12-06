"""
departments.py — Danh mục Phòng ban (admin tạo/quản lý).

Dùng cho luồng chuyển tiếp câu hỏi: sinh viên/khách chọn phòng ban để gửi.
JSON-lines tại data/phong_ban.jsonl.
"""

from __future__ import annotations

import re
from typing import Optional

from rag_api.store import JsonlStore, DATA_DIR, now

STORE = JsonlStore(DATA_DIR / "phong_ban.jsonl")

DEFAULTS = [
    {"id": "phong-cong-tac-sinh-vien", "name": "Phòng Công tác sinh viên"},
    {"id": "cong-nghe-thong-tin", "name": "Công nghệ thông tin"},
]


def _slug(name: str) -> str:
    s = (name or "").strip().lower()
    # bỏ dấu đơn giản cho slug
    trans = str.maketrans(
        "àáảãạăằắẳẵặâầấẩẫậđèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵ",
        "aaaaaaaaaaaaaaaaadeeeeeeeeeiiiiooooooooooooooooouuuuuuuuuuuyyyyy",
    )
    s = s.translate(trans)
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s[:64] or "phong-ban"


def _ensure_defaults() -> None:
    if STORE.path.exists():
        return
    for d in DEFAULTS:
        STORE.append({**d, "description": "", "created_at": now()})


def list_departments() -> list[dict]:
    _ensure_defaults()
    rows = STORE.all()
    out = []
    seen: set[str] = set()
    for r in rows:
        did = str(r.get("id") or "").strip()
        name = str(r.get("name") or "").strip()
        if not did or not name or did in seen:
            continue
        seen.add(did)
        out.append({
            "id": did,
            "name": name[:120],
            "description": str(r.get("description") or "")[:500],
            "created_at": r.get("created_at"),
        })
    out.sort(key=lambda x: (x.get("name") or "").lower())
    return out


def get_department(dep_id: str) -> Optional[dict]:
    dep_id = (dep_id or "").strip()
    if not dep_id:
        return None
    return next((d for d in list_departments() if d["id"] == dep_id), None)


def create(name: str, description: str = "") -> dict:
    name = (name or "").strip()
    if not name:
        raise ValueError("Tên phòng ban là bắt buộc")
    dep_id = _slug(name)
    existing = {d["id"] for d in list_departments()}
    base = dep_id
    n = 2
    while dep_id in existing:
        dep_id = f"{base}-{n}"[:64]
        n += 1
    rec = {
        "id": dep_id,
        "name": name[:120],
        "description": (description or "").strip()[:500],
        "created_at": now(),
    }
    STORE.append(rec)
    return rec


def update(dep_id: str, *, name: Optional[str] = None, description: Optional[str] = None) -> Optional[dict]:
    dep_id = (dep_id or "").strip()
    if not dep_id:
        return None

    def _mutate(r: dict) -> None:
        if name is not None:
            n = name.strip()
            if not n:
                raise ValueError("Tên phòng ban là bắt buộc")
            r["name"] = n[:120]
        if description is not None:
            r["description"] = (description or "").strip()[:500]
        r["updated_at"] = now()

    return STORE.update(lambda r: str(r.get("id")) == dep_id, _mutate)


def remove(dep_id: str) -> bool:
    dep_id = (dep_id or "").strip()
    if not dep_id:
        return False
    return STORE.delete(lambda r: str(r.get("id")) == dep_id) > 0
