from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password
from app.db.session import utc_now
from app.models.ai_system import AppSetting
from app.models.station import FuelGrade, FuelPrice
from app.models.user import User

DEFAULT_SETTINGS = {
    "alert_threshold_hours": "12",
    "delivery_fee": "60.0",
    "min_order_litres": "1.0",
    "max_order_litres": "10.0",
    "stale_data_hours": "6",
    "low_stock_percentage": "20.0",
}

DEFAULT_FUEL_GRADES = {
    "petrol": 125.0,
    "octane": 130.0,
    "diesel": 109.0,
}


def seed_database(db: Session) -> None:
    """Seed Admin user, fuel grades, initial official prices, and app settings."""
    settings = get_settings()

    # 1. Seed Admin account (Admin accounts are created by seed script, not public registration)
    admin = db.query(User).filter(User.email == settings.DEFAULT_ADMIN_EMAIL).first()
    if not admin:
        admin = User(
            name=settings.DEFAULT_ADMIN_NAME,
            email=settings.DEFAULT_ADMIN_EMAIL,
            phone=settings.DEFAULT_ADMIN_PHONE,
            password_hash=hash_password(settings.DEFAULT_ADMIN_PASSWORD),
            role="admin",
            status="active",
        )
        db.add(admin)
        db.flush()

    # 2. Seed Fuel Grades and initial official Fuel Prices (BDT/litre in Dhaka)
    for grade_name, default_price in DEFAULT_FUEL_GRADES.items():
        grade = db.query(FuelGrade).filter(FuelGrade.name == grade_name).first()
        if not grade:
            grade = FuelGrade(name=grade_name)
            db.add(grade)
            db.flush()

        existing_price = (
            db.query(FuelPrice).filter(FuelPrice.grade_id == grade.grade_id).first()
        )
        if not existing_price:
            db.add(
                FuelPrice(
                    grade_id=grade.grade_id,
                    price_per_litre=default_price,
                    effective_from=utc_now(),
                    set_by=admin.user_id,
                )
            )

    # 3. Seed App Settings
    for key, val in DEFAULT_SETTINGS.items():
        setting = db.query(AppSetting).filter(AppSetting.setting_key == key).first()
        if not setting:
            db.add(
                AppSetting(
                    setting_key=key,
                    setting_value=val,
                    updated_at=utc_now(),
                )
            )

    db.commit()
