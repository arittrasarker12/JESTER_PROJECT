from typing import Literal, Optional

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.security import get_current_user, require_roles
from app.db.session import get_db
from app.models.user import User
from app.schemas.admin import FuelPriceOut
from app.schemas.customer import SystemStockSummaryResponse
from app.schemas.station import RatingCreateRequest, RatingOut, StationOut
from app.services import admin_service, station_service

router = APIRouter(prefix="/api/stations", tags=["Stations & Discovery"])


@router.get("/prices", response_model=list[FuelPriceOut])
def get_official_prices(
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Read-only official fuel prices managed by Admin (FR-S5)."""
    return admin_service.list_current_official_prices(db)


@router.get("/stock-summary", response_model=SystemStockSummaryResponse)
def get_system_stock_summary(
    _current_user: User = Depends(require_roles("customer", "admin")),
    db: Session = Depends(get_db),
):
    """System-wide fuel stock summary across verified non-stale stations (FR-C7)."""
    return station_service.get_system_stock_summary(db)


@router.get("", response_model=list[StationOut])
def list_verified_stations(
    grade: Optional[Literal["petrol", "octane", "diesel"]] = Query(None),
    max_distance_km: Optional[float] = Query(None, gt=0.0),
    lat: Optional[float] = Query(None, ge=-90.0, le=90.0),
    lng: Optional[float] = Query(None, ge=-180.0, le=180.0),
    offers_delivery: Optional[bool] = Query(None),
    _current_user: User = Depends(require_roles("customer", "admin")),
    db: Session = Depends(get_db),
):
    """List verified stations with fuel availability, stale markings, and distance filtering (FR-A3, FR-C1..C3)."""
    return station_service.list_verified_stations_for_customer(
        db,
        grade_filter=grade,
        max_distance_km=max_distance_km,
        lat=lat,
        lng=lng,
        offers_delivery=offers_delivery,
    )


@router.get("/{station_id}", response_model=StationOut)
def get_station_detail(
    station_id: int,
    lat: Optional[float] = Query(None, ge=-90.0, le=90.0),
    lng: Optional[float] = Query(None, ge=-180.0, le=180.0),
    _current_user: User = Depends(require_roles("customer", "admin")),
    db: Session = Depends(get_db),
):
    """View verified station details and today's opening/available stock (FR-C6)."""
    return station_service.get_verified_station_detail(db, station_id, lat=lat, lng=lng)


@router.post(
    "/{station_id}/ratings",
    response_model=RatingOut,
    status_code=status.HTTP_201_CREATED,
)
def rate_station(
    station_id: int,
    payload: RatingCreateRequest,
    current_user: User = Depends(require_roles("customer")),
    db: Session = Depends(get_db),
):
    """Rate a verified station from 1 to 5 (FR-C4)."""
    return station_service.rate_station(db, user=current_user, station_id=station_id, payload=payload)


@router.get("/{station_id}/ratings", response_model=list[RatingOut])
def list_station_ratings(
    station_id: int,
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List ratings for a verified station."""
    return station_service.list_station_ratings(db, station_id)
