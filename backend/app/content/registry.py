"""Unified scenario/domain registry — single import point for the API layer.

Two layers compose the catalog:
  1. Human-curated domain modules (``domain1_*.py`` … ``domain5_*.py``).
  2. Approved generated batches (``generated/*.json`` with ``approved: true``),
     merged in by ``generated_loader.merge_into_domains``. Static ids win on
     conflict — generated content can never silently override a curated
     scenario.

Adding a new curated domain is a one-liner: write ``domainN_xxx.py`` and
append its ``DOMAIN_N`` constant below. Generated content needs zero code
change — drop the approved JSON in ``app/content/generated/``.
"""
from __future__ import annotations

from typing import Dict, List

from app.content import (
    domain1_self_intro,
    domain2_university,
    domain3_hobbies,
    domain4_travel,
    domain5_career,
)
from app.content.generated_loader import merge_into_domains
from app.content.schema import Domain, Scenario

_STATIC_DOMAINS: List[Domain] = [
    domain1_self_intro.DOMAIN_1,
    domain2_university.DOMAIN_2,
    domain3_hobbies.DOMAIN_3,
    domain4_travel.DOMAIN_4,
    domain5_career.DOMAIN_5,
]

DOMAINS: List[Domain] = merge_into_domains(_STATIC_DOMAINS)

ALL_SCENARIOS: Dict[str, Scenario] = {
    s.id: s for d in DOMAINS for s in d.scenarios
}
