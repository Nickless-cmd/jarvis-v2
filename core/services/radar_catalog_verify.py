"""Offline-verifikation af signeret Radar-katalog (OmniRoute /v1/catalog/latest).

Ren funktion: ingen netværk, ingen filskrivning, ingen eksekvering af feed-data.
Gyldig signatur er KUN integritet — aldrig tillid; kandidater skal stadig
verificeres mod officielle udbyderkilder (se status 'verified_signature_only').

ANTAGELSE (ikke verificeret mod upstream): signeret payload = kanonisk JSON
(sorterede nøgler, separators ',' ':', UTF-8) af envelope uden 'signature'.
Justér _canonical når upstream-formatet er pinnet.
"""
from __future__ import annotations

import base64
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

SUPPORTED_SCHEMA = 2
DEFAULT_MAX_AGE_S = 48 * 3600


@dataclass(frozen=True)
class VerifyResult:
    ok: bool
    reason: str  # 'ok' eller maskinlæsbar fejlkode
    status: str = "rejected"  # 'verified_signature_only' | 'rejected'
    generated_at: str | None = None
    details: dict = field(default_factory=dict)


def _canonical(envelope: dict) -> bytes:
    body = {k: v for k, v in envelope.items() if k != "signature"}
    return json.dumps(body, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False).encode("utf-8")


def _parse_ts(value) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:  # ugyldigt tidsformat i feedet => None, kalderen afviser med timestamp_invalid
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _fail(reason: str, **details) -> VerifyResult:
    return VerifyResult(False, reason, "rejected", None, details)


def verify_catalog(
    envelope: dict,
    *,
    trusted_keys: dict[str, str],
    revoked_key_ids: frozenset[str] = frozenset(),
    last_good_generated_at: str | None = None,
    now: datetime | None = None,
    max_age_s: int = DEFAULT_MAX_AGE_S,
) -> VerifyResult:
    """trusted_keys: key_id -> base64 rå Ed25519 public key (pinned, uafhængigt verificeret)."""
    if not isinstance(envelope, dict):
        return _fail("not_object")
    schema = envelope.get("schema")
    if type(schema) is not int or schema != SUPPORTED_SCHEMA:
        return _fail("schema_mismatch", got=envelope.get("schema"))
    sig = envelope.get("signature")
    if not isinstance(sig, dict):
        return _fail("signature_missing")
    if not isinstance(sig.get("key_id"), str) or not isinstance(sig.get("value"), str) \
            or not sig["key_id"] or not sig["value"]:
        return _fail("signature_missing")
    key_id = sig["key_id"]
    if key_id in revoked_key_ids:
        return _fail("key_revoked", key_id=key_id)
    pub = trusted_keys.get(key_id)
    if pub is None:
        return _fail("key_unknown", key_id=key_id)
    try:
        key = Ed25519PublicKey.from_public_bytes(base64.b64decode(pub, validate=True))
    except (ValueError, TypeError):  # korrupt/ikke-streng pinned key => fail closed, aldrig tillid
        return _fail("key_malformed", key_id=key_id)
    try:
        key.verify(base64.b64decode(sig["value"], validate=True), _canonical(envelope))
    except (InvalidSignature, ValueError):  # forkert/korrupt signatur => afvis, fail closed
        return _fail("signature_invalid", key_id=key_id)

    gen = _parse_ts(envelope.get("generated_at"))
    if gen is None:
        return _fail("timestamp_invalid")
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:  # naiv 'now' ville kaste TypeError ved sammenligning
        now = now.replace(tzinfo=timezone.utc)
    if gen > now:
        return _fail("timestamp_in_future")
    if (now - gen).total_seconds() > max_age_s:
        return _fail("stale", age_s=int((now - gen).total_seconds()))
    if last_good_generated_at is not None:  # "" er korrupt historik, ikke 'ingen historik'
        prev = _parse_ts(last_good_generated_at)
        if prev is None:
            return _fail("previous_timestamp_invalid")
        if gen < prev:
            return _fail("rollback", previous=last_good_generated_at)
        if gen == prev:
            return _fail("replay", previous=last_good_generated_at)
    return VerifyResult(True, "ok", "verified_signature_only",
                        envelope["generated_at"], {"key_id": key_id})
