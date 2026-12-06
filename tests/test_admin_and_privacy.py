from app.models.order import FuelOrder
from tests.conftest import (
    auth_headers,
    login_admin,
    register_customer,
    register_delivery_partner,
    register_manager_with_station,
)


def test_admin_settings_prices_and_partner_deactivation(client):
    admin_token = login_admin(client)
    dp_token, _, partner_id = register_delivery_partner(client)

    # Admin updates official octane price & delivery fee (FR-D2)
    p_resp = client.put(
        "/api/admin/prices",
        headers=auth_headers(admin_token),
        json={"grade": "octane", "price_per_litre": 135.0},
    )
    assert p_resp.status_code == 200
    assert p_resp.json()["price_per_litre"] == 135.0

    s_resp = client.put(
        "/api/admin/settings",
        headers=auth_headers(admin_token),
        json={"delivery_fee": 75.0, "min_order_litres": 2.0, "max_order_litres": 15.0},
    )
    assert s_resp.status_code == 200

    # Admin deactivates delivery partner -> token immediately blocked (FR-D3)
    deact = client.post(
        f"/api/admin/partners/{partner_id}/deactivate",
        headers=auth_headers(admin_token),
    )
    assert deact.status_code == 200
    assert deact.json()["user_status"] == "inactive"

    blocked = client.get("/api/auth/me", headers=auth_headers(dp_token))
    assert blocked.status_code == 403


def test_account_deletion_anonymizes_orders_and_deletes_personal_data(client):
    admin_token = login_admin(client)
    cust_token = register_customer(client)["access_token"]
    mgr_token, _, station_id = register_manager_with_station(client)

    client.post(
        f"/api/admin/stations/{station_id}/verify",
        headers=auth_headers(admin_token),
        json={"decision": "verified"},
    )
    client.put(
        f"/api/manager/stations/{station_id}/inventory",
        headers=auth_headers(mgr_token),
        json={"items": [{"grade": "octane", "current_litres": 500.0, "capacity_litres": 5000.0}]},
    )

    # Customer adds vehicle, rating, and places an order
    client.post(
        "/api/customer/vehicles",
        headers=auth_headers(cust_token),
        json={"type": "car", "plate_no": "DHK-GA-4455", "tank_capacity_l": 45.0},
    )
    client.post(
        f"/api/stations/{station_id}/ratings",
        headers=auth_headers(cust_token),
        json={"score": 5, "comment": "Great service"},
    )
    order_id = client.post(
        "/api/orders",
        headers=auth_headers(cust_token),
        json={
            "station_id": station_id,
            "grade": "octane",
            "litres": 5.0,
            "delivery_address": "Secret Home Address, Dhaka",
        },
    ).json()["order_id"]

    # Delete account (NFR-P1)
    del_resp = client.delete("/api/auth/me", headers=auth_headers(cust_token))
    assert del_resp.status_code == 200

    # Token no longer valid
    assert client.get("/api/auth/me", headers=auth_headers(cust_token)).status_code == 401

    # Order is kept in DB but anonymized (no customer_id or delivery_address)
    SessionLocal = client.app.state.testing_session_local
    db = SessionLocal()
    try:
        ord_row = db.query(FuelOrder).filter(FuelOrder.order_id == order_id).first()
        assert ord_row is not None
        assert ord_row.customer_id is None
        assert ord_row.delivery_address is None
        assert ord_row.status == "cancelled"
    finally:
        db.close()
