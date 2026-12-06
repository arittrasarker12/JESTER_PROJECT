import json
import urllib.parse
from contextlib import asynccontextmanager
from typing import Any, Optional

import anyio.to_thread
import httpx
import pytest
import starlette.concurrency
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.ai.interface import register_ai_provider
from app.core.config import get_settings
from app.core.rate_limit import password_reset_rate_limiter
from app.db.seed import seed_database
from app.db.session import Base, get_db
from app.main import create_app
from app.services.email_service import register_email_sender


async def _inline_run_sync(func, *args, **kwargs):
    return func(*args)


class SyncASGIClient:
    """In-process ASGI test client that avoids socketpair creation in restricted sandboxes."""

    def __init__(self, app):
        self.app = app

    def request(
        self,
        method: str,
        url: str,
        *,
        headers: Optional[dict[str, str]] = None,
        json: Any = None,
    ) -> httpx.Response:
        parsed = urllib.parse.urlsplit(url)
        body_bytes = b""
        req_headers: list[tuple[bytes, bytes]] = []
        if headers:
            for k, v in headers.items():
                req_headers.append((k.lower().encode("latin-1"), v.encode("latin-1")))
        if json is not None:
            import json as _json

            body_bytes = _json.dumps(json).encode("utf-8")
            req_headers.append((b"content-type", b"application/json"))
            req_headers.append((b"content-length", str(len(body_bytes)).encode("latin-1")))

        scope = {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": method.upper(),
            "scheme": "http",
            "path": urllib.parse.unquote(parsed.path),
            "raw_path": parsed.path.encode("ascii"),
            "query_string": parsed.query.encode("ascii"),
            "headers": req_headers,
            "client": ("127.0.0.1", 12345),
            "server": ("testserver", 80),
        }

        body_sent = False
        status_code = 500
        resp_headers: list[tuple[bytes, bytes]] = []
        resp_chunks: list[bytes] = []

        async def receive():
            nonlocal body_sent
            if not body_sent:
                body_sent = True
                return {"type": "http.request", "body": body_bytes, "more_body": False}
            return {"type": "http.disconnect"}

        async def send(message):
            nonlocal status_code, resp_headers
            if message["type"] == "http.response.start":
                status_code = message["status"]
                resp_headers = message.get("headers", [])
            elif message["type"] == "http.response.body":
                resp_chunks.append(message.get("body", b""))

        coro = self.app(scope, receive, send)
        val = None
        while True:
            try:
                val = coro.send(val)
            except StopIteration:
                break

        return httpx.Response(
            status_code=status_code,
            headers=[(k.decode("latin-1"), v.decode("latin-1")) for k, v in resp_headers],
            content=b"".join(resp_chunks),
        )

    def get(self, url: str, **kwargs) -> httpx.Response:
        return self.request("GET", url, **kwargs)

    def post(self, url: str, **kwargs) -> httpx.Response:
        return self.request("POST", url, **kwargs)

    def put(self, url: str, **kwargs) -> httpx.Response:
        return self.request("PUT", url, **kwargs)

    def patch(self, url: str, **kwargs) -> httpx.Response:
        return self.request("PATCH", url, **kwargs)

    def delete(self, url: str, **kwargs) -> httpx.Response:
        return self.request("DELETE", url, **kwargs)


@pytest.fixture()
def test_db_path(tmp_path):
    return str(tmp_path / "test_smartfuel.db")


@pytest.fixture()
def client(test_db_path, monkeypatch):
    monkeypatch.setattr(anyio.to_thread, "run_sync", _inline_run_sync)
    monkeypatch.setattr(starlette.concurrency, "run_in_threadpool", _inline_run_sync)
    register_ai_provider(None)
    register_email_sender(None)
    password_reset_rate_limiter.reset()

    db_url = f"sqlite:///{test_db_path}"
    engine = create_engine(
        db_url,
        connect_args={"check_same_thread": False, "timeout": 30},
    )

    @event.listens_for(engine, "connect")
    def _pragmas(dbapi_conn, _conn_record):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON;")
        cur.execute("PRAGMA journal_mode=WAL;")
        cur.close()

    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    seed_db = TestingSessionLocal()
    try:
        seed_database(seed_db)
    finally:
        seed_db.close()

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app = create_app()
    app.dependency_overrides[get_db] = override_get_db
    app.state.testing_session_local = TestingSessionLocal

    yield SyncASGIClient(app)

    register_ai_provider(None)
    register_email_sender(None)
    password_reset_rate_limiter.reset()
    engine.dispose()


def auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def login_admin(client: SyncASGIClient) -> str:
    settings = get_settings()
    resp = client.post(
        "/api/auth/login",
        json={
            "email": settings.DEFAULT_ADMIN_EMAIL,
            "password": settings.DEFAULT_ADMIN_PASSWORD,
        },
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def register_customer(
    client: SyncASGIClient,
    email: str = "cust1@example.com",
    name: str = "Rahim Driver",
    phone: str = "+8801711000001",
    password: str = "Pass@1234",
) -> dict:
    resp = client.post(
        "/api/auth/register",
        json={
            "name": name,
            "email": email,
            "phone": phone,
            "password": password,
            "role": "customer",
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def register_manager_with_station(
    client: SyncASGIClient,
    email: str = "mgr1@example.com",
    license_no: str = "LIC-DHK-001",
    station_name: str = "Dhanmondi Fuel Point",
    lat: float = 23.7465,
    lng: float = 90.3760,
    offers_delivery: bool = True,
) -> tuple[str, int, int]:
    resp = client.post(
        "/api/auth/register",
        json={
            "name": "Karim Manager",
            "email": email,
            "phone": "+8801711000002",
            "password": "Pass@1234",
            "role": "manager",
            "station": {
                "name": station_name,
                "address": "Road 27, Dhanmondi, Dhaka",
                "latitude": lat,
                "longitude": lng,
                "license_no": license_no,
                "offers_delivery": offers_delivery,
            },
        },
    )
    assert resp.status_code == 201, resp.text
    token = resp.json()["access_token"]
    user_id = resp.json()["user"]["user_id"]
    stations_resp = client.get("/api/manager/stations", headers=auth_headers(token))
    assert stations_resp.status_code == 200
    station_id = stations_resp.json()[0]["station_id"]
    return token, user_id, station_id


def register_delivery_partner(
    client: SyncASGIClient,
    email: str = "dp1@example.com",
    plate_no: str = "DHK-METRO-HA-1234",
    licence_no: str = "DL-998877",
) -> tuple[str, int, int]:
    resp = client.post(
        "/api/auth/register",
        json={
            "name": "Hasan Rider",
            "email": email,
            "phone": "+8801711000003",
            "password": "Pass@1234",
            "role": "delivery_partner",
            "delivery_partner": {
                "vehicle_type": "motorcycle",
                "plate_no": plate_no,
                "licence_no": licence_no,
            },
        },
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    return data["access_token"], data["user"]["user_id"], data["delivery_partner"]["partner_id"]
