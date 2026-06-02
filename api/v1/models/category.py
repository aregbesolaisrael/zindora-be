"""
Category Model
File: api/v1/models/category.py

Self-referential category tree (parent → children).
Categories are seeded by admin; vendors pick them during listing creation.
"""

from sqlalchemy import Column, String, Boolean, Integer, ForeignKey
from sqlalchemy.orm import relationship

from api.v1.models.base_model import BaseTableModel


class Category(BaseTableModel):
    __tablename__ = "categories"

    name = Column(String, nullable=False, unique=True, index=True)
    slug = Column(String, nullable=False, unique=True, index=True)

    # Self-referential FK for subcategories
    parent_id = Column(
        String, ForeignKey("categories.id", ondelete="SET NULL"), nullable=True, index=True
    )

    is_active = Column(Boolean, default=True, nullable=False)
    sort_order = Column(Integer, default=0, nullable=False)

    # Relationships
    parent = relationship("Category", remote_side="Category.id", back_populates="children")
    children = relationship("Category", back_populates="parent")
    listings = relationship("Listing", back_populates="category")
