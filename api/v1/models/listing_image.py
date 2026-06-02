"""
Listing Image Model
File: api/v1/models/listing_image.py

Gallery images for a listing. Ordered by display_order; is_primary marks the hero image.
"""

from sqlalchemy import Column, String, Boolean, Integer, ForeignKey
from sqlalchemy.orm import relationship

from api.v1.models.base_model import BaseTableModel


class ListingImage(BaseTableModel):
    __tablename__ = "listing_images"

    listing_id = Column(
        String, ForeignKey("listings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    url = Column(String, nullable=False)
    display_order = Column(Integer, default=0, nullable=False)
    is_primary = Column(Boolean, default=False, nullable=False)

    # Relationship
    listing = relationship("Listing", back_populates="images")
