"""
Favorite Listing Model
File: api/v1/models/favorite_listing.py

Buyer ↔ Listing many-to-many via explicit join table.
Unique constraint prevents duplicate saves.
"""

from sqlalchemy import Column, String, ForeignKey, UniqueConstraint
from sqlalchemy.orm import relationship

from api.v1.models.base_model import BaseTableModel


class FavoriteListing(BaseTableModel):
    __tablename__ = "favorite_listings"

    __table_args__ = (
        UniqueConstraint("user_id", "listing_id", name="uq_favorite_user_listing"),
    )

    user_id = Column(
        String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    listing_id = Column(
        String, ForeignKey("listings.id", ondelete="CASCADE"), nullable=False, index=True
    )

    # Relationships
    user = relationship("User", back_populates="favorites")
    listing = relationship("Listing", back_populates="favorites")
