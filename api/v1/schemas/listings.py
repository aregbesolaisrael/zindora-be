"""
Listing Schemas
File: api/v1/schemas/listings.py

Request and response schemas for listing endpoints.
Public schemas never expose internal moderation fields.
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional, List
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator


# ---------------------------------------------------------------------------
# Listing Image
# ---------------------------------------------------------------------------

class ListingImageRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    url: str
    display_order: int
    is_primary: bool


# ---------------------------------------------------------------------------
# Listing — create / update
# ---------------------------------------------------------------------------

class ListingCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    title: str = Field(..., min_length=3, max_length=200)
    description: Optional[str] = None
    category_id: Optional[str] = None
    price: Decimal = Field(..., gt=0, decimal_places=2)
    currency: str = Field(default="NGN", max_length=10)
    condition: str = Field(..., pattern="^(new|used|refurbished)$")
    quantity: Optional[int] = Field(None, ge=1)
    state: Optional[str] = None
    city: Optional[str] = None
    lga: Optional[str] = None
    address_visible: bool = False
    thumbnail_url: Optional[str] = None
    image_urls: Optional[List[str]] = Field(default_factory=list)
    publish: bool = False


class ListingUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    title: Optional[str] = Field(None, min_length=3, max_length=200)
    description: Optional[str] = None
    category_id: Optional[str] = None
    price: Optional[Decimal] = Field(None, gt=0, decimal_places=2)
    currency: Optional[str] = None
    condition: Optional[str] = Field(None, pattern="^(new|used|refurbished)$")
    quantity: Optional[int] = Field(None, ge=0)
    state: Optional[str] = None
    city: Optional[str] = None
    lga: Optional[str] = None
    address_visible: Optional[bool] = None
    thumbnail_url: Optional[str] = None
    is_public: Optional[bool] = None


class ListingImageAttachRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    image_urls: List[str] = Field(..., min_length=1)


class ListingImageReorderRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    image_ids: List[str] = Field(..., min_length=1)


# ---------------------------------------------------------------------------
# Listing — public read (vendor-facing and buyer-facing)
# ---------------------------------------------------------------------------

class ListingRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    vendor_id: str
    vendor_name: Optional[str] = None          # Denormalised from User.full_name
    vendor_business_name: Optional[str] = None
    category_id: Optional[str] = None
    category_name: Optional[str] = None
    title: str
    slug: str
    description: Optional[str] = None
    price: Decimal
    currency: str
    condition: str
    quantity: Optional[int] = None
    state: Optional[str] = None
    city: Optional[str] = None
    lga: Optional[str] = None
    status: str
    is_featured: bool
    is_public: bool
    thumbnail_url: Optional[str] = None
    view_count: int
    images: List[ListingImageRead] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_orm_model(cls, listing, vendor=None, category=None, images=None) -> "ListingRead":
        # Use pre-fetched images if provided; fall back to ORM relationship
        # (which may fail with DetachedInstanceError on detached instances)
        imgs = images if images is not None else listing.images
        return cls(
            id=listing.id,
            vendor_id=listing.vendor_id,
            vendor_name=vendor.full_name if vendor else None,
            vendor_business_name=vendor.business_name if vendor else None,
            category_id=listing.category_id,
            category_name=category.name if category else None,
            title=listing.title,
            slug=listing.slug,
            description=listing.description,
            price=listing.price,
            currency=listing.currency,
            condition=listing.condition.value if hasattr(listing.condition, "value") else listing.condition,
            quantity=listing.quantity,
            state=listing.state,
            city=listing.city,
            lga=listing.lga,
            status=listing.status.value if hasattr(listing.status, "value") else listing.status,
            is_featured=listing.is_featured,
            is_public=listing.is_public,
            thumbnail_url=listing.thumbnail_url or (imgs[0].url if imgs else None),
            view_count=listing.view_count,
            images=[ListingImageRead.model_validate(img) for img in imgs],
            created_at=listing.created_at,
            updated_at=listing.updated_at,
        )


# ---------------------------------------------------------------------------
# Listing — admin-extended read (includes moderation state)
# ---------------------------------------------------------------------------

class ListingAdminRead(ListingRead):
    deleted_at: Optional[datetime] = None

    @classmethod
    def from_orm_model(cls, listing, vendor=None, category=None) -> "ListingAdminRead":  # type: ignore[override]
        base = ListingRead.from_orm_model(listing, vendor, category)
        return cls(**base.model_dump(), deleted_at=listing.deleted_at)


# ---------------------------------------------------------------------------
# Paginated list wrapper
# ---------------------------------------------------------------------------

class PaginatedListingList(BaseModel):
    items: List[ListingRead]
    total: int
    page: int
    page_size: int
    pages: int
