"""Composition root — builds singletons (LLM client, voice adapters, orchestrator)
from Settings. Endpoints import these getters rather than constructing clients.
"""
from __future__ import annotations

from functools import lru_cache

from app.agents.analytics import LearningAnalytics
from app.agents.orchestrator import Orchestrator
from app.agents.srs import SrsAgent
from app.analytics.store import AnalyticsStore
from app.auth.service import AuthService
from app.auth.store import (
    InMemoryLearnerStore, InMemoryMagicLinkStore, LearnerStore, MagicLinkStore,
)
from app.config import get_settings
from app.curriculum.store import MasteryStore
from app.diagnostic.store import PlacementStore
from app.feedback.runner import FeedbackRunner
from app.llm.client import ClaudeClient
from app.llm.models import Tier
from app.push.sender import make_sender
from app.push.store import PushStore
from app.srs.store import SrsStore
from app.voice.pronunciation import make_pronunciation
from app.voice.stt import make_stt
from app.voice.tts import make_tts


@lru_cache
def get_llm() -> ClaudeClient:
    s = get_settings()
    return ClaudeClient(
        api_key=s.anthropic_api_key,
        model_overrides={
            Tier.REALTIME: s.model_realtime,
            Tier.BALANCED: s.model_balanced,
            Tier.DEEP: s.model_deep,
        },
    )


@lru_cache
def get_orchestrator() -> Orchestrator:
    return Orchestrator(get_llm())


@lru_cache
def get_feedback_runner() -> FeedbackRunner:
    return FeedbackRunner(get_llm())


@lru_cache
def get_placement_store() -> PlacementStore:
    from app.storage.factory import make_placement_store
    s = get_settings()
    return make_placement_store(s.storage_backend, s.database_url)


@lru_cache
def get_mastery_store() -> MasteryStore:
    """Mastery store — backend chosen by ``STORAGE_BACKEND``.

    Default ``memory`` keeps Phase 1 behavior (zero infra to start). Set
    ``STORAGE_BACKEND=sqlite`` for persistence on a single host, or
    ``postgres`` + a real ``DATABASE_URL`` for prod.
    """
    from app.storage.factory import make_mastery_store
    s = get_settings()
    return make_mastery_store(s.storage_backend, s.database_url)


@lru_cache
def get_srs_store() -> SrsStore:
    from app.storage.factory import make_srs_store
    s = get_settings()
    return make_srs_store(s.storage_backend, s.database_url)


@lru_cache
def get_srs_agent() -> SrsAgent:
    return SrsAgent(get_srs_store(), get_llm())


@lru_cache
def get_analytics_store() -> AnalyticsStore:
    from app.storage.factory import make_analytics_store
    s = get_settings()
    return make_analytics_store(s.storage_backend, s.database_url)


@lru_cache
def get_push_store() -> PushStore:
    from app.storage.factory import make_push_store
    s = get_settings()
    return make_push_store(s.storage_backend, s.database_url)


@lru_cache
def get_push_sender():       # Optional[VapidPushSender]
    s = get_settings()
    return make_sender(
        vapid_private_key=s.vapid_private_key,
        vapid_subject=s.vapid_subject,
    )


@lru_cache
def get_learner_store() -> LearnerStore:
    return InMemoryLearnerStore()


@lru_cache
def get_magic_link_store() -> MagicLinkStore:
    return InMemoryMagicLinkStore()


@lru_cache
def get_auth_service() -> AuthService:
    s = get_settings()
    return AuthService(
        learners=get_learner_store(),
        links=get_magic_link_store(),
        jwt_secret=s.jwt_secret,
        magic_link_ttl_seconds=s.magic_link_ttl_minutes * 60,
    )


@lru_cache
def get_email_sender():
    from app.email.sender import SmtpConfig, make_sender
    s = get_settings()
    return make_sender(
        provider=s.email_provider,
        smtp_cfg=SmtpConfig(
            host=s.smtp_host, port=s.smtp_port,
            user=s.smtp_user, password=s.smtp_password,
            use_starttls=s.smtp_use_starttls,
            from_address=s.email_from,
        ),
    )


@lru_cache
def get_analytics_agent() -> LearningAnalytics:
    return LearningAnalytics(
        analytics_store=get_analytics_store(),
        mastery_store=get_mastery_store(),
        srs_agent=get_srs_agent(),
        llm=get_llm(),
    )


@lru_cache
def get_stt():
    s = get_settings()
    return make_stt(s.stt_provider, deepgram_key=s.deepgram_api_key, azure_key=s.azure_speech_key)


@lru_cache
def get_tts():
    s = get_settings()
    return make_tts(s.tts_provider, elevenlabs_key=s.elevenlabs_api_key, azure_key=s.azure_speech_key)


@lru_cache
def get_pronunciation():
    s = get_settings()
    return make_pronunciation(
        s.pronunciation_provider, azure_key=s.azure_speech_key, azure_region=s.azure_speech_region
    )
