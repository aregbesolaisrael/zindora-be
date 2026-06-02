"""
Token Blacklist Model
File: api/v1/models/token_blacklist.py

Stores revoked JWT IDs (jti) for refresh tokens.
Uses JTI instead of full token string for constant-time lookup and smaller storage.
"""

from sqlalchemy import Column, String, DateTime, ForeignKey
from sqlalchemy.orm import relationship

from api.v1.models.base_model import BaseTableModel


class TokenBlacklist(BaseTableModel):
    """Blacklisted JWT refresh token JTIs — checked on every token refresh."""

    __tablename__ = "token_blacklist"

    token_jti = Column(String, unique=True, index=True, nullable=False)
    user_id = Column(String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    revoked_at = Column(DateTime(timezone=True), nullable=True)

    # Relationships
    user = relationship("User", back_populates="token_blacklist")
