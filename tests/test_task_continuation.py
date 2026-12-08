"""In-session task continuation against the REAL stores: side tasks, in-flight journal, wake intentions and the recovery dispatcher.

Only the edges that are not under test are stubbed (who is the session user, whether the user wrote, which tools the run executed, the
act of starting a run). The staged wake, the dispatcher claim, the preflight and the settlement are the production code paths.
"""
from __future__ import annotations

import pytest

from core.eventbus.events import Event
from core.services import in_flight_runs as ifr
from core.services import side_tasks, task_continuation as tc
from core.services import visible_run_recovery_dispatcher as dispatcher
from core.services.task_continuation_policy import HARD_MAX_WAVES

OWNER, SESSION = "owner-1", "chat-sess-1"
_REAL_RUN_TOOL_FACTS = tc.run_tool_facts            # the autouse fixture below stubs the module attribute; keep the real reader here


@pytest.fixture(autouse=True)
def world(isolated_runtime, monkeypatch):
    ifr._mutate(lambda r: r.clear())
    store: list = []                                    # side tasks live in memory per test (the state file is shared between tests)
    monkeypatch.setattr(side_tasks, "load_json", lambda _key, _default: list(store))
    monkeypatch.setattr(side_tasks, "save_json", lambda _key, items: store.__setitem__(slice(None), items))
    state = {"wrote": False, "facts": {"ok": 2, "unknown_mutation": False, "decision_pending": False}, "owner_of_session": OWNER}
    monkeypatch.setattr(tc, "_owner_user_id", lambda: OWNER)
    monkeypatch.setattr(tc, "_user_wrote_after", lambda sid, since: state["wrote"])
    monkeypatch.setattr(tc, "_run_started_at", lambda rid: "2026-12-08T10:00:00+00:00")
    monkeypatch.setattr(tc, "run_tool_facts", lambda rid: dict(state["facts"]))
    import core.services.chat_sessions as cs
    monkeypatch.setattr(cs, "get_session_owner", lambda sid: state["owner_of_session"])
    monkeypatch.delenv("JARVIS_TASK_CONTINUATION", raising=False)
    yield state
    ifr._mutate(lambda r: r.clear())


def make_task(*, continuation: bool = True, max_waves: int = 5) -> str:
    out = side_tasks.flag(title="Flertrinsopgave", prompt="Gør A, B og C", owner_user_id=OWNER, session_id=SESSION)
    sid = out["side_task_id"]
    r = side_tasks.resolve(sid, decision="running", arbejds_session=SESSION, arbejds_run_id="r0", lukket_af="jarvis")
    assert r["status"] == "ok", r
    if continuation:
        e = tc.enable(sid, session_id=SESSION, actor_user_id=OWNER, scope="A, B, C — ingen deploy", max_waves=max_waves, via_run_id="r0")
        assert e["status"] == "ok", e
    return sid


def wakes() -> list[dict]:
    return [r for r in ifr._load().values() if r.get("wake_kind") == tc.WAKE_KIND]


def end_run(run_id="r0", exit_reason="completed", terminal="completed", recovery_task_id="") -> dict:
    return tc.consider(run_id=run_id, session_id=SESSION, exit_reason=exit_reason, terminal_state=terminal, recovery_task_id=recovery_task_id)


# ── authorisation ────────────────────────────────────────────────────────────

def test_enable_stores_who_what_and_how_long():
    sid = make_task(max_waves=3)
    cont = side_tasks.get(sid)["continuation"]
    assert (cont["enabled"], cont["authorised_by"], cont["authorised_role"], cont["max_waves"], cont["waves"]) == (True, OWNER, "owner", 3, 0)
    assert cont["scope"].startswith("A, B, C") and cont["authorised_at"] and cont["authorised_via_run"] == "r0"


@pytest.mark.parametrize("kwargs, needle", [
    ({"actor_user_id": ""}, "autentificeret"),
    ({"actor_user_id": "mallory"}, "kun ejeren"),
    ({"session_id": "another-session"}, "ikke i denne samtale"),
])
def test_enable_refuses_what_it_must(kwargs, needle):
    out = side_tasks.flag(title="T", prompt="p", owner_user_id=OWNER, session_id=SESSION)
    sid = out["side_task_id"]
    side_tasks.resolve(sid, decision="running", arbejds_session=SESSION, arbejds_run_id="r0", lukket_af="jarvis")
    args = {"session_id": SESSION, "actor_user_id": OWNER, **kwargs}
    res = tc.enable(sid, **args)
    assert res["status"] == "error" and needle in res["error"]
    assert not (side_tasks.get(sid).get("continuation") or {}).get("enabled")


def test_enable_refuses_a_task_that_is_not_active_and_an_unknown_task():
    out = side_tasks.flag(title="T", prompt="p", owner_user_id=OWNER, session_id=SESSION)
    assert tc.enable(out["side_task_id"], session_id=SESSION, actor_user_id=OWNER)["status"] == "error"        # still pending
    assert tc.enable("side-nope", session_id=SESSION, actor_user_id=OWNER)["status"] == "error"


def test_a_user_may_authorise_continuation_only_for_a_task_they_own():
    out = side_tasks.flag(title="T", prompt="p", owner_user_id="user-9", session_id=SESSION)
    sid = out["side_task_id"]
    side_tasks.resolve(sid, decision="running", arbejds_session=SESSION, arbejds_run_id="r0", lukket_af="jarvis")
    assert tc.enable(sid, session_id=SESSION, actor_user_id="user-8")["status"] == "error"
    ok = tc.enable(sid, session_id=SESSION, actor_user_id="user-9")
    assert ok["status"] == "ok" and side_tasks.get(sid)["continuation"]["authorised_role"] == "user"


def test_max_waves_is_clamped_to_the_hard_cap():
    sid = make_task(max_waves=10_000)
    assert side_tasks.get(sid)["continuation"]["max_waves"] == HARD_MAX_WAVES


# ── staging ──────────────────────────────────────────────────────────────────

def test_a_voluntary_end_on_an_authorised_open_task_stages_exactly_one_system_labelled_wake(world):
    sid = make_task()
    side_tasks.set_next_step(sid, "Skriv test for B")
    res = end_run()
    assert (res["action"], res["wave"]) == ("continue", 1)
    [wake] = wakes()
    assert wake["task_id"] == tc.wake_task_id(sid, 1) and wake["session_id"] == SESSION and wake["status"] == "recovering"
    assert wake["force_user_id"] == OWNER                       # runs as the authorising user, in their own conversation
    msg = wake["original_request"]
    assert msg.startswith("[SYSTEM — opgavefortsættelse, ikke en besked fra brugeren]")      # never passes as the user (history: fabricated consent)
    assert "Skriv test for B" in msg and "ingen deploy" in msg and "hverken nyt mandat" in msg and "bølge 1 af højst 5" in msg
    cont = side_tasks.get(sid)["continuation"]
    assert (cont["waves"], cont["last_decision"], cont["lineage"][0]["from_run"]) == (1, "continue", "r0")


def test_no_task_or_no_authorisation_means_nothing_happens():
    assert end_run()["action"] == "none"                                        # no task bound to the conversation
    sid = make_task(continuation=False)
    assert end_run()["reason"] == "continuation-not-authorised" and not wakes()
    assert side_tasks.get(sid).get("continuation", {}).get("enabled") is not True


def test_duplicate_trigger_never_creates_a_second_wake():
    make_task()
    first, second = end_run(), end_run()
    assert first["action"] == "continue" and (second["action"], second["reason"]) == ("stop", "wake-pending")
    assert len(wakes()) == 1


@pytest.mark.parametrize("exit_reason, terminal", [
    ("budget-opbrugt", "recovering"), ("forced-finalize-unverified", "recovering"), ("completed-truncated", "recovering"),
    ("user-cancelled", "cancelled"), ("interrupted:boom", "failed_terminal"), ("completed", "waiting_for_user"),
])
def test_forced_and_user_stops_are_never_turned_into_continuations(exit_reason, terminal):
    make_task()
    res = end_run(exit_reason=exit_reason, terminal=terminal)
    assert res["action"] == "stop" and not wakes()


@pytest.mark.parametrize("move", ["paused", "blocked", "failed", "completed", "dismissed"])
def test_a_task_the_owner_or_model_closed_or_parked_never_wakes(move):
    sid = make_task()
    kw = {"reason": "x"} if move in {"paused", "blocked", "failed", "dismissed"} else {"bevis": "leveret og verificeret med tests i dag"}
    assert side_tasks.resolve(sid, decision=move, lukket_af="jarvis", **kw)["status"] == "ok"
    res = end_run()
    # A parked or closed task is no longer "active in this conversation", so the glue stops before the policy even runs
    # (the policy's own `task-<status>` reasons are covered in test_task_continuation_policy.py).
    assert (res["action"], res["reason"]) == ("none", "no-task") and not wakes()
    assert side_tasks.get(sid)["status"] == move


def test_a_new_user_message_wins_over_continuation(world):
    make_task()
    world["wrote"] = True
    assert end_run()["reason"] == "user-active" and not wakes()


def test_unknown_effect_or_pending_decision_stops_and_is_never_retried(world):
    sid = make_task()
    world["facts"] = {"ok": 3, "unknown_mutation": True, "decision_pending": False}
    res = end_run()
    assert (res["reason"], res["notable"]) == ("unknown-outcome", True) and not wakes()
    world["facts"] = {"ok": 3, "unknown_mutation": False, "decision_pending": True}
    assert end_run()["reason"] == "unknown-outcome" and not wakes()
    assert side_tasks.get(sid)["continuation"]["last_reason"] == "unknown-outcome"


def test_another_users_conversation_does_not_inherit_the_authorisation(world):
    make_task()
    world["owner_of_session"] = "someone-else"
    res = end_run()
    assert res["reason"] == "authorisation-user-mismatch" and not wakes()


def test_kill_switch_stops_everything(monkeypatch):
    make_task()
    monkeypatch.setenv("JARVIS_TASK_CONTINUATION", "off")
    assert end_run()["reason"] == "kill-switch-off" and not wakes()


def test_autonomous_runs_never_continue_this_way():
    make_task()
    assert tc.consider(run_id="autonomous-abc", session_id=SESSION, exit_reason="completed", terminal_state="completed")["reason"] == "autonomous-run"


# ── preflight at dispatch time ───────────────────────────────────────────────

def staged_wake(**kw) -> dict:
    sid = make_task(**kw)
    end_run()
    [wake] = wakes()
    return {**wake, "_sid": sid}


def test_preflight_passes_for_a_healthy_staged_wake():
    assert tc.preflight(staged_wake()) == ""


def test_preflight_rechecks_status_switch_and_session(monkeypatch):
    wake = staged_wake()
    sid = wake["_sid"]
    side_tasks.resolve(sid, decision="paused", reason="ejeren pausede", lukket_af="owner")
    assert tc.preflight(wake) == "task-paused"
    side_tasks.resolve(sid, decision="running", arbejds_session=SESSION, arbejds_run_id="r0", lukket_af="jarvis")
    assert tc.preflight(wake) == ""
    monkeypatch.setenv("JARVIS_TASK_CONTINUATION", "0")
    assert tc.preflight(wake) == "kill-switch-off"
    monkeypatch.delenv("JARVIS_TASK_CONTINUATION")
    assert tc.preflight({**wake, "session_id": "another"}) == "session-mismatch"
    assert tc.preflight({**wake, "task_id": "taskcont-nope"}) == "malformed-wake-id"
    assert tc.preflight({**wake, "task_id": tc.wake_task_id("side-missing", 1)}) == "task-missing"


def test_preflight_catches_a_mandate_revoked_between_staging_and_start(monkeypatch):
    wake = staged_wake()
    monkeypatch.setattr(side_tasks, "dispatch_gate", lambda task, **k: (False, "mandat ugyldigt: revoked"))
    assert tc.preflight(wake).startswith("mandate-invalid")


def test_preflight_and_dispatcher_do_not_confuse_a_normal_last_wave_with_an_overrun():
    wake = staged_wake(max_waves=1)                 # wave 1 of 1 is legitimate: it was counted when staged
    assert tc.preflight(wake) == ""
    assert tc.preflight({**wake, "task_id": tc.wake_task_id(wake["_sid"], 2)}) == "wave-cap"


# ── the dispatcher honours preflight and relinks the task ────────────────────

def test_dispatcher_drops_a_wake_whose_task_was_paused_and_records_why(monkeypatch):
    wake = staged_wake()
    side_tasks.resolve(wake["_sid"], decision="paused", reason="stop", lukket_af="owner")
    started = []
    import core.services.visible_runs_sections.detached_run as dr
    monkeypatch.setattr(dr, "start_user_run_detached", lambda **kw: started.append(kw) or "r-never")
    monkeypatch.setattr(dispatcher, "_samtalen_gik_videre", lambda *a, **k: False)
    out = dispatcher.recover_due_once(owner="test-owner")
    assert not started and out["error"].startswith("task-continuation:task-paused")
    assert ifr._load()[wake["task_id"]]["status"] == "cancelled"
    assert "preflight:task-paused" in side_tasks.get(wake["_sid"])["continuation"]["last_reason"]


# ── events ───────────────────────────────────────────────────────────────────

def test_the_event_family_is_registered_and_events_are_really_published(monkeypatch):
    for kind in ("authorised", "staged", "started", "stopped"):
        Event.create(f"task_continuation.{kind}", {"x": 1})          # would raise "Unsupported event family" if unregistered
    seen = []
    from core.eventbus.bus import event_bus
    monkeypatch.setattr(event_bus, "publish", lambda kind, payload=None, **k: seen.append((kind, dict(payload or {}))))
    make_task()
    end_run()
    kinds = [k for k, _ in seen]
    assert "task_continuation.authorised" in kinds and "task_continuation.staged" in kinds
    staged = dict(seen)["task_continuation.staged"]
    assert (staged["wave"], staged["of"], staged["session_id"]) == (1, 5, SESSION)


# ── observability ────────────────────────────────────────────────────────────

def test_describe_and_status_line_tell_the_owner_where_it_stands():
    sid = make_task(max_waves=4)
    side_tasks.set_next_step(sid, "Kør testene")
    end_run()
    task = side_tasks.get(sid)
    d = tc.describe(task)
    assert (d["enabled"], d["wave"], d["max_waves"], d["waves_left"], d["next_step"], d["last_reason"]) == (True, 1, 4, 3, "Kør testene", "open-authorised-task")
    assert d["authorised_by"] == OWNER and d["lineage"][0]["wave"] == 1
    assert "bølge 1/4" in tc.status_line(task) and "Kør testene" in tc.status_line(task)
    assert tc.describe(None) == {"enabled": False} and tc.status_line({"continuation": {}}) == ""


def test_wake_task_id_roundtrip():
    assert tc.parse_wake_task_id(tc.wake_task_id("side-4c83d1dac7", 3)) == ("side-4c83d1dac7", 3)
    assert tc.parse_wake_task_id("taskcont-") is None and tc.parse_wake_task_id("agent-wait-1") is None
    assert tc.parse_wake_task_id("taskcont-x-notanumber") is None


def test_a_wave_does_not_block_its_own_successor_but_another_wake_does():
    """While a wave's segment exits, ITS wake record is still `running` (the detached wrapper holds the lease). That must not count as
    'another wake pending' — otherwise the chain would stop after one wave. A DIFFERENT live wake in the conversation must."""
    sid = make_task()
    assert end_run()["action"] == "continue"
    [first] = wakes()
    ifr._mutate(lambda r: r[first["task_id"]].update(status="running"))          # the dispatcher claimed it and the wave runs
    res = end_run(run_id="visible-wave-1", recovery_task_id=first["task_id"])
    assert (res["action"], res["wave"]) == ("continue", 2)                        # its own wake is ignored; progress was made (ok=2)
    from core.services.agent_wake_intentions import stage_wake
    ifr._mutate(lambda r: [r.pop(k) for k in [k for k, v in r.items() if v.get("wake_kind") == tc.WAKE_KIND]])
    stage_wake(task_id="agent-wait-live", session_id=SESSION, owner_user_id=OWNER, message="x")
    assert end_run(run_id="visible-wave-2", recovery_task_id=tc.wake_task_id(sid, 2))["reason"] == "wake-pending"


def test_a_wave_is_recognised_by_its_journal_task_id_and_a_quiet_wave_counts_toward_no_progress(world):
    sid = make_task()
    world["facts"] = {"ok": 0, "unknown_mutation": False, "decision_pending": False}
    first = end_run(run_id="visible-wave-1", recovery_task_id=tc.wake_task_id(sid, 1))     # wave 1 executed no tool
    assert first["action"] == "continue" and side_tasks.get(sid)["continuation"]["no_progress"] == 1
    ifr._mutate(lambda r: r.clear())
    second = end_run(run_id="visible-wave-2", recovery_task_id=tc.wake_task_id(sid, 2))
    assert (second["action"], second["reason"]) == ("stop", "no-progress")
    assert side_tasks.get(sid)["status"] == "paused"                                         # the runtime parks it with a reason
    # a plain user run (no wake task id) with no tools is NOT a wave and is never counted as no-progress


# ── the evidence reader (real events table) ──────────────────────────────────

def _insert_events(rows):
    import json
    from core.runtime.db import connect
    with connect() as conn:
        for kind, payload in rows:
            conn.execute("INSERT INTO events (kind, payload_json, created_at) VALUES (?, ?, ?)", (kind, json.dumps(payload), "2026-12-08T12:00:00+00:00"))
        conn.commit()


def test_run_tool_facts_reads_status_mutating_and_ignores_other_runs(isolated_runtime):
    _insert_events([
        ("tool.completed", {"run_id": "r-a", "tool": "bash", "status": "ok", "mutating": True}),
        ("tool.completed", {"run_id": "r-a", "tool": "read_file", "status": "ok"}),
        ("tool.completed", {"run_id": "r-a", "tool": "bash", "status": "timeout", "mutating": True}),
        ("tool.completed", {"run_id": "r-a", "tool": "bash", "status": "approval_needed"}),
        ("tool.completed", {"run_id": "r-b", "tool": "bash", "status": "ok"}),
        ("tool.completed", {"run_id": "r-c", "tool": "bash", "status": "timeout", "mutating": False}),   # a read-only timeout is not an unknown EFFECT
    ])
    facts = _REAL_RUN_TOOL_FACTS("r-a")
    assert (facts["ok"], facts["unknown_mutation"], facts["decision_pending"]) == (2, True, True)
    quiet = {"ok": 0, "unknown_mutation": False, "decision_pending": False}
    assert _REAL_RUN_TOOL_FACTS("r-c") == quiet and _REAL_RUN_TOOL_FACTS("") == quiet and _REAL_RUN_TOOL_FACTS("r-none") == quiet


def test_run_tool_facts_still_sees_a_long_runs_events_behind_thousands_of_other_events(isolated_runtime):
    """The first reader looked at the latest 600 events of ALL kinds (≈ 12 minutes in production) and would have missed this one."""
    _insert_events([("tool.completed", {"run_id": "r-long", "tool": "bash", "status": "timeout", "mutating": True})]
                   + [("heartbeat.tick", {"i": i}) for i in range(1500)])
    assert _REAL_RUN_TOOL_FACTS("r-long")["unknown_mutation"] is True


def test_unreadable_evidence_fails_closed_end_to_end(monkeypatch, world):
    import core.runtime.db as db
    monkeypatch.setattr(db, "connect", lambda *a, **k: (_ for _ in ()).throw(OSError("db nede")))
    assert _REAL_RUN_TOOL_FACTS("r0")["unreadable"] is True
    make_task()
    monkeypatch.setattr(tc, "run_tool_facts", lambda rid: {"ok": 0, "unknown_mutation": False, "decision_pending": False, "unreadable": True})
    res = end_run()
    assert (res["reason"], res["notable"]) == ("unknown-outcome", True) and not wakes()


# ── enable() cannot be used to reset or raise a budget, and only an owner-started turn may authorise ──────────

def test_a_repeated_enable_never_resets_waves_no_progress_or_the_cap():
    sid = make_task(max_waves=2)
    end_run()
    side_tasks.update_continuation(sid, lambda c: {**c, "no_progress": 1})
    again = tc.enable(sid, session_id=SESSION, actor_user_id=OWNER, max_waves=10, scope="større", via_run_id="r0")
    assert again["status"] == "ok" and again["note"].startswith("allerede godkendt")
    cont = side_tasks.get(sid)["continuation"]
    assert (cont["waves"], cont["no_progress"], cont["max_waves"], cont["scope"]) == (1, 1, 2, "A, B, C — ingen deploy")


def test_the_owner_changes_the_grant_by_disabling_and_authorising_again_in_a_turn_of_their_own():
    sid = make_task(max_waves=1)
    end_run()
    tc.disable(sid, reason="ejeren")
    fresh = tc.enable(sid, session_id=SESSION, actor_user_id=OWNER, max_waves=4, via_run_id="visible-owner-turn")
    assert fresh["status"] == "ok"
    cont = side_tasks.get(sid)["continuation"]
    assert (cont["waves"], cont["max_waves"], cont["enabled"]) == (0, 4, True)


def test_a_wave_or_an_autonomous_run_cannot_authorise_continuation():
    sid = side_tasks.flag(title="T", prompt="p", owner_user_id=OWNER, session_id=SESSION)["side_task_id"]
    side_tasks.resolve(sid, decision="running", arbejds_session=SESSION, arbejds_run_id="r0", lukket_af="jarvis")
    ifr.mark_started(run_id="visible-wave-9", session_id=SESSION, user_message="m", task_id=tc.wake_task_id(sid, 1))
    for run in ("visible-wave-9", "autonomous-abc"):
        out = tc.enable(sid, session_id=SESSION, actor_user_id=OWNER, via_run_id=run)
        assert out["status"] == "error" and "ejeren selv startede" in out["error"], run
    assert not (side_tasks.get(sid).get("continuation") or {}).get("enabled")
    assert tc.enable(sid, session_id="", actor_user_id=OWNER)["status"] == "error"
    assert tc.enable(sid, session_id=SESSION, actor_user_id=OWNER, via_run_id="visible-owner-turn")["status"] == "ok"


def test_task_wakes_are_staged_with_their_own_chain_arithmetic():
    sid = make_task(max_waves=2)
    end_run()
    [wake] = wakes()
    assert (wake["recovery_attempt"], wake["recovery_limit"]) == (0, 2)             # claimable: dispatch plus one reclaim, never pre-exhausted
    from core.services.agent_wake_intentions import stage_wake
    default = stage_wake(task_id="agent-wait-d", session_id="other-session", owner_user_id=OWNER, message="m")
    row = ifr._load()["agent-wait-d"]
    assert default["created"] and (row["recovery_attempt"], row["recovery_limit"]) == (1, 3)    # agent_wait keeps its old arithmetic


def test_unknown_effect_is_recognised_by_tool_name_not_only_for_shell(isolated_runtime):
    _insert_events([
        ("tool.completed", {"run_id": "r-e", "tool": "edit_file", "status": "timeout"}),
        ("tool.completed", {"run_id": "r-f", "tool": "read_file", "status": "timeout"}),
        ("tool.completed", {"run_id": "r-g", "tool": "list_agents", "status": "accepted"}),     # accepted on a NON-mutating tool is not an unknown effect
        ("tool.completed", {"run_id": "r-h", "tool": "bash", "status": "accepted", "mutating": True}),
    ])
    assert _REAL_RUN_TOOL_FACTS("r-e")["unknown_mutation"] is True
    assert _REAL_RUN_TOOL_FACTS("r-f")["unknown_mutation"] is False
    assert _REAL_RUN_TOOL_FACTS("r-g")["unknown_mutation"] is False
    assert _REAL_RUN_TOOL_FACTS("r-h")["unknown_mutation"] is True
