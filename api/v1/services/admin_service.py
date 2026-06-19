"""
Admin Service
File: api/v1/services/admin_service.py

Admin/moderation actions: listing moderation, flags, audit logging.
"""

from datetime import datetime, timezone
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from api.v1.models.listing import Listing, ListingStatus, ListingCondition
from api.v1.models.admin_audit_log import AdminAuditLog
from api.v1.models.moderation_flag import ModerationFlag
from api.v1.models.user import User
from api.v1.schemas.listings import ListingAdminRead


class AdminService:

    # -----------------------------------------------------------------------
    # Audit logging
    # -----------------------------------------------------------------------

    def log_action(
        self,
        db: Session,
        actor_id: Optional[str],
        action: str,
        target_type: str,
        target_id: str,
        reason: Optional[str] = None,
        metadata: Optional[dict] = None,
        ip_address: Optional[str] = None,
    ) -> None:
        """Append an immutable audit log entry. Call inside every moderation action."""
        entry = AdminAuditLog(
            actor_id=actor_id,
            action=action,
            target_type=target_type,
            target_id=target_id,
            reason=reason,
            metadata_=metadata,
            ip_address=ip_address,
        )
        db.add(entry)
        # Intentionally no commit here — callers commit after their own changes

    # -----------------------------------------------------------------------
    # Listing moderation
    # -----------------------------------------------------------------------

    def list_listings_admin(
        self,
        db: Session,
        search: Optional[str] = None,
        filter_status: Optional[str] = None,
        vendor_id: Optional[str] = None,
        page: int = 1,
        page_size: int = 20,
    ) -> dict:
        from api.v1.models.category import Category

        q = db.query(Listing)
        if filter_status:
            q = q.filter(Listing.status == ListingStatus(filter_status))
        if vendor_id:
            q = q.filter(Listing.vendor_id == vendor_id)
        if search:
            like = f"%{search}%"
            q = q.filter(Listing.title.ilike(like))

        total = q.count()
        listings = q.order_by(Listing.created_at.desc()).offset(
            (page - 1) * page_size
        ).limit(page_size).all()

        items = []
        for listing in listings:
            vendor = db.query(User).filter(User.id == listing.vendor_id).first()
            category = (
                db.query(Category).filter(Category.id == listing.category_id).first()
                if listing.category_id
                else None
            )
            items.append(ListingAdminRead.from_orm_model(listing, vendor, category).model_dump())

        return {
            "items": items,
            "total": total,
            "page": page,
            "page_size": page_size,
            "pages": max(1, (total + page_size - 1) // page_size),
        }

    def moderate_listing(
        self,
        listing_id: str,
        new_status: str,
        reason: Optional[str],
        actor: User,
        db: Session,
    ) -> dict:
        from api.v1.models.category import Category

        listing = db.query(Listing).filter(Listing.id == listing_id).first()
        if not listing:
            raise HTTPException(status_code=404, detail="Listing not found.")

        try:
            status_enum = ListingStatus(new_status)
        except ValueError:
            raise HTTPException(status_code=400, detail=f"Invalid listing status: {new_status}")

        old_status = listing.status.value
        listing.status = status_enum
        listing.is_public = status_enum == ListingStatus.active

        self.log_action(
            db=db,
            actor_id=actor.id,
            action=f"listing.{new_status}",
            target_type="listing",
            target_id=listing_id,
            reason=reason,
            metadata={"old_status": old_status, "new_status": new_status},
        )
        db.commit()

        vendor = db.query(User).filter(User.id == listing.vendor_id).first()
        category = (
            db.query(Category).filter(Category.id == listing.category_id).first()
            if listing.category_id
            else None
        )
        return ListingAdminRead.from_orm_model(listing, vendor, category).model_dump()

    def set_listing_featured(
        self, listing_id: str, featured: bool, actor: User, db: Session
    ) -> dict:
        from api.v1.models.category import Category

        listing = db.query(Listing).filter(Listing.id == listing_id).first()
        if not listing:
            raise HTTPException(status_code=404, detail="Listing not found.")

        listing.is_featured = featured
        self.log_action(
            db=db,
            actor_id=actor.id,
            action="listing.feature" if featured else "listing.unfeature",
            target_type="listing",
            target_id=listing_id,
        )
        db.commit()

        vendor = db.query(User).filter(User.id == listing.vendor_id).first()
        category = (
            db.query(Category).filter(Category.id == listing.category_id).first()
            if listing.category_id
            else None
        )
        return ListingAdminRead.from_orm_model(listing, vendor, category).model_dump()

    # -----------------------------------------------------------------------
    # Flags
    # -----------------------------------------------------------------------

    def create_flag(
        self,
        target_type: str,
        target_id: str,
        reason: str,
        notes: Optional[str],
        actor: User,
        db: Session,
    ) -> dict:
        flag = ModerationFlag(
            flagged_by=actor.id,
            target_type=target_type,
            target_id=target_id,
            reason=reason,
            notes=notes,
        )
        db.add(flag)
        self.log_action(
            db=db,
            actor_id=actor.id,
            action=f"{target_type}.flag",
            target_type=target_type,
            target_id=target_id,
            reason=reason,
        )
        db.commit()
        db.refresh(flag)
        return {
            "id": flag.id,
            "target_type": flag.target_type,
            "target_id": flag.target_id,
            "reason": flag.reason,
            "resolved": flag.resolved,
            "created_at": flag.created_at.isoformat() if flag.created_at else None,
        }

    def list_flags(
        self,
        db: Session,
        target_type: Optional[str] = None,
        resolved: Optional[bool] = None,
        page: int = 1,
        page_size: int = 20,
    ) -> dict:
        q = db.query(ModerationFlag)
        if target_type:
            q = q.filter(ModerationFlag.target_type == target_type)
        if resolved is not None:
            q = q.filter(ModerationFlag.resolved == resolved)
        total = q.count()
        flags = q.order_by(ModerationFlag.created_at.desc()).offset(
            (page - 1) * page_size
        ).limit(page_size).all()
        items = [
            {
                "id": f.id,
                "flagged_by": f.flagged_by,
                "target_type": f.target_type,
                "target_id": f.target_id,
                "reason": f.reason,
                "notes": f.notes,
                "resolved": f.resolved,
                "resolved_by": f.resolved_by,
                "resolved_at": f.resolved_at.isoformat() if f.resolved_at else None,
                "created_at": f.created_at.isoformat() if f.created_at else None,
            }
            for f in flags
        ]
        return {
            "items": items,
            "total": total,
            "page": page,
            "page_size": page_size,
            "pages": max(1, (total + page_size - 1) // page_size),
        }

    def resolve_flag(self, flag_id: str, notes: Optional[str], actor: User, db: Session) -> dict:
        flag = db.query(ModerationFlag).filter(ModerationFlag.id == flag_id).first()
        if not flag:
            raise HTTPException(status_code=404, detail="Flag not found.")
        flag.resolved = True
        flag.resolved_by = actor.id
        flag.resolved_at = datetime.now(timezone.utc)
        if notes:
            flag.notes = notes
        db.commit()
        return {"message": "Flag resolved.", "flag_id": flag_id}

    # -----------------------------------------------------------------------
    # Audit log retrieval
    # -----------------------------------------------------------------------

    def get_audit_logs(
        self,
        db: Session,
        action: Optional[str] = None,
        target_type: Optional[str] = None,
        actor_id: Optional[str] = None,
        page: int = 1,
        page_size: int = 50,
    ) -> dict:
        q = db.query(AdminAuditLog)
        if action:
            q = q.filter(AdminAuditLog.action.ilike(f"%{action}%"))
        if target_type:
            q = q.filter(AdminAuditLog.target_type == target_type)
        if actor_id:
            q = q.filter(AdminAuditLog.actor_id == actor_id)
        total = q.count()
        logs = q.order_by(AdminAuditLog.created_at.desc()).offset(
            (page - 1) * page_size
        ).limit(page_size).all()
        items = [
            {
                "id": log.id,
                "actor_id": log.actor_id,
                "action": log.action,
                "target_type": log.target_type,
                "target_id": log.target_id,
                "reason": log.reason,
                "ip_address": log.ip_address,
                "created_at": log.created_at.isoformat() if log.created_at else None,
            }
            for log in logs
        ]
        return {
            "items": items,
            "total": total,
            "page": page,
            "page_size": page_size,
            "pages": max(1, (total + page_size - 1) // page_size),
        }

    def update_listing_admin(
        self, listing_id: str, body: dict, actor: User, db: Session
    ) -> dict:
        from api.v1.models.category import Category

        listing = db.query(Listing).filter(Listing.id == listing_id).first()
        if not listing:
            raise HTTPException(status_code=404, detail="Listing not found.")

        if listing.deleted_at is not None:
            raise HTTPException(status_code=410, detail="Listing has been deleted.")

        category_id = body.get("category_id")
        if "category_id" in body and category_id is not None:
            category = db.query(Category).filter(Category.id == category_id).first()
            if not category:
                raise HTTPException(status_code=400, detail="Category not found.")

        allowed_fields = {
            "title", "description", "category_id", "price", "currency",
            "condition", "quantity", "state", "city", "lga",
            "address_visible", "thumbnail_url", "is_public",
        }

        changes = {}
        for field, value in body.items():
            if field in allowed_fields and value is not None:
                if field == "condition":
                    value = ListingCondition(value)
                old_val = getattr(listing, field)
                if old_val != value:
                    setattr(listing, field, value)
                    changes[field] = {"old": str(old_val), "new": str(value)}

        if changes:
            self.log_action(
                db=db,
                actor_id=actor.id,
                action="listing.update",
                target_type="listing",
                target_id=listing_id,
                reason="Admin edit",
                metadata={"changes": changes},
            )
            db.commit()
            db.refresh(listing)

        vendor = db.query(User).filter(User.id == listing.vendor_id).first()
        category = (
            db.query(Category).filter(Category.id == listing.category_id).first()
            if listing.category_id
            else None
        )
        return ListingAdminRead.from_orm_model(listing, vendor, category).model_dump()


admin_service = AdminService()
