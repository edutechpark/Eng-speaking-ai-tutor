"""In-memory placement-session store.

Phase 1 scaffolding so the diagnostic endpoint runs without a database.
Swap point for production: replace ``InMemoryPlacementStore`` with a
SQLAlchemy-backed implementation against the ``learner`` / placement tables
(DEVELOPMENT_PLAN §9). The PlacementStore Protocol is the contract.
"""
from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Protocol

from app.diagnostic.schema import ProbeResponse


@dataclass
class PlacementSession:
    id: str
    responses: List[ProbeResponse] = field(default_factory=list)
    finalized: bool = False


class PlacementStore(Protocol):
    def create(self) -> PlacementSession: ...
    def get(self, sid: str) -> Optional[PlacementSession]: ...
    def add_response(self, sid: str, response: ProbeResponse) -> PlacementSession: ...
    def finalize(self, sid: str) -> PlacementSession: ...


class InMemoryPlacementStore:
    def __init__(self) -> None:
        self._sessions: Dict[str, PlacementSession] = {}
        self._lock = threading.Lock()

    def create(self) -> PlacementSession:
        sid = uuid.uuid4().hex[:12]
        s = PlacementSession(id=sid)
        with self._lock:
            self._sessions[sid] = s
        return s

    def get(self, sid: str) -> Optional[PlacementSession]:
        return self._sessions.get(sid)

    def add_response(self, sid: str, response: ProbeResponse) -> PlacementSession:
        with self._lock:
            s = self._sessions[sid]
            if s.finalized:
                raise ValueError(f"placement {sid} already finalized")
            # idempotent: replace any prior response for the same probe
            s.responses = [r for r in s.responses if r.probe_id != response.probe_id]
            s.responses.append(response)
            return s

    def finalize(self, sid: str) -> PlacementSession:
        with self._lock:
            s = self._sessions[sid]
            s.finalized = True
            return s
