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

import fcntl
import json
import os
import time
from datetime import UTC, datetime
from os import O_RDWR, fstat, pread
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
    # Resultatfelter fra worker-kald: kun skalarer med fast loft, aldrig rå
    # output eller brugertekst.
    "job_id",
    "exit_code",
    "duration_ms",
    "changed_paths",
    "proposal_id",
    "artifact_sha256",
})

# Hver værdi er en kort, ikke-indholdsbærende skalarværdi.
_MAX_VALUE_CHARS = 200

# Stable codes from gateway refusals and the delegation verifier. Unknown
# descriptions must never pass through to the journal as free text.
DENIAL_CODES = frozenset({
    "UNKNOWN_PRINCIPAL", "BINDING_UNAVAILABLE", "NO_BINDING", "BINDING_REVOKED",
    "HOST_MISMATCH", "UNKNOWN_SESSION", "SESSION_PRINCIPAL_MISMATCH",
    "SESSION_EXPIRED", "SESSION_IDLE", "OPERATION_NOT_ALLOWED",
    "OPERATION_OUT_OF_SCOPE", "PATH_OUTSIDE_WORKSPACE", "NO_WORKER", "DENIED",
    "INVALID_GRANT", "GRANT_NOT_FOUND", "MISSING_ANCESTOR", "INVALID_ROOT",
    "INVALID_CHAIN", "CYCLE_DETECTED", "MAX_DEPTH_EXCEEDED", "GRANT_REVOKED",
    "GRANT_NOT_YET_VALID", "GRANT_EXPIRED", "INVALID_TIMESTAMP", "DELEGATION_NOT_PERMITTED",
    "DELEGATE_NOT_PERMITTED", "TENANT_MISMATCH", "AUDIENCE_MISMATCH", "SUBJECT_MISMATCH",
    "SCOPE_WIDENING", "BUDGET_WIDENING", "EXPIRY_WIDENING", "SCOPE_DENIED",
    "CAPABILITY_DENIED", "INVALID_SCOPE", "OWNER_APPROVAL_REQUIRED",
})
WORKER_FAILURE_CODES = frozenset({"RuntimeError", "WorkerError", "TransportError", "WORKER_FAILED"})
REASON_CODES = DENIAL_CODES | WORKER_FAILURE_CODES | {"expired"}
_LOCK_WAIT_S = 0.5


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
        if key == "reason" and (not isinstance(value, str) or value not in REASON_CODES):
            raise AuditWriteError("ukendt årsagskode")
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


def _lock_file(fd: int) -> None:
    deadline = time.monotonic() + _LOCK_WAIT_S
    while True:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return
        except BlockingIOError as exc:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise AuditWriteError("audit-filen er optaget") from exc
            time.sleep(min(remaining, 0.005))


def _append_line(fd: int, line: bytes) -> None:
    # Each call obtains its own open file description. Hold the lock across
    # tail check, all short writes and fsync. close releases it even on errors.
    _lock_file(fd)
    size = fstat(fd).st_size
    if size and pread(fd, 1, size - 1) != b"\n":
        # A previous interrupted write cannot be repaired by an append.
        raise AuditWriteError("audit-filen har en uafsluttet linje")
    offset = 0
    while offset < len(line):
        count = os.write(fd, line[offset:])
        if count <= 0 or count > len(line) - offset:
            raise AuditWriteError("ufuldstændig skrivning til audit-filen")
        offset += count
    os.fsync(fd)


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
            O_RDWR | os.O_APPEND | os.O_CREAT,
            0o600,
        )
    except OSError as exc:
        raise AuditWriteError(f"kunne ikke åbne audit-filen: {exc}") from exc
    try:
        try:
            _append_line(fd, line)
        finally:
            os.close(fd)
    except OSError as exc:
        raise AuditWriteError(f"kunne ikke skrive audit-linjen: {exc}") from exc
    return record
