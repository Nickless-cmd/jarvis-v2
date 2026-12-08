"""Acceptance (spec part F): a multi-step task with several checkpoints and a forced run limit continues in the SAME session without the
owner typing "continue" — through the production wiring: `afgoer_segment_udfald` (segment exit) -> staged wake -> real dispatcher claim ->
preflight -> run start -> the wave's own exit.

Stubbed edges only: who the session user is, whether the user wrote, which tools a run executed, and the act of starting a visible run
(the fake records the call and journals the run the way a real start does).
"""
from __future__ import annotations

import pytest

from core.services import in_flight_runs as ifr
from core.services import side_tasks, task_continuation as tc
from core.services import visible_run_recovery_dispatcher as dispatcher
from core.services.visible_run_segment_exit import afgoer_segment_udfald

OWNER, SESSION = "owner-1", "chat-e2e-1"
_REAL_RUN_TOOL_FACTS = tc.run_tool_facts            # the harness stubs the module attribute; keep the real evidence reader for one test


class Harness:
    def __init__(self, monkeypatch):
        self.mp = monkeypatch
        self.started: list[dict] = []
        self.facts = {"ok": 3, "unknown_mutation": False, "decision_pending": False}
        self.wrote = False
        self.n = 0
        import core.services.visible_runs_sections.detached_run as dr
        monkeypatch.setattr(dr, "start_user_run_detached", self._start)
        monkeypatch.setattr(dispatcher, "_samtalen_gik_videre", lambda *a, **k: False)
        monkeypatch.setattr(dispatcher, "_runnet_har_svaret", lambda *a, **k: False)
        monkeypatch.setattr(tc, "run_tool_facts", lambda rid: dict(self.facts))
        monkeypatch.setattr(tc, "_user_wrote_after", lambda sid, since: self.wrote)
        monkeypatch.setattr(tc, "_run_started_at", lambda rid: "2026-12-08T10:00:00+00:00")
        monkeypatch.setattr(tc, "_owner_user_id", lambda: OWNER)
        import core.services.chat_sessions as cs
        monkeypatch.setattr(cs, "get_session_owner", lambda sid: OWNER)

    def _start(self, **kw):
        self.n += 1
        run_id = f"visible-wave-{self.n}"
        self.started.append({**kw, "run_id": run_id})
        # A real start journals the run AND ties it to the wake it came from (task_id) — that is how a wave is recognised at its exit.
        ifr.mark_started(run_id=run_id, session_id=kw["session_id"], user_message=kw["message"], task_id=kw.get("recovery_task_id") or "")
        return run_id

    def end(self, run_id: str, exit_reason: str = "completed"):
        """The loop of `run_id` ended with `exit_reason` — through the real segment-exit function."""
        return afgoer_segment_udfald(run_id=run_id, session_id=SESSION, exit_reason=exit_reason, final_text="Færdig med dette skridt.")

    def dispatch(self) -> dict:
        return dispatcher.recover_due_once(owner="e2e-owner")


@pytest.fixture
def h(isolated_runtime, monkeypatch):
    ifr._mutate(lambda r: r.clear())
    store: list = []
    monkeypatch.setattr(side_tasks, "load_json", lambda _k, _d: list(store))
    monkeypatch.setattr(side_tasks, "save_json", lambda _k, items: store.__setitem__(slice(None), items))
    monkeypatch.delenv("JARVIS_TASK_CONTINUATION", raising=False)
    yield Harness(monkeypatch)
    ifr._mutate(lambda r: r.clear())


def open_task(max_waves: int = 5) -> str:
    sid = side_tasks.flag(title="Byg A, B, C og D", prompt="Fire skridt", owner_user_id=OWNER, session_id=SESSION)["side_task_id"]
    assert side_tasks.resolve(sid, decision="running", arbejds_session=SESSION, arbejds_run_id="visible-user-1", lukket_af="jarvis")["status"] == "ok"
    assert tc.enable(sid, session_id=SESSION, actor_user_id=OWNER, scope="A–D", max_waves=max_waves, via_run_id="visible-user-1")["status"] == "ok"
    return sid


def start_user_run(run_id="visible-user-1"):
    ifr.mark_started(run_id=run_id, session_id=SESSION, user_message="Byg A, B, C og D og fortsæt til det er færdigt")


def test_three_checkpoints_and_a_forced_run_limit_continue_in_the_same_session_without_a_manual_continue(h):
    sid = open_task()
    side_tasks.set_next_step(sid, "Byg A")
    start_user_run()

    # checkpoint 1: the owner's own run ends voluntarily (e.g. after a commit)
    h.end("visible-user-1")
    assert h.dispatch()["started"] == 1
    w1 = h.started[-1]
    assert w1["session_id"] == SESSION and w1["force_user_id"] == OWNER and w1["origin"] == "agent-wake"
    assert w1["message"].startswith("[SYSTEM — opgavefortsættelse, ikke en besked fra brugeren]") and "Byg A" in w1["message"]
    assert side_tasks.get(sid)["arbejds_run_id"] == w1["run_id"]                  # the task follows the wave (tool heartbeats update it)

    # checkpoint 2: wave 1 ends voluntarily again
    side_tasks.set_next_step(sid, "Byg B")
    h.end(w1["run_id"])
    assert h.dispatch()["started"] == 1
    w2 = h.started[-1]
    assert "Byg B" in w2["message"] and "bølge 2 af højst 5" in w2["message"]

    # a FORCED run limit in wave 2: the existing recovery owns it — this feature must not add a second continuation
    before = len([r for r in ifr._load().values() if r.get("wake_kind") == tc.WAKE_KIND])
    forced = h.end(w2["run_id"], exit_reason="budget-opbrugt")
    assert forced.decision.should_continue is True                                # the existing recovery path decided to resume
    assert len([r for r in ifr._load().values() if r.get("wake_kind") == tc.WAKE_KIND]) == before
    assert side_tasks.get(sid)["continuation"]["waves"] == 2

    # the existing recovery dispatches and resumes wave 2's work (same task id); when THAT run ends voluntarily it is checkpoint 3
    assert h.dispatch()["started"] == 1
    recovery_run = h.started[-1]
    assert recovery_run["recovery_task_id"] == tc.wake_task_id(sid, 2)             # the same wave, a new attempt — not a new wave
    h.end(recovery_run["run_id"])
    assert h.dispatch()["started"] == 1
    assert h.started[-1]["recovery_task_id"] == tc.wake_task_id(sid, 3)

    # the final wave delivers: the task is closed WITH evidence, and the chain stops
    started_before = len(h.started)
    final_run = h.started[-1]["run_id"]
    assert side_tasks.resolve(sid, decision="completed", lukket_af="jarvis", bevis="A, B, C og D er bygget, testet og committet i dag")["status"] == "ok"
    h.end(final_run)
    assert h.dispatch()["started"] == 0 and len(h.started) == started_before

    # measured outcome: zero manual "continue" messages; every wave was staged by the runtime, once, labelled as the system.
    # (The journal prunes old wake rows, so waves are counted from the actual run starts and the task's own lineage.)
    waves = [s for s in h.started if s["message"].startswith("[SYSTEM — opgavefortsættelse")]
    ids = [s["recovery_task_id"] for s in waves]
    distinct = set(ids)
    assert len(distinct) >= 3                                                       # three separate continuations were staged
    # every wave was STAGED exactly once; the only repeat is the existing recovery resuming wave 2 after the forced run limit
    assert [i for i in distinct if ids.count(i) > 1] == [tc.wake_task_id(sid, 2)]
    first_start = {}
    for s in waves:
        first_start.setdefault(s["recovery_task_id"], s)                              # the staged start of each wave
    assert all(s["session_id"] == SESSION and s["force_user_id"] == OWNER and s["origin"] == "agent-wake" for s in first_start.values())
    cont = side_tasks.get(sid)["continuation"]
    assert cont["waves"] == len(distinct) and [x["wave"] for x in cont["lineage"]] == list(range(1, cont["waves"] + 1))
    assert all(s["origin"] == "" for s in h.started if not s["message"].startswith("[SYSTEM"))     # only OUR waves carry the system origin


def test_no_double_run_agent_completion_while_the_task_already_works(h):
    """A staged continuation blocks a second one: an agent completion for the same conversation cannot start a parallel run."""
    open_task()
    start_user_run()
    h.end("visible-user-1")
    from core.services.agent_wake_intentions import stage_wake
    merged = stage_wake(task_id="agent-wait-x", session_id=SESSION, owner_user_id=OWNER, message="agent ready")
    assert merged["merged"] is True and merged["created"] is False                # collapsed into the pending one (existing rule)
    assert h.dispatch()["started"] == 1 and h.dispatch()["started"] == 0         # exactly one run for the conversation


def test_user_message_race_drops_the_staged_wake_and_nothing_starts(h):
    open_task()
    start_user_run()
    h.end("visible-user-1")
    h.mp.setattr(dispatcher, "_samtalen_gik_videre", lambda *a, **k: True)        # the owner wrote after the wake was staged
    out = h.dispatch()
    assert out["started"] == 0 and out["error"] == "samtalen-gik-videre" and not h.started


def test_restart_replay_the_staged_wake_is_durable_and_starts_once(h):
    open_task()
    start_user_run()
    h.end("visible-user-1")
    staged = [r for r in ifr._load().values() if r.get("wake_kind") == tc.WAKE_KIND]
    assert len(staged) == 1 and staged[0]["status"] == "recovering"              # a journal row, not memory: survives a process restart
    assert h.dispatch()["started"] == 1
    assert h.dispatch()["started"] == 0                                           # a replayed dispatch does not start it again
    assert len(h.started) == 1


@pytest.mark.parametrize("scenario", ["paused", "dismissed", "mandate", "cap", "no-progress", "unknown-outcome", "other-user", "forced"])
def test_no_wake_in_the_cases_the_spec_forbids(h, scenario):
    sid = open_task(max_waves=1 if scenario == "cap" else 5)
    start_user_run()
    if scenario == "paused":
        side_tasks.resolve(sid, decision="paused", reason="ejeren pausede", lukket_af="owner")
    elif scenario == "dismissed":
        side_tasks.resolve(sid, decision="dismissed", reason="ikke længere relevant", lukket_af="owner")
    elif scenario == "mandate":
        h.mp.setattr(side_tasks, "dispatch_gate", lambda task, **k: (False, "mandat ugyldigt: revoked"))
    elif scenario == "unknown-outcome":
        h.facts["unknown_mutation"] = True
    elif scenario == "other-user":
        import core.services.chat_sessions as cs
        h.mp.setattr(cs, "get_session_owner", lambda sid: "somebody-else")
    elif scenario == "cap":
        h.end("visible-user-1")
        assert h.dispatch()["started"] == 1                                        # wave 1 of 1 runs
        h.end(h.started[-1]["run_id"])
    elif scenario == "no-progress":
        h.end("visible-user-1")
        h.dispatch()
        h.facts["ok"] = 0                                                          # two quiet waves in a row
        h.end(h.started[-1]["run_id"])
        h.dispatch()
        h.end(h.started[-1]["run_id"])
    elif scenario == "forced":
        h.end("visible-user-1", exit_reason="forced-finalize-unverified")
    before = len(h.started)
    h.dispatch()
    new = h.started[before:]
    waves = [s for s in new if s["message"].startswith("[SYSTEM — opgavefortsættelse")]
    assert not waves, f"{scenario}: a continuation wave started although the spec forbids it"
    if scenario != "forced":
        assert not new, f"{scenario}: something started although the spec forbids it"
    else:
        # a FORCED exit belongs to the existing recovery path, which legitimately resumes the user's own task — not a continuation wave
        assert all(s["origin"] == "" for s in new)
    if scenario == "no-progress":
        assert side_tasks.get(sid)["status"] == "paused" and "no-progress" in side_tasks.get(sid)["continuation"]["last_reason"]


def test_the_wiring_is_in_production_code_not_just_in_helpers():
    """`consider` is called from the real segment exit, and the dispatcher calls preflight + on_wave_started for task wakes."""
    import inspect
    exit_src = inspect.getsource(afgoer_segment_udfald)
    assert "task_continuation" in exit_src and "consider(" in exit_src
    disp_src = inspect.getsource(dispatcher.recover_due_once)
    assert "task_continuation.preflight(" in disp_src and "task_continuation.on_wave_started(" in disp_src
    assert "task_continue" in disp_src


@pytest.mark.parametrize("cap", [1, 2, 3, 5])
def test_the_chain_runs_exactly_max_waves_waves_for_every_small_cap(h, cap):
    """Reviewed 8/12-2026: with `max_waves=2` wave 2 was staged already exhausted (attempt >= limit) and could never run. The real claim path
    must start exactly `cap` waves, then stop with `wave-cap` and park the task."""
    sid = open_task(max_waves=cap)
    start_user_run()
    h.end("visible-user-1")
    for expected in range(1, cap + 1):
        assert h.dispatch()["started"] == 1, f"wave {expected} of {cap} was staged but never started"
        assert h.started[-1]["recovery_task_id"] == tc.wake_task_id(sid, expected)
        row = ifr._load().get(tc.wake_task_id(sid, expected))
        assert row is None or int(row["recovery_attempt"]) <= 1                      # staged at attempt 0: dispatch (+ one reclaim), never exhausted
        h.end(h.started[-1]["run_id"])
    assert h.dispatch()["started"] == 0
    task = side_tasks.get(sid)
    assert task["continuation"]["waves"] == cap and task["continuation"]["last_reason"] == "wave-cap"
    assert task["status"] == "paused" and "wave-cap" in str(task)                      # the runtime parked it with the reason; the owner decides


def test_a_staged_task_wake_is_claimable_even_with_stale_wake_rows_in_the_journal(h):
    """The chain arithmetic used to count every wake row of the conversation; stale rows must not exhaust a new wake."""
    from core.services.agent_wake_intentions import stage_wake
    for i in range(4):
        ifr._mutate(lambda r, i=i: r.update({f"old-{i}": {"task_id": f"old-{i}", "run_id": f"old-{i}", "session_id": SESSION, "wake_kind": tc.WAKE_KIND,
                                                           "status": "completed", "kind": "visible"}}))
    open_task(max_waves=2)
    start_user_run()
    h.end("visible-user-1")
    assert h.dispatch()["started"] == 1


def test_unknown_outcome_is_read_from_the_real_events_table_for_a_wave(h):
    """No stub on the evidence reader: a mutating tool of the wave run that timed out stops the chain, by tool NAME (not only for bash)."""
    import json
    from core.runtime.db import connect
    sid = open_task()
    start_user_run()
    h.end("visible-user-1")
    assert h.dispatch()["started"] == 1
    wave = h.started[-1]["run_id"]
    h.mp.setattr(tc, "run_tool_facts", _REAL_RUN_TOOL_FACTS)                      # only the evidence reader is real here; the other stubs stay
    with connect() as conn:
        for tool, status in (("read_file", "ok"), ("edit_file", "timeout")):
            conn.execute("INSERT INTO events (kind, payload_json, created_at) VALUES ('tool.completed', ?, '2026-12-08T12:00:00+00:00')",
                         (json.dumps({"run_id": wave, "tool": tool, "status": status}),))
        conn.commit()
    res = tc.consider(run_id=wave, session_id=SESSION, exit_reason="completed", terminal_state="completed",
                      recovery_task_id=tc.wake_task_id(sid, 1))
    assert (res["action"], res["reason"]) == ("stop", "unknown-outcome")
