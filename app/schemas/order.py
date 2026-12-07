from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.auth import DeliveryPartnerSummary


class OrderCreateRequest(BaseModel):
    station_id: int
    grade: Literal["petrol", "octane", "diesel"]
    litres: float = Field(..., gt=0.0)
    delivery_address: str = Field(..., min_length=3, max_length=400)
    latitude: Optional[float] = Field(None, ge=-90.0, le=90.0)
    longitude: Optional[float] = Field(None, ge=-180.0, le=180.0)


class OrderQuoteResponse(BaseModel):
    station_id: int
    station_name: str
    grade: str
    litres: float
    price_per_litre: float
    fuel_cost: float
    delivery_fee: float
    total_amount: float
    payment_method: Literal["cash_on_delivery"] = "cash_on_delivery"


class OrderRejectRequest(BaseModel):
    reason: str = Field(..., min_length=2, max_length=500)


class OrderCancelRequest(BaseModel):
    reason: Optional[str] = Field(None, max_length=500)


class DeliveryStatusUpdateRequest(BaseModel):
    status: Literal["out_for_delivery", "delivered", "failed"]
    reason: Optional[str] = Field(None, max_length=500)
    cash_collected: Optional[bool] = None


class PartnerAvailabilityRequest(BaseModel):
    is_available: bool


class DeliveryPartnerBrief(BaseModel):
    partner_id: int
    name: str
    phone: str
    vehicle_type: str
    plate_no: str
    average_rating: float = 0.0
    total_ratings: int = 0


class DeliveryRatingCreateRequest(BaseModel):
    score: int = Field(..., ge=1, le=5)
    comment: Optional[str] = Field(None, max_length=1000)


class DeliveryRatingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    rating_id: int
    order_id: int
    partner_id: int
    partner_name: Optional[str] = None
    customer_id: int
    customer_name: Optional[str] = None
    score: int
    comment: Optional[str] = None
    created_at: datetime
    updated_at: Optional[datetime] = None
    partner_average_rating: float = 0.0
    partner_total_ratings: int = 0


class DeliveryPartnerRatingProfileOut(BaseModel):
    partner_id: int
    name: str
    vehicle_type: str
    plate_no: str
    verification_status: str
    average_rating: float = 0.0
    max_stars: int = 5
    average_rating_display: str
    total_ratings: int = 0
    star_distribution: dict[int, int]
    reviews: list[DeliveryRatingOut] = []


class DeliveryPartnerDashboardOut(BaseModel):
    partner: DeliveryPartnerSummary
    active_orders_count: int
    completed_deliveries_count: int
    total_litres_delivered: float
    total_delivery_fees_earned: float
    total_cash_collected: float
    average_rating: float = 0.0
    max_stars: int = 5
    average_rating_display: str
    total_ratings: int = 0
    star_distribution: dict[int, int]
    reviews: list[DeliveryRatingOut] = []


class OrderOut(BaseModel):
    order_id: int
    customer_id: Optional[int] = None
    customer_name: Optional[str] = None
    customer_phone: Optional[str] = None
    station_id: int
    station_name: str
    station_address: str
    grade_id: int
    grade: str
    partner_id: Optional[int] = None
    delivery_partner: Optional[DeliveryPartnerBrief] = None
    litres: float
    price_per_litre: float
    fuel_cost: float
    delivery_fee: float
    total_amount: float
    payment_method: str
    delivery_address: Optional[str] = None
    drop_off_area: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    status: str
    status_label: str
    reason: Optional[str] = None
    cash_collected: bool
    can_rate_delivery_partner: bool = False
    delivery_rating: Optional[DeliveryRatingOut] = None
    placed_at: datetime
    accepted_at: Optional[datetime] = None
    ready_at: Optional[datetime] = None
    picked_up_at: Optional[datetime] = None
    delivered_at: Optional[datetime] = None
    cancelled_at: Optional[datetime] = None
    rejected_at: Optional[datetime] = None
    failed_at: Optional[datetime] = None


class DeliveryHistoryResponse(BaseModel):
    total_completed_deliveries: int
    total_litres_delivered: float
    total_delivery_fees_earned: float
    total_cash_collected: float
    average_rating: float = 0.0
    total_ratings: int = 0
    deliveries: list[OrderOut]
