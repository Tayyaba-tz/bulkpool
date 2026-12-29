"""Email provider abstraction (Resend or local development outbox; never fake delivery)."""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Protocol

import httpx

from . import config


class EmailNotConfiguredError(RuntimeError):
    pass


class EmailProvider(Protocol):
    def send_otp(self, email: str, code: str, ttl_minutes: int) -> None: ...
    def send_password_reset(self, email: str, link: str, ttl_minutes: int) -> None: ...
    def send_message(self, email: str, subject: str, text: str) -> None: ...


class ResendEmailProvider:
    def __init__(self, api_key: str, from_address: str):
        self.api_key = api_key
        self.from_address = from_address

    def _send(self, to: str, subject: str, text: str) -> None:
        response = httpx.post(
            "https://api.resend.com/emails",
            headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
            json={"from": self.from_address, "to": [to], "subject": subject, "text": text},
            timeout=10.0,
        )
        if response.status_code >= 400:
            # Do not log response bodies or secrets; expose only a generic failure.
            raise EmailNotConfiguredError("Email provider rejected the message.")

    def send_message(self, email: str, subject: str, text: str) -> None:
        self._send(email, subject, text)

    def send_otp(self, email: str, code: str, ttl_minutes: int) -> None:
        self._send(
            email,
            "Your BulkPool sign-in code",
            f"Your BulkPool one-time code is {code}. It expires in {ttl_minutes} minutes.",
        )

    def send_password_reset(self, email: str, link: str, ttl_minutes: int) -> None:
        self._send(
            email,
            "Reset your BulkPool password",
            f"Use this link to reset your password (expires in {ttl_minutes} minutes): {link}",
        )


class LocalOutboxEmailProvider:
    """Development-only provider: writes messages to a git-ignored local file.

    No email is actually delivered. Codes/links are never returned by the API.
    """

    def __init__(self, outbox_dir: Path):
        self.outbox_dir = outbox_dir

    def _write(self, to: str, subject: str, body: str) -> None:
        self.outbox_dir.mkdir(parents=True, exist_ok=True)
        payload = {
            "created_at": datetime.now(timezone.utc).isoformat(),
            "to": to,
            "subject": subject,
            "body": body,
            "delivered": False,
            "note": "Local development outbox only; no real email was sent.",
        }
        (self.outbox_dir / f"{uuid.uuid4().hex}.json").write_text(
            json.dumps(payload, indent=2), encoding="utf-8"
        )

    def send_message(self, email: str, subject: str, text: str) -> None:
        self._write(email, subject, text)

    def send_otp(self, email: str, code: str, ttl_minutes: int) -> None:
        self._write(email, "Your BulkPool sign-in code", f"One-time code: {code} (expires in {ttl_minutes} min)")

    def send_password_reset(self, email: str, link: str, ttl_minutes: int) -> None:
        self._write(email, "Reset your BulkPool password", f"Reset link: {link} (expires in {ttl_minutes} min)")


def get_email_provider() -> EmailProvider | None:
    s = config.settings
    if s.email_provider == "none":
        return None
    if s.email_provider == "local":
        if s.app_env == "production":
            raise EmailNotConfiguredError("Local outbox is disabled in production.")
        return LocalOutboxEmailProvider(s.local_outbox_dir)
    if s.email_provider == "resend":
        if not s.resend_api_key or not s.email_from:
            raise EmailNotConfiguredError("RESEND_API_KEY and EMAIL_FROM must be configured.")
        return ResendEmailProvider(s.resend_api_key, s.email_from)
    raise EmailNotConfiguredError("Unknown email provider.")
