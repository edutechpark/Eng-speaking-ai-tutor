"""SQLAlchemy implementation of ``app.srs.store.SrsStore``.

Hot path: ``due(learner_id, now)`` — daily-review screen. The
``ix_srs_due`` composite index on (learner_id, due_at) keeps that O(log N)
even with many cards per learner.
"""
from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from sqlalchemy import func, select

from app.srs.schema import SrsItem
from app.storage.models import SrsItemRow


class SQLAlchemySrsStore:
    def __init__(self, session_factory) -> None:
        self._session_factory = session_factory

    def upsert(self, item: SrsItem) -> SrsItem:
        with self._session_factory() as session, session.begin():
            row = session.execute(
                select(SrsItemRow)
                .where(SrsItemRow.learner_id == item.learner_id)
                .where(SrsItemRow.expression == item.expression)
            ).scalar_one_or_none()
            if row is None:
                session.add(SrsItemRow(
                    learner_id=item.learner_id, expression=item.expression,
                    scenario_id_origin=item.scenario_id_origin,
                    stability=item.stability, difficulty=item.difficulty,
                    reps=item.reps, due_at=item.due_at,
                    created_at=item.created_at,
                    last_reviewed_at=item.last_reviewed_at,
                ))
            else:
                row.scenario_id_origin = item.scenario_id_origin
                row.stability = item.stability
                row.difficulty = item.difficulty
                row.reps = item.reps
                row.due_at = item.due_at
                row.last_reviewed_at = item.last_reviewed_at
        return item

    def get(self, learner_id: str, expression: str) -> Optional[SrsItem]:
        with self._session_factory() as session:
            row = session.execute(
                select(SrsItemRow)
                .where(SrsItemRow.learner_id == learner_id)
                .where(SrsItemRow.expression == expression)
            ).scalar_one_or_none()
            return _row_to_item(row) if row else None

    def list(self, learner_id: str) -> List[SrsItem]:
        with self._session_factory() as session:
            rows = session.execute(
                select(SrsItemRow).where(SrsItemRow.learner_id == learner_id)
            ).scalars().all()
            return [_row_to_item(r) for r in rows]

    def due(self, learner_id: str, now: datetime, *, limit: int = 20) -> List[SrsItem]:
        with self._session_factory() as session:
            rows = session.execute(
                select(SrsItemRow)
                .where(SrsItemRow.learner_id == learner_id)
                .where(SrsItemRow.due_at <= now)
                .order_by(SrsItemRow.due_at.asc())
                .limit(limit)
            ).scalars().all()
            return [_row_to_item(r) for r in rows]

    def count_due(self, learner_id: str, now: datetime) -> int:
        with self._session_factory() as session:
            return int(session.execute(
                select(func.count(SrsItemRow.id))
                .where(SrsItemRow.learner_id == learner_id)
                .where(SrsItemRow.due_at <= now)
            ).scalar_one())


def _row_to_item(row: SrsItemRow) -> SrsItem:
    return SrsItem(
        learner_id=row.learner_id, expression=row.expression,
        scenario_id_origin=row.scenario_id_origin,
        stability=float(row.stability), difficulty=float(row.difficulty),
        reps=int(row.reps), due_at=row.due_at,
        created_at=row.created_at, last_reviewed_at=row.last_reviewed_at,
    )
