import os
from collections.abc import Generator

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import NullPool

from app.config import get_settings


class Base(DeclarativeBase):
    pass


def _make_engine(url: str):
    kwargs: dict = {"pool_pre_ping": True}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
    elif os.environ.get("VERCEL") == "1":
        # Serverless instances should not retain pooled connections between invocations.
        kwargs["poolclass"] = NullPool
        # Supabase transaction pooling cannot safely reuse named prepared statements.
        kwargs["connect_args"] = {"prepare_threshold": None}
    eng = create_engine(url, **kwargs)
    if url.startswith("sqlite"):  # used by the test suite; enforce FK cascades like PostgreSQL

        @event.listens_for(eng, "connect")
        def _fk_on(dbapi_conn, _):
            dbapi_conn.execute("PRAGMA foreign_keys=ON")

    return eng


engine = _make_engine(get_settings().database_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
