from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, CheckConstraint, DateTime, Float, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base, utc_now


class User(Base):
    """USER entity (SRS 7.4): customer, manager, delivery_partner, admin."""

    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(
            "role IN ('customer', 'manager', 'delivery_partner', 'admin')",
            name="ck_user_role",
        ),
        CheckConstraint(
            "status IN ('active', 'inactive', 'pending', 'rejected', 'deleted')",
            name="ck_user_status",
        ),
        CheckConstraint(
            "failed_login_attempts >= 0",
            name="ck_user_failed_attempts_nonneg",
        ),
        CheckConstraint(
            "token_version >= 1",
            name="ck_user_token_version_pos",
        ),
    )

    user_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    phone: Mapped[str] = mapped_column(String(30), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(30), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")
    failed_login_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    locked_until: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    token_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utc_now)

    # Relationships
    managed_stations = relationship(
        "Station",
        back_populates="manager",
        foreign_keys="Station.manager_id",
    )
    delivery_partner_profile = relationship(
        "DeliveryPartner",
        back_populates="user",
        foreign_keys="DeliveryPartner.user_id",
        uselist=False,
        cascade="all, delete-orphan",
    )
    vehicles = relationship("Vehicle", back_populates="owner", cascade="all, delete-orphan")
    ratings = relationship("Rating", back_populates="user", cascade="all, delete-orphan")
    notifications = relationship("Notification", back_populates="user", cascade="all, delete-orphan")
    orders = relationship("FuelOrder", back_populates="customer", foreign_keys="FuelOrder.customer_id")


class DeliveryPartner(Base):
    """DELIVERY_PARTNER entity (SRS 7.4)."""

    __tablename__ = "delivery_partners"
    __table_args__ = (
        CheckConstraint(
            "vehicle_type IN ('bike', 'motorcycle', 'car')",
            name="ck_partner_vehicle_type",
        ),
        CheckConstraint(
            "verification_status IN ('pending', 'verified', 'rejected')",
            name="ck_partner_verification_status",
        ),
    )

    partner_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.user_id", ondelete="CASCADE"), unique=True, nullable=False
    )
    vehicle_type: Mapped[str] = mapped_column(String(30), nullable=False)
    plate_no: Mapped[str] = mapped_column(String(50), nullable=False)
    licence_no: Mapped[str] = mapped_column(String(80), nullable=False)
    verification_status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    rejection_reason: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    verified_by: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True
    )
    verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    is_available: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    user = relationship("User", back_populates="delivery_partner_profile", foreign_keys=[user_id])
    verifier = relationship("User", foreign_keys=[verified_by])
    orders = relationship("FuelOrder", back_populates="delivery_partner")
    ratings = relationship("Rating", back_populates="delivery_partner", cascade="all, delete-orphan")


class Vehicle(Base):
    """VEHICLE entity (SRS 7.4)."""

    __tablename__ = "vehicles"
    __table_args__ = (
        CheckConstraint("type IN ('car', 'bike')", name="ck_vehicle_type"),
        CheckConstraint("tank_capacity_l > 0", name="ck_vehicle_tank_positive"),
    )

    vehicle_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False, index=True
    )
    type: Mapped[str] = mapped_column(String(20), nullable=False)
    plate_no: Mapped[str] = mapped_column(String(50), nullable=False)
    tank_capacity_l: Mapped[float] = mapped_column(Float, nullable=False)

    owner = relationship("User", back_populates="vehicles")
    fillup_logs = relationship("FillupLog", back_populates="vehicle", cascade="all, delete-orphan")


class FillupLog(Base):
    """FILLUP_LOG entity (SRS 7.4) - read by AI module for refuel estimation."""

    __tablename__ = "fillup_logs"
    __table_args__ = (
        CheckConstraint("litres > 0", name="ck_fillup_litres_positive"),
        CheckConstraint("odometer_km IS NULL OR odometer_km >= 0", name="ck_fillup_odometer_nonneg"),
    )

    fillup_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    vehicle_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("vehicles.vehicle_id", ondelete="CASCADE"), nullable=False, index=True
    )
    station_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("stations.station_id", ondelete="SET NULL"), nullable=True
    )
    grade_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("fuel_grades.grade_id"), nullable=False
    )
    litres: Mapped[float] = mapped_column(Float, nullable=False)
    odometer_km: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    filled_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utc_now)

    vehicle = relationship("Vehicle", back_populates="fillup_logs")
    station = relationship("Station")
    fuel_grade = relationship("FuelGrade")


class PasswordResetToken(Base):
    """Single-use hashed password reset tokens with expiration."""

    __tablename__ = "password_reset_tokens"
    __table_args__ = (
        Index("ix_reset_user_created", "user_id", "created_at"),
    )

    token_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False, index=True
    )
    token_hash: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
    used_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    requested_ip: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utc_now)

    user = relationship("User")


class RevokedToken(Base):
    """Revoked JWT token JTIs tracked until their natural expiration."""

    __tablename__ = "revoked_tokens"

    revoked_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    jti: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False, index=True
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
    revoked_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utc_now)

    user = relationship("User")


class LoginActivity(Base):
    """Audit log of login attempts (without passwords, hashes, or tokens)."""

    __tablename__ = "login_activities"
    __table_args__ = (
        CheckConstraint("status IN ('success', 'failed')", name="ck_login_activity_status"),
        Index("ix_login_activity_user_created", "user_id", "created_at"),
    )

    activity_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True, index=True
    )
    email_identifier: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    failure_reason: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    ip_address: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    user_agent: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utc_now, index=True)

    user = relationship("User")
