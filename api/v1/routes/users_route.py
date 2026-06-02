"""
User Routes
File: api/v1/routes/users_route.py
"""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from api.db.database import get_db
from api.utils.jwt_handler import get_current_active_user, require_user_type
from api.utils.success_response import success_response
from api.v1.schemas.user import UserUpdate
from api.v1.services.user_service import user_service

users = APIRouter(prefix="/users", tags=["Users"])


@users.get("/me", status_code=status.HTTP_200_OK, summary="Get current user profile")
def get_me(current_user=Depends(get_current_active_user)):
    return success_response(
        status_code=status.HTTP_200_OK,
        message="Profile retrieved.",
        data=user_service.get_me(current_user),
    )


@users.patch("/me", status_code=status.HTTP_200_OK, summary="Update current user profile")
def update_me(
    body: UserUpdate,
    current_user=Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    return success_response(
        status_code=status.HTTP_200_OK,
        message="Profile updated.",
        data=user_service.update_me(body.model_dump(exclude_none=True), current_user, db),
    )


@users.delete("/me", status_code=status.HTTP_200_OK, summary="Delete own account")
def delete_me(
    current_user=Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    result = user_service.delete_me(current_user, db)
    return success_response(status_code=status.HTTP_200_OK, message=result["message"])


@users.get(
    "/me/verification-status",
    status_code=status.HTTP_200_OK,
    summary="Get own vendor verification status (seller/business only)",
)
def get_my_verification_status(
    current_user=Depends(require_user_type("seller", "business")),
):
    return success_response(
        status_code=status.HTTP_200_OK,
        message="Verification status retrieved.",
        data=user_service.get_verification_status(current_user),
    )
