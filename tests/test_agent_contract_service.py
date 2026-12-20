"""F1: agent-contract-v1 service - rigtig sqlite, falsk model, baggrundsstart under kontrol."""
from __future__ import annotations

import pytest

O, S, R = "bjorn", "sess-1", "visible-p"


@pytest.fixture
def sv(isolated_runtime, monkeypatch):
    import core.runtime.db_agent_contract as c
    import core.services.agent_contract_service as svc
    from core.services import agent_runtime_spawn as M

    class H:
        k, svc_ = c, svc
        started: list = []

        def on(self):
            svc.set_capability(True, role="owner")

        def run_all(self):
            fns, self.started[:] = list(self.started), []
            for f in fns:
                f()

        def d(self, **kw):
            base = dict(owner_user_id=O, origin_session_id=S, goal="find X", parent_run_id=R)
            base.update(kw)
            return svc.dispatch_agent(**base)

        def rows(self, table):
            return c._conn().execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]

    h = H()
    h.started = []
    h.executions = []
    # The service fixture already supplies a fake model. Keep the process boundary
    # deterministic while preserving contract, lease and delivery settlement.
    monkeypatch.setattr("core.services.agent_sandbox.sandbox_usable", lambda: (True, ""))
    monkeypatch.setattr(svc, "_run_in_background", lambda fn: h.started.append(fn))

    class _F:
        def execute_with_role_or_fallback(self, **kw):
            return {"text": "klart: X i y.py", "input_tokens": 3, "output_tokens": 2,
                    "status": "completed"}

    monkeypatch.setattr(M, "agent_tools_enabled", lambda: False)
    monkeypatch.setattr(M, "_snapshot_tools", lambda agent: [])
    monkeypatch.setattr(M, "_facade", lambda: _F())

    def fake_worker(**kw):
        h.executions.append(kw["run_id"])
        return M._facade().execute_with_role_or_fallback(**kw)

    monkeypatch.setattr("core.services.agent_worker_runner.run_agent_in_worker", fake_worker)
    from core.services import agent_runtime_base as base
    monkeypatch.setattr(base, "_facade", lambda: M._facade())
    from core.services import in_flight_runs as ifr
    ifr._mutate(lambda r: r.clear())   # afskaermningen deles af hele sessionen
    yield h
    ifr._mutate(lambda r: r.clear())


# --- kapabilitet -------------------------------------------------------------------

def test_capability_starts_off_and_only_the_owner_can_turn_it_on(sv):
    svc = sv.svc_
    assert svc.capability_enabled() is False
    assert svc.capability_status()["enabled"] is False and svc.capability_status()["reason"]
    assert svc.set_capability(True, role="member") is False
    assert svc.capability_enabled() is False
    assert svc.set_capability(True, role="owner") is True
    assert svc.set_capability(False, role="member") is False       # kill switch: alle maa
    assert svc.capability_enabled() is False


def test_capability_read_failure_is_closed(sv, monkeypatch):
    import core.runtime.db_core as core

    sv.on()
    monkeypatch.setattr(core, "get_runtime_state_bool",
                        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("db")))
    assert sv.svc_.capability_enabled() is False


def test_new_work_is_refused_when_off_and_creates_nothing_while_control_ops_still_validate_scope(sv):
    svc = sv.svc_
    base = dict(owner_user_id=O, origin_session_id=S)
    new_work = [svc.dispatch_agent(goal="x", **base), svc.followup_agent(agent_id="a", goal="x", **base)]
    assert [(o["status"], o["code"]) for o in new_work] == [("error", "POLICY_DENIED")] * 2
    # styring af accepteret arbejde afvises ikke af kill switchen (spec 12.4) - her er agenten bare ukendt
    control = [svc.send_message(agent_id="a", content="x", **base), svc.interrupt_agent(agent_id="a", **base),
               svc.close_agent(agent_id="a", **base), svc.wait_agents(assignment_ids=["a"], **base)]
    assert all(o["code"] != "POLICY_DENIED" for o in control)
    assert (sv.rows("agent_registry"), sv.rows("agent_assignments"), sv.started) == (0, 0, [])


def test_dispatch_refuses_unavailable_worker_before_accepting_an_assignment(sv, monkeypatch):
    from core.services import agent_sandbox

    sv.on()
    monkeypatch.setattr(agent_sandbox, "sandbox_usable", lambda: (False, "sandbox unavailable"))
    out = sv.d()

    assert out["status"] == "error" and out["code"] == "WORKER_UNAVAILABLE"
    assert "sandbox unavailable" in out["error"]
    assert (sv.rows("agent_registry"), sv.rows("agent_assignments"), sv.started) == (0, 0, [])


def test_followup_refuses_unavailable_worker_before_accepting_new_work(sv, monkeypatch):
    from core.services import agent_sandbox

    sv.on()
    first = sv.d()
    assert first["status"] == "accepted"
    monkeypatch.setattr(agent_sandbox, "sandbox_usable", lambda: (False, "sandbox unavailable"))
    out = sv.svc_.followup_agent(owner_user_id=O, origin_session_id=S, agent_id=first["agent_id"], goal="next")

    assert out["status"] == "error" and out["code"] == "WORKER_UNAVAILABLE"
    assert (sv.rows("agent_registry"), sv.rows("agent_assignments"), len(sv.started)) == (1, 1, 1)


# --- dispatch --------------------------------------------------------------------------

def test_dispatch_returns_ids_before_the_agent_has_run_then_completes(sv):
    sv.on()
    out = sv.d()
    assert out["status"] == "accepted" and out["assignment_status"] == "queued"
    assert out["agent_id"].startswith("agent-") and out["assignment_id"].startswith("asg-")
    assert out["run_id"] and out["replayed"] is False and out["contract_version"] == "agent-contract-v1"
    assert len(sv.started) == 1                      # planlagt, ikke koert: accept != gennemfoerelse
    assert sv.k.list_pending_results(owner_user_id=O, origin_session_id=S) == []
    sv.run_all()
    a = sv.k.get_assignment(assignment_id=out["assignment_id"], owner_user_id=O)
    assert a["status"] == "completed"
    (m,) = sv.k.list_pending_results(owner_user_id=O, origin_session_id=S)
    assert m["parent_run_id"] == R and m["last_run_id"] == out["run_id"]


@pytest.mark.parametrize("kw,code", [
    ({"goal": "  "}, "INVALID_SCOPE"),
    ({"owner_user_id": ""}, "INVALID_SCOPE"),
    ({"origin_session_id": ""}, "INVALID_SCOPE"),
    ({"target": "client:laptop"}, "CLIENT_OFFLINE"),
    ({"target": "mars"}, "INVALID_SCOPE"),
])
def test_rejected_dispatch_leaves_no_agent_assignment_or_execution(sv, kw, code):
    sv.on()
    out = sv.d(**kw)
    assert (out["status"], out["code"], out["phase"]) == ("error", code, "admission")
    assert (sv.rows("agent_registry"), sv.rows("agent_assignments"), sv.rows("agent_runs"),
            sv.started) == (0, 0, 0, [])


def test_idempotent_dispatch_replays_and_conflict_is_refused(sv):
    sv.on()
    first = sv.d(idempotency_key="k1")
    again = sv.d(idempotency_key="k1")
    assert again["replayed"] is True and again["assignment_id"] == first["assignment_id"]
    assert (sv.rows("agent_registry"), sv.rows("agent_assignments"), len(sv.started)) == (1, 1, 1)
    clash = sv.d(idempotency_key="k1", goal="noget helt andet")
    assert clash["code"] == "IDEMPOTENCY_CONFLICT"
    assert (sv.rows("agent_registry"), sv.rows("agent_assignments")) == (1, 1)
    # samme noegle i en ANDEN session er en anden dispatch
    other = sv.d(idempotency_key="k1", origin_session_id="sess-2")
    assert other["replayed"] is False and sv.rows("agent_assignments") == 2


def test_a_dispatch_that_loses_the_idempotency_race_returns_the_winners_replay(sv, monkeypatch):
    """F09 (14/12-2026): to kaldere kan passere opslaget foer spawn. Taberen
    oprettede sin egen agent, men dens accept_assignment replayede vinderens
    raekke — agenten blev ubundet og kaldet returnerede en fejl i stedet for
    vinderens assignment. Nu ryddes agenten op og vinderens replay returneres."""
    sv.on()
    real = sv.k.find_assignment_by_key
    calls = {"n": 0}

    def miss_first_two(**kw):
        calls["n"] += 1
        return None if calls["n"] <= 2 else real(**kw)

    monkeypatch.setattr(sv.k, "find_assignment_by_key", miss_first_two)
    first = sv.d(idempotency_key="race")
    loser = sv.d(idempotency_key="race")
    assert first["status"] == "accepted" and first["replayed"] is False
    assert loser["status"] == "accepted" and loser["replayed"] is True
    assert loser["assignment_id"] == first["assignment_id"]
    assert loser["agent_id"] == first["agent_id"]
    assert (sv.rows("agent_registry"), sv.rows("agent_assignments"), sv.rows("agent_runs")) == (1, 1, 1)
    assert len(sv.started) == 1
    assert sv.k._conn().execute(
        "SELECT COUNT(*) FROM agent_artifacts WHERE name='assignment.json'").fetchone()[0] == 1


def test_parent_worker_cap_queues_the_seventh_child_and_queue_has_its_own_limit(sv):
    sv.on()
    for i in range(6):
        assert sv.d(goal=f"opgave {i}")["status"] == "accepted"
    out = sv.d(goal="den syvende")
    assert out["status"] == "accepted" and out["assignment_status"] == "queued"
    assert len(sv.started) == 6
    for i in range(7, 14):
        assert sv.d(goal=f"queued {i}")["status"] == "accepted"
    full = sv.d(goal="parent queue full")
    assert (full["status"], full["code"]) == ("error", "CAPACITY")
    assert sv.rows("agent_assignments") == 14


# --- followup / message -----------------------------------------------------------------

def test_followup_gives_the_same_agent_a_new_assignment_and_run(sv):
    sv.on()
    first = sv.d()
    sv.run_all()
    fu = sv.svc_.followup_agent(owner_user_id=O, origin_session_id=S, agent_id=first["agent_id"],
                                goal="nu y", parent_run_id=R)
    assert fu["status"] == "accepted" and fu["agent_id"] == first["agent_id"]
    assert fu["assignment_id"] != first["assignment_id"] and fu["run_id"] != first["run_id"]
    sv.run_all()
    assert sv.k.get_assignment(assignment_id=fu["assignment_id"], owner_user_id=O)["status"] == "completed"
    assert sv.rows("agent_registry") == 1 and len(sv.k.list_pending_results(
        owner_user_id=O, origin_session_id=S)) == 2


def test_followup_while_busy_other_owner_and_closed_agent_are_refused(sv):
    sv.on()
    first = sv.d()
    svc = sv.svc_
    busy = svc.followup_agent(owner_user_id=O, origin_session_id=S, agent_id=first["agent_id"], goal="x")
    assert busy["code"] == "CAPACITY"
    foreign = svc.followup_agent(owner_user_id="anden", origin_session_id=S,
                                 agent_id=first["agent_id"], goal="x")
    assert foreign["code"] == "INVALID_SCOPE"
    sv.run_all()
    svc.close_agent(owner_user_id=O, origin_session_id=S, agent_id=first["agent_id"])
    closed = svc.followup_agent(owner_user_id=O, origin_session_id=S, agent_id=first["agent_id"], goal="x")
    assert closed["code"] == "POLICY_DENIED"
    assert sv.rows("agent_assignments") == 1


def test_followup_provisionerer_worktree_til_det_nye_assignment(sv, monkeypatch):
    """Et followup faar et NYT assignment-id — og worktree'et haenger paa assignment-id'et.

    Maalt 12/11-2026: to followups dode 5 ms efter start med «Task-worktree mangler
    eller er ikke aktivt», mens den foerste koersel fuldfoerte. Dispatch-stien
    provisionerer ved accept; followup gjorde ikke. Uden denne test kan den gren
    forsvinde igen uden at nogen opdager det, fordi fejlen foerst vises paa ANDEN
    koersel — ikke i den vej de fleste tests gaar.
    """
    from core.services import agent_worktrees as aw

    sv.on()
    first = sv.d()
    sv.run_all()

    agent = dict(sv.svc_._owned_agent(first["agent_id"], O) or {})
    agent["tool_policy"] = "worktree-write"
    monkeypatch.setattr(sv.svc_, "_owned_agent", lambda aid, owner: agent)
    monkeypatch.setattr(aw, "repo_path_for_agent", lambda **kw: "/media/projects/jarvis-v2")
    monkeypatch.setattr(aw, "base_for_agent", lambda **kw: "a" * 40)
    kaldt: list = []
    monkeypatch.setattr(aw, "provision", lambda **kw: kaldt.append(kw))

    fu = sv.svc_.followup_agent(owner_user_id=O, origin_session_id=S,
                                agent_id=first["agent_id"], goal="naeste")
    assert fu.get("assignment_id"), fu
    assert len(kaldt) == 1, kaldt
    assert kaldt[0]["assignment_id"] == fu["assignment_id"]
    assert kaldt[0]["repo_path"] == "/media/projects/jarvis-v2"
    assert kaldt[0]["base_ref"] == "a" * 40          # den aftalte SHA, ikke en ny resolve af HEAD


def test_followup_uden_arvet_repo_afvises_tydeligt(sv, monkeypatch):
    """Mangler arven, skal followup sige det — ikke lade koerslen do i model-fasen."""
    from core.services import agent_worktrees as aw

    sv.on()
    first = sv.d()
    sv.run_all()

    agent = dict(sv.svc_._owned_agent(first["agent_id"], O) or {})
    agent["tool_policy"] = "worktree-write"
    monkeypatch.setattr(sv.svc_, "_owned_agent", lambda aid, owner: agent)
    monkeypatch.setattr(aw, "repo_path_for_agent", lambda **kw: "")
    kaldt: list = []
    monkeypatch.setattr(aw, "provision", lambda **kw: kaldt.append(kw))

    out = sv.svc_.followup_agent(owner_user_id=O, origin_session_id=S,
                                 agent_id=first["agent_id"], goal="naeste")
    assert out.get("code") == "INVALID_SCOPE", out
    assert "worktree" in str(out.get("error", "")).lower(), out
    assert kaldt == []
    # Intet halvt barn: kun den foerste koersels resultat maa vente.
    assert len(sv.k.list_pending_results(owner_user_id=O, origin_session_id=S)) == 1


def test_message_to_busy_agent_is_stored_with_honest_delivery(sv):
    sv.on()
    first = sv.d()
    out = sv.svc_.send_message(owner_user_id=O, origin_session_id=S, agent_id=first["agent_id"],
                               content="husk edge-casen")
    assert out["status"] == "accepted" and out["delivery"] == "accepted"
    assert out["message_id"] and out["assignment_id"] == first["assignment_id"]
    assert sv.rows("agent_assignments") == 1
    row = sv.k._conn().execute("SELECT * FROM agent_messages WHERE message_id=?",
                               (out["message_id"],)).fetchone()
    assert (row["direction"], row["kind"]) == ("jarvis->agent", "parent-message")
    assert "husk edge-casen" in row["content"]


def test_message_to_idle_agent_triggers_a_new_assignment(sv):
    sv.on()
    first = sv.d()
    sv.run_all()
    out = sv.svc_.send_message(owner_user_id=O, origin_session_id=S, agent_id=first["agent_id"],
                               content="en ting mere")
    assert out["status"] == "accepted" and out["triggered_assignment"] is True
    assert out["assignment_id"] != first["assignment_id"] and sv.rows("agent_assignments") == 2


def test_message_to_foreign_or_unknown_agent_is_refused(sv):
    sv.on()
    first = sv.d()
    for owner, aid in (("anden", first["agent_id"]), (O, "findes-ikke")):
        out = sv.svc_.send_message(owner_user_id=owner, origin_session_id=S, agent_id=aid, content="x")
        assert (out["status"], out["code"]) == ("error", "INVALID_SCOPE")


# --- interrupt / close ------------------------------------------------------------------

def test_interrupt_requests_a_stop_and_settles_the_assignment_as_cancelled(sv):
    sv.on()
    first = sv.d()
    out = sv.svc_.interrupt_agent(owner_user_id=O, origin_session_id=S, agent_id=first["agent_id"])
    assert out["status"] == "stop_requested" and out["assignment_id"] == first["assignment_id"]
    a = sv.k.get_assignment(assignment_id=first["assignment_id"], owner_user_id=O)
    assert a["status"] == "cancelled"
    (m,) = sv.k.list_pending_results(owner_user_id=O, origin_session_id=S)
    assert '"CANCELLED"' in m["payload_json"]
    again = sv.svc_.interrupt_agent(owner_user_id=O, origin_session_id=S, agent_id=first["agent_id"])
    assert again["status"] == "noop"
    foreign = sv.svc_.interrupt_agent(owner_user_id="anden", origin_session_id=S, agent_id=first["agent_id"])
    assert foreign["code"] == "INVALID_SCOPE"


def test_close_is_graceful_busy_agent_stays_closing_until_it_finishes(sv):
    sv.on()
    first = sv.d()
    out = sv.svc_.close_agent(owner_user_id=O, origin_session_id=S, agent_id=first["agent_id"])
    assert out["lifecycle_status"] == "closing"
    assert sv.k.get_assignment(assignment_id=first["assignment_id"], owner_user_id=O)["status"] == "active"
    sv.run_all()
    assert sv.svc_.settle_closing(first["agent_id"], O) == "closed"
    idle = sv.d(goal="anden")
    sv.run_all()
    assert sv.svc_.close_agent(owner_user_id=O, origin_session_id=S,
                               agent_id=idle["agent_id"])["lifecycle_status"] == "closed"


def test_close_acknowledges_a_terminal_failure_so_it_leaves_the_panel(sv):
    """En lukket fejl maa ikke blive staaende i opmaerksomhedslisten.

    MAALT 12/11-2026: fire fejlede agenter stod `failed|closed` og blev ved med at staa i
    Miljoe-feltet. `attention` regnes som «terminal OG ikke kvitteret», og lukningen satte kun
    `lifecycle_status` — som projektionen sender med til skaermen men aldrig filtrerer paa.
    """
    from core.services import agent_contract_projection as proj

    sv.on()
    first = sv.d()
    # Udfaldet fastlaegges gennem husets egen vej: testen maaler LUKNINGEN, ikke hvordan
    # fejlen opstod, og et asynkront run ville skrive sin egen status bagefter.
    sv.k.commit_terminal_outcome(assignment_id=first["assignment_id"], status="failed",
                                 summary="agenten kunne skrive men skrev intet",
                                 error_code="AGENT_NO_WRITE", error_phase="delivery")
    assert sv.k.get_assignment(assignment_id=first["assignment_id"],
                               owner_user_id=O)["status"] == "failed"
    foer = [r for r in proj.overview(O)["agents"] if r["agent_id"] == first["agent_id"]]
    assert foer and foer[0]["attention"] is True          # fejlen kraever opmaerksomhed

    out = sv.svc_.close_agent(owner_user_id=O, origin_session_id=S, agent_id=first["agent_id"])

    assert out["lifecycle_status"] == "closed"
    efter = [r for r in proj.overview(O)["agents"] if r["agent_id"] == first["agent_id"]]
    assert efter == []                                     # panelet viser den ikke laengere
    assert out["acknowledged"] == [first["assignment_id"]]


def test_close_of_a_busy_agent_acknowledges_nothing(sv):
    """Kun TERMINALE assignments kvitteres. Ellers kunne en lukning skjule et run der korer."""
    sv.on()
    first = sv.d()
    out = sv.svc_.close_agent(owner_user_id=O, origin_session_id=S, agent_id=first["agent_id"])
    assert out["lifecycle_status"] == "closing"
    assert out["acknowledged"] == []


# --- list / wait ------------------------------------------------------------------------

def test_list_agents_shows_only_the_owners_with_unprocessed_counts(sv):
    sv.on()
    a = sv.d()
    sv.d(goal="b", origin_session_id="sess-2")
    sv.run_all()
    mine = sv.svc_.list_agents(owner_user_id=O)
    assert mine["count"] == 2 and {r["assignment_status"] for r in mine["agents"]} == {"completed"}
    assert all(r["unprocessed"] == 1 for r in mine["agents"])
    one = sv.svc_.list_agents(owner_user_id=O, origin_session_id=S)
    assert [r["agent_id"] for r in one["agents"]] == [a["agent_id"]]
    assert sv.svc_.list_agents(owner_user_id="anden")["count"] == 0
    assert sv.svc_.list_agents(owner_user_id="")["code"] == "INVALID_SCOPE"


def test_wait_reports_state_registers_a_wake_contract_and_refuses_foreign_ids(sv):
    sv.on()
    a, b = sv.d(goal="a"), sv.d(goal="b")
    ids = [a["assignment_id"], b["assignment_id"]]
    svc = sv.svc_
    pending = svc.wait_agents(owner_user_id=O, origin_session_id=S, assignment_ids=ids)
    assert pending["satisfied"] is False and not any(v["terminal"] for v in pending["assignments"])
    reg = svc.wait_agents(owner_user_id=O, origin_session_id=S, assignment_ids=ids,
                          wake_if_run_ends=True, parent_run_id=R)
    assert reg["wait_contract"]["status"] == "registered"
    sv.run_all()
    done = svc.wait_agents(owner_user_id=O, origin_session_id=S, assignment_ids=ids)
    assert done["satisfied"] is True
    first = svc.wait_agents(owner_user_id=O, origin_session_id=S, assignment_ids=ids,
                            condition="first_terminal")
    assert first["satisfied"] is True
    foreign = svc.wait_agents(owner_user_id="anden", origin_session_id=S, assignment_ids=ids)
    assert foreign["code"] == "INVALID_SCOPE"
    bad = svc.wait_agents(owner_user_id=O, origin_session_id=S, assignment_ids=ids, condition="nej")
    assert bad["code"] == "INVALID_SCOPE"


def test_wait_with_timeout_returns_unsatisfied_when_nothing_finishes(sv, monkeypatch):
    sv.on()
    a = sv.d()
    monkeypatch.setattr(sv.svc_, "_POLL_SECONDS", 0.01)
    out = sv.svc_.wait_agents(owner_user_id=O, origin_session_id=S,
                              assignment_ids=[a["assignment_id"]], timeout_seconds=0.05)
    assert out["satisfied"] is False and "wait_contract" not in out


def test_wait_can_return_the_full_output_through_the_owner_checked_artifact(sv, monkeypatch):
    sv.on()
    long = "x" * 30000

    class _F:
        def execute_with_role_or_fallback(self, **kw):
            return {"text": long, "input_tokens": 1, "output_tokens": 1, "status": "completed"}

    from core.services import agent_runtime_spawn as M
    monkeypatch.setattr(M, "_facade", lambda: _F())
    a = sv.d()
    sv.run_all()
    ids = [a["assignment_id"]]
    svc = sv.svc_
    plain = svc.wait_agents(owner_user_id=O, origin_session_id=S, assignment_ids=ids)
    assert "output" not in plain["assignments"][0]
    full = svc.wait_agents(owner_user_id=O, origin_session_id=S, assignment_ids=ids, include_output=True)
    o = full["assignments"][0]["output"]
    assert (o["status"], len(o["content"]), o["truncated"], o["size"]) == ("ok", 20000, True, 30000)
    assert full["assignments"][0]["result_ref"].endswith("/result.json")
    page2 = svc.wait_agents(owner_user_id=O, origin_session_id=S, assignment_ids=ids,
                            include_output=True, output_offset=20000)
    assert len(page2["assignments"][0]["output"]["content"]) == 10000
    assert page2["assignments"][0]["output"]["truncated"] is False


def test_output_is_reported_precisely_when_the_artifact_is_gone(sv):
    import os

    sv.on()
    a = sv.d()
    sv.run_all()
    rec = sv.k._conn().execute("SELECT path FROM agent_artifacts WHERE name='final.txt'").fetchone()
    os.unlink(rec["path"])
    out = sv.svc_.wait_agents(owner_user_id=O, origin_session_id=S,
                              assignment_ids=[a["assignment_id"]], include_output=True)
    assert out["assignments"][0]["output"]["status"] == "MISSING"


def test_output_of_a_running_assignment_is_not_attached(sv):
    sv.on()
    a = sv.d()
    out = sv.svc_.wait_agents(owner_user_id=O, origin_session_id=S,
                              assignment_ids=[a["assignment_id"]], include_output=True)
    assert "output" not in out["assignments"][0]


def test_the_kill_switch_blocks_new_work_but_never_the_control_of_accepted_work(sv):
    sv.on()
    out = sv.d()                                                      # accepteret, endnu ikke koert (aktivt arbejde)
    sv.svc_.set_capability(False, role="owner")
    for name, call in (
        ("dispatch", lambda: sv.d()),
        ("followup", lambda: sv.svc_.followup_agent(owner_user_id=O, origin_session_id=S, agent_id=out["agent_id"], goal="mere")),
        ("integration", lambda: sv.svc_.request_integration(owner_user_id=O, origin_session_id=S,
                                                           assignment_id=out["assignment_id"])),
    ):
        res = call()
        assert (res["status"], res["code"]) == ("error", "POLICY_DENIED"), name
    assert sv.svc_.wait_agents(owner_user_id=O, origin_session_id=S, assignment_ids=[out["assignment_id"]])["status"] != "error"
    msg = sv.svc_.send_message(owner_user_id=O, origin_session_id=S, agent_id=out["agent_id"], content="hej")
    assert msg.get("code") != "POLICY_DENIED" and msg["status"] != "error", msg
    assert sv.svc_.interrupt_agent(owner_user_id=O, origin_session_id=S, agent_id=out["agent_id"])["status"] == "stop_requested"
    assert sv.svc_.close_agent(owner_user_id=O, origin_session_id=S, agent_id=out["agent_id"])["status"] == "accepted"
    ctl_missing = sv.svc_.interrupt_agent(owner_user_id=O, origin_session_id="", agent_id=out["agent_id"])
    assert ctl_missing["code"] == "INVALID_SCOPE"                       # styring kraever stadig ejer og session


# --- vaekning naar barnet er faerdigt (17/10-2026) ----------------------------------

def test_en_dispatch_registrerer_en_ventekontrakt(sv):
    """En dispatch skal VAEKKE foraelderen — den registrerede ingen kontrakt.

    Maalt 17/10-2026: `commit_terminal_outcome` fyrer udelukkende kontrakter der
    allerede findes. `dispatch_agent` oprettede ingen, saa et terminalt udfald
    blev tavst i `agent_result_outbox` indtil nogen tilfaeldigt kaldte `inbox` —
    en idle foraelder blev aldrig vakt.
    """
    import json

    sv.on()
    out = sv.d(goal="find X")
    assert out["status"] == "accepted"
    rows = sv.k._conn().execute(
        "SELECT * FROM agent_wait_contracts WHERE origin_session_id=? AND parent_run_id=?",
        (S, R)).fetchall()
    assert len(rows) == 1, [dict(r) for r in rows]
    assert json.loads(rows[0]["assignment_ids_json"]) == [out["assignment_id"]]
    assert rows[0]["status"] == "registered"


def test_det_terminale_udfald_fyrer_kontrakten_og_skriver_vaekningen(sv):
    """Kontrakten alene er ikke nok: udfaldet skal ogsaa FYRE den og skrive vaekningen."""
    sv.on()
    out = sv.d(goal="find X")
    sv.k.commit_terminal_outcome(assignment_id=out["assignment_id"], status="completed",
                                 summary="klart: X i y.py")
    row = sv.k._conn().execute(
        "SELECT * FROM agent_wait_contracts WHERE origin_session_id=?", (S,)).fetchone()
    assert row["status"] == "fired"
    assert row["wake_task_id"], "vaekningen blev ikke skrevet — foraelderen ville aldrig vaagne"


def test_workflow_cancel_stops_new_steps_and_reconciles_started_child(sv):
    sv.on()
    from core.services import in_flight_runs as ifr
    from core.services.visible_run_segment_settlement import settle_user_stop

    ifr.mark_started(run_id=R, session_id=S, user_message="workflow")
    out = sv.d(goal="first step", idempotency_key="step-1")
    stopped = settle_user_stop(run_id=R, session_id=S)
    assert stopped.decision.state.value == "cancelled"
    assert stopped.record["status"] == "cancelled"
    assert stopped.dispatch_due is False
    from core.runtime.db_agent_wait import run_is_stopped
    assert run_is_stopped(out["run_id"]), "child runs inherit cancellation from the parent"
    nested = sv.d(goal="grandchild", parent_run_id=out["run_id"], parent_agent_id=out["agent_id"])
    assert (nested["status"], nested["code"]) == ("error", "POLICY_DENIED")
    # The already accepted child is stopped by the cancel; a late completion cannot overwrite
    # the terminal status or wake the parent.
    sv.k.commit_terminal_outcome(assignment_id=out["assignment_id"], status="completed")
    row = sv.k._conn().execute(
        "SELECT * FROM agent_wait_contracts WHERE origin_session_id=?", (S,)).fetchone()
    assert row["status"] == "stopped"
    assert row["wake_task_id"] == ""
    assert sv.k.get_assignment(assignment_id=out["assignment_id"], owner_user_id=O)["status"] == "cancelled"
    assert sv.d(goal="second step", idempotency_key="step-2")["status"] == "error"
    assert sv.svc_.followup_agent(owner_user_id=O, origin_session_id=S,
        agent_id=out["agent_id"], goal="second step", parent_run_id=R)["status"] == "error"
    assert sv.rows("agent_assignments") == 1
    assert sv.rows("agent_runs") == 1


def test_workflow_cancel_before_worker_start_skips_the_child(sv):
    from core.runtime.db_agent_wait import block_wakes_for_run

    sv.on()
    children = [sv.d(goal=f"step {i}", idempotency_key=f"queued-step-{i}") for i in range(7)]
    assert all(child["status"] == "accepted" for child in children)
    assert len(sv.started) == 6
    assert children[-1]["assignment_status"] == "queued"
    block_wakes_for_run(run_id=R)
    sv.run_all()
    assert sv.executions == []
    assert sv.started == []
    for child in children:
        assignment = sv.k.get_assignment(assignment_id=child["assignment_id"], owner_user_id=O)
        assert assignment["status"] == "cancelled"


def test_workflow_cancel_between_admission_and_assignment_commit(sv, monkeypatch):
    from core.runtime.db_agent_wait import block_wakes_for_run
    from core.services import agent_runtime_spawn

    sv.on()
    spawn = agent_runtime_spawn.spawn_agent_task

    def stop_then_spawn(**kw):
        block_wakes_for_run(run_id=R)
        return spawn(**kw)

    monkeypatch.setattr(agent_runtime_spawn, "spawn_agent_task", stop_then_spawn)
    out = sv.d(goal="cancelled before admission commit", idempotency_key="racing-step")
    assert (out["status"], out["code"]) == ("error", "POLICY_DENIED")
    assert sv.rows("agent_assignments") == 0
    assert sv.rows("agent_runs") == 0
    assert sv.rows("agent_registry") == 0
    assert sv.started == []


def test_workflow_resume_replays_completed_child_without_repeating_dispatch(sv, monkeypatch):
    from core.services import agentic_checkpoints as checkpoints
    from core.services import agent_budget, agent_task_facade
    from importlib import reload

    sv.on()
    agent_budget.authorize_run_budget(R, allocated_tokens=100000, authorized_by="runtime:test")
    monkeypatch.setattr(agent_task_facade, "_session_scope", lambda *_: ("container", ""))

    def step(goal):
        return agent_task_facade.execute(owner_user_id=O, origin_session_id=S,
            parent_run_id=R, parent_agent_id="jarvis", description=goal, prompt=goal,
            subagent_type="researcher", model="", run_in_background=True)

    first = step("first step")
    assert first["status"] == "accepted", first
    sv.run_all()
    assert sv.executions == [first["run_id"]]
    checkpoints.save_checkpoint(run_id=R, session_id=S, user_message="workflow",
        provider="mock", model="mock", round_index=1, phase="round-complete",
        exchanges=[], partial_text=first["assignment_id"])
    checkpoint = reload(checkpoints).latest_for_session(S)
    assert checkpoint is not None
    assert first["assignment_id"] in str(checkpoint)
    replay = step("first step")
    assert replay["replayed"] is True
    assert replay["assignment_id"] == first["assignment_id"]
    assert replay["assignment_status"] == "completed"
    assert sv.started == []
    assert sv.executions == [first["run_id"]]
    assert sv.rows("agent_assignments") == 1
    assert sv.rows("agent_runs") == 1
    second = step("second step")
    assert second["status"] == "accepted"
    assert sv.rows("agent_assignments") == 2


def test_dispatch_exposes_and_persists_adjusted_budget_and_actual_route(sv, monkeypatch):
    from core.services import agent_model_policy as policy
    from core.runtime import db_agent_route

    sv.on()
    route = policy.decide_route(owner_user_id=O, role="critic", budget_tokens=16000)
    substitution = {"requested": "unknown/model", "actual": f"{route['provider']}/{route['model']}", "reason": "ukendt_model"}
    monkeypatch.setattr(policy, "decide_route", lambda **kw: {**route, "substitution": substitution})
    args = dict(role="critic", model="unknown/model", budget_tokens=16000,
                requested_budget_tokens=60000, idempotency_key="budget-visible")
    out = sv.d(**args)
    assert out["status"] == "accepted"
    budget = out["route"]["budget"]
    assert budget == {"requested_tokens": 60000, "effective_tokens": 16000,
                      "adjusted": True, "reason": "runtime_policy_limit"}
    assert out["route"]["substitution"] == substitution
    decision = db_agent_route.attempts_for_assignment(out["assignment_id"])[0]["decision"]
    assert decision["budget"] == budget
    assert out["route"]["budget_enforcement"]["hard_token_cap"] is False
    assert decision["budget_enforcement"] == out["route"]["budget_enforcement"]
    assert sv.d(**args)["route"] == out["route"]
    assert len(sv.started) == 1
    assert sv.d(**{**args, "requested_budget_tokens": 50000})["code"] == "IDEMPOTENCY_CONFLICT"


def test_direct_orchestrator_budget_is_not_clamped_to_task_role_default(sv):
    import json
    sv.on()
    out = sv.d(role="critic", budget_tokens=60000, idempotency_key="orchestrator-budget")
    assert out["status"] == "accepted"
    assert out["route"]["budget"]["effective_tokens"] == 60000
    row = sv.k._conn().execute("SELECT budget_json FROM agent_assignments WHERE assignment_id=?",
                              (out["assignment_id"],)).fetchone()
    assert json.loads(row["budget_json"])["tokens"] == 60000
    assert len(sv.started) == 1


# --- rows 69/70: restart resume with a new run-id, cancel of active descendants -----------

def _crash_midrun(sv, out, *, open_write):
    """Simulate a process that died mid-run: run active, lease held and (optionally) a write call open."""
    from datetime import UTC, datetime
    from core.runtime import db_agent_lease as lease
    from core.runtime.db_agent_runtime import create_agent_tool_call

    cn = sv.k._conn()
    cn.execute("UPDATE agent_runs SET status='running', started_at='t' WHERE run_id=?", (out["run_id"],))
    cn.execute("UPDATE agent_assignments SET status='active' WHERE assignment_id=?", (out["assignment_id"],))
    cn.commit()
    lease.acquire(assignment_id=out["assignment_id"], holder="dead-worker",
                  now=datetime(2026, 10, 7, tzinfo=UTC))
    if open_write:
        create_agent_tool_call(tool_call_id="tc-w", run_id=out["run_id"], agent_id=out["agent_id"],
                               tool_name="write_file", status="running", started_at="t", finished_at="")
    sv.started.clear()


def test_restart_after_started_effect_does_not_repeat_it_under_a_new_run(sv):
    sv.on()
    out = sv.d(goal="write the file", idempotency_key="wf-1")
    _crash_midrun(sv, out, open_write=True)
    resumed = sv.svc_.resume_after_restart()
    assert [r["action"] for r in resumed] == ["outcome_unknown"]
    sv.run_all()
    assert sv.executions == [] and sv.started == []
    assert sv.rows("agent_runs") == 1, "no new run-id may be created for an unreconciled effect"
    assert sv.k.get_assignment(assignment_id=out["assignment_id"], owner_user_id=O)["status"] == "waiting"
    # a second restart sweep is idempotent too
    assert sv.svc_.resume_after_restart() == []
    sv.run_all()
    assert sv.executions == [] and sv.rows("agent_runs") == 1


def test_restart_without_started_effect_retries_once_with_a_new_run_id(sv):
    sv.on()
    out = sv.d(goal="read only", idempotency_key="wf-2")
    _crash_midrun(sv, out, open_write=False)
    resumed = sv.svc_.resume_after_restart()
    assert [r["action"] for r in resumed] == ["retry"]
    sv.run_all()
    assert len(sv.executions) == 1 and sv.executions[0] != out["run_id"]
    assert sv.rows("agent_runs") == 2
    assert sv.k.get_assignment(assignment_id=out["assignment_id"], owner_user_id=O)["status"] == "completed"
    # the checkpointed step is now done: another restart and a replayed dispatch repeat nothing
    assert sv.svc_.resume_after_restart() == []
    sv.run_all()
    assert len(sv.executions) == 1
    replay = sv.d(goal="read only", idempotency_key="wf-2")
    assert replay["replayed"] is True and replay["assignment_id"] == out["assignment_id"]
    assert sv.rows("agent_runs") == 2 and sv.rows("agent_assignments") == 1


def test_restart_does_not_rerun_a_completed_step(sv):
    sv.on()
    out = sv.d(goal="done step", idempotency_key="wf-3")
    sv.run_all()
    assert sv.executions == [out["run_id"]]
    assert sv.svc_.resume_after_restart() == []
    sv.run_all()
    assert sv.executions == [out["run_id"]] and sv.rows("agent_runs") == 1


def test_cancel_stops_active_and_nested_descendants_and_is_idempotent(sv):
    from core.services import in_flight_runs as ifr
    from core.services.visible_run_segment_settlement import settle_user_stop
    from core.runtime.db_agent_wait import agent_parent_stopped

    sv.on()
    ifr.mark_started(run_id=R, session_id=S, user_message="workflow")
    child = sv.d(goal="active child", idempotency_key="c-1")
    # child is mid-run (started) and has itself admitted a grandchild before the cancel
    cn = sv.k._conn()
    cn.execute("UPDATE agent_runs SET status='running', started_at='t' WHERE run_id=?", (child["run_id"],))
    cn.execute("UPDATE agent_assignments SET status='active' WHERE assignment_id=?", (child["assignment_id"],))
    cn.commit()
    grand = sv.d(goal="grandchild", parent_run_id=child["run_id"], parent_agent_id=child["agent_id"],
                 idempotency_key="g-1")
    assert grand["status"] == "accepted", grand
    assert agent_parent_stopped(child["agent_id"]) is False
    settle_user_stop(run_id=R, session_id=S)
    for out in (child, grand):
        assert sv.k.get_assignment(assignment_id=out["assignment_id"], owner_user_id=O)["status"] == "cancelled"
    # worker routes poll these: registry status and the lineage marker
    from core.runtime.db_agent_runtime import get_agent_registry_entry
    from core.services.agent_worker_runner import _agent_cancelled
    from core.services.agent_cli_backend import _cancelled
    for out in (child, grand):
        assert get_agent_registry_entry(out["agent_id"])["status"] == "cancelled"
        assert _agent_cancelled(out["agent_id"]) and _cancelled(out["agent_id"])
    # idempotent, and nothing is started afterwards
    assert sv.svc_.cancel_active_descendants(R) == []
    sv.run_all()
    assert sv.executions == []


def test_worker_routes_stop_a_running_descendant_through_the_lineage_marker(sv):
    """Even if the registry status was never flipped, the poll in both worker routes sees the cancel."""
    from core.runtime.db_agent_wait import block_wakes_for_run
    from core.services.agent_worker_runner import _agent_cancelled
    from core.services.agent_cli_backend import _cancelled

    sv.on()
    child = sv.d(goal="running", idempotency_key="r-1")
    assert not _agent_cancelled(child["agent_id"]) and not _cancelled(child["agent_id"])
    block_wakes_for_run(run_id=R)          # marker only, no cascade
    assert _agent_cancelled(child["agent_id"]) and _cancelled(child["agent_id"])
