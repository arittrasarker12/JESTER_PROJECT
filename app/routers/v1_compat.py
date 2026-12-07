from datetime import timedelta
from typing import Any, Optional

from fastapi import APIRouter, Body, Depends, Query, Request, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError, ValidationError
from app.core.security import get_current_user, require_roles
from app.db.session import get_db, utc_now
from app.models.order import FuelOrder
from app.models.station import FuelGrade, Inventory, SalesRecord, Station
from app.models.user import DeliveryPartner, FillupLog, User, Vehicle
from app.schemas.admin import (
    FuelPriceUpdateRequest,
    VerificationDecisionRequest,
)
from app.schemas.auth import (
    DeliveryPartnerRegistrationInfo,
    StationRegistrationInfo,
    UserLoginRequest,
    UserRegisterRequest,
)
from app.schemas.customer import FillupCreateRequest, VehicleCreateRequest
from app.schemas.order import (
    DeliveryStatusUpdateRequest,
    OrderCancelRequest,
    OrderCreateRequest,
    OrderRejectRequest,
)
from app.schemas.station import (
    InventoryBatchUpdateRequest,
    InventoryUpdateItem,
    RatingCreateRequest,
    SalesRecordCreateRequest,
)
from app.services import (
    admin_service,
    ai_service,
    auth_service,
    order_service,
    station_service,
)

router = APIRouter(prefix="/api/v1", tags=["Frontend v1 Compatibility"])

_GRADE_TO_CANONICAL = {
    "petrol": "petrol",
    "petrol 92": "petrol",
    "octane": "octane",
    "octane 95": "octane",
    "diesel": "diesel",
}

_CANONICAL_TO_DISPLAY = {
    "petrol": "Petrol 92",
    "octane": "Octane 95",
    "diesel": "Diesel",
}

_STATUS_TO_DISPLAY = {
    "placed": "Pending",
    "accepted": "Accepted",
    "ready": "Ready for Pickup",
    "out_for_delivery": "In Transit",
    "delivered": "Delivered",
    "rejected": "Rejected",
    "cancelled": "Cancelled",
    "failed": "Failed",
}


def _norm_grade(raw: str) -> str:
    key = raw.strip().lower()
    if key not in _GRADE_TO_CANONICAL:
        raise ValidationError(
            f"Unsupported fuel grade '{raw}'. Supported grades: Petrol 92, Octane 95, Diesel."
        )
    return _GRADE_TO_CANONICAL[key]


def _disp_grade(canonical: str) -> str:
    return _CANONICAL_TO_DISPLAY.get(canonical, canonical.title())


def _disp_role(canonical: str) -> str:
    return "station_manager" if canonical == "manager" else canonical


def _user_v1(user: User) -> dict[str, Any]:
    return {
        "id": user.user_id,
        "user_id": user.user_id,
        "full_name": user.name,
        "name": user.name,
        "email": user.email,
        "phone": user.phone,
        "role": _disp_role(user.role),
        "status": user.status,
    }


def _client_ip(request: Request) -> Optional[str]:
    fwd = request.headers.get("x-forwarded-for")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else None


def _norm_vehicle_type(raw: str) -> str:
    val = raw.strip().lower()
    if val in ("bike", "motorcycle"):
        return val
    if val in ("car", "van", "pickup truck"):
        return "car"
    return "motorcycle"


def _order_v1(order_out) -> dict[str, Any]:
    d = order_out.model_dump()
    return {
        "id": d["order_id"],
        "order_id": d["order_id"],
        "customer_id": d["customer_id"],
        "customer_name": d.get("customer_name") or "Customer",
        "station_id": d["station_id"],
        "station_name": d["station_name"],
        "station_address": d["station_address"],
        "delivery_partner_id": d["partner_id"],
        "delivery_partner_name": d["delivery_partner"]["name"] if d.get("delivery_partner") else None,
        "delivery_partner": d.get("delivery_partner"),
        "fuel_grade": _disp_grade(d["grade"]),
        "quantity_liters": d["litres"],
        "litres": d["litres"],
        "price_per_liter": d["price_per_litre"],
        "delivery_fee": d["delivery_fee"],
        "total_amount": d["total_amount"],
        "payment_method": d["payment_method"],
        "delivery_address": d.get("delivery_address") or d.get("drop_off_area"),
        "status": _STATUS_TO_DISPLAY.get(d["status"], d["status_label"]),
        "raw_status": d["status"],
        "reason": d["reason"],
        "can_rate_delivery_partner": d["can_rate_delivery_partner"],
        "delivery_rating": d["delivery_rating"],
        "created_at": d["placed_at"],
    }


def _station_v1(st_out) -> dict[str, Any]:
    d = st_out.model_dump()
    fuels = []
    latest_ts = None
    for g in d["grades"]:
        if g["last_updated_at"] and (latest_ts is None or g["last_updated_at"] > latest_ts):
            latest_ts = g["last_updated_at"]
        fuels.append(
            {
                "fuel_grade": _disp_grade(g["grade"]),
                "grade": g["grade"],
                "status": g["status"],
                "quantity_liters": g["available_now_litres"],
                "opening_stock_liters": g["opening_stock_litres"],
                "reserved_liters": g["reserved_litres"],
                "official_price": g["official_price_per_litre"],
                "is_stale": g["is_stale"],
                "updated_at": g["last_updated_at"],
            }
        )
    return {
        "id": d["station_id"],
        "station_id": d["station_id"],
        "name": d["name"],
        "address": d["address"],
        "latitude": d["latitude"],
        "longitude": d["longitude"],
        "license_number": d["license_no"],
        "offers_delivery": d["offers_delivery"],
        "verification_status": d["verification_status"].title(),
        "average_rating": d["average_rating"],
        "rating_count": d["rating_count"],
        "distance_km": d["distance_km"],
        "last_updated_at": latest_ts,
        "fuels": fuels,
    }


# --- Auth ---


@router.post("/auth/register", status_code=status.HTTP_201_CREATED)
def v1_register(payload: dict[str, Any] = Body(...), db: Session = Depends(get_db)):
    role_raw = str(payload.get("role", "customer")).strip().lower()
    canonical_role = "manager" if role_raw == "station_manager" else role_raw
    if canonical_role not in ("customer", "manager", "delivery_partner"):
        raise ValidationError("Invalid registration role.")

    name = str(payload.get("full_name") or payload.get("name") or "").strip()
    email = str(payload.get("email") or "").strip()
    phone = str(payload.get("phone") or "").strip()
    password = str(payload.get("password") or "")

    station_info = None
    if canonical_role == "manager" and payload.get("station"):
        st = payload["station"]
        station_info = StationRegistrationInfo(
            name=st["name"],
            address=st["address"],
            latitude=float(st["latitude"]),
            longitude=float(st["longitude"]),
            license_no=st.get("license_no") or st.get("license_number") or "",
            offers_delivery=st.get("offers_delivery", True),
        )

    dp_info = None
    if canonical_role == "delivery_partner" and payload.get("delivery_partner"):
        dp = payload["delivery_partner"]
        dp_info = DeliveryPartnerRegistrationInfo(
            vehicle_type=_norm_vehicle_type(dp.get("vehicle_type", "motorcycle")),  # type: ignore[arg-type]
            plate_no=dp.get("plate_no") or dp.get("vehicle_number") or "",
            licence_no=dp.get("licence_no") or dp.get("driving_license") or "",
        )

    req = UserRegisterRequest(
        name=name,
        email=email,
        phone=phone,
        password=password,
        role=canonical_role,  # type: ignore[arg-type]
        station=station_info,
        delivery_partner=dp_info,
    )
    tok = auth_service.register_user(db, req)
    u_dict = tok.user.model_dump()
    u_dict["id"] = u_dict["user_id"]
    u_dict["full_name"] = u_dict["name"]
    u_dict["role"] = _disp_role(u_dict["role"])
    return {
        "access_token": tok.access_token,
        "token_type": tok.token_type,
        "expires_in_minutes": tok.expires_in_minutes,
        "user": u_dict,
        "delivery_partner": tok.delivery_partner.model_dump() if tok.delivery_partner else None,
    }


@router.post("/auth/login")
def v1_login(
    payload: UserLoginRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    tok = auth_service.login_user(
        db,
        payload,
        ip_address=_client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )
    u_dict = tok.user.model_dump()
    u_dict["id"] = u_dict["user_id"]
    u_dict["full_name"] = u_dict["name"]
    u_dict["role"] = _disp_role(u_dict["role"])
    return {
        "access_token": tok.access_token,
        "token_type": tok.token_type,
        "expires_in_minutes": tok.expires_in_minutes,
        "user": u_dict,
        "delivery_partner": tok.delivery_partner.model_dump() if tok.delivery_partner else None,
    }


@router.get("/auth/me")
def v1_me(current_user: User = Depends(get_current_user)):
    return _user_v1(current_user)


# --- Customer ---


@router.get("/customer/dashboard")
def v1_customer_dashboard(
    current_user: User = Depends(require_roles("customer")),
    db: Session = Depends(get_db),
):
    verified_count = db.query(Station).filter(Station.verification_status == "verified").count()
    active_orders = (
        db.query(FuelOrder)
        .filter(
            FuelOrder.customer_id == current_user.user_id,
            FuelOrder.status.in_(["placed", "accepted", "ready", "out_for_delivery"]),
        )
        .count()
    )
    vehicles_count = db.query(Vehicle).filter(Vehicle.owner_id == current_user.user_id).count()
    return {
        "verified_stations_count": verified_count,
        "active_orders_count": active_orders,
        "vehicles_count": vehicles_count,
    }


@router.get("/stations")
def v1_stations(
    fuel_grade: Optional[str] = Query(None),
    grade: Optional[str] = Query(None),
    max_distance_km: Optional[float] = Query(None, gt=0.0),
    lat: Optional[float] = Query(None),
    lng: Optional[float] = Query(None),
    _current_user: User = Depends(require_roles("customer", "admin")),
    db: Session = Depends(get_db),
):
    raw_grade = fuel_grade or grade
    canon = _norm_grade(raw_grade) if raw_grade else None
    stations = station_service.list_verified_stations_for_customer(
        db, grade_filter=canon, max_distance_km=max_distance_km, lat=lat, lng=lng
    )
    return [_station_v1(s) for s in stations]


@router.get("/prices/official")
def v1_official_prices(
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    prices = admin_service.list_current_official_prices(db)
    return [
        {
            "fuel_grade": _disp_grade(p.grade),
            "grade": p.grade,
            "price_per_liter": p.price_per_litre,
            "updated_at": p.effective_from,
        }
        for p in prices
    ]


@router.get("/stock/summary")
def v1_stock_summary(
    _current_user: User = Depends(require_roles("customer", "admin")),
    db: Session = Depends(get_db),
):
    summary = station_service.get_system_stock_summary(db)
    verified_stations = db.query(Station).filter(Station.verification_status == "verified").all()
    verified_ids = [s.station_id for s in verified_stations]
    stale_hours = ai_service.get_setting_float(db, "stale_data_hours", 6.0)
    low_pct = ai_service.get_setting_float(db, "low_stock_percentage", 20.0)
    now = utc_now()

    by_grade = []
    for g_sum in summary.grades:
        avail_c = low_c = out_c = unknown_c = 0
        latest_upd = None
        for sid in verified_ids:
            inv = (
                db.query(Inventory)
                .filter(Inventory.station_id == sid, Inventory.grade_id == g_sum.grade_id)
                .first()
            )
            if not inv:
                unknown_c += 1
                continue
            if latest_upd is None or inv.updated_at > latest_upd:
                latest_upd = inv.updated_at
            avail = max(0.0, inv.current_litres - inv.reserved_litres)
            if avail <= 0:
                out_c += 1
            elif inv.capacity_litres > 0 and (avail / inv.capacity_litres) * 100.0 <= low_pct:
                low_c += 1
            else:
                avail_c += 1
        by_grade.append(
            {
                "fuel_grade": _disp_grade(g_sum.grade),
                "total_available_liters": g_sum.total_available_litres,
                "available_count": avail_c,
                "low_count": low_c,
                "out_count": out_c,
                "unknown_count": unknown_c,
                "last_updated_at": latest_upd,
            }
        )

    return {
        "updated_at": summary.generated_at,
        "total_stations": len(verified_ids),
        "stale_threshold_hours": stale_hours,
        "by_grade": by_grade,
    }


@router.get("/customer/recommendations")
def v1_recommendations(
    lat: float = Query(23.8103),
    lng: float = Query(90.4125),
    fuel_grade: str = Query("Petrol 92"),
    max_distance_km: Optional[float] = Query(None),
    _current_user: User = Depends(require_roles("customer")),
    db: Session = Depends(get_db),
):
    canon = _norm_grade(fuel_grade)
    resp = ai_service.recommend_stations_for_customer(
        db,
        customer_lat=lat,
        customer_lng=lng,
        grade_name=canon,
        max_distance_km=max_distance_km,
    )
    return [
        {
            "station_id": r.station_id,
            "station_name": r.name,
            "predicted_status": r.status,
            "reason": "; ".join(r.reasons),
            "rating": r.average_rating,
            "distance_km": r.distance_km,
            "label": r.label,
            "last_updated_at": r.last_updated_at,
        }
        for r in resp.recommendations
    ]


@router.get("/customer/vehicles")
def v1_get_vehicles(
    current_user: User = Depends(require_roles("customer")),
    db: Session = Depends(get_db),
):
    vehs = station_service.list_vehicles(db, current_user.user_id)
    return [
        {
            "id": v.vehicle_id,
            "name": v.plate_no,
            "type": v.type,
            "plate_number": v.plate_no,
            "tank_capacity_liters": v.tank_capacity_l,
        }
        for v in vehs
    ]


@router.post("/customer/vehicles", status_code=status.HTTP_201_CREATED)
def v1_create_vehicle(
    payload: dict[str, Any] = Body(...),
    current_user: User = Depends(require_roles("customer")),
    db: Session = Depends(get_db),
):
    v_type = str(payload.get("type") or "car").lower()
    if v_type not in ("car", "bike"):
        v_type = "car"
    plate = str(payload.get("plate_number") or payload.get("plate_no") or payload.get("name") or "").strip()
    tank = float(payload.get("tank_capacity_liters") or payload.get("tank_capacity_l") or 40.0)
    veh = station_service.create_vehicle(
        db,
        current_user.user_id,
        VehicleCreateRequest(type=v_type, plate_no=plate, tank_capacity_l=tank),  # type: ignore[arg-type]
    )
    return {
        "id": veh.vehicle_id,
        "name": veh.plate_no,
        "type": veh.type,
        "plate_number": veh.plate_no,
        "tank_capacity_liters": veh.tank_capacity_l,
    }


@router.get("/customer/fillups")
def v1_get_fillups(
    vehicle_id: Optional[int] = Query(None),
    current_user: User = Depends(require_roles("customer")),
    db: Session = Depends(get_db),
):
    logs = station_service.list_fillup_logs(db, current_user.user_id, vehicle_id=vehicle_id)
    return [
        {
            "id": f.fillup_id,
            "vehicle_id": f.vehicle_id,
            "station_id": f.station_id,
            "fuel_grade": _disp_grade(f.grade),
            "liters": f.litres,
            "odometer_km": f.odometer_km,
            "filled_at": f.filled_at,
        }
        for f in logs
    ]


@router.post("/customer/fillups", status_code=status.HTTP_201_CREATED)
def v1_create_fillup(
    payload: dict[str, Any] = Body(...),
    current_user: User = Depends(require_roles("customer")),
    db: Session = Depends(get_db),
):
    canon = _norm_grade(str(payload.get("fuel_grade") or payload.get("grade") or "Petrol 92"))
    res = station_service.create_fillup_log(
        db,
        current_user.user_id,
        FillupCreateRequest(
            vehicle_id=int(payload["vehicle_id"]),
            station_id=int(payload["station_id"]) if payload.get("station_id") else None,
            grade=canon,  # type: ignore[arg-type]
            litres=float(payload.get("liters") or payload.get("litres")),
            odometer_km=float(payload["odometer_km"]) if payload.get("odometer_km") is not None else None,
        ),
    )
    return {
        "id": res.fillup_id,
        "vehicle_id": res.vehicle_id,
        "fuel_grade": _disp_grade(res.grade),
        "liters": res.litres,
        "odometer_km": res.odometer_km,
        "filled_at": res.filled_at,
    }


@router.get("/customer/reminders")
def v1_reminders(
    current_user: User = Depends(require_roles("customer")),
    db: Session = Depends(get_db),
):
    vehicles = station_service.list_vehicles(db, current_user.user_id)
    out = []
    for v in vehicles:
        est = ai_service.estimate_vehicle_refuel(
            db, user_id=current_user.user_id, vehicle_id=v.vehicle_id
        )
        out.append(
            {
                "id": v.vehicle_id,
                "vehicle_name": v.plate_no,
                "fuel_grade": "Octane 95",
                "eligible": est.eligible,
                "predicted_days_left": est.estimated_days_remaining,
                "recommended_refuel_date": est.estimated_next_refuel_at,
                "label": est.label,
                "message": est.message,
            }
        )
    return out


@router.post("/stations/{station_id}/ratings", status_code=status.HTTP_201_CREATED)
def v1_rate_station(
    station_id: int,
    payload: dict[str, Any] = Body(...),
    current_user: User = Depends(require_roles("customer")),
    db: Session = Depends(get_db),
):
    score = int(payload.get("score") or payload.get("rating"))
    return station_service.rate_station(
        db,
        user=current_user,
        station_id=station_id,
        payload=RatingCreateRequest(score=score, comment=payload.get("comment")),
    )


@router.get("/stations/{station_id}/ratings")
def v1_station_ratings(
    station_id: int,
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return station_service.list_station_ratings(db, station_id)


@router.get("/customer/orders")
def v1_customer_orders(
    current_user: User = Depends(require_roles("customer")),
    db: Session = Depends(get_db),
):
    return [_order_v1(o) for o in order_service.list_customer_orders(db, current_user.user_id)]


@router.post("/customer/orders", status_code=status.HTTP_201_CREATED)
def v1_place_order(
    payload: dict[str, Any] = Body(...),
    current_user: User = Depends(require_roles("customer")),
    db: Session = Depends(get_db),
):
    canon = _norm_grade(str(payload.get("fuel_grade") or payload.get("grade") or "Petrol 92"))
    order = order_service.place_order(
        db,
        customer=current_user,
        payload=OrderCreateRequest(
            station_id=int(payload["station_id"]),
            grade=canon,  # type: ignore[arg-type]
            litres=float(payload.get("quantity_liters") or payload.get("litres")),
            delivery_address=str(payload.get("delivery_address") or ""),
            latitude=payload.get("latitude"),
            longitude=payload.get("longitude"),
        ),
    )
    return _order_v1(order)


@router.post("/customer/orders/{order_id}/cancel")
def v1_cancel_order(
    order_id: int,
    payload: Optional[OrderCancelRequest] = None,
    current_user: User = Depends(require_roles("customer")),
    db: Session = Depends(get_db),
):
    return _order_v1(
        order_service.cancel_customer_order(
            db, customer=current_user, order_id=order_id, payload=payload
        )
    )


# --- Station Manager ---


def _manager_primary_station(db: Session, manager_id: int) -> Station:
    st = (
        db.query(Station)
        .filter(Station.manager_id == manager_id)
        .order_by(Station.station_id.asc())
        .first()
    )
    if not st:
        raise NotFoundError("No station registered for this manager.")
    return st


@router.get("/station/dashboard")
def v1_station_dashboard(
    current_user: User = Depends(require_roles("manager")),
    db: Session = Depends(get_db),
):
    st = _manager_primary_station(db, current_user.user_id)
    dash = station_service.get_station_dashboard(
        db, manager_id=current_user.user_id, station_id=st.station_id
    )
    today = utc_now().date()
    prices = station_service.get_latest_prices_map(db)
    grade_id_map = {g.name: g.grade_id for g in db.query(FuelGrade).all()}
    today_sales_liters = sum(
        s.litres_sold for s in dash.recent_sales if s.period_end.date() == today
    )
    today_sales_amount = sum(
        s.litres_sold * prices.get(grade_id_map.get(s.grade, 0), 0.0)
        for s in dash.recent_sales
        if s.period_end.date() == today
    )
    return {
        "station_id": dash.station.station_id,
        "station_name": dash.station.name,
        "address": dash.station.address,
        "verification_status": dash.station.verification_status.title(),
        "today_sales_amount": round(today_sales_amount, 2),
        "today_sales_liters": round(today_sales_liters, 2),
        "pending_orders_count": dash.incoming_orders_count,
    }


@router.get("/station/inventory")
def v1_station_inventory(
    current_user: User = Depends(require_roles("manager")),
    db: Session = Depends(get_db),
):
    st = _manager_primary_station(db, current_user.user_id)
    st_out = station_service.build_station_out(db, st)
    return [
        {
            "fuel_grade": _disp_grade(g.grade),
            "quantity_liters": g.current_litres,
            "available_now_liters": g.available_now_litres,
            "reserved_liters": g.reserved_litres,
            "status": g.status,
            "updated_at": g.last_updated_at,
        }
        for g in st_out.grades
    ]


@router.put("/station/inventory/{grade}")
def v1_update_station_inventory(
    grade: str,
    payload: dict[str, Any] = Body(...),
    current_user: User = Depends(require_roles("manager")),
    db: Session = Depends(get_db),
):
    st = _manager_primary_station(db, current_user.user_id)
    canon = _norm_grade(grade)
    qty = float(payload.get("quantity_liters") if payload.get("quantity_liters") is not None else payload.get("current_litres", 0))
    res = station_service.update_station_inventory(
        db,
        manager=current_user,
        station_id=st.station_id,
        payload=InventoryBatchUpdateRequest(
            items=[InventoryUpdateItem(grade=canon, current_litres=qty)]  # type: ignore[arg-type]
        ),
    )
    return _station_v1(res)


@router.get("/station/sales")
def v1_station_sales(
    current_user: User = Depends(require_roles("manager")),
    db: Session = Depends(get_db),
):
    st = _manager_primary_station(db, current_user.user_id)
    sales = station_service.list_station_sales(
        db, manager_id=current_user.user_id, station_id=st.station_id
    )
    return [
        {
            "id": s.sale_id,
            "fuel_grade": _disp_grade(s.grade),
            "liters_sold": s.litres_sold,
            "period_start": s.period_start,
            "period_end": s.period_end,
            "order_id": s.order_id,
        }
        for s in sales
    ]


@router.post("/station/sales", status_code=status.HTTP_201_CREATED)
def v1_record_sale(
    payload: dict[str, Any] = Body(...),
    current_user: User = Depends(require_roles("manager")),
    db: Session = Depends(get_db),
):
    st = _manager_primary_station(db, current_user.user_id)
    canon = _norm_grade(str(payload.get("fuel_grade") or payload.get("grade") or "Petrol 92"))
    now = utc_now()
    rec = station_service.record_station_sale(
        db,
        manager=current_user,
        station_id=st.station_id,
        payload=SalesRecordCreateRequest(
            grade=canon,  # type: ignore[arg-type]
            litres_sold=float(payload.get("liters_sold") or payload.get("litres")),
            period_start=payload.get("period_start") or (now - timedelta(hours=1)),
            period_end=payload.get("period_end") or now,
        ),
    )
    return {"id": rec.sale_id, "fuel_grade": _disp_grade(rec.grade), "liters_sold": rec.litres_sold}


@router.get("/station/orders")
def v1_station_orders(
    current_user: User = Depends(require_roles("manager")),
    db: Session = Depends(get_db),
):
    st = _manager_primary_station(db, current_user.user_id)
    orders = order_service.list_station_orders(
        db, manager_id=current_user.user_id, station_id=st.station_id
    )
    return [_order_v1(o) for o in orders]


@router.post("/station/orders/{order_id}/accept")
def v1_accept_order(
    order_id: int,
    current_user: User = Depends(require_roles("manager")),
    db: Session = Depends(get_db),
):
    st = _manager_primary_station(db, current_user.user_id)
    return _order_v1(
        order_service.accept_station_order(
            db, manager=current_user, station_id=st.station_id, order_id=order_id
        )
    )


@router.post("/station/orders/{order_id}/reject")
def v1_reject_order(
    order_id: int,
    payload: OrderRejectRequest,
    current_user: User = Depends(require_roles("manager")),
    db: Session = Depends(get_db),
):
    st = _manager_primary_station(db, current_user.user_id)
    return _order_v1(
        order_service.reject_station_order(
            db,
            manager=current_user,
            station_id=st.station_id,
            order_id=order_id,
            payload=payload,
        )
    )


@router.post("/station/orders/{order_id}/ready")
def v1_ready_order(
    order_id: int,
    current_user: User = Depends(require_roles("manager")),
    db: Session = Depends(get_db),
):
    st = _manager_primary_station(db, current_user.user_id)
    return _order_v1(
        order_service.mark_order_ready(
            db, manager=current_user, station_id=st.station_id, order_id=order_id
        )
    )


@router.get("/station/forecasts")
def v1_station_forecasts(
    current_user: User = Depends(require_roles("manager")),
    db: Session = Depends(get_db),
):
    st = _manager_primary_station(db, current_user.user_id)
    dash = station_service.get_station_dashboard(
        db, manager_id=current_user.user_id, station_id=st.station_id
    )
    return [
        {
            "fuel_grade": _disp_grade(f["grade"]),
            "horizon": "Next 24h",
            "predicted_demand_liters": f["next_24h_total_litres"],
            "confidence": f["label"],
            "estimated_hours_remaining": f["estimated_hours_remaining"],
        }
        for f in dash.forecasts
    ]


@router.get("/station/alerts")
def v1_station_alerts(
    current_user: User = Depends(require_roles("manager")),
    db: Session = Depends(get_db),
):
    st = _manager_primary_station(db, current_user.user_id)
    dash = station_service.get_station_dashboard(
        db, manager_id=current_user.user_id, station_id=st.station_id
    )
    return [
        {
            "id": a.alert_id,
            "fuel_grade": _disp_grade(a.grade),
            "predicted_hours_until_empty": a.predicted_hours_remaining,
            "message": a.message,
            "acknowledged": a.acknowledged,
            "created_at": a.created_at,
        }
        for a in dash.alerts
    ]


# --- Delivery Partner ---


@router.get("/delivery/dashboard")
def v1_delivery_dashboard(
    current_user: User = Depends(require_roles("delivery_partner")),
    db: Session = Depends(get_db),
):
    dash = order_service.get_delivery_partner_dashboard(db, user=current_user)
    open_reqs = (
        order_service.list_open_delivery_requests(db, user=current_user)
        if dash.partner.verification_status == "verified" and dash.partner.is_available
        else []
    )
    return {
        "availability_status": "Available" if dash.partner.is_available else "Offline",
        "verification_status": dash.partner.verification_status.title(),
        "available_requests_count": len(open_reqs),
        "completed_deliveries_count": dash.completed_deliveries_count,
        "average_rating": dash.average_rating,
        "total_ratings": dash.total_ratings,
        "reviews": [r.model_dump() for r in dash.reviews],
    }


@router.patch("/delivery/status")
def v1_delivery_status(
    payload: dict[str, Any] = Body(...),
    current_user: User = Depends(require_roles("delivery_partner")),
    db: Session = Depends(get_db),
):
    raw = str(payload.get("status") or "").strip().lower()
    is_avail = raw == "available"
    partner = order_service.set_partner_availability(db, user=current_user, is_available=is_avail)
    return {"status": "Available" if partner.is_available else "Offline"}


@router.get("/delivery/requests")
def v1_delivery_requests(
    current_user: User = Depends(require_roles("delivery_partner")),
    db: Session = Depends(get_db),
):
    return [_order_v1(o) for o in order_service.list_open_delivery_requests(db, user=current_user)]


@router.post("/delivery/requests/{order_id}/accept")
def v1_accept_delivery_request(
    order_id: int,
    current_user: User = Depends(require_roles("delivery_partner")),
    db: Session = Depends(get_db),
):
    return _order_v1(
        order_service.accept_delivery_request(db, user=current_user, order_id=order_id)
    )


@router.get("/delivery/active")
def v1_active_deliveries(
    current_user: User = Depends(require_roles("delivery_partner")),
    db: Session = Depends(get_db),
):
    return [_order_v1(o) for o in order_service.list_partner_assigned_orders(db, user=current_user)]


@router.patch("/delivery/orders/{order_id}/status")
def v1_update_delivery_status(
    order_id: int,
    payload: dict[str, Any] = Body(...),
    current_user: User = Depends(require_roles("delivery_partner")),
    db: Session = Depends(get_db),
):
    raw = str(payload.get("status") or "").strip().lower()
    mapping = {
        "picked up": "out_for_delivery",
        "in transit": "out_for_delivery",
        "out_for_delivery": "out_for_delivery",
        "delivered": "delivered",
        "failed": "failed",
    }
    canonical = mapping.get(raw)
    if not canonical:
        raise ValidationError(f"Unsupported status '{payload.get('status')}'.")
    return _order_v1(
        order_service.update_delivery_status(
            db,
            user=current_user,
            order_id=order_id,
            payload=DeliveryStatusUpdateRequest(
                status=canonical,  # type: ignore[arg-type]
                reason=payload.get("reason"),
                cash_collected=payload.get("cash_collected", True if canonical == "delivered" else None),
            ),
        )
    )


@router.get("/delivery/history")
def v1_delivery_history(
    current_user: User = Depends(require_roles("delivery_partner")),
    db: Session = Depends(get_db),
):
    hist = order_service.get_partner_delivery_history(db, user=current_user)
    return [_order_v1(o) for o in hist.deliveries]


# --- Admin ---


@router.get("/admin/dashboard")
def v1_admin_dashboard(
    _current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    d = admin_service.get_admin_dashboard(db)
    verified_stations = sum(1 for s in d["stations"] if s.verification_status == "verified")
    active_deliveries = (
        db.query(FuelOrder)
        .filter(FuelOrder.status.in_(["accepted", "ready", "out_for_delivery"]))
        .count()
    )
    return {
        "pending_stations_count": d["counts"]["pending_stations"],
        "pending_partners_count": d["counts"]["pending_partners"],
        "verified_stations_count": verified_stations,
        "total_orders_count": d["counts"]["total_orders"],
        "active_deliveries_count": active_deliveries,
    }


@router.get("/admin/stations")
def v1_admin_stations(
    status_q: Optional[str] = Query(None, alias="status"),
    _current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    v = status_q.lower() if status_q else None
    stations = admin_service.list_all_stations_admin(db, verification_status=v)
    return [_station_v1(s) for s in stations]


@router.post("/admin/stations/{station_id}/verify")
def v1_admin_verify_station(
    station_id: int,
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    return _station_v1(
        admin_service.verify_station(
            db,
            admin=current_user,
            station_id=station_id,
            payload=VerificationDecisionRequest(decision="verified"),
        )
    )


@router.post("/admin/stations/{station_id}/reject")
def v1_admin_reject_station(
    station_id: int,
    payload: Optional[dict[str, Any]] = Body(default=None),
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    reason = (payload or {}).get("reason") or "Rejected by Admin"
    return _station_v1(
        admin_service.verify_station(
            db,
            admin=current_user,
            station_id=station_id,
            payload=VerificationDecisionRequest(decision="rejected", reason=reason),
        )
    )


@router.get("/admin/delivery-partners")
def v1_admin_partners(
    status_q: Optional[str] = Query(None, alias="status"),
    _current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    v = status_q.lower() if status_q else None
    partners = admin_service.list_all_partners_admin(db, verification_status=v)
    return [
        {
            "id": p.partner_id,
            "user_id": p.user_id,
            "full_name": p.name,
            "email": p.email,
            "phone": p.phone,
            "vehicle_type": p.vehicle_type.title(),
            "vehicle_number": p.plate_no,
            "driving_license": p.licence_no,
            "verification_status": p.verification_status.title(),
        }
        for p in partners
    ]


@router.post("/admin/delivery-partners/{partner_id}/verify")
def v1_admin_verify_partner(
    partner_id: int,
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    return admin_service.verify_delivery_partner(
        db,
        admin=current_user,
        partner_id=partner_id,
        payload=VerificationDecisionRequest(decision="verified"),
    )


@router.post("/admin/delivery-partners/{partner_id}/reject")
def v1_admin_reject_partner(
    partner_id: int,
    payload: Optional[dict[str, Any]] = Body(default=None),
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    reason = (payload or {}).get("reason") or "Rejected by Admin"
    return admin_service.verify_delivery_partner(
        db,
        admin=current_user,
        partner_id=partner_id,
        payload=VerificationDecisionRequest(decision="rejected", reason=reason),
    )


@router.get("/admin/prices")
def v1_admin_prices(
    _current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    return [
        {
            "fuel_grade": _disp_grade(p.grade),
            "price_per_liter": p.price_per_litre,
            "updated_at": p.effective_from,
        }
        for p in admin_service.list_current_official_prices(db)
    ]


@router.put("/admin/prices/{grade}")
def v1_admin_update_price(
    grade: str,
    payload: dict[str, Any] = Body(...),
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    canon = _norm_grade(grade)
    price = float(payload.get("price_per_liter") or payload.get("price_per_litre"))
    res = admin_service.set_official_fuel_price(
        db,
        admin=current_user,
        payload=FuelPriceUpdateRequest(grade=canon, price_per_litre=price),  # type: ignore[arg-type]
    )
    return {
        "fuel_grade": _disp_grade(res.grade),
        "price_per_liter": res.price_per_litre,
        "updated_at": res.effective_from,
    }


@router.get("/admin/settings")
def v1_admin_settings(
    _current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    kv = {s.setting_key: float(s.setting_value) for s in admin_service.list_app_settings(db)}
    return {
        "low_stock_threshold_liters": kv.get("low_stock_percentage", 20.0),
        "stale_stock_hours": kv.get("stale_data_hours", 6.0),
        "delivery_fee": kv.get("delivery_fee", 60.0),
        "max_delivery_distance_km": 25,
        "max_order_liters": kv.get("max_order_litres", 10.0),
    }


@router.put("/admin/settings")
def v1_admin_update_settings(
    payload: dict[str, Any] = Body(...),
    _current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    from app.schemas.admin import AppSettingsUpdateRequest

    req = AppSettingsUpdateRequest(
        stale_data_hours=payload.get("stale_stock_hours"),
        delivery_fee=payload.get("delivery_fee"),
        max_order_litres=payload.get("max_order_liters"),
    )
    admin_service.update_app_settings(db, req)
    return v1_admin_settings(_current_user=_current_user, db=db)


@router.get("/admin/monitoring/orders")
def v1_admin_monitoring_orders(
    status_q: Optional[str] = Query(None, alias="status"),
    _current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    orders = admin_service.list_all_orders_admin(
        db, status_filter=status_q.lower() if status_q else None
    )
    out = []
    for d in orders:
        out.append(
            {
                "id": d["order_id"],
                "customer_name": d.get("customer_name") or "Customer",
                "station_name": d["station_name"],
                "delivery_partner_name": d["delivery_partner"]["name"] if d.get("delivery_partner") else None,
                "fuel_grade": _disp_grade(d["grade"]),
                "quantity_liters": d["litres"],
                "status": _STATUS_TO_DISPLAY.get(d["status"], d["status_label"]),
                "created_at": d["placed_at"],
            }
        )
    return out
