"""HMAC verification for the Lambda -> API callback (POST /internal/processed).

Signature = hex(HMAC_SHA256(key, "<X-Timestamp>.<raw body>")); timestamps older than 300 s are rejected.
"""

import hashlib
import hmac
import os
import time

MAX_SKEW_SECONDS = 300


class SignatureError(Exception):
    pass


def get_callback_key() -> str:
    # Injected by Cloud Run from Secret Manager (lecturebox-callback-key). Strip whitespace and a UTF-8
    # byte-order mark, which Windows PowerShell adds when the value is piped into gcloud.
    return os.environ.get("CALLBACK_KEY", "").strip().lstrip("\ufeff")


def sign(key: str, timestamp: str, body: bytes) -> str:
    return hmac.new(key.encode(), timestamp.encode() + b"." + body, hashlib.sha256).hexdigest()


def verify(key: str, timestamp: str | None, signature: str | None, body: bytes, now: float | None = None) -> None:
    if not timestamp or not signature:
        raise SignatureError("missing X-Timestamp or X-Signature")
    try:
        ts = int(timestamp)
    except ValueError:
        raise SignatureError("bad timestamp") from None
    now = time.time() if now is None else now
    if abs(now - ts) > MAX_SKEW_SECONDS:
        raise SignatureError("timestamp outside the 300 s window")
    if not hmac.compare_digest(sign(key, timestamp, body), signature.lower()):
        raise SignatureError("bad signature")
