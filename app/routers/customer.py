from typing import Literal, Optional

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.security import require_roles
from app.db.session import get_db
from app.models.user import User
from app.schemas.ai import RefuelEstimateResponse, StationRecommendationsResponse
from app.schemas.customer import (
    FillupCreateRequest,
    FillupOut,
    VehicleCreateRequest,
    VehicleOut,
)
from app.services import ai_service, station_service

router = APIRouter(prefix="/api/customer", tags=["Customer"])


@router.post("/vehicles", response_model=VehicleOut, status_code=status.HTTP_201_CREATED)
def register_vehicle(
    payload: VehicleCreateRequest,
    current_user: User = Depends(require_roles("customer")),
    db: Session = Depends(get_db),
):
    """Register a vehicle for refuel tracking (FR-C5)."""
    return station_service.create_vehicle(db, current_user.user_id, payload)


@router.get("/vehicles", response_model=list[VehicleOut])
def list_my_vehicles(
    current_user: User = Depends(require_roles("customer")),
    db: Session = Depends(get_db),
):
    """List the customer's registered vehicles."""
    return station_service.list_vehicles(db, current_user.user_id)


@router.post("/fillups", response_model=FillupOut, status_code=status.HTTP_201_CREATED)
def log_fillup(
    payload: FillupCreateRequest,
    current_user: User = Depends(require_roles("customer")),
    db: Session = Depends(get_db),
):
    """Log a fuel fill-up for a customer's vehicle (FR-C5)."""
    return station_service.create_fillup_log(db, current_user.user_id, payload)


@router.get("/fillups", response_model=list[FillupOut])
def list_fillups(
    vehicle_id: Optional[int] = Query(None),
    current_user: User = Depends(require_roles("customer")),
    db: Session = Depends(get_db),
):
    """List logged fill-ups for the customer."""
    return station_service.list_fillup_logs(db, current_user.user_id, vehicle_id=vehicle_id)


@router.get("/vehicles/{vehicle_id}/refuel-reminder", response_model=RefuelEstimateResponse)
def get_refuel_reminder(
    vehicle_id: int,
    current_user: User = Depends(require_roles("customer")),
    db: Session = Depends(get_db),
):
    """View AI/fallback refuel time reminder (requires >=3 fill-ups, AIR4)."""
    return ai_service.estimate_vehicle_refuel(
        db, user_id=current_user.user_id, vehicle_id=vehicle_id
    )


@router.get("/recommendations", response_model=StationRecommendationsResponse)
def get_recommendations(
    lat: float = Query(..., ge=-90.0, le=90.0),
    lng: float = Query(..., ge=-180.0, le=180.0),
    grade: Literal["petrol", "octane", "diesel"] = Query(...),
    max_distance_km: Optional[float] = Query(None, gt=0.0),
    _current_user: User = Depends(require_roles("customer")),
    db: Session = Depends(get_db),
):
    """Rank verified stations by distance, stock, predicted busyness, and rating (AIR3)."""
    return ai_service.recommend_stations_for_customer(
        db,
        customer_lat=lat,
        customer_lng=lng,
        grade_name=grade,
        max_distance_km=max_distance_km,
    )
