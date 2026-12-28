"""Tests for the Nexus worker gateway (fase 1: inspect).

Dækker pilot-kravene: gyldig session, grant-tjek ved hvert kald, forkert vært,
tilbagekaldt/udløbet grant, udløbet/inaktiv session, ukendt operation,
path-eskalation og audit-fejl der afviser uden at kalde workeren.
"""
from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

import pytest

from core.services import nexus_delegated_authority as authority
from core.services import nexus_worker_audit as audit
from core.services import nexus_worker_binding as binding
from core.services import nexus_worker_gateway as gateway

OWNER = "1246415163603816499"
PRINCIPAL = "external:chatgpt"
SNAPSHOT = "/srv/nexus-snapshot"
OPS = ["inspect.read", "inspect.status", "inspect.log", "inspect.diff"]


@pytest.fixture
def gw(isolated_runtime, tmp_path, monkeypatch):
    monkeypatch.setenv("JARVIS_STATE_DIR", str(tmp_path / "state"))
    gateway._reset_sessions()
    yield tmp_path
    gateway._reset_sessions()


def _grant(expires_in=timedelta(hours=2), **overrides):
    kwargs = {
        "issuer_principal": OWNER,
        "issuer_role": "owner",
        "subject_principal": PRINCIPAL,
        "allowed_operations": OPS,
        "workspace_roots": [SNAPSHOT],
        "max_side_effect": "read",
        "can_delegate": False,
        "max_depth": 0,
        "max_fanout": 0,
        "expires_at": (datetime.now(UTC) + expires_in).isoformat(),
    }
    kwargs.update(overrides)
    return authority.issue_root_grant(**kwargs)


def _bind(grant_id, **overrides):
    kwargs = {
        "principal": PRINCIPAL,
        "grant_id": grant_id,
        "host": gateway.WORKER_HOST,
        "workspace_root": SNAPSHOT,
        "allowed_operations": OPS,
        "created_by": OWNER,
    }
    kwargs.update(overrides)
    return binding.bind_grant(**kwargs)


def _audit_rows():
    path = audit.audit_path()
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def _worker_calls():
    calls = []

    def worker(session, operation, params):
        calls.append((session["session_id"], operation, dict(params)))
        return {"ok": True, "data": "x"}

    return worker, calls


def test_open_execute_close_happy_path_and_audit_order(gw):
    g = _grant()
    _bind(g["grant_id"])
    worker, calls = _worker_calls()
    sess = gateway.open_session(PRINCIPAL)
    assert sess["principal"] == PRINCIPAL
    assert sess["allowed_operations"] == OPS
    out = gateway.execute(sess["session_id"], PRINCIPAL, "inspect.read", {"path": "README.md"}, worker=worker)
    assert out["result"] == {"ok": True, "data": "x"}
    assert calls[0][1] == "inspect.read"
    assert calls[0][2] == {"path": "README.md"}
    gateway.close_session(sess["session_id"], PRINCIPAL)
    rows = _audit_rows()
    assert [r["event"] for r in rows] == [
        "worker.session.opened",
        "worker.operation.allowed",
        "worker.operation.completed",
        "worker.session.closed",
    ]
    assert all(r["grant_id"] == g["grant_id"] for r in rows)
    assert all(r["principal"] == PRINCIPAL for r in rows)
    assert rows[1]["decision"] == "allow"


def test_unknown_principal_is_denied_and_audited(gw):
    with pytest.raises(gateway.GatewayError) as e:
        gateway.open_session("external:evil")
    assert e.value.code == "NO_BINDING"
    rows = _audit_rows()
    assert rows[-1]["event"] == "worker.session.denied"
    assert rows[-1]["decision"] == "deny"


def test_host_mismatch_is_denied(gw):
    g = _grant()
    _bind(g["grant_id"])
    with pytest.raises(gateway.GatewayError) as e:
        gateway.open_session(PRINCIPAL, host="somewhere-else")
    assert e.value.code == "HOST_MISMATCH"


def test_revoked_binding_is_denied(gw):
    g = _grant()
    _bind(g["grant_id"])
    binding.revoke_binding(PRINCIPAL, reason="slut")
    with pytest.raises(gateway.GatewayError) as e:
        gateway.open_session(PRINCIPAL)
    assert e.value.code == "BINDING_REVOKED"


def test_expired_grant_is_denied_at_open(gw):
    g = _grant(expires_in=timedelta(seconds=60))
    _bind(g["grant_id"])
    with pytest.raises(gateway.GatewayError) as e:
        gateway.open_session(PRINCIPAL, now=datetime.now(UTC) + timedelta(hours=1))
    assert e.value.code == "GRANT_EXPIRED"


def test_revoked_grant_is_denied_at_execute(gw):
    g = _grant()
    _bind(g["grant_id"])
    sess = gateway.open_session(PRINCIPAL)
    authority.revoke_grant(grant_id=g["grant_id"], actor_principal=OWNER, actor_role="owner", reason="test")
    worker, calls = _worker_calls()
    with pytest.raises(gateway.GatewayError) as e:
        gateway.execute(sess["session_id"], PRINCIPAL, "inspect.read", {}, worker=worker)
    assert e.value.code == "GRANT_REVOKED"
    assert calls == []


def test_operation_not_in_inspect_set_is_denied(gw):
    g = _grant()
    _bind(g["grant_id"])
    sess = gateway.open_session(PRINCIPAL)
    worker, calls = _worker_calls()
    with pytest.raises(gateway.GatewayError) as e:
        gateway.execute(sess["session_id"], PRINCIPAL, "workspace.write", {}, worker=worker)
    assert e.value.code == "OPERATION_NOT_ALLOWED"
    assert calls == []


def test_operation_outside_binding_scope_is_denied(gw):
    g = _grant()
    _bind(g["grant_id"], allowed_operations=["inspect.read"])
    sess = gateway.open_session(PRINCIPAL)
    worker, calls = _worker_calls()
    with pytest.raises(gateway.GatewayError) as e:
        gateway.execute(sess["session_id"], PRINCIPAL, "inspect.status", {}, worker=worker)
    assert e.value.code == "OPERATION_OUT_OF_SCOPE"
    assert calls == []


def test_session_absolute_expiry_is_denied(gw):
    g = _grant()
    _bind(g["grant_id"], session_max_seconds=1800)
    t0 = datetime.now(UTC)
    sess = gateway.open_session(PRINCIPAL, now=t0)
    worker, calls = _worker_calls()
    with pytest.raises(gateway.GatewayError) as e:
        gateway.execute(
            sess["session_id"], PRINCIPAL, "inspect.read", {},
            worker=worker, now=t0 + timedelta(seconds=1801),
        )
    assert e.value.code == "SESSION_EXPIRED"
    assert calls == []


def test_session_idle_expiry_is_denied(gw):
    g = _grant()
    _bind(g["grant_id"], idle_seconds=600)
    t0 = datetime.now(UTC)
    sess = gateway.open_session(PRINCIPAL, now=t0)
    worker, calls = _worker_calls()
    with pytest.raises(gateway.GatewayError) as e:
        gateway.execute(
            sess["session_id"], PRINCIPAL, "inspect.read", {},
            worker=worker, now=t0 + timedelta(seconds=601),
        )
    assert e.value.code == "SESSION_IDLE"
    assert calls == []


def test_wrong_principal_on_session_is_denied(gw):
    g = _grant()
    _bind(g["grant_id"])
    sess = gateway.open_session(PRINCIPAL)
    worker, calls = _worker_calls()
    with pytest.raises(gateway.GatewayError) as e:
        gateway.execute(sess["session_id"], "external:other", "inspect.read", {}, worker=worker)
    assert e.value.code == "SESSION_PRINCIPAL_MISMATCH"
    assert calls == []


def test_path_escape_is_denied(gw):
    g = _grant()
    _bind(g["grant_id"])
    sess = gateway.open_session(PRINCIPAL)
    worker, calls = _worker_calls()
    for bad in ("../etc/passwd", "/etc/passwd", "a/../../b"):
        with pytest.raises(gateway.GatewayError) as e:
            gateway.execute(sess["session_id"], PRINCIPAL, "inspect.read", {"path": bad}, worker=worker)
        assert e.value.code == "PATH_OUTSIDE_WORKSPACE"
    assert calls == []


def test_missing_worker_is_denied(gw):
    g = _grant()
    _bind(g["grant_id"])
    sess = gateway.open_session(PRINCIPAL)
    with pytest.raises(gateway.GatewayError) as e:
        gateway.execute(sess["session_id"], PRINCIPAL, "inspect.read", {})
    assert e.value.code == "NO_WORKER"


def test_audit_failure_at_open_denies_and_creates_no_session(gw):
    g = _grant()
    _bind(g["grant_id"])
    blocker = gw / "state" / "nexus-worker-audit"
    blocker.write_text("not a dir", encoding="utf-8")
    with pytest.raises(gateway.GatewayError) as e:
        gateway.open_session(PRINCIPAL)
    assert e.value.code == "AUDIT_UNAVAILABLE"
    assert gateway._SESSIONS == {}


def test_audit_failure_at_execute_denies_and_worker_not_called(gw):
    g = _grant()
    _bind(g["grant_id"])
    sess = gateway.open_session(PRINCIPAL)
    path = audit.audit_path()
    path.unlink()
    path.mkdir()  # audit.jsonl er nu en mappe → åbning med O_APPEND fejler
    worker, calls = _worker_calls()
    with pytest.raises(gateway.GatewayError) as e:
        gateway.execute(sess["session_id"], PRINCIPAL, "inspect.read", {}, worker=worker)
    assert e.value.code == "AUDIT_UNAVAILABLE"
    assert calls == []


def test_revoke_principal_closes_sessions_and_denies_followup(gw):
    g = _grant()
    _bind(g["grant_id"])
    sess = gateway.open_session(PRINCIPAL)
    out = gateway.revoke_principal(PRINCIPAL, reason="stop")
    assert out["revoked"] is True
    assert sess["session_id"] in out["closed_sessions"]
    worker, calls = _worker_calls()
    with pytest.raises(gateway.GatewayError) as e:
        gateway.execute(sess["session_id"], PRINCIPAL, "inspect.read", {}, worker=worker)
    assert e.value.code == "UNKNOWN_SESSION"
    assert calls == []
    assert binding.get_binding(PRINCIPAL)["revoked_at"] != ""


def test_worker_exception_is_audited_as_failed(gw):
    g = _grant()
    _bind(g["grant_id"])
    sess = gateway.open_session(PRINCIPAL)

    def boom(session, operation, params):
        raise RuntimeError("worker døde")

    with pytest.raises(gateway.GatewayError) as e:
        gateway.execute(sess["session_id"], PRINCIPAL, "inspect.read", {}, worker=boom)
    assert e.value.code == "WORKER_FAILED"
    rows = _audit_rows()
    assert rows[-1]["event"] == "worker.operation.failed"
    assert rows[-1]["reason"] == "RuntimeError"
