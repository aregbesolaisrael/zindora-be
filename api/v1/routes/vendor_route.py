"""
Vendor Routes
File: api/v1/routes/vendor_route.py

Vendor-facing verification endpoints using the new VendorVerificationApplication workflow.
Legacy endpoints (request-verification, reapply-verification) are preserved for backwards compat.
"""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from api.db.database import get_db
from api.utils.jwt_handler import require_user_type, require_verified_user
from api.utils.success_response import success_response
from api.v1.schemas.vendor import RequestVerificationRequest, ReapplyVerificationRequest
from api.v1.schemas.verification import (
    VerificationApplicationCreate,
    VerificationApplicationUpdate,
    VideoLinksUpdate,
)
from api.v1.services.vendor_service import vendor_service
from api.v1.services.verification_service import verification_service

vendor = APIRouter(prefix="/vendor", tags=["Vendor Verification"])

_seller_guard = require_user_type("seller", "business")
_verified_seller_guard = require_verified_user


# ===========================================================================
# Legacy endpoints (preserved for backwards compat with existing frontend)
# ===========================================================================

@vendor.post(
    "/request-verification",
    status_code=status.HTTP_201_CREATED,
    summary="[Legacy] Submit a vendor verification request",
)
def request_verification(
    body: RequestVerificationRequest,
    current_user=Depends(require_verified_user),
    db: Session = Depends(get_db),
):
    from api.v1.models.user import UserType
    if current_user.user_type not in (UserType.seller, UserType.business):
        from fastapi import HTTPException
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This action requires user type: seller, business",
        )
    result = vendor_service.request_verification(body.model_dump(), current_user, db)
    return success_response(
        status_code=status.HTTP_201_CREATED,
        message=result["message"],
        data={"id": result["id"]},
    )


@vendor.get(
    "/verification-status",
    status_code=status.HTTP_200_OK,
    summary="[Legacy] Get own verification status",
)
def get_verification_status(
    current_user=Depends(require_user_type("seller", "business")),
):
    return success_response(
        status_code=status.HTTP_200_OK,
        message="Verification status retrieved.",
        data=vendor_service.get_my_verification(current_user),
    )


@vendor.post(
    "/reapply-verification",
    status_code=status.HTTP_201_CREATED,
    summary="[Legacy] Reapply after rejected/expired verification",
)
def reapply_verification(
    body: ReapplyVerificationRequest,
    current_user=Depends(require_verified_user),
    db: Session = Depends(get_db),
):
    from api.v1.models.user import UserType
    if current_user.user_type not in (UserType.seller, UserType.business):
        from fastapi import HTTPException
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This action requires user type: seller, business",
        )
    result = vendor_service.reapply_verification(body.model_dump(), current_user, db)
    return success_response(
        status_code=status.HTTP_201_CREATED,
        message=result["message"],
        data={"id": result["id"]},
    )


# ===========================================================================
# New verification workflow endpoints
# ===========================================================================

@vendor.post(
    "/verification/apply",
    status_code=status.HTTP_201_CREATED,
    summary="Submit a new vendor verification application",
)
def apply_verification(
    body: VerificationApplicationCreate,
    current_user=Depends(require_verified_user),
    db: Session = Depends(get_db),
):
    from api.v1.models.user import UserType
    if current_user.user_type not in (UserType.seller, UserType.business):
        from fastapi import HTTPException
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only seller or business accounts can submit verification applications.",
        )
    data = verification_service.apply(body.model_dump(), current_user, db)
    return success_response(
        status_code=status.HTTP_201_CREATED,
        message="Verification application created.",
        data=data,
    )


@vendor.get(
    "/verification/status",
    status_code=status.HTTP_200_OK,
    summary="Get my current verification application status",
)
def get_my_verification_status(
    current_user=Depends(_seller_guard),
    db: Session = Depends(get_db),
):
    data = verification_service.get_my_application(current_user, db)
    return success_response(
        status_code=status.HTTP_200_OK,
        message="Verification status retrieved.",
        data=data,
    )


@vendor.get(
    "/verification/timeline",
    status_code=status.HTTP_200_OK,
    summary="Get verification status history timeline",
)
def get_my_verification_timeline(
    current_user=Depends(_seller_guard),
    db: Session = Depends(get_db),
):
    data = verification_service.get_my_timeline(current_user, db)
    return success_response(
        status_code=status.HTTP_200_OK,
        message="Timeline retrieved.",
        data=data,
    )


@vendor.post(
    "/verification/reapply",
    status_code=status.HTTP_201_CREATED,
    summary="Reapply for verification after rejection or expiry",
)
def reapply_new_verification(
    body: VerificationApplicationCreate,
    current_user=Depends(require_verified_user),
    db: Session = Depends(get_db),
):
    from api.v1.models.user import UserType
    if current_user.user_type not in (UserType.seller, UserType.business):
        from fastapi import HTTPException
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only seller or business accounts can reapply.",
        )
    data = verification_service.reapply(body.model_dump(), current_user, db)
    return success_response(
        status_code=status.HTTP_201_CREATED,
        message="Reapplication submitted.",
        data=data,
    )


@vendor.patch(
    "/verification/draft",
    status_code=status.HTTP_200_OK,
    summary="Update a draft verification application",
)
def update_verification(
    body: VerificationApplicationUpdate,
    current_user=Depends(_seller_guard),
    db: Session = Depends(get_db),
):
    data = verification_service.update_draft(
        body.model_dump(exclude_none=True), current_user, db
    )
    return success_response(
        status_code=status.HTTP_200_OK,
        message="Application updated.",
        data=data,
    )


@vendor.post(
    "/verification/submit",
    status_code=status.HTTP_200_OK,
    summary="Submit draft application for review",
)
def submit_verification(
    current_user=Depends(_seller_guard),
    db: Session = Depends(get_db),
):
    data = verification_service.submit_application(current_user, db)
    return success_response(
        status_code=status.HTTP_200_OK,
        message="Application submitted for review.",
        data=data,
    )


@vendor.patch(
    "/verification/videos",
    status_code=status.HTTP_200_OK,
    summary="Update YouTube verification videos on draft application",
)
def update_verification_videos(
    body: VideoLinksUpdate,
    current_user=Depends(_seller_guard),
    db: Session = Depends(get_db),
):
    data = verification_service.update_videos(body.youtube_urls, current_user, db)
    return success_response(
        status_code=status.HTTP_200_OK,
        message="Verification videos updated.",
        data=data,
    )
