"""SQLAlchemy implementation of ``app.curriculum.store.MasteryStore``.

Worked example — the template the other 5 in-memory stores follow when
migrating. The Protocol contract is exactly the same as
``InMemoryMasteryStore``; this class just swaps the dict for a session.

Each method opens a short-lived session (no per-request session needed
because the stores are singletons). Upserts use the unique (learner_id,
scenario_id) constraint so re-judging the same Can-Do replaces in place,
matching the in-memory semantics.
"""
from __future__ import annotations

import datetime as dt
from typing import List

from sqlalchemy import select

from app.curriculum.schema import MasteryRecord
from app.storage.models import MasteryRecordRow


class SQLAlchemyMasteryStore:
    """Same Protocol surface as InMemoryMasteryStore; persists to SQLAlchemy."""

    def __init__(self, session_factory) -> None:
        self._session_factory = session_factory

    # ── Protocol methods ──────────────────────────────────────────────
    def record(self, learner_id: str, rec: MasteryRecord) -> None:
        with self._session_factory() as session, session.begin():
            row = session.execute(
                select(MasteryRecordRow)
                .where(MasteryRecordRow.learner_id == learner_id)
                .where(MasteryRecordRow.scenario_id == rec.scenario_id)
            ).scalar_one_or_none()
            if row is None:
                session.add(MasteryRecordRow(
                    learner_id=learner_id, scenario_id=rec.scenario_id,
                    cefr=rec.cefr, score_avg=rec.score_avg,
                    mastered=rec.mastered, last_judged_iso=rec.last_judged_iso,
                ))
            else:
                row.cefr = rec.cefr
                row.score_avg = rec.score_avg
                row.mastered = rec.mastered
                row.last_judged_iso = rec.last_judged_iso
                row.judged_at = dt.datetime.now(dt.timezone.utc)

    def list(self, learner_id: str) -> List[MasteryRecord]:
        with self._session_factory() as session:
            rows = session.execute(
                select(MasteryRecordRow)
                .where(MasteryRecordRow.learner_id == learner_id)
            ).scalars().all()
            return [_row_to_record(r) for r in rows]

    def completed_scenario_ids(self, learner_id: str) -> List[str]:
        with self._session_factory() as session:
            rows = session.execute(
                select(MasteryRecordRow.scenario_id)
                .where(MasteryRecordRow.learner_id == learner_id)
            ).scalars().all()
            return list(rows)

    def iter_all(self) -> List[MasteryRecord]:
        """All learners' records — for cohort-aggregation CLI."""
        with self._session_factory() as session:
            rows = session.execute(select(MasteryRecordRow)).scalars().all()
            return [_row_to_record(r) for r in rows]


def _row_to_record(row: MasteryRecordRow) -> MasteryRecord:
    return MasteryRecord(
        scenario_id=row.scenario_id,
        cefr=row.cefr,
        score_avg=float(row.score_avg),
        mastered=bool(row.mastered),
        last_judged_iso=row.last_judged_iso,
    )
