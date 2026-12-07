from datetime import date, datetime
from typing import Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base, utc_now


class Station(Base):
    """STATION entity (SRS 7.4)."""

    __tablename__ = "stations"
    __table_args__ = (
        CheckConstraint(
            "verification_status IN ('pending', 'verified', 'rejected')",
            name="ck_station_verification_status",
        ),
        Index("ix_station_coords", "latitude", "longitude"),
    )

    station_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    manager_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.user_id"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    address: Mapped[str] = mapped_column(String(300), nullable=False)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    license_no: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    offers_delivery: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    verification_status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    rejection_reason: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    verified_by: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True
    )
    verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utc_now)

    manager = relationship("User", back_populates="managed_stations", foreign_keys=[manager_id])
    verifier = relationship("User", foreign_keys=[verified_by])
    inventories = relationship("Inventory", back_populates="station", cascade="all, delete-orphan")
    inventory_logs = relationship("InventoryLog", back_populates="station", cascade="all, delete-orphan")
    sales_records = relationship("SalesRecord", back_populates="station", cascade="all, delete-orphan")
    predictions = relationship("Prediction", back_populates="station", cascade="all, delete-orphan")
    alerts = relationship("Alert", back_populates="station", cascade="all, delete-orphan")
    ratings = relationship("Rating", back_populates="station", cascade="all, delete-orphan")
    orders = relationship("FuelOrder", back_populates="station")
    fuel_grades = relationship(
        "FuelGrade",
        secondary="inventories",
        back_populates="stations",
        viewonly=True,
    )


class FuelGrade(Base):
    """FUEL_GRADE entity (SRS 7.4): petrol, octane, diesel."""

    __tablename__ = "fuel_grades"
    __table_args__ = (
        CheckConstraint("name IN ('petrol', 'octane', 'diesel')", name="ck_fuel_grade_name"),
    )

    grade_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)

    prices = relationship("FuelPrice", back_populates="fuel_grade", cascade="all, delete-orphan")
    inventories = relationship("Inventory", back_populates="fuel_grade")
    stations = relationship(
        "Station",
        secondary="inventories",
        back_populates="fuel_grades",
        viewonly=True,
    )


class FuelPrice(Base):
    """FUEL_PRICE entity (SRS 7.4) - managed exclusively by Admin."""

    __tablename__ = "fuel_prices"
    __table_args__ = (
        CheckConstraint("price_per_litre > 0", name="ck_fuel_price_positive"),
    )

    price_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    grade_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("fuel_grades.grade_id"), nullable=False, index=True
    )
    price_per_litre: Mapped[float] = mapped_column(Float, nullable=False)
    effective_from: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utc_now)
    set_by: Mapped[int] = mapped_column(Integer, ForeignKey("users.user_id"), nullable=False)

    fuel_grade = relationship("FuelGrade", back_populates="prices")
    admin_user = relationship("User", foreign_keys=[set_by])


class Inventory(Base):
    """INVENTORY entity (SRS 7.4) - live stock + reserved stock per (station, grade)."""

    __tablename__ = "inventories"
    __table_args__ = (
        UniqueConstraint("station_id", "grade_id", name="uq_inventory_station_grade"),
        Index("ix_inventory_station_grade", "station_id", "grade_id"),
        CheckConstraint("current_litres >= 0", name="ck_inv_current_nonneg"),
        CheckConstraint("capacity_litres > 0", name="ck_inv_capacity_pos"),
        CheckConstraint("current_litres <= capacity_litres", name="ck_inv_within_capacity"),
        CheckConstraint("reserved_litres >= 0", name="ck_inv_reserved_nonneg"),
        CheckConstraint("reserved_litres <= current_litres", name="ck_inv_reserved_le_current"),
    )

    inventory_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    station_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("stations.station_id", ondelete="CASCADE"), nullable=False
    )
    grade_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("fuel_grades.grade_id"), nullable=False
    )
    opening_litres: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    opening_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    current_litres: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    reserved_litres: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    capacity_litres: Mapped[float] = mapped_column(Float, nullable=False, default=10000.0)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utc_now)
    updated_by: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True
    )

    station = relationship("Station", back_populates="inventories")
    fuel_grade = relationship("FuelGrade", back_populates="inventories")
    updater = relationship("User", foreign_keys=[updated_by])


class InventoryLog(Base):
    """INVENTORY_LOG entity (SRS 7.4) - immutable stock snapshot history."""

    __tablename__ = "inventory_logs"
    __table_args__ = (
        CheckConstraint("litres >= 0", name="ck_inv_log_litres_nonneg"),
    )

    log_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    station_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("stations.station_id", ondelete="CASCADE"), nullable=False, index=True
    )
    grade_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("fuel_grades.grade_id"), nullable=False
    )
    litres: Mapped[float] = mapped_column(Float, nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utc_now)
    recorded_by: Mapped[int] = mapped_column(Integer, ForeignKey("users.user_id"), nullable=False)

    station = relationship("Station", back_populates="inventory_logs")
    fuel_grade = relationship("FuelGrade")


class SalesRecord(Base):
    """SALES_RECORD entity (SRS 7.4) - sales history for station & AI training."""

    __tablename__ = "sales_records"
    __table_args__ = (
        CheckConstraint("litres_sold >= 0", name="ck_sales_litres_nonneg"),
        CheckConstraint("period_end >= period_start", name="ck_sales_period_valid"),
        Index("ix_sales_station_period", "station_id", "period_start"),
    )

    sale_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    station_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("stations.station_id", ondelete="CASCADE"), nullable=False
    )
    grade_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("fuel_grades.grade_id"), nullable=False
    )
    litres_sold: Mapped[float] = mapped_column(Float, nullable=False)
    period_start: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    period_end: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    recorded_by: Mapped[int] = mapped_column(Integer, ForeignKey("users.user_id"), nullable=False)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    order_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("fuel_orders.order_id", ondelete="SET NULL"), unique=True, nullable=True
    )

    station = relationship("Station", back_populates="sales_records")
    fuel_grade = relationship("FuelGrade")
    order = relationship("FuelOrder", back_populates="sales_record")
