"""SQLAlchemy 2.0 ORM models for the persistence layer.

Backend-agnostic: uses the portable ``Uuid`` + ``JSON`` types (SQLAlchemy 2.0)
so the same models run against Postgres in prod AND against in-memory SQLite
in tests. The Postgres-specific schema in ``db/schema.sql`` is the production
DDL of record; these models are the runtime mirror.

Migrations: in dev/test we just call ``Base.metadata.create_all()`` from the
engine bootstrap. Production switches to Alembic once auth + multi-learner
ship (out of Phase 1 scope).
"""
from __future__ import annotations

import datetime as dt
import uuid
from typing import Optional

from sqlalchemy import (
    JSON, BigInteger, Boolean, DateTime, Float, Index, Integer, String,
    UniqueConstraint, func,
)
from sqlalchemy import Uuid as SAUuid
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


def _uuid_pk() -> Mapped[uuid.UUID]:
    return mapped_column(SAUuid, primary_key=True, default=uuid.uuid4)


# ── Agent 10 (Assessment) → MasteryStore ──────────────────────────────
class MasteryRecordRow(Base):
    """Mirrors ``curriculum.schema.MasteryRecord``.

    Composite uniqueness on (learner_id, scenario_id) so re-judging the same
    Can-Do is an UPDATE not an INSERT (matches InMemoryMasteryStore semantics).
    """
    __tablename__ = "mastery_record"

    id: Mapped[uuid.UUID] = _uuid_pk()
    learner_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    scenario_id: Mapped[str] = mapped_column(String, nullable=False)
    cefr: Mapped[str] = mapped_column(String, nullable=False)
    score_avg: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    mastered: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    last_judged_iso: Mapped[str] = mapped_column(String, default="", nullable=False)
    judged_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )

    __table_args__ = (
        UniqueConstraint("learner_id", "scenario_id", name="uq_mastery_learner_scenario"),
    )


# ── Agent 8 (Push) → PushStore ────────────────────────────────────────
class PushSubscriptionRow(Base):
    """Mirrors ``push.schema.PushSubscription``. Endpoint is the dedupe key."""
    __tablename__ = "push_subscription"

    id: Mapped[uuid.UUID] = _uuid_pk()
    learner_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    endpoint: Mapped[str] = mapped_column(String, nullable=False)
    p256dh: Mapped[str] = mapped_column(String, nullable=False)
    auth: Mapped[str] = mapped_column(String, nullable=False)
    user_agent: Mapped[str] = mapped_column(String, default="", nullable=False)
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )

    __table_args__ = (
        UniqueConstraint("learner_id", "endpoint", name="uq_push_learner_endpoint"),
    )


# ── Agent 2 (Diagnostic) → PlacementStore ─────────────────────────────
class PlacementSessionRow(Base):
    """Mirrors ``diagnostic.store.PlacementSession``.

    ``responses`` is stored as a JSON array of {probe_id, text} dicts — small
    payload, only read/written as a whole, no need for a separate child table.
    """
    __tablename__ = "placement_session"

    id: Mapped[str] = mapped_column(String, primary_key=True)        # 12-char hex
    responses: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    finalized: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )


# ── Agent 6 (SRS) → SrsStore ──────────────────────────────────────────
class SrsItemRow(Base):
    """Mirrors ``srs.schema.SrsItem``.

    Index on (learner_id, due_at) supports the ``due()`` query — that's the
    hot path the daily review screen hits every entry.
    """
    __tablename__ = "srs_item"

    id: Mapped[uuid.UUID] = _uuid_pk()
    learner_id: Mapped[str] = mapped_column(String, nullable=False)
    expression: Mapped[str] = mapped_column(String, nullable=False)
    scenario_id_origin: Mapped[str] = mapped_column(String, nullable=False)
    stability: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    difficulty: Mapped[float] = mapped_column(Float, default=0.3, nullable=False)
    reps: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    due_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_reviewed_at: Mapped[Optional[dt.datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True,
    )

    __table_args__ = (
        UniqueConstraint("learner_id", "expression", name="uq_srs_learner_expression"),
        Index("ix_srs_due", "learner_id", "due_at"),
    )


# ── Agent 7 (Analytics) → AnalyticsStore ──────────────────────────────
class AnalyticsEventRow(Base):
    """Append-only event log. Mirrors ``analytics.schema.AnalyticsEvent``."""
    __tablename__ = "analytics_event"

    # BIGSERIAL-style monotonic id; uuids would also work but BigInt is cheaper
    # for an append-only log and matches the DDL in db/schema.sql.
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    event_uid: Mapped[str] = mapped_column(String, unique=True, nullable=False)
    learner_id: Mapped[str] = mapped_column(String, nullable=False)
    event_type: Mapped[str] = mapped_column(String, nullable=False)
    ts: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    payload: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)

    __table_args__ = (
        Index("ix_analytics_learner_ts", "learner_id", "ts"),
        Index("ix_analytics_learner_type", "learner_id", "event_type"),
    )
