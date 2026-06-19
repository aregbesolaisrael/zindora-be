"""
Verification Service
File: api/v1/services/verification_service.py

Business logic for the new VendorVerificationApplication workflow.
State-machine transitions are enforced here; routes are thin wrappers.
"""

from datetime import datetime, timezone
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from api.utils.youtube import build_video_metadata
from api.v1.models.user import User, UserType
from api.v1.models.verification_application import (
    VendorVerificationApplication,
    ApplicationStatus,
    ALLOWED_TRANSITIONS,
)
from api.v1.models.verification_status_history import VendorVerificationStatusHistory
from api.v1.models.verification_video import VendorVerificationVideo, VideoReviewStatus
from api.v1.schemas.verification import (
    VerificationApplicationRead,
    VerificationApplicationAdminRead,
)


class VerificationService:

    # -----------------------------------------------------------------------
    # Internal helpers
    # -----------------------------------------------------------------------

    def _assert_seller(self, user: User) -> None:
        if user.user_type not in (UserType.seller, UserType.business):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only seller or business accounts can submit verification applications.",
            )

    def _get_active_application(self, user: User, db: Session) -> Optional[VendorVerificationApplication]:
        """Returns the most recent non-terminal application for this vendor."""
        return (
            db.query(VendorVerificationApplication)
            .filter(
                VendorVerificationApplication.vendor_id == user.id,
                VendorVerificationApplication.status.notin_([
                    ApplicationStatus.rejected,
                    ApplicationStatus.expired,
                ])
            )
            .order_by(VendorVerificationApplication.created_at.desc())
            .first()
        )

    def _get_or_404(self, app_id: str, db: Session) -> VendorVerificationApplication:
        app = db.query(VendorVerificationApplication).filter(
            VendorVerificationApplication.id == app_id
        ).first()
        if not app:
            raise HTTPException(status_code=404, detail="Verification application not found.")
        return app

    def _transition(
        self,
        app: VendorVerificationApplication,
        new_status: ApplicationStatus,
        actor: Optional[User],
        reason: Optional[str],
        db: Session,
    ) -> None:
        """
        Validate and apply a status transition.
        Appends a VendorVerificationStatusHistory row atomically.
        """
        allowed = ALLOWED_TRANSITIONS.get(app.status, [])
        if new_status not in allowed:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Cannot transition from '{app.status.value}' to '{new_status.value}'. "
                    f"Allowed transitions: {[s.value for s in allowed] or 'none'}."
                ),
            )
        history = VendorVerificationStatusHistory(
            application_id=app.id,
            old_status=app.status.value,
            new_status=new_status.value,
            changed_by=actor.id if actor else None,
            reason=reason,
        )
        app.status = new_status
        db.add(history)

    def _replace_videos(
        self,
        app: VendorVerificationApplication,
        video_list: list,
        db: Session,
    ) -> None:
        """Delete existing videos and add new ones from the validated list.

        video_list may contain either Pydantic model instances (with attribute
        access) or plain dicts (when the caller already called .model_dump()).
        Both forms are handled transparently via the _vget helper.
        """
        def _vget(v, key, default=None):
            """Get a field from a video item whether it is a dict or an object."""
            if isinstance(v, dict):
                return v.get(key, default)
            return getattr(v, key, default)

        for old in app.videos:
            db.delete(old)
        db.flush()

        has_primary = any(_vget(v, "is_primary", False) for v in video_list)

        for idx, v in enumerate(video_list):
            original_url = _vget(v, "original_url")
            meta = build_video_metadata(original_url)
            is_primary = _vget(v, "is_primary", False) if has_primary else (idx == 0)
            video = VendorVerificationVideo(
                application_id=app.id,
                vendor_id=app.vendor_id,
                original_url=original_url,
                video_id=meta["video_id"],
                canonical_url=meta["canonical_url"],
                embed_url=meta["embed_url"],
                thumbnail_url=meta["thumbnail_url"],
                platform=meta["platform"],
                display_order=_vget(v, "display_order", idx),
                is_primary=is_primary,
                review_status=VideoReviewStatus.pending,
                is_visible=False,
            )
            db.add(video)

    # -----------------------------------------------------------------------
    # Vendor-facing
    # -----------------------------------------------------------------------

    def apply(self, body: dict, user: User, db: Session) -> dict:
        """Create a new draft application (or raise if one is already active)."""
        self._assert_seller(user)

        active = self._get_active_application(user, db)
        if active:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An active application already exists. Use PATCH /vendor/verification/draft to update it.",
            )

        # Determine round number from previous applications
        last = (
            db.query(VendorVerificationApplication)
            .filter(VendorVerificationApplication.vendor_id == user.id)
            .order_by(VendorVerificationApplication.created_at.desc())
            .first()
        )
        round_number = (last.application_round + 1) if last else 1

        app = VendorVerificationApplication(
            vendor_id=user.id,
            status=ApplicationStatus.draft,
            lga_location=body.get("lga"),
            business_name=body.get("business_name") or user.business_name,
            application_round=round_number,
        )
        db.add(app)
        db.flush()

        # Append initial status history entry
        history = VendorVerificationStatusHistory(
            application_id=app.id,
            old_status=None,
            new_status=ApplicationStatus.draft.value,
            changed_by=user.id,
            reason="Application created.",
        )
        db.add(history)

        # Attach videos if provided
        if body.get("youtube_urls"):
            self._replace_videos(app, body["youtube_urls"], db)

        db.commit()
        db.refresh(app)
        return VerificationApplicationRead.from_orm_model(app).model_dump()

    def get_my_application(self, user: User, db: Session) -> dict:
        self._assert_seller(user)
        app = self._get_active_application(user, db)
        if not app:
            return {"status": "not_started", "application": None}
        return {
            "status": app.status.value,
            "application": VerificationApplicationRead.from_orm_model(app).model_dump(),
        }

    def get_my_timeline(self, user: User, db: Session) -> dict:
        self._assert_seller(user)
        app = self._get_active_application(user, db)
        if not app:
            return {"history": []}
        return {
            "history": [
                {
                    "old_status": h.old_status,
                    "new_status": h.new_status,
                    "reason": h.reason,
                    "changed_at": h.created_at.isoformat() if h.created_at else None,
                }
                for h in app.status_history
            ]
        }

    def reapply(self, body: dict, user: User, db: Session) -> dict:
        """Create a new application after rejection or expiry."""
        self._assert_seller(user)

        last = (
            db.query(VendorVerificationApplication)
            .filter(VendorVerificationApplication.vendor_id == user.id)
            .order_by(VendorVerificationApplication.created_at.desc())
            .first()
        )
        if not last:
            raise HTTPException(
                status_code=404,
                detail="No previous application found. Use POST /vendor/verification/apply.",
            )
        if last.status not in (ApplicationStatus.rejected, ApplicationStatus.expired):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Reapplication only allowed when previous status is 'rejected' or 'expired'. "
                    f"Current: {last.status.value}."
                ),
            )
        return self.apply(body, user, db)

    def update_draft(self, body: dict, user: User, db: Session) -> dict:
        """Partial update of a draft application (lga / business_name)."""
        self._assert_seller(user)
        app = self._get_active_application(user, db)
        if not app or app.status != ApplicationStatus.draft:
            raise HTTPException(
                status_code=404,
                detail="No draft application found to update.",
            )
        if body.get("lga"):
            app.lga_location = body["lga"]
        if body.get("business_name"):
            app.business_name = body["business_name"]
        db.commit()
        db.refresh(app)
        return VerificationApplicationRead.from_orm_model(app).model_dump()

    def submit_application(self, user: User, db: Session) -> dict:
        """Transition draft → submitted."""
        self._assert_seller(user)
        app = self._get_active_application(user, db)
        if not app:
            raise HTTPException(status_code=404, detail="No active application found.")
        self._transition(app, ApplicationStatus.submitted, user, "Submitted by vendor.", db)
        app.submitted_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(app)
        return VerificationApplicationRead.from_orm_model(app).model_dump()

    def update_videos(self, video_list: list, user: User, db: Session) -> dict:
        """Replace videos on a draft application."""
        self._assert_seller(user)
        app = self._get_active_application(user, db)
        if not app or app.status not in (ApplicationStatus.draft, ApplicationStatus.requires_more_info):
            raise HTTPException(
                status_code=409,
                detail="Videos can only be updated on draft or requires_more_info applications.",
            )
        if len(video_list) > 5:
            raise HTTPException(status_code=400, detail="Maximum 5 verification videos allowed.")
        primaries = [v for v in video_list if v.is_primary]
        if len(primaries) > 1:
            raise HTTPException(status_code=400, detail="Only one video can be is_primary.")
        self._replace_videos(app, video_list, db)
        db.commit()
        db.refresh(app)
        return VerificationApplicationRead.from_orm_model(app).model_dump()

    # -----------------------------------------------------------------------
    # Admin-facing
    # -----------------------------------------------------------------------

    def list_applications(
        self,
        db: Session,
        search: Optional[str] = None,
        filter_status: Optional[str] = None,
        page: int = 1,
        page_size: int = 20,
    ) -> dict:
        from api.v1.models.user import User as UserModel
        q = (
            db.query(VendorVerificationApplication, UserModel)
            .join(UserModel, VendorVerificationApplication.vendor_id == UserModel.id)
        )
        if filter_status:
            q = q.filter(VendorVerificationApplication.status == ApplicationStatus(filter_status))
        if search:
            like = f"%{search}%"
            q = q.filter(
                UserModel.full_name.ilike(like)
                | UserModel.email.ilike(like)
                | UserModel.business_name.ilike(like)
            )
        total = q.count()
        rows = q.order_by(VendorVerificationApplication.created_at.desc()).offset(
            (page - 1) * page_size
        ).limit(page_size).all()

        items = [
            {
                "id": app.id,
                "vendor_id": app.vendor_id,
                "vendor_name": u.full_name,
                "vendor_email": u.email,
                "business_name": app.business_name or u.business_name,
                "lga_location": app.lga_location,
                "status": app.status.value,
                "application_round": app.application_round,
                "submitted_at": app.submitted_at.isoformat() if app.submitted_at else None,
                "agent_assigned": app.agent_id is not None,
            }
            for app, u in rows
        ]
        return {
            "items": items,
            "total": total,
            "page": page,
            "page_size": page_size,
            "pages": max(1, (total + page_size - 1) // page_size),
        }

    def get_application_admin(self, app_id: str, db: Session) -> dict:
        app = self._get_or_404(app_id, db)
        return VerificationApplicationAdminRead.from_orm_model(app).model_dump()

    def approve(self, app_id: str, body: dict, admin: User, db: Session) -> dict:
        from api.utils.email import send_verification_approved_email

        app = self._get_or_404(app_id, db)
        vendor = db.query(User).filter(User.id == app.vendor_id).first()

        # Merge agent_notes and internal_notes into the single internal_notes column
        notes_parts = [
            p for p in [body.get("agent_notes"), body.get("internal_notes")] if p
        ]
        merged_notes = " | ".join(notes_parts) if notes_parts else None

        if app.status == ApplicationStatus.approved:
            # Idempotent update: Just update fields, skip state transition
            if "lga_verified" in body:
                app.lga_verified = body["lga_verified"]
            if "site_checked" in body:
                app.site_checked = body["site_checked"]
            if merged_notes:
                if app.internal_notes:
                    app.internal_notes += f" | {merged_notes}"
                else:
                    app.internal_notes = merged_notes
            db.commit()
        else:
            self._transition(app, ApplicationStatus.approved, admin, merged_notes, db)
            app.approved_at = datetime.now(timezone.utc)
            app.lga_verified = body.get("lga_verified", False)
            app.site_checked = body.get("site_checked", False)
            if merged_notes:
                app.internal_notes = merged_notes

            # Mark videos visible
            for video in app.videos:
                video.is_visible = True
                video.review_status = VideoReviewStatus.approved

            # Promote user trust status
            if vendor:
                vendor.is_verified = True

            db.commit()

            if vendor:
                send_verification_approved_email(vendor.email, vendor.full_name)

        db.refresh(app)
        return VerificationApplicationAdminRead.from_orm_model(app).model_dump()

    def reject(self, app_id: str, body: dict, admin: User, db: Session) -> dict:
        from api.utils.email import send_verification_rejected_email

        reason = body.get("rejection_reason", "").strip()
        if not reason:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="rejection_reason must not be empty.",
            )

        app = self._get_or_404(app_id, db)
        vendor = db.query(User).filter(User.id == app.vendor_id).first()

        self._transition(app, ApplicationStatus.rejected, admin, reason, db)
        app.rejected_at = datetime.now(timezone.utc)
        app.rejection_reason = reason
        if body.get("internal_notes"):
            app.internal_notes = body["internal_notes"]

        if vendor:
            vendor.is_verified = False

        db.commit()

        if vendor:
            send_verification_rejected_email(vendor.email, vendor.full_name, reason)

        db.refresh(app)
        return VerificationApplicationAdminRead.from_orm_model(app).model_dump()

    def request_more_info(self, app_id: str, body: dict, admin: User, db: Session) -> dict:
        app = self._get_or_404(app_id, db)
        self._transition(
            app, ApplicationStatus.requires_more_info, admin, body.get("message"), db
        )
        app.more_info_request = body["message"]
        if body.get("internal_notes"):
            app.internal_notes = body["internal_notes"]
        db.commit()
        db.refresh(app)
        return VerificationApplicationAdminRead.from_orm_model(app).model_dump()

    def assign_reviewer(self, app_id: str, body: dict, admin: User, db: Session) -> dict:
        from api.utils.email import send_agent_assigned_email

        app = self._get_or_404(app_id, db)

        app.agent_id = body.get("agent_id")
        app.agent_name = body.get("agent_name")
        app.assigned_to = body.get("assigned_to")

        # Append status history entry
        self._transition(app, app.status, admin, f"Assigned to {app.agent_name or app.agent_id}", db)

        vendor = db.query(User).filter(User.id == app.vendor_id).first()
        db.commit()

        if vendor:
            send_agent_assigned_email(vendor.email, vendor.full_name, app.agent_name)

        db.refresh(app)
        return VerificationApplicationAdminRead.from_orm_model(app).model_dump()

    def suspend(self, app_id: str, body: dict, admin: User, db: Session) -> dict:
        app = self._get_or_404(app_id, db)
        reason = body.get("reason", "").strip()
        if not reason:
            raise HTTPException(status_code=400, detail="A reason is required to suspend.")

        self._transition(app, ApplicationStatus.suspended, admin, reason, db)
        if body.get("internal_notes"):
            app.internal_notes = body["internal_notes"]

        vendor = db.query(User).filter(User.id == app.vendor_id).first()
        if vendor:
            vendor.is_verified = False

        # Hide videos on suspension
        for video in app.videos:
            video.is_visible = False

        db.commit()
        db.refresh(app)
        return VerificationApplicationAdminRead.from_orm_model(app).model_dump()

    def restore(self, app_id: str, admin: User, db: Session) -> dict:
        app = self._get_or_404(app_id, db)
        self._transition(app, ApplicationStatus.approved, admin, "Vendor reinstated by admin.", db)

        vendor = db.query(User).filter(User.id == app.vendor_id).first()
        if vendor:
            vendor.is_verified = True

        for video in app.videos:
            video.is_visible = True

        db.commit()
        db.refresh(app)
        return VerificationApplicationAdminRead.from_orm_model(app).model_dump()

    def get_public_videos(self, vendor_id: str, db: Session) -> list:
        """Return only publicly visible videos for a vendor's approved application."""
        videos = (
            db.query(VendorVerificationVideo)
            .filter(
                VendorVerificationVideo.vendor_id == vendor_id,
                VendorVerificationVideo.is_visible == True,
            )
            .order_by(
                VendorVerificationVideo.is_primary.desc(),
                VendorVerificationVideo.display_order.asc(),
            )
            .all()
        )
        return [
            {
                "id": v.id,
                "embed_url": v.embed_url,
                "canonical_url": v.canonical_url,
                "thumbnail_url": v.thumbnail_url,
                "title": v.title,
                "is_primary": v.is_primary,
            }
            for v in videos
        ]


verification_service = VerificationService()
