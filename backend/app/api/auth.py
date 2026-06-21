"""Magic-link + JWT authentication endpoints.

  POST /api/auth/request-magic-link   — generate one-time token for an email
  POST /api/auth/verify               — exchange token for JWT + learner
  GET  /api/auth/me                   — JWT introspection (null when anon)

Backward compat: ``current_learner_id`` (used by every other endpoint) falls
back to ``"anon"`` when no JWT is present, so unauthenticated demos still
work end-to-end.
"""
from __future__ import annotations

import logging
from typing import Optional

from fastapi import APIRouter, Header, HTTPException, status

from app.auth.dependency import _learner_id_from_header
from app.config import get_settings
from app.deps import get_auth_service, get_email_sender, get_learner_store
from app.email.sender import Outgoing
from app.email.templates import render_magic_link_email
from app.logging_conf import new_trace_id
from app.schemas.auth import (
    LearnerOut, MeResponse, RequestMagicLinkRequest, RequestMagicLinkResponse,
    VerifyRequest, VerifyResponse,
)

log = logging.getLogger("api.auth")

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/request-magic-link", response_model=RequestMagicLinkResponse)
async def request_magic_link(req: RequestMagicLinkRequest) -> RequestMagicLinkResponse:
    """Issue a one-time magic-link token for the given email.

    Dev: token included in response when ``EXPOSE_MAGIC_LINK_TOKEN=true``.
    Prod: token is delivered ONLY via the email provider hook (TODO: wire
    SMTP/transactional provider). Either way the response shape is the same.
    """
    new_trace_id()
    s = get_settings()
    if not s.jwt_secret:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Auth not configured on this server.",
        )
    link = get_auth_service().request_magic_link(req.email)
    # Build the email and dispatch through whatever sender is configured.
    # We never fail the request when delivery fails — the dev_token path
    # below remains, and we don't want to leak a "user exists" signal.
    email_msg = render_magic_link_email(
        token=link.token, app_base_url=s.app_base_url,
        ttl_minutes=s.magic_link_ttl_minutes,
    )
    delivered = get_email_sender().send(Outgoing(
        to=link.email, subject=email_msg.subject,
        text_body=email_msg.text_body, html_body=email_msg.html_body,
    ))
    log.info("auth.magic_link_issued", extra={"data": {
        "learner_id": link.learner_id,
        "expires_at": link.expires_at.isoformat(),
        "email_delivered": delivered,
    }})
    return RequestMagicLinkResponse(
        sent=True,
        dev_token=link.token if s.expose_magic_link_token else None,
    )


@router.post("/verify", response_model=VerifyResponse)
async def verify(req: VerifyRequest) -> VerifyResponse:
    new_trace_id()
    result = get_auth_service().verify_and_issue_jwt(req.token)
    if result is None:
        # One generic message — never leak which condition failed.
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Magic link is invalid or expired.",
        )
    learner, jwt_str = result
    return VerifyResponse(
        jwt=jwt_str,
        learner=LearnerOut(id=learner.id, email=learner.email),
    )


@router.get("/me", response_model=MeResponse)
async def me(authorization: Optional[str] = Header(default=None)) -> MeResponse:
    """JWT introspection. Returns ``{learner: null}`` when unauthenticated
    — useful for the frontend to decide whether to show login UI."""
    lid = _learner_id_from_header(authorization)
    if lid is None:
        return MeResponse(learner=None)
    learner = get_learner_store().get_by_id(lid)
    if learner is None:
        return MeResponse(learner=None)
    return MeResponse(learner=LearnerOut(id=learner.id, email=learner.email))
