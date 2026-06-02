"""
Vendor Profile Service
File: api/v1/services/vendor_profile_service.py

Manages vendor storefront profiles. Auto-creates profile on first access.
"""

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from api.v1.models.vendor_profile import VendorProfile
from api.v1.models.user import User, UserType
from api.v1.schemas.vendor_profile import VendorProfilePublicRead, VendorProfilePrivateRead


class VendorProfileService:

    def _get_or_404_user(self, vendor_id: str, db: Session) -> User:
        user = db.query(User).filter(User.id == vendor_id).first()
        if not user:
            raise HTTPException(status_code=404, detail="Vendor not found.")
        return user

    def get_or_create_profile(self, user: User, db: Session) -> VendorProfile:
        """Ensure a VendorProfile exists for this user; create lazily if not."""
        profile = db.query(VendorProfile).filter(VendorProfile.vendor_id == user.id).first()
        if not profile:
            profile = VendorProfile(
                vendor_id=user.id,
                display_name=user.full_name,
                listing_count="0",
                is_public=True,
            )
            db.add(profile)
            db.commit()
            db.refresh(profile)
        return profile

    def get_my_profile(self, user: User, db: Session) -> dict:
        if user.user_type not in (UserType.seller, UserType.business):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only seller or business accounts have a vendor profile.",
            )
        profile = self.get_or_create_profile(user, db)
        return VendorProfilePrivateRead.from_orm_model(profile, user).model_dump()

    def update_profile(self, body: dict, user: User, db: Session) -> dict:
        if user.user_type not in (UserType.seller, UserType.business):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only seller or business accounts have a vendor profile.",
            )
        profile = self.get_or_create_profile(user, db)
        allowed = {
            "display_name", "bio", "cover_url", "state", "city",
            "website", "instagram_url", "facebook_url", "tiktok_url",
            "show_contact", "business_phone", "is_public",
        }
        for field, value in body.items():
            if field in allowed and value is not None:
                setattr(profile, field, value)
        db.commit()
        db.refresh(profile)
        return VendorProfilePrivateRead.from_orm_model(profile, user).model_dump()

    def get_public_profile(self, vendor_id: str, db: Session) -> dict:
        user = self._get_or_404_user(vendor_id, db)
        if user.user_type not in (UserType.seller, UserType.business):
            raise HTTPException(status_code=404, detail="Vendor not found.")
        profile = db.query(VendorProfile).filter(VendorProfile.vendor_id == vendor_id).first()
        if not profile or not profile.is_public:
            raise HTTPException(status_code=404, detail="Vendor profile not found or not public.")
        return VendorProfilePublicRead.from_orm_model(profile, user).model_dump()


vendor_profile_service = VendorProfileService()
