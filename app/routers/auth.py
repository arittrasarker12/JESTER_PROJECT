from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.auth import (
    AuthProfileResponse,
    TokenResponse,
    UserLoginRequest,
    UserRegisterRequest,
)
from app.services import auth_service

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: UserRegisterRequest, db: Session = Depends(get_db)):
    """Register a Customer, Station Manager, or Delivery Partner (FR-A1).

    Admin accounts cannot be created via public registration.
    """
    return auth_service.register_user(db, payload)


@router.post("/login", response_model=TokenResponse)
def login(payload: UserLoginRequest, db: Session = Depends(get_db)):
    """Authenticate any role and return a 30-minute JWT access token (NFR-S5)."""
    return auth_service.login_user(db, payload)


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
