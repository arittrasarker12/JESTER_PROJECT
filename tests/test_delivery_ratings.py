from sqlalchemy import create_engine, inspect, text

from app.db.migrate import run_migrations
from tests.conftest import (
    auth_headers,
    login_admin,
    register_customer,
    register_delivery_partner,
    register_manager_with_station,
)


def _create_and_deliver_order(
    client,
    *,
    cust_token: str,
    mgr_token: str,
    dp_token: str,
    station_id: int,
    litres: float = 4.0,
) -> int:
    order_id = client.post(
        "/api/orders",
        headers=auth_headers(cust_token),
        json={
            "station_id": station_id,
            "grade": "octane",
            "litres": litres,
            "delivery_address": "Road 10, Dhanmondi, Dhaka",
        },
    ).json()["order_id"]

    assert (
        client.post(
            f"/api/manager/stations/{station_id}/orders/{order_id}/accept",
            headers=auth_headers(mgr_token),
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/delivery/requests/{order_id}/accept",
            headers=auth_headers(dp_token),
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/manager/stations/{station_id}/orders/{order_id}/ready",
            headers=auth_headers(mgr_token),
        ).status_code
        == 200
    )
    assert (
        client.patch(
            f"/api/delivery/orders/{order_id}/status",
            headers=auth_headers(dp_token),
            json={"status": "out_for_delivery"},
        ).status_code
        == 200
    )
    assert (
        client.patch(
            f"/api/delivery/orders/{order_id}/status",
            headers=auth_headers(dp_token),
            json={"status": "delivered", "cash_collected": True},
        ).status_code
        == 200
    )
    return order_id


def _setup_actors(client):
    admin_token = login_admin(client)
    cust1_token = register_customer(client, email="rate_c1@example.com", name="Customer One")["access_token"]
    cust2_token = register_customer(client, email="rate_c2@example.com", name="Customer Two")["access_token"]
    mgr_token, _, station_id = register_manager_with_station(client, email="rate_mgr@example.com", license_no="LIC-RATE-1")
    dp1_token, _, dp1_id = register_delivery_partner(
        client, email="rate_dp1@example.com", plate_no="DHK-R1", licence_no="DL-R1"
    )
    dp2_token, _, dp2_id = register_delivery_partner(
        client, email="rate_dp2@example.com", plate_no="DHK-R2", licence_no="DL-R2"
    )

    client.post(
        f"/api/admin/stations/{station_id}/verify",
        headers=auth_headers(admin_token),
        json={"decision": "verified"},
    )
    for pid, tok in ((dp1_id, dp1_token), (dp2_id, dp2_token)):
        client.post(
            f"/api/admin/partners/{pid}/verify",
            headers=auth_headers(admin_token),
            json={"decision": "verified"},
        )
        client.patch(
            "/api/delivery/availability",
            headers=auth_headers(tok),
            json={"is_available": True},
        )

    client.put(
        f"/api/manager/stations/{station_id}/inventory",
        headers=auth_headers(mgr_token),
        json={"items": [{"grade": "octane", "current_litres": 500.0, "capacity_litres": 5000.0}]},
    )
    return admin_token, cust1_token, cust2_token, mgr_token, dp1_token, dp1_id, dp2_token, dp2_id, station_id


def test_delivery_partner_rating_lifecycle_average_and_update(client):
    _, cust1_token, cust2_token, mgr_token, dp1_token, dp1_id, dp2_token, dp2_id, station_id = _setup_actors(client)

    # Order 1 delivered by dp1
    o1 = _create_and_deliver_order(
        client, cust_token=cust1_token, mgr_token=mgr_token, dp_token=dp1_token, station_id=station_id
    )

    # Completed order detail shows can_rate_delivery_partner=True
    o1_detail = client.get(f"/api/orders/{o1}", headers=auth_headers(cust1_token)).json()
    assert o1_detail["can_rate_delivery_partner"] is True
    assert o1_detail["delivery_rating"] is None
    assert o1_detail["delivery_partner"]["average_rating"] == 0.0

    # 1-5 star validation
    assert (
        client.post(
            f"/api/orders/{o1}/delivery-rating",
            headers=auth_headers(cust1_token),
            json={"score": 0, "comment": "Too low"},
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"/api/orders/{o1}/delivery-rating",
            headers=auth_headers(cust1_token),
            json={"score": 6, "comment": "Too high"},
        ).status_code
        == 422
    )

    # Successful delivery partner rating
    rate1 = client.post(
        f"/api/orders/{o1}/delivery-rating",
        headers=auth_headers(cust1_token),
        json={"score": 5, "comment": "Fast and polite delivery!"},
    )
    assert rate1.status_code == 201, rate1.text
    assert rate1.json()["score"] == 5
    assert rate1.json()["partner_average_rating"] == 5.0
    assert rate1.json()["partner_total_ratings"] == 1

    # Duplicate rating prevention
    dup = client.post(
        f"/api/orders/{o1}/delivery-rating",
        headers=auth_headers(cust1_token),
        json={"score": 4, "comment": "Duplicate attempt"},
    )
    assert dup.status_code == 409

    # Completed order detail now shows existing rating & can_rate_delivery_partner=False
    o1_after = client.get(f"/api/orders/{o1}", headers=auth_headers(cust1_token)).json()
    assert o1_after["can_rate_delivery_partner"] is False
    assert o1_after["delivery_rating"]["score"] == 5
    assert o1_after["delivery_partner"]["average_rating"] == 5.0
    assert o1_after["delivery_partner"]["total_ratings"] == 1

    # Order 2 delivered by dp1 (make dp2 offline briefly so dp1 claims it cleanly, or dp1 claims first)
    client.patch("/api/delivery/availability", headers=auth_headers(dp2_token), json={"is_available": False})
    o2 = _create_and_deliver_order(
        client, cust_token=cust2_token, mgr_token=mgr_token, dp_token=dp1_token, station_id=station_id
    )
    rate2 = client.post(
        f"/api/orders/{o2}/delivery-rating",
        headers=auth_headers(cust2_token),
        json={"score": 3, "comment": "Arrived slightly late."},
    )
    assert rate2.status_code == 201
    assert rate2.json()["partner_average_rating"] == 4.0  # (5 + 3) / 2
    assert rate2.json()["partner_total_ratings"] == 2

    # Update rating from 3 -> 4 and verify automatic average recalculation: (5 + 4) / 2 = 4.5
    upd = client.put(
        f"/api/orders/{o2}/delivery-rating",
        headers=auth_headers(cust2_token),
        json={"score": 4, "comment": "Actually good service overall."},
    )
    assert upd.status_code == 200
    assert upd.json()["score"] == 4
    assert upd.json()["updated_at"] is not None
    assert upd.json()["partner_average_rating"] == 4.5
    assert upd.json()["partner_total_ratings"] == 2

    # Public Delivery Partner Rating Profile
    prof1 = client.get(f"/api/delivery/partners/{dp1_id}/ratings", headers=auth_headers(cust1_token)).json()
    assert prof1["average_rating"] == 4.5
    assert prof1["average_rating_display"] == "4.5 / 5"
    assert prof1["total_ratings"] == 2
    assert prof1["star_distribution"]["5"] == 1
    assert prof1["star_distribution"]["4"] == 1
    assert len(prof1["reviews"]) == 2

    # Delivery Partner Dashboard isolation: dp1 sees 2 reviews; dp2 sees 0 reviews
    dash1 = client.get("/api/delivery/dashboard", headers=auth_headers(dp1_token)).json()
    assert dash1["average_rating"] == 4.5
    assert dash1["total_ratings"] == 2
    assert dash1["completed_deliveries_count"] == 2
    assert len(dash1["reviews"]) == 2

    dash2 = client.get("/api/delivery/dashboard", headers=auth_headers(dp2_token)).json()
    assert dash2["average_rating"] == 0.0
    assert dash2["total_ratings"] == 0
    assert dash2["completed_deliveries_count"] == 0
    assert len(dash2["reviews"]) == 0


def test_rating_blocked_before_delivery_and_for_unauthorized_users(client):
    admin_token, cust1_token, cust2_token, mgr_token, dp1_token, _, _, _, station_id = _setup_actors(client)

    # Placed order cannot be rated
    o_placed = client.post(
        "/api/orders",
        headers=auth_headers(cust1_token),
        json={
            "station_id": station_id,
            "grade": "octane",
            "litres": 3.0,
            "delivery_address": "Road 1, Dhaka",
        },
    ).json()["order_id"]

    order_view = client.get(f"/api/orders/{o_placed}", headers=auth_headers(cust1_token)).json()
    assert order_view["can_rate_delivery_partner"] is False

    assert (
        client.post(
            f"/api/orders/{o_placed}/delivery-rating",
            headers=auth_headers(cust1_token),
            json={"score": 5},
        ).status_code
        == 409
    )

    # Cancelled order cannot be rated
    client.post(f"/api/orders/{o_placed}/cancel", headers=auth_headers(cust1_token))
    assert (
        client.post(
            f"/api/orders/{o_placed}/delivery-rating",
            headers=auth_headers(cust1_token),
            json={"score": 5},
        ).status_code
        == 409
    )

    # Deliver an order for cust1, then test unauthorized users
    o_deliv = _create_and_deliver_order(
        client, cust_token=cust1_token, mgr_token=mgr_token, dp_token=dp1_token, station_id=station_id
    )

    # Another customer cannot rate cust1's order
    assert (
        client.post(
            f"/api/orders/{o_deliv}/delivery-rating",
            headers=auth_headers(cust2_token),
            json={"score": 1, "comment": "Not my order"},
        ).status_code
        == 403
    )

    # Manager, delivery partner, and admin cannot submit delivery ratings
    for tok in (mgr_token, dp1_token, admin_token):
        assert (
            client.post(
                f"/api/orders/{o_deliv}/delivery-rating",
                headers=auth_headers(tok),
                json={"score": 5},
            ).status_code
            == 403
        )

    # cust1 submits valid rating, cust2 cannot update cust1's rating
    assert (
        client.post(
            f"/api/orders/{o_deliv}/delivery-rating",
            headers=auth_headers(cust1_token),
            json={"score": 4},
        ).status_code
        == 201
    )
    assert (
        client.put(
            f"/api/orders/{o_deliv}/delivery-rating",
            headers=auth_headers(cust2_token),
            json={"score": 1},
        ).status_code
        == 403
    )


def test_station_rating_remains_unaffected_and_isolated(client):
    _, cust1_token, _, mgr_token, dp1_token, dp1_id, _, _, station_id = _setup_actors(client)

    # Submit station rating (5 stars)
    st_rate = client.post(
        f"/api/stations/{station_id}/ratings",
        headers=auth_headers(cust1_token),
        json={"score": 5, "comment": "Clean station"},
    )
    assert st_rate.status_code == 201

    # Deliver order and submit 2-star delivery partner rating
    o1 = _create_and_deliver_order(
        client, cust_token=cust1_token, mgr_token=mgr_token, dp_token=dp1_token, station_id=station_id
    )
    dp_rate = client.post(
        f"/api/orders/{o1}/delivery-rating",
        headers=auth_headers(cust1_token),
        json={"score": 2, "comment": "Slow delivery"},
    )
    assert dp_rate.status_code == 201

    # Station rating remains 5.0 (count=1); Delivery partner rating remains 2.0 (count=1)
    st_detail = client.get(f"/api/stations/{station_id}", headers=auth_headers(cust1_token)).json()
    assert st_detail["average_rating"] == 5.0
    assert st_detail["rating_count"] == 1
    st_reviews = client.get(f"/api/stations/{station_id}/ratings", headers=auth_headers(cust1_token)).json()
    assert len(st_reviews) == 1

    dp_profile = client.get(f"/api/delivery/partners/{dp1_id}/ratings", headers=auth_headers(cust1_token)).json()
    assert dp_profile["average_rating"] == 2.0
    assert dp_profile["total_ratings"] == 1


def test_ratings_table_migration_preserves_station_ratings(tmp_path):
    legacy_db = tmp_path / "legacy_ratings.db"
    eng = create_engine(f"sqlite:///{legacy_db}", connect_args={"check_same_thread": False})
    try:
        with eng.begin() as conn:
            conn.execute(text("CREATE TABLE users (user_id INTEGER PRIMARY KEY, name TEXT, email TEXT UNIQUE, phone TEXT, password_hash TEXT, role TEXT, status TEXT, created_at DATETIME)"))
            conn.execute(text("CREATE TABLE stations (station_id INTEGER PRIMARY KEY, manager_id INTEGER, name TEXT, address TEXT, latitude REAL, longitude REAL, license_no TEXT, offers_delivery BOOLEAN, verification_status TEXT, created_at DATETIME)"))
            conn.execute(text("CREATE TABLE delivery_partners (partner_id INTEGER PRIMARY KEY, user_id INTEGER UNIQUE)"))
            conn.execute(text("CREATE TABLE fuel_orders (order_id INTEGER PRIMARY KEY)"))
            conn.execute(
                text(
                    """
                    CREATE TABLE ratings (
                        rating_id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT,
                        user_id INTEGER NOT NULL REFERENCES users (user_id) ON DELETE CASCADE,
                        station_id INTEGER NOT NULL REFERENCES stations (station_id) ON DELETE CASCADE,
                        score INTEGER NOT NULL CHECK (score >= 1 AND score <= 5),
                        comment VARCHAR(1000),
                        created_at DATETIME NOT NULL
                    )
                    """
                )
            )
            conn.execute(text("INSERT INTO users (user_id, name, email, phone, password_hash, role, status, created_at) VALUES (1, 'U1', 'u1@example.com', '017', 'h', 'customer', 'active', '2026-10-01 00:00:00')"))
            conn.execute(text("INSERT INTO stations (station_id, manager_id, name, address, latitude, longitude, license_no, offers_delivery, verification_status, created_at) VALUES (1, 1, 'S1', 'Dhaka', 23.7, 90.3, 'L1', 1, 'verified', '2026-10-01 00:00:00')"))
            conn.execute(text("INSERT INTO ratings (rating_id, user_id, station_id, score, comment, created_at) VALUES (10, 1, 1, 5, 'Legacy review', '2026-10-02 00:00:00')"))

        run_migrations(eng)
        run_migrations(eng)  # idempotent

        cols = {c["name"]: c for c in inspect(eng).get_columns("ratings")}
        assert "partner_id" in cols
        assert "order_id" in cols
        assert "rating_type" in cols
        assert "updated_at" in cols
        assert cols["station_id"]["nullable"] is True

        with eng.connect() as conn:
            row = conn.execute(text("SELECT rating_id, station_id, rating_type, score, comment FROM ratings")).fetchone()
            assert tuple(row) == (10, 1, "station", 5, "Legacy review")
    finally:
        eng.dispose()
