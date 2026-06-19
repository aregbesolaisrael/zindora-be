"""
Auth Routes
File: api/v1/routes/auth_route.py

All authentication endpoints. Rate limiting via existing custom decorator.
"""

import secrets
from typing import Optional

from fastapi import APIRouter, Depends, Query, Request, status
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from api.db.database import get_db
from api.utils.jwt_handler import get_current_active_user
from api.utils.rate_limiter import rate_limiter
from api.utils.settings import settings
from api.utils.success_response import success_response
from api.v1.schemas.auth import (
    ChangePasswordRequest,
    ForgotPasswordRequest,
    LoginRequest,
    LogoutRequest,
    MessageResponse,
    OTPSentResponse,
    OTPVerifiedResponse,
    RefreshTokenRequest,
    RegisterRequest,
    ResendVerificationRequest,
    ResetPasswordRequest,
    SendOTPRequest,
    VerifyOTPRequest,
    VerifyEmailRequest,
)
from api.v1.services.auth import auth_service

auth = APIRouter(prefix="/auth", tags=["Authentication"])


# ---------------------------------------------------------------------------
# Registration & email verification
# ---------------------------------------------------------------------------

@auth.post(
    "/register",
    status_code=status.HTTP_201_CREATED,
    summary="Register a new user account",
)
@rate_limiter(max_calls=5, time_frame=60)
async def register(
    request: Request,
    body: RegisterRequest,
    db: Session = Depends(get_db),
):
    """
    Create a new account. Sends an email verification link.
    Rate limited to 5 requests/min per IP.
    """
    result = auth_service.register(body.model_dump(), db)
    return success_response(
        status_code=status.HTTP_201_CREATED,
        message=result["message"],
    )


@auth.get(
    "/verify-email",
    status_code=status.HTTP_200_OK,
    summary="Verify email address via token link (GET — triggered by email link click)",
)
def verify_email_get(
    token: str = Query(..., description="Email verification token from the link"),
    db: Session = Depends(get_db),
):
    """
    Handles the link clicked in the verification email.
    After verifying the token the user is redirected to the frontend.
    """
    result = auth_service.verify_email(token, db)
    # Redirect to frontend if configured, otherwise return JSON
    frontend = settings.FRONTEND_URL.rstrip("/")
    if frontend:
        redirect_path = "/email-verified" if result["message"] == "Email verified successfully." else "/login"
        return RedirectResponse(
            url=f"{frontend}{redirect_path}?verified=true",
            status_code=status.HTTP_302_FOUND,
        )
    return success_response(
        status_code=status.HTTP_200_OK,
        message=result["message"],
    )


@auth.post(
    "/verify-email",
    status_code=status.HTTP_200_OK,
    summary="Verify email address via token (POST — for programmatic API calls)",
)
def verify_email(
    body: VerifyEmailRequest,
    db: Session = Depends(get_db),
):
    result = auth_service.verify_email(body.token, db)
    return success_response(
        status_code=status.HTTP_200_OK,
        message=result["message"],
    )


@auth.post(
    "/resend-verification",
    status_code=status.HTTP_200_OK,
    summary="Resend email verification link",
)
@rate_limiter(max_calls=3, time_frame=60)
async def resend_verification(
    request: Request,
    body: ResendVerificationRequest,
    db: Session = Depends(get_db),
):
    """Always returns 200 to prevent user enumeration."""
    result = auth_service.resend_verification(body.email, db)
    return success_response(
        status_code=status.HTTP_200_OK,
        message=result["message"],
    )


# ---------------------------------------------------------------------------
# Login / logout / token refresh
# ---------------------------------------------------------------------------

@auth.post(
    "/login",
    status_code=status.HTTP_200_OK,
    summary="Log in with email and password",
)
@rate_limiter(max_calls=10, time_frame=60)
async def login(
    request: Request,
    body: LoginRequest,
    db: Session = Depends(get_db),
):
    """
    Returns access_token + refresh_token + UserRead on success.
    Rate limited to 10 requests/min per IP.
    """
    result = auth_service.login(body.email, body.password, db)
    return success_response(
        status_code=status.HTTP_200_OK,
        message="Login successful.",
        data=result,
    )


@auth.post(
    "/refresh",
    status_code=status.HTTP_200_OK,
    summary="Rotate refresh token — issue new access + refresh tokens",
)
def refresh_tokens(
    body: RefreshTokenRequest,
    db: Session = Depends(get_db),
):
    result = auth_service.refresh_tokens(body.refresh_token, db)
    return success_response(
        status_code=status.HTTP_200_OK,
        message="Tokens refreshed.",
        data=result,
    )


@auth.post(
    "/logout",
    status_code=status.HTTP_200_OK,
    summary="Revoke refresh token (logout)",
)
def logout(
    body: LogoutRequest,
    db: Session = Depends(get_db),
):
    result = auth_service.logout(body.refresh_token, db)
    return success_response(
        status_code=status.HTTP_200_OK,
        message=result["message"],
    )


# ---------------------------------------------------------------------------
# OTP
# ---------------------------------------------------------------------------

@auth.post(
    "/send-otp",
    status_code=status.HTTP_200_OK,
    summary="Send a 6-digit OTP to email",
)
@rate_limiter(max_calls=3, time_frame=600)
async def send_otp(
    request: Request,
    body: SendOTPRequest,
    db: Session = Depends(get_db),
):
    """Rate limited to 3 requests per 10 min per IP."""
    result = auth_service.send_otp(body.email, body.purpose, db)
    return success_response(
        status_code=status.HTTP_200_OK,
        message=result["message"],
        data={"expires_in": result["expires_in"]},
    )


@auth.post(
    "/verify-otp",
    status_code=status.HTTP_200_OK,
    summary="Verify a 6-digit OTP code",
)
def verify_otp(
    body: VerifyOTPRequest,
    db: Session = Depends(get_db),
):
    result = auth_service.verify_otp(body.email, body.otp, body.purpose, db)
    return success_response(
        status_code=status.HTTP_200_OK,
        message="OTP verified.",
        data=result,
    )


# ---------------------------------------------------------------------------
# Password management
# ---------------------------------------------------------------------------

@auth.post(
    "/forgot-password",
    status_code=status.HTTP_200_OK,
    summary="Request a password reset link",
)
@rate_limiter(max_calls=3, time_frame=900)
async def forgot_password(
    request: Request,
    body: ForgotPasswordRequest,
    db: Session = Depends(get_db),
):
    """Always returns 200. Rate limited to 3 per 15 min per IP."""
    result = auth_service.forgot_password(body.email, db)
    return success_response(
        status_code=status.HTTP_200_OK,
        message=result["message"],
    )


@auth.post(
    "/reset-password",
    status_code=status.HTTP_200_OK,
    summary="Reset password using token from email",
)
def reset_password(
    body: ResetPasswordRequest,
    db: Session = Depends(get_db),
):
    result = auth_service.reset_password(body.token, body.new_password, db)
    return success_response(
        status_code=status.HTTP_200_OK,
        message=result["message"],
    )


@auth.patch(
    "/change-password",
    status_code=status.HTTP_200_OK,
    summary="Change password (authenticated)",
)
def change_password(
    body: ChangePasswordRequest,
    current_user=Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    result = auth_service.change_password(
        body.current_password, body.new_password, current_user, db
    )
    return success_response(
        status_code=status.HTTP_200_OK,
        message=result["message"],
    )


# ---------------------------------------------------------------------------
# OAuth — Google + Apple
# ---------------------------------------------------------------------------

@auth.get(
    "/oauth/{provider}",
    status_code=status.HTTP_307_TEMPORARY_REDIRECT,
    summary="Redirect to OAuth provider consent screen",
)
def oauth_redirect(
    provider: str,
    request: Request,
):
    from api.utils.oauth import get_google_auth_url, get_apple_auth_url

    if provider not in ("google", "apple"):
        from fastapi import HTTPException
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported OAuth provider: {provider}",
        )

    # Generate CSRF state token and store in session
    state = secrets.token_urlsafe(32)
    request.session["oauth_state"] = state

    redirect_uri = f"{settings.APP_URL}/api/v1/auth/oauth/{provider}/callback"

    if provider == "google":
        auth_url = get_google_auth_url(redirect_uri, state)
    else:
        auth_url = get_apple_auth_url(redirect_uri, state)

    return RedirectResponse(url=auth_url)


@auth.get(
    "/oauth/{provider}/callback",
    status_code=status.HTTP_200_OK,
    summary="OAuth callback — issue tokens and redirect to frontend",
)
def oauth_callback(
    provider: str,
    request: Request,
    code: str = Query(...),
    state: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    from fastapi import HTTPException
    from api.utils.oauth import exchange_google_code, exchange_apple_code

    if provider not in ("google", "apple"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported OAuth provider: {provider}",
        )

    # Validate CSRF state
    session_state = request.session.get("oauth_state")
    if not state or not secrets.compare_digest(state, session_state or ""):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid OAuth state parameter.",
        )

    redirect_uri = f"{settings.APP_URL}/api/v1/auth/oauth/{provider}/callback"

    if provider == "google":
        profile = exchange_google_code(code, redirect_uri)
        provider_user_id = profile.get("sub", "")
    else:
        # Apple returns id_token; for simplicity decode from payload
        token_data = exchange_apple_code(code, redirect_uri)
        import json, base64
        id_token = token_data.get("id_token", "")
        # Decode payload without verification (signature verified by jose in future)
        parts = id_token.split(".")
        if len(parts) >= 2:
            padded = parts[1] + "=="
            apple_payload = json.loads(base64.b64decode(padded).decode())
            profile = {
                "email": apple_payload.get("email"),
                "name": apple_payload.get("name", ""),
                "picture": None,
            }
            provider_user_id = apple_payload.get("sub", "")
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid Apple ID token.",
            )

    result = auth_service.handle_oauth_callback(
        provider, profile, provider_user_id, db
    )

    # Redirect to frontend with token in query param
    access_token = result["access_token"]
    return RedirectResponse(
        url=f"{settings.FRONTEND_URL}/oauth-callback?token={access_token}"
    )
