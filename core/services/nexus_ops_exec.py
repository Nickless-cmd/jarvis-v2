"""Exec-operationer (fase 2) — sandkassede kommandoer på Nexus.

Én operation i det lukkede register: ``exec.run``. Handleren er en tynd bro til
gatewayen: åbn session, kør kaldet over SSH-transporten, luk sessionen.

Kommandoen kører ALDRIG på værten: workeren starter den i en bubblewrap-
sandkasse med ``--unshare-all`` (intet netværk), repo og runtime skrivebeskyttet
(``config`` og ``auth`` dækket af tomme tmpfs) og kun ``/work`` skrivbar. Kan
sandkassen ikke etableres, afviser workeren kaldet.

Al autorisation — binding, grant-kæde, audit — ligger i gatewayen.
"""
from __future__ import annotations

import logging
from typing import Any

from core.services import nexus_exec_transport as transport
from core.services import nexus_worker_gateway as gateway
from core.services.nexus_operation_contract import Operation

logger = logging.getLogger(__name__)

CAP_EXEC = "nexus.exec.run"
CAP_EXEC_READ = "nexus.exec.read"
CAP_EXEC_PATCH = "nexus.exec.patch_proposal"

_WORKER = None


def _worker():
    global _WORKER
    if _WORKER is None:
        _WORKER = transport.make_principal_worker()
    return _WORKER


def _principal(mandate: dict[str, Any] | None) -> str:
    if not mandate:
        return ""
    return str(mandate.get("principal_id") or "").strip()


def _run(mandate: dict[str, Any] | None, operation: str, params: dict[str, Any] | None) -> dict[str, Any]:
    subj = _principal(mandate)
    if not subj:
        return {"status": "error", "code": "DENIED", "error": "missing verified principal_id"}
    try:
        session = gateway.open_session(subj)
    except gateway.GatewayError as exc:
        logger.debug("exec: open_session afvist for %s: %s", subj, exc.code)
        return {"status": "error", "code": exc.code, "error": exc.reason}
    session_id = str(session.get("session_id") or "")
    try:
        result = gateway.execute(session_id, subj, operation, params or {}, worker=_worker())
    except gateway.GatewayError as exc:
        logger.debug("exec: execute afvist for %s: %s", subj, exc.code)
        return {"status": "error", "code": exc.code, "error": exc.reason}
    finally:
        try:
            gateway.close_session(session_id, subj)
        except gateway.GatewayError:
            # Sessionen er udløbet eller allerede lukket; lukningen er ikke kaldets resultat.
            logger.debug("exec: close_session afvist for session=%s", session_id)
    return {"status": "ok", "result": result}


def _op_run(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    return _run(mandate, "exec.run", params)


def _op_patch_proposal(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    return _run(mandate, "exec.patch_proposal", params)


def _op_patch_read(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    return _run(mandate, "exec.patch_read", params)


OPERATIONS: dict[str, Operation] = {
    "exec.run": Operation(
        id="exec.run",
        version="1",
        domain="exec",
        summary="Run one command (argv, no shell) inside a bubblewrap sandbox on Nexus",
        capability=CAP_EXEC,
        mutation=True,
        approval="none",
        object_boundary=(
            "bwrap --unshare-all sandbox on Nexus: repo and runtime mounted read-only "
            "(config/auth masked by empty tmpfs), only /work writable, no network, no shell"
        ),
        service="nexus_worker_gateway.execute",
        evidence="gateway audit line per call (worker.operation.allowed) written before delivery",
        input_schema={
            "type": "object",
            "required": ["argv"],
            "properties": {
                "argv": {"type": "array", "items": {"type": "string"}},
                "timeout_s": {"type": "integer", "minimum": 1, "maximum": 300},
            },
            "additionalProperties": False,
        },
        output_schema={
            "type": "object",
            "properties": {
                "exit_code": {"type": "integer"},
                "stdout": {"type": "string"},
                "stderr": {"type": "string"},
                "truncated": {"type": "boolean"},
            },
        },
        limits={"max_timeout_s": 300, "max_output_chars": 200000, "max_argv": 64},
        status="implemented",
        load=_op_run,
    ),
    "exec.patch_proposal": Operation(
        id="exec.patch_proposal",
        version="1",
        domain="exec",
        summary="Save a version-bound patch proposal artifact tied to the principal's Nexus worktree HEAD",
        capability=CAP_EXEC_PATCH,
        mutation=True,
        approval="none",
        object_boundary=(
            "the principal's own /srv/nexus-work/<navn>/proposals/ on Nexus — never /repo "
            "and never another principal's worktree; the diff is stored, not applied"
        ),
        service="nexus_worker_gateway.execute",
        evidence="gateway audit line per call (worker.operation.allowed) written before delivery",
        input_schema={
            "type": "object",
            "required": ["title", "summary", "diff"],
            "properties": {
                "title": {"type": "string"},
                "summary": {"type": "string"},
                "diff": {"type": "string"},
                "base_revision": {"type": "string"},
            },
            "additionalProperties": False,
        },
        output_schema={
            "type": "object",
            "properties": {
                "proposal_id": {"type": "string"},
                "base_revision": {"type": "string"},
                "head_revision": {"type": "string"},
                "diff_sha256": {"type": "string"},
                "diff_bytes": {"type": "integer"},
                "changed_paths": {"type": "array", "items": {"type": "string"}},
                "status": {"type": "string"},
                "applied_to_repo": {"type": "boolean"},
            },
        },
        limits={"max_diff_chars": 500000, "max_changed_paths": 200},
        status="implemented",
        load=_op_patch_proposal,
    ),
    "exec.patch_read": Operation(
        id="exec.patch_read",
        version="1",
        domain="exec",
        summary="Read a stored patch proposal back from the principal's Nexus proposals directory",
        capability=CAP_EXEC_READ,
        mutation=False,
        approval="none",
        object_boundary="the principal's own /srv/nexus-work/<navn>/proposals/ on Nexus",
        service="nexus_worker_gateway.execute",
        evidence="gateway audit line per call (worker.operation.allowed) written before delivery",
        input_schema={
            "type": "object",
            "required": ["proposal_id"],
            "properties": {"proposal_id": {"type": "string"}},
            "additionalProperties": False,
        },
        output_schema={
            "type": "object",
            "properties": {
                "proposal_id": {"type": "string"},
                "manifest": {"type": "object"},
                "diff": {"type": "string"},
                "diff_truncated": {"type": "boolean"},
            },
        },
        limits={"max_output_chars": 200000},
        status="implemented",
        load=_op_patch_read,
    ),
}
