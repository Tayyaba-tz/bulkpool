"""Optional SMS provider abstraction for phone verification."""
from __future__ import annotations

from typing import Protocol

import httpx

from . import config


class SmsProvider(Protocol):
    def send_otp(self, phone: str, code: str, ttl_minutes: int) -> None: ...


class TwilioSmsProvider:
    def __init__(self, account_sid: str, auth_token: str, from_number: str):
        self.account_sid = account_sid
        self.auth_token = auth_token
        self.from_number = from_number

    def send_otp(self, phone: str, code: str, ttl_minutes: int) -> None:
        url = f"https://api.twilio.com/2010-04-01/Accounts/{self.account_sid}/Messages.json"
        response = httpx.post(
            url,
            auth=(self.account_sid, self.auth_token),
            data={
                "From": self.from_number,
                "To": phone,
                "Body": f"Your BulkPool verification code is {code}. It expires in {ttl_minutes} minutes.",
            },
            timeout=10.0,
        )
        if response.status_code >= 400:
            raise RuntimeError("SMS provider rejected the message.")


def get_sms_provider() -> SmsProvider | None:
    s = config.settings
    if s.sms_provider != "twilio":
        return None
    if not (s.twilio_account_sid and s.twilio_auth_token and s.twilio_from_number):
        return None
    return TwilioSmsProvider(s.twilio_account_sid, s.twilio_auth_token, s.twilio_from_number)
