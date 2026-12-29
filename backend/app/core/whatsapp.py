"""Phone verification codes through Meta's WhatsApp Cloud API.

A business may only start a WhatsApp chat with an approved template, so the code is sent with an
*authentication* template that has a "Copy code" button.
"""
from __future__ import annotations

import re

import httpx

from . import config


def to_whatsapp_number(phone: str) -> str:
    """Digits with country code. Local Pakistani numbers (03...) get 92."""
    digits = re.sub(r"\D", "", phone)
    if digits.startswith("00"):
        return digits[2:]
    if digits.startswith("0") and len(digits) == 11:
        return "92" + digits[1:]
    return digits


class WhatsAppProvider:
    def __init__(self, token: str, phone_number_id: str, template: str, language: str, version: str):
        self.token, self.phone_number_id = token, phone_number_id
        self.template, self.language, self.version = template, language, version

    def send_otp(self, phone: str, code: str, ttl_minutes: int) -> None:
        text = [{"type": "text", "text": code}]
        response = httpx.post(
            f"https://graph.facebook.com/{self.version}/{self.phone_number_id}/messages",
            headers={"Authorization": f"Bearer {self.token}"},
            json={
                "messaging_product": "whatsapp", "recipient_type": "individual",
                "to": to_whatsapp_number(phone), "type": "template",
                "template": {
                    "name": self.template, "language": {"code": self.language},
                    "components": [
                        {"type": "body", "parameters": text},
                        {"type": "button", "sub_type": "url", "index": "0", "parameters": text},
                    ],
                },
            },
            timeout=10.0,
        )
        if response.status_code >= 400:
            raise RuntimeError("WhatsApp rejected the message.")


def get_whatsapp_provider() -> WhatsAppProvider | None:
    s = config.settings
    if not (s.whatsapp_access_token and s.whatsapp_phone_number_id):
        return None
    return WhatsAppProvider(s.whatsapp_access_token, s.whatsapp_phone_number_id,
                            s.whatsapp_template_name, s.whatsapp_template_language,
                            s.whatsapp_api_version)
