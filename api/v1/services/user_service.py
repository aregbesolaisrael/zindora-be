"""
User Service
File: api/v1/services/user_service.py
"""

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from api.v1.models.user import User
from api.v1.schemas.user import UserRead, UserUpdate


class UserService:

    def get_me(self, user: User) -> dict:
        return UserRead.from_orm_model(user).model_dump()

    def update_me(self, updates: dict, user: User, db: Session) -> dict:
        for field, value in updates.items():
            if value is not None and hasattr(user, field):
                setattr(user, field, value)
        db.commit()
        db.refresh(user)
        return UserRead.from_orm_model(user).model_dump()

    def delete_me(self, user: User, db: Session) -> dict:
        db.delete(user)
        db.commit()
        return {"message": "Account deleted successfully."}

    def get_verification_status(self, user: User) -> dict:
        from api.v1.schemas.user import VendorVerificationRead

        if user.vendor_verification is None:
            return {"status": "not_requested", "verification": None}
        vr = VendorVerificationRead.from_orm_model(user.vendor_verification)
        return {"status": vr.status, "verification": vr.model_dump()}

    # Admin: user management
    def list_users(
        self,
        db: Session,
        search: str = None,
        page: int = 1,
        page_size: int = 20,
    ) -> dict:
        q = db.query(User)
        if search:
            like = f"%{search}%"
            q = q.filter(
                (User.email.ilike(like)) | (User.full_name.ilike(like))
            )
        total = q.count()
        users = q.offset((page - 1) * page_size).limit(page_size).all()
        return {
            "items": [UserRead.from_orm_model(u).model_dump() for u in users],
            "total": total,
            "page": page,
            "page_size": page_size,
            "pages": (total + page_size - 1) // page_size,
        }

    def get_user_by_id(self, user_id: str, db: Session) -> dict:
        user = db.query(User).filter(User.id == user_id).first()
        if not user:
            raise HTTPException(status_code=404, detail="User not found.")
        return UserRead.from_orm_model(user).model_dump()

    def update_system_role(self, user_id: str, role: str, db: Session) -> dict:
        from api.v1.models.user import SystemRole
        user = db.query(User).filter(User.id == user_id).first()
        if not user:
            raise HTTPException(status_code=404, detail="User not found.")
        user.system_role = SystemRole(role)
        db.commit()
        return UserRead.from_orm_model(user).model_dump()

    def update_user_type(self, user_id: str, user_type: str, db: Session) -> dict:
        from api.v1.models.user import UserType
        user = db.query(User).filter(User.id == user_id).first()
        if not user:
            raise HTTPException(status_code=404, detail="User not found.")
        user.user_type = UserType(user_type)
        db.commit()
        return UserRead.from_orm_model(user).model_dump()

    def set_active(self, user_id: str, is_active: bool, db: Session) -> dict:
        user = db.query(User).filter(User.id == user_id).first()
        if not user:
            raise HTTPException(status_code=404, detail="User not found.")
        user.is_active = is_active
        db.commit()
        return UserRead.from_orm_model(user).model_dump()

    def delete_user(self, user_id: str, db: Session) -> dict:
        user = db.query(User).filter(User.id == user_id).first()
        if not user:
            raise HTTPException(status_code=404, detail="User not found.")
        db.delete(user)
        db.commit()
        return {"message": "User deleted."}


user_service = UserService()
