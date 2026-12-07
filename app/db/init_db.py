import argparse
from typing import Optional

from sqlalchemy import Engine

from app.db.migrate import run_migrations
from app.db.sample_data import seed_sample_data
from app.db.seed import seed_database
from app.db.session import Base, SessionLocal, engine
import app.models  # noqa: F401 - register all ORM models


def init_db(
    *,
    target_engine: Optional[Engine] = None,
    with_sample_data: bool = False,
) -> dict[str, int]:
    """Initialize SQLite/PostgreSQL schema, run migrations, and seed initial/sample data."""
    eng = target_engine or engine
    Base.metadata.create_all(bind=eng)
    run_migrations(eng)

    db = SessionLocal() if target_engine is None else None
    if db is None:
        from sqlalchemy.orm import sessionmaker

        SessionCls = sessionmaker(autocommit=False, autoflush=False, bind=eng)
        db = SessionCls()

    try:
        seed_database(db)
        if with_sample_data:
            return seed_sample_data(db)
        return {"initialized": 1}
    finally:
        db.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Initialize SmartFuel SQLite database.")
    parser.add_argument(
        "--sample",
        action="store_true",
        help="Also populate pilot sample data across all 16 SRS entities.",
    )
    args = parser.parse_args()
    summary = init_db(with_sample_data=args.sample)
    print("SmartFuel database initialized:", summary)


if __name__ == "__main__":
    main()
