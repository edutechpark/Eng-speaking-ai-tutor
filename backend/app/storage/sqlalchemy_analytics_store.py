"""SQLAlchemy implementation of ``app.analytics.store.AnalyticsStore``.

Append-only event log. The store API is sync (matches the in-memory version),
but ``event_type`` is the enum value when filtering — we store the string
form and resurrect the enum on read.
"""
from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from sqlalchemy import select

from app.analytics.schema import AnalyticsEvent, EventType
from app.storage.models import AnalyticsEventRow


class SQLAlchemyAnalyticsStore:
    def __init__(self, session_factory) -> None:
        self._session_factory = session_factory

    def append(self, event: AnalyticsEvent) -> None:
        with self._session_factory() as session, session.begin():
            session.add(AnalyticsEventRow(
                event_uid=event.id, learner_id=event.learner_id,
                event_type=event.event_type.value, ts=event.ts,
                payload=dict(event.payload or {}),
            ))

    def list(
        self,
        learner_id: str,
        *,
        since: Optional[datetime] = None,
        event_type: Optional[EventType] = None,
    ) -> List[AnalyticsEvent]:
        with self._session_factory() as session:
            q = (
                select(AnalyticsEventRow)
                .where(AnalyticsEventRow.learner_id == learner_id)
                .order_by(AnalyticsEventRow.ts.asc())
            )
            if since is not None:
                q = q.where(AnalyticsEventRow.ts >= since)
            if event_type is not None:
                q = q.where(AnalyticsEventRow.event_type == event_type.value)
            rows = session.execute(q).scalars().all()
            return [_row_to_event(r) for r in rows]

    def iter_all(self) -> List[AnalyticsEvent]:
        """All events across all learners — for cohort-aggregation CLI."""
        with self._session_factory() as session:
            rows = session.execute(
                select(AnalyticsEventRow).order_by(AnalyticsEventRow.ts.asc())
            ).scalars().all()
            return [_row_to_event(r) for r in rows]


def _row_to_event(row: AnalyticsEventRow) -> AnalyticsEvent:
    return AnalyticsEvent(
        id=row.event_uid, learner_id=row.learner_id,
        event_type=EventType(row.event_type),
        ts=row.ts, payload=dict(row.payload or {}),
    )
