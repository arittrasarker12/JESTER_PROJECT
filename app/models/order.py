from datetime import datetime
from typing import Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base, utc_now


ORDER_STATUSES = (
    "placed",
    "accepted",
    "ready",
    "out_for_delivery",
    "delivered",
    "rejected",
    "cancelled",
    "failed",
)

ORDER_STATUS_LABELS = {
    "placed": "Placed",
    "accepted": "Accepted",
    "ready": "Ready for pickup",
    "out_for_delivery": "Out for delivery",
    "delivered": "Delivered",
    "rejected": "Rejected",
    "cancelled": "Cancelled",
    "failed": "Failed",
}


class FuelOrder(Base):
    """FUEL_ORDER entity (SRS 7.4) with exact SRS statuses & Cash on Delivery only."""

    __tablename__ = "fuel_orders"
    __table_args__ = (
        CheckConstraint("litres > 0", name="ck_order_litres_pos"),
        CheckConstraint("price_per_litre > 0", name="ck_order_price_pos"),
        CheckConstraint("delivery_fee >= 0", name="ck_order_fee_nonneg"),
        CheckConstraint("total_amount >= 0", name="ck_order_total_nonneg"),
        CheckConstraint(
            "payment_method = 'cash_on_delivery'",
            name="ck_order_payment_cod_only",
        ),
        CheckConstraint(
            "status IN ('placed', 'accepted', 'ready', 'out_for_delivery', 'delivered', 'rejected', 'cancelled', 'failed')",
            name="ck_order_status",
        ),
        Index("ix_order_station_status", "station_id", "status"),
    )

    order_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    customer_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True, index=True
    )
    station_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("stations.station_id"), nullable=False
    )
    grade_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("fuel_grades.grade_id"), nullable=False
    )
    partner_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("delivery_partners.partner_id", ondelete="SET NULL"), nullable=True, index=True
    )
    litres: Mapped[float] = mapped_column(Float, nullable=False)
    price_per_litre: Mapped[float] = mapped_column(Float, nullable=False)
    delivery_fee: Mapped[float] = mapped_column(Float, nullable=False)
    total_amount: Mapped[float] = mapped_column(Float, nullable=False)
    payment_method: Mapped[str] = mapped_column(
        String(30), nullable=False, default="cash_on_delivery"
    )
    delivery_address: Mapped[Optional[str]] = mapped_column(String(400), nullable=True)
    latitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    longitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="placed")
    reason: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    cash_collected: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    placed_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utc_now)
    accepted_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    ready_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    picked_up_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    delivered_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    cancelled_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    rejected_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    failed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    customer = relationship("User", back_populates="orders", foreign_keys=[customer_id])
    station = relationship("Station", back_populates="orders")
    fuel_grade = relationship("FuelGrade")
    delivery_partner = relationship("DeliveryPartner", back_populates="orders")
    sales_record = relationship("SalesRecord", back_populates="order", uselist=False)
    delivery_rating = relationship("Rating", back_populates="order", uselist=False)
