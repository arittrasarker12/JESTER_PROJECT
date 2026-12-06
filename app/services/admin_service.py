from typing import Optional

from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError, ValidationError
from app.db.session import utc_now
from app.models.ai_system import Alert, AppSetting
from app.models.order import FuelOrder
from app.models.station import FuelGrade, FuelPrice, Station
from app.models.user import DeliveryPartner, User
from app.schemas.admin import (
    AdminPartnerOut,
    AppSettingOut,
    AppSettingsUpdateRequest,
    FuelPriceOut,
    FuelPriceUpdateRequest,
    VerificationDecisionRequest,
)
from app.schemas.auth import UserOut
from app.schemas.station import AlertOut, StationOut
from app.services.ai_service import get_grade_by_name, get_setting_float
from app.services.notification_service import create_notification
from app.services.order_service import serialize_order
from app.services.station_service import build_station_out


def verify_station(
    db: Session,
    *,
    admin: User,
    station_id: int,
    payload: VerificationDecisionRequest,
) -> StationOut:
    """Approve or reject a station registration, recording reviewer and date (FR-A2, NFR-S4)."""
    station = db.query(Station).filter(Station.station_id == station_id).first()
    if not station:
        raise NotFoundError("Station not found.")

    if payload.decision == "rejected" and not (payload.reason and payload.reason.strip()):
        raise ValidationError("A reason is required when rejecting a station.")

    now = utc_now()
    station.verification_status = payload.decision
    station.rejection_reason = payload.reason.strip() if payload.reason else None
    station.verified_by = admin.user_id
    station.verified_at = now

    msg = (
        f"Your station '{station.name}' has been verified by Admin and is now visible to customers."
        if payload.decision == "verified"
        else f"Your station '{station.name}' registration was rejected: {station.rejection_reason}"
    )
    create_notification(
        db,
        user_id=station.manager_id,
        notif_type="station_verification",
        message=msg,
    )

    db.commit()
    db.refresh(station)
    return build_station_out(db, station)


def _serialize_partner_admin(partner: DeliveryPartner, user: User) -> AdminPartnerOut:
    return AdminPartnerOut(
        partner_id=partner.partner_id,
        user_id=user.user_id,
        name=user.name,
        email=user.email,
        phone=user.phone,
        user_status=user.status,
        vehicle_type=partner.vehicle_type,
        plate_no=partner.plate_no,
        licence_no=partner.licence_no,
        verification_status=partner.verification_status,
        rejection_reason=partner.rejection_reason,
        verified_by=partner.verified_by,
        verified_at=partner.verified_at,
        is_available=partner.is_available,
    )


def verify_delivery_partner(
    db: Session,
    *,
    admin: User,
    partner_id: int,
    payload: VerificationDecisionRequest,
) -> AdminPartnerOut:
    """Approve or reject a delivery partner registration (FR-A2, NFR-S4)."""
    partner = (
        db.query(DeliveryPartner).filter(DeliveryPartner.partner_id == partner_id).first()
    )
    if not partner:
        raise NotFoundError("Delivery partner not found.")
    user = db.query(User).filter(User.user_id == partner.user_id).first()
    if not user:
        raise NotFoundError("Delivery partner user account not found.")

    if payload.decision == "rejected" and not (payload.reason and payload.reason.strip()):
        raise ValidationError("A reason is required when rejecting a delivery partner.")

    now = utc_now()
    partner.verification_status = payload.decision
    partner.rejection_reason = payload.reason.strip() if payload.reason else None
    partner.verified_by = admin.user_id
    partner.verified_at = now
    if payload.decision == "rejected":
        partner.is_available = False

    msg = (
        "Your delivery partner account has been verified by Admin. You can now go Available to receive requests."
        if payload.decision == "verified"
        else f"Your delivery partner verification was rejected: {partner.rejection_reason}"
    )
    create_notification(
        db,
        user_id=user.user_id,
        notif_type="partner_verification",
        message=msg,
    )

    db.commit()
    db.refresh(partner)
    return _serialize_partner_admin(partner, user)


def deactivate_delivery_partner(
    db: Session,
    *,
    partner_id: int,
) -> AdminPartnerOut:
    """Deactivate a delivery partner account (FR-D3)."""
    partner = (
        db.query(DeliveryPartner).filter(DeliveryPartner.partner_id == partner_id).first()
    )
    if not partner:
        raise NotFoundError("Delivery partner not found.")
    user = db.query(User).filter(User.user_id == partner.user_id).first()
    if not user:
        raise NotFoundError("User account not found.")

    user.status = "inactive"
    partner.is_available = False
    db.commit()
    db.refresh(partner)
    db.refresh(user)
    return _serialize_partner_admin(partner, user)


def set_official_fuel_price(
    db: Session,
    *,
    admin: User,
    payload: FuelPriceUpdateRequest,
) -> FuelPriceOut:
    """Set official fuel price (Admin only, FR-S5, FR-D2)."""
    grade = get_grade_by_name(db, payload.grade)
    now = utc_now()
    price_row = FuelPrice(
        grade_id=grade.grade_id,
        price_per_litre=payload.price_per_litre,
        effective_from=now,
        set_by=admin.user_id,
    )
    db.add(price_row)
    db.commit()
    db.refresh(price_row)
    return FuelPriceOut(
        price_id=price_row.price_id,
        grade_id=price_row.grade_id,
        grade=grade.name,
        price_per_litre=price_row.price_per_litre,
        effective_from=price_row.effective_from,
        set_by=price_row.set_by,
    )


def list_current_official_prices(db: Session) -> list[FuelPriceOut]:
    grades = db.query(FuelGrade).order_by(FuelGrade.grade_id.asc()).all()
    out: list[FuelPriceOut] = []
    for g in grades:
        latest = (
            db.query(FuelPrice)
            .filter(FuelPrice.grade_id == g.grade_id)
            .order_by(FuelPrice.effective_from.desc(), FuelPrice.price_id.desc())
            .first()
        )
        if latest:
            out.append(
                FuelPriceOut(
                    price_id=latest.price_id,
                    grade_id=g.grade_id,
                    grade=g.name,
                    price_per_litre=latest.price_per_litre,
                    effective_from=latest.effective_from,
                    set_by=latest.set_by,
                )
            )
    return out


def list_app_settings(db: Session) -> list[AppSettingOut]:
    rows = db.query(AppSetting).order_by(AppSetting.setting_key.asc()).all()
    return [
        AppSettingOut(
            setting_key=r.setting_key,
            setting_value=r.setting_value,
            updated_at=r.updated_at,
        )
        for r in rows
    ]


def update_app_settings(
    db: Session,
    payload: AppSettingsUpdateRequest,
) -> list[AppSettingOut]:
    """Update Admin-managed alert thresholds, delivery fee, order limits, and stale threshold (FR-D2)."""
    current_min = get_setting_float(db, "min_order_litres", 1.0)
    current_max = get_setting_float(db, "max_order_litres", 10.0)
    new_min = payload.min_order_litres if payload.min_order_litres is not None else current_min
    new_max = payload.max_order_litres if payload.max_order_litres is not None else current_max
    if new_min > new_max:
        raise ValidationError("min_order_litres cannot be greater than max_order_litres.")

    updates = {
        "alert_threshold_hours": payload.alert_threshold_hours,
        "delivery_fee": payload.delivery_fee,
        "min_order_litres": payload.min_order_litres,
        "max_order_litres": payload.max_order_litres,
        "stale_data_hours": payload.stale_data_hours,
        "low_stock_percentage": payload.low_stock_percentage,
    }
    now = utc_now()
    for key, val in updates.items():
        if val is None:
            continue
        row = db.query(AppSetting).filter(AppSetting.setting_key == key).first()
        if row:
            row.setting_value = str(val)
            row.updated_at = now
        else:
            db.add(AppSetting(setting_key=key, setting_value=str(val), updated_at=now))

    db.commit()
    return list_app_settings(db)


def list_all_stations_admin(
    db: Session,
    verification_status: Optional[str] = None,
) -> list[StationOut]:
    query = db.query(Station)
    if verification_status:
        query = query.filter(Station.verification_status == verification_status)
    stations = query.order_by(Station.created_at.desc(), Station.station_id.desc()).all()
    return [build_station_out(db, s) for s in stations]


def list_all_partners_admin(
    db: Session,
    verification_status: Optional[str] = None,
) -> list[AdminPartnerOut]:
    query = db.query(DeliveryPartner, User).join(User, User.user_id == DeliveryPartner.user_id)
    if verification_status:
        query = query.filter(DeliveryPartner.verification_status == verification_status)
    rows = query.order_by(DeliveryPartner.partner_id.desc()).all()
    return [_serialize_partner_admin(p, u) for p, u in rows]


def list_all_users_admin(db: Session, role: Optional[str] = None) -> list[UserOut]:
    query = db.query(User).filter(User.status != "deleted")
    if role:
        query = query.filter(User.role == role)
    users = query.order_by(User.created_at.desc(), User.user_id.desc()).all()
    return [UserOut.model_validate(u) for u in users]


def update_user_status_admin(db: Session, user_id: int, status_value: str) -> UserOut:
    if status_value not in ("active", "inactive"):
        raise ValidationError("Status must be 'active' or 'inactive'.")
    user = db.query(User).filter(User.user_id == user_id).first()
    if not user or user.status == "deleted":
        raise NotFoundError("User not found.")
    if user.role == "admin":
        raise ValidationError("Cannot deactivate an Admin account.")
    user.status = status_value
    if user.delivery_partner_profile and status_value == "inactive":
        user.delivery_partner_profile.is_available = False
    db.commit()
    db.refresh(user)
    return UserOut.model_validate(user)


def get_admin_dashboard(db: Session) -> dict:
    """Overview of pending verifications, all stations, recent orders, recent alerts (FR-D1, FR-D3)."""
    pending_stations = list_all_stations_admin(db, verification_status="pending")
    pending_partners = list_all_partners_admin(db, verification_status="pending")
    all_stations = list_all_stations_admin(db)
    all_partners = list_all_partners_admin(db)

    recent_order_rows = (
        db.query(FuelOrder)
        .order_by(FuelOrder.placed_at.desc(), FuelOrder.order_id.desc())
        .limit(25)
        .all()
    )
    recent_orders = [serialize_order(db, o, viewer_role="admin") for o in recent_order_rows]

    alert_rows = (
        db.query(Alert, FuelGrade.name)
        .join(FuelGrade, FuelGrade.grade_id == Alert.grade_id)
        .order_by(Alert.created_at.desc())
        .limit(25)
        .all()
    )
    recent_alerts = [
        AlertOut(
            alert_id=a.alert_id,
            station_id=a.station_id,
            grade_id=a.grade_id,
            grade=g_name,
            type=a.type,
            message=a.message,
            predicted_hours_remaining=a.predicted_hours_remaining,
            created_at=a.created_at,
            acknowledged=a.acknowledged,
        )
        for a, g_name in alert_rows
    ]

    return {
        "counts": {
            "pending_stations": len(pending_stations),
            "pending_partners": len(pending_partners),
            "total_stations": len(all_stations),
            "total_partners": len(all_partners),
            "total_orders": db.query(FuelOrder).count(),
            "active_alerts": db.query(Alert).filter(Alert.acknowledged.is_(False)).count(),
        },
        "pending_stations": pending_stations,
        "pending_partners": pending_partners,
        "stations": all_stations,
        "partners": all_partners,
        "recent_orders": recent_orders,
        "recent_alerts": recent_alerts,
        "official_prices": list_current_official_prices(db),
        "settings": list_app_settings(db),
    }


def list_all_orders_admin(
    db: Session,
    status_filter: Optional[str] = None,
) -> list[dict]:
    query = db.query(FuelOrder)
    if status_filter:
        query = query.filter(FuelOrder.status == status_filter)
    orders = query.order_by(FuelOrder.placed_at.desc(), FuelOrder.order_id.desc()).all()
    return [serialize_order(db, o, viewer_role="admin").model_dump() for o in orders]
