from sqlalchemy import Engine, inspect, text


def _migrate_users_table(target_engine: Engine, inspector) -> None:
    if not inspector.has_table("users"):
        return

    existing_columns = {col["name"] for col in inspector.get_columns("users")}
    statements: list[str] = []

    if "failed_login_attempts" not in existing_columns:
        statements.append(
            "ALTER TABLE users ADD COLUMN failed_login_attempts INTEGER NOT NULL DEFAULT 0"
        )
    if "locked_until" not in existing_columns:
        statements.append(
            "ALTER TABLE users ADD COLUMN locked_until DATETIME NULL"
        )
    if "token_version" not in existing_columns:
        statements.append(
            "ALTER TABLE users ADD COLUMN token_version INTEGER NOT NULL DEFAULT 1"
        )

    if not statements:
        return

    with target_engine.begin() as conn:
        for stmt in statements:
            conn.execute(text(stmt))


def _migrate_ratings_table(target_engine: Engine, inspector) -> None:
    """Safely extend ratings table for Delivery Partner ratings while preserving station ratings."""
    if not inspector.has_table("ratings"):
        return

    cols_info = {col["name"]: col for col in inspector.get_columns("ratings")}
    needs_migration = (
        "partner_id" not in cols_info
        or "order_id" not in cols_info
        or "rating_type" not in cols_info
        or "updated_at" not in cols_info
        or not cols_info["station_id"].get("nullable", True)
    )
    if not needs_migration:
        return

    dialect = target_engine.dialect.name
    if dialect == "sqlite":
        with target_engine.begin() as conn:
            conn.execute(
                text(
                    """
                    CREATE TABLE ratings_new (
                        rating_id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT,
                        user_id INTEGER NOT NULL REFERENCES users (user_id) ON DELETE CASCADE,
                        station_id INTEGER NULL REFERENCES stations (station_id) ON DELETE CASCADE,
                        partner_id INTEGER NULL REFERENCES delivery_partners (partner_id) ON DELETE CASCADE,
                        order_id INTEGER NULL UNIQUE REFERENCES fuel_orders (order_id) ON DELETE CASCADE,
                        rating_type VARCHAR(30) NOT NULL DEFAULT 'station',
                        score INTEGER NOT NULL CHECK (score >= 1 AND score <= 5),
                        comment VARCHAR(1000) NULL,
                        created_at DATETIME NOT NULL,
                        updated_at DATETIME NULL,
                        CONSTRAINT ck_rating_type CHECK (rating_type IN ('station', 'delivery_partner')),
                        CONSTRAINT ck_rating_target_consistency CHECK (
                            (rating_type = 'station' AND station_id IS NOT NULL AND partner_id IS NULL AND order_id IS NULL)
                            OR (rating_type = 'delivery_partner' AND partner_id IS NOT NULL AND order_id IS NOT NULL AND station_id IS NULL)
                        )
                    )
                    """
                )
            )
            conn.execute(
                text(
                    """
                    INSERT INTO ratings_new (
                        rating_id, user_id, station_id, partner_id, order_id,
                        rating_type, score, comment, created_at, updated_at
                    )
                    SELECT
                        rating_id, user_id, station_id, NULL, NULL,
                        'station', score, comment, created_at, NULL
                    FROM ratings
                    """
                )
            )
            conn.execute(text("DROP TABLE ratings"))
            conn.execute(text("ALTER TABLE ratings_new RENAME TO ratings"))
            conn.execute(text("CREATE INDEX IF NOT EXISTS ix_ratings_station_id ON ratings (station_id)"))
            conn.execute(text("CREATE INDEX IF NOT EXISTS ix_ratings_partner_id ON ratings (partner_id)"))
        return

    # Generic SQL migration (e.g., PostgreSQL)
    with target_engine.begin() as conn:
        if "partner_id" not in cols_info:
            conn.execute(
                text("ALTER TABLE ratings ADD COLUMN partner_id INTEGER NULL REFERENCES delivery_partners (partner_id) ON DELETE CASCADE")
            )
        if "order_id" not in cols_info:
            conn.execute(
                text("ALTER TABLE ratings ADD COLUMN order_id INTEGER NULL UNIQUE REFERENCES fuel_orders (order_id) ON DELETE CASCADE")
            )
        if "rating_type" not in cols_info:
            conn.execute(
                text("ALTER TABLE ratings ADD COLUMN rating_type VARCHAR(30) NOT NULL DEFAULT 'station'")
            )
        if "updated_at" not in cols_info:
            conn.execute(text("ALTER TABLE ratings ADD COLUMN updated_at DATETIME NULL"))
        if not cols_info["station_id"].get("nullable", True):
            conn.execute(text("ALTER TABLE ratings ALTER COLUMN station_id DROP NOT NULL"))


def run_migrations(target_engine: Engine) -> None:
    """Safely migrate existing database schemas without losing any records."""
    from app.db.session import Base
    import app.models  # noqa: F401 - register all ORM tables before create_all

    Base.metadata.create_all(bind=target_engine)
    inspector = inspect(target_engine)
    _migrate_users_table(target_engine, inspector)
    _migrate_ratings_table(target_engine, inspector)
