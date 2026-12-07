from typing import Optional

from sqlalchemy import func, update
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.db.session import utc_now
from app.models.ai_system import Rating
from app.models.order import ORDER_STATUS_LABELS, FuelOrder
from app.models.station import FuelGrade, Inventory, InventoryLog, SalesRecord, Station
from app.models.user import DeliveryPartner, User
from app.schemas.auth import DeliveryPartnerSummary
from app.schemas.order import (
    DeliveryHistoryResponse,
    DeliveryPartnerBrief,
    DeliveryPartnerDashboardOut,
    DeliveryPartnerRatingProfileOut,
    DeliveryRatingCreateRequest,
    DeliveryRatingOut,
    DeliveryStatusUpdateRequest,
    OrderCancelRequest,
    OrderCreateRequest,
    OrderOut,
    OrderQuoteResponse,
    OrderRejectRequest,
)
from app.services.ai_service import (
    generate_forecast_and_stockout,
    get_grade_by_name,
    get_setting_float,
)
from app.services.notification_service import create_notification
from app.services.station_service import get_latest_prices_map


def get_partner_rating_stats(
    db: Session,
    partner_id: int,
) -> tuple[float, int, dict[int, int]]:
    """Return (average_rating, total_ratings, star_distribution) for a delivery partner."""
    rows = (
        db.query(Rating.score, func.count(Rating.rating_id))
        .filter(
            Rating.partner_id == partner_id,
            Rating.rating_type == "delivery_partner",
        )
        .group_by(Rating.score)
        .all()
    )
    dist: dict[int, int] = {5: 0, 4: 0, 3: 0, 2: 0, 1: 0}
    total = 0
    weighted_sum = 0
    for score, count in rows:
        cnt = int(count)
        dist[int(score)] = cnt
        total += cnt
        weighted_sum += int(score) * cnt
    avg = round(weighted_sum / total, 2) if total > 0 else 0.0
    return avg, total, dist


def serialize_delivery_rating(db: Session, rating: Rating) -> DeliveryRatingOut:
    partner = (
        db.query(DeliveryPartner)
        .filter(DeliveryPartner.partner_id == rating.partner_id)
        .first()
    )
    partner_user = (
        db.query(User).filter(User.user_id == partner.user_id).first()
        if partner
        else None
    )
    customer = db.query(User).filter(User.user_id == rating.user_id).first()
    avg, total, _ = get_partner_rating_stats(db, rating.partner_id) if rating.partner_id else (0.0, 0, {})
    return DeliveryRatingOut(
        rating_id=rating.rating_id,
        order_id=rating.order_id,  # type: ignore[arg-type]
        partner_id=rating.partner_id,  # type: ignore[arg-type]
        partner_name=partner_user.name if partner_user else None,
        customer_id=rating.user_id,
        customer_name=customer.name if customer else None,
        score=rating.score,
        comment=rating.comment,
        created_at=rating.created_at,
        updated_at=rating.updated_at,
        partner_average_rating=avg,
        partner_total_ratings=total,
    )


def _extract_drop_off_area(address: Optional[str]) -> Optional[str]:
    if not address:
        return None
    parts = [p.strip() for p in address.split(",") if p.strip()]
    if len(parts) >= 2:
        return ", ".join(parts[-2:])
    return address[:40]


def serialize_order(
    db: Session,
    order: FuelOrder,
    *,
    viewer_role: str,
) -> OrderOut:
    """Serialize FuelOrder while enforcing NFR-P1 privacy rules for delivery partners."""
    station = db.query(Station).filter(Station.station_id == order.station_id).first()
    grade = db.query(FuelGrade).filter(FuelGrade.grade_id == order.grade_id).first()

    customer_name: Optional[str] = None
    customer_phone: Optional[str] = None
    delivery_address = order.delivery_address

    is_active_order = order.status in ("accepted", "ready", "out_for_delivery")

    # Delivery partners only see customer's name, phone, and full address for an ACTIVE order they accepted (NFR-P1)
    if viewer_role == "delivery_partner":
        if order.partner_id is not None and is_active_order and order.customer_id is not None:
            cust = db.query(User).filter(User.user_id == order.customer_id).first()
            if cust:
                customer_name = cust.name
                customer_phone = cust.phone
        else:
            delivery_address = None
    else:
        if order.customer_id is not None:
            cust = db.query(User).filter(User.user_id == order.customer_id).first()
            if cust:
                customer_name = cust.name
                customer_phone = cust.phone

    partner_brief: Optional[DeliveryPartnerBrief] = None
    if order.partner_id is not None:
        partner = (
            db.query(DeliveryPartner)
            .filter(DeliveryPartner.partner_id == order.partner_id)
            .first()
        )
        if partner:
            p_user = db.query(User).filter(User.user_id == partner.user_id).first()
            if p_user:
                p_avg, p_total, _ = get_partner_rating_stats(db, partner.partner_id)
                partner_brief = DeliveryPartnerBrief(
                    partner_id=partner.partner_id,
                    name=p_user.name,
                    phone=p_user.phone,
                    vehicle_type=partner.vehicle_type,
                    plate_no=partner.plate_no,
                    average_rating=p_avg,
                    total_ratings=p_total,
                )

    existing_rating = (
        db.query(Rating)
        .filter(
            Rating.order_id == order.order_id,
            Rating.rating_type == "delivery_partner",
        )
        .first()
    )
    delivery_rating_out = (
        serialize_delivery_rating(db, existing_rating)
        if existing_rating is not None and viewer_role != "delivery_partner"
        else None
    )
    can_rate = (
        viewer_role == "customer"
        and order.status == "delivered"
        and order.partner_id is not None
        and existing_rating is None
    )

    fuel_cost = round(order.litres * order.price_per_litre, 2)
    return OrderOut(
        order_id=order.order_id,
        customer_id=order.customer_id,
        customer_name=customer_name,
        customer_phone=customer_phone,
        station_id=order.station_id,
        station_name=station.name if station else "Unknown Station",
        station_address=station.address if station else "",
        grade_id=order.grade_id,
        grade=grade.name if grade else "unknown",
        partner_id=order.partner_id,
        delivery_partner=partner_brief,
        litres=round(order.litres, 2),
        price_per_litre=round(order.price_per_litre, 2),
        fuel_cost=fuel_cost,
        delivery_fee=round(order.delivery_fee, 2),
        total_amount=round(order.total_amount, 2),
        payment_method=order.payment_method,
        delivery_address=delivery_address,
        drop_off_area=_extract_drop_off_area(order.delivery_address),
        latitude=order.latitude if (viewer_role != "delivery_partner" or is_active_order) else None,
        longitude=order.longitude if (viewer_role != "delivery_partner" or is_active_order) else None,
        status=order.status,
        status_label=ORDER_STATUS_LABELS.get(order.status, order.status),
        reason=order.reason,
        cash_collected=order.cash_collected,
        can_rate_delivery_partner=can_rate,
        delivery_rating=delivery_rating_out,
        placed_at=order.placed_at,
        accepted_at=order.accepted_at,
        ready_at=order.ready_at,
        picked_up_at=order.picked_up_at,
        delivered_at=order.delivered_at,
        cancelled_at=order.cancelled_at,
        rejected_at=order.rejected_at,
        failed_at=order.failed_at,
    )


def _validate_order_inputs(
    db: Session,
    *,
    station_id: int,
    grade_name: str,
    litres: float,
) -> tuple[Station, FuelGrade, Inventory, float, float]:
    station = db.query(Station).filter(Station.station_id == station_id).first()
    if not station or station.verification_status != "verified":
        raise NotFoundError("Verified station not found.")
    if not station.offers_delivery:
        raise ValidationError("This station does not currently offer fuel delivery.")

    min_litres = get_setting_float(db, "min_order_litres", 1.0)
    max_litres = get_setting_float(db, "max_order_litres", 10.0)
    if litres < min_litres or litres > max_litres:
        raise ValidationError(
            f"Order quantity must be between {min_litres} L and {max_litres} L."
        )

    grade = get_grade_by_name(db, grade_name)
    inv = (
        db.query(Inventory)
        .filter(
            Inventory.station_id == station.station_id,
            Inventory.grade_id == grade.grade_id,
        )
        .first()
    )
    if not inv:
        raise ValidationError(f"{grade.name} inventory is not available at this station.")

    available_now = max(0.0, inv.current_litres - inv.reserved_litres)
    if litres > available_now:
        raise ValidationError(
            f"Requested {litres} L exceeds currently available stock ({round(available_now, 2)} L)."
        )

    prices = get_latest_prices_map(db)
    price_per_litre = prices.get(grade.grade_id, 0.0)
    if price_per_litre <= 0:
        raise ValidationError("Official fuel price is not configured for this grade.")

    delivery_fee = get_setting_float(db, "delivery_fee", 60.0)
    return station, grade, inv, price_per_litre, delivery_fee


def get_order_quote(
    db: Session,
    *,
    station_id: int,
    grade_name: str,
    litres: float,
) -> OrderQuoteResponse:
    """Return itemized COD price quote before customer confirms order (FR-O1)."""
    station, grade, _, price_per_litre, delivery_fee = _validate_order_inputs(
        db, station_id=station_id, grade_name=grade_name, litres=litres
    )
    fuel_cost = round(litres * price_per_litre, 2)
    total = round(fuel_cost + delivery_fee, 2)
    return OrderQuoteResponse(
        station_id=station.station_id,
        station_name=station.name,
        grade=grade.name,
        litres=round(litres, 2),
        price_per_litre=round(price_per_litre, 2),
        fuel_cost=fuel_cost,
        delivery_fee=round(delivery_fee, 2),
        total_amount=total,
        payment_method="cash_on_delivery",
    )


def place_order(
    db: Session,
    *,
    customer: User,
    payload: OrderCreateRequest,
) -> OrderOut:
    """Validate and place a Cash on Delivery fuel order (FR-O1, FR-O2, FR-O8)."""
    address = payload.delivery_address.strip()
    if not address:
        raise ValidationError("Delivery address is required.")

    station, grade, _, price_per_litre, delivery_fee = _validate_order_inputs(
        db,
        station_id=payload.station_id,
        grade_name=payload.grade,
        litres=payload.litres,
    )

    total_amount = round(payload.litres * price_per_litre + delivery_fee, 2)
    now = utc_now()
    order = FuelOrder(
        customer_id=customer.user_id,
        station_id=station.station_id,
        grade_id=grade.grade_id,
        partner_id=None,
        litres=payload.litres,
        price_per_litre=price_per_litre,
        delivery_fee=delivery_fee,
        total_amount=total_amount,
        payment_method="cash_on_delivery",
        delivery_address=address,
        latitude=payload.latitude,
        longitude=payload.longitude,
        status="placed",
        placed_at=now,
    )
    db.add(order)
    db.flush()

    create_notification(
        db,
        user_id=station.manager_id,
        notif_type="order_placed",
        message=f"New order #{order.order_id} for {payload.litres} L of {grade.name} at {station.name}.",
    )
    db.commit()
    db.refresh(order)
    return serialize_order(db, order, viewer_role="customer")


def list_customer_orders(db: Session, customer_id: int) -> list[OrderOut]:
    orders = (
        db.query(FuelOrder)
        .filter(FuelOrder.customer_id == customer_id)
        .order_by(FuelOrder.placed_at.desc(), FuelOrder.order_id.desc())
        .all()
    )
    return [serialize_order(db, o, viewer_role="customer") for o in orders]


def get_customer_order(db: Session, customer_id: int, order_id: int) -> OrderOut:
    order = db.query(FuelOrder).filter(FuelOrder.order_id == order_id).first()
    if not order:
        raise NotFoundError("Order not found.")
    if order.customer_id != customer_id:
        raise ForbiddenError("You can only view your own orders.")
    return serialize_order(db, order, viewer_role="customer")


def cancel_customer_order(
    db: Session,
    *,
    customer: User,
    order_id: int,
    payload: Optional[OrderCancelRequest] = None,
) -> OrderOut:
    """Cancel an order not yet picked up and release any reserved stock (FR-O5)."""
    order = db.query(FuelOrder).filter(FuelOrder.order_id == order_id).first()
    if not order:
        raise NotFoundError("Order not found.")
    if order.customer_id != customer.user_id:
        raise ForbiddenError("You can only cancel your own orders.")
    if order.status not in ("placed", "accepted", "ready"):
        raise ConflictError(
            f"Order in status '{order.status}' can no longer be cancelled."
        )

    was_reserved = order.status in ("accepted", "ready")
    now = utc_now()

    res = db.execute(
        update(FuelOrder)
        .where(
            FuelOrder.order_id == order_id,
            FuelOrder.status.in_(["placed", "accepted", "ready"]),
        )
        .values(
            status="cancelled",
            cancelled_at=now,
            reason=(payload.reason.strip() if payload and payload.reason else "Cancelled by customer"),
        )
    )
    if res.rowcount == 0:
        db.rollback()
        raise ConflictError("Order status changed concurrently and cannot be cancelled.")

    if was_reserved:
        db.execute(
            update(Inventory)
            .where(
                Inventory.station_id == order.station_id,
                Inventory.grade_id == order.grade_id,
            )
            .values(
                reserved_litres=Inventory.reserved_litres - order.litres,
            )
        )

    station = db.query(Station).filter(Station.station_id == order.station_id).first()
    if station:
        create_notification(
            db,
            user_id=station.manager_id,
            notif_type="order_cancelled",
            message=f"Order #{order.order_id} was cancelled by the customer.",
        )
    if order.partner_id is not None:
        partner = db.query(DeliveryPartner).filter(DeliveryPartner.partner_id == order.partner_id).first()
        if partner:
            create_notification(
                db,
                user_id=partner.user_id,
                notif_type="order_cancelled",
                message=f"Order #{order.order_id} was cancelled by the customer.",
            )

    db.commit()
    db.refresh(order)
    return serialize_order(db, order, viewer_role="customer")


# --- Station Manager Order Handling (FR-O3, FR-O7, NFR-S3, NFR-CR2) ---

def _get_manager_verified_station(db: Session, manager_id: int, station_id: int) -> Station:
    station = db.query(Station).filter(Station.station_id == station_id).first()
    if not station:
        raise NotFoundError("Station not found.")
    if station.manager_id != manager_id:
        raise ForbiddenError("You can only access your own station's orders.")
    if station.verification_status != "verified":
        raise ForbiddenError("Station must be verified by Admin before managing orders.")
    return station


def list_station_orders(
    db: Session,
    *,
    manager_id: int,
    station_id: int,
    status_filter: Optional[str] = None,
) -> list[OrderOut]:
    station = db.query(Station).filter(Station.station_id == station_id).first()
    if not station:
        raise NotFoundError("Station not found.")
    if station.manager_id != manager_id:
        raise ForbiddenError("You can only access your own station's orders.")

    query = db.query(FuelOrder).filter(FuelOrder.station_id == station_id)
    if status_filter:
        query = query.filter(FuelOrder.status == status_filter)
    orders = query.order_by(FuelOrder.placed_at.desc(), FuelOrder.order_id.desc()).all()
    return [serialize_order(db, o, viewer_role="manager") for o in orders]


def accept_station_order(
    db: Session,
    *,
    manager: User,
    station_id: int,
    order_id: int,
) -> OrderOut:
    """Accept a placed order and atomically reserve its litres (FR-O3, NFR-CR2)."""
    station = _get_manager_verified_station(db, manager.user_id, station_id)
    order = (
        db.query(FuelOrder)
        .filter(FuelOrder.order_id == order_id, FuelOrder.station_id == station_id)
        .first()
    )
    if not order:
        raise NotFoundError("Order not found for this station.")
    if order.status != "placed":
        raise ConflictError(f"Only 'placed' orders can be accepted (current: '{order.status}').")

    now = utc_now()

    # Atomic reservation guard: reserved_litres + order.litres <= current_litres (NFR-CR2)
    inv_res = db.execute(
        update(Inventory)
        .where(
            Inventory.station_id == station_id,
            Inventory.grade_id == order.grade_id,
            (Inventory.current_litres - Inventory.reserved_litres) >= order.litres,
        )
        .values(reserved_litres=Inventory.reserved_litres + order.litres)
    )
    if inv_res.rowcount == 0:
        db.rollback()
        raise ConflictError("Insufficient available stock to accept and reserve this order.")

    ord_res = db.execute(
        update(FuelOrder)
        .where(
            FuelOrder.order_id == order_id,
            FuelOrder.status == "placed",
        )
        .values(status="accepted", accepted_at=now)
    )
    if ord_res.rowcount == 0:
        db.rollback()
        raise ConflictError("Order was already processed concurrently.")

    if order.customer_id is not None:
        create_notification(
            db,
            user_id=order.customer_id,
            notif_type="order_accepted",
            message=f"Your order #{order.order_id} was accepted by {station.name}.",
        )

    # Notify verified, available, active delivery partners (FR-O8, FR-DP1)
    available_partners = (
        db.query(DeliveryPartner)
        .join(User, User.user_id == DeliveryPartner.user_id)
        .filter(
            DeliveryPartner.verification_status == "verified",
            DeliveryPartner.is_available.is_(True),
            User.status == "active",
        )
        .all()
    )
    area = _extract_drop_off_area(order.delivery_address) or "Dhaka"
    for dp in available_partners:
        create_notification(
            db,
            user_id=dp.user_id,
            notif_type="delivery_request",
            message=(
                f"New delivery request #{order.order_id}: {order.litres} L from "
                f"{station.name} to {area} (Fee: {order.delivery_fee} BDT)."
            ),
        )

    db.commit()
    db.refresh(order)
    return serialize_order(db, order, viewer_role="manager")


def reject_station_order(
    db: Session,
    *,
    manager: User,
    station_id: int,
    order_id: int,
    payload: OrderRejectRequest,
) -> OrderOut:
    """Reject a placed order with a reason (FR-O3)."""
    station = _get_manager_verified_station(db, manager.user_id, station_id)
    order = (
        db.query(FuelOrder)
        .filter(FuelOrder.order_id == order_id, FuelOrder.station_id == station_id)
        .first()
    )
    if not order:
        raise NotFoundError("Order not found for this station.")
    if order.status != "placed":
        raise ConflictError(f"Only 'placed' orders can be rejected (current: '{order.status}').")

    reason = payload.reason.strip()
    if not reason:
        raise ValidationError("A rejection reason is required.")

    now = utc_now()
    order.status = "rejected"
    order.reason = reason
    order.rejected_at = now

    if order.customer_id is not None:
        create_notification(
            db,
            user_id=order.customer_id,
            notif_type="order_rejected",
            message=f"Your order #{order.order_id} at {station.name} was rejected: {reason}",
        )

    db.commit()
    db.refresh(order)
    return serialize_order(db, order, viewer_role="manager")


def mark_order_ready(
    db: Session,
    *,
    manager: User,
    station_id: int,
    order_id: int,
) -> OrderOut:
    """Mark an accepted order as Ready for pickup (FR-O3)."""
    station = _get_manager_verified_station(db, manager.user_id, station_id)
    order = (
        db.query(FuelOrder)
        .filter(FuelOrder.order_id == order_id, FuelOrder.station_id == station_id)
        .first()
    )
    if not order:
        raise NotFoundError("Order not found for this station.")
    if order.status != "accepted":
        raise ConflictError(
            f"Only 'accepted' orders can be marked Ready for pickup (current: '{order.status}')."
        )

    order.status = "ready"
    order.ready_at = utc_now()

    if order.customer_id is not None:
        create_notification(
            db,
            user_id=order.customer_id,
            notif_type="order_ready",
            message=f"Your order #{order.order_id} is ready for pickup at {station.name}.",
        )
    if order.partner_id is not None:
        partner = (
            db.query(DeliveryPartner)
            .filter(DeliveryPartner.partner_id == order.partner_id)
            .first()
        )
        if partner:
            create_notification(
                db,
                user_id=partner.user_id,
                notif_type="order_ready",
                message=f"Order #{order.order_id} at {station.name} is ready for pickup.",
            )

    db.commit()
    db.refresh(order)
    return serialize_order(db, order, viewer_role="manager")


# --- Delivery Partner Services (FR-DP1 to FR-DP4, FR-O6, NFR-CR2) ---

def _get_partner_profile(db: Session, user: User) -> DeliveryPartner:
    partner = (
        db.query(DeliveryPartner)
        .filter(DeliveryPartner.user_id == user.user_id)
        .first()
    )
    if not partner:
        raise NotFoundError("Delivery partner profile not found.")
    return partner


def set_partner_availability(
    db: Session,
    *,
    user: User,
    is_available: bool,
) -> DeliveryPartner:
    partner = _get_partner_profile(db, user)
    if is_available and partner.verification_status != "verified":
        raise ForbiddenError(
            "Only Admin-verified delivery partners can go Available for requests."
        )
    partner.is_available = is_available
    db.commit()
    db.refresh(partner)
    return partner


def list_open_delivery_requests(db: Session, *, user: User) -> list[OrderOut]:
    """Return open accepted/ready orders waiting for a partner (FR-DP2, FR-A3)."""
    partner = _get_partner_profile(db, user)
    if partner.verification_status != "verified":
        raise ForbiddenError("Only Admin-verified delivery partners can view delivery requests.")
    if not partner.is_available:
        return []

    orders = (
        db.query(FuelOrder)
        .filter(
            FuelOrder.partner_id.is_(None),
            FuelOrder.status.in_(["accepted", "ready"]),
        )
        .order_by(FuelOrder.accepted_at.asc(), FuelOrder.order_id.asc())
        .all()
    )
    return [serialize_order(db, o, viewer_role="delivery_partner") for o in orders]


def list_partner_assigned_orders(db: Session, *, user: User) -> list[OrderOut]:
    partner = _get_partner_profile(db, user)
    orders = (
        db.query(FuelOrder)
        .filter(
            FuelOrder.partner_id == partner.partner_id,
            FuelOrder.status.in_(["accepted", "ready", "out_for_delivery"]),
        )
        .order_by(FuelOrder.accepted_at.desc())
        .all()
    )
    return [serialize_order(db, o, viewer_role="delivery_partner") for o in orders]


def accept_delivery_request(
    db: Session,
    *,
    user: User,
    order_id: int,
) -> OrderOut:
    """Atomically claim an open delivery request (FR-DP2, NFR-CR2)."""
    partner = _get_partner_profile(db, user)
    if partner.verification_status != "verified":
        raise ForbiddenError("Only Admin-verified delivery partners can accept delivery requests.")
    if not partner.is_available:
        raise ForbiddenError("Set your status to Available before accepting a delivery request.")

    order = db.query(FuelOrder).filter(FuelOrder.order_id == order_id).first()
    if not order:
        raise NotFoundError("Order not found.")

    res = db.execute(
        update(FuelOrder)
        .where(
            FuelOrder.order_id == order_id,
            FuelOrder.partner_id.is_(None),
            FuelOrder.status.in_(["accepted", "ready"]),
        )
        .values(partner_id=partner.partner_id)
    )
    if res.rowcount == 0:
        db.rollback()
        raise ConflictError("Delivery request is no longer available.")

    station = db.query(Station).filter(Station.station_id == order.station_id).first()
    if station:
        create_notification(
            db,
            user_id=station.manager_id,
            notif_type="partner_assigned",
            message=f"Delivery partner {user.name} accepted order #{order.order_id}.",
        )
    if order.customer_id is not None:
        create_notification(
            db,
            user_id=order.customer_id,
            notif_type="partner_assigned",
            message=f"{user.name} has been assigned to deliver your order #{order.order_id}.",
        )

    db.commit()
    db.refresh(order)
    return serialize_order(db, order, viewer_role="delivery_partner")


def update_delivery_status(
    db: Session,
    *,
    user: User,
    order_id: int,
    payload: DeliveryStatusUpdateRequest,
) -> OrderOut:
    """Update delivery status: out_for_delivery -> delivered / failed (FR-DP3, FR-O6, NFR-CR2)."""
    partner = _get_partner_profile(db, user)
    if partner.verification_status != "verified":
        raise ForbiddenError("Delivery partner is not verified.")

    order = db.query(FuelOrder).filter(FuelOrder.order_id == order_id).first()
    if not order:
        raise NotFoundError("Order not found.")
    if order.partner_id != partner.partner_id:
        raise ForbiddenError("You can only update orders assigned to you.")

    now = utc_now()
    station = db.query(Station).filter(Station.station_id == order.station_id).first()
    grade = db.query(FuelGrade).filter(FuelGrade.grade_id == order.grade_id).first()

    if payload.status == "out_for_delivery":
        if order.status != "ready":
            raise ConflictError(
                f"Order must be 'ready' (Ready for pickup) before marking 'out_for_delivery' (current: '{order.status}')."
            )
        order.status = "out_for_delivery"
        order.picked_up_at = now
        if order.customer_id is not None:
            create_notification(
                db,
                user_id=order.customer_id,
                notif_type="order_picked_up",
                message=f"Your order #{order.order_id} has been picked up and is out for delivery.",
            )
        db.commit()
        db.refresh(order)
        return serialize_order(db, order, viewer_role="delivery_partner")

    if payload.status == "delivered":
        if order.status != "out_for_delivery":
            raise ConflictError(
                f"Order must be 'out_for_delivery' before marking 'delivered' (current: '{order.status}')."
            )
        if payload.cash_collected is False:
            raise ValidationError("Cash on delivery collection must be confirmed.")

        # Deduct stock, release reservation, save INVENTORY_LOG & linked SALES_RECORD (FR-O6)
        inv = (
            db.query(Inventory)
            .filter(
                Inventory.station_id == order.station_id,
                Inventory.grade_id == order.grade_id,
            )
            .first()
        )
        if not inv or inv.current_litres < order.litres:
            raise ConflictError("Station inventory is inconsistent for delivery deduction.")

        inv.current_litres = max(0.0, inv.current_litres - order.litres)
        inv.reserved_litres = max(0.0, inv.reserved_litres - order.litres)
        inv.updated_at = now
        inv.updated_by = station.manager_id if station else user.user_id

        db.add(
            InventoryLog(
                station_id=order.station_id,
                grade_id=order.grade_id,
                litres=inv.current_litres,
                recorded_at=now,
                recorded_by=station.manager_id if station else user.user_id,
            )
        )
        db.add(
            SalesRecord(
                station_id=order.station_id,
                grade_id=order.grade_id,
                litres_sold=order.litres,
                period_start=order.placed_at,
                period_end=now,
                recorded_by=station.manager_id if station else user.user_id,
                is_synthetic=False,
                order_id=order.order_id,
            )
        )

        order.status = "delivered"
        order.cash_collected = True
        order.delivered_at = now

        if order.customer_id is not None:
            create_notification(
                db,
                user_id=order.customer_id,
                notif_type="order_delivered",
                message=f"Your order #{order.order_id} has been delivered. Cash collected: {order.total_amount} BDT.",
            )
        if station:
            create_notification(
                db,
                user_id=station.manager_id,
                notif_type="order_delivered",
                message=f"Order #{order.order_id} ({order.litres} L {grade.name if grade else ''}) delivered; inventory updated.",
            )

        db.commit()
        db.refresh(order)

        # Re-evaluate stock-out alert after deduction
        if station and grade:
            avail = max(0.0, inv.current_litres - inv.reserved_litres)
            generate_forecast_and_stockout(
                db,
                station=station,
                grade=grade,
                available_litres=avail,
                hours=24,
                persist_prediction=False,
                check_alert=True,
            )

        return serialize_order(db, order, viewer_role="delivery_partner")

    if payload.status == "failed":
        if order.status != "out_for_delivery":
            raise ConflictError(
                f"Only 'out_for_delivery' orders can be marked 'failed' (current: '{order.status}')."
            )
        reason = payload.reason.strip() if payload.reason else ""
        if not reason:
            raise ValidationError("A failure reason is required (e.g., customer unreachable).")

        order.status = "failed"
        order.reason = reason
        order.failed_at = now

        # Release reserved stock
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

        if order.customer_id is not None:
            create_notification(
                db,
                user_id=order.customer_id,
                notif_type="order_failed",
                message=f"Delivery failed for order #{order.order_id}: {reason}",
            )
        if station:
            create_notification(
                db,
                user_id=station.manager_id,
                notif_type="order_failed",
                message=f"Delivery failed for order #{order.order_id}: {reason}. Stock reservation released.",
            )

        db.commit()
        db.refresh(order)
        return serialize_order(db, order, viewer_role="delivery_partner")

    raise ValidationError("Unsupported delivery status transition.")


def get_partner_delivery_history(db: Session, *, user: User) -> DeliveryHistoryResponse:
    """Return completed deliveries and totals for the delivery partner (FR-DP4)."""
    partner = _get_partner_profile(db, user)
    orders = (
        db.query(FuelOrder)
        .filter(
            FuelOrder.partner_id == partner.partner_id,
            FuelOrder.status.in_(["delivered", "failed"]),
        )
        .order_by(FuelOrder.delivered_at.desc(), FuelOrder.failed_at.desc())
        .all()
    )
    completed = [o for o in orders if o.status == "delivered"]
    avg_rating, total_ratings, _ = get_partner_rating_stats(db, partner.partner_id)
    return DeliveryHistoryResponse(
        total_completed_deliveries=len(completed),
        total_litres_delivered=round(sum(o.litres for o in completed), 2),
        total_delivery_fees_earned=round(sum(o.delivery_fee for o in completed), 2),
        total_cash_collected=round(sum(o.total_amount for o in completed if o.cash_collected), 2),
        average_rating=avg_rating,
        total_ratings=total_ratings,
        deliveries=[serialize_order(db, o, viewer_role="delivery_partner") for o in orders],
    )


# --- Delivery Partner Rating System ---

def _validate_customer_delivered_order(
    db: Session,
    *,
    customer: User,
    order_id: int,
) -> FuelOrder:
    order = db.query(FuelOrder).filter(FuelOrder.order_id == order_id).first()
    if not order:
        raise NotFoundError("Order not found.")
    if order.customer_id != customer.user_id:
        raise ForbiddenError("You can only rate delivery partners for your own orders.")
    if order.status != "delivered":
        raise ConflictError(
            f"You can only rate a delivery partner after the order is delivered (current status: '{order.status}')."
        )
    if order.partner_id is None:
        raise ConflictError("No delivery partner was assigned to this order.")
    return order


def rate_delivery_partner(
    db: Session,
    *,
    customer: User,
    order_id: int,
    payload: DeliveryRatingCreateRequest,
) -> DeliveryRatingOut:
    """Submit a 1-5 star rating and optional review for the assigned delivery partner."""
    order = _validate_customer_delivered_order(db, customer=customer, order_id=order_id)

    existing = (
        db.query(Rating)
        .filter(
            Rating.order_id == order.order_id,
            Rating.rating_type == "delivery_partner",
        )
        .first()
    )
    if existing:
        raise ConflictError(
            "You have already rated the delivery partner for this order. Update the existing rating instead."
        )

    clean_comment = payload.comment.strip() if payload.comment else None
    if clean_comment == "":
        clean_comment = None

    rating = Rating(
        user_id=customer.user_id,
        station_id=None,
        partner_id=order.partner_id,
        order_id=order.order_id,
        rating_type="delivery_partner",
        score=payload.score,
        comment=clean_comment,
        created_at=utc_now(),
        updated_at=None,
    )
    db.add(rating)

    partner = (
        db.query(DeliveryPartner)
        .filter(DeliveryPartner.partner_id == order.partner_id)
        .first()
    )
    if partner:
        create_notification(
            db,
            user_id=partner.user_id,
            notif_type="delivery_rated",
            message=f"You received a {payload.score}-star rating for order #{order.order_id}.",
        )

    db.commit()
    db.refresh(rating)
    return serialize_delivery_rating(db, rating)


def update_delivery_partner_rating(
    db: Session,
    *,
    customer: User,
    order_id: int,
    payload: DeliveryRatingCreateRequest,
) -> DeliveryRatingOut:
    """Update an existing delivery partner rating for a delivered order."""
    order = _validate_customer_delivered_order(db, customer=customer, order_id=order_id)

    rating = (
        db.query(Rating)
        .filter(
            Rating.order_id == order.order_id,
            Rating.rating_type == "delivery_partner",
        )
        .first()
    )
    if not rating:
        raise NotFoundError("No rating found for this order yet.")
    if rating.user_id != customer.user_id:
        raise ForbiddenError("You can only update your own rating.")

    clean_comment = payload.comment.strip() if payload.comment else None
    if clean_comment == "":
        clean_comment = None

    rating.score = payload.score
    rating.comment = clean_comment
    rating.updated_at = utc_now()
    db.commit()
    db.refresh(rating)
    return serialize_delivery_rating(db, rating)


def get_order_delivery_rating(
    db: Session,
    *,
    customer: User,
    order_id: int,
) -> DeliveryRatingOut:
    order = db.query(FuelOrder).filter(FuelOrder.order_id == order_id).first()
    if not order:
        raise NotFoundError("Order not found.")
    if order.customer_id != customer.user_id:
        raise ForbiddenError("You can only view ratings for your own orders.")

    rating = (
        db.query(Rating)
        .filter(
            Rating.order_id == order.order_id,
            Rating.rating_type == "delivery_partner",
        )
        .first()
    )
    if not rating:
        raise NotFoundError("No delivery partner rating submitted for this order.")
    return serialize_delivery_rating(db, rating)


def get_delivery_partner_rating_profile(
    db: Session,
    *,
    partner_id: int,
) -> DeliveryPartnerRatingProfileOut:
    """Return a Delivery Partner's 5-star average, total count, star breakdown, and reviews."""
    partner = (
        db.query(DeliveryPartner)
        .filter(DeliveryPartner.partner_id == partner_id)
        .first()
    )
    if not partner:
        raise NotFoundError("Delivery partner not found.")
    user = db.query(User).filter(User.user_id == partner.user_id).first()
    if not user or user.status == "deleted":
        raise NotFoundError("Delivery partner not found.")

    avg, total, dist = get_partner_rating_stats(db, partner.partner_id)
    review_rows = (
        db.query(Rating)
        .filter(
            Rating.partner_id == partner.partner_id,
            Rating.rating_type == "delivery_partner",
        )
        .order_by(Rating.created_at.desc(), Rating.rating_id.desc())
        .all()
    )
    reviews = [serialize_delivery_rating(db, r) for r in review_rows]

    return DeliveryPartnerRatingProfileOut(
        partner_id=partner.partner_id,
        name=user.name,
        vehicle_type=partner.vehicle_type,
        plate_no=partner.plate_no,
        verification_status=partner.verification_status,
        average_rating=avg,
        max_stars=5,
        average_rating_display=f"{avg:.1f} / 5" if total > 0 else "No ratings yet",
        total_ratings=total,
        star_distribution=dist,
        reviews=reviews,
    )


def get_delivery_partner_dashboard(
    db: Session,
    *,
    user: User,
) -> DeliveryPartnerDashboardOut:
    """Return Delivery Partner's own dashboard including delivery totals and ratings."""
    partner = _get_partner_profile(db, user)
    profile = get_delivery_partner_rating_profile(db, partner_id=partner.partner_id)

    active_count = (
        db.query(FuelOrder)
        .filter(
            FuelOrder.partner_id == partner.partner_id,
            FuelOrder.status.in_(["accepted", "ready", "out_for_delivery"]),
        )
        .count()
    )
    completed_orders = (
        db.query(FuelOrder)
        .filter(
            FuelOrder.partner_id == partner.partner_id,
            FuelOrder.status == "delivered",
        )
        .all()
    )

    partner_summary = DeliveryPartnerSummary(
        partner_id=partner.partner_id,
        vehicle_type=partner.vehicle_type,
        plate_no=partner.plate_no,
        licence_no=partner.licence_no,
        verification_status=partner.verification_status,
        rejection_reason=partner.rejection_reason,
        is_available=partner.is_available,
        average_rating=profile.average_rating,
        total_ratings=profile.total_ratings,
    )

    return DeliveryPartnerDashboardOut(
        partner=partner_summary,
        active_orders_count=active_count,
        completed_deliveries_count=len(completed_orders),
        total_litres_delivered=round(sum(o.litres for o in completed_orders), 2),
        total_delivery_fees_earned=round(sum(o.delivery_fee for o in completed_orders), 2),
        total_cash_collected=round(
            sum(o.total_amount for o in completed_orders if o.cash_collected), 2
        ),
        average_rating=profile.average_rating,
        max_stars=5,
        average_rating_display=profile.average_rating_display,
        total_ratings=profile.total_ratings,
        star_distribution=profile.star_distribution,
        reviews=profile.reviews,
    )
