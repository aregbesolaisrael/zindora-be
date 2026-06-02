"""
Vendor Verification Model
File: api/v1/models/vendor_verification.py

Maps 1:1 to VendorVerification TypeScript interface used by:
  - VendorVerificationPage.tsx  (vendor's 4-step timeline view)
  - AdminVerificationPage.tsx   (admin panel with approve/reject/assign-agent)
"""

import enum
from sqlalchemy import (
    Column, String, Boolean, DateTime, Text, ForeignKey, Enum as SAEnum
)
from sqlalchemy.orm import relationship

from api.v1.models.base_model import BaseTableModel


class VerificationStatus(str, enum.Enum):
    not_requested = "not_requested"
    pending = "pending"
    approved = "approved"
    rejected = "rejected"
    expired = "expired"
    revoked = "revoked"


class SocialPlatform(str, enum.Enum):
    instagram = "instagram"
    facebook = "facebook"
    tiktok = "tiktok"
    youtube = "youtube"


class VendorVerification(BaseTableModel):
    """
    Vendor verification request — one-to-one with User.
    Timeline columns are flat booleans (not a nested object) for simpler DB queries;
    the schema layer assembles them into the nested VerificationTimelineRead shape.
    """

    __tablename__ = "vendor_verifications"

    vendor_id = Column(
        String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True
    )

    status = Column(
        SAEnum(VerificationStatus, name="verificationstatus", create_type=True),
        nullable=False,
        default=VerificationStatus.not_requested,
    )

    # Physical verification flags
    lga_verified = Column(Boolean, default=False)
    site_checked = Column(Boolean, default=False)

    # Key timestamps
    requested_at = Column(DateTime(timezone=True), nullable=True)
    approved_at = Column(DateTime(timezone=True), nullable=True)
    rejected_at = Column(DateTime(timezone=True), nullable=True)

    # Location & agent
    lga_location = Column(String, nullable=True)
    agent_id = Column(String, nullable=True)           # e.g. AGT-1234
    agent_name = Column(String, nullable=True)

    # Engagement evidence
    engagement_video_url = Column(String, nullable=True)
    social_platform = Column(
        SAEnum(SocialPlatform, name="socialplatform", create_type=True),
        nullable=True,
    )

    # Rejection / notes
    rejection_reason = Column(Text, nullable=True)
    agent_notes = Column(Text, nullable=True)

    # Timeline — flat booleans, assembled into nested shape by schema
    timeline_request_submitted = Column(Boolean, default=False)
    timeline_agent_assigned = Column(Boolean, default=False)
    timeline_engagement_completed = Column(Boolean, default=False)
    timeline_under_review = Column(Boolean, default=False)

    # Relationship
    vendor = relationship("User", back_populates="vendor_verification")
