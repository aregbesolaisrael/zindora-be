"""
Vendor Profile Model
File: api/v1/models/vendor_profile.py

One-to-one extension of User for seller/business accounts.
Holds all public-facing storefront data separated from auth/identity fields.
"""

from sqlalchemy import Column, String, Boolean, Text, ForeignKey
from sqlalchemy.orm import relationship

from api.v1.models.base_model import BaseTableModel


class VendorProfile(BaseTableModel):
    __tablename__ = "vendor_profiles"

    vendor_id = Column(
        String,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )

    # Public identity
    display_name = Column(String, nullable=True)
    bio = Column(Text, nullable=True)
    cover_url = Column(String, nullable=True)       # Banner / hero image

    # Location summary (display-only; not used for matching)
    state = Column(String, nullable=True)
    city = Column(String, nullable=True)

    # Social links (optional)
    website = Column(String, nullable=True)
    instagram_url = Column(String, nullable=True)
    facebook_url = Column(String, nullable=True)
    tiktok_url = Column(String, nullable=True)

    # Contact privacy — if False, business contact details are hidden publicly
    show_contact = Column(Boolean, default=False, nullable=False)
    business_phone = Column(String, nullable=True)  # Shown only if show_contact=True

    # Visibility
    is_public = Column(Boolean, default=True, nullable=False)

    # Denormalised counters (updated transactionally by listing service)
    listing_count = Column(String, default="0", nullable=False)  # Stored as string, cast in service

    # Relationship back to User
    user = relationship("User", back_populates="vendor_profile")
