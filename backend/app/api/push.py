"""Push notification subscription endpoints + public-key handshake.

  GET  /api/push/vapid-public-key   — frontend uses this for applicationServerKey
  POST /api/push/subscribe          — learner-side opt-in handshake
  POST /api/push/unsubscribe        — explicit revoke (browsers also auto-expire)

Sending pushes is offline (cron-friendly CLI in ``scripts/push_daily.py``);
keeping it out of the request path means a slow push provider never blocks
a learner's request and we don't need per-request worker plumbing.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends

from app.auth.dependency import current_learner_id
from app.config import get_settings
from app.deps import get_push_store
from app.logging_conf import new_trace_id
from app.push.schema import PushSubscription
from app.schemas.push import (
    SubscribeRequest, SubscribeResponse, UnsubscribeRequest,
    VapidPublicKeyResponse,
)

router = APIRouter(prefix="/api/push", tags=["push"])


@router.get("/vapid-public-key", response_model=VapidPublicKeyResponse)
async def vapid_public_key() -> VapidPublicKeyResponse:
    """Returns the server's VAPID public key + an ``enabled`` flag.

    The frontend uses ``enabled=false`` to hide the opt-in UI gracefully
    when push is disabled (no keys configured).
    """
    s = get_settings()
    return VapidPublicKeyResponse(
        public_key=s.vapid_public_key,
        enabled=bool(s.vapid_public_key and s.vapid_private_key),
    )


@router.post("/subscribe", response_model=SubscribeResponse)
async def subscribe(
    req: SubscribeRequest,
    learner_id: str = Depends(current_learner_id),
) -> SubscribeResponse:
    new_trace_id()
    # Auth-derived learner_id wins over the body field — prevents a logged-in
    # user from accidentally subscribing under "anon" (or vice versa).
    get_push_store().upsert(PushSubscription(
        learner_id=learner_id,
        endpoint=req.endpoint,
        p256dh=req.keys.p256dh,
        auth=req.keys.auth,
        user_agent=req.user_agent,
    ))
    return SubscribeResponse(ok=True)


@router.post("/unsubscribe", response_model=SubscribeResponse)
async def unsubscribe(
    req: UnsubscribeRequest,
    learner_id: str = Depends(current_learner_id),
) -> SubscribeResponse:
    new_trace_id()
    get_push_store().remove(learner_id, req.endpoint)
    return SubscribeResponse(ok=True)
