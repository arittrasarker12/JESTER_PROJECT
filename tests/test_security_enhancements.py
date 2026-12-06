import hashlib
import re
from datetime import timedelta

from sqlalchemy import create_engine, inspect, text

from app.core.config import get_settings
from app.core.rate_limit import password_reset_rate_limiter
from app.core.security import create_access_token, decode_access_token, hash_password
from app.db.migrate import run_migrations
from app.db.session import utc_now
from app.models.user import LoginActivity, PasswordResetToken, RevokedToken, User
from app.services.email_service import register_email_sender
from tests.conftest import (
    auth_headers,
    login_admin,
    register_customer,
    register_delivery_partner,
    register_manager_with_station,
)


def _extract_token_from_email(text_body: str) -> str:
    m = re.search(r"Reset Token:\s*(\S+)", text_body)
    assert m is not None, f"Reset token not found in email body: {text_body}"
    return m.group(1)


# --- FEATURE 1: Password Reset Tests ---


def test_password_reset_flow_and_no_enumeration_and_session_invalidation(client):
    sent_emails: list[dict] = []
    register_email_sender(
        lambda to, subj, txt, html: sent_emails.append(
            {"to": to, "subject": subj, "text": txt, "html": html}
        )
    )

    reg = register_customer(client, email="resetuser@example.com", password="OldPassword1!")
    old_jwt = reg["access_token"]
    user_id = reg["user"]["user_id"]

    # Unknown email returns identical generic message without sending email (no enumeration)
    unknown_resp = client.post(
        "/api/auth/forgot-password",
        json={"email": "nobody@example.com"},
    )
    assert unknown_resp.status_code == 200
    assert len(sent_emails) == 0

    # Valid password reset request sends email and stores ONLY hashed token in DB
    valid_resp = client.post(
        "/api/auth/forgot-password",
        json={"email": "resetuser@example.com"},
    )
    assert valid_resp.status_code == 200
    assert valid_resp.json()["message"] == unknown_resp.json()["message"]
    assert len(sent_emails) == 1
    assert sent_emails[0]["to"] == "resetuser@example.com"

    raw_token = _extract_token_from_email(sent_emails[0]["text"])
    expected_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()

    SessionLocal = client.app.state.testing_session_local
    db = SessionLocal()
    try:
        token_row = (
            db.query(PasswordResetToken)
            .filter(PasswordResetToken.user_id == user_id)
            .first()
        )
        assert token_row is not None
        assert token_row.token_hash == expected_hash
        assert token_row.token_hash != raw_token
        assert token_row.used_at is None
    finally:
        db.close()

    # Reset password with valid token
    reset_resp = client.post(
        "/api/auth/reset-password",
        json={"token": raw_token, "new_password": "NewPassword2!"},
    )
    assert reset_resp.status_code == 200

    # Reusing the same reset token must be rejected
    reuse_resp = client.post(
        "/api/auth/reset-password",
        json={"token": raw_token, "new_password": "AnotherPassword3!"},
    )
    assert reuse_resp.status_code == 400
    assert reuse_resp.json()["error_code"] == "INVALID_RESET_TOKEN"

    # Existing JWT session issued before password reset is invalidated
    assert client.get("/api/auth/me", headers=auth_headers(old_jwt)).status_code == 401

    # Old password no longer works
    old_login = client.post(
        "/api/auth/login",
        json={"email": "resetuser@example.com", "password": "OldPassword1!"},
    )
    assert old_login.status_code == 403

    # New password works and new JWT works
    new_login = client.post(
        "/api/auth/login",
        json={"email": "resetuser@example.com", "password": "NewPassword2!"},
    )
    assert new_login.status_code == 200
    new_jwt = new_login.json()["access_token"]
    assert client.get("/api/auth/me", headers=auth_headers(new_jwt)).status_code == 200


def test_expired_password_reset_token_rejected(client):
    sent_emails: list[dict] = []
    register_email_sender(
        lambda to, subj, txt, html: sent_emails.append({"to": to, "text": txt})
    )
    reg = register_customer(client, email="expreset@example.com", password="OldPassword1!")
    user_id = reg["user"]["user_id"]

    client.post("/api/auth/forgot-password", json={"email": "expreset@example.com"})
    raw_token = _extract_token_from_email(sent_emails[0]["text"])

    SessionLocal = client.app.state.testing_session_local
    db = SessionLocal()
    try:
        row = db.query(PasswordResetToken).filter(PasswordResetToken.user_id == user_id).first()
        row.expires_at = utc_now() - timedelta(minutes=1)
        db.commit()
    finally:
        db.close()

    resp = client.post(
        "/api/auth/reset-password",
        json={"token": raw_token, "new_password": "NewPassword2!"},
    )
    assert resp.status_code == 400
    assert resp.json()["error_code"] == "INVALID_RESET_TOKEN"


def test_password_reset_rate_limiting(client):
    password_reset_rate_limiter.reset()
    register_customer(client, email="ratelimit@example.com", password="Password1!")
    limit = get_settings().PASSWORD_RESET_RATE_LIMIT_MAX

    # First `limit` requests succeed; `(limit + 1)`-th is rejected with 429
    for _ in range(limit):
        r = client.post("/api/auth/forgot-password", json={"email": "ratelimit@example.com"})
        assert r.status_code == 200

    blocked = client.post("/api/auth/forgot-password", json={"email": "ratelimit@example.com"})
    assert blocked.status_code == 429
    assert blocked.json()["error_code"] == "RATE_LIMIT_EXCEEDED"

    # Rate limiting also applies identically to non-existent emails (prevents enumeration)
    for _ in range(limit):
        r = client.post("/api/auth/forgot-password", json={"email": "ghost@example.com"})
        assert r.status_code == 200
    ghost_blocked = client.post("/api/auth/forgot-password", json={"email": "ghost@example.com"})
    assert ghost_blocked.status_code == 429


# --- FEATURE 2: JWT Token Revocation & Logout Tests ---


def test_jwt_logout_revocation_and_cleanup_for_all_four_roles(client):
    settings = get_settings()
    register_customer(client, email="logout_cust@example.com", password="Pass@1234")
    register_manager_with_station(client, email="logout_mgr@example.com", license_no="LIC-LOG-1")
    register_delivery_partner(
        client, email="logout_dp@example.com", plate_no="DHK-LOG-1", licence_no="DL-LOG-1"
    )

    role_checks = [
        ("admin", settings.DEFAULT_ADMIN_EMAIL, settings.DEFAULT_ADMIN_PASSWORD, "/api/admin/dashboard"),
        ("customer", "logout_cust@example.com", "Pass@1234", "/api/orders"),
        ("manager", "logout_mgr@example.com", "Pass@1234", "/api/manager/stations"),
        ("delivery_partner", "logout_dp@example.com", "Pass@1234", "/api/delivery/history"),
    ]

    for role, email, password, protected_path in role_checks:
        login_resp = client.post(
            "/api/auth/login",
            json={"email": email, "password": password},
        )
        assert login_resp.status_code == 200
        token = login_resp.json()["access_token"]
        claims = decode_access_token(token)
        assert "jti" in claims and len(claims["jti"]) >= 16

        # Valid non-revoked token works
        assert client.get(protected_path, headers=auth_headers(token)).status_code == 200

        # Logout revokes token
        logout_resp = client.post("/api/auth/logout", headers=auth_headers(token))
        assert logout_resp.status_code == 200

        # Revoked token is rejected on both /api/auth/me and role-protected endpoints
        assert client.get("/api/auth/me", headers=auth_headers(token)).status_code == 401
        assert client.get(protected_path, headers=auth_headers(token)).status_code == 401

        # Fresh login issues a new non-revoked token that works
        fresh_token = client.post(
            "/api/auth/login",
            json={"email": email, "password": password},
        ).json()["access_token"]
        assert client.get(protected_path, headers=auth_headers(fresh_token)).status_code == 200

    # Expired token still rejected
    expired = create_access_token(user_id=1, role="admin", expires_delta=timedelta(minutes=-1))
    assert client.get("/api/auth/me", headers=auth_headers(expired)).status_code == 401

    # Expired revoked-token cleanup removes stale entries safely without removing active ones
    SessionLocal = client.app.state.testing_session_local
    db = SessionLocal()
    try:
        db.add(
            RevokedToken(
                jti="expired-old-jti-1234",
                user_id=1,
                expires_at=utc_now() - timedelta(minutes=5),
                revoked_at=utc_now() - timedelta(minutes=10),
            )
        )
        db.commit()
    finally:
        db.close()

    admin_token = login_admin(client)
    assert client.post("/api/auth/logout", headers=auth_headers(admin_token)).status_code == 200

    db = SessionLocal()
    try:
        assert db.query(RevokedToken).filter(RevokedToken.jti == "expired-old-jti-1234").first() is None
    finally:
        db.close()


# --- FEATURE 3: Login Activity History Tests ---


def test_login_activity_history_isolation_pagination_and_redaction(client):
    admin_token = login_admin(client)
    cust1 = register_customer(client, email="hist_c1@example.com", password="Pass@1234")
    cust2 = register_customer(client, email="hist_c2@example.com", password="Pass@1234")
    mgr_token, _, _ = register_manager_with_station(
        client, email="hist_mgr@example.com", license_no="LIC-HIST-1"
    )

    cust1_token = cust1["access_token"]
    cust2_token = cust2["access_token"]

    # Record 3 attempts for cust1: failed, success, success (with User-Agent)
    client.post(
        "/api/auth/login",
        json={"email": "hist_c1@example.com", "password": "WrongPassword"},
        headers={"User-Agent": "SmartFuelTestBrowser/1.0"},
    )
    client.post(
        "/api/auth/login",
        json={"email": "hist_c1@example.com", "password": "Pass@1234"},
        headers={"User-Agent": "SmartFuelTestBrowser/2.0"},
    )
    client.post(
        "/api/auth/login",
        json={"email": "hist_c1@example.com", "password": "Pass@1234"},
        headers={"User-Agent": "SmartFuelTestBrowser/3.0"},
    )

    # Record 1 login for cust2 and 1 failed login for an unknown email
    client.post(
        "/api/auth/login",
        json={"email": "hist_c2@example.com", "password": "Pass@1234"},
        headers={"User-Agent": "OtherUserAgent/9.9"},
    )
    client.post(
        "/api/auth/login",
        json={"email": "unknown_person@example.com", "password": "SecretRawPassword!"},
    )

    # Customer 1 sees ONLY their own 3 entries, newest first, with masked email & no sensitive fields
    page1 = client.get(
        "/api/auth/login-history?page=1&page_size=2",
        headers=auth_headers(cust1_token),
    )
    assert page1.status_code == 200
    body1 = page1.json()
    assert body1["total"] == 3
    assert body1["total_pages"] == 2
    assert len(body1["items"]) == 2
    assert body1["items"][0]["user_agent"] == "SmartFuelTestBrowser/3.0"
    assert body1["items"][0]["status"] == "success"
    assert body1["items"][1]["user_agent"] == "SmartFuelTestBrowser/2.0"

    page2 = client.get(
        "/api/auth/login-history?page=2&page_size=2",
        headers=auth_headers(cust1_token),
    )
    assert page2.status_code == 200
    body2 = page2.json()
    assert len(body2["items"]) == 1
    assert body2["items"][0]["status"] == "failed"
    assert body2["items"][0]["user_agent"] == "SmartFuelTestBrowser/1.0"
    assert body2["items"][0]["email_identifier"] == "hi***@example.com"
    for forbidden_key in ("password", "password_hash", "access_token", "token_hash"):
        assert forbidden_key not in body2["items"][0]

    # Customer 2 sees ONLY cust2's 1 entry
    c2_hist = client.get("/api/auth/login-history", headers=auth_headers(cust2_token)).json()
    assert c2_hist["total"] == 1
    assert c2_hist["items"][0]["user_agent"] == "OtherUserAgent/9.9"

    # Customer and Manager cannot access Admin login history
    assert client.get("/api/admin/login-history", headers=auth_headers(cust1_token)).status_code == 403
    assert client.get("/api/admin/login-history", headers=auth_headers(mgr_token)).status_code == 403

    # Manager's own history shows 0 logins (only registered, hasn't logged in yet)
    mgr_hist = client.get("/api/auth/login-history", headers=auth_headers(mgr_token)).json()
    assert mgr_hist["total"] == 0

    # Admin can monitor all login activities (including failed unknown account)
    adm_hist = client.get(
        "/api/admin/login-history?status=failed",
        headers=auth_headers(admin_token),
    )
    assert adm_hist.status_code == 200
    failed_items = adm_hist.json()["items"]
    assert any(item["user_id"] is None and item["email_identifier"] == "un***@example.com" for item in failed_items)

    # Confirm raw passwords/hashes never stored in login_activities DB table
    SessionLocal = client.app.state.testing_session_local
    db = SessionLocal()
    try:
        rows = db.query(LoginActivity).all()
        for r in rows:
            serialized = f"{r.email_identifier} {r.failure_reason} {r.user_agent}"
            assert "SecretRawPassword!" not in serialized
            assert "WrongPassword" not in serialized
            assert "Pass@1234" not in serialized
    finally:
        db.close()


def test_safe_migration_adds_token_version_and_security_tables(tmp_path):
    legacy_db = tmp_path / "legacy_security.db"
    eng = create_engine(f"sqlite:///{legacy_db}", connect_args={"check_same_thread": False})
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
                        failed_login_attempts INTEGER NOT NULL DEFAULT 0,
                        locked_until DATETIME NULL,
                        created_at DATETIME NOT NULL
                    )
                    """
                )
            )
            conn.execute(
                text(
                    "INSERT INTO users (name, email, phone, password_hash, role, status, created_at) "
                    "VALUES ('Legacy Admin', 'legadmin@example.com', '+8801700', :ph, 'admin', 'active', '2026-10-01 00:00:00')"
                ),
                {"ph": hash_password("Legacy@123")},
            )

        run_migrations(eng)
        run_migrations(eng)  # idempotent

        insp = inspect(eng)
        user_cols = {c["name"] for c in insp.get_columns("users")}
        assert "token_version" in user_cols
        assert insp.has_table("password_reset_tokens")
        assert insp.has_table("revoked_tokens")
        assert insp.has_table("login_activities")

        with eng.connect() as conn:
            row = conn.execute(text("SELECT email, token_version FROM users")).fetchone()
            assert tuple(row) == ("legadmin@example.com", 1)
    finally:
        eng.dispose()
