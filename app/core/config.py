import os
from functools import lru_cache


class Settings:
    """Application settings loaded from environment variables with safe defaults."""

    APP_NAME: str = os.getenv("SMARTFUEL_APP_NAME", "SmartFuel API")
    APP_VERSION: str = os.getenv("SMARTFUEL_APP_VERSION", "1.0.0")
    DEBUG: bool = os.getenv("SMARTFUEL_DEBUG", "false").lower() == "true"

    # SQLite database URL (PostgreSQL-compatible SQLAlchemy schema per SRS 2.2)
    DATABASE_URL: str = os.getenv(
        "SMARTFUEL_DATABASE_URL",
        "sqlite:///./smartfuel.db",
    )

    # JWT settings (NFR-S5: 30-minute session expiry)
    SECRET_KEY: str = os.getenv(
        "SMARTFUEL_SECRET_KEY",
        "smartfuel-dev-secret-change-in-production-2026",
    )
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = int(
        os.getenv("SMARTFUEL_TOKEN_EXPIRE_MINUTES", "30")
    )

    # Account Lockout Security settings
    MAX_FAILED_LOGIN_ATTEMPTS: int = int(
        os.getenv("SMARTFUEL_MAX_LOGIN_ATTEMPTS", "5")
    )
    ACCOUNT_LOCKOUT_MINUTES: int = int(
        os.getenv("SMARTFUEL_LOCKOUT_MINUTES", "15")
    )

    # CORS origins for React frontend
    CORS_ORIGINS: list[str] = [
        origin.strip()
        for origin in os.getenv(
            "SMARTFUEL_CORS_ORIGINS",
            "http://localhost:3000,http://127.0.0.1:3000,http://localhost:5173,http://127.0.0.1:5173",
        ).split(",")
        if origin.strip()
    ]

    # Seed Admin credentials (created via seed script, not public registration)
    DEFAULT_ADMIN_NAME: str = os.getenv("SMARTFUEL_ADMIN_NAME", "SmartFuel Admin")
    DEFAULT_ADMIN_EMAIL: str = os.getenv(
        "SMARTFUEL_ADMIN_EMAIL", "admin@smartfuel.com"
    )
    DEFAULT_ADMIN_PHONE: str = os.getenv("SMARTFUEL_ADMIN_PHONE", "+8801700000000")
    DEFAULT_ADMIN_PASSWORD: str = os.getenv("SMARTFUEL_ADMIN_PASSWORD", "Admin@12345")

    # Optional external AI package name developed by AI team member (NFR-M1)
    AI_MODULE_PATH: str = os.getenv("SMARTFUEL_AI_MODULE", "smartfuel_ai")

    # Minimum days of historical sales required before using trained ML model (AIR7 / NFR-AI3)
    AI_MIN_HISTORY_DAYS: int = int(os.getenv("SMARTFUEL_AI_MIN_DAYS", "14"))


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
