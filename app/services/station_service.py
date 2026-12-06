from datetime import timedelta
from typing import Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.ai.fallback import haversine_km
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.db.session import utc_now
from app.models.ai_system import Alert, Prediction, Rating
from app.models.order import FuelOrder
from app.models.station import (
    FuelGrade,
    FuelPrice,
    Inventory,
    InventoryLog,
    SalesRecord,
    Station,
)
from app.models.user import FillupLog, User, Vehicle
from app.schemas.customer import (
    FillupCreateRequest,
    FillupOut,
    SystemGradeStockSummary,
    SystemStockSummaryResponse,
    VehicleCreateRequest,
)
from app.schemas.station import (
    AlertOut,
    FuelGradeStatusOut,
    InventoryBatchUpdateRequest,
    RatingCreateRequest,
    RatingOut,
    SalesRecordCreateRequest,
    SalesRecordOut,
    StationCreateRequest,
    StationDashboardOut,
    StationOut,
    StationUpdateRequest,
)
from app.services.ai_service import (
    generate_forecast_and_stockout,
    get_grade_by_name,
    get_setting_float,
)


def get_latest_prices_map(db: Session) -> dict[int, float]:
    """Return latest Admin-set official price_per_litre keyed by grade_id."""
    grades = db.query(FuelGrade).all()
    prices: dict[int, float] = {}
    for g in grades:
        latest = (
            db.query(FuelPrice)
            .filter(FuelPrice.grade_id == g.grade_id)
            .order_by(FuelPrice.effective_from.desc(), FuelPrice.price_id.desc())
            .first()
        )
        prices[g.grade_id] = latest.price_per_litre if latest else 0.0
    return prices


def _build_grade_status(
    *,
    grade: FuelGrade,
    inv: Optional[Inventory],
    official_price: float,
    stale_hours: float,
    low_pct: float,
    now,
) -> FuelGradeStatusOut:
    if inv is None:
        return FuelGradeStatusOut(
            grade_id=grade.grade_id,
            grade=grade.name,
            official_price_per_litre=official_price,
            status="Unknown",
            freshness_label="Unknown",
            is_stale=True,
            opening_stock_litres=0.0,
            current_litres=0.0,
            reserved_litres=0.0,
            available_now_litres=0.0,
            capacity_litres=0.0,
            percentage_remaining=0.0,
            last_updated_at=None,
        )

    available_now = max(0.0, inv.current_litres - inv.reserved_litres)
    is_stale = (now - inv.updated_at) > timedelta(hours=stale_hours)
    freshness = "Unreliable (stale)" if is_stale else "Fresh"

    if available_now <= 0.0:
        status_str = "Out"
    elif inv.capacity_litres > 0 and (available_now / inv.capacity_litres) * 100.0 <= low_pct:
        status_str = "Low"
    else:
        status_str = "Available"

    today = now.date()
    opening = inv.opening_litres if inv.opening_date == today else inv.current_litres
    if opening > 0:
        pct_remaining = round(min(100.0, (available_now / opening) * 100.0), 1)
    elif inv.capacity_litres > 0:
        pct_remaining = round(min(100.0, (available_now / inv.capacity_litres) * 100.0), 1)
    else:
        pct_remaining = 0.0

    return FuelGradeStatusOut(
        grade_id=grade.grade_id,
        grade=grade.name,
        official_price_per_litre=official_price,
        status=status_str,  # type: ignore[arg-type]
        freshness_label=freshness,  # type: ignore[arg-type]
        is_stale=is_stale,
        opening_stock_litres=round(opening, 2),
        current_litres=round(inv.current_litres, 2),
        reserved_litres=round(inv.reserved_litres, 2),
        available_now_litres=round(available_now, 2),
        capacity_litres=round(inv.capacity_litres, 2),
        percentage_remaining=pct_remaining,
        last_updated_at=inv.updated_at,
    )


def build_station_out(
    db: Session,
    station: Station,
    *,
    customer_lat: Optional[float] = None,
    customer_lng: Optional[float] = None,
) -> StationOut:
    now = utc_now()
    stale_hours = get_setting_float(db, "stale_data_hours", 6.0)
    low_pct = get_setting_float(db, "low_stock_percentage", 20.0)
    grades = db.query(FuelGrade).order_by(FuelGrade.grade_id.asc()).all()
    prices = get_latest_prices_map(db)
    inv_map = {
        inv.grade_id: inv
        for inv in db.query(Inventory).filter(Inventory.station_id == station.station_id).all()
    }

    grade_statuses = [
        _build_grade_status(
            grade=g,
            inv=inv_map.get(g.grade_id),
            official_price=prices.get(g.grade_id, 0.0),
            stale_hours=stale_hours,
            low_pct=low_pct,
            now=now,
        )
        for g in grades
    ]

    rating_stats = (
        db.query(func.avg(Rating.score), func.count(Rating.rating_id))
        .filter(
            Rating.station_id == station.station_id,
            Rating.rating_type == "station",
        )
        .first()
    )
    avg_rating = round(float(rating_stats[0]), 2) if rating_stats and rating_stats[0] is not None else None
    rating_count = int(rating_stats[1]) if rating_stats else 0

    dist_km = None
    if customer_lat is not None and customer_lng is not None:
        dist_km = round(haversine_km(customer_lat, customer_lng, station.latitude, station.longitude), 2)

    return StationOut(
        station_id=station.station_id,
        manager_id=station.manager_id,
        name=station.name,
        address=station.address,
        latitude=station.latitude,
        longitude=station.longitude,
        license_no=station.license_no,
        offers_delivery=station.offers_delivery,
        verification_status=station.verification_status,
        rejection_reason=station.rejection_reason,
        verified_at=station.verified_at,
        average_rating=avg_rating,
        rating_count=rating_count,
        distance_km=dist_km,
        grades=grade_statuses,
    )


def list_verified_stations_for_customer(
    db: Session,
    *,
    grade_filter: Optional[str] = None,
    max_distance_km: Optional[float] = None,
    lat: Optional[float] = None,
    lng: Optional[float] = None,
    offers_delivery: Optional[bool] = None,
) -> list[StationOut]:
    """List verified stations only (FR-A3, FR-C1, FR-C3)."""
    query = db.query(Station).filter(Station.verification_status == "verified")
    if offers_delivery is not None:
        query = query.filter(Station.offers_delivery.is_(offers_delivery))

    stations = query.order_by(Station.station_id.asc()).all()
    results: list[StationOut] = []

    for st in stations:
        st_out = build_station_out(db, st, customer_lat=lat, customer_lng=lng)
        if max_distance_km is not None and st_out.distance_km is not None:
            if st_out.distance_km > max_distance_km:
                continue
        if grade_filter:
            g_lower = grade_filter.lower()
            matching = [g for g in st_out.grades if g.grade == g_lower and g.available_now_litres > 0]
            if not matching:
                continue
        results.append(st_out)

    if lat is not None and lng is not None:
        results.sort(key=lambda s: s.distance_km if s.distance_km is not None else 999999.0)
    return results


def get_verified_station_detail(
    db: Session,
    station_id: int,
    *,
    lat: Optional[float] = None,
    lng: Optional[float] = None,
) -> StationOut:
    """Fetch a single verified station's details and today's stock (FR-A3, FR-C6)."""
    station = db.query(Station).filter(Station.station_id == station_id).first()
    if not station or station.verification_status != "verified":
        raise NotFoundError("Verified station not found.")
    return build_station_out(db, station, customer_lat=lat, customer_lng=lng)


def get_system_stock_summary(db: Session) -> SystemStockSummaryResponse:
    """Aggregate available stock across verified stations with non-stale data (FR-C7, UC15)."""
    now = utc_now()
    stale_hours = get_setting_float(db, "stale_data_hours", 6.0)
    grades = db.query(FuelGrade).order_by(FuelGrade.grade_id.asc()).all()
    prices = get_latest_prices_map(db)
    verified_stations = db.query(Station).filter(Station.verification_status == "verified").all()
    verified_ids = [s.station_id for s in verified_stations]

    summary_items: list[SystemGradeStockSummary] = []
    for g in grades:
        total_avail = 0.0
        stations_with_stock = 0
        fresh_count = 0
        stale_excluded = 0

        if verified_ids:
            invs = (
                db.query(Inventory)
                .filter(
                    Inventory.station_id.in_(verified_ids),
                    Inventory.grade_id == g.grade_id,
                )
                .all()
            )
            for inv in invs:
                is_stale = (now - inv.updated_at) > timedelta(hours=stale_hours)
                if is_stale:
                    stale_excluded += 1
                    continue
                fresh_count += 1
                avail = max(0.0, inv.current_litres - inv.reserved_litres)
                total_avail += avail
                if avail > 0:
                    stations_with_stock += 1

        summary_items.append(
            SystemGradeStockSummary(
                grade_id=g.grade_id,
                grade=g.name,
                official_price_per_litre=prices.get(g.grade_id, 0.0),
                total_available_litres=round(total_avail, 2),
                stations_with_stock_count=stations_with_stock,
                fresh_stations_count=fresh_count,
                stale_stations_excluded_count=stale_excluded,
            )
        )

    return SystemStockSummaryResponse(
        generated_at=now,
        stale_threshold_hours=stale_hours,
        grades=summary_items,
    )


def create_station_for_manager(
    db: Session,
    manager: User,
    payload: StationCreateRequest,
) -> StationOut:
    dup = db.query(Station).filter(Station.license_no == payload.license_no.strip()).first()
    if dup:
        raise ConflictError("A station with this licence number already exists.")
    station = Station(
        manager_id=manager.user_id,
        name=payload.name.strip(),
        address=payload.address.strip(),
        latitude=payload.latitude,
        longitude=payload.longitude,
        license_no=payload.license_no.strip(),
        offers_delivery=payload.offers_delivery,
        verification_status="pending",
        created_at=utc_now(),
    )
    db.add(station)
    db.commit()
    db.refresh(station)
    return build_station_out(db, station)


def _get_manager_station(
    db: Session,
    manager_id: int,
    station_id: int,
    *,
    require_verified: bool = False,
) -> Station:
    station = db.query(Station).filter(Station.station_id == station_id).first()
    if not station:
        raise NotFoundError("Station not found.")
    if station.manager_id != manager_id:
        raise ForbiddenError("You can only access your own station's data.")
    if require_verified and station.verification_status != "verified":
        raise ForbiddenError("Station must be verified by Admin before managing inventory or orders.")
    return station


def list_manager_stations(db: Session, manager_id: int) -> list[StationOut]:
    stations = (
        db.query(Station)
        .filter(Station.manager_id == manager_id)
        .order_by(Station.station_id.asc())
        .all()
    )
    return [build_station_out(db, s) for s in stations]


def update_manager_station(
    db: Session,
    manager_id: int,
    station_id: int,
    payload: StationUpdateRequest,
) -> StationOut:
    station = _get_manager_station(db, manager_id, station_id, require_verified=False)
    if payload.name is not None:
        station.name = payload.name.strip()
    if payload.address is not None:
        station.address = payload.address.strip()
    if payload.latitude is not None:
        station.latitude = payload.latitude
    if payload.longitude is not None:
        station.longitude = payload.longitude
    if payload.offers_delivery is not None:
        station.offers_delivery = payload.offers_delivery
    db.commit()
    db.refresh(station)
    return build_station_out(db, station)


def update_station_inventory(
    db: Session,
    *,
    manager: User,
    station_id: int,
    payload: InventoryBatchUpdateRequest,
) -> StationOut:
    """Validate and update fuel inventory, log snapshot, and trigger AI forecast/stock-out alert (FR-S1, FR-S3, FR-S6)."""
    station = _get_manager_station(db, manager.user_id, station_id, require_verified=True)
    now = utc_now()
    today = now.date()

    # Validate ALL items before writing anything (FR-S3 / UC8 alternate flow)
    validated_updates: list[tuple[FuelGrade, Optional[Inventory], float, float]] = []
    for item in payload.items:
        grade = get_grade_by_name(db, item.grade)
        inv = (
            db.query(Inventory)
            .filter(
                Inventory.station_id == station.station_id,
                Inventory.grade_id == grade.grade_id,
            )
            .first()
        )
        capacity = (
            item.capacity_litres
            if item.capacity_litres is not None
            else (inv.capacity_litres if inv else 10000.0)
        )
        if item.current_litres < 0:
            raise ValidationError(f"Stock for {item.grade} cannot be negative.")
        if item.current_litres > capacity:
            raise ValidationError(
                f"Stock for {item.grade} ({item.current_litres} L) exceeds tank capacity ({capacity} L)."
            )
        if inv and item.current_litres < inv.reserved_litres:
            raise ConflictError(
                f"Stock for {item.grade} ({item.current_litres} L) cannot be below currently reserved order stock ({inv.reserved_litres} L)."
            )
        validated_updates.append((grade, inv, item.current_litres, capacity))

    # Apply updates atomically
    updated_grades: list[tuple[FuelGrade, float]] = []
    for grade, inv, new_litres, capacity in validated_updates:
        if inv is None:
            inv = Inventory(
                station_id=station.station_id,
                grade_id=grade.grade_id,
                opening_litres=new_litres,
                opening_date=today,
                current_litres=new_litres,
                reserved_litres=0.0,
                capacity_litres=capacity,
                updated_at=now,
                updated_by=manager.user_id,
            )
            db.add(inv)
            avail = new_litres
        else:
            if inv.opening_date != today:
                inv.opening_litres = new_litres
                inv.opening_date = today
            inv.current_litres = new_litres
            inv.capacity_litres = capacity
            inv.updated_at = now
            inv.updated_by = manager.user_id
            avail = max(0.0, inv.current_litres - inv.reserved_litres)

        db.add(
            InventoryLog(
                station_id=station.station_id,
                grade_id=grade.grade_id,
                litres=new_litres,
                recorded_at=now,
                recorded_by=manager.user_id,
            )
        )
        updated_grades.append((grade, avail))

    db.commit()

    # Trigger AI forecast & stock-out alert check (Figure 2)
    for grade, avail in updated_grades:
        generate_forecast_and_stockout(
            db,
            station=station,
            grade=grade,
            available_litres=avail,
            hours=24,
            persist_prediction=True,
            check_alert=True,
        )

    db.refresh(station)
    return build_station_out(db, station)


def record_station_sale(
    db: Session,
    *,
    manager: User,
    station_id: int,
    payload: SalesRecordCreateRequest,
) -> SalesRecordOut:
    """Record manual fuel sales for a verified station (FR-S2, FR-S3)."""
    station = _get_manager_station(db, manager.user_id, station_id, require_verified=True)
    if payload.period_end <= payload.period_start:
        raise ValidationError("period_end must be after period_start.")
    grade = get_grade_by_name(db, payload.grade)

    record = SalesRecord(
        station_id=station.station_id,
        grade_id=grade.grade_id,
        litres_sold=payload.litres_sold,
        period_start=payload.period_start,
        period_end=payload.period_end,
        recorded_by=manager.user_id,
        is_synthetic=False,
        order_id=None,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return SalesRecordOut(
        sale_id=record.sale_id,
        station_id=record.station_id,
        grade=grade.name,
        litres_sold=record.litres_sold,
        period_start=record.period_start,
        period_end=record.period_end,
        is_synthetic=record.is_synthetic,
        order_id=record.order_id,
    )


def list_station_sales(
    db: Session,
    *,
    manager_id: int,
    station_id: int,
    limit: int = 50,
) -> list[SalesRecordOut]:
    _get_manager_station(db, manager_id, station_id, require_verified=False)
    rows = (
        db.query(SalesRecord, FuelGrade.name)
        .join(FuelGrade, FuelGrade.grade_id == SalesRecord.grade_id)
        .filter(SalesRecord.station_id == station_id)
        .order_by(SalesRecord.period_end.desc(), SalesRecord.sale_id.desc())
        .limit(limit)
        .all()
    )
    return [
        SalesRecordOut(
            sale_id=r.sale_id,
            station_id=r.station_id,
            grade=g_name,
            litres_sold=r.litres_sold,
            period_start=r.period_start,
            period_end=r.period_end,
            is_synthetic=r.is_synthetic,
            order_id=r.order_id,
        )
        for r, g_name in rows
    ]


def get_station_dashboard(
    db: Session,
    *,
    manager_id: int,
    station_id: int,
) -> StationDashboardOut:
    """Return manager's own station dashboard: stock, recent sales, orders, alerts, forecasts (FR-S4, NFR-S3)."""
    station = _get_manager_station(db, manager_id, station_id, require_verified=False)
    station_out = build_station_out(db, station)
    recent_sales = list_station_sales(db, manager_id=manager_id, station_id=station_id, limit=20)

    incoming_count = (
        db.query(FuelOrder)
        .filter(FuelOrder.station_id == station_id, FuelOrder.status == "placed")
        .count()
    )
    active_count = (
        db.query(FuelOrder)
        .filter(
            FuelOrder.station_id == station_id,
            FuelOrder.status.in_(["accepted", "ready", "out_for_delivery"]),
        )
        .count()
    )

    alert_rows = (
        db.query(Alert, FuelGrade.name)
        .join(FuelGrade, FuelGrade.grade_id == Alert.grade_id)
        .filter(Alert.station_id == station_id)
        .order_by(Alert.created_at.desc())
        .limit(20)
        .all()
    )
    alerts = [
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

    forecasts = []
    for grade_status in station_out.grades:
        grade_obj = get_grade_by_name(db, grade_status.grade)
        f_resp, s_resp = generate_forecast_and_stockout(
            db,
            station=station,
            grade=grade_obj,
            available_litres=grade_status.available_now_litres,
            hours=24,
            persist_prediction=False,
            check_alert=False,
        )
        forecasts.append(
            {
                "grade": grade_status.grade,
                "label": s_resp.label,
                "is_fallback": s_resp.is_fallback,
                "estimated_hours_remaining": s_resp.estimated_hours_remaining,
                "estimated_stockout_at": s_resp.estimated_stockout_at,
                "next_24h_total_litres": round(
                    sum(h.predicted_litres for h in f_resp.hourly_forecasts), 2
                ),
                "last_updated_at": s_resp.last_updated_at,
            }
        )

    return StationDashboardOut(
        station=station_out,
        inventories=station_out.grades,
        recent_sales=recent_sales,
        incoming_orders_count=incoming_count,
        active_orders_count=active_count,
        alerts=alerts,
        forecasts=forecasts,
    )


def acknowledge_station_alert(
    db: Session,
    *,
    manager_id: int,
    station_id: int,
    alert_id: int,
) -> AlertOut:
    _get_manager_station(db, manager_id, station_id, require_verified=False)
    row = (
        db.query(Alert, FuelGrade.name)
        .join(FuelGrade, FuelGrade.grade_id == Alert.grade_id)
        .filter(Alert.alert_id == alert_id, Alert.station_id == station_id)
        .first()
    )
    if not row:
        raise NotFoundError("Alert not found for this station.")
    alert, g_name = row
    alert.acknowledged = True
    db.commit()
    db.refresh(alert)
    return AlertOut(
        alert_id=alert.alert_id,
        station_id=alert.station_id,
        grade_id=alert.grade_id,
        grade=g_name,
        type=alert.type,
        message=alert.message,
        predicted_hours_remaining=alert.predicted_hours_remaining,
        created_at=alert.created_at,
        acknowledged=alert.acknowledged,
    )


def rate_station(
    db: Session,
    *,
    user: User,
    station_id: int,
    payload: RatingCreateRequest,
) -> RatingOut:
    """Rate a verified station 1-5 (FR-C4)."""
    station = db.query(Station).filter(Station.station_id == station_id).first()
    if not station or station.verification_status != "verified":
        raise NotFoundError("Verified station not found.")

    rating = Rating(
        user_id=user.user_id,
        station_id=station_id,
        partner_id=None,
        order_id=None,
        rating_type="station",
        score=payload.score,
        comment=payload.comment.strip() if payload.comment else None,
        created_at=utc_now(),
    )
    db.add(rating)
    db.commit()
    db.refresh(rating)
    return RatingOut(
        rating_id=rating.rating_id,
        user_id=rating.user_id,
        user_name=user.name,
        station_id=rating.station_id,
        score=rating.score,
        comment=rating.comment,
        created_at=rating.created_at,
    )


def list_station_ratings(db: Session, station_id: int) -> list[RatingOut]:
    station = db.query(Station).filter(Station.station_id == station_id).first()
    if not station or station.verification_status != "verified":
        raise NotFoundError("Verified station not found.")
    rows = (
        db.query(Rating, User.name)
        .join(User, User.user_id == Rating.user_id)
        .filter(
            Rating.station_id == station_id,
            Rating.rating_type == "station",
        )
        .order_by(Rating.created_at.desc())
        .all()
    )
    return [
        RatingOut(
            rating_id=r.rating_id,
            user_id=r.user_id,
            user_name=u_name,
            station_id=r.station_id,
            score=r.score,
            comment=r.comment,
            created_at=r.created_at,
        )
        for r, u_name in rows
    ]


# Customer vehicle & fill-up log services (FR-C5)
def create_vehicle(db: Session, user_id: int, payload: VehicleCreateRequest) -> Vehicle:
    vehicle = Vehicle(
        owner_id=user_id,
        type=payload.type,
        plate_no=payload.plate_no.strip(),
        tank_capacity_l=payload.tank_capacity_l,
    )
    db.add(vehicle)
    db.commit()
    db.refresh(vehicle)
    return vehicle


def list_vehicles(db: Session, user_id: int) -> list[Vehicle]:
    return (
        db.query(Vehicle)
        .filter(Vehicle.owner_id == user_id)
        .order_by(Vehicle.vehicle_id.asc())
        .all()
    )


def create_fillup_log(db: Session, user_id: int, payload: FillupCreateRequest) -> FillupOut:
    vehicle = db.query(Vehicle).filter(Vehicle.vehicle_id == payload.vehicle_id).first()
    if not vehicle:
        raise NotFoundError("Vehicle not found.")
    if vehicle.owner_id != user_id:
        raise ForbiddenError("You can only log fill-ups for your own vehicles.")

    if payload.station_id is not None:
        st = db.query(Station).filter(Station.station_id == payload.station_id).first()
        if not st or st.verification_status != "verified":
            raise NotFoundError("Verified station not found.")

    grade = get_grade_by_name(db, payload.grade)
    log = FillupLog(
        vehicle_id=vehicle.vehicle_id,
        station_id=payload.station_id,
        grade_id=grade.grade_id,
        litres=payload.litres,
        odometer_km=payload.odometer_km,
        filled_at=payload.filled_at or utc_now(),
    )
    db.add(log)
    db.commit()
    db.refresh(log)
    return FillupOut(
        fillup_id=log.fillup_id,
        vehicle_id=log.vehicle_id,
        station_id=log.station_id,
        grade_id=log.grade_id,
        grade=grade.name,
        litres=log.litres,
        odometer_km=log.odometer_km,
        filled_at=log.filled_at,
    )


def list_fillup_logs(
    db: Session,
    user_id: int,
    vehicle_id: Optional[int] = None,
) -> list[FillupOut]:
    query = (
        db.query(FillupLog, FuelGrade.name)
        .join(Vehicle, Vehicle.vehicle_id == FillupLog.vehicle_id)
        .join(FuelGrade, FuelGrade.grade_id == FillupLog.grade_id)
        .filter(Vehicle.owner_id == user_id)
    )
    if vehicle_id is not None:
        query = query.filter(FillupLog.vehicle_id == vehicle_id)
    rows = query.order_by(FillupLog.filled_at.desc()).all()
    return [
        FillupOut(
            fillup_id=f.fillup_id,
            vehicle_id=f.vehicle_id,
            station_id=f.station_id,
            grade_id=f.grade_id,
            grade=g_name,
            litres=f.litres,
            odometer_km=f.odometer_km,
            filled_at=f.filled_at,
        )
        for f, g_name in rows
    ]
