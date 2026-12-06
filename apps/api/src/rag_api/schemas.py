"""
schemas.py — Pydantic request models của RAG API.

Tách khỏi main.py để route gọn hơn và gom toàn bộ hợp đồng dữ liệu vào một chỗ.
"""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class Params(BaseModel):
    model: Optional[str] = None
    temperature: Optional[float] = Field(None, ge=0.0, le=2.0)
    max_tokens: Optional[int] = Field(None, ge=10, le=4096)
    topk: Optional[int] = Field(None, ge=1, le=10)
    rrf_k: Optional[int] = Field(None, ge=1, le=200)
    tag_boost: Optional[float] = Field(None, ge=0.0, le=5.0)
    margin_ask: Optional[float] = Field(None, ge=0.0, le=1.0)
    score_low: Optional[float] = Field(None, ge=0.0, le=1.0)
    keep_alive: Optional[str] = None
    use_llm: Optional[bool] = True


class AskRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000)
    params: Params = Params()
    force_tag: Optional[str] = Field(
        None,
        description="Tag người dùng chọn thủ công khi câu hỏi mơ hồ "
                    "(bypass quyết định theo ngưỡng, retrieve scoped theo tag này)",
    )
    session_id: Optional[str] = Field(
        None, max_length=64,
        description="Phiên chat hiện tại (để gắn thông báo/handoff về đúng đoạn chat)",
    )


class PreheatRequest(BaseModel):
    model: Optional[str] = None


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=100)
    password: str = Field(..., min_length=1, max_length=200)


class GuestRequest(BaseModel):
    """id riêng của client khách — tách lịch sử/thông báo giữa các client."""
    guest_id: Optional[str] = Field(None, max_length=64)


class ChunkTagsRequest(BaseModel):
    tags: list[str] = Field(..., max_length=10)


class TagDefRequest(BaseModel):
    id: Optional[str] = Field(None, pattern=r"^[a-z0-9-]+$")
    description: Optional[str] = None
    synonyms: Optional[list[str]] = None
    examples: Optional[list[str]] = None

class TagProposalRequest(BaseModel):
    """Cán bộ đề xuất hashtag mới (gắn phòng ban)."""
    name: str = Field(..., min_length=1, max_length=80)
    description: Optional[str] = Field(None, max_length=300)
    phong_ban_id: Optional[str] = Field(None, max_length=64)
    phong_ban: Optional[str] = Field(None, max_length=120)

class TagProposalReviewRequest(BaseModel):
    action: str = Field(..., pattern=r"^(duyet|tu_choi)$")


class FeedbackRequest(BaseModel):
    """Đánh giá câu trả lời — nghiệp vụ 4.0 (kho D4)."""

    answer_id: str = Field(..., min_length=1, max_length=64)
    question: str = Field("", max_length=2000)
    vote: str = Field(..., pattern=r"^(up|down)$")
    so_sao: int = Field(..., ge=1, le=5)
    nhan_xet: Optional[str] = Field(None, max_length=2000)
    answer_preview: Optional[str] = Field(None, max_length=500)
    answer: Optional[str] = Field(None, max_length=8000)
    tag: Optional[str] = Field(None, max_length=64)
    sources: Optional[list[str]] = None


class HistoryItemRequest(BaseModel):
    """1 tin nhắn trong lịch sử — nghiệp vụ 1.0 (kho D1)."""

    session_id: str = Field(..., min_length=1, max_length=64)
    item: dict = Field(..., description="{id, role, content, meta?, done?, error?}")


class HangChoRequest(BaseModel):
    """Chuyển câu hỏi cho cán bộ — nghiệp vụ 3.0 (kho D3)."""

    question: str = Field(..., min_length=1, max_length=2000)
    answer_id: Optional[str] = Field(None, max_length=64)
    session_id: Optional[str] = Field(None, max_length=64)
    tag: Optional[str] = Field(None, max_length=64)
    reason: Optional[str] = Field(None, max_length=300)
    ai_answer: Optional[str] = Field(None, max_length=4000)
    phong_ban_id: Optional[str] = Field(None, max_length=64)
    phong_ban: Optional[str] = Field(None, max_length=120)


class HangChoReplyRequest(BaseModel):
    reply: str = Field(..., min_length=1, max_length=4000)


class DocProposeRequest(BaseModel):
    """Cán bộ đề xuất tài liệu (nghiệp vụ 5.0 / D3)."""

    title: str = Field(..., min_length=1, max_length=200)
    text: str = Field(..., min_length=1, max_length=8000)
    tag: str = Field(..., min_length=1, max_length=64)
    source: Optional[str] = Field(None, max_length=300)
    phong_ban_id: Optional[str] = Field(None, max_length=64)
    phong_ban: Optional[str] = Field(None, max_length=120)


class DocReviewRequest(BaseModel):
    action: str = Field(..., pattern=r"^(duyet|tu_choi)$")
    note: Optional[str] = Field(None, max_length=1000)


class DocUpdateRequest(BaseModel):
    title: Optional[str] = Field(None, min_length=1, max_length=200)
    text: Optional[str] = Field(None, min_length=1, max_length=8000)
    tag: Optional[str] = Field(None, max_length=64)
    source: Optional[str] = Field(None, max_length=300)


class ReviewActionRequest(BaseModel):
    note: Optional[str] = Field(None, max_length=1000)
    edited_answer: Optional[str] = Field(None, max_length=8000)
    huu_ich: bool = True   # cán bộ đánh giá: có đưa lên admin hay không


class ReviewDecideRequest(BaseModel):
    action: str = Field(..., pattern=r"^(duyet|tu_choi)$")
    note: Optional[str] = Field(None, max_length=1000)


class ReviewManualRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000)
    answer: str = Field(..., min_length=1, max_length=8000)
    tag: str = Field(..., min_length=1, max_length=64)


class UserRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    password: str = Field(..., min_length=6, max_length=200)
    role: str = Field(..., pattern=r"^(admin|can_bo|sinh_vien)$")
    display: Optional[str] = Field(None, max_length=80)
    phong_ban_id: Optional[str] = Field(None, max_length=64)
    phong_ban: Optional[str] = Field(None, max_length=120)


class UserPatchRequest(BaseModel):
    display: Optional[str] = Field(None, max_length=80)
    role: Optional[str] = Field(None, pattern=r"^(admin|can_bo|sinh_vien)$")
    password: Optional[str] = Field(None, min_length=6, max_length=200)
    phong_ban_id: Optional[str] = Field(None, max_length=64)
    phong_ban: Optional[str] = Field(None, max_length=120)


class TopicRequest(BaseModel):
    name: Optional[str] = Field(None, max_length=120)
    description: Optional[str] = Field(None, max_length=1000)
    phong_ban: Optional[str] = Field(None, max_length=120)
    tag_id: Optional[str] = Field(None, max_length=64)


class DepartmentRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    description: Optional[str] = Field(None, max_length=500)
