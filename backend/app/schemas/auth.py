"""Pydantic schemas for /api/auth/*."""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, EmailStr, Field


class RequestMagicLinkRequest(BaseModel):
    email: EmailStr


class RequestMagicLinkResponse(BaseModel):
    sent: bool = True
    # Populated only when EXPOSE_MAGIC_LINK_TOKEN=true (dev convenience).
    # Production sets it false so tokens leave only via the email provider.
    dev_token: Optional[str] = Field(
        default=None,
        description="Magic-link token, exposed in dev mode for paste-in testing.",
    )


class VerifyRequest(BaseModel):
    token: str


class LearnerOut(BaseModel):
    id: str
    email: str


class VerifyResponse(BaseModel):
    jwt: str
    learner: LearnerOut


class MeResponse(BaseModel):
    learner: Optional[LearnerOut] = None        # None when unauthenticated
