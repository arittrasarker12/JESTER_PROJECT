from sqlalchemy import Engine, inspect, text


def run_migrations(target_engine: Engine) -> None:
    """Safely migrate existing database schemas without losing any records."""
    inspector = inspect(target_engine)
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

    if not statements:
        return

    with target_engine.begin() as conn:
        for stmt in statements:
            conn.execute(text(stmt))
