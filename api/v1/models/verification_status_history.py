"""
Vendor Verification Status History Model
File: api/v1/models/verification_status_history.py

Immutable audit trail — one row per status transition on a verification application.
"""

from sqlalchemy import Column, String, Text, ForeignKey
from sqlalchemy.orm import relationship

from api.v1.models.base_model import BaseTableModel


class VendorVerificationStatusHistory(BaseTableModel):
    __tablename__ = "vendor_verification_status_history"

    application_id = Column(
        String,
        ForeignKey("vendor_verification_applications.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    old_status = Column(String, nullable=True)    # Null on first record (initial creation)
    new_status = Column(String, nullable=False)
    changed_by = Column(
        String, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reason = Column(Text, nullable=True)

    # Relationships
    application = relationship(
        "VendorVerificationApplication", back_populates="status_history"
    )
    actor = relationship("User", foreign_keys=[changed_by])
