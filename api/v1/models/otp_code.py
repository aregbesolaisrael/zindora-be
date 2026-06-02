"""
OTP Code Model
File: api/v1/models/otp_code.py

Supports OTPVerificationPage.tsx:
  - 6-digit numeric code
  - 10-minute TTL
  - 5-attempt lockout
  - Re-send after 60 seconds (enforced by rate limiter on the endpoint)
"""

import enum
from sqlalchemy import Column, String, DateTime, Boolean, Integer, ForeignKey, Enum as SAEnum
from sqlalchemy.orm import relationship

from api.v1.models.base_model import BaseTableModel


class OTPPurpose(str, enum.Enum):
    email_verification = "email_verification"
    phone_verification = "phone_verification"
    login_2fa = "login_2fa"


class OTPCode(BaseTableModel):
    """One-time password codes — hashed with bcrypt, 10-min TTL, max 5 attempts."""

    __tablename__ = "otp_codes"

    # user_id is nullable for pre-registration OTPs (email not yet in DB)
    user_id = Column(
        String, ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    email = Column(String, index=True, nullable=False)
    code_hash = Column(String, nullable=False)         # bcrypt hash of the 6-digit code

    purpose = Column(
        SAEnum(OTPPurpose, name="otppurpose", create_type=True),
        nullable=False,
    )

    expires_at = Column(DateTime(timezone=True), nullable=False)
    used = Column(Boolean, default=False)
    attempt_count = Column(Integer, default=0)         # Invalidate after 5 failed attempts

    # Relationships
    user = relationship("User", back_populates="otp_codes")
