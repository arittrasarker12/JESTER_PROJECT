from typing import Literal, Optional

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.security import require_roles
from app.db.session import get_db
from app.models.user import User
from app.schemas.order import (
    OrderCancelRequest,
    OrderCreateRequest,
    OrderOut,
    OrderQuoteResponse,
)
from app.services import order_service

router = APIRouter(prefix="/api/orders", tags=["Customer Orders"])


@router.get("/quote", response_model=OrderQuoteResponse)
def get_quote(
    station_id: int = Query(...),
    grade: Literal["petrol", "octane", "diesel"] = Query(...),
    litres: float = Query(..., gt=0.0),
    _current_user: User = Depends(require_roles("customer")),
    db: Session = Depends(get_db),
):
    """Calculate itemized Cash on Delivery order quote before confirmation (FR-O1)."""
    return order_service.get_order_quote(
        db, station_id=station_id, grade_name=grade, litres=litres
    )


@router.post("", response_model=OrderOut, status_code=status.HTTP_201_CREATED)
def place_order(
    payload: OrderCreateRequest,
    current_user: User = Depends(require_roles("customer")),
    db: Session = Depends(get_db),
):
    """Place a Cash on Delivery fuel order (FR-O1, FR-O2)."""
    return order_service.place_order(db, customer=current_user, payload=payload)


@router.get("", response_model=list[OrderOut])
def list_my_orders(
    current_user: User = Depends(require_roles("customer")),
    db: Session = Depends(get_db),
):
    """List customer's current and past orders (FR-O7)."""
    return order_service.list_customer_orders(db, current_user.user_id)


@router.get("/{order_id}", response_model=OrderOut)
def track_order(
    order_id: int,
    current_user: User = Depends(require_roles("customer")),
    db: Session = Depends(get_db),
):
    """Track an order's status timestamps and assigned delivery partner (FR-O4)."""
    return order_service.get_customer_order(db, current_user.user_id, order_id)


@router.post("/{order_id}/cancel", response_model=OrderOut)
def cancel_order(
    order_id: int,
    payload: Optional[OrderCancelRequest] = None,
    current_user: User = Depends(require_roles("customer")),
    db: Session = Depends(get_db),
):
    """Cancel an order not yet picked up and release reserved stock (FR-O5)."""
    return order_service.cancel_customer_order(
        db, customer=current_user, order_id=order_id, payload=payload
    )
