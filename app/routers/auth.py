from typing import Literal, Optional

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session

from app.core.security import get_current_token_payload, get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.auth import (
    AuthProfileResponse,
    ForgotPasswordRequest,
    LoginHistoryPageOut,
    MessageResponse,
    ResetPasswordRequest,
    TokenResponse,
    UserLoginRequest,
    UserRegisterRequest,
)
from app.services import auth_service

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


def _extract_client_ip(request: Request) -> Optional[str]:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    if request.client:
        return request.client.host
    return None


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: UserRegisterRequest, db: Session = Depends(get_db)):
    """Register a Customer, Station Manager, or Delivery Partner (FR-A1).

    Admin accounts cannot be created via public registration.
    """
    return auth_service.register_user(db, payload)


@router.post("/login", response_model=TokenResponse)
def login(
    payload: UserLoginRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """Authenticate any role and return a 30-minute JWT access token (NFR-S5)."""
    return auth_service.login_user(
        db,
        payload,
        ip_address=_extract_client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )


@router.post("/logout", response_model=MessageResponse)
def logout(
    current_user: User = Depends(get_current_user),
    token_payload: dict = Depends(get_current_token_payload),
    db: Session = Depends(get_db),
):
    """Revoke the authenticated user's current JWT token."""
    return auth_service.logout_user(db, current_user, token_payload)


@router.post("/forgot-password", response_model=MessageResponse)
def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """Request a single-use password reset token via email (rate-limited, no email enumeration)."""
    return auth_service.request_password_reset(
        db,
        payload,
        ip_address=_extract_client_ip(request),
    )


@router.post("/reset-password", response_model=MessageResponse)
def reset_password(
    payload: ResetPasswordRequest,
    db: Session = Depends(get_db),
):
    """Verify reset token, update password hash, and invalidate existing user sessions."""
    return auth_service.reset_password(db, payload)


@router.get("/login-history", response_model=LoginHistoryPageOut)
def get_my_login_history(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status_filter: Optional[Literal["success", "failed"]] = Query(None, alias="status"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """View paginated login activity history for the authenticated user (newest first)."""
    return auth_service.get_user_login_history(
        db,
        user_id=current_user.user_id,
        page=page,
        page_size=page_size,
        status_filter=status_filter,
    )


@router.get("/me", response_model=AuthProfileResponse)
def read_me(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return the authenticated user's profile."""
    return auth_service.get_profile(db, current_user)


@router.delete("/me")
def delete_me(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Delete or anonymize the authenticated user's account and personal data (NFR-P1)."""
    return auth_service.delete_own_account(db, current_user)
