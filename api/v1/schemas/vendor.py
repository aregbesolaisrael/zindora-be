"""
Vendor Schemas
File: api/v1/schemas/vendor.py

Request and response schemas for vendor verification endpoints.
"""

from __future__ import annotations

from typing import Optional, Literal
from pydantic import BaseModel, ConfigDict


# ---------------------------------------------------------------------------
# Vendor request schemas
# ---------------------------------------------------------------------------

class RequestVerificationRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    lga: str
    business_name: Optional[str] = None
    social_platform: Optional[
        Literal["instagram", "facebook", "tiktok", "youtube"]
    ] = None


class ReapplyVerificationRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    lga: str
    business_name: Optional[str] = None
    social_platform: Optional[
        Literal["instagram", "facebook", "tiktok", "youtube"]
    ] = None


# ---------------------------------------------------------------------------
# Admin request schemas
# ---------------------------------------------------------------------------

class ApproveVerificationRequest(BaseModel):
    lga_verified: bool = True
    site_checked: bool = True
    engagement_video_url: Optional[str] = None
    social_platform: Optional[
        Literal["instagram", "facebook", "tiktok", "youtube"]
    ] = None
    agent_notes: Optional[str] = None


class RejectVerificationRequest(BaseModel):
    rejection_reason: str  # Required — non-empty

    @classmethod
    def __get_validators__(cls):
        yield cls._validate

    @classmethod
    def _validate(cls, v):
        if isinstance(v, dict) and not v.get("rejection_reason", "").strip():
            raise ValueError("rejection_reason must not be empty.")
        return v


class AssignAgentRequest(BaseModel):
    agent_id: str
    agent_name: str


# ---------------------------------------------------------------------------
# Admin list item (matches AdminVerificationPage.tsx table columns)
# ---------------------------------------------------------------------------

class VerificationListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    vendor_name: str
    business_name: Optional[str] = None
    lga: Optional[str] = None
    status: str
    requested_at: Optional[str] = None
    agent_assigned: bool
    agent_id: Optional[str] = None


class PaginatedVerificationList(BaseModel):
    items: list[VerificationListItem]
    total: int
    page: int
    page_size: int
    pages: int
