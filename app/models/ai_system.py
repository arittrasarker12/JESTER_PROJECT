from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, CheckConstraint, DateTime, Float, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base, utc_now


class Prediction(Base):
    """PREDICTION entity (SRS 7.4) - AI forecasts stored with model_version & label."""

    __tablename__ = "predictions"

    prediction_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    station_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("stations.station_id", ondelete="CASCADE"), nullable=False, index=True
    )
    grade_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("fuel_grades.grade_id"), nullable=False
    )
    window_start: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    window_end: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    predicted_litres: Mapped[float] = mapped_column(Float, nullable=False)
    lower: Mapped[float] = mapped_column(Float, nullable=False)
    upper: Mapped[float] = mapped_column(Float, nullable=False)
    model_version: Mapped[str] = mapped_column(String(80), nullable=False)
    label: Mapped[str] = mapped_column(String(40), nullable=False, default="Prediction")
    generated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utc_now)

    station = relationship("Station", back_populates="predictions")
    fuel_grade = relationship("FuelGrade")


class Alert(Base):
    """ALERT entity (SRS 7.4) - stock-out warnings when time-to-stock-out < threshold."""

    __tablename__ = "alerts"

    alert_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    station_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("stations.station_id", ondelete="CASCADE"), nullable=False, index=True
    )
    grade_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("fuel_grades.grade_id"), nullable=False
    )
    type: Mapped[str] = mapped_column(String(50), nullable=False)
    message: Mapped[str] = mapped_column(String(500), nullable=False)
    predicted_hours_remaining: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utc_now)
    acknowledged: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    station = relationship("Station", back_populates="alerts")
    fuel_grade = relationship("FuelGrade")


class Rating(Base):
    """RATING entity (SRS 7.4 + Delivery Partner extension) - 1 to 5 score + optional comment."""

    __tablename__ = "ratings"
    __table_args__ = (
        CheckConstraint("score >= 1 AND score <= 5", name="ck_rating_score_1_5"),
        CheckConstraint(
            "rating_type IN ('station', 'delivery_partner')",
            name="ck_rating_type",
        ),
        CheckConstraint(
            "(rating_type = 'station' AND station_id IS NOT NULL AND partner_id IS NULL AND order_id IS NULL) "
            "OR (rating_type = 'delivery_partner' AND partner_id IS NOT NULL AND order_id IS NOT NULL AND station_id IS NULL)",
            name="ck_rating_target_consistency",
        ),
    )

    rating_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False
    )
    station_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("stations.station_id", ondelete="CASCADE"), nullable=True, index=True
    )
    partner_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("delivery_partners.partner_id", ondelete="CASCADE"), nullable=True, index=True
    )
    order_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("fuel_orders.order_id", ondelete="CASCADE"), nullable=True, unique=True
    )
    rating_type: Mapped[str] = mapped_column(String(30), nullable=False, default="station")
    score: Mapped[int] = mapped_column(Integer, nullable=False)
    comment: Mapped[Optional[str]] = mapped_column(String(1000), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utc_now)
    updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    user = relationship("User", back_populates="ratings")
    station = relationship("Station", back_populates="ratings")
    delivery_partner = relationship("DeliveryPartner", back_populates="ratings")
    order = relationship("FuelOrder", back_populates="delivery_rating")


class Notification(Base):
    """NOTIFICATION entity (SRS 7.4) - in-app notifications."""

    __tablename__ = "notifications"

    notification_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False, index=True
    )
    type: Mapped[str] = mapped_column(String(50), nullable=False)
    message: Mapped[str] = mapped_column(String(500), nullable=False)
    is_read: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utc_now)

    user = relationship("User", back_populates="notifications")


class AppSetting(Base):
    """APP_SETTING entity (SRS 7.4) - Admin-managed key-value settings."""

    __tablename__ = "app_settings"

    setting_key: Mapped[str] = mapped_column(String(80), primary_key=True)
    setting_value: Mapped[str] = mapped_column(String(255), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utc_now)
