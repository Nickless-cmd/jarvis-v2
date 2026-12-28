"""Nexus inspect-operationer (fase 1) — read-only adgang til inspect-workeren på Nexus.

Fire operationer i det lukkede register: ``inspect.status``, ``inspect.read``,
``inspect.log`` og ``inspect.diff``. Handleren er en tynd bro: den åbner en
session gennem gatewayen, udfører kaldet over SSH-transporten og lukker
sessionen igen. Al autorisation (server-side binding, grant-kæde, audit)
bliver i gatewayen — dette modul tilføjer ingen egen adgangskontrol.
"""
from __future__ import annotations

import logging
from typing import Any

from core.services import nexus_inspect_transport as transport
from core.services import nexus_worker_gateway as gateway
from core.services.nexus_operation_contract import Operation

logger = logging.getLogger(__name__)

CAP_INSPECT_READ = "nexus.inspect.read"

_WORKER = None


def _worker():
    global _WORKER
    if _WORKER is None:
        _WORKER = transport.make_ssh_worker()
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
        logger.debug("inspect: open_session afvist for %s: %s", subj, exc.code)
        return {"status": "error", "code": exc.code, "error": exc.reason}
    session_id = str(session.get("session_id") or "")
    try:
        result = gateway.execute(session_id, subj, operation, params or {}, worker=_worker())
    except gateway.GatewayError as exc:
        logger.debug("inspect: execute afvist for %s: %s", subj, exc.code)
        return {"status": "error", "code": exc.code, "error": exc.reason}
    finally:
        try:
            gateway.close_session(session_id, subj)
        except gateway.GatewayError:
            # Sessionen er udløbet eller allerede lukket; lukningen er ikke kaldets resultat.
            logger.debug("inspect: close_session afvist for session=%s", session_id)
    return {"status": "ok", "result": result}


def _op_status(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    return _run(mandate, "inspect.status", params)


def _op_read(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    return _run(mandate, "inspect.read", params)


def _op_log(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    return _run(mandate, "inspect.log", params)


def _op_diff(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    return _run(mandate, "inspect.diff", params)


OPERATIONS: dict[str, Operation] = {
    "inspect.status": Operation(
        id="inspect.status",
        version="1",
        domain="inspect",
        summary="Read-only git status from the cleaned Nexus snapshot (HEAD, branch, changed files)",
        capability=CAP_INSPECT_READ,
        mutation=False,
        approval="none",
        object_boundary="the cleaned, read-only snapshot at /srv/nexus-inspect/snapshot on Nexus",
        service="nexus_worker_gateway.execute",
        evidence="gateway audit line per call (worker.operation.allowed) written before delivery",
        input_schema={"type": "object", "properties": {}, "additionalProperties": False},
        output_schema={
            "type": "object",
            "properties": {
                "head": {"type": "string"},
                "branch": {"type": "string"},
                "changed_files": {"type": "integer"},
            },
        },
        limits={},
        status="implemented",
        load=_op_status,
    ),
    "inspect.read": Operation(
        id="inspect.read",
        version="1",
        domain="inspect",
        summary="Read a file (or a line range) from the cleaned Nexus snapshot",
        capability=CAP_INSPECT_READ,
        mutation=False,
        approval="none",
        object_boundary="files under the snapshot root; traversal, absolute paths, symlink escapes and binaries are refused",
        service="nexus_worker_gateway.execute",
        evidence="gateway audit line per call (worker.operation.allowed) written before delivery",
        input_schema={
            "type": "object",
            "required": ["path"],
            "properties": {
                "path": {"type": "string"},
                "start": {"type": "integer"},
                "end": {"type": "integer"},
            },
            "additionalProperties": False,
        },
        output_schema={"type": "object"},
        limits={},
        status="implemented",
        load=_op_read,
    ),
    "inspect.log": Operation(
        id="inspect.log",
        version="1",
        domain="inspect",
        summary="Read git log from the cleaned Nexus snapshot",
        capability=CAP_INSPECT_READ,
        mutation=False,
        approval="none",
        object_boundary="git history of the read-only snapshot on Nexus",
        service="nexus_worker_gateway.execute",
        evidence="gateway audit line per call (worker.operation.allowed) written before delivery",
        input_schema={
            "type": "object",
            "properties": {"limit": {"type": "integer"}},
            "additionalProperties": False,
        },
        output_schema={"type": "object"},
        limits={},
        status="implemented",
        load=_op_log,
    ),
    "inspect.diff": Operation(
        id="inspect.diff",
        version="1",
        domain="inspect",
        summary="Read git diff (optionally against a ref and limited to one path) from the Nexus snapshot",
        capability=CAP_INSPECT_READ,
        mutation=False,
        approval="none",
        object_boundary="diff of the read-only snapshot on Nexus",
        service="nexus_worker_gateway.execute",
        evidence="gateway audit line per call (worker.operation.allowed) written before delivery",
        input_schema={
            "type": "object",
            "properties": {"ref": {"type": "string"}, "path": {"type": "string"}},
            "additionalProperties": False,
        },
        output_schema={"type": "object"},
        limits={},
        status="implemented",
        load=_op_diff,
    ),
}
