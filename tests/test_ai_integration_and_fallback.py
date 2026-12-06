from datetime import timedelta

from app.ai.interface import register_ai_provider
from app.db.session import utc_now
from app.models.station import FuelGrade, SalesRecord
from tests.conftest import auth_headers, login_admin, register_customer, register_manager_with_station


class _StubExternalAI:
    """Simulated external AI module developed by the AI team member."""

    model_version = "rf-pilot-v1.2"

    def is_model_ready(self) -> bool:
        return True

    def forecast(self, *, station_id, grade, sales_history, start_time, hours=24):
        return [
            {
                "window_start": start_time + timedelta(hours=h),
                "window_end": start_time + timedelta(hours=h + 1),
                "predicted_litres": 50.0,
                "lower": 40.0,
                "upper": 60.0,
            }
            for h in range(hours)
        ]

    def stockout(self, *, station_id, grade, available_litres, hourly_forecasts, start_time):
        hrs = round(available_litres / 50.0, 2)
        return {
            "estimated_hours_remaining": hrs,
            "lower_hours": round(available_litres / 60.0, 2),
            "upper_hours": round(available_litres / 40.0, 2),
            "estimated_stockout_at": start_time + timedelta(hours=hrs),
        }

    def recommend(self, *, customer_lat, customer_lng, grade, candidates):
        ranked = []
        for c in candidates:
            ranked.append(
                {
                    **c,
                    "score": 95.0 if c["available_litres"] > 0 else 10.0,
                    "reasons": ["External AI ranked", f"{c['available_litres']} L available"],
                }
            )
        ranked.sort(key=lambda x: -x["score"])
        return ranked

    def refuel(self, *, vehicle_id, tank_capacity_l, fillups, now):
        return {
            "average_interval_days": 5.0,
            "estimated_days_remaining": 3.0,
            "estimated_next_refuel_at": now + timedelta(days=3),
        }


def test_ai_fallback_and_stockout_alert_and_external_provider(client):
    admin_token = login_admin(client)
    cust_token = register_customer(client)["access_token"]
    mgr_token, mgr_id, station_id = register_manager_with_station(client)

    client.post(
        f"/api/admin/stations/{station_id}/verify",
        headers=auth_headers(admin_token),
        json={"decision": "verified"},
    )

    # Low inventory update (100L octane with default 25 L/hr fallback -> ~4h < 12h threshold) triggers Alert + Notification
    client.put(
        f"/api/manager/stations/{station_id}/inventory",
        headers=auth_headers(mgr_token),
        json={"items": [{"grade": "octane", "current_litres": 100.0, "capacity_litres": 5000.0}]},
    )

    # Without external model or >=14 days history -> Basic estimate (AIR7)
    fc_fallback = client.get(
        f"/api/ai/forecast?station_id={station_id}&grade=octane",
        headers=auth_headers(mgr_token),
    )
    assert fc_fallback.status_code == 200
    assert fc_fallback.json()["label"] == "Basic estimate"
    assert fc_fallback.json()["is_fallback"] is True

    # Check stockout alert was created on dashboard & in-app notification sent (FR-S6)
    dash = client.get(
        f"/api/manager/stations/{station_id}/dashboard",
        headers=auth_headers(mgr_token),
    ).json()
    assert len(dash["alerts"]) == 1
    assert dash["alerts"][0]["type"] == "stock_out_warning"

    notifs = client.get("/api/notifications", headers=auth_headers(mgr_token)).json()
    assert any(n["type"] == "stock_out_alert" for n in notifs)

    # Register external AI provider, but station still has <14 days history -> MUST still use Basic estimate (AIR7)
    register_ai_provider(_StubExternalAI())
    fc_short = client.get(
        f"/api/ai/forecast?station_id={station_id}&grade=octane",
        headers=auth_headers(mgr_token),
    ).json()
    assert fc_short["label"] == "Basic estimate"
    assert fc_short["is_fallback"] is True

    # Seed 15 days of sales history -> external AI module takes over with "Prediction"
    SessionLocal = client.app.state.testing_session_local
    db = SessionLocal()
    try:
        grade_obj = db.query(FuelGrade).filter(FuelGrade.name == "octane").first()
        base = utc_now() - timedelta(days=15)
        for d in range(15):
            start = base + timedelta(days=d)
            db.add(
                SalesRecord(
                    station_id=station_id,
                    grade_id=grade_obj.grade_id,
                    litres_sold=120.0,
                    period_start=start,
                    period_end=start + timedelta(hours=3),
                    recorded_by=mgr_id,
                    is_synthetic=True,
                )
            )
        db.commit()
    finally:
        db.close()

    fc_ext = client.get(
        f"/api/ai/forecast?station_id={station_id}&grade=octane",
        headers=auth_headers(mgr_token),
    ).json()
    assert fc_ext["label"] == "Prediction"
    assert fc_ext["is_fallback"] is False
    assert fc_ext["model_version"] == "rf-pilot-v1.2"

    so_ext = client.get(
        f"/api/ai/stockout?station_id={station_id}&grade=octane",
        headers=auth_headers(mgr_token),
    ).json()
    assert so_ext["label"] == "Prediction"
    assert so_ext["estimated_hours_remaining"] == 2.0

    # Customer recommendations & refuel reminder (>=3 fill-ups required per AIR4)
    rec = client.get(
        "/api/customer/recommendations?lat=23.75&lng=90.38&grade=octane",
        headers=auth_headers(cust_token),
    ).json()
    assert len(rec["recommendations"]) == 1
    assert rec["recommendations"][0]["label"] == "Prediction"

    veh = client.post(
        "/api/customer/vehicles",
        headers=auth_headers(cust_token),
        json={"type": "bike", "plate_no": "DHK-1122", "tank_capacity_l": 12.0},
    ).json()

    # < 3 fillups -> not eligible
    rem_2 = client.get(
        f"/api/customer/vehicles/{veh['vehicle_id']}/refuel-reminder",
        headers=auth_headers(cust_token),
    ).json()
    assert rem_2["eligible"] is False

    # Log 3 fillups -> eligible
    for i in range(3):
        client.post(
            "/api/customer/fillups",
            headers=auth_headers(cust_token),
            json={
                "vehicle_id": veh["vehicle_id"],
                "station_id": station_id,
                "grade": "octane",
                "litres": 8.0,
                "odometer_km": 1000.0 + i * 200.0,
                "filled_at": (utc_now() - timedelta(days=(10 - i * 4))).isoformat(),
            },
        )
    rem_3 = client.get(
        f"/api/customer/vehicles/{veh['vehicle_id']}/refuel-reminder",
        headers=auth_headers(cust_token),
    ).json()
    assert rem_3["eligible"] is True
    assert rem_3["label"] == "Prediction"
