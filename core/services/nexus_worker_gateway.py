"""Gateway for Nexus worker-adgang (fase 1: inspect).

Gatewayen er den eneste vej til en worker på nexus: den slår principalens
server-side binding op, verificerer grant-kæden fail-closed, håndhæver
sessionens absolutte og inaktive grænser, og skriver audit FØR udlevering.
En audit-fejl afviser kaldet — der findes ingen vej uden om loggen.

Sessioner lever i hukommelsen: en genstart af gateway-processen lukker dem,
og en ny session kræver en gyldig binding og et gyldigt grant.
"""
from __future__ import annotations

import os
import threading
import uuid
from datetime import UTC, datetime
from typing import Any, Callable

from core.services import nexus_worker_audit as audit
from core.services import nexus_worker_binding as binding_store
from core.services import nexus_delegated_authority as authority

WORKER_HOST = "nexus"
INSPECT_OPERATIONS: frozenset[str] = frozenset({
    "inspect.status",
    "inspect.read",
    "inspect.log",
    "inspect.diff",
})
#: Sandkassede kommandoer på nexus (bwrap, ingen netværk, kun /work skrivbar).
EXEC_OPERATIONS: frozenset[str] = frozenset({
    "exec.run",
    "exec.patch_proposal",
    "exec.patch_read",
    "exec.start",
    "exec.status",
    "exec.output",
    "exec.cancel",
    "exec.list",
})
WORKER_OPERATIONS: frozenset[str] = INSPECT_OPERATIONS | EXEC_OPERATIONS

#: Side-effekt-klassen hvert operation kræver af grant-kæden. Ukendte falder
#: tilbage på "read", så en ny operation aldrig får mere end læse-adgang ved et
#: uheld — den skal erklæres her for at få noget højere.
_OPERATION_SIDE_EFFECT: dict[str, str] = {
    "exec.run": "worktree-write",
    "exec.patch_proposal": "worktree-write",
    "exec.start": "worktree-write",
    "exec.cancel": "worktree-write",
}


def _side_effect_for(operation: str) -> str:
    return _OPERATION_SIDE_EFFECT.get(operation, "read")


#: Resultatfelter der må følge med i ``worker.operation.completed``. Kun
#: skalarværdier med et fast loft — aldrig rå output eller brugertekst.
_AUDIT_RESULT_FIELDS = (
    "job_id", "exit_code", "duration_ms", "proposal_id", "artifact_sha256",
)


def _result_audit_fields(result: Any) -> dict[str, Any]:
    """Udtræk de sikre resultatfelter til audit-linjen (job-tilstand, ressourcebrug)."""
    if not isinstance(result, dict):
        return {}
    out: dict[str, Any] = {}
    for key in _AUDIT_RESULT_FIELDS:
        value = result.get(key)
        if isinstance(value, bool) or not isinstance(value, (int, str)):
            continue
        if isinstance(value, str):
            value = value.strip()[:120]
            if not value:
                continue
        out[key] = value
    changed = result.get("changed_paths")
    if isinstance(changed, list):
        out["changed_paths"] = len(changed)
    return out

_SESSIONS: dict[str, dict[str, Any]] = {}
_LOCK = threading.RLock()


class GatewayError(Exception):
    """Fail-closed afvisning med stabil kode."""

    def __init__(self, code: str, reason: str = "") -> None:
        super().__init__(f"{code}: {reason}" if reason else code)
        self.code = code
        self.reason = reason


def _now(now: datetime | None) -> datetime:
    return now if now is not None else datetime.now(UTC)


def _audit_event(event: str, **fields: Any) -> dict[str, Any]:
    # Only the audit copy is normalized. Callers keep the original error,
    # and user-provided revocation notes stay out of this journal.
    reason = fields.get("reason")
    if event == "worker.binding.revoked":
        fields["reason"] = "BINDING_REVOKED"
    elif event == "worker.operation.failed":
        if not isinstance(reason, str) or reason not in audit.WORKER_FAILURE_CODES:
            fields["reason"] = "WORKER_FAILED"
    elif event in ("worker.session.denied", "worker.operation.denied"):
        if not isinstance(reason, str) or reason not in audit.DENIAL_CODES:
            fields["reason"] = "DENIED"
    return audit.append_event({"event": event, **fields})


def _deny(
    event: str,
    code: str,
    reason: str,
    *,
    principal: str = "",
    grant_id: str = "",
    operation: str = "",
    session_id: str = "",
    host: str = "",
) -> GatewayError:
    """Skriv afslaget til audit og returnér fejlen. Audit-fejl boble som AuditWriteError."""
    _audit_event(
        event,
        grant_id=grant_id,
        principal=principal,
        operation=operation,
        decision="deny",
        reason=code,
        host=host,
        correlation_id=session_id,
    )
    return GatewayError(code, reason)


def _reset_sessions() -> None:
    """Kun til tests: luk alle sessioner uden audit."""
    with _LOCK:
        _SESSIONS.clear()


def _safe_rel_path(params: dict[str, Any]) -> str:
    """Returnér den relative sti fra params — eller afvis en eskapende sti."""
    raw = str(params.get("path") or "").strip()
    if not raw:
        return ""
    if raw.startswith("/") or "\\" in raw:
        raise GatewayError("PATH_OUTSIDE_WORKSPACE", "stien skal være relativ")
    parts = raw.split("/")
    if any(part == ".." for part in parts):
        raise GatewayError("PATH_OUTSIDE_WORKSPACE", "stien må ikke pege ud af roden")
    return raw


def open_session(
    principal: str,
    *,
    host: str = WORKER_HOST,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Åbn en session for en principal med en gyldig, server-side binding."""
    subj = str(principal or "").strip()
    when = _now(now)
    if not subj:
        raise _deny("worker.session.denied", "UNKNOWN_PRINCIPAL", "principal mangler", host=host)
    try:
        binding = binding_store.get_binding(subj)
    except binding_store.BindingError as exc:
        raise _deny(
            "worker.session.denied", "BINDING_UNAVAILABLE", "binding kunne ikke læses",
            principal=subj, host=host,
        ) from exc
    if binding is None:
        raise _deny("worker.session.denied", "NO_BINDING", "ingen binding", principal=subj, host=host)
    grant_id = str(binding.get("grant_id") or "")
    if str(binding.get("revoked_at") or "").strip():
        raise _deny(
            "worker.session.denied", "BINDING_REVOKED", "bindingen er tilbagekaldt",
            principal=subj, grant_id=grant_id, host=host,
        )
    if str(binding.get("host") or "") != host:
        raise _deny(
            "worker.session.denied", "HOST_MISMATCH", "bindingen gælder en anden vært",
            principal=subj, grant_id=grant_id, host=host,
        )
    try:
        authority.verify_grant(
            grant_id=grant_id,
            subject_principal=subj,
            workspace_path=str(binding.get("workspace_root") or ""),
            now=when,
        )
    except authority.DelegationError as exc:
        raise _deny(
            "worker.session.denied", str(exc.code), "grantet er ikke gyldigt",
            principal=subj, grant_id=grant_id, host=host,
        ) from exc

    session_id = f"ws-{uuid.uuid4().hex[:16]}"
    session = {
        "session_id": session_id,
        "principal": subj,
        "grant_id": grant_id,
        "host": host,
        "workspace_root": str(binding.get("workspace_root") or ""),
        "allowed_operations": list(binding.get("allowed_operations") or ()),
        "session_max_seconds": int(binding.get("session_max_seconds") or 0),
        "idle_seconds": int(binding.get("idle_seconds") or 0),
        "opened_at": when,
        "last_activity": when,
    }
    with _LOCK:
        _SESSIONS[session_id] = session
    try:
        _audit_event(
            "worker.session.opened",
            grant_id=grant_id,
            principal=subj,
            decision="allow",
            host=host,
            correlation_id=session_id,
        )
    except audit.AuditWriteError:
        with _LOCK:
            _SESSIONS.pop(session_id, None)
        raise GatewayError("AUDIT_UNAVAILABLE", "audit kunne ikke skrives") from None
    return {
        "session_id": session_id,
        "principal": subj,
        "grant_id": grant_id,
        "host": host,
        "allowed_operations": list(session["allowed_operations"]),
        "session_max_seconds": session["session_max_seconds"],
        "idle_seconds": session["idle_seconds"],
    }


def execute(
    session_id: str,
    principal: str,
    operation: str,
    params: dict[str, Any] | None = None,
    *,
    worker: Callable[[dict[str, Any], str, dict[str, Any]], Any] | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Udfør én inspect-operation efter grant-tjek og audit. Fail-closed."""
    subj = str(principal or "").strip()
    op = str(operation or "").strip()
    when = _now(now)
    with _LOCK:
        session = _SESSIONS.get(str(session_id or ""))
    if session is None:
        raise _deny(
            "worker.operation.denied", "UNKNOWN_SESSION", "sessionen findes ikke",
            principal=subj, operation=op, session_id=str(session_id or ""),
        )
    grant_id = session["grant_id"]
    host = session["host"]
    if session["principal"] != subj:
        raise _deny(
            "worker.operation.denied", "SESSION_PRINCIPAL_MISMATCH", "sessionen tilhører en anden",
            principal=subj, grant_id=grant_id, operation=op, session_id=session_id, host=host,
        )
    elapsed = (when - session["opened_at"]).total_seconds()
    if elapsed > session["session_max_seconds"]:
        with _LOCK:
            _SESSIONS.pop(session_id, None)
        raise _deny(
            "worker.operation.denied", "SESSION_EXPIRED", "sessionen har nået sin absolutte grænse",
            principal=subj, grant_id=grant_id, operation=op, session_id=session_id, host=host,
        )
    idle = (when - session["last_activity"]).total_seconds()
    if idle > session["idle_seconds"]:
        with _LOCK:
            _SESSIONS.pop(session_id, None)
        raise _deny(
            "worker.operation.denied", "SESSION_IDLE", "sessionen har været inaktiv for længe",
            principal=subj, grant_id=grant_id, operation=op, session_id=session_id, host=host,
        )
    if op not in WORKER_OPERATIONS:
        raise _deny(
            "worker.operation.denied", "OPERATION_NOT_ALLOWED", "operationen er ikke en worker-operation",
            principal=subj, grant_id=grant_id, operation=op, session_id=session_id, host=host,
        )
    if op not in session["allowed_operations"]:
        raise _deny(
            "worker.operation.denied", "OPERATION_OUT_OF_SCOPE", "operationen er ikke i bindingens scope",
            principal=subj, grant_id=grant_id, operation=op, session_id=session_id, host=host,
        )
    payload = dict(params or {})
    try:
        rel_path = _safe_rel_path(payload)
    except GatewayError as exc:
        raise _deny(
            "worker.operation.denied", exc.code, exc.reason,
            principal=subj, grant_id=grant_id, operation=op, session_id=session_id, host=host,
        ) from exc
    workspace_path = os.path.join(session["workspace_root"], rel_path) if rel_path else session["workspace_root"]
    try:
        authority.verify_grant(
            grant_id=grant_id,
            subject_principal=subj,
            operation=op,
            side_effect=_side_effect_for(op),
            workspace_path=workspace_path,
            now=when,
        )
    except authority.DelegationError as exc:
        raise _deny(
            "worker.operation.denied", str(exc.code), "grantet tillader ikke kaldet",
            principal=subj, grant_id=grant_id, operation=op, session_id=session_id, host=host,
        ) from exc

    # Audit skrives FØR udlevering: fejler den, kaldes workeren ikke.
    try:
        _audit_event(
            "worker.operation.allowed",
            grant_id=grant_id,
            principal=subj,
            operation=op,
            decision="allow",
            host=host,
            correlation_id=session_id,
        )
    except audit.AuditWriteError:
        raise GatewayError("AUDIT_UNAVAILABLE", "audit kunne ikke skrives") from None

    if worker is None:
        raise _deny(
            "worker.operation.denied", "NO_WORKER", "ingen worker er konfigureret",
            principal=subj, grant_id=grant_id, operation=op, session_id=session_id, host=host,
        )
    try:
        result = worker(dict(session), op, payload)
    except Exception as exc:
        _audit_event(
            "worker.operation.failed",
            grant_id=grant_id,
            principal=subj,
            operation=op,
            decision="deny",
            reason=type(exc).__name__,
            host=host,
            correlation_id=session_id,
        )
        raise GatewayError("WORKER_FAILED", type(exc).__name__) from exc
    with _LOCK:
        if session_id in _SESSIONS:
            _SESSIONS[session_id]["last_activity"] = when
    audit_record = _audit_event(
        "worker.operation.completed",
        grant_id=grant_id,
        principal=subj,
        operation=op,
        decision="allow",
        host=host,
        correlation_id=session_id,
        **_result_audit_fields(result),
    )
    return {
        "session_id": session_id,
        "operation": op,
        "result": result,
        "audit_ts": audit_record.get("ts", ""),
    }


def close_session(session_id: str, principal: str, *, now: datetime | None = None) -> dict[str, Any]:
    """Luk en session. En ukendt session er en no-op der svarer lukket."""
    subj = str(principal or "").strip()
    sid = str(session_id or "")
    with _LOCK:
        session = _SESSIONS.pop(sid, None)
    if session is None:
        return {"session_id": sid, "closed": True, "reason": "already_closed"}
    if session["principal"] != subj:
        with _LOCK:
            _SESSIONS[sid] = session
        raise GatewayError("SESSION_PRINCIPAL_MISMATCH", "sessionen tilhører en anden")
    _audit_event(
        "worker.session.closed",
        grant_id=session["grant_id"],
        principal=subj,
        decision="allow",
        host=session["host"],
        correlation_id=sid,
    )
    return {"session_id": sid, "closed": True, "reason": ""}


def revoke_principal(principal: str, *, reason: str = "") -> dict[str, Any]:
    """Tilbagekald bindingen og luk alle principalens sessioner straks."""
    subj = str(principal or "").strip()
    record = binding_store.revoke_binding(subj, reason=reason)
    closed: list[str] = []
    with _LOCK:
        for sid, session in list(_SESSIONS.items()):
            if session["principal"] == subj:
                _SESSIONS.pop(sid, None)
                closed.append(sid)
    _audit_event(
        "worker.binding.revoked",
        grant_id=str(record.get("grant_id") or ""),
        principal=subj,
        decision="allow",
        reason=str(record.get("revoke_reason") or ""),
        host=str(record.get("host") or ""),
    )
    return {"principal": subj, "revoked": True, "closed_sessions": closed}
