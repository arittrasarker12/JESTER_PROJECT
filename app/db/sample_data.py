import os
from datetime import timedelta

from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.db.seed import seed_database
from app.db.session import utc_now
from app.models.ai_system import Alert, Notification, Prediction, Rating
from app.models.order import FuelOrder
from app.models.station import (
    FuelGrade,
    FuelPrice,
    Inventory,
    InventoryLog,
    SalesRecord,
    Station,
)
from app.models.user import DeliveryPartner, FillupLog, User, Vehicle


def _get_or_create_user(
    db: Session,
    *,
    name: str,
    email: str,
    phone: str,
    password_hash: str,
    role: str,
) -> User:
    user = db.query(User).filter(User.email == email).first()
    if user:
        return user
    user = User(
        name=name,
        email=email,
        phone=phone,
        password_hash=password_hash,
        role=role,
        status="active",
        created_at=utc_now(),
    )
    db.add(user)
    db.flush()
    return user


def seed_sample_data(db: Session) -> dict[str, int]:
    """Idempotently populate pilot sample records across all 16 SRS entities for testing."""
    seed_database(db)
    now = utc_now()
    today = now.date()

    sample_password = os.getenv("SMARTFUEL_SAMPLE_PASSWORD", "Demo@12345")
    pw_hash = hash_password(sample_password)

    admin = db.query(User).filter(User.role == "admin").first()
    assert admin is not None

    # 1. Sample Users (2 customers, 2 managers, 2 delivery partners)
    cust1 = _get_or_create_user(
        db,
        name="Rafi Ahmed",
        email="rafi.driver@smartfuel.com",
        phone="+8801711000101",
        password_hash=pw_hash,
        role="customer",
    )
    cust2 = _get_or_create_user(
        db,
        name="Sadia Rahman",
        email="sadia.rider@smartfuel.com",
        phone="+8801711000102",
        password_hash=pw_hash,
        role="customer",
    )
    mgr1 = _get_or_create_user(
        db,
        name="Karim Uddin",
        email="karim.manager@smartfuel.com",
        phone="+8801711000201",
        password_hash=pw_hash,
        role="manager",
    )
    mgr2 = _get_or_create_user(
        db,
        name="Tariqul Islam",
        email="tariq.manager@smartfuel.com",
        phone="+8801711000202",
        password_hash=pw_hash,
        role="manager",
    )
    dp1_user = _get_or_create_user(
        db,
        name="Hasan Mia",
        email="hasan.dp@smartfuel.com",
        phone="+8801711000301",
        password_hash=pw_hash,
        role="delivery_partner",
    )
    dp2_user = _get_or_create_user(
        db,
        name="Kabir Hossain",
        email="kabir.dp@smartfuel.com",
        phone="+8801711000302",
        password_hash=pw_hash,
        role="delivery_partner",
    )

    # 2. Delivery Partners (1 verified + available, 1 pending)
    dp1 = db.query(DeliveryPartner).filter(DeliveryPartner.user_id == dp1_user.user_id).first()
    if not dp1:
        dp1 = DeliveryPartner(
            user_id=dp1_user.user_id,
            vehicle_type="motorcycle",
            plate_no="DHK-METRO-HA-1122",
            licence_no="DL-DHK-1001",
            verification_status="verified",
            verified_by=admin.user_id,
            verified_at=now - timedelta(days=10),
            is_available=True,
        )
        db.add(dp1)
        db.flush()

    dp2 = db.query(DeliveryPartner).filter(DeliveryPartner.user_id == dp2_user.user_id).first()
    if not dp2:
        dp2 = DeliveryPartner(
            user_id=dp2_user.user_id,
            vehicle_type="bike",
            plate_no="DHK-METRO-KA-3344",
            licence_no="DL-DHK-1002",
            verification_status="pending",
            is_available=False,
        )
        db.add(dp2)
        db.flush()

    # 3. Pilot Stations in Dhaka (3 verified, 1 pending)
    station_specs = [
        (mgr1.user_id, "Dhanmondi Fuel Point", "Road 27, Dhanmondi, Dhaka", 23.7465, 90.3760, "LIC-DHK-101", "verified"),
        (mgr1.user_id, "Gulshan Energy Hub", "Gulshan Avenue, Dhaka", 23.7925, 90.4078, "LIC-DHK-102", "verified"),
        (mgr2.user_id, "Banani Express Pump", "Road 11, Banani, Dhaka", 23.7937, 90.4066, "LIC-DHK-103", "verified"),
        (mgr2.user_id, "Mirpur New Station", "Section 10, Mirpur, Dhaka", 23.8069, 90.3687, "LIC-DHK-104", "pending"),
    ]
    stations: list[Station] = []
    for m_id, s_name, s_addr, lat, lng, lic, v_stat in station_specs:
        st = db.query(Station).filter(Station.license_no == lic).first()
        if not st:
            st = Station(
                manager_id=m_id,
                name=s_name,
                address=s_addr,
                latitude=lat,
                longitude=lng,
                license_no=lic,
                offers_delivery=True,
                verification_status=v_stat,
                verified_by=admin.user_id if v_stat == "verified" else None,
                verified_at=(now - timedelta(days=15)) if v_stat == "verified" else None,
                created_at=now - timedelta(days=16),
            )
            db.add(st)
            db.flush()
        stations.append(st)

    grades = {g.name: g for g in db.query(FuelGrade).all()}
    verified_stations = [s for s in stations if s.verification_status == "verified"]

    # 4. Inventory + InventoryLog + Historical SalesRecord (15 days synthetic history for AI)
    stock_levels = {"petrol": 2800.0, "octane": 3200.0, "diesel": 950.0}
    for st in verified_stations:
        for g_name, grade in grades.items():
            inv = (
                db.query(Inventory)
                .filter(Inventory.station_id == st.station_id, Inventory.grade_id == grade.grade_id)
                .first()
            )
            if not inv:
                litres = stock_levels[g_name]
                inv = Inventory(
                    station_id=st.station_id,
                    grade_id=grade.grade_id,
                    opening_litres=litres + 200.0,
                    opening_date=today,
                    current_litres=litres,
                    reserved_litres=0.0,
                    capacity_litres=5000.0,
                    updated_at=now,
                    updated_by=st.manager_id,
                )
                db.add(inv)

                db.add(
                    InventoryLog(
                        station_id=st.station_id,
                        grade_id=grade.grade_id,
                        litres=litres,
                        recorded_at=now,
                        recorded_by=st.manager_id,
                    )
                )

        # Seed 15 days of synthetic hourly/daily history if none exists yet for AI forecasting
        has_sales = db.query(SalesRecord).filter(SalesRecord.station_id == st.station_id).first()
        if not has_sales:
            for day_offset in range(15, 0, -1):
                day_start = (now - timedelta(days=day_offset)).replace(hour=9, minute=0, second=0, microsecond=0)
                for g_name, grade in grades.items():
                    sold = 140.0 if g_name == "octane" else (110.0 if g_name == "petrol" else 160.0)
                    db.add(
                        SalesRecord(
                            station_id=st.station_id,
                            grade_id=grade.grade_id,
                            litres_sold=sold,
                            period_start=day_start,
                            period_end=day_start + timedelta(hours=3),
                            recorded_by=st.manager_id,
                            is_synthetic=True,
                            order_id=None,
                        )
                    )

    # 5. Customer Vehicles & FillupLogs (4 fillups on car for AI refuel estimator)
    car = db.query(Vehicle).filter(Vehicle.owner_id == cust1.user_id, Vehicle.plate_no == "DHK-GA-2040").first()
    if not car:
        car = Vehicle(
            owner_id=cust1.user_id,
            type="car",
            plate_no="DHK-GA-2040",
            tank_capacity_l=45.0,
        )
        db.add(car)
        db.flush()
        for idx in range(4):
            db.add(
                FillupLog(
                    vehicle_id=car.vehicle_id,
                    station_id=verified_stations[0].station_id,
                    grade_id=grades["octane"].grade_id,
                    litres=28.0,
                    odometer_km=12000.0 + idx * 320.0,
                    filled_at=now - timedelta(days=(18 - idx * 5)),
                )
            )

    bike = db.query(Vehicle).filter(Vehicle.owner_id == cust2.user_id, Vehicle.plate_no == "DHK-LA-7788").first()
    if not bike:
        bike = Vehicle(
            owner_id=cust2.user_id,
            type="bike",
            plate_no="DHK-LA-7788",
            tank_capacity_l=12.0,
        )
        db.add(bike)
        db.flush()

    # 6. Sample Delivered Order + Linked SalesRecord + Ratings + Prediction + Alert + Notification
    if db.query(FuelOrder).count() == 0:
        octane_price = (
            db.query(FuelPrice)
            .filter(FuelPrice.grade_id == grades["octane"].grade_id)
            .order_by(FuelPrice.effective_from.desc())
            .first()
        )
        ppl = octane_price.price_per_litre if octane_price else 130.0
        delivered_order = FuelOrder(
            customer_id=cust1.user_id,
            station_id=verified_stations[0].station_id,
            grade_id=grades["octane"].grade_id,
            partner_id=dp1.partner_id,
            litres=5.0,
            price_per_litre=ppl,
            delivery_fee=60.0,
            total_amount=round(5.0 * ppl + 60.0, 2),
            payment_method="cash_on_delivery",
            delivery_address="House 14, Road 6, Dhanmondi, Dhaka",
            latitude=23.748,
            longitude=90.375,
            status="delivered",
            cash_collected=True,
            placed_at=now - timedelta(hours=3),
            accepted_at=now - timedelta(hours=2, minutes=50),
            ready_at=now - timedelta(hours=2, minutes=40),
            picked_up_at=now - timedelta(hours=2, minutes=30),
            delivered_at=now - timedelta(hours=2),
        )
        db.add(delivered_order)
        db.flush()

        db.add(
            SalesRecord(
                station_id=verified_stations[0].station_id,
                grade_id=grades["octane"].grade_id,
                litres_sold=5.0,
                period_start=delivered_order.placed_at,
                period_end=delivered_order.delivered_at or now,
                recorded_by=verified_stations[0].manager_id,
                is_synthetic=False,
                order_id=delivered_order.order_id,
            )
        )
        db.add(
            Rating(
                user_id=cust1.user_id,
                station_id=verified_stations[0].station_id,
                partner_id=None,
                order_id=None,
                rating_type="station",
                score=5,
                comment="Accurate fuel availability and fast service.",
                created_at=now - timedelta(hours=1),
            )
        )
        db.add(
            Rating(
                user_id=cust1.user_id,
                station_id=None,
                partner_id=dp1.partner_id,
                order_id=delivered_order.order_id,
                rating_type="delivery_partner",
                score=5,
                comment="Delivered quickly and politely.",
                created_at=now - timedelta(minutes=50),
            )
        )
        db.add(
            Prediction(
                station_id=verified_stations[0].station_id,
                grade_id=grades["octane"].grade_id,
                window_start=now.replace(minute=0, second=0, microsecond=0),
                window_end=now.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1),
                predicted_litres=42.5,
                lower=32.0,
                upper=53.0,
                model_version="fallback-basic-v1",
                label="Basic estimate",
                generated_at=now,
            )
        )
        db.add(
            Alert(
                station_id=verified_stations[0].station_id,
                grade_id=grades["diesel"].grade_id,
                type="stock_out_warning",
                message="Basic estimate: Dhanmondi Fuel Point (diesel) approaching low stock threshold.",
                predicted_hours_remaining=10.5,
                created_at=now,
                acknowledged=False,
            )
        )
        db.add(
            Notification(
                user_id=cust1.user_id,
                type="order_delivered",
                message=f"Your sample order #{delivered_order.order_id} was delivered.",
                is_read=False,
                created_at=now - timedelta(hours=2),
            )
        )

    db.commit()
    return {
        "users": db.query(User).count(),
        "stations": db.query(Station).count(),
        "inventories": db.query(Inventory).count(),
        "sales_records": db.query(SalesRecord).count(),
        "orders": db.query(FuelOrder).count(),
    }
