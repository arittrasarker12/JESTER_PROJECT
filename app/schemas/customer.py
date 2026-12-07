from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class VehicleCreateRequest(BaseModel):
    type: Literal["car", "bike"]
    plate_no: str = Field(..., min_length=2, max_length=50)
    tank_capacity_l: float = Field(..., gt=0.0, le=500.0)


class VehicleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    vehicle_id: int
    owner_id: int
    type: str
    plate_no: str
    tank_capacity_l: float


class FillupCreateRequest(BaseModel):
    vehicle_id: int
    station_id: Optional[int] = None
    grade: Literal["petrol", "octane", "diesel"]
    litres: float = Field(..., gt=0.0)
    odometer_km: Optional[float] = Field(None, ge=0.0)
    filled_at: Optional[datetime] = None


class FillupOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    fillup_id: int
    vehicle_id: int
    station_id: Optional[int] = None
    grade_id: int
    grade: str
    litres: float
    odometer_km: Optional[float] = None
    filled_at: datetime


class SystemGradeStockSummary(BaseModel):
    grade_id: int
    grade: str
    official_price_per_litre: float
    total_available_litres: float
    stations_with_stock_count: int
    fresh_stations_count: int
    stale_stations_excluded_count: int


class SystemStockSummaryResponse(BaseModel):
    generated_at: datetime
    stale_threshold_hours: float
    grades: list[SystemGradeStockSummary]
