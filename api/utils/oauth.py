"""
OAuth Helpers
File: api/utils/oauth.py

Google + Apple OAuth via httpx (no authlib dependency required).
Uses standard OAuth 2.0 authorization code flow.
"""

import httpx
from fastapi import HTTPException, status

from api.utils.settings import settings

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v3/userinfo"

APPLE_AUTH_URL = "https://appleid.apple.com/auth/authorize"
APPLE_TOKEN_URL = "https://appleid.apple.com/auth/token"


# ---------------------------------------------------------------------------
# Google OAuth
# ---------------------------------------------------------------------------

def get_google_auth_url(redirect_uri: str, state: str) -> str:
    """Build the Google consent screen URL."""
    params = {
        "client_id": settings.GOOGLE_CLIENT_ID,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "access_type": "offline",
    }
    query = "&".join(f"{k}={v}" for k, v in params.items())
    return f"{GOOGLE_AUTH_URL}?{query}"


def exchange_google_code(code: str, redirect_uri: str) -> dict:
    """
    Exchange authorization code for tokens, then fetch user profile.
    Returns: {"email": ..., "name": ..., "picture": ..., "sub": ...}
    Raises 400 if exchange fails.
    """
    with httpx.Client() as client:
        token_resp = client.post(
            GOOGLE_TOKEN_URL,
            data={
                "code": code,
                "client_id": settings.GOOGLE_CLIENT_ID,
                "client_secret": settings.GOOGLE_CLIENT_SECRET,
                "redirect_uri": redirect_uri,
                "grant_type": "authorization_code",
            },
        )
        if token_resp.status_code != 200:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Failed to exchange Google authorization code.",
            )
        token_data = token_resp.json()
        access_token = token_data.get("access_token")

        userinfo_resp = client.get(
            GOOGLE_USERINFO_URL,
            headers={"Authorization": f"Bearer {access_token}"},
        )
        if userinfo_resp.status_code != 200:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Failed to fetch Google user profile.",
            )
        return userinfo_resp.json()


# ---------------------------------------------------------------------------
# Apple OAuth (stub — requires Apple developer account + private key)
# ---------------------------------------------------------------------------

def get_apple_auth_url(redirect_uri: str, state: str) -> str:
    """Build the Apple consent screen URL."""
    params = {
        "client_id": settings.APPLE_CLIENT_ID,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": "openid name email",
        "state": state,
        "response_mode": "form_post",
    }
    query = "&".join(f"{k}={v}" for k, v in params.items())
    return f"{APPLE_AUTH_URL}?{query}"


def exchange_apple_code(code: str, redirect_uri: str) -> dict:
    """
    Exchange Apple authorization code for tokens.
    Note: Apple requires a client_secret JWT signed with an ES256 private key.
    Populate APPLE_CLIENT_SECRET in .env with the pre-generated signed JWT
    (valid for up to 6 months per Apple's guidelines).
    """
    with httpx.Client() as client:
        token_resp = client.post(
            APPLE_TOKEN_URL,
            data={
                "code": code,
                "client_id": settings.APPLE_CLIENT_ID,
                "client_secret": settings.APPLE_CLIENT_SECRET,
                "redirect_uri": redirect_uri,
                "grant_type": "authorization_code",
            },
        )
        if token_resp.status_code != 200:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Failed to exchange Apple authorization code.",
            )
        return token_resp.json()
