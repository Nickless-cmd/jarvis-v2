"""Two clients, one service pair. No actual service or network calls."""
import json
import multiprocessing
import subprocess

import pytest

from scripts import deferred_restart as dr, restart_coordination as rc
from core.tools import restart_self_tools as rst

OLD = "1" * 40
NEW = "2" * 40
PAIR = ["jarvis-api", "jarvis-runtime"]


@pytest.fixture
def host(tmp_path, monkeypatch):
    monkeypatch.setattr(rc, "STATE", tmp_path)
    monkeypatch.setenv("JARVIS_DEPLOY_EXPECTED_OID", NEW)
    monkeypatch.setenv("JARVIS_DEPLOY_REPO", str(tmp_path))
    monkeypatch.setattr(dr, "_deploy_checkout_problem", lambda: "")
    monkeypatch.setattr(dr, "wait_for_idle", lambda *a, **k: (5, ""))
    monkeypatch.setattr(dr, "_run_is_alive", lambda _: False)
    monkeypatch.setattr(dr, "_andre_lever", lambda _: "")
    monkeypatch.setattr(dr, "_afbryd", lambda *a: None)
    monkeypatch.setattr(dr, "_fejlet", lambda *a: None)
    monkeypatch.setattr(rc, "TRIES", 1)
    monkeypatch.setattr(rc, "_version", lambda svc: (tmp_path / svc).read_text())
    for svc in PAIR:
        (tmp_path / svc).write_text(OLD)
    def restart(cmd, **kwargs):
        assert cmd[:-1] == ["sudo", "systemctl", "restart"]
        with (tmp_path / "calls").open("a") as fp:
            print(cmd[-1], file=fp)
        (tmp_path / cmd[-1]).write_text(NEW)
        return subprocess.CompletedProcess(cmd, 0)
    monkeypatch.setattr(dr.subprocess, "run", restart)
    return tmp_path


def run(rid=""):
    return dr.main(["deferred_restart.py", rid, ",".join(PAIR)])


def test_second_deploy_even_minutes_later_is_noop(host):
    assert run() == run("other") == 0
    assert (host / "calls").read_text().splitlines() == PAIR


def test_two_processes_one_pair(host):
    ctx = multiprocessing.get_context("fork")
    barrier = ctx.Barrier(2)
    def client(rid):
        barrier.wait(5)
        raise SystemExit(run(rid))
    procs = [ctx.Process(target=client, args=(rid,)) for rid in ("", "visible-x")]
    for proc in procs:
        proc.start()
    for proc in procs:
        proc.join(10)
        assert proc.exitcode == 0
    assert (host / "calls").read_text().splitlines() == PAIR


def test_manual_maintenance_restarts_live_pair(host, monkeypatch):
    assert run() == 0
    monkeypatch.setenv("JARVIS_RESTART_MAINTENANCE", "1")
    ids = iter(["old", "old", "new", "new"])
    monkeypatch.setattr(rc, "_invocation", lambda svc: next(ids))
    assert run("maintenance") == 0
    assert (host / "calls").read_text().splitlines() == PAIR * 2


def test_only_outdated_member_restarted(host):
    (host / PAIR[0]).write_text(NEW)
    assert run() == 0
    assert (host / "calls").read_text().splitlines() == PAIR[1:]


@pytest.mark.parametrize("reason", ["missing", "new_run", "invalid_intent", "head_changed"])
def test_uncertainty_stops_dispatch(host, monkeypatch, reason):
    if reason == "missing":
        monkeypatch.setattr(rc, "_version", lambda _: "")
    if reason == "new_run":
        monkeypatch.setattr(dr, "_andre_lever", lambda _: "busy")
    if reason == "invalid_intent":
        (host / "deploy-inflight.json").write_text("!")
    if reason == "head_changed":
        monkeypatch.setattr(dr, "_deploy_checkout_problem", lambda: "HEAD")
    assert run() == 2
    assert not (host / "calls").exists()


def test_timeout_no_blind_replay_then_positive_reconciliation(host, monkeypatch):
    def uncertain(cmd, **kw):
        (host / "calls").touch()
        raise subprocess.TimeoutExpired(cmd, 90)
    monkeypatch.setattr(dr.subprocess, "run", uncertain)
    assert run() == 1
    monkeypatch.setattr(dr.subprocess, "run", lambda *a, **k: pytest.fail("replay"))
    assert run() == 2
    for svc in PAIR:
        (host / svc).write_text(NEW)
    assert run() == 0
    assert not (host / "deploy-inflight.json").exists()


def test_pinned_deferred_tool_and_separate_confirmations(host, monkeypatch):
    monkeypatch.setattr(rst, "_head", lambda: NEW)
    monkeypatch.setattr(rst, "_andre_aktive_koersler", lambda _: [])
    seen = []
    def launch(cmd, **kw):
        seen.append(kw["env"])
        return type("P", (), {"pid": 42})()
    monkeypatch.setattr(rst.subprocess, "Popen", launch)
    for _ in range(2):
        assert rst._exec_restart_self({"defer_until_idle": True})["status"] == "ok"
    a, b = seen
    assert a["JARVIS_DEPLOY_EXPECTED_OID"] == NEW
    first, second = [env["JARVIS_RESTART_REQUEST"] for env in seen]
    assert first != second
    delivered = []
    monkeypatch.setattr(rst, "_deliver_restart_file", lambda file: delivered.append(json.loads(file.read_text())))
    assert run() == 0
    assert not delivered
    monkeypatch.setenv("JARVIS_RESTART_REQUEST", first)
    assert run("tool") == 0
    assert "allerede" in delivered[0]["custom_message"]
    assert rc.waiting(second).exists()
    assert not rc.waiting(first).exists()
    assert (host / "calls").read_text().splitlines() == PAIR


def test_timeout_first_member_can_finish_without_replaying_verified_member(host, monkeypatch):
    restart = rc._restart
    def uncertain(service):
        restart(service)
        raise subprocess.TimeoutExpired(service, 90)
    monkeypatch.setattr(rc, "_restart", uncertain)
    assert run() == 1
    assert (host / "calls").read_text().splitlines() == PAIR[:1]
    monkeypatch.setattr(rc, "_restart", restart)
    assert run() == 0
    assert (host / "calls").read_text().splitlines() == PAIR


def test_new_activity_between_units_stops_second_restart(host, monkeypatch):
    monkeypatch.setattr(dr, "_andre_lever", lambda _: "busy" if (host / "calls").exists() else "")
    assert run() == 1
    assert (host / "calls").read_text().splitlines() == PAIR[:1]
    assert not (host / "deploy-inflight.json").exists()


def test_only_actual_service_in_receipt_and_reused_id_rejected(host, monkeypatch):
    (host / PAIR[0]).write_text(NEW)
    req = "a" * 32
    rc.waiting(req).write_text("{}")
    monkeypatch.setenv("JARVIS_RESTART_REQUEST", req)
    monkeypatch.setattr(rst, "deliver_verified_restarts", lambda: None)
    assert run() == 0
    assert json.loads(rc.waiting(req).with_suffix(".ready").read_text())["services"] == PAIR[1:]
    monkeypatch.setenv("JARVIS_RESTART_MAINTENANCE", "1")
    assert run() == 2
    assert (host / "calls").read_text().splitlines() == PAIR[1:]


def test_busy_session_without_active_slot(monkeypatch):
    monkeypatch.setattr("core.services.visible_runs_sections.run_control_state._get_active_visible_run_state", lambda: {})
    def live(*, max_alder_s):
        assert max_alder_s == 0
        return [{"run_id": "visible-long"}]
    monkeypatch.setattr("core.services.in_flight_runs.levende_koersler", live)
    assert dr._andre_lever("") == "visible-long"


@pytest.mark.parametrize("line,blocked", [
    ("?? .ab-eval/", False),
    ("?? apps/jarvis-desk/dist-web.bak-123456789/", False),
    (" M .ab-eval/file", True),
    ("?? apps/jarvis-desk/dist-web.bak-x/", True),
    ("?? scripts/extra.py", True),
])
def test_local_backups_do_not_allow_unrelated_dirt(tmp_path, monkeypatch, line, blocked):
    monkeypatch.setenv("JARVIS_DEPLOY_EXPECTED_OID", NEW)
    monkeypatch.setenv("JARVIS_DEPLOY_REPO", str(tmp_path))
    monkeypatch.setattr(dr.subprocess, "run", lambda cmd, **kw: subprocess.CompletedProcess(
        cmd, 0, stdout=NEW if "rev-parse" in cmd else line + "\n"))
    assert bool(dr._deploy_checkout_problem()) is blocked


# Exercise the real polling budget instead of the one-shot test fixture.
_CONFIGURED_TRIES = rc.TRIES


@pytest.mark.parametrize("ready_at,cost", [(40, 0), (45, 2), (None, 0), (None, 2)])
def test_delayed_health_keeps_single_dispatch(host, monkeypatch, ready_at, cost):
    from types import SimpleNamespace

    clock = [0]

    def advance(seconds):
        clock[0] += seconds

    def version(service):
        value = (host / service).read_text()
        if service == "jarvis-runtime" and value == NEW:
            advance(cost)
            if ready_at is None or clock[0] < ready_at:
                return ""
        return value

    monkeypatch.setattr(rc, "TRIES", _CONFIGURED_TRIES)
    monkeypatch.setattr(rc, "time", SimpleNamespace(monotonic=lambda: clock[0], sleep=advance))
    monkeypatch.setattr(rc, "_version", version)
    pending = host / "deploy-inflight.json"
    assert run() == (1 if ready_at is None else 0)
    assert pending.exists() == (ready_at is None)
    if ready_at is None:
        assert 60 <= clock[0] <= 78
        assert run() == 2  # unresolved intent must keep blocking new restarts
    assert (host / "calls").read_text().splitlines() == PAIR
