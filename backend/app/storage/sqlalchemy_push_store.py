"""SQLAlchemy implementation of ``app.push.store.PushStore``.

Follows the worked-example template established by
``sqlalchemy_mastery_store.py``: short-lived session per method, upsert via
the composite unique key (learner_id, endpoint), Protocol surface
identical to the in-memory version.
"""
from __future__ import annotations

from typing import List

from sqlalchemy import select

from app.push.schema import PushSubscription
from app.storage.models import PushSubscriptionRow


class SQLAlchemyPushStore:
    def __init__(self, session_factory) -> None:
        self._session_factory = session_factory

    def upsert(self, sub: PushSubscription) -> None:
        with self._session_factory() as session, session.begin():
            row = session.execute(
                select(PushSubscriptionRow)
                .where(PushSubscriptionRow.learner_id == sub.learner_id)
                .where(PushSubscriptionRow.endpoint == sub.endpoint)
            ).scalar_one_or_none()
            if row is None:
                session.add(PushSubscriptionRow(
                    learner_id=sub.learner_id, endpoint=sub.endpoint,
                    p256dh=sub.p256dh, auth=sub.auth, user_agent=sub.user_agent,
                ))
            else:
                row.p256dh = sub.p256dh
                row.auth = sub.auth
                row.user_agent = sub.user_agent

    def remove(self, learner_id: str, endpoint: str) -> bool:
        with self._session_factory() as session, session.begin():
            row = session.execute(
                select(PushSubscriptionRow)
                .where(PushSubscriptionRow.learner_id == learner_id)
                .where(PushSubscriptionRow.endpoint == endpoint)
            ).scalar_one_or_none()
            if row is None:
                return False
            session.delete(row)
            return True

    def list_for(self, learner_id: str) -> List[PushSubscription]:
        with self._session_factory() as session:
            rows = session.execute(
                select(PushSubscriptionRow)
                .where(PushSubscriptionRow.learner_id == learner_id)
            ).scalars().all()
            return [_row_to_subscription(r) for r in rows]

    def all_subscriptions(self) -> List[PushSubscription]:
        with self._session_factory() as session:
            rows = session.execute(select(PushSubscriptionRow)).scalars().all()
            return [_row_to_subscription(r) for r in rows]


def _row_to_subscription(row: PushSubscriptionRow) -> PushSubscription:
    return PushSubscription(
        learner_id=row.learner_id, endpoint=row.endpoint,
        p256dh=row.p256dh, auth=row.auth, user_agent=row.user_agent,
    )
