"""
Vendor Profile Schemas
File: api/v1/schemas/vendor_profile.py

Public storefront view vs private/owner view.
Public view omits contact fields unless show_contact=True.
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict


# ---------------------------------------------------------------------------
# Update (owner only)
# ---------------------------------------------------------------------------

class VendorProfileUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    display_name: Optional[str] = None
    bio: Optional[str] = None
    cover_url: Optional[str] = None
    state: Optional[str] = None
    city: Optional[str] = None
    website: Optional[str] = None
    instagram_url: Optional[str] = None
    facebook_url: Optional[str] = None
    tiktok_url: Optional[str] = None
    show_contact: Optional[bool] = None
    business_phone: Optional[str] = None
    is_public: Optional[bool] = None


# ---------------------------------------------------------------------------
# Public read — safe for unauthenticated callers
# ---------------------------------------------------------------------------

class VendorProfilePublicRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    vendor_id: str
    display_name: Optional[str] = None
    bio: Optional[str] = None
    cover_url: Optional[str] = None
    avatar_url: Optional[str] = None       # From User.avatar_url
    state: Optional[str] = None
    city: Optional[str] = None
    website: Optional[str] = None
    instagram_url: Optional[str] = None
    facebook_url: Optional[str] = None
    tiktok_url: Optional[str] = None
    # Contact — only exposed when show_contact=True
    business_phone: Optional[str] = None
    # Trust indicators
    is_verified: bool = False              # From User.is_verified
    listing_count: int = 0
    member_since: Optional[datetime] = None  # From User.created_at

    @classmethod
    def from_orm_model(cls, profile, user) -> "VendorProfilePublicRead":
        return cls(
            vendor_id=profile.vendor_id,
            display_name=profile.display_name or user.full_name,
            bio=profile.bio,
            cover_url=profile.cover_url,
            avatar_url=user.avatar_url,
            state=profile.state,
            city=profile.city,
            website=profile.website,
            instagram_url=profile.instagram_url,
            facebook_url=profile.facebook_url,
            tiktok_url=profile.tiktok_url,
            business_phone=profile.business_phone if profile.show_contact else None,
            is_verified=user.is_verified,
            listing_count=int(profile.listing_count or 0),
            member_since=user.created_at,
        )


# ---------------------------------------------------------------------------
# Private read — owner's own profile
# ---------------------------------------------------------------------------

class VendorProfilePrivateRead(VendorProfilePublicRead):
    show_contact: bool = False
    is_public: bool = True
    business_name: Optional[str] = None    # From User.business_name

    @classmethod
    def from_orm_model(cls, profile, user) -> "VendorProfilePrivateRead":  # type: ignore[override]
        base = VendorProfilePublicRead.from_orm_model(profile, user)
        return cls(
            **base.model_dump(),
            # Override to always show contact in private view
            business_phone=profile.business_phone,
            show_contact=profile.show_contact,
            is_public=profile.is_public,
            business_name=user.business_name,
        )
