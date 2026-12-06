from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.security import require_roles
from app.db.session import get_db
from app.models.user import User
from app.schemas.auth import DeliveryPartnerSummary
from app.schemas.order import (
    DeliveryHistoryResponse,
    DeliveryStatusUpdateRequest,
    OrderOut,
    PartnerAvailabilityRequest,
)
from app.services import order_service

router = APIRouter(prefix="/api/delivery", tags=["Delivery Partner"])


@router.patch("/availability", response_model=DeliveryPartnerSummary)
def set_availability(
    payload: PartnerAvailabilityRequest,
    current_user: User = Depends(require_roles("delivery_partner")),
    db: Session = Depends(get_db),
):
    """Toggle partner availability (Available / Offline) (FR-DP1)."""
    partner = order_service.set_partner_availability(
        db, user=current_user, is_available=payload.is_available
    )
    return DeliveryPartnerSummary.model_validate(partner)


@router.get("/requests", response_model=list[OrderOut])
def list_open_requests(
    current_user: User = Depends(require_roles("delivery_partner")),
    db: Session = Depends(get_db),
):
    """View accepted/ready orders waiting for a delivery partner (FR-DP2, FR-A3)."""
    return order_service.list_open_delivery_requests(db, user=current_user)


@router.get("/assigned", response_model=list[OrderOut])
def list_assigned_deliveries(
    current_user: User = Depends(require_roles("delivery_partner")),
    db: Session = Depends(get_db),
):
    """View active orders assigned to the authenticated delivery partner."""
    return order_service.list_partner_assigned_orders(db, user=current_user)


@router.post("/requests/{order_id}/accept", response_model=OrderOut)
def accept_request(
    order_id: int,
    current_user: User = Depends(require_roles("delivery_partner")),
    db: Session = Depends(get_db),
):
    """Accept an open delivery request atomically (FR-DP2, NFR-CR2)."""
    return order_service.accept_delivery_request(db, user=current_user, order_id=order_id)


@router.patch("/orders/{order_id}/status", response_model=OrderOut)
def update_status(
    order_id: int,
    payload: DeliveryStatusUpdateRequest,
    current_user: User = Depends(require_roles("delivery_partner")),
    db: Session = Depends(get_db),
):
    """Update assigned delivery status to out_for_delivery, delivered, or failed (FR-DP3, FR-O6)."""
    return order_service.update_delivery_status(
        db, user=current_user, order_id=order_id, payload=payload
    )


@router.get("/history", response_model=DeliveryHistoryResponse)
def delivery_history(
    current_user: User = Depends(require_roles("delivery_partner")),
    db: Session = Depends(get_db),
):
    """View completed deliveries and cash/fee totals (FR-DP4)."""
    return order_service.get_partner_delivery_history(db, user=current_user)
