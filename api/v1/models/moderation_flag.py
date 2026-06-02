"""
Moderation Flag Model
File: api/v1/models/moderation_flag.py

Flags raised against users or listings (by admins, moderators, or the system).
"""

from sqlalchemy import Column, String, Boolean, Text, ForeignKey, DateTime
from sqlalchemy.orm import relationship

from api.v1.models.base_model import BaseTableModel


class ModerationFlag(BaseTableModel):
    __tablename__ = "moderation_flags"

    # Who raised the flag (nullable — allows system-generated flags)
    flagged_by = Column(
        String, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )

    # What was flagged
    target_type = Column(String, nullable=False, index=True)   # "listing" | "user"
    target_id = Column(String, nullable=False, index=True)
    reason = Column(String, nullable=False)
    notes = Column(Text, nullable=True)

    # Resolution
    resolved = Column(Boolean, default=False, nullable=False, index=True)
    resolved_by = Column(
        String, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    resolved_at = Column(DateTime(timezone=True), nullable=True)

    # Relationships
    flagger = relationship("User", foreign_keys=[flagged_by])
    resolver = relationship("User", foreign_keys=[resolved_by])
