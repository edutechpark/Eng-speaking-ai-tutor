"""init — 5 stores' tables

Revision ID: 0001
Revises:
Create Date: 2026-06-15 00:00:00.000000

Captures the state of ``app/storage/models.py`` at the time persistence was
turned on. Each table mirrors one in-memory store:

  mastery_record        ← Agent 10 (Assessment) → MasteryStore
  push_subscription     ← Agent 8 (Push)        → PushStore
  placement_session     ← Agent 2 (Diagnostic)  → PlacementStore
  srs_item              ← Agent 6 (SRS)         → SrsStore
  analytics_event       ← Agent 7 (Analytics)   → AnalyticsStore

Indexes match the hot paths called out in the store implementations
(``due_at`` for SRS, ``(learner_id, ts)`` for analytics, etc.).
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ── mastery_record ────────────────────────────────────────────────
    op.create_table(
        "mastery_record",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("learner_id", sa.String(), nullable=False),
        sa.Column("scenario_id", sa.String(), nullable=False),
        sa.Column("cefr", sa.String(), nullable=False),
        sa.Column("score_avg", sa.Float(), nullable=False, server_default="0"),
        sa.Column("mastered", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("last_judged_iso", sa.String(), nullable=False, server_default=""),
        sa.Column("judged_at", sa.DateTime(timezone=True),
                  server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("learner_id", "scenario_id",
                            name="uq_mastery_learner_scenario"),
    )
    op.create_index("ix_mastery_record_learner_id", "mastery_record", ["learner_id"])

    # ── push_subscription ─────────────────────────────────────────────
    op.create_table(
        "push_subscription",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("learner_id", sa.String(), nullable=False),
        sa.Column("endpoint", sa.String(), nullable=False),
        sa.Column("p256dh", sa.String(), nullable=False),
        sa.Column("auth", sa.String(), nullable=False),
        sa.Column("user_agent", sa.String(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("learner_id", "endpoint",
                            name="uq_push_learner_endpoint"),
    )
    op.create_index("ix_push_subscription_learner_id", "push_subscription",
                    ["learner_id"])

    # ── placement_session ─────────────────────────────────────────────
    op.create_table(
        "placement_session",
        sa.Column("id", sa.String(), primary_key=True, nullable=False),
        sa.Column("responses", sa.JSON(), nullable=False),
        sa.Column("finalized", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  server_default=sa.func.now(), nullable=False),
    )

    # ── srs_item ──────────────────────────────────────────────────────
    op.create_table(
        "srs_item",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("learner_id", sa.String(), nullable=False),
        sa.Column("expression", sa.String(), nullable=False),
        sa.Column("scenario_id_origin", sa.String(), nullable=False),
        sa.Column("stability", sa.Float(), nullable=False, server_default="1.0"),
        sa.Column("difficulty", sa.Float(), nullable=False, server_default="0.3"),
        sa.Column("reps", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("learner_id", "expression",
                            name="uq_srs_learner_expression"),
    )
    op.create_index("ix_srs_due", "srs_item", ["learner_id", "due_at"])

    # ── analytics_event ───────────────────────────────────────────────
    op.create_table(
        "analytics_event",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
                  primary_key=True, autoincrement=True, nullable=False),
        sa.Column("event_uid", sa.String(), unique=True, nullable=False),
        sa.Column("learner_id", sa.String(), nullable=False),
        sa.Column("event_type", sa.String(), nullable=False),
        sa.Column("ts", sa.DateTime(timezone=True), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
    )
    op.create_index("ix_analytics_learner_ts", "analytics_event",
                    ["learner_id", "ts"])
    op.create_index("ix_analytics_learner_type", "analytics_event",
                    ["learner_id", "event_type"])


def downgrade() -> None:
    op.drop_index("ix_analytics_learner_type", table_name="analytics_event")
    op.drop_index("ix_analytics_learner_ts", table_name="analytics_event")
    op.drop_table("analytics_event")

    op.drop_index("ix_srs_due", table_name="srs_item")
    op.drop_table("srs_item")

    op.drop_table("placement_session")

    op.drop_index("ix_push_subscription_learner_id", table_name="push_subscription")
    op.drop_table("push_subscription")

    op.drop_index("ix_mastery_record_learner_id", table_name="mastery_record")
    op.drop_table("mastery_record")
