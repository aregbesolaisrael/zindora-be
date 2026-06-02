"""
Listings Route
File: api/v1/routes/listings_route.py
"""

from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, status, Query
from sqlalchemy.orm import Session

from api.db.database import get_db
from api.utils.jwt_handler import get_current_active_user
from api.utils.success_response import success_response
from api.v1.schemas.listings import ListingCreate, ListingUpdate
from api.v1.services.listing_service import listing_service

listings = APIRouter(prefix="/listings", tags=["Listings"])


# ---------------------------------------------------------------------------
# Public endpoints (no auth required)
# ---------------------------------------------------------------------------

@listings.get("", status_code=status.HTTP_200_OK, summary="Browse and search listings (public)")
def browse_listings(
    q: Optional[str] = Query(None),
    category_id: Optional[str] = Query(None),
    condition: Optional[str] = Query(None, pattern="^(new|used|refurbished)$"),
    min_price: Optional[Decimal] = Query(None, ge=0),
    max_price: Optional[Decimal] = Query(None, ge=0),
    state: Optional[str] = Query(None),
    city: Optional[str] = Query(None),
    sort: str = Query("newest", pattern="^(newest|price_asc|price_desc)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    data = listing_service.list_listings(
        db=db, q=q, category_id=category_id, condition=condition,
        min_price=min_price, max_price=max_price,
        state=state, city=city, sort=sort, page=page, page_size=page_size,
    )
    return success_response(status_code=200, message="Listings retrieved.", data=data)


@listings.get("/favorites", status_code=status.HTTP_200_OK, summary="Get my saved listings")
def get_favorites(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user=Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    data = listing_service.get_favorites(current_user, db, page, page_size)
    return success_response(status_code=200, message="Favorites retrieved.", data=data)


@listings.get("/me", status_code=status.HTTP_200_OK, summary="Get my listings")
def my_listings(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user=Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    data = listing_service.list_my_listings(current_user, db, page, page_size)
    return success_response(status_code=200, message="Your listings retrieved.", data=data)


@listings.get("/{listing_id}", status_code=status.HTTP_200_OK, summary="Get a single listing (public)")
def get_listing(listing_id: str, db: Session = Depends(get_db)):
    data = listing_service.get_listing(listing_id, db)
    return success_response(status_code=200, message="Listing retrieved.", data=data)


# ---------------------------------------------------------------------------
# Auth-required endpoints
# ---------------------------------------------------------------------------

@listings.post("", status_code=status.HTTP_201_CREATED, summary="Create a listing (seller/business)")
def create_listing(
    body: ListingCreate,
    current_user=Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    data = listing_service.create_listing(body.model_dump(), current_user, db)
    return success_response(status_code=201, message="Listing created.", data=data)


@listings.patch("/{listing_id}", status_code=status.HTTP_200_OK, summary="Update a listing")
def update_listing(
    listing_id: str,
    body: ListingUpdate,
    current_user=Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    data = listing_service.update_listing(
        listing_id, body.model_dump(exclude_none=True), current_user, db
    )
    return success_response(status_code=200, message="Listing updated.", data=data)


@listings.delete("/{listing_id}", status_code=status.HTTP_200_OK, summary="Delete (soft) a listing")
def delete_listing(
    listing_id: str,
    current_user=Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    result = listing_service.delete_listing(listing_id, current_user, db)
    return success_response(status_code=200, message=result["message"])


@listings.post("/{listing_id}/publish", status_code=status.HTTP_200_OK, summary="Publish a draft listing")
def publish_listing(
    listing_id: str,
    current_user=Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    data = listing_service.publish_listing(listing_id, current_user, db)
    return success_response(status_code=200, message="Listing published.", data=data)


@listings.post("/{listing_id}/archive", status_code=status.HTTP_200_OK, summary="Archive a listing")
def archive_listing(
    listing_id: str,
    current_user=Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    data = listing_service.archive_listing(listing_id, current_user, db)
    return success_response(status_code=200, message="Listing archived.", data=data)


@listings.post("/{listing_id}/favorite", status_code=status.HTTP_201_CREATED, summary="Save a listing")
def add_favorite(
    listing_id: str,
    current_user=Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    result = listing_service.add_favorite(listing_id, current_user, db)
    return success_response(status_code=201, message=result["message"])


@listings.delete("/{listing_id}/favorite", status_code=status.HTTP_200_OK, summary="Unsave a listing")
def remove_favorite(
    listing_id: str,
    current_user=Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    result = listing_service.remove_favorite(listing_id, current_user, db)
    return success_response(status_code=200, message=result["message"])
