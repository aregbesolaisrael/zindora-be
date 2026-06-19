"""
Admin Routes
File: api/v1/routes/admin_route.py

Expanded to include new vendor-application moderation, listing moderation,
flags, and audit logs. Legacy verification endpoints are preserved.
"""

from typing import Optional, Literal

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session

from api.db.database import get_db
from api.utils.jwt_handler import require_system_role
from api.utils.success_response import success_response
from api.v1.schemas.vendor import ApproveVerificationRequest, RejectVerificationRequest, AssignAgentRequest
from api.v1.schemas.verification import (
    VerificationApplicationAdminRead,
)
from api.v1.schemas.listings import ListingUpdate
from api.v1.schemas.admin import (
    ApproveApplicationRequest,
    RejectApplicationRequest,
    RequestMoreInfoRequest,
    AssignReviewerRequest,
    SuspendVendorRequest,
    ModerateListingRequest,
    FlagRequest,
    ResolveFlagRequest,
)
from api.v1.services.user_service import user_service
from api.v1.services.vendor_service import vendor_service
from api.v1.services.verification_service import verification_service
from api.v1.services.admin_service import admin_service

admin = APIRouter(prefix="/admin", tags=["Admin"])

moderator_or_admin = require_system_role("moderator", "admin")
admin_only = require_system_role("admin")


# ===========================================================================
# Legacy verification management (preserved)
# ===========================================================================

@admin.get("/verifications", status_code=200, summary="[Legacy] List vendor verifications")
def list_verifications(
    search: Optional[str] = Query(None),
    filter_status: Optional[str] = Query(None, alias="status"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    _=Depends(moderator_or_admin),
    db: Session = Depends(get_db),
):
    data = vendor_service.list_verifications(db, search, filter_status, page, page_size)
    return success_response(status_code=200, message="Verifications retrieved.", data=data)


@admin.get("/verifications/{verification_id}", status_code=200, summary="[Legacy] Get single verification")
def get_verification(
    verification_id: str,
    _=Depends(moderator_or_admin),
    db: Session = Depends(get_db),
):
    return success_response(
        status_code=200,
        message="Verification retrieved.",
        data=vendor_service.get_verification(verification_id, db),
    )


@admin.patch("/verifications/{verification_id}/approve", status_code=200, summary="[Legacy] Approve verification")
def approve_verification(
    verification_id: str,
    body: ApproveVerificationRequest,
    _=Depends(moderator_or_admin),
    db: Session = Depends(get_db),
):
    return success_response(
        status_code=200,
        message="Verification approved.",
        data=vendor_service.approve_verification(verification_id, body.model_dump(), db),
    )


@admin.patch("/verifications/{verification_id}/reject", status_code=200, summary="[Legacy] Reject verification")
def reject_verification(
    verification_id: str,
    body: RejectVerificationRequest,
    _=Depends(moderator_or_admin),
    db: Session = Depends(get_db),
):
    return success_response(
        status_code=200,
        message="Verification rejected.",
        data=vendor_service.reject_verification(verification_id, body.rejection_reason, db),
    )


@admin.patch("/verifications/{verification_id}/assign-agent", status_code=200, summary="[Legacy] Assign agent")
def assign_agent(
    verification_id: str,
    body: AssignAgentRequest,
    _=Depends(admin_only),
    db: Session = Depends(get_db),
):
    return success_response(
        status_code=200,
        message="Agent assigned.",
        data=vendor_service.assign_agent(verification_id, body.agent_id, body.agent_name, db),
    )


# ===========================================================================
# New vendor application management
# ===========================================================================

@admin.get("/vendor-applications", status_code=200, summary="List vendor verification applications")
def list_vendor_applications(
    search: Optional[str] = Query(None),
    filter_status: Optional[str] = Query(None, alias="status"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    _=Depends(moderator_or_admin),
    db: Session = Depends(get_db),
):
    data = verification_service.list_applications(db, search, filter_status, page, page_size)
    return success_response(status_code=200, message="Applications retrieved.", data=data)


@admin.get("/vendor-applications/{application_id}", status_code=200, summary="Get full application detail")
def get_vendor_application(
    application_id: str,
    _=Depends(moderator_or_admin),
    db: Session = Depends(get_db),
):
    data = verification_service.get_application_admin(application_id, db)
    return success_response(status_code=200, message="Application retrieved.", data=data)


@admin.post("/vendor-applications/{application_id}/approve", status_code=200, summary="Approve application")
def approve_application(
    application_id: str,
    body: ApproveApplicationRequest,
    current_user=Depends(moderator_or_admin),
    db: Session = Depends(get_db),
):
    data = verification_service.approve(application_id, body.model_dump(), current_user, db)
    admin_service.log_action(
        db=db, actor_id=current_user.id, action="verification.approve",
        target_type="verification", target_id=application_id,
    )
    db.commit()
    return success_response(status_code=200, message="Application approved.", data=data)


@admin.post("/vendor-applications/{application_id}/reject", status_code=200, summary="Reject application")
def reject_application(
    application_id: str,
    body: RejectApplicationRequest,
    current_user=Depends(moderator_or_admin),
    db: Session = Depends(get_db),
):
    data = verification_service.reject(application_id, body.model_dump(), current_user, db)
    admin_service.log_action(
        db=db, actor_id=current_user.id, action="verification.reject",
        target_type="verification", target_id=application_id,
        reason=body.rejection_reason,
    )
    db.commit()
    return success_response(status_code=200, message="Application rejected.", data=data)


@admin.post("/vendor-applications/{application_id}/request-more-info", status_code=200, summary="Request more info")
def request_more_info(
    application_id: str,
    body: RequestMoreInfoRequest,
    current_user=Depends(moderator_or_admin),
    db: Session = Depends(get_db),
):
    data = verification_service.request_more_info(application_id, body.model_dump(), current_user, db)
    return success_response(status_code=200, message="More info requested.", data=data)


@admin.post("/vendor-applications/{application_id}/assign-agent", status_code=200, summary="Assign reviewer")
def assign_reviewer(
    application_id: str,
    body: AssignReviewerRequest,
    current_user=Depends(admin_only),
    db: Session = Depends(get_db),
):
    data = verification_service.assign_reviewer(application_id, body.model_dump(), current_user, db)
    return success_response(status_code=200, message="Reviewer assigned.", data=data)


@admin.post("/vendor-applications/{application_id}/suspend", status_code=200, summary="Suspend approved vendor")
def suspend_vendor(
    application_id: str,
    body: SuspendVendorRequest,
    current_user=Depends(admin_only),
    db: Session = Depends(get_db),
):
    data = verification_service.suspend(application_id, body.model_dump(), current_user, db)
    admin_service.log_action(
        db=db, actor_id=current_user.id, action="verification.suspend",
        target_type="verification", target_id=application_id,
        reason=body.reason,
    )
    db.commit()
    return success_response(status_code=200, message="Vendor suspended.", data=data)


@admin.post("/vendor-applications/{application_id}/restore", status_code=200, summary="Restore suspended vendor")
def restore_vendor(
    application_id: str,
    current_user=Depends(admin_only),
    db: Session = Depends(get_db),
):
    data = verification_service.restore(application_id, current_user, db)
    admin_service.log_action(
        db=db, actor_id=current_user.id, action="verification.restore",
        target_type="verification", target_id=application_id,
    )
    db.commit()
    return success_response(status_code=200, message="Vendor restored.", data=data)


# ===========================================================================
# User management
# ===========================================================================

@admin.get("/users", status_code=200, summary="List all users")
def list_users(
    search: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    _=Depends(admin_only),
    db: Session = Depends(get_db),
):
    data = user_service.list_users(db, search, page, page_size)
    return success_response(status_code=200, message="Users retrieved.", data=data)


@admin.get("/users/{user_id}", status_code=200, summary="Get user by ID")
def get_user(user_id: str, _=Depends(admin_only), db: Session = Depends(get_db)):
    return success_response(
        status_code=200, message="User retrieved.",
        data=user_service.get_user_by_id(user_id, db),
    )


@admin.patch("/users/{user_id}/role", status_code=200, summary="Change system_role (admin only)")
def update_system_role(
    user_id: str,
    role: Literal["user", "moderator", "admin"] = Query(...),
    current_user=Depends(admin_only),
    db: Session = Depends(get_db),
):
    data = user_service.update_system_role(user_id, role, db)
    admin_service.log_action(
        db=db, actor_id=current_user.id, action="user.role_change",
        target_type="user", target_id=user_id, reason=f"New role: {role}",
    )
    db.commit()
    return success_response(status_code=200, message="System role updated.", data=data)


@admin.patch("/users/{user_id}/user-type", status_code=200, summary="Change user_type (admin only)")
def update_user_type(
    user_id: str,
    user_type: Literal["buyer", "seller", "business"] = Query(...),
    current_user=Depends(admin_only),
    db: Session = Depends(get_db),
):
    data = user_service.update_user_type(user_id, user_type, db)
    admin_service.log_action(
        db=db, actor_id=current_user.id, action="user.type_change",
        target_type="user", target_id=user_id, reason=f"New type: {user_type}",
    )
    db.commit()
    return success_response(status_code=200, message="User type updated.", data=data)


@admin.patch("/users/{user_id}/status", status_code=200, summary="Activate or deactivate user")
def set_active(
    user_id: str,
    is_active: bool = Query(...),
    current_user=Depends(admin_only),
    db: Session = Depends(get_db),
):
    data = user_service.set_active(user_id, is_active, db)
    admin_service.log_action(
        db=db, actor_id=current_user.id,
        action="user.activate" if is_active else "user.deactivate",
        target_type="user", target_id=user_id,
    )
    db.commit()
    return success_response(
        status_code=200,
        message=f"User {'activated' if is_active else 'deactivated'}.",
        data=data,
    )


@admin.delete("/users/{user_id}", status_code=200, summary="Permanently delete a user")
def delete_user(
    user_id: str,
    current_user=Depends(admin_only),
    db: Session = Depends(get_db),
):
    result = user_service.delete_user(user_id, db)
    admin_service.log_action(
        db=db, actor_id=current_user.id, action="user.delete",
        target_type="user", target_id=user_id,
    )
    db.commit()
    return success_response(status_code=200, message=result["message"])


@admin.post("/users/{user_id}/flag", status_code=201, summary="Flag a user for review")
def flag_user(
    user_id: str,
    body: FlagRequest,
    current_user=Depends(moderator_or_admin),
    db: Session = Depends(get_db),
):
    data = admin_service.create_flag(
        target_type="user", target_id=user_id,
        reason=body.reason, notes=body.notes,
        actor=current_user, db=db,
    )
    return success_response(status_code=201, message="User flagged.", data=data)


# ===========================================================================
# Listing moderation
# ===========================================================================

@admin.get("/listings", status_code=200, summary="List all listings (admin view)")
def list_listings_admin(
    search: Optional[str] = Query(None),
    filter_status: Optional[str] = Query(None, alias="status"),
    vendor_id: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    _=Depends(moderator_or_admin),
    db: Session = Depends(get_db),
):
    data = admin_service.list_listings_admin(db, search, filter_status, vendor_id, page, page_size)
    return success_response(status_code=200, message="Listings retrieved.", data=data)


@admin.patch("/listings/{listing_id}/status", status_code=200, summary="Moderate a listing")
def moderate_listing(
    listing_id: str,
    body: ModerateListingRequest,
    current_user=Depends(moderator_or_admin),
    db: Session = Depends(get_db),
):
    data = admin_service.moderate_listing(listing_id, body.status, body.reason, current_user, db)
    return success_response(status_code=200, message="Listing status updated.", data=data)


@admin.patch("/listings/{listing_id}", status_code=200, summary="Update any listing (admin/moderator)")
def update_listing_admin(
    listing_id: str,
    body: ListingUpdate,
    current_user=Depends(moderator_or_admin),
    db: Session = Depends(get_db),
):
    data = admin_service.update_listing_admin(
        listing_id=listing_id,
        body=body.model_dump(exclude_none=True),
        actor=current_user,
        db=db,
    )
    return success_response(status_code=200, message="Listing updated by admin.", data=data)


@admin.post("/listings/{listing_id}/feature", status_code=200, summary="Feature a listing")
def feature_listing(
    listing_id: str,
    current_user=Depends(admin_only),
    db: Session = Depends(get_db),
):
    data = admin_service.set_listing_featured(listing_id, True, current_user, db)
    return success_response(status_code=200, message="Listing featured.", data=data)


@admin.delete("/listings/{listing_id}/feature", status_code=200, summary="Unfeature a listing")
def unfeature_listing(
    listing_id: str,
    current_user=Depends(admin_only),
    db: Session = Depends(get_db),
):
    data = admin_service.set_listing_featured(listing_id, False, current_user, db)
    return success_response(status_code=200, message="Listing unfeatured.", data=data)


@admin.post("/listings/{listing_id}/flag", status_code=201, summary="Flag a listing")
def flag_listing(
    listing_id: str,
    body: FlagRequest,
    current_user=Depends(moderator_or_admin),
    db: Session = Depends(get_db),
):
    data = admin_service.create_flag(
        target_type="listing", target_id=listing_id,
        reason=body.reason, notes=body.notes,
        actor=current_user, db=db,
    )
    return success_response(status_code=201, message="Listing flagged.", data=data)


# ===========================================================================
# Flags
# ===========================================================================

@admin.get("/flags", status_code=200, summary="List moderation flags")
def list_flags(
    target_type: Optional[str] = Query(None),
    resolved: Optional[bool] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    _=Depends(moderator_or_admin),
    db: Session = Depends(get_db),
):
    data = admin_service.list_flags(db, target_type, resolved, page, page_size)
    return success_response(status_code=200, message="Flags retrieved.", data=data)


@admin.patch("/flags/{flag_id}/resolve", status_code=200, summary="Resolve a flag")
def resolve_flag(
    flag_id: str,
    body: ResolveFlagRequest,
    current_user=Depends(moderator_or_admin),
    db: Session = Depends(get_db),
):
    result = admin_service.resolve_flag(flag_id, body.notes, current_user, db)
    return success_response(status_code=200, message=result["message"])


# ===========================================================================
# Audit logs
# ===========================================================================

@admin.get("/audit-logs", status_code=200, summary="Get admin audit logs")
def get_audit_logs(
    action: Optional[str] = Query(None),
    target_type: Optional[str] = Query(None),
    actor_id: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    _=Depends(admin_only),
    db: Session = Depends(get_db),
):
    data = admin_service.get_audit_logs(db, action, target_type, actor_id, page, page_size)
    return success_response(status_code=200, message="Audit logs retrieved.", data=data)
