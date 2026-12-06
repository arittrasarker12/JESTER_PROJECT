from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel


class HourlyForecastItem(BaseModel):
    window_start: datetime
    window_end: datetime
    predicted_litres: float
    lower: float
    upper: float


class DemandForecastResponse(BaseModel):
    station_id: int
    station_name: str
    grade_id: int
    grade: str
    label: Literal["Prediction", "Basic estimate"]
    is_fallback: bool
    model_version: str
    history_days: int
    generated_at: datetime
    hourly_forecasts: list[HourlyForecastItem]


class StockoutEstimateResponse(BaseModel):
    station_id: int
    station_name: str
    grade_id: int
    grade: str
    available_litres: float
    estimated_hours_remaining: Optional[float] = None
    lower_hours: Optional[float] = None
    upper_hours: Optional[float] = None
    estimated_stockout_at: Optional[datetime] = None
    alert_triggered: bool = False
    alert_threshold_hours: float
    label: Literal["Prediction", "Basic estimate"]
    is_fallback: bool
    model_version: str
    last_updated_at: datetime


class StationRecommendationItem(BaseModel):
    station_id: int
    name: str
    address: str
    latitude: float
    longitude: float
    distance_km: float
    grade: str
    available_litres: float
    status: str
    is_stale: bool
    average_rating: Optional[float] = None
    predicted_hourly_demand: float
    score: float
    reasons: list[str]
    label: Literal["Prediction", "Basic estimate"]
    last_updated_at: Optional[datetime] = None


class StationRecommendationsResponse(BaseModel):
    grade: str
    customer_latitude: float
    customer_longitude: float
    label: Literal["Prediction", "Basic estimate"]
    is_fallback: bool
    generated_at: datetime
    recommendations: list[StationRecommendationItem]


class RefuelEstimateResponse(BaseModel):
    vehicle_id: int
    plate_no: str
    vehicle_type: str
    eligible: bool
    fillups_count: int
    minimum_required_fillups: int = 3
    average_interval_days: Optional[float] = None
    estimated_days_remaining: Optional[float] = None
    estimated_next_refuel_at: Optional[datetime] = None
    label: Literal["Prediction", "Basic estimate"]
    is_fallback: bool
    message: str
    last_updated_at: datetime
