"""Print a new pair of web push (VAPID) keys for .env: python make_vapid.py"""
import base64

from cryptography.hazmat.primitives import serialization
from py_vapid import Vapid


def encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


vapid = Vapid()
vapid.generate_keys()
print("VAPID_PRIVATE_KEY=" + encode(vapid.private_key.private_numbers().private_value.to_bytes(32, "big")))
print("VAPID_PUBLIC_KEY=" + encode(vapid.public_key.public_bytes(
    serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)))
