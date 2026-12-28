"""Contract checks with generated events and receiver-local file I/O faults."""
import errno
import json
import os
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from core.services import nexus_worker_audit as audit


@pytest.fixture(autouse=True)
def local_state(tmp_path, monkeypatch):
    monkeypatch.setenv("JARVIS_STATE_DIR", str(tmp_path))


@pytest.fixture
def io(monkeypatch):
    # Simulate file faults only in the receiver. Never alter global I/O or permissions.
    proxy = SimpleNamespace(
        getenv=os.getenv, O_WRONLY=os.O_WRONLY, O_CREAT=os.O_CREAT, O_APPEND=os.O_APPEND,
        open=Mock(wraps=os.open), write=Mock(wraps=os.write),
        fsync=Mock(wraps=os.fsync), close=Mock(wraps=os.close),
    )
    monkeypatch.setattr(audit, "os", proxy)
    return proxy


def test_exact_fields_and_serialized_bytes(io):
    event = {
        "event": "access_denied", "grant_id": "synthetic-1", "principal": "synthetic",
        "operation": "example.read", "decision": "deny", "reason": "expired",
        "host": "synthetic", "correlation_id": "synthetic-2",
    }
    assert set(audit.ALLOWED_FIELDS) == {
        *event, "ts",
        "job_id", "exit_code", "duration_ms", "changed_paths", "proposal_id", "artifact_sha256",
    }
    record = audit.append_event(event)
    assert record == {**event, "ts": record["ts"]}
    assert record["ts"].endswith("+00:00")
    data = audit.audit_path().read_bytes()
    assert data == (json.dumps(record, sort_keys=True, ensure_ascii=False) + "\n").encode()
    fd = io.write.call_args.args[0]
    io.write.assert_called_once_with(fd, data)
    io.fsync.assert_called_once_with(fd)
    io.close.assert_called_once_with(fd)


@pytest.mark.parametrize("extra", [
    {"payload": "synthetic body"}, {"content": "synthetic body"},
    {"message": "synthetic body"}, {"reason": {"code": "expired"}},
    {"event": "  "}, {"reason": ["x"]}, {"reason": "a" * 201},
])
def test_bad_event_leaves_existing_bytes_alone(extra):
    audit.append_event({"event": "access_denied", "reason": "expired"})
    original = audit.audit_path().read_bytes()
    with pytest.raises(audit.AuditWriteError):
        audit.append_event({"event": "access_attempt", **extra})
    assert audit.audit_path().read_bytes() == original


@pytest.mark.parametrize("stage,code", [
    ("open", errno.EACCES), ("write", errno.ENOSPC), ("fsync", errno.EIO),
])
def test_output_failure_never_reports_success(io, stage, code):
    getattr(io, stage).side_effect = OSError(code, "simulated file failure")
    with pytest.raises(audit.AuditWriteError) as failure:
        audit.append_event({"event": "access_denied"})
    assert failure.value.__cause__.errno == code
    if stage == "open":
        assert not audit.audit_path().exists()
        io.write.assert_not_called()
        io.close.assert_not_called()
    else:
        io.close.assert_called_once()
        if stage == "write":
            assert audit.audit_path().read_bytes() == b""
            io.fsync.assert_not_called()


@pytest.mark.parametrize("count", [0, 7])
def test_incomplete_io_must_fail_or_write_the_entire_record(io, count):
    # Successful syscall returning a short byte count. Subsequent writes work.
    def short_once(fd, data):
        io.write.side_effect = None
        return os.write(fd, data[:count])

    io.write.side_effect = short_once
    try:
        record = audit.append_event({"event": "access_denied"})
    except audit.AuditWriteError:
        return
    assert audit.audit_path().read_bytes() == (
        json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n").encode()


def test_free_text_payload_is_not_persisted():
    marker = "Fiktiv beskedtekst til lokal test"
    try:
        audit.append_event({"event": "access_denied", "reason": marker})
    except audit.AuditWriteError:
        pass
    if audit.audit_path().exists():
        assert marker not in audit.audit_path().read_text(encoding="utf-8")


@pytest.mark.parametrize("reason", ["unknown_code", "", 0, True, "expired extra", " expired "])
def test_unrecognized_reason_is_rejected_without_writing(reason):
    with pytest.raises(audit.AuditWriteError):
        audit.append_event({"event": "access_denied", "reason": reason})
    assert not audit.audit_path().exists()


def test_legacy_expired_code_remains_supported():
    assert "expired" in audit.REASON_CODES
    event = audit.append_event({"event": "access_denied", "reason": "expired"})
    assert event["reason"] == "expired"
    assert json.loads(audit.audit_path().read_bytes()) == event


def test_partial_line_after_disk_full_blocks_next_append(io):
    def interrupted(fd, data):
        io.write.side_effect = OSError(errno.ENOSPC, "simulated full disk")
        return os.write(fd, data[:7])

    io.write.side_effect = interrupted
    with pytest.raises(audit.AuditWriteError):
        audit.append_event({"event": "access_denied"})
    tail = audit.audit_path().read_bytes()
    assert len(tail) == 7 and not tail.endswith(b"\n")
    io.write.side_effect = None
    with pytest.raises(audit.AuditWriteError):
        audit.append_event({"event": "access_attempt"})
    assert audit.audit_path().read_bytes() == tail


def test_concurrent_short_writes_stay_on_separate_lines(io):
    from concurrent.futures import ThreadPoolExecutor
    import time

    def chunks(fd, data):
        time.sleep(0.0002)
        return os.write(fd, data[:13])

    io.write.side_effect = chunks
    events = [{"event": "access_attempt", "correlation_id": f"local-{i}"} for i in range(12)]
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(audit.append_event, events))
    lines = audit.audit_path().read_bytes().splitlines()
    assert len(lines) == len(events)
    assert sorted(json.loads(line)["correlation_id"] for line in lines) == sorted(
        row["correlation_id"] for row in events)
    assert {json.loads(line)["correlation_id"]: json.loads(line) for line in lines} == {
        record["correlation_id"]: record for record in results}


def test_busy_append_is_bounded_and_leaves_prior_bytes_intact():
    import fcntl

    audit.append_event({"event": "access_attempt"})
    old = audit.audit_path().read_bytes()
    with audit.audit_path().open("ab") as locked:
        fcntl.flock(locked, fcntl.LOCK_EX)
        with pytest.raises(audit.AuditWriteError):
            audit.append_event({"event": "access_denied"})
    assert audit.audit_path().read_bytes() == old
    row = audit.append_event({"event": "access_denied"})
    assert json.loads(audit.audit_path().read_bytes().splitlines()[-1]) == row


def test_independent_writers_preserve_complete_records():
    import subprocess
    import sys

    child = (
        "import sys\n"
        "from core.services import nexus_worker_audit as audit\n"
        "for i in range(6):\n"
        "    audit.append_event({'event':'access_denied','reason':'expired',"
        "'correlation_id':sys.argv[1] + '-' + str(i)})\n"
    )
    workers = [subprocess.Popen([sys.executable, "-c", child, str(i)]) for i in range(3)]
    try:
        assert [p.wait(timeout=10) for p in workers] == [0] * len(workers)
    finally:
        for p in workers:
            if p.poll() is None:
                p.kill()
                p.wait()
    rows = [json.loads(line) for line in audit.audit_path().read_bytes().splitlines()]
    assert len(rows) == 18
    assert {row["correlation_id"] for row in rows} == {f"{i}-{j}" for i in range(3) for j in range(6)}


def test_unknown_session_denied_before_worker_or_grant(monkeypatch):
    from core.services import nexus_worker_gateway as gateway

    def unexpected(*args, **kwargs):
        pytest.fail("unknown session must fail before grant verification or execution")

    monkeypatch.setattr(gateway.authority, "verify_grant", unexpected)
    with pytest.raises(gateway.GatewayError) as err:
        gateway.execute("synthetic-session", "synthetic", "inspect.read",
                        {"path": "synthetic-private"}, worker=unexpected)
    assert err.value.code == "UNKNOWN_SESSION"
    row = json.loads(audit.audit_path().read_bytes())
    assert row["event"] == "worker.operation.denied" and row["reason"] == "UNKNOWN_SESSION"
    assert row["decision"] == "deny"
    assert b"synthetic-private" not in audit.audit_path().read_bytes()


@pytest.mark.parametrize("code", [
    "NO_BINDING", "SESSION_EXPIRED", "SESSION_IDLE", "GRANT_EXPIRED", "GRANT_REVOKED",
    "SCOPE_DENIED", "NO_WORKER", "PATH_OUTSIDE_WORKSPACE", "BINDING_REVOKED", "OPERATION_NOT_ALLOWED",
])
def test_internal_denial_keeps_code_but_never_description(code):
    from core.services import nexus_worker_gateway as gateway

    err = gateway._deny("worker.operation.denied", code, "synthetic description", principal="synthetic")
    assert err.code == code and err.reason == "synthetic description"
    raw = audit.audit_path().read_bytes()
    assert json.loads(raw)["reason"] == code
    assert b"synthetic description" not in raw


@pytest.mark.parametrize(("event", "source", "expected"), [
    ("worker.operation.failed", "RuntimeError", "RuntimeError"),
    ("worker.operation.failed", "TransportError", "TransportError"),
    ("worker.operation.failed", "WorkerError", "WorkerError"),
    ("worker.operation.failed", "UnlistedException", "WORKER_FAILED"),
    ("worker.binding.revoked", "synthetic prose", "BINDING_REVOKED"),
    ("worker.binding.revoked", "", "BINDING_REVOKED"),
    ("worker.session.denied", "unlisted detail", "DENIED"),
])
def test_gateway_audit_adapter_never_requires_real_binding(event, source, expected):
    from core.services import nexus_worker_gateway as gateway

    row = gateway._audit_event(event, reason=source, principal="synthetic")
    assert row["reason"] == expected
    assert json.loads(audit.audit_path().read_bytes()) == row


def test_rejected_operation_cannot_report_success_on_audit_failure(io):
    from core.services import nexus_worker_gateway as gateway

    io.write.return_value = 0
    with pytest.raises(audit.AuditWriteError):
        gateway._deny("worker.session.denied", "NO_BINDING", "synthetic")
    assert audit.audit_path().read_bytes() == b""
