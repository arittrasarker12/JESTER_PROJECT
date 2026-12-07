from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

from sqlalchemy import create_engine, inspect, text

from app.core.config import get_settings
from app.core.exceptions import AccountLockedError, ForbiddenError
from app.core.security import hash_password
from app.db.migrate import run_migrations
from app.db.session import utc_now
from app.models.user import User
from app.schemas.auth import UserLoginRequest
from app.services.auth_service import login_user
from tests.conftest import (
    auth_headers,
    login_admin,
    register_customer,
    register_delivery_partner,
    register_manager_with_station,
)


def _login(client, email: str, password: str):
    return client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
    )


def test_normal_login_and_no_email_enumeration(client):
    register_customer(client, email="normal@example.com", password="Correct@123")

    # Normal successful login
    ok = _login(client, "normal@example.com", "Correct@123")
    assert ok.status_code == 200
    assert "access_token" in ok.json()

    # Wrong password for existing email vs non-existent email produce identical response (no enumeration)
    wrong_pw = _login(client, "normal@example.com", "Wrong@123")
    unknown_email = _login(client, "doesnotexist@example.com", "Wrong@123")
    assert wrong_pw.status_code == unknown_email.status_code == 403
    assert wrong_pw.json()["detail"] == unknown_email.json()["detail"] == "Invalid email or password."


def test_failed_attempts_reset_on_successful_login(client):
    register_customer(client, email="reset@example.com", password="Correct@123")
    SessionLocal = client.app.state.testing_session_local

    # 4 consecutive failures should NOT lock yet
    for _ in range(4):
        resp = _login(client, "reset@example.com", "WrongPassword")
        assert resp.status_code == 403
        assert resp.json()["detail"] == "Invalid email or password."

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == "reset@example.com").first()
        assert user.failed_login_attempts == 4
        assert user.locked_until is None
    finally:
        db.close()

    # Successful login resets counter to 0
    ok = _login(client, "reset@example.com", "Correct@123")
    assert ok.status_code == 200

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == "reset@example.com").first()
        assert user.failed_login_attempts == 0
        assert user.locked_until is None
    finally:
        db.close()

    # Another 4 failures still do not lock (since counter was reset)
    for _ in range(4):
        resp = _login(client, "reset@example.com", "WrongPassword")
        assert resp.status_code == 403


def test_lockout_after_5_failures_blocks_correct_password_and_auto_unlocks_after_15_min(client):
    register_customer(client, email="lockme@example.com", password="Correct@123")
    SessionLocal = client.app.state.testing_session_local

    # 4 failed attempts
    for _ in range(4):
        resp = _login(client, "lockme@example.com", "BadPass")
        assert resp.status_code == 403

    # 5th consecutive failed attempt triggers 15-minute lockout
    fifth = _login(client, "lockme@example.com", "BadPass")
    assert fifth.status_code == 423
    assert fifth.json()["error_code"] == "ACCOUNT_LOCKED"
    assert "15 minute" in fifth.json()["detail"]

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == "lockme@example.com").first()
        assert user.failed_login_attempts == 5
        assert user.locked_until is not None
        delta_minutes = (user.locked_until - utc_now()).total_seconds() / 60.0
        assert 14.5 <= delta_minutes <= 15.1
    finally:
        db.close()

    # Even the CORRECT password must be rejected while locked
    during_lock = _login(client, "lockme@example.com", "Correct@123")
    assert during_lock.status_code == 423
    assert during_lock.json()["error_code"] == "ACCOUNT_LOCKED"
    assert "try again in" in during_lock.json()["detail"].lower()

    # Simulate 15+ minutes elapsed -> automatic unlock on next login attempt
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == "lockme@example.com").first()
        user.locked_until = utc_now() - timedelta(seconds=5)
        db.commit()
    finally:
        db.close()

    # Wrong password after expiry restarts fresh at attempt 1 (not locked)
    after_expiry_wrong = _login(client, "lockme@example.com", "StillWrong")
    assert after_expiry_wrong.status_code == 403
    assert after_expiry_wrong.json()["detail"] == "Invalid email or password."

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == "lockme@example.com").first()
        assert user.failed_login_attempts == 1
        assert user.locked_until is None
    finally:
        db.close()

    # Correct password succeeds and resets counter to 0
    after_expiry_ok = _login(client, "lockme@example.com", "Correct@123")
    assert after_expiry_ok.status_code == 200
    assert "access_token" in after_expiry_ok.json()


def test_lockout_applies_to_all_four_roles(client):
    settings = get_settings()
    register_customer(client, email="role_cust@example.com", password="Pass@1234")
    register_manager_with_station(client, email="role_mgr@example.com", license_no="LIC-LOCK-1")
    register_delivery_partner(
        client, email="role_dp@example.com", plate_no="DHK-LOCK-1", licence_no="DL-LOCK-1"
    )
    # Seeded Admin already exists
    assert login_admin(client)

    accounts = [
        ("admin", settings.DEFAULT_ADMIN_EMAIL, settings.DEFAULT_ADMIN_PASSWORD),
        ("customer", "role_cust@example.com", "Pass@1234"),
        ("manager", "role_mgr@example.com", "Pass@1234"),
        ("delivery_partner", "role_dp@example.com", "Pass@1234"),
    ]

    for role, email, valid_pw in accounts:
        for idx in range(5):
            resp = _login(client, email, "WrongPass!99")
            if idx < 4:
                assert resp.status_code == 403, f"{role} attempt {idx + 1}"
            else:
                assert resp.status_code == 423, f"{role} should lock on 5th attempt"
                assert resp.json()["error_code"] == "ACCOUNT_LOCKED"

        # Correct password blocked during lockout for every role
        blocked = _login(client, email, valid_pw)
        assert blocked.status_code == 423, f"{role} should remain locked even with valid password"


def test_concurrent_failed_logins_no_race_condition(client):
    register_customer(client, email="race@example.com", password="Correct@123")
    SessionLocal = client.app.state.testing_session_local

    def attempt_bad_login(_idx: int) -> str:
        db = SessionLocal()
        try:
            login_user(db, UserLoginRequest(email="race@example.com", password="WrongPassword"))
            return "ok"
        except AccountLockedError:
            return "locked"
        except ForbiddenError:
            return "forbidden"
        finally:
            db.close()

    with ThreadPoolExecutor(max_workers=8) as pool:
        outcomes = list(pool.map(attempt_bad_login, range(8)))

    assert "locked" in outcomes
    assert outcomes.count("forbidden") <= 4

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == "race@example.com").first()
        assert user.failed_login_attempts == 5
        assert user.locked_until is not None
    finally:
        db.close()


def test_safe_migration_preserves_existing_users(tmp_path):
    legacy_db_path = tmp_path / "legacy.db"
    eng = create_engine(f"sqlite:///{legacy_db_path}", connect_args={"check_same_thread": False})
    try:
        with eng.begin() as conn:
            conn.execute(
                text(
                    """
                    CREATE TABLE users (
                        user_id INTEGER PRIMARY KEY AUTOINCREMENT,
                        name VARCHAR(120) NOT NULL,
                        email VARCHAR(255) NOT NULL UNIQUE,
                        phone VARCHAR(30) NOT NULL,
                        password_hash VARCHAR(255) NOT NULL,
                        role VARCHAR(30) NOT NULL,
                        status VARCHAR(20) NOT NULL DEFAULT 'active',
                        created_at DATETIME NOT NULL
                    )
                    """
                )
            )
            conn.execute(
                text(
                    "INSERT INTO users (name, email, phone, password_hash, role, status, created_at) "
                    "VALUES ('Existing User', 'existing@example.com', '+8801711111111', :ph, 'customer', 'active', '2026-10-01 00:00:00')"
                ),
                {"ph": hash_password("Legacy@123")},
            )

        run_migrations(eng)
        # Running migration twice must be idempotent
        run_migrations(eng)

        cols = {c["name"] for c in inspect(eng).get_columns("users")}
        assert "failed_login_attempts" in cols
        assert "locked_until" in cols

        with eng.connect() as conn:
            row = conn.execute(
                text("SELECT email, failed_login_attempts, locked_until FROM users")
            ).fetchone()
            assert row[0] == "existing@example.com"
            assert row[1] == 0
            assert row[2] is None
    finally:
        eng.dispose()
