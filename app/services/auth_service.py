import math
from datetime import datetime, timedelta

from sqlalchemy import case, or_, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import (
    AccountLockedError,
    ConflictError,
    ForbiddenError,
    ValidationError,
)
from app.core.security import create_access_token, hash_password, verify_password
from app.db.session import utc_now
from app.models.ai_system import Notification, Rating
from app.models.order import FuelOrder
from app.models.station import Inventory, Station
from app.models.user import DeliveryPartner, User, Vehicle
from app.schemas.auth import (
    AuthProfileResponse,
    DeliveryPartnerSummary,
    TokenResponse,
    UserLoginRequest,
    UserOut,
    UserRegisterRequest,
)


# Precomputed throwaway hash used to keep non-existent email login timing uniform
_DUMMY_PASSWORD_HASH = hash_password("smartfuel-nonexistent-timing-guard")


def _format_lockout_message(locked_until: datetime, now: datetime) -> str:
    remaining_seconds = max(1, int(math.ceil((locked_until - now).total_seconds())))
    minutes, seconds = divmod(remaining_seconds, 60)
    if minutes > 0 and seconds > 0:
        time_str = f"{minutes} minute(s) {seconds} second(s)"
    elif minutes > 0:
        time_str = f"{minutes} minute(s)"
    else:
        time_str = f"{seconds} second(s)"
    return (
        "Account is temporarily locked due to multiple failed login attempts. "
        f"Please try again in {time_str}."
    )


def _build_partner_summary(
    db: Session,
    partner: DeliveryPartner | None,
) -> DeliveryPartnerSummary | None:
    if not partner:
        return None
    from sqlalchemy import func

    stats = (
        db.query(func.avg(Rating.score), func.count(Rating.rating_id))
        .filter(
            Rating.partner_id == partner.partner_id,
            Rating.rating_type == "delivery_partner",
        )
        .first()
    )
    avg = round(float(stats[0]), 2) if stats and stats[0] is not None else 0.0
    total = int(stats[1]) if stats else 0
    return DeliveryPartnerSummary(
        partner_id=partner.partner_id,
        vehicle_type=partner.vehicle_type,
        plate_no=partner.plate_no,
        licence_no=partner.licence_no,
        verification_status=partner.verification_status,
        rejection_reason=partner.rejection_reason,
        is_available=partner.is_available,
        average_rating=avg,
        total_ratings=total,
    )


def register_user(db: Session, payload: UserRegisterRequest) -> TokenResponse:
    """Register a customer, station manager, or delivery partner (FR-A1)."""
    normalized_email = payload.email.strip().lower()
    existing = db.query(User).filter(User.email == normalized_email).first()
    if existing:
        raise ConflictError("An account with this email already exists.")

    if payload.role == "delivery_partner" and payload.delivery_partner is None:
        raise ValidationError(
            "Delivery partner registration requires vehicle_type, plate_no, and licence_no."
        )

    if payload.role == "manager" and payload.station is not None:
        dup_lic = (
            db.query(Station)
            .filter(Station.license_no == payload.station.license_no.strip())
            .first()
        )
        if dup_lic:
            raise ConflictError("A station with this licence number is already registered.")

    user = User(
        name=payload.name.strip(),
        email=normalized_email,
        phone=payload.phone.strip(),
        password_hash=hash_password(payload.password),
        role=payload.role,
        status="active",
        created_at=utc_now(),
    )
    db.add(user)
    db.flush()

    partner: DeliveryPartner | None = None
    if payload.role == "delivery_partner" and payload.delivery_partner is not None:
        partner = DeliveryPartner(
            user_id=user.user_id,
            vehicle_type=payload.delivery_partner.vehicle_type,
            plate_no=payload.delivery_partner.plate_no.strip(),
            licence_no=payload.delivery_partner.licence_no.strip(),
            verification_status="pending",
            is_available=False,
        )
        db.add(partner)

    if payload.role == "manager" and payload.station is not None:
        station = Station(
            manager_id=user.user_id,
            name=payload.station.name.strip(),
            address=payload.station.address.strip(),
            latitude=payload.station.latitude,
            longitude=payload.station.longitude,
            license_no=payload.station.license_no.strip(),
            offers_delivery=payload.station.offers_delivery,
            verification_status="pending",
            created_at=utc_now(),
        )
        db.add(station)

    db.commit()
    db.refresh(user)
    if partner is not None:
        db.refresh(partner)

    settings = get_settings()
    token = create_access_token(user_id=user.user_id, role=user.role)
    return TokenResponse(
        access_token=token,
        expires_in_minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES,
        user=UserOut.model_validate(user),
        delivery_partner=_build_partner_summary(db, partner),
    )


def login_user(db: Session, payload: UserLoginRequest) -> TokenResponse:
    """Authenticate any user role with atomic account lockout protection (5 failures -> 15 min)."""
    settings = get_settings()
    normalized_email = payload.email.strip().lower()
    user = db.query(User).filter(User.email == normalized_email).first()

    # Do not reveal whether the email exists; keep timing uniform
    if not user or user.status == "deleted":
        verify_password(payload.password, _DUMMY_PASSWORD_HASH)
        raise ForbiddenError("Invalid email or password.")

    if user.status != "active":
        raise ForbiddenError("Account is deactivated. Contact Admin.")

    now = utc_now()

    # Check active lockout before checking password (blocks even correct password while locked)
    if user.locked_until is not None:
        if user.locked_until > now:
            raise AccountLockedError(_format_lockout_message(user.locked_until, now))

        # Lockout expired (>= 15 min): atomically unlock without clobbering any newer concurrent lock
        db.execute(
            update(User)
            .where(
                User.user_id == user.user_id,
                User.locked_until.is_not(None),
                User.locked_until <= now,
            )
            .values(failed_login_attempts=0, locked_until=None)
        )
        db.commit()
        db.refresh(user)

    if not verify_password(payload.password, user.password_hash):
        max_attempts = settings.MAX_FAILED_LOGIN_ATTEMPTS
        lock_expiry = now + timedelta(minutes=settings.ACCOUNT_LOCKOUT_MINUTES)

        # Atomic conditional update prevents race conditions during simultaneous failed logins
        new_attempts_expr = case(
            (
                (User.locked_until.is_not(None)) & (User.locked_until > now),
                User.failed_login_attempts,
            ),
            else_=User.failed_login_attempts + 1,
        )
        new_locked_expr = case(
            (
                (User.locked_until.is_not(None)) & (User.locked_until > now),
                User.locked_until,
            ),
            (
                (User.failed_login_attempts + 1) >= max_attempts,
                lock_expiry,
            ),
            else_=None,
        )

        db.execute(
            update(User)
            .where(User.user_id == user.user_id)
            .values(
                failed_login_attempts=new_attempts_expr,
                locked_until=new_locked_expr,
            )
        )
        db.commit()
        db.refresh(user)

        if user.locked_until is not None and user.locked_until > now:
            raise AccountLockedError(_format_lockout_message(user.locked_until, now))

        raise ForbiddenError("Invalid email or password.")

    # Atomic reset on successful login; fails closed if a concurrent request locked/deactivated the user
    reset_res = db.execute(
        update(User)
        .where(
            User.user_id == user.user_id,
            User.status == "active",
            or_(User.locked_until.is_(None), User.locked_until <= now),
        )
        .values(failed_login_attempts=0, locked_until=None)
    )
    db.commit()

    if reset_res.rowcount == 0:
        db.refresh(user)
        if user.locked_until is not None and user.locked_until > now:
            raise AccountLockedError(_format_lockout_message(user.locked_until, now))
        raise ForbiddenError("Account is deactivated. Contact Admin.")

    partner = None
    if user.role == "delivery_partner":
        partner = (
            db.query(DeliveryPartner)
            .filter(DeliveryPartner.user_id == user.user_id)
            .first()
        )

    token = create_access_token(user_id=user.user_id, role=user.role)
    return TokenResponse(
        access_token=token,
        expires_in_minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES,
        user=UserOut.model_validate(user),
        delivery_partner=_build_partner_summary(db, partner),
    )


def get_profile(db: Session, user: User) -> AuthProfileResponse:
    partner = None
    if user.role == "delivery_partner":
        partner = (
            db.query(DeliveryPartner)
            .filter(DeliveryPartner.user_id == user.user_id)
            .first()
        )
    return AuthProfileResponse(
        user=UserOut.model_validate(user),
        delivery_partner=_build_partner_summary(db, partner),
    )


def delete_own_account(db: Session, user: User) -> dict[str, str]:
    """Delete or anonymize user data per NFR-P1 privacy rules."""
    if user.role == "admin":
        raise ForbiddenError("Admin accounts cannot be self-deleted.")

    # Check active customer orders
    customer_orders = (
        db.query(FuelOrder).filter(FuelOrder.customer_id == user.user_id).all()
    )
    for order in customer_orders:
        if order.status == "out_for_delivery":
            raise ConflictError(
                "Cannot delete account while an order is currently out for delivery."
            )

    if user.role == "delivery_partner" and user.delivery_partner_profile:
        active_deliveries = (
            db.query(FuelOrder)
            .filter(
                FuelOrder.partner_id == user.delivery_partner_profile.partner_id,
                FuelOrder.status.in_(["accepted", "ready", "out_for_delivery"]),
            )
            .count()
        )
        if active_deliveries > 0:
            raise ConflictError(
                "Cannot delete account while assigned to active deliveries."
            )

    # Cancel unpicked-up customer orders & release reserved stock, anonymize all orders
    now = utc_now()
    for order in customer_orders:
        if order.status in ("placed", "accepted", "ready"):
            if order.status in ("accepted", "ready"):
                inv = (
                    db.query(Inventory)
                    .filter(
                        Inventory.station_id == order.station_id,
                        Inventory.grade_id == order.grade_id,
                    )
                    .first()
                )
                if inv:
                    inv.reserved_litres = max(0.0, inv.reserved_litres - order.litres)
            order.status = "cancelled"
            order.cancelled_at = now
            order.reason = "Customer account deleted"
        # Anonymize customer identity & delivery address on kept historical orders (NFR-P1)
        order.customer_id = None
        order.delivery_address = None
        order.latitude = None
        order.longitude = None

    # Delete vehicles (+ cascade fillup_logs), ratings, notifications
    db.query(Vehicle).filter(Vehicle.owner_id == user.user_id).delete(synchronize_session=False)
    db.query(Rating).filter(Rating.user_id == user.user_id).delete(synchronize_session=False)
    db.query(Notification).filter(Notification.user_id == user.user_id).delete(synchronize_session=False)

    # If manager owns stations (with FK references in sales/logs), anonymize user row to preserve station audit integrity
    has_stations = db.query(Station).filter(Station.manager_id == user.user_id).count() > 0
    has_partner_orders = (
        user.delivery_partner_profile is not None
        and db.query(FuelOrder)
        .filter(FuelOrder.partner_id == user.delivery_partner_profile.partner_id)
        .count()
        > 0
    )

    if has_stations or has_partner_orders:
        user.name = "Deleted User"
        user.email = f"deleted_{user.user_id}@anonymized.local"
        user.phone = "0000000000"
        user.password_hash = "DELETED"
        user.status = "deleted"
        user.failed_login_attempts = 0
        user.locked_until = None
        if user.delivery_partner_profile:
            user.delivery_partner_profile.is_available = False
    else:
        db.delete(user)

    db.commit()
    return {"message": "Account and personal data deleted/anonymized successfully."}
