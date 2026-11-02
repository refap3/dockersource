from pathlib import Path
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker, DeclarativeBase

DB_PATH = Path("/app/data/netwatch.db")
DB_PATH.parent.mkdir(parents=True, exist_ok=True)

engine = create_engine(
    f"sqlite:///{DB_PATH}",
    connect_args={"check_same_thread": False},
)

SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)


class Base(DeclarativeBase):
    pass


# Columns added to `devices` after a given release → (name, SQL type + default).
# Applied idempotently via PRAGMA so existing databases upgrade in place.
_DEVICE_MIGRATIONS = [
    ("known_ips", "TEXT DEFAULT '[]'"),
    ("note", "TEXT DEFAULT ''"),
    ("user_id", "INTEGER"),
    ("protected", "BOOLEAN DEFAULT 0"),
    ("blocked", "BOOLEAN DEFAULT 0"),
    ("block_reason", "TEXT DEFAULT ''"),
    ("hw_guess", "TEXT DEFAULT ''"),
    ("os_guess", "TEXT DEFAULT ''"),
    ("fp_confidence", "INTEGER DEFAULT 0"),
    ("dhcp_fingerprint", "TEXT DEFAULT ''"),
]


def init_db():
    # Import all models so their tables register on Base.metadata.
    from app.models import (  # noqa: F401
        Device, Event, User, Schedule, ScheduleTarget, Override, Session,
    )
    Base.metadata.create_all(bind=engine)

    with engine.connect() as conn:
        existing = [row[1] for row in conn.execute(text("PRAGMA table_info(devices)"))]
        for col, ddl in _DEVICE_MIGRATIONS:
            if col not in existing:
                conn.execute(text(f"ALTER TABLE devices ADD COLUMN {col} {ddl}"))
                conn.commit()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
