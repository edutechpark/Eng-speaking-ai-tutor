"""Content Generator (Agent 9) data model.

Three layers:
  - ``ContentRequest``     — what the caller wants.
  - ``GeneratedScenario``  — same shape as ``content.schema.Scenario`` so
                              it can be promoted into the static registry
                              once approved.
  - ``GeneratedBatch``     — file format on disk in ``app/content/generated/``.
                              The ``approved`` flag is the human-in-the-loop
                              gate: registry only auto-loads when True.

Pedagogy: AGENTS.md §Agent 9 explicitly calls out "교육 전문가 검수(human-in-
the-loop) 후 배포". This schema is the file boundary that enforces it.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List


ALLOWED_CEFR = {"A1", "A2", "B1", "B2", "C1", "C2"}
MIN_KEY_EXPRESSIONS = 4
ALLOWED_DOMAINS = {1, 2, 3, 4, 5}


@dataclass(frozen=True)
class ContentRequest:
    domain: int
    cefr_target: str
    count: int = 2
    can_do_hint: str = ""        # optional: nudge what Can-Do to design around
    id_prefix: str = ""          # optional: e.g. "d4_gen_" — auto if blank


@dataclass(frozen=True)
class GeneratedScenario:
    """Mirrors content.schema.Scenario field-for-field — promote with a copy."""
    id: str
    domain: int
    title: str
    cefr_target: str
    ai_role: str
    can_do: str
    key_expressions: List[str]
    opening_line: str


@dataclass
class GeneratedBatch:
    """On-disk batch in ``app/content/generated/{filename}.json``."""
    generated_at_iso: str
    request: ContentRequest
    scenarios: List[GeneratedScenario] = field(default_factory=list)
    approved: bool = False                              # human-review gate
    rationale_en: str = ""                              # optional LLM rationale

    def to_json_dict(self) -> dict:
        return {
            "generated_at_iso": self.generated_at_iso,
            "approved": self.approved,
            "rationale_en": self.rationale_en,
            "request": {
                "domain": self.request.domain,
                "cefr_target": self.request.cefr_target,
                "count": self.request.count,
                "can_do_hint": self.request.can_do_hint,
                "id_prefix": self.request.id_prefix,
            },
            "scenarios": [
                {
                    "id": s.id, "domain": s.domain, "title": s.title,
                    "cefr_target": s.cefr_target, "ai_role": s.ai_role,
                    "can_do": s.can_do, "key_expressions": list(s.key_expressions),
                    "opening_line": s.opening_line,
                }
                for s in self.scenarios
            ],
        }


# ── Validation ────────────────────────────────────────────────────────
def validate_scenario(s: GeneratedScenario, *, expected_domain: int) -> List[str]:
    """Return a list of validation problems; empty list = passes."""
    problems: List[str] = []
    if s.domain != expected_domain:
        problems.append(f"domain mismatch: expected {expected_domain}, got {s.domain}")
    if not s.id.startswith(f"d{expected_domain}_"):
        problems.append(f"id prefix must start with 'd{expected_domain}_', got '{s.id}'")
    if s.cefr_target not in ALLOWED_CEFR:
        problems.append(f"invalid cefr_target '{s.cefr_target}'")
    if not s.title.strip():
        problems.append("title is empty")
    if not s.can_do.strip():
        problems.append("can_do is empty")
    if not s.ai_role.strip():
        problems.append("ai_role is empty")
    if not s.opening_line.strip():
        problems.append("opening_line is empty")
    if len(s.key_expressions) < MIN_KEY_EXPRESSIONS:
        problems.append(
            f"key_expressions must have >= {MIN_KEY_EXPRESSIONS} (got {len(s.key_expressions)})"
        )
    return problems


def validate_request(req: ContentRequest) -> List[str]:
    problems: List[str] = []
    if req.domain not in ALLOWED_DOMAINS:
        problems.append(f"domain must be in {sorted(ALLOWED_DOMAINS)}")
    if req.cefr_target not in ALLOWED_CEFR:
        problems.append(f"cefr_target must be in {sorted(ALLOWED_CEFR)}")
    if not (1 <= req.count <= 10):
        problems.append("count must be in 1..10")
    return problems
