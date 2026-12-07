from datetime import datetime, timedelta
from typing import Any, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.ai.fallback import (
    FALLBACK_MODEL_VERSION,
    compute_recent_hourly_average,
    fallback_forecast,
    fallback_recommend,
    fallback_refuel,
    fallback_stockout,
    haversine_km,
)
from app.ai.interface import get_ai_provider
from app.core.config import get_settings
from app.core.exceptions import ForbiddenError, NotFoundError
from app.db.session import utc_now
from app.models.ai_system import Alert, AppSetting, Prediction, Rating
from app.models.station import FuelGrade, Inventory, SalesRecord, Station
from app.models.user import FillupLog, Vehicle
from app.schemas.ai import (
    DemandForecastResponse,
    HourlyForecastItem,
    RefuelEstimateResponse,
    StationRecommendationItem,
    StationRecommendationsResponse,
    StockoutEstimateResponse,
)
from app.services.notification_service import create_notification


def get_setting_float(db: Session, key: str, default: float) -> float:
    setting = db.query(AppSetting).filter(AppSetting.setting_key == key).first()
    if not setting:
        return default
    try:
        return float(setting.setting_value)
    except ValueError:
        return default


def get_grade_by_name(db: Session, grade_name: str) -> FuelGrade:
    grade = db.query(FuelGrade).filter(FuelGrade.name == grade_name.lower()).first()
    if not grade:
        raise NotFoundError(f"Fuel grade '{grade_name}' not found.")
    return grade


def _sales_history_for_station_grade(
    db: Session,
    station_id: int,
    grade_id: int,
) -> tuple[list[dict[str, Any]], int]:
    """Return sales history dicts and effective history span in days."""
    records = (
        db.query(SalesRecord)
        .filter(
            SalesRecord.station_id == station_id,
            SalesRecord.grade_id == grade_id,
        )
        .order_by(SalesRecord.period_start.asc())
        .all()
    )
    if not records:
        return [], 0

    history = [
        {
            "litres_sold": r.litres_sold,
            "period_start": r.period_start,
            "period_end": r.period_end,
            "is_synthetic": r.is_synthetic,
        }
        for r in records
    ]
    unique_days = {r.period_start.date() for r in records}
    span_days = (records[-1].period_end.date() - records[0].period_start.date()).days + 1
    effective_days = max(len(unique_days), span_days) if len(unique_days) >= 14 else len(unique_days)
    return history, effective_days


def generate_forecast_and_stockout(
    db: Session,
    *,
    station: Station,
    grade: FuelGrade,
    available_litres: float,
    hours: int = 24,
    persist_prediction: bool = True,
    check_alert: bool = True,
) -> tuple[DemandForecastResponse, StockoutEstimateResponse]:
    """Run demand forecast + stockout estimate using external AI module or fallback (AIR1, AIR2, AIR7)."""
    settings = get_settings()
    now = utc_now()
    history, history_days = _sales_history_for_station_grade(
        db, station.station_id, grade.grade_id
    )

    provider = get_ai_provider()
    use_external = provider is not None and history_days >= settings.AI_MIN_HISTORY_DAYS

    hourly_items: list[dict[str, Any]] = []
    is_fallback = True
    model_version = FALLBACK_MODEL_VERSION
    label = "Basic estimate"

    if use_external and provider is not None:
        try:
            hourly_items = provider.forecast(
                station_id=station.station_id,
                grade=grade.name,
                sales_history=history,
                start_time=now,
                hours=hours,
            )
            if hourly_items:
                is_fallback = False
                label = "Prediction"
                model_version = getattr(provider, "model_version", "external-ai-v1")
        except Exception:
            hourly_items = []

    if not hourly_items:
        is_fallback = True
        label = "Basic estimate"
        model_version = FALLBACK_MODEL_VERSION
        hourly_items = fallback_forecast(
            grade=grade.name,
            sales_history=history,
            start_time=now,
            hours=hours,
        )

    if persist_prediction:
        for item in hourly_items:
            db.add(
                Prediction(
                    station_id=station.station_id,
                    grade_id=grade.grade_id,
                    window_start=item["window_start"],
                    window_end=item["window_end"],
                    predicted_litres=float(item["predicted_litres"]),
                    lower=float(item["lower"]),
                    upper=float(item["upper"]),
                    model_version=model_version,
                    label=label,
                    generated_at=now,
                )
            )

    stockout_dict: Optional[dict[str, Any]] = None
    if not is_fallback and provider is not None:
        try:
            stockout_dict = provider.stockout(
                station_id=station.station_id,
                grade=grade.name,
                available_litres=available_litres,
                hourly_forecasts=hourly_items,
                start_time=now,
            )
        except Exception:
            stockout_dict = None

    if not stockout_dict:
        stockout_dict = fallback_stockout(
            available_litres=available_litres,
            hourly_forecasts=hourly_items,
            start_time=now,
        )

    threshold_hours = get_setting_float(db, "alert_threshold_hours", 12.0)
    est_hours = stockout_dict.get("estimated_hours_remaining")
    alert_triggered = False

    if check_alert and est_hours is not None and est_hours < threshold_hours:
        alert_triggered = True
        msg = (
            f"{label}: {station.name} ({grade.name}) estimated to run out in "
            f"{round(est_hours, 1)}h (below {round(threshold_hours, 1)}h threshold). "
            f"Available stock: {round(available_litres, 1)} L."
        )
        existing_alert = (
            db.query(Alert)
            .filter(
                Alert.station_id == station.station_id,
                Alert.grade_id == grade.grade_id,
                Alert.acknowledged.is_(False),
            )
            .order_by(Alert.created_at.desc())
            .first()
        )
        if existing_alert:
            existing_alert.message = msg
            existing_alert.predicted_hours_remaining = float(est_hours)
            existing_alert.created_at = now
        else:
            db.add(
                Alert(
                    station_id=station.station_id,
                    grade_id=grade.grade_id,
                    type="stock_out_warning",
                    message=msg,
                    predicted_hours_remaining=float(est_hours),
                    created_at=now,
                    acknowledged=False,
                )
            )
            create_notification(
                db,
                user_id=station.manager_id,
                notif_type="stock_out_alert",
                message=msg,
            )

    if persist_prediction or alert_triggered:
        db.commit()

    forecast_resp = DemandForecastResponse(
        station_id=station.station_id,
        station_name=station.name,
        grade_id=grade.grade_id,
        grade=grade.name,
        label=label,  # type: ignore[arg-type]
        is_fallback=is_fallback,
        model_version=model_version,
        history_days=history_days,
        generated_at=now,
        hourly_forecasts=[
            HourlyForecastItem(
                window_start=i["window_start"],
                window_end=i["window_end"],
                predicted_litres=float(i["predicted_litres"]),
                lower=float(i["lower"]),
                upper=float(i["upper"]),
            )
            for i in hourly_items
        ],
    )
    stockout_resp = StockoutEstimateResponse(
        station_id=station.station_id,
        station_name=station.name,
        grade_id=grade.grade_id,
        grade=grade.name,
        available_litres=round(available_litres, 2),
        estimated_hours_remaining=est_hours,
        lower_hours=stockout_dict.get("lower_hours"),
        upper_hours=stockout_dict.get("upper_hours"),
        estimated_stockout_at=stockout_dict.get("estimated_stockout_at"),
        alert_triggered=alert_triggered,
        alert_threshold_hours=threshold_hours,
        label=label,  # type: ignore[arg-type]
        is_fallback=is_fallback,
        model_version=model_version,
        last_updated_at=now,
    )
    return forecast_resp, stockout_resp


def get_forecast_for_station(
    db: Session,
    *,
    station_id: int,
    grade_name: str,
    hours: int = 24,
) -> DemandForecastResponse:
    station = db.query(Station).filter(Station.station_id == station_id).first()
    if not station:
        raise NotFoundError("Station not found.")
    grade = get_grade_by_name(db, grade_name)
    inv = (
        db.query(Inventory)
        .filter(
            Inventory.station_id == station_id,
            Inventory.grade_id == grade.grade_id,
        )
        .first()
    )
    avail = max(0.0, inv.current_litres - inv.reserved_litres) if inv else 0.0
    forecast_resp, _ = generate_forecast_and_stockout(
        db,
        station=station,
        grade=grade,
        available_litres=avail,
        hours=hours,
        persist_prediction=True,
        check_alert=False,
    )
    return forecast_resp


def get_stockout_for_station(
    db: Session,
    *,
    station_id: int,
    grade_name: str,
) -> StockoutEstimateResponse:
    station = db.query(Station).filter(Station.station_id == station_id).first()
    if not station:
        raise NotFoundError("Station not found.")
    grade = get_grade_by_name(db, grade_name)
    inv = (
        db.query(Inventory)
        .filter(
            Inventory.station_id == station_id,
            Inventory.grade_id == grade.grade_id,
        )
        .first()
    )
    avail = max(0.0, inv.current_litres - inv.reserved_litres) if inv else 0.0
    _, stockout_resp = generate_forecast_and_stockout(
        db,
        station=station,
        grade=grade,
        available_litres=avail,
        hours=24,
        persist_prediction=False,
        check_alert=False,
    )
    return stockout_resp


def recommend_stations_for_customer(
    db: Session,
    *,
    customer_lat: float,
    customer_lng: float,
    grade_name: str,
    max_distance_km: Optional[float] = None,
) -> StationRecommendationsResponse:
    """Rank verified stations for a customer using AI module or rule-based fallback (AIR3)."""
    now = utc_now()
    grade = get_grade_by_name(db, grade_name)
    stale_hours = get_setting_float(db, "stale_data_hours", 6.0)
    low_pct = get_setting_float(db, "low_stock_percentage", 20.0)

    # Only verified stations are visible to customers (FR-A3)
    stations = (
        db.query(Station)
        .filter(Station.verification_status == "verified")
        .all()
    )

    candidates: list[dict[str, Any]] = []
    for st in stations:
        dist_km = haversine_km(customer_lat, customer_lng, st.latitude, st.longitude)
        if max_distance_km is not None and dist_km > max_distance_km:
            continue

        inv = (
            db.query(Inventory)
            .filter(
                Inventory.station_id == st.station_id,
                Inventory.grade_id == grade.grade_id,
            )
            .first()
        )
        if inv:
            avail = max(0.0, inv.current_litres - inv.reserved_litres)
            cap = inv.capacity_litres
            is_stale = (now - inv.updated_at) > timedelta(hours=stale_hours)
            last_upd = inv.updated_at
            if avail <= 0:
                status_str = "Out"
            elif (avail / cap) * 100.0 <= low_pct:
                status_str = "Low"
            else:
                status_str = "Available"
        else:
            avail = 0.0
            cap = 10000.0
            is_stale = True
            last_upd = None
            status_str = "Unknown"

        avg_rating_val = (
            db.query(func.avg(Rating.score))
            .filter(Rating.station_id == st.station_id)
            .scalar()
        )
        history, _ = _sales_history_for_station_grade(db, st.station_id, grade.grade_id)
        predicted_demand = compute_recent_hourly_average(history, grade.name)

        candidates.append(
            {
                "station_id": st.station_id,
                "name": st.name,
                "address": st.address,
                "latitude": st.latitude,
                "longitude": st.longitude,
                "distance_km": round(dist_km, 2),
                "available_litres": round(avail, 2),
                "capacity_litres": cap,
                "status": status_str,
                "is_stale": is_stale,
                "average_rating": round(float(avg_rating_val), 2) if avg_rating_val is not None else None,
                "predicted_hourly_demand": predicted_demand,
                "last_updated_at": last_upd,
            }
        )

    provider = get_ai_provider()
    is_fallback = True
    label = "Basic estimate"
    ranked: Optional[list[dict[str, Any]]] = None

    if provider is not None and candidates:
        try:
            ranked = provider.recommend(
                customer_lat=customer_lat,
                customer_lng=customer_lng,
                grade=grade.name,
                candidates=candidates,
            )
            if ranked:
                is_fallback = False
                label = "Prediction"
        except Exception:
            ranked = None

    if ranked is None:
        is_fallback = True
        label = "Basic estimate"
        ranked = fallback_recommend(
            customer_lat=customer_lat,
            customer_lng=customer_lng,
            candidates=candidates,
        )

    items = []
    cand_by_id = {c["station_id"]: c for c in candidates}
    for r in ranked:
        base = cand_by_id.get(r["station_id"], r)
        items.append(
            StationRecommendationItem(
                station_id=r["station_id"],
                name=base["name"],
                address=base["address"],
                latitude=base["latitude"],
                longitude=base["longitude"],
                distance_km=round(float(r.get("distance_km", base["distance_km"])), 2),
                grade=grade.name,
                available_litres=round(float(base["available_litres"]), 2),
                status=base["status"],
                is_stale=bool(base["is_stale"]),
                average_rating=base.get("average_rating"),
                predicted_hourly_demand=round(
                    float(r.get("predicted_hourly_demand", base["predicted_hourly_demand"])), 2
                ),
                score=round(float(r["score"]), 2),
                reasons=list(r.get("reasons", [])),
                label=label,  # type: ignore[arg-type]
                last_updated_at=base.get("last_updated_at"),
            )
        )

    return StationRecommendationsResponse(
        grade=grade.name,
        customer_latitude=customer_lat,
        customer_longitude=customer_lng,
        label=label,  # type: ignore[arg-type]
        is_fallback=is_fallback,
        generated_at=now,
        recommendations=items,
    )


def estimate_vehicle_refuel(
    db: Session,
    *,
    user_id: int,
    vehicle_id: int,
    allow_any_owner: bool = False,
) -> RefuelEstimateResponse:
    """Estimate when a customer's vehicle may need fuel again (>=3 fillups required, AIR4)."""
    now = utc_now()
    vehicle = db.query(Vehicle).filter(Vehicle.vehicle_id == vehicle_id).first()
    if not vehicle:
        raise NotFoundError("Vehicle not found.")
    if not allow_any_owner and vehicle.owner_id != user_id:
        raise ForbiddenError("You can only view refuel reminders for your own vehicles.")

    logs = (
        db.query(FillupLog)
        .filter(FillupLog.vehicle_id == vehicle_id)
        .order_by(FillupLog.filled_at.asc())
        .all()
    )
    count = len(logs)
    if count < 3:
        return RefuelEstimateResponse(
            vehicle_id=vehicle.vehicle_id,
            plate_no=vehicle.plate_no,
            vehicle_type=vehicle.type,
            eligible=False,
            fillups_count=count,
            label="Basic estimate",
            is_fallback=True,
            message=f"At least 3 logged fill-ups are required for a refuel estimate (currently {count}).",
            last_updated_at=now,
        )

    fillup_dicts = [
        {
            "litres": f.litres,
            "odometer_km": f.odometer_km,
            "filled_at": f.filled_at,
        }
        for f in logs
    ]

    provider = get_ai_provider()
    is_fallback = True
    label = "Basic estimate"
    result: Optional[dict[str, Any]] = None

    if provider is not None:
        try:
            result = provider.refuel(
                vehicle_id=vehicle.vehicle_id,
                tank_capacity_l=vehicle.tank_capacity_l,
                fillups=fillup_dicts,
                now=now,
            )
            if result:
                is_fallback = False
                label = "Prediction"
        except Exception:
            result = None

    if not result:
        is_fallback = True
        label = "Basic estimate"
        result = fallback_refuel(fillups=fillup_dicts, now=now)

    return RefuelEstimateResponse(
        vehicle_id=vehicle.vehicle_id,
        plate_no=vehicle.plate_no,
        vehicle_type=vehicle.type,
        eligible=True,
        fillups_count=count,
        average_interval_days=result.get("average_interval_days"),
        estimated_days_remaining=result.get("estimated_days_remaining"),
        estimated_next_refuel_at=result.get("estimated_next_refuel_at"),
        label=label,  # type: ignore[arg-type]
        is_fallback=is_fallback,
        message=f"{label}: Based on {count} logged fill-ups.",
        last_updated_at=now,
    )
