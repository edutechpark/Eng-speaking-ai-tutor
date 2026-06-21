"""SQLAlchemy 2.0 ORM models mirroring db/schema.sql.

Imported only by the persistence/API layer (not by the unit-testable agent
core). pgvector column is declared optionally so the models import even where
the pgvector package is absent (it is only needed at runtime against Postgres).
"""
from __future__ import annotations

import datetime as dt
import uuid

from sqlalchemy import (
    Boolean, DateTime, Float, ForeignKey, Integer, String, Text, func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


def _uuid_pk() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)


class Learner(Base):
    __tablename__ = "learner"
    id: Mapped[uuid.UUID] = _uuid_pk()
    email: Mapped[str] = mapped_column(String, unique=True, nullable=False)
    native_language: Mapped[str] = mapped_column(String, default="ko")
    cefr_overall: Mapped[str] = mapped_column(String, default="A1")
    cefr_skills: Mapped[dict] = mapped_column(JSONB, default=dict)
    goal: Mapped[str | None] = mapped_column(Text, nullable=True)
    affective_tone: Mapped[str] = mapped_column(String, default="ok")
    streak_days: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Scenario(Base):
    __tablename__ = "scenario"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    domain: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    cefr_target: Mapped[str] = mapped_column(String, nullable=False)
    ai_role: Mapped[str] = mapped_column(Text, nullable=False)
    can_do: Mapped[str] = mapped_column(Text, nullable=False)
    opening_line: Mapped[str] = mapped_column(Text, nullable=False)


class Session(Base):
    __tablename__ = "session"
    id: Mapped[uuid.UUID] = _uuid_pk()
    learner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("learner.id"), nullable=False)
    scenario_id: Mapped[str] = mapped_column(ForeignKey("scenario.id"), nullable=False)
    started_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    ended_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    turn_count: Mapped[int] = mapped_column(Integer, default=0)
    score_summary: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    utterances: Mapped[list["Utterance"]] = relationship(back_populates="session")


class Utterance(Base):
    __tablename__ = "utterance"
    id: Mapped[uuid.UUID] = _uuid_pk()
    session_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("session.id"), nullable=False)
    speaker: Mapped[str] = mapped_column(String, nullable=False)  # learner | tutor
    text: Mapped[str] = mapped_column(Text, nullable=False)
    stt_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    pronunciation: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    audio_ref: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    session: Mapped["Session"] = relationship(back_populates="utterances")


class SrsItem(Base):
    __tablename__ = "srs_item"
    id: Mapped[uuid.UUID] = _uuid_pk()
    learner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("learner.id"), nullable=False)
    expression: Mapped[str] = mapped_column(Text, nullable=False)
    stability: Mapped[float] = mapped_column(Float, default=0.0)
    difficulty: Mapped[float] = mapped_column(Float, default=0.0)
    reps: Mapped[int] = mapped_column(Integer, default=0)
    due_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class MasteryRecord(Base):
    __tablename__ = "mastery_record"
    id: Mapped[uuid.UUID] = _uuid_pk()
    learner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("learner.id"), nullable=False)
    cando_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    scores: Mapped[dict] = mapped_column(JSONB, nullable=False)
    mastered: Mapped[bool] = mapped_column(Boolean, default=False)
    judged_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
