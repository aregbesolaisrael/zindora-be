"""
Admin Audit Log Model
File: api/v1/models/admin_audit_log.py

Immutable log of every admin/moderator action. Never deleted.
"""

from sqlalchemy import Column, String, Text, ForeignKey, JSON
from sqlalchemy.orm import relationship

from api.v1.models.base_model import BaseTableModel


class AdminAuditLog(BaseTableModel):
    __tablename__ = "admin_audit_logs"

    actor_id = Column(
        String, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    # e.g. "listing.reject", "user.suspend", "verification.approve"
    action = Column(String, nullable=False, index=True)

    # "listing" | "user" | "verification" | "category"
    target_type = Column(String, nullable=False, index=True)
    target_id = Column(String, nullable=False, index=True)

    reason = Column(Text, nullable=True)
    metadata_ = Column("metadata", JSON, nullable=True)
    ip_address = Column(String, nullable=True)

    # Relationships
    actor = relationship("User", foreign_keys=[actor_id])
