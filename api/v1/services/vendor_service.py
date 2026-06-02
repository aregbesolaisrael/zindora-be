"""
Vendor Verification Service
File: api/v1/services/vendor_service.py
"""

from datetime import datetime, timezone
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from api.v1.models.user import User
from api.v1.models.vendor_verification import VendorVerification, VerificationStatus, SocialPlatform
from api.v1.schemas.user import VendorVerificationRead
from api.v1.schemas.vendor import VerificationListItem, PaginatedVerificationList


class VendorService:

    def _get_or_404(self, verification_id: str, db: Session) -> VendorVerification:
        vv = db.query(VendorVerification).filter(VendorVerification.id == verification_id).first()
        if not vv:
            raise HTTPException(status_code=404, detail="Verification record not found.")
        return vv

    # -----------------------------------------------------------------------
    # Vendor-facing
    # -----------------------------------------------------------------------

    def request_verification(self, body: dict, user: User, db: Session) -> dict:
        from api.utils.email import send_email
        from api.utils.settings import settings

        if user.vendor_verification and user.vendor_verification.status in (
            VerificationStatus.pending,
            VerificationStatus.approved,
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="You already have an active or pending verification.",
            )

        vv = VendorVerification(
            vendor_id=user.id,
            status=VerificationStatus.pending,
            lga_location=body.get("lga"),
            social_platform=(
                SocialPlatform(body["social_platform"])
                if body.get("social_platform")
                else None
            ),
            requested_at=datetime.now(timezone.utc),
            timeline_request_submitted=True,
        )
        # Update business_name on user if provided
        if body.get("business_name"):
            user.business_name = body["business_name"]

        db.add(vv)
        db.commit()
        db.refresh(vv)

        # Notify vendor
        send_email(
            to_email=user.email,
            subject="Verification request received",
            template_name="email_verification.html",  # reuse generic — refine later
            context={
                "full_name": user.full_name,
                "verify_url": f"{settings.FRONTEND_URL}/verification",
            },
        )
        return {"message": "Verification request submitted.", "id": vv.id}

    def get_my_verification(self, user: User) -> dict:
        if user.vendor_verification is None:
            return {"status": "not_requested", "verification": None}
        return VendorVerificationRead.from_orm_model(
            user.vendor_verification
        ).model_dump()

    def reapply_verification(self, body: dict, user: User, db: Session) -> dict:
        if user.vendor_verification is None:
            raise HTTPException(
                status_code=404,
                detail="No previous verification found. Use POST /vendor/request-verification.",
            )
        current_status = user.vendor_verification.status
        if current_status not in (VerificationStatus.rejected, VerificationStatus.expired):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Reapplication is only allowed when status is rejected or expired. Current: {current_status.value}",
            )

        # Archive previous record by setting status to "revoked"
        user.vendor_verification.status = VerificationStatus.revoked
        db.commit()

        return self.request_verification(body, user, db)

    # -----------------------------------------------------------------------
    # Admin-facing
    # -----------------------------------------------------------------------

    def list_verifications(
        self,
        db: Session,
        search: Optional[str] = None,
        filter_status: Optional[str] = None,
        page: int = 1,
        page_size: int = 20,
    ) -> dict:
        q = (
            db.query(VendorVerification, User)
            .join(User, VendorVerification.vendor_id == User.id)
        )
        if filter_status:
            q = q.filter(VendorVerification.status == VerificationStatus(filter_status))
        if search:
            like = f"%{search}%"
            q = q.filter(
                (User.full_name.ilike(like))
                | (User.business_name.ilike(like))
                | (User.email.ilike(like))
            )

        total = q.count()
        rows = q.offset((page - 1) * page_size).limit(page_size).all()

        items = [
            {
                "id": vv.id,
                "vendor_name": u.full_name,
                "business_name": u.business_name,
                "lga": vv.lga_location,
                "status": vv.status.value,
                "requested_at": vv.requested_at.isoformat() if vv.requested_at else None,
                "agent_assigned": vv.agent_id is not None,
                "agent_id": vv.agent_id,
            }
            for vv, u in rows
        ]
        return {
            "items": items,
            "total": total,
            "page": page,
            "page_size": page_size,
            "pages": max(1, (total + page_size - 1) // page_size),
        }

    def get_verification(self, verification_id: str, db: Session) -> dict:
        vv = self._get_or_404(verification_id, db)
        return VendorVerificationRead.from_orm_model(vv).model_dump()

    def approve_verification(
        self, verification_id: str, body: dict, db: Session
    ) -> dict:
        from api.utils.email import send_verification_approved_email

        vv = self._get_or_404(verification_id, db)
        user = db.query(User).filter(User.id == vv.vendor_id).first()

        vv.status = VerificationStatus.approved
        vv.approved_at = datetime.now(timezone.utc)
        vv.lga_verified = body.get("lga_verified", True)
        vv.site_checked = body.get("site_checked", True)
        vv.engagement_video_url = body.get("engagement_video_url")
        vv.agent_notes = body.get("agent_notes")
        vv.timeline_engagement_completed = True
        vv.timeline_under_review = True

        if body.get("social_platform"):
            vv.social_platform = SocialPlatform(body["social_platform"])

        # Promote user to vendor-verified
        if user:
            user.is_verified = True

        db.commit()

        if user:
            send_verification_approved_email(user.email, user.full_name)

        return VendorVerificationRead.from_orm_model(vv).model_dump()

    def reject_verification(
        self, verification_id: str, reason: str, db: Session
    ) -> dict:
        from api.utils.email import send_verification_rejected_email

        if not reason or not reason.strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="rejection_reason must not be empty.",
            )

        vv = self._get_or_404(verification_id, db)
        user = db.query(User).filter(User.id == vv.vendor_id).first()

        vv.status = VerificationStatus.rejected
        vv.rejected_at = datetime.now(timezone.utc)
        vv.rejection_reason = reason
        db.commit()

        if user:
            send_verification_rejected_email(user.email, user.full_name, reason)

        return VendorVerificationRead.from_orm_model(vv).model_dump()

    def assign_agent(
        self,
        verification_id: str,
        agent_id: str,
        agent_name: str,
        db: Session,
    ) -> dict:
        from api.utils.email import send_agent_assigned_email

        vv = self._get_or_404(verification_id, db)
        user = db.query(User).filter(User.id == vv.vendor_id).first()

        vv.agent_id = agent_id
        vv.agent_name = agent_name
        vv.timeline_agent_assigned = True
        db.commit()

        if user:
            send_agent_assigned_email(user.email, user.full_name, agent_name)

        return VendorVerificationRead.from_orm_model(vv).model_dump()


vendor_service = VendorService()
