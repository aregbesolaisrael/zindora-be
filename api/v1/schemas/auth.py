"""
Auth Schemas
File: api/v1/schemas/auth.py

All schemas use Pydantic v2 style (model_config, field_validator).
"""

from __future__ import annotations

from typing import Optional, Literal
from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator, ConfigDict


# ---------------------------------------------------------------------------
# Request schemas
# ---------------------------------------------------------------------------

class RegisterRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    full_name: str = Field(..., min_length=2, max_length=150)
    email: EmailStr
    phone: Optional[str] = None
    password: str = Field(..., min_length=8)
    confirm_password: str
    user_type: Literal["buyer", "seller", "business"]
    business_name: Optional[str] = None
    lga: Optional[str] = None
    accept_terms: bool

    @field_validator("accept_terms")
    @classmethod
    def must_accept_terms(cls, v: bool) -> bool:
        if not v:
            raise ValueError("You must accept the terms and conditions.")
        return v

    @model_validator(mode="after")
    def check_passwords_and_business_name(self) -> "RegisterRequest":
        if self.password != self.confirm_password:
            raise ValueError("Passwords do not match.")
        if self.user_type in ("seller", "business") and not self.business_name:
            raise ValueError("business_name is required for seller and business accounts.")
        return self


class LoginRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    email: EmailStr
    password: str


class RefreshTokenRequest(BaseModel):
    refresh_token: str


class LogoutRequest(BaseModel):
    refresh_token: str


class ForgotPasswordRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str
    new_password: str = Field(..., min_length=8)
    confirm_password: str

    @model_validator(mode="after")
    def check_passwords_match(self) -> "ResetPasswordRequest":
        if self.new_password != self.confirm_password:
            raise ValueError("Passwords do not match.")
        return self


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str = Field(..., min_length=8)


class SendOTPRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    email: EmailStr
    purpose: Literal["email_verification", "phone_verification", "login_2fa"]


class VerifyOTPRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    email: EmailStr
    otp: str = Field(..., min_length=6, max_length=6)
    purpose: Literal["email_verification", "phone_verification", "login_2fa"]


class ResendVerificationRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    email: EmailStr


class VerifyEmailRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    token: str


# ---------------------------------------------------------------------------
# Response schemas (imported from user schema to avoid circular import)
# ---------------------------------------------------------------------------

class MessageResponse(BaseModel):
    message: str


class OTPSentResponse(BaseModel):
    message: str
    expires_in: int = 600


class OTPVerifiedResponse(BaseModel):
    verified: bool
