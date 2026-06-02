"""
Vendors (Public Storefront) Route
File: api/v1/routes/vendors_route.py
"""

from fastapi import APIRouter, Depends, status, Query
from sqlalchemy.orm import Session

from api.db.database import get_db
from api.utils.jwt_handler import get_current_active_user
from api.utils.success_response import success_response
from api.v1.schemas.vendor_profile import VendorProfileUpdate
from api.v1.services.vendor_profile_service import vendor_profile_service
from api.v1.services.listing_service import listing_service
from api.v1.services.verification_service import verification_service

vendors = APIRouter(tags=["Vendors"])


# ---------------------------------------------------------------------------
# Public storefront (no auth required)
# ---------------------------------------------------------------------------

@vendors.get(
    "/vendors/{vendor_id}",
    status_code=status.HTTP_200_OK,
    summary="Get a vendor's public storefront",
)
def get_vendor_storefront(vendor_id: str, db: Session = Depends(get_db)):
    data = vendor_profile_service.get_public_profile(vendor_id, db)
    return success_response(status_code=200, message="Vendor profile retrieved.", data=data)


@vendors.get(
    "/vendors/{vendor_id}/listings",
    status_code=status.HTTP_200_OK,
    summary="Browse a vendor's active listings (public)",
)
def get_vendor_listings(
    vendor_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    data = listing_service.list_vendor_listings(vendor_id, db, page, page_size)
    return success_response(status_code=200, message="Vendor listings retrieved.", data=data)


@vendors.get(
    "/vendors/{vendor_id}/videos",
    status_code=status.HTTP_200_OK,
    summary="Get a vendor's public verification videos",
)
def get_vendor_videos(vendor_id: str, db: Session = Depends(get_db)):
    videos = verification_service.get_public_videos(vendor_id, db)
    return success_response(status_code=200, message="Verification videos retrieved.", data={"videos": videos})


# ---------------------------------------------------------------------------
# Vendor profile — owner endpoints (auth required)
# ---------------------------------------------------------------------------

@vendors.get(
    "/users/me/vendor-profile",
    status_code=status.HTTP_200_OK,
    summary="Get my vendor profile",
)
def get_my_vendor_profile(
    current_user=Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    data = vendor_profile_service.get_my_profile(current_user, db)
    return success_response(status_code=200, message="Vendor profile retrieved.", data=data)


@vendors.patch(
    "/users/me/vendor-profile",
    status_code=status.HTTP_200_OK,
    summary="Update my vendor profile",
)
def update_my_vendor_profile(
    body: VendorProfileUpdate,
    current_user=Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    data = vendor_profile_service.update_profile(
        body.model_dump(exclude_none=True), current_user, db
    )
    return success_response(status_code=200, message="Vendor profile updated.", data=data)
