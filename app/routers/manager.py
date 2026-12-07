from typing import Optional

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.security import require_roles
from app.db.session import get_db
from app.models.user import User
from app.schemas.order import OrderOut, OrderRejectRequest
from app.schemas.station import (
    AlertOut,
    InventoryBatchUpdateRequest,
    SalesRecordCreateRequest,
    SalesRecordOut,
    StationCreateRequest,
    StationDashboardOut,
    StationOut,
    StationUpdateRequest,
)
from app.services import order_service, station_service

router = APIRouter(prefix="/api/manager", tags=["Station Manager"])


@router.post("/stations", response_model=StationOut, status_code=status.HTTP_201_CREATED)
def create_station(
    payload: StationCreateRequest,
    current_user: User = Depends(require_roles("manager")),
    db: Session = Depends(get_db),
):
    """Register a new fuel station (starts as pending Admin verification)."""
    return station_service.create_station_for_manager(db, current_user, payload)


@router.get("/stations", response_model=list[StationOut])
def list_my_stations(
    current_user: User = Depends(require_roles("manager")),
    db: Session = Depends(get_db),
):
    """List all stations owned by the authenticated manager."""
    return station_service.list_manager_stations(db, current_user.user_id)


@router.patch("/stations/{station_id}", response_model=StationOut)
def update_my_station(
    station_id: int,
    payload: StationUpdateRequest,
    current_user: User = Depends(require_roles("manager")),
    db: Session = Depends(get_db),
):
    """Update station metadata/delivery availability for manager's own station."""
    return station_service.update_manager_station(db, current_user.user_id, station_id, payload)


@router.put("/stations/{station_id}/inventory", response_model=StationOut)
def update_inventory(
    station_id: int,
    payload: InventoryBatchUpdateRequest,
    current_user: User = Depends(require_roles("manager")),
    db: Session = Depends(get_db),
):
    """Update fuel inventory per grade, log snapshot, and run stock-out alert check (FR-S1, FR-S3, FR-S6)."""
    return station_service.update_station_inventory(
        db, manager=current_user, station_id=station_id, payload=payload
    )


@router.post(
    "/stations/{station_id}/sales",
    response_model=SalesRecordOut,
    status_code=status.HTTP_201_CREATED,
)
def record_sales(
    station_id: int,
    payload: SalesRecordCreateRequest,
    current_user: User = Depends(require_roles("manager")),
    db: Session = Depends(get_db),
):
    """Record fuel sales for manager's own verified station (FR-S2, FR-S3)."""
    return station_service.record_station_sale(
        db, manager=current_user, station_id=station_id, payload=payload
    )


@router.get("/stations/{station_id}/sales", response_model=list[SalesRecordOut])
def list_sales(
    station_id: int,
    limit: int = Query(50, ge=1, le=200),
    current_user: User = Depends(require_roles("manager")),
    db: Session = Depends(get_db),
):
    """View sales history for manager's own station (NFR-S3)."""
    return station_service.list_station_sales(
        db, manager_id=current_user.user_id, station_id=station_id, limit=limit
    )


@router.get("/stations/{station_id}/dashboard", response_model=StationDashboardOut)
def get_dashboard(
    station_id: int,
    current_user: User = Depends(require_roles("manager")),
    db: Session = Depends(get_db),
):
    """View station dashboard: stock, recent sales, incoming orders, forecasts, alerts (FR-S4)."""
    return station_service.get_station_dashboard(
        db, manager_id=current_user.user_id, station_id=station_id
    )


@router.post(
    "/stations/{station_id}/alerts/{alert_id}/acknowledge",
    response_model=AlertOut,
)
def acknowledge_alert(
    station_id: int,
    alert_id: int,
    current_user: User = Depends(require_roles("manager")),
    db: Session = Depends(get_db),
):
    """Acknowledge a stock-out alert for manager's own station (UC10/11)."""
    return station_service.acknowledge_station_alert(
        db, manager_id=current_user.user_id, station_id=station_id, alert_id=alert_id
    )


@router.get("/stations/{station_id}/orders", response_model=list[OrderOut])
def list_station_orders(
    station_id: int,
    status_filter: Optional[str] = Query(None, alias="status"),
    current_user: User = Depends(require_roles("manager")),
    db: Session = Depends(get_db),
):
    """View incoming and past orders for manager's own station (FR-O3, FR-O7, NFR-S3)."""
    return order_service.list_station_orders(
        db, manager_id=current_user.user_id, station_id=station_id, status_filter=status_filter
    )


@router.post("/stations/{station_id}/orders/{order_id}/accept", response_model=OrderOut)
def accept_order(
    station_id: int,
    order_id: int,
    current_user: User = Depends(require_roles("manager")),
    db: Session = Depends(get_db),
):
    """Accept a placed order, reserve stock, and notify available delivery partners (FR-O3)."""
    return order_service.accept_station_order(
        db, manager=current_user, station_id=station_id, order_id=order_id
    )


@router.post("/stations/{station_id}/orders/{order_id}/reject", response_model=OrderOut)
def reject_order(
    station_id: int,
    order_id: int,
    payload: OrderRejectRequest,
    current_user: User = Depends(require_roles("manager")),
    db: Session = Depends(get_db),
):
    """Reject a placed order with a required reason (FR-O3)."""
    return order_service.reject_station_order(
        db, manager=current_user, station_id=station_id, order_id=order_id, payload=payload
    )


@router.post("/stations/{station_id}/orders/{order_id}/ready", response_model=OrderOut)
def mark_order_ready(
    station_id: int,
    order_id: int,
    current_user: User = Depends(require_roles("manager")),
    db: Session = Depends(get_db),
):
    """Mark an accepted order as Ready for pickup (FR-O3)."""
    return order_service.mark_order_ready(
        db, manager=current_user, station_id=station_id, order_id=order_id
    )
