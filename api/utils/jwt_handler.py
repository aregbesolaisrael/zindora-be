"""
JWT Token Handler
File: api/utils/jwt_handler.py

Provides:
  - create_access_token / create_refresh_token  (with JTI claim)
  - verify_token / verify_refresh_token
  - get_current_user                            (decode JWT → User or 401)
  - get_current_active_user                     (+ is_active check)
  - require_verified_user                       (+ is_verified check)
  - require_user_type(*types)                   (marketplace role guard — user_type axis)
  - require_system_role(*roles)                 (platform RBAC guard — system_role axis)
"""

import uuid
import hmac
from datetime import datetime, timedelta, timezone
from typing import Optional, Dict, Literal

from jose import JWTError, jwt
from fastapi import HTTPException, status, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from api.utils.settings import settings
from api.db.database import get_db

SECRET_KEY = settings.SECRET_KEY
ALGORITHM = settings.ALGORITHM

# Security scheme — Bearer token in Authorization header
security = HTTPBearer()


# ---------------------------------------------------------------------------
# Token creation
# ---------------------------------------------------------------------------

def _make_jti() -> str:
    """Generate a unique JWT ID for blacklist tracking."""
    return str(uuid.uuid4())


def create_access_token(
    data: dict,
    expires_delta: Optional[timedelta] = None,
) -> str:
    """
    Create a short-lived JWT access token.
    Default TTL: ACCESS_TOKEN_EXPIRE_MINUTES from settings.
    """
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (
        expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    to_encode.update(
        {
            "exp": expire,
            "iat": datetime.now(timezone.utc),
            "jti": _make_jti(),
            "type": "access",
        }
    )
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


def create_refresh_token(data: dict) -> tuple[str, str, datetime]:
    """
    Create a long-lived JWT refresh token.
    Returns (encoded_token, jti, expires_at) — caller must persist jti in DB.
    TTL: REFRESH_TOKEN_EXPIRE_DAYS from settings (default 7 days).
    """
    to_encode = data.copy()
    jti = _make_jti()
    expires_at = datetime.now(timezone.utc) + timedelta(
        days=settings.REFRESH_TOKEN_EXPIRE_DAYS
    )
    to_encode.update(
        {
            "exp": expires_at,
            "iat": datetime.now(timezone.utc),
            "jti": jti,
            "type": "refresh",
        }
    )
    token = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return token, jti, expires_at


def create_email_verification_token(email: str) -> str:
    """Single-use signed JWT for email verification links (24-hour TTL)."""
    return jwt.encode(
        {
            "sub": email,
            "purpose": "email_verification",
            "jti": _make_jti(),
            "exp": datetime.now(timezone.utc) + timedelta(hours=24),
            "iat": datetime.now(timezone.utc),
        },
        SECRET_KEY,
        algorithm=ALGORITHM,
    )


def create_password_reset_token(email: str) -> str:
    """Single-use signed JWT for password reset links (1-hour TTL)."""
    return jwt.encode(
        {
            "sub": email,
            "purpose": "password_reset",
            "jti": _make_jti(),
            "exp": datetime.now(timezone.utc) + timedelta(hours=1),
            "iat": datetime.now(timezone.utc),
        },
        SECRET_KEY,
        algorithm=ALGORITHM,
    )


# ---------------------------------------------------------------------------
# Token verification
# ---------------------------------------------------------------------------

def verify_token(token: str) -> Dict:
    """Decode and verify an access token. Raises 401 on failure."""
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        return payload
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )


def verify_refresh_token(token: str) -> Dict:
    """Decode and verify a refresh token. Raises 401 if not a refresh token."""
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        if payload.get("type") != "refresh":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token type",
                headers={"WWW-Authenticate": "Bearer"},
            )
        return payload
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token",
            headers={"WWW-Authenticate": "Bearer"},
        )


def verify_purpose_token(token: str, expected_purpose: str) -> Dict:
    """
    Decode a signed purpose token (email verification / password reset).
    Raises 400 with a clear message on any failure.
    """
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Token is invalid or has expired.",
        )
    if payload.get("purpose") != expected_purpose:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid token purpose.",
        )
    return payload


# ---------------------------------------------------------------------------
# FastAPI dependencies — core chain
# ---------------------------------------------------------------------------

def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """Decode JWT → User record, or raise 401. Does NOT check is_active."""
    # Import here to avoid circular import at module load time
    from api.v1.models.user import User

    token = credentials.credentials
    payload = verify_token(token)

    user_id: Optional[str] = payload.get("user_id")
    if user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


def get_current_active_user(
    current_user=Depends(get_current_user),
):
    """Extends get_current_user — additionally enforces is_active."""
    if not current_user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is deactivated.",
            headers={"X-Error-Code": "ACCOUNT_DEACTIVATED"},
        )
    return current_user


def require_verified_user(
    current_user=Depends(get_current_active_user),
):
    """Extends get_current_active_user — additionally enforces is_verified (email confirmed)."""
    if not current_user.is_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Please verify your email before accessing this resource.",
            headers={"X-Error-Code": "EMAIL_NOT_VERIFIED"},
        )
    return current_user


# ---------------------------------------------------------------------------
# RBAC dependency factories — two independent axes
# ---------------------------------------------------------------------------

def require_user_type(*types: Literal["buyer", "seller", "business"]):
    """
    Marketplace role guard (user_type axis).
    Usage:  Depends(require_user_type("seller", "business"))
    """
    def dep(current_user=Depends(get_current_active_user)):
        if current_user.user_type.value not in types:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"This action requires user type: {', '.join(types)}",
            )
        return current_user
    return dep


def require_system_role(*roles: Literal["user", "moderator", "admin"]):
    """
    Platform RBAC guard (system_role axis).
    Usage:  Depends(require_system_role("admin", "moderator"))
    """
    def dep(current_user=Depends(get_current_active_user)):
        if current_user.system_role.value not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Insufficient permissions. Required: {', '.join(roles)}",
            )
        return current_user
    return dep
