"""
Listing Service
File: api/v1/services/listing_service.py

All listing business logic. Routes are thin wrappers.
"""

import re
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from api.v1.models.listing import Listing, ListingStatus, ListingCondition
from api.v1.models.listing_image import ListingImage
from api.v1.models.favorite_listing import FavoriteListing
from api.v1.models.category import Category
from api.v1.models.user import User, UserType
from api.v1.schemas.listings import ListingRead, ListingAdminRead


def _slugify(text: str, unique_suffix: str) -> str:
    """Create a URL-safe slug with a UUID suffix to guarantee uniqueness."""
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return f"{slug[:60]}-{unique_suffix[:8]}"


class ListingService:

    # -----------------------------------------------------------------------
    # Internal helpers
    # -----------------------------------------------------------------------

    def _get_or_404(self, listing_id: str, db: Session) -> Listing:
        listing = db.query(Listing).filter(Listing.id == listing_id).first()
        if not listing:
            raise HTTPException(status_code=404, detail="Listing not found.")
        return listing

    def _assert_owner(self, listing: Listing, user: User) -> None:
        if listing.vendor_id != user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to modify this listing.",
            )

    def _assert_vendor(self, user: User) -> None:
        if user.user_type not in (UserType.seller, UserType.business):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only seller or business accounts can manage listings.",
            )

    def _build_read(self, listing: Listing, db: Session) -> dict:
        vendor = db.query(User).filter(User.id == listing.vendor_id).first()
        category = (
            db.query(Category).filter(Category.id == listing.category_id).first()
            if listing.category_id
            else None
        )
        return ListingRead.from_orm_model(listing, vendor, category).model_dump()

    # -----------------------------------------------------------------------
    # Vendor-facing CRUD
    # -----------------------------------------------------------------------

    def create_listing(self, body: dict, user: User, db: Session) -> dict:
        self._assert_vendor(user)

        from uuid_extensions import uuid7
        suffix = str(uuid7().hex)[:8]
        slug = _slugify(body["title"], suffix)

        listing = Listing(
            vendor_id=user.id,
            category_id=body.get("category_id"),
            title=body["title"],
            slug=slug,
            description=body.get("description"),
            price=body["price"],
            currency=body.get("currency", "NGN"),
            condition=ListingCondition(body["condition"]),
            quantity=body.get("quantity"),
            state=body.get("state"),
            city=body.get("city"),
            lga=body.get("lga"),
            address_visible=body.get("address_visible", False),
            thumbnail_url=body.get("thumbnail_url"),
            status=ListingStatus.draft,
        )
        db.add(listing)
        db.flush()  # Get listing.id before adding images

        # Add gallery images
        for order, url in enumerate(body.get("image_urls") or []):
            img = ListingImage(
                listing_id=listing.id,
                url=url,
                display_order=order,
                is_primary=(order == 0),
            )
            db.add(img)

        # Update vendor profile listing count
        self._increment_listing_count(user.id, db, delta=1)

        db.commit()
        db.refresh(listing)
        return self._build_read(listing, db)

    def update_listing(self, listing_id: str, body: dict, user: User, db: Session) -> dict:
        listing = self._get_or_404(listing_id, db)
        self._assert_owner(listing, user)

        if listing.deleted_at is not None:
            raise HTTPException(status_code=410, detail="Listing has been deleted.")

        allowed_fields = {
            "title", "description", "category_id", "price", "currency",
            "condition", "quantity", "state", "city", "lga",
            "address_visible", "thumbnail_url",
        }
        for field, value in body.items():
            if field in allowed_fields and value is not None:
                if field == "condition":
                    value = ListingCondition(value)
                setattr(listing, field, value)

        db.commit()
        db.refresh(listing)
        return self._build_read(listing, db)

    def delete_listing(self, listing_id: str, user: User, db: Session) -> dict:
        listing = self._get_or_404(listing_id, db)
        self._assert_owner(listing, user)
        listing.deleted_at = datetime.now(timezone.utc)
        listing.status = ListingStatus.archived
        self._increment_listing_count(user.id, db, delta=-1)
        db.commit()
        return {"message": "Listing deleted."}

    def publish_listing(self, listing_id: str, user: User, db: Session) -> dict:
        listing = self._get_or_404(listing_id, db)
        self._assert_owner(listing, user)

        if listing.status not in (ListingStatus.draft, ListingStatus.paused):
            raise HTTPException(
                status_code=409,
                detail=f"Cannot publish a listing with status '{listing.status.value}'.",
            )
        # Business users require review; sellers go straight to active
        listing.status = (
            ListingStatus.pending_review
            if user.user_type == UserType.business
            else ListingStatus.active
        )
        db.commit()
        db.refresh(listing)
        return self._build_read(listing, db)

    def archive_listing(self, listing_id: str, user: User, db: Session) -> dict:
        listing = self._get_or_404(listing_id, db)
        self._assert_owner(listing, user)
        listing.status = ListingStatus.archived
        db.commit()
        db.refresh(listing)
        return self._build_read(listing, db)

    # -----------------------------------------------------------------------
    # Public browse / search
    # -----------------------------------------------------------------------

    def list_listings(
        self,
        db: Session,
        q: Optional[str] = None,
        category_id: Optional[str] = None,
        condition: Optional[str] = None,
        min_price: Optional[Decimal] = None,
        max_price: Optional[Decimal] = None,
        state: Optional[str] = None,
        city: Optional[str] = None,
        sort: str = "newest",
        page: int = 1,
        page_size: int = 20,
    ) -> dict:
        query = db.query(Listing).filter(
            Listing.status == ListingStatus.active,
            Listing.is_public == True,
            Listing.deleted_at.is_(None),
        )

        if q:
            like = f"%{q}%"
            query = query.filter(
                or_(Listing.title.ilike(like), Listing.description.ilike(like))
            )
        if category_id:
            query = query.filter(Listing.category_id == category_id)
        if condition:
            query = query.filter(Listing.condition == ListingCondition(condition))
        if min_price is not None:
            query = query.filter(Listing.price >= min_price)
        if max_price is not None:
            query = query.filter(Listing.price <= max_price)
        if state:
            query = query.filter(Listing.state.ilike(state))
        if city:
            query = query.filter(Listing.city.ilike(city))

        if sort == "price_asc":
            query = query.order_by(Listing.price.asc())
        elif sort == "price_desc":
            query = query.order_by(Listing.price.desc())
        else:
            query = query.order_by(Listing.created_at.desc())

        total = query.count()
        listings = query.offset((page - 1) * page_size).limit(page_size).all()
        items = [self._build_read(l, db) for l in listings]

        return {
            "items": items,
            "total": total,
            "page": page,
            "page_size": page_size,
            "pages": max(1, (total + page_size - 1) // page_size),
        }

    def get_listing(self, listing_id: str, db: Session) -> dict:
        listing = self._get_or_404(listing_id, db)
        if listing.deleted_at is not None or not listing.is_public:
            raise HTTPException(status_code=404, detail="Listing not found.")
        listing.view_count = (listing.view_count or 0) + 1
        db.commit()
        return self._build_read(listing, db)

    def list_my_listings(
        self, user: User, db: Session, page: int = 1, page_size: int = 20
    ) -> dict:
        query = db.query(Listing).filter(
            Listing.vendor_id == user.id,
            Listing.deleted_at.is_(None),
        ).order_by(Listing.created_at.desc())

        total = query.count()
        listings = query.offset((page - 1) * page_size).limit(page_size).all()
        items = [self._build_read(l, db) for l in listings]

        return {
            "items": items,
            "total": total,
            "page": page,
            "page_size": page_size,
            "pages": max(1, (total + page_size - 1) // page_size),
        }

    def list_vendor_listings(
        self, vendor_id: str, db: Session, page: int = 1, page_size: int = 20
    ) -> dict:
        query = db.query(Listing).filter(
            Listing.vendor_id == vendor_id,
            Listing.status == ListingStatus.active,
            Listing.is_public == True,
            Listing.deleted_at.is_(None),
        ).order_by(Listing.created_at.desc())

        total = query.count()
        listings = query.offset((page - 1) * page_size).limit(page_size).all()
        items = [self._build_read(l, db) for l in listings]

        return {
            "items": items,
            "total": total,
            "page": page,
            "page_size": page_size,
            "pages": max(1, (total + page_size - 1) // page_size),
        }

    # -----------------------------------------------------------------------
    # Favorites
    # -----------------------------------------------------------------------

    def add_favorite(self, listing_id: str, user: User, db: Session) -> dict:
        self._get_or_404(listing_id, db)
        existing = db.query(FavoriteListing).filter(
            FavoriteListing.user_id == user.id,
            FavoriteListing.listing_id == listing_id,
        ).first()
        if existing:
            raise HTTPException(status_code=409, detail="Already in favorites.")
        db.add(FavoriteListing(user_id=user.id, listing_id=listing_id))
        db.commit()
        return {"message": "Added to favorites."}

    def remove_favorite(self, listing_id: str, user: User, db: Session) -> dict:
        fav = db.query(FavoriteListing).filter(
            FavoriteListing.user_id == user.id,
            FavoriteListing.listing_id == listing_id,
        ).first()
        if not fav:
            raise HTTPException(status_code=404, detail="Not in favorites.")
        db.delete(fav)
        db.commit()
        return {"message": "Removed from favorites."}

    def get_favorites(self, user: User, db: Session, page: int = 1, page_size: int = 20) -> dict:
        query = (
            db.query(Listing)
            .join(FavoriteListing, FavoriteListing.listing_id == Listing.id)
            .filter(
                FavoriteListing.user_id == user.id,
                Listing.deleted_at.is_(None),
            )
            .order_by(FavoriteListing.created_at.desc())
        )
        total = query.count()
        listings = query.offset((page - 1) * page_size).limit(page_size).all()
        items = [self._build_read(l, db) for l in listings]
        return {
            "items": items,
            "total": total,
            "page": page,
            "page_size": page_size,
            "pages": max(1, (total + page_size - 1) // page_size),
        }

    # -----------------------------------------------------------------------
    # Helper: keep VendorProfile.listing_count in sync
    # -----------------------------------------------------------------------

    def _increment_listing_count(self, vendor_id: str, db: Session, delta: int) -> None:
        from api.v1.models.vendor_profile import VendorProfile
        profile = db.query(VendorProfile).filter(VendorProfile.vendor_id == vendor_id).first()
        if profile:
            current = int(profile.listing_count or 0)
            profile.listing_count = str(max(0, current + delta))


listing_service = ListingService()
