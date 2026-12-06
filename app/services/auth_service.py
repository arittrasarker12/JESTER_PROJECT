import hashlib
import math
import secrets
from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy import case, or_, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import (
    AccountLockedError,
    ConflictError,
    ForbiddenError,
    SmartFuelError,
    TooManyRequestsError,
    ValidationError,
)
from app.core.rate_limit import password_reset_rate_limiter
from app.core.security import (
    create_access_token,
    hash_password,
    revoke_token_payload,
    verify_password,
)
from app.db.session import utc_now
from app.models.ai_system import Notification, Rating
from app.models.order import FuelOrder
from app.models.station import Inventory, Station
from app.models.user import (
    DeliveryPartner,
    LoginActivity,
    PasswordResetToken,
    User,
    Vehicle,
)
from app.schemas.auth import (
    AuthProfileResponse,
    DeliveryPartnerSummary,
    ForgotPasswordRequest,
    LoginActivityOut,
    LoginHistoryPageOut,
    MessageResponse,
    ResetPasswordRequest,
    TokenResponse,
    UserLoginRequest,
    UserOut,
    UserRegisterRequest,
)
from app.services.email_service import send_password_reset_email


# Precomputed throwaway hash used to keep non-existent email login timing uniform
_DUMMY_PASSWORD_HASH = hash_password("smartfuel-nonexistent-timing-guard")


def mask_email_identifier(email: str) -> str:
    """Mask email local part to avoid unnecessary raw PII exposure in activity logs."""
    cleaned = email.strip().lower()
    if "@" not in cleaned:
        return "***"
    local, domain = cleaned.split("@", 1)
    if len(local) <= 1:
        masked_local = "*"
    elif len(local) == 2:
        masked_local = f"{local[0]}*"
    else:
        masked_local = f"{local[:2]}***"
    return f"{masked_local}@{domain}"


def _record_login_activity(
    db: Session,
    *,
    user_id: Optional[int],
    email: str,
    status_value: str,
    failure_reason: Optional[str] = None,
    ip_address: Optional[str] = None,
    user_agent: Optional[str] = None,
) -> None:
    """Persist login attempt metadata without credentials or tokens."""
    safe_ip = ip_address.strip()[:64] if ip_address else None
    safe_ua = user_agent.strip()[:512] if user_agent else None
    db.add(
        LoginActivity(
            user_id=user_id,
            email_identifier=mask_email_identifier(email),
            status=status_value,
            failure_reason=failure_reason,
            ip_address=safe_ip,
            user_agent=safe_ua,
            created_at=utc_now(),
        )
    )
    db.commit()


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
        token_version=1,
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
    token = create_access_token(
        user_id=user.user_id,
        role=user.role,
        token_version=user.token_version,
    )
    return TokenResponse(
        access_token=token,
        expires_in_minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES,
        user=UserOut.model_validate(user),
        delivery_partner=_build_partner_summary(db, partner),
    )


def login_user(
    db: Session,
    payload: UserLoginRequest,
    *,
    ip_address: Optional[str] = None,
    user_agent: Optional[str] = None,
) -> TokenResponse:
    """Authenticate any user role with atomic account lockout & activity logging."""
    settings = get_settings()
    normalized_email = payload.email.strip().lower()
    user = db.query(User).filter(User.email == normalized_email).first()

    # Do not reveal whether the email exists; keep timing uniform
    if not user or user.status == "deleted":
        verify_password(payload.password, _DUMMY_PASSWORD_HASH)
        _record_login_activity(
            db,
            user_id=None,
            email=normalized_email,
            status_value="failed",
            failure_reason="invalid_credentials",
            ip_address=ip_address,
            user_agent=user_agent,
        )
        raise ForbiddenError("Invalid email or password.")

    if user.status != "active":
        _record_login_activity(
            db,
            user_id=user.user_id,
            email=normalized_email,
            status_value="failed",
            failure_reason="account_inactive",
            ip_address=ip_address,
            user_agent=user_agent,
        )
        raise ForbiddenError("Account is deactivated. Contact Admin.")

    now = utc_now()

    # Check active lockout before checking password (blocks even correct password while locked)
    if user.locked_until is not None:
        if user.locked_until > now:
            _record_login_activity(
                db,
                user_id=user.user_id,
                email=normalized_email,
                status_value="failed",
                failure_reason="account_locked",
                ip_address=ip_address,
                user_agent=user_agent,
            )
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

        is_now_locked = user.locked_until is not None and user.locked_until > now
        _record_login_activity(
            db,
            user_id=user.user_id,
            email=normalized_email,
            status_value="failed",
            failure_reason="account_locked" if is_now_locked else "invalid_credentials",
            ip_address=ip_address,
            user_agent=user_agent,
        )

        if is_now_locked and user.locked_until is not None:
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
        is_locked = user.locked_until is not None and user.locked_until > now
        _record_login_activity(
            db,
            user_id=user.user_id,
            email=normalized_email,
            status_value="failed",
            failure_reason="account_locked" if is_locked else "account_inactive",
            ip_address=ip_address,
            user_agent=user_agent,
        )
        if is_locked and user.locked_until is not None:
            raise AccountLockedError(_format_lockout_message(user.locked_until, now))
        raise ForbiddenError("Account is deactivated. Contact Admin.")

    db.refresh(user)
    _record_login_activity(
        db,
        user_id=user.user_id,
        email=normalized_email,
        status_value="success",
        failure_reason=None,
        ip_address=ip_address,
        user_agent=user_agent,
    )

    partner = None
    if user.role == "delivery_partner":
        partner = (
            db.query(DeliveryPartner)
            .filter(DeliveryPartner.user_id == user.user_id)
            .first()
        )

    token = create_access_token(
        user_id=user.user_id,
        role=user.role,
        token_version=user.token_version,
    )
    return TokenResponse(
        access_token=token,
        expires_in_minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES,
        user=UserOut.model_validate(user),
        delivery_partner=_build_partner_summary(db, partner),
    )


def logout_user(db: Session, user: User, token_payload: dict) -> MessageResponse:
    """Revoke the caller's current JWT token."""
    revoke_token_payload(db, token_payload, user.user_id)
    return MessageResponse(message="Successfully logged out.")


def _hash_reset_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def request_password_reset(
    db: Session,
    payload: ForgotPasswordRequest,
    *,
    ip_address: Optional[str] = None,
) -> MessageResponse:
    """Generate a single-use hashed password reset token with rate limiting & no email enumeration."""
    settings = get_settings()
    now = utc_now()
    normalized_email = payload.email.strip().lower()

    # Apply uniform rate limiting regardless of whether the email exists (prevents enumeration & abuse)
    email_allowed = password_reset_rate_limiter.check_and_record(
        f"email:{normalized_email}",
        max_requests=settings.PASSWORD_RESET_RATE_LIMIT_MAX,
        window_minutes=settings.PASSWORD_RESET_RATE_LIMIT_WINDOW_MINUTES,
        now=now,
    )
    ip_allowed = True
    if ip_address:
        ip_allowed = password_reset_rate_limiter.check_and_record(
            f"ip:{ip_address.strip()}",
            max_requests=settings.PASSWORD_RESET_RATE_LIMIT_MAX * 3,
            window_minutes=settings.PASSWORD_RESET_RATE_LIMIT_WINDOW_MINUTES,
            now=now,
        )

    if not email_allowed or not ip_allowed:
        raise TooManyRequestsError(
            "Too many password reset requests. Please try again later."
        )

    user = db.query(User).filter(User.email == normalized_email).first()
    if user and user.status == "active":
        raw_token = secrets.token_urlsafe(32)
        token_hash = _hash_reset_token(raw_token)
        expires_at = now + timedelta(minutes=settings.PASSWORD_RESET_EXPIRE_MINUTES)

        db.add(
            PasswordResetToken(
                user_id=user.user_id,
                token_hash=token_hash,
                expires_at=expires_at,
                used_at=None,
                requested_ip=ip_address.strip()[:64] if ip_address else None,
                created_at=now,
            )
        )
        db.commit()

        send_password_reset_email(
            to_email=user.email,
            recipient_name=user.name,
            reset_token=raw_token,
            expires_minutes=settings.PASSWORD_RESET_EXPIRE_MINUTES,
        )

    return MessageResponse(
        message="If an account with that email exists, password reset instructions have been sent."
    )


def reset_password(db: Session, payload: ResetPasswordRequest) -> MessageResponse:
    """Verify single-use reset token, update PBKDF2 password hash, and invalidate existing sessions."""
    raw_token = payload.token.strip()
    token_hash = _hash_reset_token(raw_token)
    now = utc_now()

    # Atomic single-use claim prevents concurrent reuse of the same reset token
    claim_res = db.execute(
        update(PasswordResetToken)
        .where(
            PasswordResetToken.token_hash == token_hash,
            PasswordResetToken.used_at.is_(None),
            PasswordResetToken.expires_at > now,
        )
        .values(used_at=now)
    )
    if claim_res.rowcount == 0:
        db.rollback()
        raise SmartFuelError(
            detail="Invalid or expired password reset token.",
            status_code=400,
            error_code="INVALID_RESET_TOKEN",
        )

    token_row = (
        db.query(PasswordResetToken)
        .filter(PasswordResetToken.token_hash == token_hash)
        .first()
    )
    user = (
        db.query(User).filter(User.user_id == token_row.user_id).first()
        if token_row
        else None
    )
    if not user or user.status != "active":
        db.rollback()
        raise SmartFuelError(
            detail="Invalid or expired password reset token.",
            status_code=400,
            error_code="INVALID_RESET_TOKEN",
        )

    # Invalidate any other outstanding reset tokens for this user
    db.execute(
        update(PasswordResetToken)
        .where(
            PasswordResetToken.user_id == user.user_id,
            PasswordResetToken.used_at.is_(None),
        )
        .values(used_at=now)
    )

    # Update password hash, clear any lockout, and bump token_version to invalidate old JWT sessions
    db.execute(
        update(User)
        .where(User.user_id == user.user_id)
        .values(
            password_hash=hash_password(payload.new_password),
            failed_login_attempts=0,
            locked_until=None,
            token_version=User.token_version + 1,
        )
    )
    db.commit()
    return MessageResponse(
        message="Password has been reset successfully. Please log in with your new password."
    )


def _paginate_login_history(
    query,
    *,
    page: int,
    page_size: int,
) -> LoginHistoryPageOut:
    total = query.count()
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 0
    rows = (
        query.order_by(LoginActivity.created_at.desc(), LoginActivity.activity_id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return LoginHistoryPageOut(
        items=[LoginActivityOut.model_validate(r) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


def get_user_login_history(
    db: Session,
    *,
    user_id: int,
    page: int = 1,
    page_size: int = 20,
    status_filter: Optional[str] = None,
) -> LoginHistoryPageOut:
    """Return paginated login activity strictly scoped to the authenticated user."""
    query = db.query(LoginActivity).filter(LoginActivity.user_id == user_id)
    if status_filter:
        query = query.filter(LoginActivity.status == status_filter)
    return _paginate_login_history(query, page=page, page_size=page_size)


def get_admin_login_history(
    db: Session,
    *,
    user_id: Optional[int] = None,
    status_filter: Optional[str] = None,
    page: int = 1,
    page_size: int = 20,
) -> LoginHistoryPageOut:
    """Admin-only view of login activity logs across the platform."""
    query = db.query(LoginActivity)
    if user_id is not None:
        query = query.filter(LoginActivity.user_id == user_id)
    if status_filter:
        query = query.filter(LoginActivity.status == status_filter)
    return _paginate_login_history(query, page=page, page_size=page_size)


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
        order.customer_id = None
        order.delivery_address = None
        order.latitude = None
        order.longitude = None

    db.query(Vehicle).filter(Vehicle.owner_id == user.user_id).delete(synchronize_session=False)
    db.query(Rating).filter(Rating.user_id == user.user_id).delete(synchronize_session=False)
    db.query(Notification).filter(Notification.user_id == user.user_id).delete(synchronize_session=False)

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
        user.token_version = user.token_version + 1
        if user.delivery_partner_profile:
            user.delivery_partner_profile.is_available = False
    else:
        db.delete(user)

    db.commit()
    return {"message": "Account and personal data deleted/anonymized successfully."}
