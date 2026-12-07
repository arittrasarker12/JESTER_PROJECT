from typing import Literal, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.exceptions import ForbiddenError, NotFoundError
from app.core.security import require_roles
from app.db.session import get_db
from app.models.station import Station
from app.models.user import User
from app.schemas.ai import (
    DemandForecastResponse,
    RefuelEstimateResponse,
    StationRecommendationsResponse,
    StockoutEstimateResponse,
)
from app.services import ai_service

router = APIRouter(prefix="/api/ai", tags=["AI Predictions & Fallback"])


def _ensure_station_access(db: Session, user: User, station_id: int) -> None:
    station = db.query(Station).filter(Station.station_id == station_id).first()
    if not station:
        raise NotFoundError("Station not found.")
    if user.role == "manager" and station.manager_id != user.user_id:
        raise ForbiddenError("Managers can only view forecasts for their own station.")


@router.get("/forecast", response_model=DemandForecastResponse)
def forecast_demand(
    station_id: int = Query(...),
    grade: Literal["petrol", "octane", "diesel"] = Query(...),
    hours: int = Query(24, ge=1, le=72),
    current_user: User = Depends(require_roles("manager", "admin")),
    db: Session = Depends(get_db),
):
    """Forecast hourly demand with range; falls back to 'Basic estimate' if model unavailable or <14 days history (AIR1, AIR7)."""
    _ensure_station_access(db, current_user, station_id)
    return ai_service.get_forecast_for_station(
        db, station_id=station_id, grade_name=grade, hours=hours
    )


@router.get("/stockout", response_model=StockoutEstimateResponse)
def estimate_stockout(
    station_id: int = Query(...),
    grade: Literal["petrol", "octane", "diesel"] = Query(...),
    current_user: User = Depends(require_roles("manager", "admin")),
    db: Session = Depends(get_db),
):
    """Estimate time-to-stock-out net of reserved litres (AIR2, AIR7)."""
    _ensure_station_access(db, current_user, station_id)
    return ai_service.get_stockout_for_station(
        db, station_id=station_id, grade_name=grade
    )


@router.get("/recommend", response_model=StationRecommendationsResponse)
def recommend_stations(
    lat: float = Query(..., ge=-90.0, le=90.0),
    lng: float = Query(..., ge=-180.0, le=180.0),
    grade: Literal["petrol", "octane", "diesel"] = Query(...),
    max_distance_km: Optional[float] = Query(None, gt=0.0),
    _current_user: User = Depends(require_roles("customer", "admin")),
    db: Session = Depends(get_db),
):
    """Rank verified stations using distance, stock, busyness, and rating with reasons (AIR3)."""
    return ai_service.recommend_stations_for_customer(
        db,
        customer_lat=lat,
        customer_lng=lng,
        grade_name=grade,
        max_distance_km=max_distance_km,
    )


@router.get("/refuel", response_model=RefuelEstimateResponse)
def estimate_refuel(
    vehicle_id: int = Query(...),
    current_user: User = Depends(require_roles("customer", "admin")),
    db: Session = Depends(get_db),
):
    """Estimate next refuel time for a vehicle with >=3 fill-ups (AIR4)."""
    return ai_service.estimate_vehicle_refuel(
        db,
        user_id=current_user.user_id,
        vehicle_id=vehicle_id,
        allow_any_owner=(current_user.role == "admin"),
    )
