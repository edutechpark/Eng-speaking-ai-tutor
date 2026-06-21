"""SQLAlchemy implementation of ``app.diagnostic.store.PlacementStore``.

``responses`` is small and only read/written as a whole (we ship it to the
Diagnostic agent on finalize), so we keep it as a JSON column rather than a
child table — much simpler, same semantics.
"""
from __future__ import annotations

import uuid
from typing import Optional


from app.diagnostic.schema import ProbeResponse
from app.diagnostic.store import PlacementSession
from app.storage.models import PlacementSessionRow


class SQLAlchemyPlacementStore:
    def __init__(self, session_factory) -> None:
        self._session_factory = session_factory

    def create(self) -> PlacementSession:
        sid = uuid.uuid4().hex[:12]
        with self._session_factory() as session, session.begin():
            session.add(PlacementSessionRow(id=sid, responses=[], finalized=False))
        return PlacementSession(id=sid)

    def get(self, sid: str) -> Optional[PlacementSession]:
        with self._session_factory() as session:
            row = session.get(PlacementSessionRow, sid)
            return _row_to_session(row) if row else None

    def add_response(self, sid: str, response: ProbeResponse) -> PlacementSession:
        with self._session_factory() as session, session.begin():
            row = session.get(PlacementSessionRow, sid)
            if row is None:
                raise KeyError(sid)
            if row.finalized:
                raise ValueError(f"placement {sid} already finalized")
            # Idempotent: replace any prior response for the same probe.
            kept = [r for r in row.responses if r.get("probe_id") != response.probe_id]
            kept.append({"probe_id": response.probe_id, "text": response.text})
            row.responses = kept                      # SQLAlchemy detects assignment
        # Re-read so the caller sees the persisted shape.
        return self.get(sid)

    def finalize(self, sid: str) -> PlacementSession:
        with self._session_factory() as session, session.begin():
            row = session.get(PlacementSessionRow, sid)
            if row is None:
                raise KeyError(sid)
            row.finalized = True
        return self.get(sid)


def _row_to_session(row: PlacementSessionRow) -> PlacementSession:
    return PlacementSession(
        id=row.id,
        responses=[
            ProbeResponse(probe_id=str(r.get("probe_id", "")),
                          text=str(r.get("text", "")))
            for r in (row.responses or [])
        ],
        finalized=bool(row.finalized),
    )
