from tests.conftest import auth_headers


def test_v1_frontend_register_login_and_customer_dashboard(client):
    # Exact payload sent by smartfuel-frontend RegisterPage for Customer
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "arittrasarker",
            "email": "arittrasarker770@gmail.com",
            "phone": "01943096155",
            "password": "Password123",
            "role": "customer",
        },
    )
    assert reg.status_code == 201, reg.text
    data = reg.json()
    assert data["access_token"]
    assert data["user"]["full_name"] == "arittrasarker"
    assert data["user"]["role"] == "customer"

    # /api/v1/auth/me and /api/v1/customer/dashboard work immediately
    token = data["access_token"]
    me = client.get("/api/v1/auth/me", headers=auth_headers(token))
    assert me.status_code == 200
    assert me.json()["full_name"] == "arittrasarker"

    dash = client.get("/api/v1/customer/dashboard", headers=auth_headers(token))
    assert dash.status_code == 200
    assert "verified_stations_count" in dash.json()


def test_v1_frontend_station_manager_and_delivery_partner_register(client):
    mgr = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Tariq Manager",
            "email": "tariq@station.com",
            "phone": "01711112222",
            "password": "password123",
            "role": "station_manager",
            "station": {
                "name": "Padma Energy",
                "address": "Gulshan 2, Dhaka",
                "license_number": "LIC-909",
                "latitude": 23.79,
                "longitude": 90.41,
            },
        },
    )
    assert mgr.status_code == 201, mgr.text
    assert mgr.json()["user"]["role"] == "station_manager"

    dp = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Hasan Rider",
            "email": "hasan@dp.com",
            "phone": "01811111111",
            "password": "password123",
            "role": "delivery_partner",
            "delivery_partner": {
                "vehicle_type": "Motorcycle",
                "vehicle_number": "DHK-LA-1234",
                "driving_license": "DL-99",
            },
        },
    )
    assert dp.status_code == 201, dp.text
    assert dp.json()["user"]["role"] == "delivery_partner"
