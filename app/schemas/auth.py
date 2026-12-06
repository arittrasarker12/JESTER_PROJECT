from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class StationRegistrationInfo(BaseModel):
    """Optional station details when registering as a station manager."""

    name: str = Field(..., min_length=2, max_length=150)
    address: str = Field(..., min_length=3, max_length=300)
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    license_no: str = Field(..., min_length=2, max_length=100)
    offers_delivery: bool = True


class DeliveryPartnerRegistrationInfo(BaseModel):
    """Required vehicle & licence details when registering as a delivery partner."""

    vehicle_type: Literal["bike", "motorcycle", "car"]
    plate_no: str = Field(..., min_length=2, max_length=50)
    licence_no: str = Field(..., min_length=2, max_length=80)


class UserRegisterRequest(BaseModel):
    """Public registration for customer, manager, or delivery_partner (FR-A1)."""

    name: str = Field(..., min_length=2, max_length=120)
    email: EmailStr
    phone: str = Field(..., min_length=5, max_length=30)
    password: str = Field(..., min_length=6, max_length=128)
    role: Literal["customer", "manager", "delivery_partner"]
    station: Optional[StationRegistrationInfo] = None
    delivery_partner: Optional[DeliveryPartnerRegistrationInfo] = None


class UserLoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: int
    name: str
    email: EmailStr
    phone: str
    role: str
    status: str
    created_at: datetime


class DeliveryPartnerSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    partner_id: int
    vehicle_type: str
    plate_no: str
    licence_no: str
    verification_status: str
    rejection_reason: Optional[str] = None
    is_available: bool
    average_rating: float = 0.0
    total_ratings: int = 0


class AuthProfileResponse(BaseModel):
    user: UserOut
    delivery_partner: Optional[DeliveryPartnerSummary] = None


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in_minutes: int
    user: UserOut
    delivery_partner: Optional[DeliveryPartnerSummary] = None


class MessageResponse(BaseModel):
    message: str


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str = Field(..., min_length=16, max_length=256)
    new_password: str = Field(..., min_length=6, max_length=128)


class LoginActivityOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    activity_id: int
    user_id: Optional[int] = None
    email_identifier: str
    status: str
    failure_reason: Optional[str] = None
    ip_address: Optional[str] = None
    user_agent: Optional[str] = None
    created_at: datetime


class LoginHistoryPageOut(BaseModel):
    items: list[LoginActivityOut]
    total: int
    page: int
    page_size: int
    total_pages: int
