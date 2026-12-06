from datetime import timedelta

from app.core.security import create_access_token
from tests.conftest import (
    auth_headers,
    login_admin,
    register_customer,
    register_delivery_partner,
    register_manager_with_station,
)


def test_public_registration_blocks_admin_role(client):
    resp = client.post(
        "/api/auth/register",
        json={
            "name": "Fake Admin",
            "email": "fakeadmin@example.com",
            "phone": "+8801700000099",
            "password": "Password123",
            "role": "admin",
        },
    )
    assert resp.status_code == 422


def test_registration_login_and_jwt_expiry(client):
    cust = register_customer(client)
    assert cust["expires_in_minutes"] == 30
    assert cust["user"]["role"] == "customer"

    # Login succeeds
    login_resp = client.post(
        "/api/auth/login",
        json={"email": "cust1@example.com", "password": "Pass@1234"},
    )
    assert login_resp.status_code == 200
    token = login_resp.json()["access_token"]

    me_resp = client.get("/api/auth/me", headers=auth_headers(token))
    assert me_resp.status_code == 200
    assert me_resp.json()["user"]["email"] == "cust1@example.com"

    # Expired token rejected (NFR-S5)
    expired = create_access_token(
        user_id=cust["user"]["user_id"],
        role="customer",
        expires_delta=timedelta(minutes=-1),
    )
    expired_resp = client.get("/api/auth/me", headers=auth_headers(expired))
    assert expired_resp.status_code == 401


def test_rbac_enforcement_across_all_roles(client):
    cust_token = register_customer(client)["access_token"]
    mgr_token, _, station_id = register_manager_with_station(client)
    dp_token, _, partner_id = register_delivery_partner(client)
    admin_token = login_admin(client)

    # Customer cannot access manager, delivery, or admin endpoints
    assert client.get("/api/manager/stations", headers=auth_headers(cust_token)).status_code == 403
    assert client.get("/api/delivery/requests", headers=auth_headers(cust_token)).status_code == 403
    assert client.get("/api/admin/dashboard", headers=auth_headers(cust_token)).status_code == 403

    # Manager cannot set prices (FR-S5) or access admin
    assert (
        client.put(
            "/api/admin/prices",
            headers=auth_headers(mgr_token),
            json={"grade": "octane", "price_per_litre": 140.0},
        ).status_code
        == 403
    )

    # Manager cannot access another manager's station (NFR-S3)
    mgr2_token, _, _ = register_manager_with_station(
        client, email="mgr2@example.com", license_no="LIC-DHK-002"
    )
    assert (
        client.get(
            f"/api/manager/stations/{station_id}/dashboard",
            headers=auth_headers(mgr2_token),
        ).status_code
        == 403
    )

    # Unverified station is hidden from customer (FR-A3)
    list_before = client.get("/api/stations", headers=auth_headers(cust_token))
    assert list_before.status_code == 200
    assert len(list_before.json()) == 0
    assert client.get(f"/api/stations/{station_id}", headers=auth_headers(cust_token)).status_code == 404

    # Unverified delivery partner cannot receive/view requests (FR-A3)
    assert client.get("/api/delivery/requests", headers=auth_headers(dp_token)).status_code == 403
    assert (
        client.patch(
            "/api/delivery/availability",
            headers=auth_headers(dp_token),
            json={"is_available": True},
        ).status_code
        == 403
    )

    # Admin verifies station and partner (recording reviewer & date per NFR-S4)
    v_st = client.post(
        f"/api/admin/stations/{station_id}/verify",
        headers=auth_headers(admin_token),
        json={"decision": "verified"},
    )
    assert v_st.status_code == 200
    assert v_st.json()["verification_status"] == "verified"
    assert v_st.json()["verified_at"] is not None

    v_dp = client.post(
        f"/api/admin/partners/{partner_id}/verify",
        headers=auth_headers(admin_token),
        json={"decision": "verified"},
    )
    assert v_dp.status_code == 200
    assert v_dp.json()["verification_status"] == "verified"
    assert v_dp.json()["verified_by"] is not None

    # Verified station now visible to customer
    list_after = client.get("/api/stations", headers=auth_headers(cust_token))
    assert len(list_after.json()) == 1
