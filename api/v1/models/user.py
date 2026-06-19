"""
User Model
File: api/v1/models/user.py
"""

import enum
from sqlalchemy import Column, String, Boolean, Float, Integer, Enum as SAEnum
from sqlalchemy.orm import relationship

from api.v1.models.base_model import BaseTableModel


class UserType(str, enum.Enum):
    buyer = "buyer"
    seller = "seller"
    business = "business"


class SystemRole(str, enum.Enum):
    user = "user"
    moderator = "moderator"
    admin = "admin"


class OAuthProvider(str, enum.Enum):
    google = "google"
    apple = "apple"


class User(BaseTableModel):
    """
    User model — two independent role axes:
      user_type   = marketplace role chosen at signup (buyer / seller / business)
      system_role = internal RBAC role (user / moderator / admin)

    A seller with system_role=admin is both a marketplace seller AND a platform admin.
    These fields must never be merged.
    """

    __tablename__ = "users"

    email = Column(String, unique=True, index=True, nullable=False)
    hashed_password = Column(String, nullable=True)  # Null for OAuth-only accounts

    full_name = Column(String, nullable=False)        # Frontend: name
    phone = Column(String, nullable=True)
    avatar_url = Column(String, nullable=True)

    is_active = Column(Boolean, default=False)         # True after email verification
    is_verified = Column(Boolean, default=False)       # Frontend: verified (vendor-verified)

    user_type = Column(
        SAEnum(UserType, name="usertype", create_type=True),
        nullable=False,
        default=UserType.buyer,
    )
    system_role = Column(
        SAEnum(SystemRole, name="systemrole", create_type=True),
        nullable=False,
        default=SystemRole.user,
    )

    business_name = Column(String, nullable=True)      # Seller / business types only
    lga = Column(String, nullable=True)                # Nigerian Local Government Area

    rating = Column(Float, nullable=True)
    review_count = Column(Integer, default=0)

    # OAuth
    oauth_provider = Column(
        SAEnum(OAuthProvider, name="oauthprovider", create_type=True),
        nullable=True,
    )
    oauth_provider_id = Column(String, nullable=True)

    # Relationships
    token_blacklist = relationship(
        "TokenBlacklist", back_populates="user", cascade="all, delete-orphan"
    )
    otp_codes = relationship(
        "OTPCode", back_populates="user", cascade="all, delete-orphan"
    )
    vendor_verification = relationship(
        "VendorVerification",
        back_populates="vendor",
        uselist=False,
        cascade="all, delete-orphan",
    )

    # Marketplace relationships
    vendor_profile = relationship(
        "VendorProfile",
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan",
    )
    listings = relationship(
        "Listing", back_populates="vendor", cascade="all, delete-orphan"
    )
    favorites = relationship(
        "FavoriteListing", back_populates="user", cascade="all, delete-orphan"
    )
    verification_applications = relationship(
        "VendorVerificationApplication",
        back_populates="vendor",
        foreign_keys="VendorVerificationApplication.vendor_id",
        order_by="VendorVerificationApplication.created_at",
    )

    # Chat relationships
    buyer_chat_rooms = relationship(
        "ChatRoom",
        foreign_keys="ChatRoom.buyer_id",
        back_populates="buyer",
        cascade="all, delete-orphan",
    )
    seller_chat_rooms = relationship(
        "ChatRoom",
        foreign_keys="ChatRoom.seller_id",
        back_populates="seller",
        cascade="all, delete-orphan",
    )
    sent_messages = relationship(
        "ChatMessage",
        back_populates="sender",
    )
