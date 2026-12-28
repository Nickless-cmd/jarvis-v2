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
CAP_EXEC_START = "nexus.exec.start"
CAP_EXEC_CANCEL = "nexus.exec.cancel"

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


def _op_start(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    return _run(mandate, "exec.start", params)


def _op_status(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    return _run(mandate, "exec.status", params)


def _op_output(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    return _run(mandate, "exec.output", params)


def _op_cancel(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    return _run(mandate, "exec.cancel", params)


def _op_list(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    return _run(mandate, "exec.list", params)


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
    "exec.start": Operation(
        id="exec.start",
        version="1",
        domain="exec",
        summary="Start one command (argv, no shell) as a background job in the bubblewrap sandbox on Nexus",
        capability=CAP_EXEC_START,
        mutation=True,
        approval="none",
        object_boundary=(
            "bwrap --unshare-all sandbox on Nexus; the job survives the SSH call and writes "
            "logs under the principal's own /srv/nexus-work/<navn>/jobs/<job_id>/"
        ),
        service="nexus_worker_gateway.execute",
        evidence="gateway audit line per call (worker.operation.allowed) written before delivery",
        input_schema={
            "type": "object",
            "required": ["argv"],
            "properties": {
                "argv": {"type": "array", "items": {"type": "string"}},
                "timeout_s": {"type": "integer", "minimum": 1, "maximum": 3600},
                "expected_commit": {"type": "string"},
                "expected_tree": {"type": "string"},
                "require_clean_tree": {"type": "boolean"},
            },
            "additionalProperties": False,
        },
        output_schema={
            "type": "object",
            "properties": {
                "job_id": {"type": "string"},
                "status": {"type": "string"},
                "started_at": {"type": "string"},
                "pid": {"type": "integer"},
                "timeout_s": {"type": "integer"},
                "revision": {"type": "string"},
                "tree": {"type": "string"},
                "dirty": {"type": "boolean"},
                "dirty_hash": {"type": "string"},
            },
        },
        limits={"max_timeout_s": 3600, "max_argv": 64, "max_jobs": 100},
        status="implemented",
        load=_op_start,
    ),
    "exec.status": Operation(
        id="exec.status",
        version="1",
        domain="exec",
        summary="Read the state of a background exec job (running, done, cancelled, lost)",
        capability=CAP_EXEC_READ,
        mutation=False,
        approval="none",
        object_boundary="the principal's own /srv/nexus-work/<navn>/jobs/<job_id>/ on Nexus",
        service="nexus_worker_gateway.execute",
        evidence="gateway audit line per call (worker.operation.allowed) written before delivery",
        input_schema={
            "type": "object",
            "required": ["job_id"],
            "properties": {"job_id": {"type": "string"}},
            "additionalProperties": False,
        },
        output_schema={
            "type": "object",
            "properties": {
                "job_id": {"type": "string"},
                "status": {"type": "string"},
                "exit_code": {"type": "integer"},
                "duration_ms": {"type": "integer"},
                "timed_out": {"type": "boolean"},
            },
        },
        limits={"max_output_chars": 200000},
        status="implemented",
        load=_op_status,
    ),
    "exec.output": Operation(
        id="exec.output",
        version="1",
        domain="exec",
        summary="Read a byte range of a background exec job's stdout or stderr log",
        capability=CAP_EXEC_READ,
        mutation=False,
        approval="none",
        object_boundary="the principal's own /srv/nexus-work/<navn>/jobs/<job_id>/{stdout,stderr}.log",
        service="nexus_worker_gateway.execute",
        evidence="gateway audit line per call (worker.operation.allowed) written before delivery",
        input_schema={
            "type": "object",
            "required": ["job_id"],
            "properties": {
                "job_id": {"type": "string"},
                "stream": {"type": "string", "enum": ["stdout", "stderr"]},
                "offset": {"type": "integer", "minimum": 0},
                "limit": {"type": "integer", "minimum": 1},
            },
            "additionalProperties": False,
        },
        output_schema={
            "type": "object",
            "properties": {
                "job_id": {"type": "string"},
                "stream": {"type": "string"},
                "data": {"type": "string"},
                "offset": {"type": "integer"},
                "next_offset": {"type": "integer"},
                "size": {"type": "integer"},
                "eof": {"type": "boolean"},
                "running": {"type": "boolean"},
            },
        },
        limits={"max_output_chars": 200000},
        status="implemented",
        load=_op_output,
    ),
    "exec.cancel": Operation(
        id="exec.cancel",
        version="1",
        domain="exec",
        summary="Stop a running background exec job by signalling its process group",
        capability=CAP_EXEC_CANCEL,
        mutation=True,
        approval="none",
        object_boundary="the principal's own background exec job on Nexus",
        service="nexus_worker_gateway.execute",
        evidence="gateway audit line per call (worker.operation.allowed) written before delivery",
        input_schema={
            "type": "object",
            "required": ["job_id"],
            "properties": {"job_id": {"type": "string"}},
            "additionalProperties": False,
        },
        output_schema={
            "type": "object",
            "properties": {
                "job_id": {"type": "string"},
                "cancelled": {"type": "boolean"},
                "status": {"type": "string"},
            },
        },
        limits={"max_output_chars": 200000},
        status="implemented",
        load=_op_cancel,
    ),
    "exec.list": Operation(
        id="exec.list",
        version="1",
        domain="exec",
        summary="List the principal's background exec jobs with their state",
        capability=CAP_EXEC_READ,
        mutation=False,
        approval="none",
        object_boundary="the principal's own /srv/nexus-work/<navn>/jobs/ on Nexus",
        service="nexus_worker_gateway.execute",
        evidence="gateway audit line per call (worker.operation.allowed) written before delivery",
        input_schema={
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
        output_schema={
            "type": "object",
            "properties": {
                "jobs": {"type": "array", "items": {"type": "object"}},
                "count": {"type": "integer"},
            },
        },
        limits={"max_output_chars": 200000},
        status="implemented",
        load=_op_list,
    ),
}
