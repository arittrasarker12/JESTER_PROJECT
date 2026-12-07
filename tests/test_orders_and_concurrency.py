from tests.conftest import (
    auth_headers,
    login_admin,
    register_customer,
    register_delivery_partner,
    register_manager_with_station,
)


def _setup_verified_station_and_partner(client, initial_octane: float = 20.0):
    admin_token = login_admin(client)
    cust_token = register_customer(client)["access_token"]
    mgr_token, _, station_id = register_manager_with_station(client)
    dp_token, _, partner_id = register_delivery_partner(client)

    client.post(
        f"/api/admin/stations/{station_id}/verify",
        headers=auth_headers(admin_token),
        json={"decision": "verified"},
    )
    client.post(
        f"/api/admin/partners/{partner_id}/verify",
        headers=auth_headers(admin_token),
        json={"decision": "verified"},
    )
    client.patch(
        "/api/delivery/availability",
        headers=auth_headers(dp_token),
        json={"is_available": True},
    )
    client.put(
        f"/api/manager/stations/{station_id}/inventory",
        headers=auth_headers(mgr_token),
        json={"items": [{"grade": "octane", "current_litres": initial_octane, "capacity_litres": 5000.0}]},
    )
    return admin_token, cust_token, mgr_token, dp_token, station_id, partner_id


def test_full_order_and_delivery_lifecycle(client):
    _, cust_token, mgr_token, dp_token, station_id, _ = _setup_verified_station_and_partner(
        client, initial_octane=50.0
    )

    # Order validation rejects out-of-range litres or missing address (FR-O2)
    bad_qty = client.post(
        "/api/orders",
        headers=auth_headers(cust_token),
        json={
            "station_id": station_id,
            "grade": "octane",
            "litres": 25.0,  # > max 10L
            "delivery_address": "House 12, Road 5, Dhanmondi, Dhaka",
        },
    )
    assert bad_qty.status_code == 422

    # Quote shows COD breakdown (FR-O1)
    quote = client.get(
        f"/api/orders/quote?station_id={station_id}&grade=octane&litres=5",
        headers=auth_headers(cust_token),
    )
    assert quote.status_code == 200
    assert quote.json()["payment_method"] == "cash_on_delivery"
    assert quote.json()["total_amount"] == 5 * 130.0 + 60.0

    # Customer places order -> status 'placed'
    place_resp = client.post(
        "/api/orders",
        headers=auth_headers(cust_token),
        json={
            "station_id": station_id,
            "grade": "octane",
            "litres": 5.0,
            "delivery_address": "House 12, Road 5, Dhanmondi, Dhaka",
        },
    )
    assert place_resp.status_code == 201
    order_id = place_resp.json()["order_id"]
    assert place_resp.json()["status"] == "placed"

    # Manager accepts -> status 'accepted', reserves 5L
    acc_resp = client.post(
        f"/api/manager/stations/{station_id}/orders/{order_id}/accept",
        headers=auth_headers(mgr_token),
    )
    assert acc_resp.status_code == 200
    assert acc_resp.json()["status"] == "accepted"

    detail = client.get(f"/api/stations/{station_id}", headers=auth_headers(cust_token)).json()
    oct_stock = [g for g in detail["grades"] if g["grade"] == "octane"][0]
    assert oct_stock["current_litres"] == 50.0
    assert oct_stock["reserved_litres"] == 5.0
    assert oct_stock["available_now_litres"] == 45.0

    # Delivery partner sees request (with customer PII hidden before accepting!) & accepts
    reqs = client.get("/api/delivery/requests", headers=auth_headers(dp_token)).json()
    assert len(reqs) == 1
    assert reqs[0]["customer_phone"] is None
    assert reqs[0]["delivery_address"] is None

    dp_acc = client.post(
        f"/api/delivery/requests/{order_id}/accept",
        headers=auth_headers(dp_token),
    )
    assert dp_acc.status_code == 200
    assert dp_acc.json()["customer_phone"] == "+8801711000001"
    assert dp_acc.json()["delivery_address"] == "House 12, Road 5, Dhanmondi, Dhaka"

    # Cannot mark out_for_delivery before manager marks Ready for pickup (NFR-CR2)
    early_pickup = client.patch(
        f"/api/delivery/orders/{order_id}/status",
        headers=auth_headers(dp_token),
        json={"status": "out_for_delivery"},
    )
    assert early_pickup.status_code == 409

    # Manager marks Ready for pickup -> 'ready'
    ready_resp = client.post(
        f"/api/manager/stations/{station_id}/orders/{order_id}/ready",
        headers=auth_headers(mgr_token),
    )
    assert ready_resp.status_code == 200
    assert ready_resp.json()["status"] == "ready"

    # Partner picks up -> 'out_for_delivery'
    pickup_resp = client.patch(
        f"/api/delivery/orders/{order_id}/status",
        headers=auth_headers(dp_token),
        json={"status": "out_for_delivery"},
    )
    assert pickup_resp.status_code == 200
    assert pickup_resp.json()["status"] == "out_for_delivery"

    # Customer cannot cancel once picked up (FR-O5)
    late_cancel = client.post(
        f"/api/orders/{order_id}/cancel",
        headers=auth_headers(cust_token),
    )
    assert late_cancel.status_code == 409

    # Partner marks delivered -> 'delivered', deducts stock, logs inventory & sales (FR-O6)
    deliv_resp = client.patch(
        f"/api/delivery/orders/{order_id}/status",
        headers=auth_headers(dp_token),
        json={"status": "delivered", "cash_collected": True},
    )
    assert deliv_resp.status_code == 200
    assert deliv_resp.json()["status"] == "delivered"
    assert deliv_resp.json()["cash_collected"] is True

    # Verify inventory deducted & reservation released
    detail_after = client.get(f"/api/stations/{station_id}", headers=auth_headers(cust_token)).json()
    oct_after = [g for g in detail_after["grades"] if g["grade"] == "octane"][0]
    assert oct_after["current_litres"] == 45.0
    assert oct_after["reserved_litres"] == 0.0

    # Verify linked SALES_RECORD created (FR-O6)
    sales = client.get(
        f"/api/manager/stations/{station_id}/sales",
        headers=auth_headers(mgr_token),
    ).json()
    assert len(sales) == 1
    assert sales[0]["order_id"] == order_id
    assert sales[0]["litres_sold"] == 5.0

    # Verify partner history & PII masked after order completion (FR-DP4, NFR-P1)
    hist = client.get("/api/delivery/history", headers=auth_headers(dp_token)).json()
    assert hist["total_completed_deliveries"] == 1
    assert hist["total_litres_delivered"] == 5.0
    assert hist["deliveries"][0]["customer_phone"] is None


def test_reservation_never_exceeds_stock_and_single_partner_claim(client):
    admin_token, cust1_token, mgr_token, dp1_token, station_id, _ = (
        _setup_verified_station_and_partner(client, initial_octane=8.0)
    )
    cust2_token = register_customer(client, email="cust2@example.com")["access_token"]
    dp2_token, _, dp2_id = register_delivery_partner(
        client, email="dp2@example.com", plate_no="DHK-9999", licence_no="DL-2222"
    )
    client.post(
        f"/api/admin/partners/{dp2_id}/verify",
        headers=auth_headers(admin_token),
        json={"decision": "verified"},
    )
    client.patch(
        "/api/delivery/availability",
        headers=auth_headers(dp2_token),
        json={"is_available": True},
    )

    # Two customers each place a 5L order while 8L is available (NFR-CR2)
    o1 = client.post(
        "/api/orders",
        headers=auth_headers(cust1_token),
        json={"station_id": station_id, "grade": "octane", "litres": 5.0, "delivery_address": "Addr 1"},
    ).json()["order_id"]
    o2 = client.post(
        "/api/orders",
        headers=auth_headers(cust2_token),
        json={"station_id": station_id, "grade": "octane", "litres": 5.0, "delivery_address": "Addr 2"},
    ).json()["order_id"]

    # First accept succeeds (reserves 5L); second accept fails because only 3L unreserved remains
    assert (
        client.post(
            f"/api/manager/stations/{station_id}/orders/{o1}/accept",
            headers=auth_headers(mgr_token),
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/manager/stations/{station_id}/orders/{o2}/accept",
            headers=auth_headers(mgr_token),
        ).status_code
        == 409
    )

    # Single partner assignment (NFR-CR2): dp1 accepts, dp2 gets 409 Conflict
    assert (
        client.post(
            f"/api/delivery/requests/{o1}/accept",
            headers=auth_headers(dp1_token),
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/delivery/requests/{o1}/accept",
            headers=auth_headers(dp2_token),
        ).status_code
        == 409
    )


def test_customer_cancel_and_delivery_fail_release_reservation(client):
    _, cust_token, mgr_token, dp_token, station_id, _ = _setup_verified_station_and_partner(
        client, initial_octane=30.0
    )

    # Cancel accepted order releases reserved litres (FR-O5)
    o1 = client.post(
        "/api/orders",
        headers=auth_headers(cust_token),
        json={"station_id": station_id, "grade": "octane", "litres": 6.0, "delivery_address": "Mirpur 10"},
    ).json()["order_id"]
    client.post(f"/api/manager/stations/{station_id}/orders/{o1}/accept", headers=auth_headers(mgr_token))
    cancel_resp = client.post(f"/api/orders/{o1}/cancel", headers=auth_headers(cust_token))
    assert cancel_resp.status_code == 200
    assert cancel_resp.json()["status"] == "cancelled"

    detail = client.get(f"/api/stations/{station_id}", headers=auth_headers(cust_token)).json()
    oct_stock = [g for g in detail["grades"] if g["grade"] == "octane"][0]
    assert oct_stock["reserved_litres"] == 0.0

    # Failed delivery releases reservation without deducting current_litres (FR-DP3 / UC22)
    o2 = client.post(
        "/api/orders",
        headers=auth_headers(cust_token),
        json={"station_id": station_id, "grade": "octane", "litres": 4.0, "delivery_address": "Banani"},
    ).json()["order_id"]
    client.post(f"/api/manager/stations/{station_id}/orders/{o2}/accept", headers=auth_headers(mgr_token))
    client.post(f"/api/delivery/requests/{o2}/accept", headers=auth_headers(dp_token))
    client.post(f"/api/manager/stations/{station_id}/orders/{o2}/ready", headers=auth_headers(mgr_token))
    client.patch(
        f"/api/delivery/orders/{o2}/status",
        headers=auth_headers(dp_token),
        json={"status": "out_for_delivery"},
    )
    fail_resp = client.patch(
        f"/api/delivery/orders/{o2}/status",
        headers=auth_headers(dp_token),
        json={"status": "failed", "reason": "Customer unreachable"},
    )
    assert fail_resp.status_code == 200
    assert fail_resp.json()["status"] == "failed"

    detail2 = client.get(f"/api/stations/{station_id}", headers=auth_headers(cust_token)).json()
    oct_stock2 = [g for g in detail2["grades"] if g["grade"] == "octane"][0]
    assert oct_stock2["current_litres"] == 30.0
    assert oct_stock2["reserved_litres"] == 0.0
