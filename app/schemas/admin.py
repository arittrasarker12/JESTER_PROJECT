from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field


class VerificationDecisionRequest(BaseModel):
    decision: Literal["verified", "rejected"]
    reason: Optional[str] = Field(None, max_length=500)


class FuelPriceUpdateRequest(BaseModel):
    grade: Literal["petrol", "octane", "diesel"]
    price_per_litre: float = Field(..., gt=0.0)


class FuelPriceOut(BaseModel):
    price_id: int
    grade_id: int
    grade: str
    price_per_litre: float
    effective_from: datetime
    set_by: int


class AppSettingsUpdateRequest(BaseModel):
    alert_threshold_hours: Optional[float] = Field(None, gt=0.0, le=168.0)
    delivery_fee: Optional[float] = Field(None, ge=0.0, le=5000.0)
    min_order_litres: Optional[float] = Field(None, gt=0.0, le=100.0)
    max_order_litres: Optional[float] = Field(None, gt=0.0, le=500.0)
    stale_data_hours: Optional[float] = Field(None, gt=0.0, le=72.0)
    low_stock_percentage: Optional[float] = Field(None, gt=0.0, lt=100.0)


class AppSettingOut(BaseModel):
    setting_key: str
    setting_value: str
    updated_at: datetime


class AdminPartnerOut(BaseModel):
    partner_id: int
    user_id: int
    name: str
    email: str
    phone: str
    user_status: str
    vehicle_type: str
    plate_no: str
    licence_no: str
    verification_status: str
    rejection_reason: Optional[str] = None
    verified_by: Optional[int] = None
    verified_at: Optional[datetime] = None
    is_available: bool
