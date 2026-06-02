"""
Authentication Service
File: api/v1/services/auth.py

All auth business logic. Routes are thin — all DB queries and logic live here.
"""

import hmac
import secrets
import string
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status
from passlib.context import CryptContext
from sqlalchemy.orm import Session

from api.utils.jwt_handler import (
    create_access_token,
    create_refresh_token,
    create_email_verification_token,
    create_password_reset_token,
    verify_purpose_token,
    verify_refresh_token,
)
from api.utils.settings import settings
from api.v1.models.user import User, UserType, SystemRole, OAuthProvider
from api.v1.models.token_blacklist import TokenBlacklist
from api.v1.models.otp_code import OTPCode, OTPPurpose
from api.v1.schemas.user import UserRead, TokenResponse

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto", bcrypt__rounds=12)


def _hash_password(plain: str) -> str:
    return pwd_context.hash(plain)


def _verify_password(plain: str, hashed: str) -> bool:
    """Constant-time comparison via passlib (wraps hmac.compare_digest internally)."""
    return pwd_context.verify(plain, hashed)


def _generate_otp_code() -> str:
    """Cryptographically random 6-digit numeric string."""
    return "".join(secrets.choice(string.digits) for _ in range(6))


def _build_token_response(user: User, db: Session) -> dict:
    """Issue access + refresh tokens and return the full TokenResponse payload."""
    payload = {"user_id": user.id, "email": user.email}
    access_token = create_access_token(payload)
    refresh_token, jti, expires_at = create_refresh_token(payload)

    # Persist refresh-token JTI so we can blacklist it on logout / rotation
    blacklist_entry = TokenBlacklist(
        token_jti=jti,
        user_id=user.id,
        expires_at=expires_at,
        # revoked_at = None means the token is currently valid
    )
    db.add(blacklist_entry)
    db.commit()

    return {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "token_type": "bearer",
        "user": UserRead.from_orm_model(user),
    }


class AuthService:
    """Authentication service — registration, login, OTP, OAuth, password management."""

    # -----------------------------------------------------------------------
    # Registration
    # -----------------------------------------------------------------------

    def register(self, data: dict, db: Session) -> dict:
        """
        Create a new user account.
        - Validates unique email
        - Hashes password (bcrypt, cost 12)
        - Sets is_active=False, is_verified=False
        - Sends email verification link
        Returns {"message": "..."}
        """
        from api.utils.email import send_verification_email

        existing = db.query(User).filter(User.email == data["email"]).first()
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this email already exists.",
            )

        user = User(
            email=data["email"],
            hashed_password=_hash_password(data["password"]),
            full_name=data["full_name"],
            phone=data.get("phone"),
            user_type=UserType(data["user_type"]),
            system_role=SystemRole.user,
            business_name=data.get("business_name"),
            lga=data.get("lga"),
            is_active=False,
            is_verified=False,
        )
        db.add(user)
        db.commit()
        db.refresh(user)

        token = create_email_verification_token(user.email)
        send_verification_email(user.email, user.full_name, token)

        return {"message": "Account created. Please verify your email."}

    # -----------------------------------------------------------------------
    # Login
    # -----------------------------------------------------------------------

    def login(self, email: str, password: str, db: Session) -> dict:
        """
        Validate credentials and issue tokens.
        Uses generic error for missing user to prevent user enumeration.
        """
        user = db.query(User).filter(User.email == email).first()

        # Generic error — do NOT reveal whether email exists
        invalid_creds = HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials.",
        )

        if user is None:
            # Perform dummy hash to prevent timing attacks
            _verify_password("dummy", "$2b$12$dummy.hash.used.to.prevent.timing.attacks.xx")
            raise invalid_creds

        if not _verify_password(password, user.hashed_password or ""):
            raise invalid_creds

        if not user.is_active:
            if not user.is_verified:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Please verify your email before logging in.",
                    headers={"X-Error-Code": "EMAIL_NOT_VERIFIED"},
                )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Account is deactivated.",
                headers={"X-Error-Code": "ACCOUNT_DEACTIVATED"},
            )

        return _build_token_response(user, db)

    # -----------------------------------------------------------------------
    # Token refresh
    # -----------------------------------------------------------------------

    def refresh_tokens(self, refresh_token: str, db: Session) -> dict:
        """
        Validate refresh token JTI (not revoked), rotate tokens atomically.
        Old JTI is blacklisted before new tokens are issued.
        """
        payload = verify_refresh_token(refresh_token)
        jti = payload.get("jti")
        user_id = payload.get("user_id")

        # Look up the JTI row — must exist and NOT be revoked
        entry = (
            db.query(TokenBlacklist)
            .filter(
                TokenBlacklist.token_jti == jti,
                TokenBlacklist.user_id == user_id,
                TokenBlacklist.revoked_at.is_(None),
            )
            .first()
        )
        if entry is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Refresh token has been revoked or is invalid.",
            )

        user = db.query(User).filter(User.id == user_id).first()
        if user is None or not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User not found or inactive.",
            )

        # Revoke old JTI atomically
        entry.revoked_at = datetime.now(timezone.utc)
        db.commit()

        return _build_token_response(user, db)

    # -----------------------------------------------------------------------
    # Logout
    # -----------------------------------------------------------------------

    def logout(self, refresh_token: str, db: Session) -> dict:
        """Revoke the refresh token JTI."""
        try:
            payload = verify_refresh_token(refresh_token)
            jti = payload.get("jti")
            entry = (
                db.query(TokenBlacklist)
                .filter(
                    TokenBlacklist.token_jti == jti,
                    TokenBlacklist.revoked_at.is_(None),
                )
                .first()
            )
            if entry:
                entry.revoked_at = datetime.now(timezone.utc)
                db.commit()
        except Exception:
            pass  # Logout is always successful from the client's perspective

        return {"message": "Logged out successfully."}

    # -----------------------------------------------------------------------
    # Email verification
    # -----------------------------------------------------------------------

    def verify_email(self, token: str, db: Session) -> dict:
        """Activate the user account after clicking the email link."""
        from api.utils.email import send_welcome_email

        payload = verify_purpose_token(token, "email_verification")
        email = payload.get("sub")

        user = db.query(User).filter(User.email == email).first()
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid verification link.",
            )
        if user.is_active:
            return {"message": "Email already verified."}

        user.is_active = True
        user.is_verified = True
        db.commit()

        send_welcome_email(user.email, user.full_name)
        return {"message": "Email verified successfully."}

    # -----------------------------------------------------------------------
    # Resend verification
    # -----------------------------------------------------------------------

    def resend_verification(self, email: str, db: Session) -> dict:
        """
        Always returns 200 to prevent user enumeration.
        Throttle: 1 resend per 60 seconds (enforced by rate_limiter decorator on route).
        """
        from api.utils.email import send_verification_email

        user = db.query(User).filter(User.email == email).first()
        if user is None:
            return {"message": "If this email exists, a verification link has been sent."}
        if user.is_active:
            return {"message": "Already verified."}

        token = create_email_verification_token(user.email)
        send_verification_email(user.email, user.full_name, token)
        return {"message": "If this email exists, a verification link has been sent."}

    # -----------------------------------------------------------------------
    # OTP
    # -----------------------------------------------------------------------

    def send_otp(self, email: str, purpose: str, db: Session) -> dict:
        """Generate and send a 6-digit OTP. Rate limit: 3 per 10 min (on route)."""
        from api.utils.email import send_otp_email

        user = db.query(User).filter(User.email == email).first()
        full_name = user.full_name if user else "there"
        user_id = user.id if user else None

        code = _generate_otp_code()
        code_hash = pwd_context.hash(code)
        expires_at = datetime.now(timezone.utc) + timedelta(minutes=10)

        otp = OTPCode(
            user_id=user_id,
            email=email,
            code_hash=code_hash,
            purpose=OTPPurpose(purpose),
            expires_at=expires_at,
        )
        db.add(otp)
        db.commit()

        send_otp_email(email, full_name, code)
        return {"message": "OTP sent.", "expires_in": 600}

    def verify_otp(self, email: str, otp_code: str, purpose: str, db: Session) -> dict:
        """
        Validate the OTP.
        - Constant-time comparison via passlib
        - Increment attempt_count on failure
        - Invalidate after 5 failed attempts
        """
        now = datetime.now(timezone.utc)
        record = (
            db.query(OTPCode)
            .filter(
                OTPCode.email == email,
                OTPCode.purpose == OTPPurpose(purpose),
                OTPCode.used == False,
                OTPCode.expires_at > now,
            )
            .order_by(OTPCode.created_at.desc())
            .first()
        )

        if record is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No valid OTP found. Please request a new one.",
            )

        if record.attempt_count >= 5:
            record.used = True
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many failed attempts. Please request a new OTP.",
            )

        if not pwd_context.verify(otp_code, record.code_hash):
            record.attempt_count += 1
            db.commit()
            remaining = 5 - record.attempt_count
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid OTP. {remaining} attempt(s) remaining.",
            )

        record.used = True
        db.commit()
        return {"verified": True}

    # -----------------------------------------------------------------------
    # Password reset
    # -----------------------------------------------------------------------

    def forgot_password(self, email: str, db: Session) -> dict:
        """Always returns 200. Sends reset link only if user exists."""
        from api.utils.email import send_password_reset_email

        user = db.query(User).filter(User.email == email).first()
        if user and user.is_active:
            token = create_password_reset_token(user.email)
            send_password_reset_email(user.email, user.full_name, token)

        return {"message": "If this email is registered, a reset link has been sent."}

    def reset_password(
        self, token: str, new_password: str, db: Session
    ) -> dict:
        """Verify reset token, update password, revoke all refresh tokens."""
        payload = verify_purpose_token(token, "password_reset")
        email = payload.get("sub")

        user = db.query(User).filter(User.email == email).first()
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid reset link.",
            )

        user.hashed_password = _hash_password(new_password)

        # Revoke all active refresh tokens for this user
        db.query(TokenBlacklist).filter(
            TokenBlacklist.user_id == user.id,
            TokenBlacklist.revoked_at.is_(None),
        ).update({"revoked_at": datetime.now(timezone.utc)})

        db.commit()
        return {"message": "Password reset successfully."}

    def change_password(
        self, current_password: str, new_password: str, user: User, db: Session
    ) -> dict:
        """Verify current password then update. Revoke all refresh tokens."""
        if not user.hashed_password or not _verify_password(
            current_password, user.hashed_password
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Current password is incorrect.",
            )

        user.hashed_password = _hash_password(new_password)

        # Revoke all active refresh tokens
        db.query(TokenBlacklist).filter(
            TokenBlacklist.user_id == user.id,
            TokenBlacklist.revoked_at.is_(None),
        ).update({"revoked_at": datetime.now(timezone.utc)})

        db.commit()
        return {"message": "Password changed successfully."}

    # -----------------------------------------------------------------------
    # OAuth
    # -----------------------------------------------------------------------

    def handle_oauth_callback(
        self,
        provider: str,
        profile: dict,
        provider_user_id: str,
        db: Session,
    ) -> dict:
        """
        Upsert user from OAuth profile:
          - Email exists → link provider to existing account
          - New email → create account (is_active=True, is_verified=True, user_type=buyer)
        Returns full token response.
        """
        email = profile.get("email")
        if not email:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="OAuth provider did not return an email address.",
            )

        user = db.query(User).filter(User.email == email).first()

        if user is None:
            # New user via OAuth
            user = User(
                email=email,
                full_name=profile.get("name") or email.split("@")[0],
                avatar_url=profile.get("picture"),
                is_active=True,
                is_verified=True,
                user_type=UserType.buyer,
                system_role=SystemRole.user,
                oauth_provider=OAuthProvider(provider),
                oauth_provider_id=provider_user_id,
                hashed_password=None,
            )
            db.add(user)
        else:
            # Link provider to existing account
            user.oauth_provider = OAuthProvider(provider)
            user.oauth_provider_id = provider_user_id
            if not user.avatar_url and profile.get("picture"):
                user.avatar_url = profile.get("picture")

        db.commit()
        db.refresh(user)

        return _build_token_response(user, db)


auth_service = AuthService()