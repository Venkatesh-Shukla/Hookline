from __future__ import annotations

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker

from .config import settings


def _normalise(url: str) -> str:
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://"):]
    return url


DB_URL = _normalise(settings.database_url)
engine = create_engine(
    DB_URL,
    connect_args={"check_same_thread": False} if DB_URL.startswith("sqlite") else {},
    pool_pre_ping=True,
)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def init_db() -> None:
    from . import models  # noqa: F401

    models.Base.metadata.create_all(engine)
    _migrate(models.Base)


def _migrate(base) -> None:
    """Additive, idempotent migration for databases created by older versions:
    adds missing nullable/defaulted columns and relaxes the legacy runs.sender_profile_id constraint."""
    insp = inspect(engine)
    pg = engine.dialect.name == "postgresql"
    with engine.begin() as conn:
        for table in base.metadata.sorted_tables:
            have = {c["name"]: c for c in insp.get_columns(table.name)}
            for col in table.columns:
                if col.name in have:
                    continue
                ddl = f"ALTER TABLE {table.name} ADD COLUMN {col.name} {col.type.compile(engine.dialect)}"
                if col.server_default is not None:
                    default = col.server_default.arg
                    default = default.compile(engine) if hasattr(default, "compile") else f"'{default}'"
                    ddl += f" NOT NULL DEFAULT {default}"
                conn.execute(text(ddl))
        if pg:
            cols = {c["name"]: c for c in insp.get_columns("runs")}
            if "sender_profile_id" in cols and not cols["sender_profile_id"]["nullable"]:
                for fk in insp.get_foreign_keys("runs"):
                    if fk["constrained_columns"] == ["sender_profile_id"] and fk.get("name"):
                        conn.execute(text(f'ALTER TABLE runs DROP CONSTRAINT "{fk["name"]}"'))
                conn.execute(text("ALTER TABLE runs ALTER COLUMN sender_profile_id DROP NOT NULL"))
