"""Pydantic schemas for /api/push/*."""
from __future__ import annotations

from pydantic import BaseModel, Field


class SubscriptionKeys(BaseModel):
    p256dh: str
    auth: str


class SubscribeRequest(BaseModel):
    learner_id: str = "anon"
    endpoint: str
    keys: SubscriptionKeys
    user_agent: str = Field(default="", description="Optional browser UA hint")


class UnsubscribeRequest(BaseModel):
    learner_id: str = "anon"
    endpoint: str


class SubscribeResponse(BaseModel):
    ok: bool = True


class VapidPublicKeyResponse(BaseModel):
    public_key: str         # base64url-encoded P-256 public key for applicationServerKey
    enabled: bool           # false when push is not configured server-side
