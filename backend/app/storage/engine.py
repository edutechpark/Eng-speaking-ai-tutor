"""SQLAlchemy engine + session factory (sync).

Backend selection (``STORAGE_BACKEND`` env, default ``memory``):
  * ``memory``   — no engine; ``get_engine`` returns None. The factory in
                   ``app/storage/factory.py`` keeps the InMemory* stores.
  * ``sqlite``   — stdlib ``sqlite3`` driver via ``sqlite://``. Default URL is
                   ``sqlite:///./tutor.db``; tests override with
                   ``sqlite:///:memory:``. No extra packages needed.
  * ``postgres`` — uses ``DATABASE_URL`` verbatim (rewriting the asyncpg
                   scheme back to psycopg2 if necessary).

We chose sync over async SQLAlchemy here on purpose: the existing store
Protocols are sync, callers are simple CRUD, and the SQLite stdlib driver
needs no extras. FastAPI handlers can still await — sync calls from within
an async handler are tolerable for fast indexed queries; revisit when a
real perf issue appears.

Bootstrap: ``init_storage()`` runs ``Base.metadata.create_all`` so dev/SQLite
just works. Production should switch to Alembic against Postgres.
"""
from __future__ import annotations

import logging
import threading
from typing import Optional, Tuple

from app.storage.models import Base

log = logging.getLogger("storage.engine")

_lock = threading.Lock()
_engine = None
_session_factory = None
_initialized = False


def _build_engine_and_factory(database_url: str):
    """Create the sync engine + sessionmaker. Lazy SQLAlchemy import."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    engine = create_engine(database_url, future=True, pool_pre_ping=True)
    factory = sessionmaker(engine, expire_on_commit=False, future=True)
    return engine, factory


def get_engine(backend: str, database_url: str) -> Tuple[Optional[object], Optional[object]]:
    """Return (engine, session_factory) for the chosen backend, or (None, None)."""
    global _engine, _session_factory
    if backend == "memory":
        return None, None
    if _engine is not None:
        return _engine, _session_factory
    with _lock:
        if _engine is None:
            url = _resolve_url(backend, database_url)
            _engine, _session_factory = _build_engine_and_factory(url)
            log.info("storage.engine_initialized", extra={"data": {
                "backend": backend, "url_kind": _url_kind(url),
            }})
    return _engine, _session_factory


def _resolve_url(backend: str, database_url: str) -> str:
    if backend == "sqlite":
        if database_url.startswith("sqlite"):
            return database_url
        return "sqlite:///./tutor.db"
    if backend == "postgres":
        # Allow users to leave ``+asyncpg`` in the URL (matches our compose
        # default); SQLAlchemy will still route to the right driver class.
        return database_url
    raise ValueError(f"unknown STORAGE_BACKEND '{backend}'")


def _url_kind(url: str) -> str:
    if url.startswith("sqlite"):
        return "memory" if ":memory:" in url else "sqlite-file"
    return "postgres"


def init_storage(backend: str, database_url: str) -> None:
    """Create tables when needed; safe to call repeatedly.

    Bootstrap policy:
      sqlite   — ``Base.metadata.create_all``. Used by dev + tests; in-memory
                 SQLite has no prior schema to migrate.
      postgres — NO-OP. Alembic owns the schema in prod; calling create_all
                 against a managed database would silently bypass migrations
                 and put us out of sync. Run ``make db-migrate`` instead.
    """
    global _initialized
    if backend == "memory" or _initialized:
        return
    engine, _ = get_engine(backend, database_url)
    if engine is None:
        return
    if backend == "sqlite":
        Base.metadata.create_all(engine)
    # postgres: skip — Alembic is the source of truth.
    _initialized = True


def reset_for_tests() -> None:
    """Drop cached engine — used by test fixtures."""
    global _engine, _session_factory, _initialized
    if _engine is not None:
        try:
            _engine.dispose()
        except Exception:    # pragma: no cover - best effort
            pass
    _engine = None
    _session_factory = None
    _initialized = False
