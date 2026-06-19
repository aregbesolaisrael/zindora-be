"""
Models Package
File: api/v1/models/__init__.py

All models imported here so that:
  1. Alembic env.py (from api.v1.models import *) picks up all tables for autogenerate.
  2. Relationship back-references resolve correctly at import time.
"""

# Auth / identity
from api.v1.models.base_model import BaseTableModel
from api.v1.models.user import User, UserType, SystemRole, OAuthProvider
from api.v1.models.token_blacklist import TokenBlacklist
from api.v1.models.otp_code import OTPCode, OTPPurpose

# Legacy verification (kept for backwards compat)
from api.v1.models.vendor_verification import (
    VendorVerification,
    VerificationStatus,
    SocialPlatform,
)

# Marketplace core
from api.v1.models.category import Category
from api.v1.models.vendor_profile import VendorProfile
from api.v1.models.listing import Listing, ListingCondition, ListingStatus
from api.v1.models.listing_image import ListingImage
from api.v1.models.favorite_listing import FavoriteListing

# Verification workflow (new)
from api.v1.models.verification_application import (
    VendorVerificationApplication,
    ApplicationStatus,
    ALLOWED_TRANSITIONS,
)
from api.v1.models.verification_status_history import VendorVerificationStatusHistory
from api.v1.models.verification_video import VendorVerificationVideo, VideoReviewStatus

# Moderation / admin
from api.v1.models.admin_audit_log import AdminAuditLog
from api.v1.models.moderation_flag import ModerationFlag

# Chat
from api.v1.models.chat import ChatRoom, ChatMessage



__all__ = [
    # Auth
    "BaseTableModel",
    "User",
    "UserType",
    "SystemRole",
    "OAuthProvider",
    "TokenBlacklist",
    "OTPCode",
    "OTPPurpose",
    # Legacy verification
    "VendorVerification",
    "VerificationStatus",
    "SocialPlatform",
    # Marketplace core
    "Category",
    "VendorProfile",
    "Listing",
    "ListingCondition",
    "ListingStatus",
    "ListingImage",
    "FavoriteListing",
    # Verification workflow (new)
    "VendorVerificationApplication",
    "ApplicationStatus",
    "ALLOWED_TRANSITIONS",
    "VendorVerificationStatusHistory",
    "VendorVerificationVideo",
    "VideoReviewStatus",
    # Moderation
    "AdminAuditLog",
    "ModerationFlag",
    # Chat
    "ChatRoom",
    "ChatMessage",
]
