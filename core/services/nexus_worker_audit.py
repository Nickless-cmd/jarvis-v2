"""Append-only audit receiver for Nexus worker access (fase 1).

Bjørn godkendte 28/12-2026 at audit flyttes til fase 1: en varig log skal
skrives FØR udlevering, inklusive afslag og tilbagekaldelse, og en logfejl
skal afvise adgang. Modtageren ligger på CT105 (gateway), fysisk adskilt fra
Nexus-workeren, som ikke har skrive- eller sletteadgang til filen.

Ingen rå data: kun en hvidliste af nøgler med korte, ikke-indholdsbærende
værdier. En ukendt nøgle afviser hele skrivningen (fail-closed), så et
indholdsbærende felt aldrig kan snige sig ind i loggen.
"""
from __future__ import annotations

import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

# Kun disse nøgler må optræde i en audit-post. Alt andet afvises.
ALLOWED_FIELDS: frozenset[str] = frozenset({
    "ts",
    "event",
    "grant_id",
    "principal",
    "operation",
    "decision",
    "reason",
    "host",
    "correlation_id",
})

# Hver værdi er en kort, ikke-indholdsbærende skalarværdi.
_MAX_VALUE_CHARS = 200


class AuditWriteError(Exception):
    """Fail-closed: audit kunne ikke skrives, og adgang skal afvises."""


def state_dir() -> Path:
    """Resolvér state-roden ved kald, så JARVIS_STATE_DIR i tests virker."""
    env = os.getenv("JARVIS_STATE_DIR", "").strip()
    return Path(env) if env else Path.home() / ".jarvis-v2" / "state"


def _audit_dir() -> Path:
    return state_dir() / "nexus-worker-audit"


def audit_path() -> Path:
    return _audit_dir() / "audit.jsonl"


def _validate(event: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(event, dict):
        raise AuditWriteError("audit-post skal være et objekt")
    unknown = sorted(set(event) - ALLOWED_FIELDS)
    if unknown:
        raise AuditWriteError(f"ukendte audit-felter: {', '.join(unknown)}")
    if not str(event.get("event") or "").strip():
        raise AuditWriteError("audit-post mangler 'event'")
    out: dict[str, Any] = {}
    for key, value in event.items():
        if value is None:
            continue
        if isinstance(value, bool) or isinstance(value, int):
            out[key] = value
            continue
        if not isinstance(value, str):
            raise AuditWriteError(f"audit-feltet {key!r} skal være en skalarværdi")
        text = value.strip()
        if len(text) > _MAX_VALUE_CHARS:
            raise AuditWriteError(f"audit-feltet {key!r} er for langt")
        out[key] = text
    out.setdefault("ts", datetime.now(UTC).isoformat())
    return out


def append_event(event: dict[str, Any]) -> dict[str, Any]:
    """Skriv én audit-linje og fsync. Enhver fejl rejser AuditWriteError.

    Der findes bevidst ingen slette- eller omskrivnings-API.
    """
    record = _validate(event)
    line = (json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8")
    directory = _audit_dir()
    try:
        directory.mkdir(parents=True, exist_ok=True)
        fd = os.open(
            str(audit_path()),
            os.O_WRONLY | os.O_APPEND | os.O_CREAT,
            0o600,
        )
    except OSError as exc:
        raise AuditWriteError(f"kunne ikke åbne audit-filen: {exc}") from exc
    try:
        os.write(fd, line)
        os.fsync(fd)
    except OSError as exc:
        raise AuditWriteError(f"kunne ikke skrive audit-linjen: {exc}") from exc
    finally:
        try:
            os.close(fd)
        except OSError:
            # Lukning fejler kun hvis fd allerede er lukket; linjen er skrevet og fsync'et.
            pass
    return record
