from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class StationCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=150)
    address: str = Field(..., min_length=3, max_length=300)
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    license_no: str = Field(..., min_length=2, max_length=100)
    offers_delivery: bool = True


class StationUpdateRequest(BaseModel):
    name: Optional[str] = Field(None, min_length=2, max_length=150)
    address: Optional[str] = Field(None, min_length=3, max_length=300)
    latitude: Optional[float] = Field(None, ge=-90.0, le=90.0)
    longitude: Optional[float] = Field(None, ge=-180.0, le=180.0)
    offers_delivery: Optional[bool] = None


class InventoryUpdateItem(BaseModel):
    grade: Literal["petrol", "octane", "diesel"]
    current_litres: float = Field(..., ge=0.0)
    capacity_litres: Optional[float] = Field(None, gt=0.0)


class InventoryBatchUpdateRequest(BaseModel):
    items: list[InventoryUpdateItem] = Field(..., min_length=1)


class SalesRecordCreateRequest(BaseModel):
    grade: Literal["petrol", "octane", "diesel"]
    litres_sold: float = Field(..., gt=0.0)
    period_start: datetime
    period_end: datetime


class SalesRecordOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    sale_id: int
    station_id: int
    grade: str
    litres_sold: float
    period_start: datetime
    period_end: datetime
    is_synthetic: bool
    order_id: Optional[int] = None


class FuelGradeStatusOut(BaseModel):
    grade_id: int
    grade: str
    official_price_per_litre: float
    status: Literal["Available", "Low", "Out", "Unknown"]
    freshness_label: Literal["Fresh", "Unreliable (stale)", "Unknown"]
    is_stale: bool
    opening_stock_litres: float
    current_litres: float
    reserved_litres: float
    available_now_litres: float
    capacity_litres: float
    percentage_remaining: float
    last_updated_at: Optional[datetime] = None


class StationOut(BaseModel):
    station_id: int
    manager_id: int
    name: str
    address: str
    latitude: float
    longitude: float
    license_no: str
    offers_delivery: bool
    verification_status: str
    rejection_reason: Optional[str] = None
    verified_at: Optional[datetime] = None
    average_rating: Optional[float] = None
    rating_count: int = 0
    distance_km: Optional[float] = None
    grades: list[FuelGradeStatusOut] = []


class RatingCreateRequest(BaseModel):
    score: int = Field(..., ge=1, le=5)
    comment: Optional[str] = Field(None, max_length=1000)


class RatingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    rating_id: int
    user_id: int
    user_name: Optional[str] = None
    station_id: int
    score: int
    comment: Optional[str] = None
    created_at: datetime


class AlertOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    alert_id: int
    station_id: int
    grade_id: int
    grade: str
    type: str
    message: str
    predicted_hours_remaining: Optional[float] = None
    created_at: datetime
    acknowledged: bool


class StationDashboardOut(BaseModel):
    station: StationOut
    inventories: list[FuelGradeStatusOut]
    recent_sales: list[SalesRecordOut]
    incoming_orders_count: int
    active_orders_count: int
    alerts: list[AlertOut]
    forecasts: list[dict]
