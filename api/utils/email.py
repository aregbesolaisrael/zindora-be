"""
Email Utility
File: api/utils/email.py

Sends HTML + plain-text emails via smtplib (SMTP creds from settings).
Templates are Jinja2 HTML files in api/templates/.
Brand colour: #6C2EB9 (Zindora purple).
"""

import smtplib
import ssl
import logging
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from api.utils.settings import settings

logger = logging.getLogger(__name__)

# Template directory: api/templates/
TEMPLATE_DIR = Path(__file__).resolve().parent.parent / "templates"

jinja_env = Environment(
    loader=FileSystemLoader(str(TEMPLATE_DIR)),
    autoescape=select_autoescape(["html"]),
)


def _render(template_name: str, context: dict) -> str:
    """Render a Jinja2 template with the given context."""
    tmpl = jinja_env.get_template(template_name)
    return tmpl.render(**context)


def send_email(
    *,
    to_email: str,
    subject: str,
    template_name: str,
    context: dict,
) -> bool:
    """
    Send a single HTML email.

    Args:
        to_email:      Recipient address.
        subject:       Email subject line.
        template_name: Filename inside api/templates/ (e.g. "email_verification.html").
        context:       Dict of variables passed to the Jinja2 template.

    Returns:
        True on success, False on failure (errors are logged, never raised).
    """
    html_body = _render(template_name, context)

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = f"{settings.MAIL_FROM_NAME} <{settings.MAIL_FROM}>"
    msg["To"] = to_email

    msg.attach(MIMEText(html_body, "html"))

    try:
        if settings.MAIL_TLS:
            context_ssl = ssl.create_default_context()
            with smtplib.SMTP(settings.MAIL_SERVER, settings.MAIL_PORT) as server:
                server.ehlo()
                server.starttls(context=context_ssl)
                server.login(settings.MAIL_USERNAME, settings.MAIL_PASSWORD)
                server.sendmail(settings.MAIL_FROM, to_email, msg.as_string())
        else:
            context_ssl = ssl.create_default_context()
            with smtplib.SMTP_SSL(
                settings.MAIL_SERVER, settings.MAIL_PORT, context=context_ssl
            ) as server:
                server.login(settings.MAIL_USERNAME, settings.MAIL_PASSWORD)
                server.sendmail(settings.MAIL_FROM, to_email, msg.as_string())

        logger.info(f"Email sent to {to_email} | subject: {subject}")
        return True

    except Exception as exc:
        logger.error(f"Failed to send email to {to_email}: {exc}")
        return False


# ---------------------------------------------------------------------------
# Convenience senders (called from services)
# ---------------------------------------------------------------------------

def send_verification_email(to_email: str, full_name: str, token: str) -> bool:
    # Link must point to the backend GET endpoint — clicking a link fires a GET.
    # The backend will verify the token and redirect to the frontend.
    verify_url = f"{settings.APP_URL.rstrip('/')}/api/v1/auth/verify-email?token={token}"
    return send_email(
        to_email=to_email,
        subject="Verify your Zindora account",
        template_name="email_verification.html",
        context={"full_name": full_name, "verify_url": verify_url},
    )


def send_welcome_email(to_email: str, full_name: str) -> bool:
    return send_email(
        to_email=to_email,
        subject="Welcome to Zindora!",
        template_name="welcome.html",
        context={"full_name": full_name, "app_url": settings.FRONTEND_URL},
    )


def send_password_reset_email(to_email: str, full_name: str, token: str) -> bool:
    reset_url = f"{settings.FRONTEND_URL}/reset-password?token={token}"
    return send_email(
        to_email=to_email,
        subject="Reset your Zindora password",
        template_name="password_reset.html",
        context={"full_name": full_name, "reset_url": reset_url},
    )


def send_otp_email(to_email: str, full_name: str, code: str) -> bool:
    return send_email(
        to_email=to_email,
        subject=f"Your Zindora verification code: {code}",
        template_name="otp_code.html",
        context={"full_name": full_name, "code": code},
    )


def send_verification_approved_email(to_email: str, full_name: str) -> bool:
    return send_email(
        to_email=to_email,
        subject="Your vendor verification is approved!",
        template_name="verification_approved.html",
        context={"full_name": full_name, "app_url": settings.FRONTEND_URL},
    )


def send_verification_rejected_email(
    to_email: str, full_name: str, reason: str
) -> bool:
    return send_email(
        to_email=to_email,
        subject="Zindora Vendor Verification Update",
        template_name="verification_rejected.html",
        context={"full_name": full_name, "reason": reason, "app_url": settings.FRONTEND_URL},
    )


def send_agent_assigned_email(
    to_email: str, full_name: str, agent_name: str
) -> bool:
    return send_email(
        to_email=to_email,
        subject="An agent has been assigned to your verification",
        template_name="agent_assigned.html",
        context={
            "full_name": full_name,
            "agent_name": agent_name,
            "app_url": settings.FRONTEND_URL,
        },
    )
