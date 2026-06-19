"""
Admin Schemas
File: api/v1/schemas/admin.py

Request and response schemas for admin-only endpoints.
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional, Any

from pydantic import BaseModel, ConfigDict, Field


# ---------------------------------------------------------------------------
# Verification moderation actions
# ---------------------------------------------------------------------------

class ApproveApplicationRequest(BaseModel):
    lga_verified: bool = False
    site_checked: bool = False
    engagement_video_url: Optional[str] = None
    social_platform: Optional[str] = None
    agent_notes: Optional[str] = None
    internal_notes: Optional[str] = None


class RejectApplicationRequest(BaseModel):
    rejection_reason: str = Field(..., min_length=1)
    internal_notes: Optional[str] = None


class RequestMoreInfoRequest(BaseModel):
    message: str = Field(..., min_length=10, description="Message sent to vendor")
    internal_notes: Optional[str] = None


class AssignReviewerRequest(BaseModel):
    agent_id: str
    agent_name: Optional[str] = None
    assigned_to: Optional[str] = None


class SuspendVendorRequest(BaseModel):
    reason: str = Field(..., min_length=5)
    internal_notes: Optional[str] = None


# ---------------------------------------------------------------------------
# User moderation actions
# ---------------------------------------------------------------------------

class UpdateUserStatusRequest(BaseModel):
    is_active: bool


class FlagRequest(BaseModel):
    reason: str = Field(..., min_length=5)
    notes: Optional[str] = None


class ResolveFlagRequest(BaseModel):
    notes: Optional[str] = None


# ---------------------------------------------------------------------------
# Listing moderation
# ---------------------------------------------------------------------------

class ModerateListingRequest(BaseModel):
    status: str = Field(
        ...,
        pattern="^(active|rejected|archived|paused)$",
        description="New listing status set by moderator",
    )
    reason: Optional[str] = None


# ---------------------------------------------------------------------------
# Audit log read
# ---------------------------------------------------------------------------

class AuditLogRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    actor_id: Optional[str] = None
    action: str
    target_type: str
    target_id: str
    reason: Optional[str] = None
    ip_address: Optional[str] = None
    created_at: datetime


class PaginatedAuditLogs(BaseModel):
    items: list[AuditLogRead]
    total: int
    page: int
    page_size: int
    pages: int


# ---------------------------------------------------------------------------
# Moderation flag read
# ---------------------------------------------------------------------------

class ModerationFlagRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    flagged_by: Optional[str] = None
    target_type: str
    target_id: str
    reason: str
    notes: Optional[str] = None
    resolved: bool
    resolved_by: Optional[str] = None
    resolved_at: Optional[datetime] = None
    created_at: datetime
