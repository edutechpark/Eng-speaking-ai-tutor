"""Stdlib-only verification of the email layer.

  - ``render_magic_link_email``: subject + body include the token AND a
    properly-encoded clickable link; HTML body is well-formed enough to be
    accepted by common email clients.
  - ``ConsoleEmailSender``: never raises, returns True (lets the auth loop
    run through dev without infra).
  - ``SmtpEmailSender``: construction guards (host + from required); we
    don't dial a real SMTP server here.
  - ``make_sender`` factory: provider routing + silent fallback when SMTP
    is misconfigured (matches voice/push provider ergonomics).

The SMTP transport itself is exercised manually + via a smoketest against
your real provider; mocking smtplib in CI buys us little because the only
failure modes are network / provider quirks.
"""
from __future__ import annotations

import unittest

from app.email.sender import (
    ConsoleEmailSender, Outgoing, SmtpConfig, SmtpEmailSender, make_sender,
)
from app.email.templates import render_magic_link_email


class TemplateTest(unittest.TestCase):
    def test_token_and_link_appear_in_text_and_html(self):
        msg = render_magic_link_email(
            token="abc-xyz_123",
            app_base_url="https://app.example.com",
            ttl_minutes=15,
        )
        self.assertEqual(msg.subject, "오늘의 영어 — 로그인 링크")
        # Raw token appears in both bodies (copy-paste fallback).
        self.assertIn("abc-xyz_123", msg.text_body)
        self.assertIn("abc-xyz_123", msg.html_body)
        # Clickable link with the token URL-encoded.
        self.assertIn("https://app.example.com/?login_token=abc-xyz_123",
                      msg.text_body)
        self.assertIn("https://app.example.com/?login_token=abc-xyz_123",
                      msg.html_body)
        # TTL is surfaced to the recipient.
        self.assertIn("15", msg.text_body)
        self.assertIn("15", msg.html_body)

    def test_trailing_slash_on_base_url_is_normalized(self):
        msg = render_magic_link_email(
            token="t", app_base_url="https://app.example.com/", ttl_minutes=15,
        )
        # No double slash before "?login_token=".
        self.assertIn("https://app.example.com/?login_token=t", msg.text_body)
        self.assertNotIn("//?login_token", msg.text_body)

    def test_token_with_special_characters_is_url_encoded(self):
        msg = render_magic_link_email(
            token="a/b+c=d", app_base_url="https://x.example", ttl_minutes=5,
        )
        # Slash and plus must be percent-encoded in the URL.
        self.assertIn("login_token=a%2Fb%2Bc%3Dd", msg.text_body)
        # Raw token still appears in the plain-text copy-paste section.
        self.assertIn("a/b+c=d", msg.text_body)


class ConsoleSenderTest(unittest.TestCase):
    def test_returns_true_and_does_not_raise(self):
        sender = ConsoleEmailSender()
        ok = sender.send(Outgoing(
            to="u@example.com", subject="x", text_body="y",
        ))
        self.assertTrue(ok)


class SmtpSenderConstructionTest(unittest.TestCase):
    def test_requires_host_and_from(self):
        with self.assertRaises(ValueError):
            SmtpEmailSender(SmtpConfig(host="", from_address="x@y.z"))
        with self.assertRaises(ValueError):
            SmtpEmailSender(SmtpConfig(host="smtp.example.com", from_address=""))

    def test_constructs_with_valid_config(self):
        # Just verify construction; we don't actually call .send() here.
        sender = SmtpEmailSender(SmtpConfig(
            host="smtp.example.com", from_address="from@example.com",
        ))
        self.assertIsInstance(sender, SmtpEmailSender)


class FactoryTest(unittest.TestCase):
    def test_console_provider_returns_console_sender(self):
        s = make_sender(
            provider="console",
            smtp_cfg=SmtpConfig(host="", from_address=""),
        )
        self.assertIsInstance(s, ConsoleEmailSender)

    def test_smtp_provider_with_config_returns_smtp_sender(self):
        s = make_sender(
            provider="smtp",
            smtp_cfg=SmtpConfig(host="smtp.example.com",
                                from_address="from@example.com"),
        )
        self.assertIsInstance(s, SmtpEmailSender)

    def test_smtp_provider_without_config_falls_back_to_console(self):
        # Misconfig in dev: silently use console so the loop keeps working.
        # (Prod is protected by the env validator which fails startup.)
        s = make_sender(
            provider="smtp",
            smtp_cfg=SmtpConfig(host="", from_address=""),
        )
        self.assertIsInstance(s, ConsoleEmailSender)


if __name__ == "__main__":
    unittest.main()
