"""
Vendor Verification Application Model
File: api/v1/models/verification_application.py

Additive replacement for the flat vendor_verifications table.
Supports full state-machine workflow, reapplication rounds, and assigned reviewers.
The old vendor_verifications table is NOT dropped — it remains for existing records.
"""

import enum
from sqlalchemy import (
    Column, String, Boolean, Text, ForeignKey, DateTime, Integer, Enum as SAEnum
)
from sqlalchemy.orm import relationship

from api.v1.models.base_model import BaseTableModel


class ApplicationStatus(str, enum.Enum):
    not_started = "not_started"
    draft = "draft"
    submitted = "submitted"
    under_review = "under_review"
    requires_more_info = "requires_more_info"
    approved = "approved"
    rejected = "rejected"
    suspended = "suspended"
    expired = "expired"


# Valid state-machine transitions: {from_status: [allowed_to_statuses]}
ALLOWED_TRANSITIONS: dict[ApplicationStatus, list[ApplicationStatus]] = {
    ApplicationStatus.draft: [ApplicationStatus.submitted],
    ApplicationStatus.submitted: [
        ApplicationStatus.under_review,
        # Allow direct approve/reject without a manual "move to under_review" step
        ApplicationStatus.approved,
        ApplicationStatus.rejected,
        ApplicationStatus.requires_more_info,
    ],
    ApplicationStatus.under_review: [
        ApplicationStatus.approved,
        ApplicationStatus.rejected,
        ApplicationStatus.requires_more_info,
    ],
    ApplicationStatus.requires_more_info: [ApplicationStatus.submitted],
    ApplicationStatus.approved: [ApplicationStatus.suspended, ApplicationStatus.expired],
    ApplicationStatus.suspended: [ApplicationStatus.approved],
    # Terminal states that can only be exited by reapplication (new row):
    ApplicationStatus.rejected: [],
    ApplicationStatus.expired: [],
    ApplicationStatus.not_started: [ApplicationStatus.draft],
}


class VendorVerificationApplication(BaseTableModel):
    __tablename__ = "vendor_verification_applications"

    vendor_id = Column(
        String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )

    status = Column(
        SAEnum(ApplicationStatus, name="applicationstatus", create_type=True),
        nullable=False,
        default=ApplicationStatus.draft,
        index=True,
    )

    # Application data
    lga_location = Column(String, nullable=True)
    business_name = Column(String, nullable=True)

    # Physical verification outcomes (set by admin)
    lga_verified = Column(Boolean, default=False, nullable=False)
    site_checked = Column(Boolean, default=False, nullable=False)

    # Key timestamps
    submitted_at = Column(DateTime(timezone=True), nullable=True)
    approved_at = Column(DateTime(timezone=True), nullable=True)
    rejected_at = Column(DateTime(timezone=True), nullable=True)
    expires_at = Column(DateTime(timezone=True), nullable=True)

    # Reviewer assignment
    assigned_to = Column(
        String, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    agent_id = Column(String, nullable=True)     # e.g. AGT-1234
    agent_name = Column(String, nullable=True)

    # Decision fields
    rejection_reason = Column(Text, nullable=True)
    more_info_request = Column(Text, nullable=True)  # Message sent to vendor

    # Internal only — never exposed to vendor
    internal_notes = Column(Text, nullable=True)

    # Tracks how many times this vendor has applied
    application_round = Column(Integer, default=1, nullable=False)

    # Relationships
    vendor = relationship("User", foreign_keys=[vendor_id], back_populates="verification_applications")
    reviewer = relationship("User", foreign_keys=[assigned_to])
    status_history = relationship(
        "VendorVerificationStatusHistory",
        back_populates="application",
        cascade="all, delete-orphan",
        order_by="VendorVerificationStatusHistory.created_at",
    )
    videos = relationship(
        "VendorVerificationVideo",
        back_populates="application",
        cascade="all, delete-orphan",
        order_by="VendorVerificationVideo.display_order",
    )
