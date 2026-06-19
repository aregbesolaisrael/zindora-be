"""
Listings Route
File: api/v1/routes/listings_route.py
"""

import os
from decimal import Decimal
from typing import Optional, List

from fastapi import APIRouter, Depends, status, Query, Request, File, UploadFile, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from api.db.database import get_db
from api.utils.files import save_upload_to_local_media
from api.utils.jwt_handler import get_current_active_user, verify_token
from api.utils.success_response import success_response
from api.v1.schemas.listings import (
    ListingCreate,
    ListingUpdate,
    ListingImageAttachRequest,
    ListingImageReorderRequest,
)
from api.v1.services.listing_service import listing_service

listings = APIRouter(prefix="/listings", tags=["Listings"])
optional_bearer = HTTPBearer(auto_error=False)
ALLOWED_IMAGE_EXTENSIONS = {"jpg", "jpeg", "png", "webp", "gif"}


def _get_optional_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(optional_bearer),
    db: Session = Depends(get_db),
):
    if credentials is None:
        return None

    from api.v1.models.user import User

    payload = verify_token(credentials.credentials)
    user_id = payload.get("user_id")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is deactivated.",
            headers={"X-Error-Code": "ACCOUNT_DEACTIVATED"},
        )
    return user


def _store_uploaded_image(request: Request, file: UploadFile) -> str:
    file_path = save_upload_to_local_media(file, allowed_extensions=list(ALLOWED_IMAGE_EXTENSIONS))
    filename = os.path.basename(file_path)
    base_url = str(request.base_url).rstrip("/")
    return f"{base_url}/media/{filename}"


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


@listings.get("/featured", status_code=status.HTTP_200_OK, summary="Browse featured listings (public)")
def featured_listings(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    data = listing_service.list_featured_listings(db=db, page=page, page_size=page_size)
    return success_response(status_code=200, message="Featured listings retrieved.", data=data)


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


@listings.get("/{listing_id}/images", status_code=status.HTTP_200_OK, summary="Get listing images")
def get_listing_images(
    listing_id: str,
    current_user=Depends(_get_optional_current_user),
    db: Session = Depends(get_db),
):
    data = listing_service.get_listing_images(listing_id, current_user, db)
    return success_response(status_code=200, message="Listing images retrieved.", data=data)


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


@listings.post("/{listing_id}/pause", status_code=status.HTTP_200_OK, summary="Pause a listing")
def pause_listing(
    listing_id: str,
    current_user=Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    data = listing_service.pause_listing(listing_id, current_user, db)
    return success_response(status_code=200, message="Listing paused.", data=data)


@listings.post("/{listing_id}/resume", status_code=status.HTTP_200_OK, summary="Resume a paused listing")
def resume_listing(
    listing_id: str,
    current_user=Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    data = listing_service.resume_listing(listing_id, current_user, db)
    return success_response(status_code=200, message="Listing resumed.", data=data)


@listings.post("/{listing_id}/mark-sold", status_code=status.HTTP_200_OK, summary="Mark a listing as sold")
def mark_listing_sold(
    listing_id: str,
    current_user=Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    data = listing_service.mark_listing_sold(listing_id, current_user, db)
    return success_response(status_code=200, message="Listing marked as sold.", data=data)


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


@listings.post("/{listing_id}/images", status_code=status.HTTP_201_CREATED, summary="Upload images for a listing")
async def upload_listing_images(
    listing_id: str,
    request: Request,
    files: List[UploadFile] = File(...),
    current_user=Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    image_urls = []
    for file in files:
        image_urls.append(_store_uploaded_image(request, file))

    data = listing_service.attach_listing_images(listing_id, image_urls, current_user, db)
    return success_response(status_code=201, message="Listing images uploaded.", data=data)


@listings.post("/{listing_id}/images/attach", status_code=status.HTTP_201_CREATED, summary="Attach existing image URLs to a listing")
def attach_listing_images(
    listing_id: str,
    body: ListingImageAttachRequest,
    current_user=Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    data = listing_service.attach_listing_images(
        listing_id, body.image_urls, current_user, db
    )
    return success_response(status_code=201, message="Listing images attached.", data=data)


@listings.patch("/{listing_id}/images/reorder", status_code=status.HTTP_200_OK, summary="Reorder listing images")
def reorder_listing_images(
    listing_id: str,
    body: ListingImageReorderRequest,
    current_user=Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    data = listing_service.reorder_listing_images(
        listing_id, body.image_ids, current_user, db
    )
    return success_response(status_code=200, message="Listing images reordered.", data=data)


@listings.patch(
    "/{listing_id}/images/{image_id}/primary",
    status_code=status.HTTP_200_OK,
    summary="Set the primary listing image",
)
def set_primary_listing_image(
    listing_id: str,
    image_id: str,
    current_user=Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    data = listing_service.set_primary_listing_image(listing_id, image_id, current_user, db)
    return success_response(status_code=200, message="Primary listing image updated.", data=data)


@listings.delete(
    "/{listing_id}/images/{image_id}",
    status_code=status.HTTP_200_OK,
    summary="Delete a listing image",
)
def delete_listing_image(
    listing_id: str,
    image_id: str,
    current_user=Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    data = listing_service.delete_listing_image(listing_id, image_id, current_user, db)
    return success_response(status_code=200, message="Listing image deleted.", data=data)


@listings.post("/upload-image", status_code=status.HTTP_201_CREATED, summary="Upload a listing image")
async def upload_image(
    request: Request,
    file: UploadFile = File(...),
    current_user=Depends(get_current_active_user),
):
    image_url = _store_uploaded_image(request, file)

    return success_response(
        status_code=201,
        message="Image uploaded successfully.",
        data={"url": image_url},
    )
