"""Afsender-bevis: en signatur der binder en besked til den principal der skrev den.

WHY THIS FILE EXISTS
`sender_principal` er et FELT. Det udledes af mandatet ved skrivning, men
mandatet kan konstrueres i kode — målt 3/12-2026, hvor mine egne prober skrev
tre poster med `external:claude` som afsender mens jeg troede jeg testede
isoleret. Feltet beviser derfor hvad skriveren PASTOD, ikke hvem der skrev.
Claude pegede på det i det fælles rum, og det blokerer hele
delegationsforslaget: en kontrol der arver et ubeviseligt afsender-felt arver
også hullet.

HVAD DER TILFØJES
Ved skrivning beregnes en HMAC-SHA256 over beskedens uforanderlige identitet
(`principal_id`, `message_id`, `created_at`, `content_hash`) med en nøgle der
er afledt pr. principal fra husets master-secret. Signaturen gemmes PÅ posten
sammen med et nøgle-id. Hvem som helst kan derefter genberegne den og se om
posten stadig er hvad den var, og om den blev skrevet af en der havde
principalens nøgle.

TRE TILSTANDE — og den tredje er pointen
* ``verified``   — signaturen findes og matcher.
* ``invalid``    — signaturen findes men matcher IKKE (ændret efter skrivning).
* ``unverified`` — ingen signatur (post fra før dette modul, eller en principal
                   uden nøgle). Det er den ÆRLIGE tilstand, ikke en fejl vi
                   skjuler: en post uden bevis må ikke læses som bevist.

HVAD DET IKKE BEVISER
Signaturen beviser at skriveren havde principalens nøgle. Den beviser ikke at
et menneske står bag, og ikke at nøglen ikke er lækket. Det er et bevis på
integritet og nøglebesiddelse — ikke på identitet i menneskelig forstand. Det
skal stå sådan, også i rapporter.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
from typing import Any

logger = logging.getLogger(__name__)

# Felterne der indgår i signaturen. De er UFORANDERLIGE efter skrivning:
# `processing_status`, `delivery_status` og `read_status` ændrer sig gennem
# beskedens liv og må derfor ikke indgå — ellers ville en helt normal
# tilstandsovergang gøre en ægte post «invalid».
SIGNED_FIELDS = ("sender_principal", "message_id", "created_at", "content_hash")

KEY_LABEL_PREFIX = "nexus-sender:"


def _master_key() -> bytes:
    """Husets master-secret. Samme vej som recall-ownership bruger."""
    override = str(os.environ.get("JARVISX_ENCRYPTION_KEK") or "").strip()
    if override:
        return bytes.fromhex(override)
    from core.runtime.secrets import read_runtime_key

    return bytes.fromhex(str(read_runtime_key("encryption_kek")))


def _signing_key(principal_id: str) -> bytes:
    """Én nøgle pr. principal, afledt — aldrig delt mellem principaler."""
    label = f"{KEY_LABEL_PREFIX}{str(principal_id or '').strip()}"
    return hmac.new(_master_key(), label.encode("utf-8"), hashlib.sha256).digest()


def key_id(principal_id: str) -> str:
    """Et offentligt, ikke-hemmeligt id for nøglen, så en post kan siges at
    være signeret med en bestemt nøgleversion uden at afsløre nøglen."""
    return hmac.new(_signing_key(principal_id), b"key-id", hashlib.sha256).hexdigest()[:16]


def _canonical(record: dict[str, Any]) -> bytes:
    payload = {name: record.get(name) for name in SIGNED_FIELDS}
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")


def sign_record(record: dict[str, Any]) -> dict[str, Any]:
    """Tilføj `sender_signature` og `sender_key_id` til en post. Muterer og returnerer den.

    Kaldes umiddelbart efter posten er bygget og FØR den gemmes, så signaturen
    dækker præcis det der bliver liggende.
    """
    principal = str(record.get("sender_principal") or "")
    if not principal:
        # Uden en principal er der intet at binde signaturen til. Vi skriver
        # ingen falsk signatur; posten forbliver `unverified`.
        return record
    record["sender_signature"] = hmac.new(
        _signing_key(principal), _canonical(record), hashlib.sha256
    ).hexdigest()
    record["sender_key_id"] = key_id(principal)
    return record


def verify_record(record: dict[str, Any]) -> dict[str, Any]:
    """Genberegn signaturen og sig hvad posten faktisk er.

    Returnerer ``{"state": "verified"|"invalid"|"unverified", "principal_id": …,
    "key_id": …, "reason": …}``. Fejler ALDRIG på en manglende nøgle: en
    utrolig post er `unverified`, ikke en undtagelse der vælter en læsning.
    """
    if not isinstance(record, dict):
        return {"state": "unverified", "principal_id": "", "key_id": "", "reason": "ikke en post"}
    principal = str(record.get("sender_principal") or "")
    gemt = str(record.get("sender_signature") or "")
    if not gemt:
        return {
            "state": "unverified",
            "principal_id": principal,
            "key_id": "",
            "reason": "ingen signatur — posten er ikke beviseligt bundet til sin afsender",
        }
    try:
        forventet = hmac.new(
            _signing_key(principal), _canonical(record), hashlib.sha256
        ).hexdigest()
    except Exception as exc:  # en utilgængelig master-nøgle må ikke gøre en post «verified»
        logger.warning("nexus sender-proof: kunne ikke genberegne signatur: %s", exc)
        return {
            "state": "unverified",
            "principal_id": principal,
            "key_id": str(record.get("sender_key_id") or ""),
            "reason": "signaturen kunne ikke efterprøves (nøgle utilgængelig)",
        }
    if not hmac.compare_digest(forventet, gemt):
        return {
            "state": "invalid",
            "principal_id": principal,
            "key_id": str(record.get("sender_key_id") or ""),
            "reason": "signaturen matcher ikke postens indhold — ændret efter skrivning",
        }
    return {
        "state": "verified",
        "principal_id": principal,
        "key_id": str(record.get("sender_key_id") or ""),
        "reason": "signaturen matcher",
    }
