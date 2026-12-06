from datetime import timedelta

from app.db.session import utc_now
from app.models.station import Inventory
from tests.conftest import auth_headers, login_admin, register_customer, register_manager_with_station


def test_inventory_validation_and_today_stock_and_stale_marking(client):
    cust_token = register_customer(client)["access_token"]
    mgr_token, _, station_id = register_manager_with_station(client)
    admin_token = login_admin(client)

    # Unverified station cannot update inventory
    unverified_upd = client.put(
        f"/api/manager/stations/{station_id}/inventory",
        headers=auth_headers(mgr_token),
        json={"items": [{"grade": "octane", "current_litres": 500.0, "capacity_litres": 5000.0}]},
    )
    assert unverified_upd.status_code == 403

    # Verify station
    client.post(
        f"/api/admin/stations/{station_id}/verify",
        headers=auth_headers(admin_token),
        json={"decision": "verified"},
    )

    # Reject negative stock (FR-S3)
    neg_resp = client.put(
        f"/api/manager/stations/{station_id}/inventory",
        headers=auth_headers(mgr_token),
        json={"items": [{"grade": "octane", "current_litres": -10.0, "capacity_litres": 5000.0}]},
    )
    assert neg_resp.status_code == 422

    # Reject stock above capacity (FR-S3)
    over_resp = client.put(
        f"/api/manager/stations/{station_id}/inventory",
        headers=auth_headers(mgr_token),
        json={"items": [{"grade": "octane", "current_litres": 6000.0, "capacity_litres": 5000.0}]},
    )
    assert over_resp.status_code == 422

    # Valid update sets today's opening stock and status (FR-S1, FR-C6)
    ok_resp = client.put(
        f"/api/manager/stations/{station_id}/inventory",
        headers=auth_headers(mgr_token),
        json={
            "items": [
                {"grade": "octane", "current_litres": 2000.0, "capacity_litres": 5000.0},
                {"grade": "petrol", "current_litres": 400.0, "capacity_litres": 5000.0},
            ]
        },
    )
    assert ok_resp.status_code == 200

    # Customer views today's stock and system summary (FR-C6, FR-C7)
    detail = client.get(f"/api/stations/{station_id}", headers=auth_headers(cust_token)).json()
    grades_map = {g["grade"]: g for g in detail["grades"]}
    assert grades_map["octane"]["status"] == "Available"
    assert grades_map["octane"]["opening_stock_litres"] == 2000.0
    assert grades_map["octane"]["available_now_litres"] == 2000.0
    assert grades_map["octane"]["is_stale"] is False
    assert grades_map["petrol"]["status"] == "Low"  # 400/5000 = 8% <= 20%
    assert grades_map["diesel"]["status"] == "Unknown"

    summary = client.get("/api/stations/stock-summary", headers=auth_headers(cust_token)).json()
    summary_map = {g["grade"]: g for g in summary["grades"]}
    assert summary_map["octane"]["total_available_litres"] == 2000.0
    assert summary_map["octane"]["stations_with_stock_count"] == 1

    # Simulate stale data (> 6 hours old) -> marked stale & excluded from system summary (FR-C2, FR-C7)
    SessionLocal = client.app.state.testing_session_local
    db = SessionLocal()
    try:
        inv = db.query(Inventory).filter(Inventory.station_id == station_id).all()
        stale_time = utc_now() - timedelta(hours=7)
        for row in inv:
            row.updated_at = stale_time
        db.commit()
    finally:
        db.close()

    detail_stale = client.get(f"/api/stations/{station_id}", headers=auth_headers(cust_token)).json()
    stale_grades = {g["grade"]: g for g in detail_stale["grades"]}
    assert stale_grades["octane"]["is_stale"] is True
    assert stale_grades["octane"]["freshness_label"] == "Unreliable (stale)"

    summary_stale = client.get("/api/stations/stock-summary", headers=auth_headers(cust_token)).json()
    summary_stale_map = {g["grade"]: g for g in summary_stale["grades"]}
    assert summary_stale_map["octane"]["total_available_litres"] == 0.0
    assert summary_stale_map["octane"]["stale_stations_excluded_count"] == 1
