"""
User Schemas
File: api/v1/schemas/user.py

UserRead mirrors the frontend User TypeScript interface exactly.
VendorVerificationRead mirrors VendorVerification + VerificationTimeline interfaces.
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional, Literal
from pydantic import BaseModel, ConfigDict


# ---------------------------------------------------------------------------
# Vendor verification — nested timeline assembled from flat DB columns
# ---------------------------------------------------------------------------

class VerificationTimelineRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    request_submitted: bool
    agent_assigned: bool
    engagement_completed: bool
    under_review: bool


class VendorVerificationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    status: str
    lga_verified: bool
    site_checked: bool
    requested_at: Optional[datetime] = None
    approved_at: Optional[datetime] = None
    rejected_at: Optional[datetime] = None
    lga_location: Optional[str] = None
    agent_id: Optional[str] = None
    agent_name: Optional[str] = None
    engagement_video_url: Optional[str] = None
    social_platform: Optional[str] = None
    rejection_reason: Optional[str] = None
    timeline: Optional[VerificationTimelineRead] = None

    @classmethod
    def from_orm_model(cls, vv) -> "VendorVerificationRead":
        """
        Build from VendorVerification ORM instance, assembling the flat
        timeline_* boolean columns into the nested VerificationTimelineRead.
        """
        return cls(
            status=vv.status.value if hasattr(vv.status, "value") else vv.status,
            lga_verified=vv.lga_verified,
            site_checked=vv.site_checked,
            requested_at=vv.requested_at,
            approved_at=vv.approved_at,
            rejected_at=vv.rejected_at,
            lga_location=vv.lga_location,
            agent_id=vv.agent_id,
            agent_name=vv.agent_name,
            engagement_video_url=vv.engagement_video_url,
            social_platform=(
                vv.social_platform.value
                if vv.social_platform and hasattr(vv.social_platform, "value")
                else vv.social_platform
            ),
            rejection_reason=vv.rejection_reason,
            timeline=VerificationTimelineRead(
                request_submitted=vv.timeline_request_submitted,
                agent_assigned=vv.timeline_agent_assigned,
                engagement_completed=vv.timeline_engagement_completed,
                under_review=vv.timeline_under_review,
            ),
        )


# ---------------------------------------------------------------------------
# User read schema — maps 1:1 to the frontend User TypeScript interface
# Frontend field mapping:
#   name        → full_name
#   verified    → is_verified
#   memberSince → created_at
#   userType    → user_type
# ---------------------------------------------------------------------------

class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str                           # UUID string (PK stored as String)
    email: str
    full_name: str                    # Frontend: name
    phone: Optional[str] = None
    avatar_url: Optional[str] = None
    is_active: bool
    is_verified: bool                 # Frontend: verified
    user_type: str                    # buyer | seller | business
    system_role: str                  # user | moderator | admin
    business_name: Optional[str] = None
    lga: Optional[str] = None
    rating: Optional[float] = None
    review_count: int = 0
    created_at: datetime              # Frontend: memberSince
    verification: Optional[VendorVerificationRead] = None

    @classmethod
    def from_orm_model(cls, user) -> "UserRead":
        """
        Build UserRead from User ORM instance, composing VendorVerificationRead
        from the linked vendor_verification relationship.
        """
        verification = None
        if user.vendor_verification is not None:
            verification = VendorVerificationRead.from_orm_model(
                user.vendor_verification
            )
        return cls(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            phone=user.phone,
            avatar_url=user.avatar_url,
            is_active=user.is_active,
            is_verified=user.is_verified,
            user_type=user.user_type.value if hasattr(user.user_type, "value") else user.user_type,
            system_role=user.system_role.value if hasattr(user.system_role, "value") else user.system_role,
            business_name=user.business_name,
            lga=user.lga,
            rating=user.rating,
            review_count=user.review_count or 0,
            created_at=user.created_at,
            verification=verification,
        )


# ---------------------------------------------------------------------------
# User update schema
# ---------------------------------------------------------------------------

class UserUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    full_name: Optional[str] = None
    phone: Optional[str] = None
    avatar_url: Optional[str] = None
    business_name: Optional[str] = None
    lga: Optional[str] = None


# ---------------------------------------------------------------------------
# Token response — returned by login, refresh, and OAuth callbacks
# ---------------------------------------------------------------------------

class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    user: UserRead
