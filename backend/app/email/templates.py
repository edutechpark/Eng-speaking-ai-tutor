"""Magic-link email content.

Plain text + a minimal HTML alternative. We include BOTH a clickable link
(``{app_base_url}?login_token={token}``) AND the raw token for copy-paste.
Adult learners using webmail vary widely in habits; offering both lifts
delivery success.
"""
from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import quote


@dataclass(frozen=True)
class MagicLinkEmail:
    subject: str
    text_body: str
    html_body: str


def render_magic_link_email(
    *, token: str, app_base_url: str, ttl_minutes: int,
) -> MagicLinkEmail:
    """Build the subject + plain + html body for the magic-link email."""
    safe_token = quote(token, safe="")
    link = f"{app_base_url.rstrip('/')}/?login_token={safe_token}"

    text_body = (
        "안녕하세요!\n\n"
        f"오늘의 영어 — 로그인 링크입니다. {ttl_minutes}분 동안 유효합니다.\n\n"
        f"링크 클릭으로 로그인:\n{link}\n\n"
        "또는 앱에서 아래 코드를 붙여넣어 주세요:\n"
        f"{token}\n\n"
        "본 메일을 요청하지 않으셨다면 무시해도 됩니다.\n"
        "— 오늘의 영어"
    )

    html_body = (
        "<!doctype html><html><body style=\"font-family:-apple-system,BlinkMacSystemFont,sans-serif;color:#222;line-height:1.5\">"
        "<p>안녕하세요!</p>"
        f"<p>오늘의 영어 — 로그인 링크입니다. <strong>{ttl_minutes}분</strong> 동안 유효합니다.</p>"
        f"<p><a href=\"{link}\" style=\"display:inline-block;padding:10px 20px;"
        "background:#0284c7;color:#fff;border-radius:9999px;text-decoration:none\">로그인하기</a></p>"
        "<p>또는 아래 코드를 앱에 붙여넣어 주세요:</p>"
        f"<pre style=\"font-family:monospace;background:#f5f5f5;padding:8px;border-radius:4px;"
        f"word-break:break-all\">{token}</pre>"
        "<p style=\"color:#888;font-size:12px\">본 메일을 요청하지 않으셨다면 무시해도 됩니다."
        "<br>— 오늘의 영어</p>"
        "</body></html>"
    )

    return MagicLinkEmail(
        subject="오늘의 영어 — 로그인 링크",
        text_body=text_body,
        html_body=html_body,
    )
