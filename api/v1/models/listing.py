"""
Listing Model
File: api/v1/models/listing.py

Core marketplace entity. Supports soft-delete, status workflow, and location fields.
"""

import enum
from sqlalchemy import (
    Column, String, Boolean, Text, ForeignKey, Integer,
    DateTime, Numeric, Enum as SAEnum
)
from sqlalchemy.orm import relationship

from api.v1.models.base_model import BaseTableModel


class ListingCondition(str, enum.Enum):
    new = "new"
    used = "used"
    refurbished = "refurbished"


class ListingStatus(str, enum.Enum):
    draft = "draft"
    pending_review = "pending_review"
    active = "active"
    sold = "sold"
    paused = "paused"
    rejected = "rejected"
    archived = "archived"


class Listing(BaseTableModel):
    __tablename__ = "listings"

    # Ownership
    vendor_id = Column(
        String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    category_id = Column(
        String, ForeignKey("categories.id", ondelete="SET NULL"), nullable=True, index=True
    )

    # Core fields
    title = Column(String, nullable=False, index=True)
    slug = Column(String, nullable=False, unique=True, index=True)
    description = Column(Text, nullable=True)

    # Pricing
    price = Column(Numeric(12, 2), nullable=False)
    currency = Column(String, default="NGN", nullable=False)

    # Product attributes
    condition = Column(
        SAEnum(ListingCondition, name="listingcondition", create_type=True),
        nullable=False,
        default=ListingCondition.new,
    )
    quantity = Column(Integer, nullable=True)

    # Location
    state = Column(String, nullable=True)
    city = Column(String, nullable=True)
    lga = Column(String, nullable=True)
    address_visible = Column(Boolean, default=False, nullable=False)

    # Workflow status
    status = Column(
        SAEnum(ListingStatus, name="listingstatus", create_type=True),
        nullable=False,
        default=ListingStatus.active,
        index=True,
    )

    # Visibility / features
    is_featured = Column(Boolean, default=False, nullable=False)
    is_public = Column(Boolean, default=True, nullable=False, index=True)
    thumbnail_url = Column(String, nullable=True)

    # Engagement
    view_count = Column(Integer, default=0, nullable=False)

    # Soft-delete — null means not deleted
    deleted_at = Column(DateTime(timezone=True), nullable=True)

    # Relationships
    vendor = relationship("User", back_populates="listings")
    category = relationship("Category", back_populates="listings")
    images = relationship(
        "ListingImage", back_populates="listing", cascade="all, delete-orphan",
        order_by="ListingImage.display_order"
    )
    favorites = relationship(
        "FavoriteListing", back_populates="listing", cascade="all, delete-orphan"
    )
    chat_rooms = relationship(
        "ChatRoom", back_populates="listing"
    )
