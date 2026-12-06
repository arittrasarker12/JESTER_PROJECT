import logging
import smtplib
from email.message import EmailMessage
from typing import Callable, Optional

from app.core.config import get_settings

logger = logging.getLogger("smartfuel.email")

EmailSenderFn = Callable[[str, str, str, str], None]
_custom_email_sender: Optional[EmailSenderFn] = None


def register_email_sender(sender: Optional[EmailSenderFn]) -> None:
    """Register or clear a custom email sender callback (for pluggable adapters or tests)."""
    global _custom_email_sender
    _custom_email_sender = sender


def send_email(
    *,
    to_email: str,
    subject: str,
    text_body: str,
    html_body: str = "",
) -> None:
    """Send an email using a custom sender or SMTP settings from environment variables."""
    if _custom_email_sender is not None:
        _custom_email_sender(to_email, subject, text_body, html_body)
        return

    settings = get_settings()
    if not settings.EMAIL_ENABLED:
        logger.info("Email delivery disabled (SMARTFUEL_EMAIL_ENABLED=false); skipping send.")
        return

    if not settings.SMTP_HOST:
        logger.warning("SMARTFUEL_EMAIL_ENABLED=true but SMARTFUEL_SMTP_HOST is empty.")
        return

    msg = EmailMessage()
    msg["From"] = settings.EMAIL_FROM
    msg["To"] = to_email
    msg["Subject"] = subject
    msg.set_content(text_body)
    if html_body:
        msg.add_alternative(html_body, subtype="html")

    with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10) as server:
        if settings.SMTP_USE_TLS:
            server.starttls()
        if settings.SMTP_USERNAME:
            server.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
        server.send_message(msg)


def send_password_reset_email(
    *,
    to_email: str,
    recipient_name: str,
    reset_token: str,
    expires_minutes: int,
) -> None:
    """Compose and dispatch a password reset email with a single-use token."""
    settings = get_settings()
    reset_link = f"{settings.FRONTEND_RESET_URL}?token={reset_token}"
    subject = "SmartFuel Password Reset Request"
    text_body = (
        f"Hello {recipient_name},\n\n"
        "We received a request to reset your SmartFuel account password.\n"
        f"Use the single-use reset token below within {expires_minutes} minutes:\n\n"
        f"Reset Token: {reset_token}\n"
        f"Reset Link: {reset_link}\n\n"
        "If you did not request this, you can safely ignore this email."
    )
    send_email(to_email=to_email, subject=subject, text_body=text_body)
