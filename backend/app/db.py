import logging
from contextlib import contextmanager

from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from .config import settings

log = logging.getLogger("stocksense.db")
engine = create_engine(settings.database_url, pool_size=10, max_overflow=10, pool_pre_ping=True)
SessionLocal = sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db():
    with SessionLocal() as s:
        yield s


@contextmanager
def session():
    with SessionLocal() as s:
        try:
            yield s
            s.commit()
        except Exception:
            s.rollback()
            raise


def init_db():
    from . import models  # noqa: F401  registers the tables

    with engine.begin() as c:
        c.execute(text("SELECT pg_advisory_xact_lock(7236001)"))  # two workers may start together
        Base.metadata.create_all(c)
    if settings.timescale:
        try:
            with engine.begin() as c:
                if not c.execute(text("SELECT 1 FROM pg_available_extensions WHERE name='timescaledb'")).scalar():
                    log.info("TimescaleDB is not installed: using plain PostgreSQL tables")
                    return
                c.execute(text("CREATE EXTENSION IF NOT EXISTS timescaledb"))
                for t in ("readings", "env_readings"):
                    c.execute(text(f"SELECT create_hypertable('{t}', 'time', if_not_exists => TRUE, migrate_data => TRUE)"))
        except Exception as e:  # a plain table works too, only slower on years of data
            log.warning("TimescaleDB set-up skipped: %s", e)
