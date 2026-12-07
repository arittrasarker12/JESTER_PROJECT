from datetime import timedelta

import pytest
from sqlalchemy import create_engine, event, inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from app.core.security import hash_password
from app.db.init_db import init_db
from app.db.session import utc_now
from app.models import (
    Alert,
    AppSetting,
    DeliveryPartner,
    FillupLog,
    FuelGrade,
    FuelOrder,
    FuelPrice,
    Inventory,
    InventoryLog,
    Notification,
    Prediction,
    Rating,
    SalesRecord,
    Station,
    User,
    Vehicle,
)

EXPECTED_SRS_TABLES = {
    "users",
    "stations",
    "fuel_grades",
    "fuel_prices",
    "inventories",
    "inventory_logs",
    "sales_records",
    "vehicles",
    "fillup_logs",
    "predictions",
    "alerts",
    "ratings",
    "notifications",
    "delivery_partners",
    "fuel_orders",
    "app_settings",
}


def _make_sqlite_engine(db_path):
    eng = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(eng, "connect")
    def _pragmas(dbapi_conn, _conn_record):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON;")
        cur.close()

    return eng


def test_all_16_srs_tables_and_sample_data_init(tmp_path):
    db_file = tmp_path / "srs_db.db"
    eng = _make_sqlite_engine(db_file)
    try:
        summary = init_db(target_engine=eng, with_sample_data=True)
        # Running init_db again must be idempotent and preserve records
        summary2 = init_db(target_engine=eng, with_sample_data=True)
        assert summary == summary2

        insp = inspect(eng)
        tables = set(insp.get_table_names())
        assert EXPECTED_SRS_TABLES.issubset(tables)

        SessionCls = sessionmaker(bind=eng)
        db = SessionCls()
        try:
            # Verify all 16 entities have populated sample data
            assert db.query(User).count() >= 7
            assert db.query(Station).count() >= 4
            assert db.query(FuelGrade).count() == 3
            assert db.query(FuelPrice).count() >= 3
            assert db.query(Inventory).count() >= 9
            assert db.query(InventoryLog).count() >= 9
            assert db.query(SalesRecord).count() >= 135  # 3 stations * 3 grades * 15 days
            assert db.query(Vehicle).count() >= 2
            assert db.query(FillupLog).count() >= 4
            assert db.query(Prediction).count() >= 1
            assert db.query(Alert).count() >= 1
            assert db.query(Rating).count() >= 2
            assert db.query(Notification).count() >= 1
            assert db.query(DeliveryPartner).count() >= 2
            assert db.query(FuelOrder).count() >= 1
            assert db.query(AppSetting).count() >= 6

            # Verify 1:N, 1:1, and M:N ORM relationships
            verified_station = (
                db.query(Station)
                .filter(Station.verification_status == "verified")
                .first()
            )
            assert verified_station is not None
            assert verified_station.manager is not None
            assert len(verified_station.fuel_grades) == 3  # M:N via inventories

            octane = db.query(FuelGrade).filter(FuelGrade.name == "octane").first()
            assert len(octane.stations) == 3  # M:N reverse

            dp = db.query(DeliveryPartner).first()
            assert dp.user.delivery_partner_profile.partner_id == dp.partner_id  # 1:1

            order = db.query(FuelOrder).first()
            assert order.sales_record is not None  # 1:0..1
            assert order.delivery_rating is not None  # 1:0..1
        finally:
            db.close()
    finally:
        eng.dispose()


def test_database_constraints_and_crud_operations(tmp_path):
    db_file = tmp_path / "constraints.db"
    eng = _make_sqlite_engine(db_file)
    try:
        init_db(target_engine=eng, with_sample_data=False)
        SessionCls = sessionmaker(bind=eng)
        db = SessionCls()
        try:
            # Create manager + customer + station + grade
            mgr = User(
                name="Mgr Test",
                email="mgr_db@example.com",
                phone="+8801700001",
                password_hash=hash_password("Pass@123"),
                role="manager",
            )
            cust = User(
                name="Cust Test",
                email="cust_db@example.com",
                phone="+8801700002",
                password_hash=hash_password("Pass@123"),
                role="customer",
            )
            db.add_all([mgr, cust])
            db.flush()

            station = Station(
                manager_id=mgr.user_id,
                name="DB Test Pump",
                address="Dhaka",
                latitude=23.75,
                longitude=90.38,
                license_no="LIC-DB-01",
                verification_status="verified",
            )
            db.add(station)
            db.commit()
            octane = db.query(FuelGrade).filter(FuelGrade.name == "octane").first()

            # 1. Unique email constraint
            db.add(
                User(
                    name="Dup Email",
                    email="mgr_db@example.com",
                    phone="+8801700003",
                    password_hash="h",
                    role="customer",
                )
            )
            with pytest.raises(IntegrityError):
                db.flush()
            db.rollback()

            # Re-fetch after rollback
            mgr = db.query(User).filter(User.email == "mgr_db@example.com").first()
            station = db.query(Station).filter(Station.license_no == "LIC-DB-01").first()
            octane = db.query(FuelGrade).filter(FuelGrade.name == "octane").first()

            # 2. Invalid user role rejected
            db.add(
                User(
                    name="Bad Role",
                    email="badrole@example.com",
                    phone="+8801700004",
                    password_hash="h",
                    role="superadmin",
                )
            )
            with pytest.raises(IntegrityError):
                db.flush()
            db.rollback()

            # 3. NOT NULL field enforcement
            db.add(
                User(
                    name=None,  # type: ignore[arg-type]
                    email="noname@example.com",
                    phone="+8801700005",
                    password_hash="h",
                    role="customer",
                )
            )
            with pytest.raises(IntegrityError):
                db.flush()
            db.rollback()

            station = db.query(Station).filter(Station.license_no == "LIC-DB-01").first()
            octane = db.query(FuelGrade).filter(FuelGrade.name == "octane").first()

            # 4. Negative stock rejected
            db.add(
                Inventory(
                    station_id=station.station_id,
                    grade_id=octane.grade_id,
                    current_litres=-5.0,
                    reserved_litres=0.0,
                    capacity_litres=1000.0,
                )
            )
            with pytest.raises(IntegrityError):
                db.flush()
            db.rollback()

            # 5. Current stock > capacity rejected
            db.add(
                Inventory(
                    station_id=station.station_id,
                    grade_id=octane.grade_id,
                    current_litres=1500.0,
                    reserved_litres=0.0,
                    capacity_litres=1000.0,
                )
            )
            with pytest.raises(IntegrityError):
                db.flush()
            db.rollback()

            # 6. Reserved > current stock rejected
            db.add(
                Inventory(
                    station_id=station.station_id,
                    grade_id=octane.grade_id,
                    current_litres=100.0,
                    reserved_litres=150.0,
                    capacity_litres=1000.0,
                )
            )
            with pytest.raises(IntegrityError):
                db.flush()
            db.rollback()

            # 7. Invalid order status rejected
            cust = db.query(User).filter(User.email == "cust_db@example.com").first()
            db.add(
                FuelOrder(
                    customer_id=cust.user_id,
                    station_id=station.station_id,
                    grade_id=octane.grade_id,
                    litres=5.0,
                    price_per_litre=130.0,
                    delivery_fee=60.0,
                    total_amount=710.0,
                    payment_method="cash_on_delivery",
                    delivery_address="Dhaka",
                    status="shipped_invalid",
                )
            )
            with pytest.raises(IntegrityError):
                db.flush()
            db.rollback()

            # 8. CRUD & historical preservation (FUEL_PRICE, INVENTORY_LOG, SALES_RECORD, APP_SETTING)
            mgr = db.query(User).filter(User.email == "mgr_db@example.com").first()
            station = db.query(Station).filter(Station.license_no == "LIC-DB-01").first()
            octane = db.query(FuelGrade).filter(FuelGrade.name == "octane").first()

            inv = Inventory(
                station_id=station.station_id,
                grade_id=octane.grade_id,
                opening_litres=800.0,
                opening_date=utc_now().date(),
                current_litres=800.0,
                reserved_litres=0.0,
                capacity_litres=5000.0,
                updated_by=mgr.user_id,
            )
            db.add(inv)
            db.flush()

            # Update inventory & preserve log history
            inv.current_litres = 750.0
            db.add(
                InventoryLog(
                    station_id=station.station_id,
                    grade_id=octane.grade_id,
                    litres=800.0,
                    recorded_at=utc_now() - timedelta(hours=1),
                    recorded_by=mgr.user_id,
                )
            )
            db.add(
                InventoryLog(
                    station_id=station.station_id,
                    grade_id=octane.grade_id,
                    litres=750.0,
                    recorded_at=utc_now(),
                    recorded_by=mgr.user_id,
                )
            )
            db.add(
                FuelPrice(
                    grade_id=octane.grade_id,
                    price_per_litre=132.0,
                    effective_from=utc_now(),
                    set_by=mgr.user_id,
                )
            )
            db.commit()

            assert (
                db.query(InventoryLog)
                .filter(InventoryLog.station_id == station.station_id)
                .count()
                == 2
            )
            assert (
                db.query(FuelPrice)
                .filter(FuelPrice.grade_id == octane.grade_id)
                .count()
                == 2
            )
        finally:
            db.close()
    finally:
        eng.dispose()
