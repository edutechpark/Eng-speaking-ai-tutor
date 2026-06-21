"""Email sender adapters (Protocol + factory).

Two backends:
  - ``console``: logs the magic-link to stdout (dev default — zero infra).
  - ``smtp``: stdlib ``smtplib`` + ``ssl``; works with Gmail/Postmark/Mailgun/etc.

Add SES later by following the same Protocol — lazy boto3 import, factory
entry. Pattern matches the voice / push providers.
"""
from __future__ import annotations

import logging
import smtplib
import ssl
from dataclasses import dataclass
from email.message import EmailMessage
from typing import Protocol

log = logging.getLogger("email.sender")


@dataclass(frozen=True)
class Outgoing:
    to: str
    subject: str
    text_body: str
    html_body: str = ""


class EmailSender(Protocol):
    def send(self, msg: Outgoing) -> bool:
        """Return True on accepted-by-server; never raise. Caller may surface
        a generic "sent" message regardless so it can't be used as a
        learner-existence oracle."""
        ...


class ConsoleEmailSender:
    """Logs the message at INFO. Lets the full auth loop run without SMTP."""

    def send(self, msg: Outgoing) -> bool:
        log.info(
            "email.console_send",
            extra={"data": {
                "to": msg.to, "subject": msg.subject,
                # Truncate body in logs — full content not useful in tail -f.
                "body_preview": msg.text_body[:200],
            }},
        )
        return True


@dataclass
class SmtpConfig:
    host: str
    port: int = 587
    user: str = ""
    password: str = ""
    use_starttls: bool = True
    from_address: str = ""


class SmtpEmailSender:
    """Plain stdlib SMTP. STARTTLS by default (port 587). For implicit
    TLS (port 465) we'd add an SMTPS path — left as a follow-up since
    most providers prefer 587 + STARTTLS in 2026."""

    def __init__(self, cfg: SmtpConfig) -> None:
        if not cfg.host or not cfg.from_address:
            raise ValueError("SMTP_HOST and EMAIL_FROM are required")
        self._cfg = cfg

    def send(self, msg: Outgoing) -> bool:
        em = EmailMessage()
        em["Subject"] = msg.subject
        em["From"] = self._cfg.from_address
        em["To"] = msg.to
        em.set_content(msg.text_body)
        if msg.html_body:
            em.add_alternative(msg.html_body, subtype="html")

        cfg = self._cfg
        try:
            with smtplib.SMTP(cfg.host, cfg.port, timeout=10) as smtp:
                if cfg.use_starttls:
                    smtp.starttls(context=ssl.create_default_context())
                if cfg.user:
                    smtp.login(cfg.user, cfg.password)
                smtp.send_message(em)
            return True
        except Exception as e:                              # pragma: no cover
            log.warning("email.smtp_failed",
                        extra={"data": {"to": msg.to, "err": str(e)}})
            return False


def make_sender(*, provider: str, smtp_cfg: SmtpConfig) -> EmailSender:
    """Factory — falls back to ConsoleEmailSender when SMTP is unconfigured.

    Keeps dev frictionless (no SMTP needed) and prod safe (the env validator
    refuses ``provider=console`` in prod, so misconfig is caught at startup).
    """
    if provider == "smtp":
        try:
            return SmtpEmailSender(smtp_cfg)
        except ValueError as e:
            log.warning("email.fallback_to_console",
                        extra={"data": {"err": str(e)}})
    return ConsoleEmailSender()
