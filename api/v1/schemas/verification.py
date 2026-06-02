"""
Verification Application Schemas
File: api/v1/schemas/verification.py

Request and response schemas for the new vendor verification workflow.
Internal notes and assigned reviewer are never exposed to vendors.
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional, List

from pydantic import BaseModel, ConfigDict, Field, field_validator

from api.utils.youtube import build_video_metadata


# ---------------------------------------------------------------------------
# YouTube video
# ---------------------------------------------------------------------------

class YouTubeVideoCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    original_url: str = Field(..., description="Any valid YouTube URL")
    is_primary: bool = False
    display_order: int = 0

    @field_validator("original_url")
    @classmethod
    def validate_youtube_url(cls, v: str) -> str:
        try:
            build_video_metadata(v)  # Raises ValueError on invalid input
        except ValueError as e:
            raise ValueError(str(e)) from e
        return v


class YouTubeVideoRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    video_id: str
    canonical_url: str
    embed_url: str
    thumbnail_url: Optional[str] = None
    title: Optional[str] = None
    platform: str
    display_order: int
    is_primary: bool
    review_status: str
    is_visible: bool
    created_at: datetime

    @classmethod
    def from_orm_model(cls, video) -> "YouTubeVideoRead":
        return cls(
            id=video.id,
            video_id=video.video_id,
            canonical_url=video.canonical_url,
            embed_url=video.embed_url,
            thumbnail_url=video.thumbnail_url,
            title=video.title,
            platform=video.platform,
            display_order=video.display_order,
            is_primary=video.is_primary,
            review_status=video.review_status.value if hasattr(video.review_status, "value") else video.review_status,
            is_visible=video.is_visible,
            created_at=video.created_at,
        )


class YouTubeVideoPublicRead(BaseModel):
    """Public embed-safe view — only visible=True videos are served this way."""
    model_config = ConfigDict(from_attributes=True)

    id: str
    embed_url: str
    canonical_url: str
    thumbnail_url: Optional[str] = None
    title: Optional[str] = None
    is_primary: bool


# ---------------------------------------------------------------------------
# Status history entry
# ---------------------------------------------------------------------------

class StatusHistoryEntry(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    old_status: Optional[str] = None
    new_status: str
    reason: Optional[str] = None
    created_at: datetime


# ---------------------------------------------------------------------------
# Application — create / update
# ---------------------------------------------------------------------------

class VerificationApplicationCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    lga: str = Field(..., min_length=2)
    business_name: Optional[str] = None
    youtube_urls: List[YouTubeVideoCreate] = Field(
        default_factory=list,
        description="Up to 5 YouTube verification video URLs",
    )

    @field_validator("youtube_urls")
    @classmethod
    def max_five_videos(cls, v):
        if len(v) > 5:
            raise ValueError("A maximum of 5 YouTube verification videos are allowed.")
        # Ensure at most one is_primary
        primaries = [vid for vid in v if vid.is_primary]
        if len(primaries) > 1:
            raise ValueError("Only one video may be designated as is_primary.")
        return v


class VerificationApplicationUpdate(BaseModel):
    """Partial update for draft applications only."""
    model_config = ConfigDict(str_strip_whitespace=True)

    lga: Optional[str] = None
    business_name: Optional[str] = None


class VideoLinksUpdate(BaseModel):
    """Replace the video list on a draft application."""
    youtube_urls: List[YouTubeVideoCreate] = Field(..., max_length=5)

    @field_validator("youtube_urls")
    @classmethod
    def max_five_and_one_primary(cls, v):
        if len(v) > 5:
            raise ValueError("A maximum of 5 YouTube verification videos are allowed.")
        primaries = [vid for vid in v if vid.is_primary]
        if len(primaries) > 1:
            raise ValueError("Only one video may be designated as is_primary.")
        return v


# ---------------------------------------------------------------------------
# Application — vendor-facing read (no internal notes)
# ---------------------------------------------------------------------------

class VerificationApplicationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    vendor_id: str
    status: str
    lga_location: Optional[str] = None
    business_name: Optional[str] = None
    lga_verified: bool
    site_checked: bool
    submitted_at: Optional[datetime] = None
    approved_at: Optional[datetime] = None
    rejected_at: Optional[datetime] = None
    expires_at: Optional[datetime] = None
    rejection_reason: Optional[str] = None
    more_info_request: Optional[str] = None
    application_round: int
    videos: List[YouTubeVideoRead] = []
    status_history: List[StatusHistoryEntry] = []
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_orm_model(cls, app) -> "VerificationApplicationRead":
        return cls(
            id=app.id,
            vendor_id=app.vendor_id,
            status=app.status.value if hasattr(app.status, "value") else app.status,
            lga_location=app.lga_location,
            business_name=app.business_name,
            lga_verified=app.lga_verified,
            site_checked=app.site_checked,
            submitted_at=app.submitted_at,
            approved_at=app.approved_at,
            rejected_at=app.rejected_at,
            expires_at=app.expires_at,
            rejection_reason=app.rejection_reason,
            more_info_request=app.more_info_request,
            application_round=app.application_round,
            videos=[YouTubeVideoRead.from_orm_model(v) for v in app.videos],
            status_history=[StatusHistoryEntry.model_validate(h) for h in app.status_history],
            created_at=app.created_at,
            updated_at=app.updated_at,
        )


# ---------------------------------------------------------------------------
# Application — admin-extended read (includes internal notes + reviewer)
# ---------------------------------------------------------------------------

class VerificationApplicationAdminRead(VerificationApplicationRead):
    internal_notes: Optional[str] = None
    agent_id: Optional[str] = None
    agent_name: Optional[str] = None
    assigned_to: Optional[str] = None

    @classmethod
    def from_orm_model(cls, app) -> "VerificationApplicationAdminRead":  # type: ignore[override]
        base = VerificationApplicationRead.from_orm_model(app)
        return cls(
            **base.model_dump(),
            internal_notes=app.internal_notes,
            agent_id=app.agent_id,
            agent_name=app.agent_name,
            assigned_to=app.assigned_to,
        )


# ---------------------------------------------------------------------------
# Paginated application list
# ---------------------------------------------------------------------------

class PaginatedApplicationList(BaseModel):
    items: List[VerificationApplicationRead]
    total: int
    page: int
    page_size: int
    pages: int
