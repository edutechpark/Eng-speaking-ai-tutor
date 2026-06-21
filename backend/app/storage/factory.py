"""Backend factory — returns the right store implementation per ``STORAGE_BACKEND``.

Adding a new persistent store means:
  1. Add the row model in ``models.py``.
  2. Implement ``SQLAlchemy<X>Store`` in a sibling module (template:
     ``sqlalchemy_mastery_store.py``).
  3. Add a ``make_<x>_store`` function here mirroring the pattern below.
  4. Replace the direct ``InMemory*Store()`` call in ``deps.py`` with the factory.

SQLAlchemy implementations are imported lazily inside each ``make_*`` so the
factory module stays importable without SQLAlchemy installed (stdlib-only
test environments).
"""
from __future__ import annotations

from app.analytics.store import AnalyticsStore, InMemoryAnalyticsStore
from app.curriculum.store import InMemoryMasteryStore, MasteryStore
from app.diagnostic.store import InMemoryPlacementStore, PlacementStore
from app.push.store import InMemoryPushStore, PushStore
from app.srs.store import InMemorySrsStore, SrsStore


def _session_factory_for(backend: str, database_url: str):
    from app.storage.engine import get_engine, init_storage
    init_storage(backend, database_url)
    _, sf = get_engine(backend, database_url)
    return sf


def make_mastery_store(backend: str, database_url: str) -> MasteryStore:
    if backend == "memory":
        return InMemoryMasteryStore()
    from app.storage.sqlalchemy_mastery_store import SQLAlchemyMasteryStore
    return SQLAlchemyMasteryStore(_session_factory_for(backend, database_url))


def make_push_store(backend: str, database_url: str) -> PushStore:
    if backend == "memory":
        return InMemoryPushStore()
    from app.storage.sqlalchemy_push_store import SQLAlchemyPushStore
    return SQLAlchemyPushStore(_session_factory_for(backend, database_url))


def make_placement_store(backend: str, database_url: str) -> PlacementStore:
    if backend == "memory":
        return InMemoryPlacementStore()
    from app.storage.sqlalchemy_placement_store import SQLAlchemyPlacementStore
    return SQLAlchemyPlacementStore(_session_factory_for(backend, database_url))


def make_srs_store(backend: str, database_url: str) -> SrsStore:
    if backend == "memory":
        return InMemorySrsStore()
    from app.storage.sqlalchemy_srs_store import SQLAlchemySrsStore
    return SQLAlchemySrsStore(_session_factory_for(backend, database_url))


def make_analytics_store(backend: str, database_url: str) -> AnalyticsStore:
    if backend == "memory":
        return InMemoryAnalyticsStore()
    from app.storage.sqlalchemy_analytics_store import SQLAlchemyAnalyticsStore
    return SQLAlchemyAnalyticsStore(_session_factory_for(backend, database_url))
