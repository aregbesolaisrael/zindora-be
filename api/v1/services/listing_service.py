"""
Listing Service
File: api/v1/services/listing_service.py

All listing business logic. Routes are thin wrappers.
"""

import re
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional, List

from fastapi import HTTPException, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from api.v1.models.listing import Listing, ListingStatus, ListingCondition
from api.v1.models.listing_image import ListingImage
from api.v1.models.favorite_listing import FavoriteListing
from api.v1.models.category import Category
from api.v1.models.user import User, UserType
from api.v1.schemas.listings import ListingRead, ListingAdminRead, ListingImageRead
from api.utils.files import delete_local_media_file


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

    def _ensure_not_deleted(self, listing: Listing) -> None:
        if listing.deleted_at is not None:
            raise HTTPException(status_code=410, detail="Listing has been deleted.")

    def _listing_images_query(self, listing_id: str, db: Session):
        return (
            db.query(ListingImage)
            .filter(ListingImage.listing_id == listing_id)
            .order_by(ListingImage.display_order.asc(), ListingImage.created_at.asc())
        )

    def _rebalance_images(
        self,
        listing: Listing,
        db: Session,
        primary_image_id: Optional[str] = None,
    ) -> List[ListingImage]:
        images = self._listing_images_query(listing.id, db).all()
        if not images:
            listing.thumbnail_url = None
            return []

        if primary_image_id:
            primary_image = next(
                (image for image in images if image.id == primary_image_id), None
            )
            if primary_image is None:
                raise HTTPException(status_code=404, detail="Listing image not found.")
        else:
            primary_image = next((image for image in images if image.is_primary), None)
            if primary_image is None:
                primary_image = images[0]

        ordered_images = [primary_image] + [
            image for image in images if image.id != primary_image.id
        ]
        for index, image in enumerate(ordered_images):
            image.display_order = index
            image.is_primary = image.id == primary_image.id

        listing.thumbnail_url = primary_image.url
        return ordered_images

    def _get_listing_image_or_404(
        self, listing_id: str, image_id: str, db: Session
    ) -> ListingImage:
        image = (
            db.query(ListingImage)
            .filter(
                ListingImage.id == image_id,
                ListingImage.listing_id == listing_id,
            )
            .first()
        )
        if not image:
            raise HTTPException(status_code=404, detail="Listing image not found.")
        return image

    def _build_read(self, listing: Listing, db: Session) -> dict:
        vendor = db.query(User).filter(User.id == listing.vendor_id).first()
        category = (
            db.query(Category).filter(Category.id == listing.category_id).first()
            if listing.category_id
            else None
        )
        # Explicitly fetch images to avoid DetachedInstanceError on lazy-loaded relationship
        images = self._listing_images_query(listing.id, db).all()
        return ListingRead.from_orm_model(listing, vendor, category, images=images).model_dump()

    # -----------------------------------------------------------------------
    # Vendor-facing CRUD
    # -----------------------------------------------------------------------

    def create_listing(self, body: dict, user: User, db: Session) -> dict:
        self._assert_vendor(user)

        from uuid_extensions import uuid7
        suffix = str(uuid7().hex)[:8]
        slug = _slugify(body["title"], suffix)

        category_id = body.get("category_id")
        if category_id:
            category = db.query(Category).filter(Category.id == category_id).first()
            if not category:
                raise HTTPException(status_code=400, detail="Category not found.")

        listing = Listing(
            vendor_id=user.id,
            category_id=category_id,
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
            status=ListingStatus.active,
            is_public=True,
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

        db.flush()
        images = self._listing_images_query(listing.id, db).all()
        if images:
            self._rebalance_images(listing, db)
            if listing.thumbnail_url is None:
                listing.thumbnail_url = images[0].url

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

        category_id = body.get("category_id")
        if "category_id" in body and category_id is not None:
            category = db.query(Category).filter(Category.id == category_id).first()
            if not category:
                raise HTTPException(status_code=400, detail="Category not found.")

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
        self._ensure_not_deleted(listing)
        listing.deleted_at = datetime.now(timezone.utc)
        listing.status = ListingStatus.archived
        listing.is_public = False
        self._increment_listing_count(user.id, db, delta=-1)
        db.commit()
        return {"message": "Listing deleted."}

    def publish_listing(self, listing_id: str, user: User, db: Session) -> dict:
        listing = self._get_or_404(listing_id, db)
        self._assert_owner(listing, user)
        self._ensure_not_deleted(listing)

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
        listing.is_public = listing.status == ListingStatus.active
        db.commit()
        db.refresh(listing)
        return self._build_read(listing, db)

    def archive_listing(self, listing_id: str, user: User, db: Session) -> dict:
        listing = self._get_or_404(listing_id, db)
        self._assert_owner(listing, user)
        self._ensure_not_deleted(listing)
        listing.status = ListingStatus.archived
        listing.is_public = False
        db.commit()
        db.refresh(listing)
        return self._build_read(listing, db)

    def pause_listing(self, listing_id: str, user: User, db: Session) -> dict:
        listing = self._get_or_404(listing_id, db)
        self._assert_owner(listing, user)
        self._ensure_not_deleted(listing)

        if listing.status not in (ListingStatus.active, ListingStatus.pending_review):
            raise HTTPException(
                status_code=409,
                detail=f"Cannot pause a listing with status '{listing.status.value}'.",
            )
        listing.status = ListingStatus.paused
        listing.is_public = False
        db.commit()
        db.refresh(listing)
        return self._build_read(listing, db)

    def resume_listing(self, listing_id: str, user: User, db: Session) -> dict:
        listing = self._get_or_404(listing_id, db)
        self._assert_owner(listing, user)
        self._ensure_not_deleted(listing)

        if listing.status != ListingStatus.paused:
            raise HTTPException(
                status_code=409,
                detail=f"Cannot resume a listing with status '{listing.status.value}'.",
            )
        listing.status = (
            ListingStatus.pending_review
            if user.user_type == UserType.business
            else ListingStatus.active
        )
        listing.is_public = listing.status == ListingStatus.active
        db.commit()
        db.refresh(listing)
        return self._build_read(listing, db)

    def mark_listing_sold(self, listing_id: str, user: User, db: Session) -> dict:
        listing = self._get_or_404(listing_id, db)
        self._assert_owner(listing, user)
        self._ensure_not_deleted(listing)

        if listing.status not in (
            ListingStatus.active,
            ListingStatus.paused,
            ListingStatus.pending_review,
        ):
            raise HTTPException(
                status_code=409,
                detail=f"Cannot mark a listing sold while it is '{listing.status.value}'.",
            )
        listing.status = ListingStatus.sold
        listing.is_public = False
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

    def list_featured_listings(
        self,
        db: Session,
        page: int = 1,
        page_size: int = 20,
    ) -> dict:
        query = db.query(Listing).filter(
            Listing.status == ListingStatus.active,
            Listing.is_public == True,
            Listing.is_featured == True,
            Listing.deleted_at.is_(None),
        )

        total = query.count()
        listings = query.order_by(Listing.created_at.desc()).offset(
            (page - 1) * page_size
        ).limit(page_size).all()
        items = [self._build_read(listing, db) for listing in listings]

        return {
            "items": items,
            "total": total,
            "page": page,
            "page_size": page_size,
            "pages": max(1, (total + page_size - 1) // page_size),
        }

    def get_listing(self, listing_id: str, db: Session) -> dict:
        listing = self._get_or_404(listing_id, db)
        if (
            listing.deleted_at is not None
            or not listing.is_public
            or listing.status != ListingStatus.active
        ):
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
    # Listing images
    # -----------------------------------------------------------------------

    def get_listing_images(self, listing_id: str, user: Optional[User], db: Session) -> dict:
        listing = self._get_or_404(listing_id, db)
        self._ensure_not_deleted(listing)

        is_owner = user is not None and user.id == listing.vendor_id
        if not is_owner and (
            listing.status != ListingStatus.active or not listing.is_public
        ):
            raise HTTPException(status_code=404, detail="Listing not found.")

        images = self._listing_images_query(listing_id, db).all()
        return {
            "images": [ListingImageRead.model_validate(image).model_dump() for image in images]
        }

    def attach_listing_images(
        self, listing_id: str, image_urls: List[str], user: User, db: Session
    ) -> dict:
        listing = self._get_or_404(listing_id, db)
        self._assert_owner(listing, user)
        self._ensure_not_deleted(listing)

        if not image_urls:
            raise HTTPException(status_code=400, detail="At least one image URL is required.")

        existing_count = self._listing_images_query(listing_id, db).count()
        for index, url in enumerate(image_urls):
            db.add(
                ListingImage(
                    listing_id=listing.id,
                    url=url,
                    display_order=existing_count + index,
                    is_primary=False,
                )
            )

        db.flush()
        self._rebalance_images(listing, db)
        db.commit()
        db.refresh(listing)
        return self.get_listing_images(listing_id, user, db)

    def reorder_listing_images(
        self, listing_id: str, image_ids: List[str], user: User, db: Session
    ) -> dict:
        listing = self._get_or_404(listing_id, db)
        self._assert_owner(listing, user)
        self._ensure_not_deleted(listing)

        images = self._listing_images_query(listing_id, db).all()
        current_ids = [image.id for image in images]
        if sorted(current_ids) != sorted(image_ids):
            raise HTTPException(
                status_code=400,
                detail="Image order must include every image exactly once.",
            )

        image_map = {image.id: image for image in images}
        ordered_images = [image_map[image_id] for image_id in image_ids]
        for index, image in enumerate(ordered_images):
            image.display_order = index

        primary_image = next((image for image in ordered_images if image.is_primary), None)
        if primary_image is None:
            primary_image = ordered_images[0]

        for image in ordered_images:
            image.is_primary = image.id == primary_image.id

        listing.thumbnail_url = primary_image.url
        db.commit()
        db.refresh(listing)
        return self.get_listing_images(listing_id, user, db)

    def set_primary_listing_image(
        self, listing_id: str, image_id: str, user: User, db: Session
    ) -> dict:
        listing = self._get_or_404(listing_id, db)
        self._assert_owner(listing, user)
        self._ensure_not_deleted(listing)

        target_image = self._get_listing_image_or_404(listing_id, image_id, db)
        target_image.is_primary = True
        self._rebalance_images(listing, db, primary_image_id=image_id)
        db.commit()
        db.refresh(listing)
        return self.get_listing_images(listing_id, user, db)

    def delete_listing_image(
        self, listing_id: str, image_id: str, user: User, db: Session
    ) -> dict:
        listing = self._get_or_404(listing_id, db)
        self._assert_owner(listing, user)
        self._ensure_not_deleted(listing)

        image = self._get_listing_image_or_404(listing_id, image_id, db)
        delete_local_media_file(image.url)
        db.delete(image)
        db.flush()
        self._rebalance_images(listing, db)
        db.commit()
        db.refresh(listing)
        return self.get_listing_images(listing_id, user, db)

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
        if not profile:
            from api.v1.models.user import User
            user = db.query(User).filter(User.id == vendor_id).first()
            if user and user.user_type in (UserType.seller, UserType.business):
                profile = VendorProfile(
                    vendor_id=user.id,
                    display_name=user.full_name,
                    listing_count="0",
                    is_public=True,
                )
                db.add(profile)
                db.flush()
        if profile:
            current = int(profile.listing_count or 0)
            profile.listing_count = str(max(0, current + delta))


listing_service = ListingService()
