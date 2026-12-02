"""Standard Webhooks signing and verification for Nexus MCP Events.

OpenAI's MCP Events specification delivers events as signed webhooks and uses the Standard Webhooks
scheme (https://www.standardwebhooks.com/). The pieces, exactly as the specification states them:

* the subscriber supplies ``whsec_<base64>`` whose decoded key is 24-64 bytes;
* the signed content is ``{webhook-id}.{webhook-timestamp}.{body}`` over the exact request bytes;
* the signature is ``v1,`` + base64(HMAC-SHA256(key, content)); during a secret rotation the header may
  hold several space-separated signatures;
* every retry carries a FRESH timestamp and signature but the SAME ``webhook-id`` (= ``eventId``).

Verification is here as well because the callback handshake and our own tests must be able to prove a
signature without trusting the signer's code path. Comparison is constant-time.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import time

SECRET_PREFIX = "whsec_"  # pragma: allowlist secret  (a format prefix, not a secret)
MIN_KEY_BYTES = 24
MAX_KEY_BYTES = 64
#: A delivery older (or newer) than this is refused by ``verify``. Standard Webhooks recommends five minutes.
TOLERANCE_SECONDS = 300


class SigningError(ValueError):
    """The secret or the signature material is malformed. Never carries the secret itself."""


def decode_secret(secret: str) -> bytes:
    """``whsec_<base64>`` -> raw key bytes; rejects anything outside the specification's 24-64 byte range."""
    if not isinstance(secret, str) or not secret.startswith(SECRET_PREFIX):
        raise SigningError("secret must start with whsec_")
    try:
        key = base64.b64decode(secret[len(SECRET_PREFIX):], validate=True)
    except (binascii.Error, ValueError) as exc:
        raise SigningError("secret is not valid base64") from exc
    if not MIN_KEY_BYTES <= len(key) <= MAX_KEY_BYTES:
        raise SigningError(f"secret must decode to {MIN_KEY_BYTES}-{MAX_KEY_BYTES} bytes")
    return key


def sign(secret: str, webhook_id: str, timestamp: int, body: bytes) -> str:
    """The ``webhook-signature`` header value for one delivery attempt."""
    key = decode_secret(secret)
    content = f"{webhook_id}.{int(timestamp)}.".encode() + body
    digest = hmac.new(key, content, hashlib.sha256).digest()
    return "v1," + base64.b64encode(digest).decode()


def headers_for(secret: str, webhook_id: str, body: bytes, *, subscription_id: str = "",
                now: float | None = None) -> dict[str, str]:
    """The headers of one delivery. Call again for every retry: the timestamp and signature must be fresh."""
    ts = int(time.time() if now is None else now)
    headers = {
        "Content-Type": "application/json",
        "webhook-id": webhook_id,
        "webhook-timestamp": str(ts),
        "webhook-signature": sign(secret, webhook_id, ts, body),
    }
    if subscription_id:
        headers["X-MCP-Subscription-Id"] = subscription_id
    return headers


def verify(secret: str, headers: dict[str, str], body: bytes, *, now: float | None = None,
           tolerance: int = TOLERANCE_SECONDS) -> bool:
    """True only when a signature in the header matches AND the timestamp is fresh. Fails closed on any defect."""
    lowered = {str(k).lower(): str(v) for k, v in headers.items()}
    wid, ts, sig = lowered.get("webhook-id", ""), lowered.get("webhook-timestamp", ""), lowered.get("webhook-signature", "")
    if not (wid and ts and sig):
        return False
    try:
        stamp = int(ts)
        decode_secret(secret)
    except (ValueError, SigningError):  # a malformed timestamp or secret is simply "not verified", never an exception
        return False
    if abs((time.time() if now is None else now) - stamp) > tolerance:
        return False
    expected = sign(secret, wid, stamp, body)
    return any(hmac.compare_digest(expected, candidate) for candidate in sig.split())
