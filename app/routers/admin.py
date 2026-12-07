from typing import Literal, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.security import require_roles
from app.db.session import get_db
from app.models.user import User
from app.schemas.admin import (
    AdminPartnerOut,
    AppSettingOut,
    AppSettingsUpdateRequest,
    FuelPriceOut,
    FuelPriceUpdateRequest,
    VerificationDecisionRequest,
)
from app.schemas.auth import LoginHistoryPageOut, UserOut
from app.schemas.station import StationOut
from app.services import admin_service, auth_service

router = APIRouter(prefix="/api/admin", tags=["Admin"])


class UserStatusUpdateRequest(BaseModel):
    status: Literal["active", "inactive"]


@router.get("/dashboard")
def get_admin_dashboard(
    _current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    """Admin overview dashboard (FR-D1)."""
    return admin_service.get_admin_dashboard(db)


@router.get("/stations", response_model=list[StationOut])
def list_stations(
    verification_status: Optional[Literal["pending", "verified", "rejected"]] = Query(None),
    _current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    """List all stations for Admin management & verification."""
    return admin_service.list_all_stations_admin(db, verification_status=verification_status)


@router.post("/stations/{station_id}/verify", response_model=StationOut)
def verify_station(
    station_id: int,
    payload: VerificationDecisionRequest,
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    """Approve or reject a station registration (FR-A2, NFR-S4)."""
    return admin_service.verify_station(
        db, admin=current_user, station_id=station_id, payload=payload
    )


@router.get("/partners", response_model=list[AdminPartnerOut])
def list_partners(
    verification_status: Optional[Literal["pending", "verified", "rejected"]] = Query(None),
    _current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    """List all delivery partners (FR-D3)."""
    return admin_service.list_all_partners_admin(db, verification_status=verification_status)


@router.post("/partners/{partner_id}/verify", response_model=AdminPartnerOut)
def verify_partner(
    partner_id: int,
    payload: VerificationDecisionRequest,
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    """Approve or reject a delivery partner registration (FR-A2, NFR-S4)."""
    return admin_service.verify_delivery_partner(
        db, admin=current_user, partner_id=partner_id, payload=payload
    )


@router.post("/partners/{partner_id}/deactivate", response_model=AdminPartnerOut)
def deactivate_partner(
    partner_id: int,
    _current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    """Deactivate a delivery partner account (FR-D3)."""
    return admin_service.deactivate_delivery_partner(db, partner_id=partner_id)


@router.get("/users", response_model=list[UserOut])
def list_users(
    role: Optional[Literal["customer", "manager", "delivery_partner", "admin"]] = Query(None),
    _current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    """List registered users for Admin management."""
    return admin_service.list_all_users_admin(db, role=role)


@router.patch("/users/{user_id}/status", response_model=UserOut)
def update_user_status(
    user_id: int,
    payload: UserStatusUpdateRequest,
    _current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    """Activate or deactivate a user account."""
    return admin_service.update_user_status_admin(db, user_id=user_id, status_value=payload.status)


@router.get("/prices", response_model=list[FuelPriceOut])
def list_prices(
    _current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    """View current official fuel prices."""
    return admin_service.list_current_official_prices(db)


@router.put("/prices", response_model=FuelPriceOut)
def update_price(
    payload: FuelPriceUpdateRequest,
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    """Update official fuel price (Admin only, FR-D2, FR-S5)."""
    return admin_service.set_official_fuel_price(db, admin=current_user, payload=payload)


@router.get("/settings", response_model=list[AppSettingOut])
def get_settings_list(
    _current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    """View Admin-managed alert thresholds and delivery settings."""
    return admin_service.list_app_settings(db)


@router.put("/settings", response_model=list[AppSettingOut])
def update_settings(
    payload: AppSettingsUpdateRequest,
    _current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    """Update alert thresholds, delivery fee, order limits, and stale threshold (FR-D2)."""
    return admin_service.update_app_settings(db, payload)


@router.get("/orders")
def monitor_orders(
    status_filter: Optional[str] = Query(None, alias="status"),
    _current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    """Monitor all orders and deliveries across the platform (FR-D3)."""
    return admin_service.list_all_orders_admin(db, status_filter=status_filter)


@router.get("/login-history", response_model=LoginHistoryPageOut)
def monitor_login_history(
    user_id: Optional[int] = Query(None, ge=1),
    status_filter: Optional[Literal["success", "failed"]] = Query(None, alias="status"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    _current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    """Admin-only paginated view of login activity logs across users."""
    return auth_service.get_admin_login_history(
        db,
        user_id=user_id,
        status_filter=status_filter,
        page=page,
        page_size=page_size,
    )
