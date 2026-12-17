"""F2: de modelvendte agent-vaerktoejer - udvalg, fast flade, ejer fra kontekst, routing."""
from __future__ import annotations

import pytest

#: De kontrakt-KUN vaerktoejer der SKJULES naar motoren er slukket (kildens `_NEW_ONLY`).
#:
#: Rettet 16/10-2026: `decide_agent_approval` manglede her. Den har — som de otte andre —
#: ingen egen definition uden for kontrakten, men stod alligevel synlig naar motoren var
#: slukket. Reglen udledes nu i `test_contract_only_tools_are_the_hidden_set`.
NEW = ("Task", "followup_agent", "wait_agents", "interrupt_agent", "close_agent", "integrate_agent_work",
       "review_agent_work", "decide_agent_approval")
#: ALLE definitioner i `AGENT_CONTRACT_TOOL_DEFINITIONS` (otte). Sammenfalder i dag med `NEW`,
#: men maaler noget andet: hvilke definitioner der FINDES, ikke hvilke der SKJULES.
DEFS = NEW
#: Den FASTGJORTE flade naar motoren er taendt (kildens `CONTRACT_TOOL_NAMES`, ti).
PINNED = ("Task", "send_message_to_agent", "followup_agent", "list_agents",
          "wait_agents", "interrupt_agent", "close_agent", "integrate_agent_work",
          "review_agent_work", "decide_agent_approval")


@pytest.fixture
def tl(isolated_runtime, monkeypatch):
    import core.services.agent_contract_service as svc
    from core.identity import workspace_context as w
    from core.services import agent_runtime_spawn as M
    from core.services import in_flight_runs as ifr
    from core.tools import agent_contract_tools as t

    class H:
        t_, svc_ = t, svc
        started: list = []

        def on(self):
            svc.set_capability(True, role="owner")

        def as_user(self, uid="bjorn"):
            self._tok = w.set_context(workspace_name="bjorn", user_id=uid)

        def args(self, **kw):
            return {"_runtime_session_id": "sess-1", "_runtime_turn_id": "visible-p", **kw}

    h = H()
    h.started = []
    monkeypatch.setattr(svc, "_run_in_background", lambda fn: h.started.append(fn))

    class _F:
        def execute_with_role_or_fallback(self, **kw):
            return {"text": "klart", "input_tokens": 1, "output_tokens": 1, "status": "completed"}

    monkeypatch.setattr(M, "agent_tools_enabled", lambda: False)
    monkeypatch.setattr(M, "_facade", lambda: _F())
    ifr._mutate(lambda r: r.clear())
    h.as_user()
    yield h
    ifr._mutate(lambda r: r.clear())
    w.reset_context(h._tok)


def _visible(role="owner", scope=""):
    from core.tools.simple_tools import get_tool_definitions
    return {d["function"]["name"] for d in get_tool_definitions(role=role, scope=scope)}


# --- definitioner og synlighed ------------------------------------------------------

def test_definitions_are_wellformed_and_required_fields_exist():
    from core.tools.agent_contract_tools import AGENT_CONTRACT_TOOL_DEFINITIONS as defs

    assert tuple(d["function"]["name"] for d in defs) == DEFS
    for d in defs:
        p = d["function"]["parameters"]
        assert d["type"] == "function" and d["function"]["description"]
        assert set(p["required"]) <= set(p["properties"])
    by = {d["function"]["name"]: d["function"]["parameters"] for d in defs}
    # Task er den ENESTE modelvendte dispatch-flade. `subagent_type` er bevidst
    # VALGFRI (10/11-2026): som paakraevet felt var den en port — hvert dispatch
    # skulle vaelge en rolle foer det kunne maale opgaven. Udeladt type giver
    # laeseret, aldrig skriveret; skrivning kraever stadig et bevidst valg.
    assert by["Task"]["required"] == ["description", "prompt"]
    assert "subagent_type" in by["Task"]["properties"]
    # Skemaets flade er NAVNGIVET, ikke talt: en tilfoejelse skal vaere et bevidst valg,
    # ikke en aendring der blot faar et tal til at stemme. `team` kom til 10/11-2026
    # (Leverance 4) — den er den eneste vej til mere end én agent ad gangen, og dens
    # medlemmer kan ikke skrive (spaerringen ligger i derive_team(), ikke i skemaet).
    # `side_task_id` kom til 27/11-2026: den baerer KOBLINGEN, ikke en autoritet —
    # den siger hvilken aaben post arbejdet gaelder, saa opgaven kan findes igen
    # naar agenten er faerdig. Den kan ikke aabne eller lukke noget.
    assert set(by["Task"]["properties"]) == {
        "description", "prompt", "subagent_type", "model", "run_in_background",
        "budget_tokens", "team", "side_task_id"}
    # Alle autoritetsbaerende valg udledes af runtimen.
    # `budget_tokens` er ikke laengere paa listen: den er nu en legitim, VALGFRI
    # parameter der kun kan SAENKE den maalte default (10/11-2026). De oevrige
    # autoritetsfelter udledes stadig af runtimen og maa ikke kunne skrives.
    for fjernet in ("target", "tool_policy", "writes", "max_turns",
                    "workspace", "idempotency_key", "expected_result", "role", "goal",
                    "context_mode", "accept_fork_switch", "reasoning_effort"):
        assert fjernet not in by["Task"]["properties"], f"{fjernet} er tilbage paa fladen"
    assert by["wait_agents"]["properties"]["condition"]["enum"] == ["first_terminal", "all_terminal"]


def test_new_tools_are_hidden_while_the_engine_is_off_and_shown_when_on(tl):
    assert not set(NEW) & _visible()
    assert {"send_message_to_agent", "list_agents"} <= _visible()      # de gamle forsvinder aldrig
    tl.on()
    assert set(NEW) <= _visible()
    assert "Task" in _visible(scope="code")
    # Chat Mode B+ (4/12-2026): arbejdsdispatch hoerer til code mode. `Task` er
    # derfor bevidst FRAVAERENDE i chat-kataloget — ogsaa naar motoren er taendt.
    # Den gamle assertion maalte det modsatte og holdt beslutningen fanget.
    assert "Task" not in _visible(scope="chat")
    gamle = {"scout_agent", "spawn_agent_task", "dispatch_code_mode_task",
             "dispatch_to_claude_code", "task"}
    assert not (gamle & _visible(scope="chat"))
    assert not (gamle & _visible(scope="code"))
    tl.svc_.set_capability(False)
    assert not set(NEW) & _visible()


def test_contract_only_tools_are_the_hidden_set():
    """Reglen UDLEDES af kilden i stedet for at staa som en haandholdt liste.

    Et navn i den fastgjorte flade SKJULES hvis det ikke har sin egen definition uden
    for ``AGENT_CONTRACT_TOOL_DEFINITIONS``. Det er praecis hvad ``_NEW_ONLY`` paastaar
    i sin docstring — «dem der KUN findes med kontrakten».

    Maalt 16/10-2026: `decide_agent_approval` brod reglen. Den er kontrakt-KUN, men stod
    synlig naar motoren var slukket — den tilstand flaget selv starter i. En haandholdt
    liste fangede det ikke; den udledte regel goer, ogsaa for det NAESTE vaerktoej.
    """
    from core.tools.agent_contract_tools import (
        AGENT_CONTRACT_TOOL_DEFINITIONS as defs,
        CONTRACT_TOOL_NAMES,
        _NEW_ONLY,
    )
    from core.tools.simple_tools_definitions import TOOL_DEFINITIONS

    kontrakt_defineret = {d["function"]["name"] for d in defs}
    egen_definition = {
        (d.get("function") or {}).get("name") for d in TOOL_DEFINITIONS
    } - kontrakt_defineret - {None}
    assert set(CONTRACT_TOOL_NAMES) - egen_definition == set(_NEW_ONLY)


def test_capability_read_failure_hides_the_tools(tl, monkeypatch):
    import core.runtime.db_core as core

    tl.on()
    monkeypatch.setattr(core, "get_runtime_state_bool",
                        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("db")))
    assert not set(NEW) & _visible()


@pytest.mark.parametrize("role", ["member", "guest"])
def test_non_owner_roles_never_get_the_new_tools_yet(tl, role):
    tl.on()
    assert not set(NEW) & _visible(role=role)


def test_handlers_are_registered_for_all_tools():
    from core.tools.simple_tools import _TOOL_HANDLERS

    assert all(n in _TOOL_HANDLERS for n in PINNED)


def test_task_facade_derives_and_persists_the_mandate(tl, tmp_path):
    from core.runtime import db_agent_mandate
    from core.services.chat_sessions import create_chat_session

    tl.on()
    from core.services.agent_budget import authorize_run_budget
    authorize_run_budget("visible-task", unlimited=True, authorized_by="owner:bjorn")
    (tmp_path / ".git").mkdir()
    session = create_chat_session(title="Task contract", workspace_kind="container",
                                  workspace_root=str(tmp_path))
    out = tl.t_._exec_task({
        "_runtime_session_id": session["id"], "_runtime_turn_id": "visible-task",
        "description": "A source-backed answer", "prompt": "Read the relevant source and answer.",
        "subagent_type": "researcher", "model": "", "run_in_background": True,
        # Model-supplied authority fields must be ignored because they are not facade fields.
        "target": "client:evil", "allowed_tools": ["write_file"], "budget_tokens": 999999,
    })
    assert out["status"] == "accepted"
    mandate = db_agent_mandate.get(assignment_id=out["assignment_id"])
    assert mandate is not None
    assert mandate["owner_user_id"] == "bjorn"
    assert mandate["origin_session_id"] == session["id"]
    assert mandate["target"] == "runtime-container"
    assert mandate["granted_side_effect"] == "read"
    assert mandate["original_side_effect"] == "worktree-write"
    assert "write_file" not in mandate["allowed_tools"] and "bash" not in mandate["allowed_tools"]
    # Modellen bad om 999.999; det er over rollens LOFT (200.000), saa den
    # klemt til loftet — ikke til sin egen default. Defaulten er et
    # udgangspunkt, loftet er det autoritative maksimum.
    assert mandate["budget_tokens"] == 200_000 and mandate["max_turns"] == 8
    assert mandate["expected_result"] == "A source-backed answer"
    assert mandate["return_address"].startswith("agent-inbox:bjorn:")


def test_task_koerer_til_terminalt_resultat_vaekker_og_leverer_til_parent(tl, tmp_path):
    """Den modelvendte Task-vej bevises samlet: accept -> worker -> wake -> inbox."""
    from core.services.agent_result_inbox import claim_for_model_step
    from core.services.chat_sessions import create_chat_session

    tl.on()
    from core.services.agent_budget import authorize_run_budget
    authorize_run_budget("visible-e2e", unlimited=True, authorized_by="owner:bjorn")
    (tmp_path / ".git").mkdir()
    session = create_chat_session(title="Task e2e", workspace_kind="container",
                                  workspace_root=str(tmp_path))
    out = tl.t_._exec_task({
        "_runtime_session_id": session["id"], "_runtime_turn_id": "visible-e2e",
        "description": "Et brugbart fund", "prompt": "Find svaret og lever det.",
        "subagent_type": "researcher", "run_in_background": True,
    })
    assert out["status"] == "accepted" and len(tl.started) == 1

    # Workerloekken er bevist separat med en falsk model i service-testene.
    # Her afslutter vi ved kontraktens atomiske terminale seam, saa denne test
    # maaler Task-facade, wake og levering uden et netvaerkskald.
    tl.svc_.c.commit_terminal_outcome(
        assignment_id=out["assignment_id"], status="completed",
        summary="klart", artifact_ref="agent-artifacts/result.json")
    assignment = tl.svc_.c.get_assignment(
        assignment_id=out["assignment_id"], owner_user_id="bjorn")
    assert assignment["status"] == "completed"
    wait = tl.svc_.c._conn().execute(
        "SELECT status, wake_task_id FROM agent_wait_contracts WHERE assignment_ids_json LIKE ?",
        (f'%{out["assignment_id"]}%',),
    ).fetchone()
    assert wait is not None and wait["status"] == "fired" and wait["wake_task_id"]

    delivered = claim_for_model_step(owner_user_id="bjorn", session_id=session["id"])
    assert "DATA fra dine agenter" in delivered
    assert out["assignment_id"] in delivered and "status=completed" in delivered
    row = tl.svc_.c._conn().execute(
        "SELECT delivery_status FROM agent_result_outbox WHERE assignment_id=?",
        (out["assignment_id"],),
    ).fetchone()
    assert row["delivery_status"] == "claimed_by_model_step"


def test_mandate_gate_is_mechanical_and_only_original_exceedance_reaches_bjorn(tl, tmp_path):
    import json
    from core.services.agent_approval_gate import gate
    from core.services.agent_loop_core import ApprovalPending
    from core.services.agent_runtime_spawn import get_agent_registry_entry
    from core.services.chat_sessions import create_chat_session

    tl.on()
    from core.services.agent_budget import authorize_run_budget
    authorize_run_budget("visible-gate", unlimited=True, authorized_by="owner:bjorn")
    (tmp_path / ".git").mkdir()
    inside = tmp_path / "inside.py"
    inside.write_text("x = 1\n")
    session = create_chat_session(title="Mandate gate", workspace_kind="container",
                                  workspace_root=str(tmp_path))
    out = tl.t_._exec_task({
        "_runtime_session_id": session["id"], "_runtime_turn_id": "visible-gate",
        "description": "Inspect one file", "prompt": "Read the file and report what it contains.",
        "subagent_type": "researcher", "model": "", "run_in_background": True,
    })
    agent = get_agent_registry_entry(out["agent_id"])
    assert agent is not None

    def tc(name, args):
        return {"id": "call-1", "function": {"name": name, "arguments": json.dumps(args)}}

    # Exact allowlist + path root: free, no approval.
    assert gate(agent=agent, run_id=out["run_id"],
                tc=tc("read_file", {"path": str(inside)})) is None
    outside = json.loads(gate(agent=agent, run_id=out["run_id"],
                              tc=tc("read_file", {"path": "/etc/passwd"})) or "{}")
    assert outside["code"] == "MANDATE_DENIED"
    relative = json.loads(gate(agent=agent, run_id=out["run_id"],
                               tc=tc("read_file", {"path": "inside.py"})) or "{}")
    assert relative["code"] == "MANDATE_DENIED"
    # Worktree write is above this child's read mandate but still inside the
    # origin session's mechanically derived workspace authority: reject to Jarvis.
    denied = json.loads(gate(agent=agent, run_id=out["run_id"],
                             tc=tc("wt_write_file", {"path": "x.py", "content": "x"})) or "{}")
    assert denied["code"] == "MANDATE_DENIED"
    # External write exceeds the ORIGINAL mandate and is the only branch that
    # may create a human approval.
    with pytest.raises(ApprovalPending):
        gate(agent=agent, run_id=out["run_id"],
             tc=tc("gmail_send", {"to": "nobody@example.invalid", "body": "x"}))
    pending = tl.svc_.c._conn().execute(
        "SELECT tool_name, status FROM agent_approvals WHERE assignment_id=?",
        (out["assignment_id"],),
    ).fetchall()
    assert [(r["tool_name"], r["status"]) for r in pending] == [("gmail_send", "pending")]


# --- fast flade -----------------------------------------------------------------------

def test_pinned_set_is_empty_when_off_and_the_full_surface_when_on(tl):
    from core.tools.copilot_tool_pruning import agent_contract_pinned

    assert agent_contract_pinned() == ()
    tl.on()
    assert agent_contract_pinned() == PINNED


def test_visible_pool_pins_the_full_surface_without_load_more_tools_and_is_message_independent(tl):
    from core.tools.copilot_tool_pruning import VISIBLE_MAX_TOOLS, select_tools_for_visible
    from core.tools.simple_tools import get_tool_definitions

    defs = get_tool_definitions(role="owner", scope="")
    off = {d["function"]["name"] for d in select_tools_for_visible(defs, user_message="hej")}
    assert not set(NEW) & off
    tl.on()
    defs = get_tool_definitions(role="owner", scope="")
    a = [d["function"]["name"] for d in select_tools_for_visible(defs, user_message="hej")]
    b = [d["function"]["name"] for d in select_tools_for_visible(defs, user_message="refaktorer kode")]
    assert set(PINNED) <= set(a) and a == b          # byte-stabilt array -> prefiks-cachen holder
    assert len(a) <= VISIBLE_MAX_TOOLS


def test_session_pin_union_includes_the_full_surface_only_when_on(tl):
    from core.services.session_tool_pin import _med_garanterede

    assert not set(NEW) & set(_med_garanterede([]))
    tl.on()
    assert set(PINNED) <= set(_med_garanterede([]))


# --- adaptere --------------------------------------------------------------------------

def test_dispatch_tool_takes_the_owner_from_context_not_from_arguments(tl):
    tl.on()
    out = tl.t_._exec_dispatch_agent(tl.args(goal="find X", owner_user_id="anden",
                                             _runtime_user_id="anden"))
    assert out["status"] == "accepted"
    a = tl.svc_.c.get_assignment(assignment_id=out["assignment_id"], owner_user_id="bjorn")
    assert (a["owner_user_id"], a["origin_session_id"], a["parent_run_id"]) == (
        "bjorn", "sess-1", "visible-p")
    assert tl.svc_.c.get_assignment(assignment_id=out["assignment_id"], owner_user_id="anden") is None


def test_task_adapter_ownerautoriserer_kun_ukendt_rootbudget(tl, monkeypatch):
    from core.services.agent_budget import BudgetState, budget_snapshot
    from core.services import agent_task_facade as facade

    monkeypatch.setattr(
        facade, "execute",
        lambda **fields: {"status": "captured", "parent_run_id": fields["parent_run_id"]},
    )

    out = tl.t_._exec_task(tl.args(description="d", prompt="p"))

    assert out["status"] == "captured"
    budget = budget_snapshot("jarvis", "visible-p")
    assert budget.state is BudgetState.UNLIMITED
    assert budget.unlimited_authorized is True


def test_task_adapter_overskriver_ikke_endeligt_rootbudget(tl, monkeypatch):
    from core.services.agent_budget import BudgetState, authorize_run_budget, budget_snapshot
    from core.services import agent_task_facade as facade

    authorize_run_budget("visible-p", allocated_tokens=5, authorized_by="runtime:test")
    monkeypatch.setattr(facade, "execute", lambda **fields: {"status": "captured"})

    assert tl.t_._exec_task(tl.args(description="d", prompt="p"))["status"] == "captured"
    budget = budget_snapshot("jarvis", "visible-p")
    assert budget.state is BudgetState.ALLOCATED
    assert budget.allocated_tokens == 5


def test_review_adapter_ownerautoriserer_ukendt_rootbudget(tl, monkeypatch):
    """Målt 14/12-2026: review_agent_work blev afvist med BUDGET_UNKNOWN fordi
    review-vejen reserverer gennem samme gate som Task, men manglede autorisationen."""
    from core.services.agent_budget import BudgetState, budget_snapshot
    from core.services import agent_council

    monkeypatch.setattr(
        agent_council, "dispatch_review",
        lambda **kw: {"status": "captured", "parent_run_id": kw["parent_run_id"]},
    )

    out = tl.t_._exec_review_agent_work(
        tl.args(builder_assignment_id="asg-x", requirements="krav")
    )

    assert out["status"] == "captured"
    budget = budget_snapshot("jarvis", "visible-p")
    assert budget.state is BudgetState.UNLIMITED
    assert budget.unlimited_authorized is True


def test_child_principal_requires_matching_fenced_assignment(tl):
    from core.identity import workspace_context as w
    from core.runtime.db_agent_lease import agent_lease_scope

    tl.on()
    parent = tl.t_._exec_dispatch_agent(tl.args(goal="parent"))
    w.set_context(workspace_name="bjorn", user_id="")
    # A model-supplied agent id without an active worker scope grants nothing.
    fake = tl.t_._exec_dispatch_agent(tl.args(goal="fake", _runtime_agent_id=parent["agent_id"]))
    assert fake["code"] == "INVALID_SCOPE"
    with agent_lease_scope(parent["agent_id"]):
        scoped = tl.t_._scoped_parent({"_runtime_agent_id": parent["agent_id"]})
        assert scoped == (parent["agent_id"], "bjorn", "sess-1", parent["run_id"])
        assert tl.t_._scoped_parent({"_runtime_agent_id": "another-agent"}) is None
        assert tl.t_._principal({"_runtime_agent_id": parent["agent_id"]}) == (
            "bjorn", "sess-1", parent["run_id"])


def test_without_an_authenticated_owner_every_tool_is_refused(tl):
    from core.identity import workspace_context as w

    tl.on()
    w.set_context(workspace_name="bjorn", user_id="")
    for fn, extra in ((tl.t_._exec_dispatch_agent, {"goal": "x"}),
                      (tl.t_._exec_followup_agent, {"agent_id": "a", "goal": "x"}),
                      (tl.t_._exec_wait_agents, {"assignment_ids": ["a"]}),
                      (tl.t_._exec_interrupt_agent, {"agent_id": "a"}),
                      (tl.t_._exec_close_agent, {"agent_id": "a"})):
        out = fn(tl.args(**extra, _runtime_user_id="bjorn"))
        assert (out["status"], out["code"]) == ("error", "INVALID_SCOPE"), fn.__name__
    assert tl.started == []


def test_full_tool_cycle_dispatch_wait_followup_close(tl):
    tl.on()
    d = tl.t_._exec_dispatch_agent(tl.args(goal="find X", idempotency_key="k"))
    again = tl.t_._exec_dispatch_agent(tl.args(goal="find X", idempotency_key="k"))
    assert again["replayed"] is True and again["assignment_id"] == d["assignment_id"]
    for f in list(tl.started):
        f()
    w = tl.t_._exec_wait_agents(tl.args(assignment_ids=[d["assignment_id"]]))
    assert w["satisfied"] is True
    f = tl.t_._exec_followup_agent(tl.args(agent_id=d["agent_id"], goal="nu y"))
    assert f["status"] == "accepted" and f["assignment_id"] != d["assignment_id"]
    for fn in list(tl.started[1:]):
        fn()
    c = tl.t_._exec_close_agent(tl.args(agent_id=d["agent_id"]))
    assert c["lifecycle_status"] == "closed"
    i = tl.t_._exec_interrupt_agent(tl.args(agent_id=d["agent_id"]))
    assert i["status"] == "noop"


def test_send_message_routes_bound_agents_to_the_contract_and_others_to_legacy(tl, monkeypatch):
    import core.tools.simple_tools_native as native

    seen = []
    monkeypatch.setattr(native, "_exec_send_message_to_agent", lambda a: seen.append(a) or {"legacy": 1})
    # slukket -> altid gammel
    assert tl.t_._exec_send_message_to_agent(tl.args(agent_id="x", content="hej")) == {"legacy": 1}
    tl.on()
    d = tl.t_._exec_dispatch_agent(tl.args(goal="find X"))
    out = tl.t_._exec_send_message_to_agent(tl.args(agent_id=d["agent_id"], content="husk edge"))
    assert out["status"] == "accepted" and out["message_id"] and len(seen) == 1
    # ukendt / ikke-bundet agent -> gammel
    assert tl.t_._exec_send_message_to_agent(tl.args(agent_id="agent-legacy", content="x")) == {"legacy": 1}
    assert len(seen) == 2


def test_list_agents_uses_the_contract_when_on_and_keeps_legacy_visible(tl, monkeypatch):
    import core.tools.simple_tools_native as native

    monkeypatch.setattr(native, "_exec_list_agents",
                        lambda a: {"status": "ok", "agents": [{"agent_id": "gammel"}], "count": 1})
    assert tl.t_._exec_list_agents(tl.args()) == {"status": "ok", "agents": [{"agent_id": "gammel"}], "count": 1}
    tl.on()
    d = tl.t_._exec_dispatch_agent(tl.args(goal="find X"))
    out = tl.t_._exec_list_agents(tl.args())
    assert [r["agent_id"] for r in out["agents"]] == [d["agent_id"]]
    assert out["legacy_agents"] == [{"agent_id": "gammel"}]


def test_an_error_while_deciding_the_capability_pins_nothing(tl, monkeypatch):
    monkeypatch.setattr(tl.svc_, "capability_enabled",
                        lambda: (_ for _ in ()).throw(RuntimeError("boom")))
    assert tl.t_.contract_tool_names_advertised() == ()
    assert tl.t_.hidden_contract_tools() == tl.t_._NEW_ONLY


def _session_med_ejer(session_id: str, owner: str) -> None:
    """En chat-session som den SER UD i drift: titel/tidsstempler sat, intet workspace."""
    from datetime import UTC, datetime

    from core.runtime.db import connect
    from core.services.chat_sessions import _sikr_flag_kolonner

    now = datetime.now(UTC).isoformat()
    with connect() as conn:
        _sikr_flag_kolonner(conn)
        conn.execute(
            "INSERT OR REPLACE INTO chat_sessions "
            "(session_id, title, created_at, updated_at, owner_user_id) VALUES (?,?,?,?,?)",
            (session_id, "vaekning", now, now, owner),
        )
        conn.commit()


def test_agent_vaekning_uden_brugerkontekst_henter_ejeren_fra_sessionen(isolated_runtime, monkeypatch):
    """Maalt 27/10-2026: en agent-vaekning har SESSION men ingen BRUGER.

    `tool.invoked` paa vaeknings-turen bar `session_id=chat-8225d047...` og
    `user_id=UKENDT`. `_guard` kraever begge ikke-tomme, saa `Task` svarede
    `INVALID_SCOPE: ejer og session mangler` — en vaekning kunne ikke fortsaette
    det arbejde den blev vakt for. Sessionens ejer er den autentificerede sandhed.
    """
    from core.identity import workspace_context as w
    from core.tools import agent_contract_tools as t

    monkeypatch.setattr(t, "_scoped_parent", lambda args: None)
    tok = w.set_context(workspace_name="bjorn", user_id="")  # runtime-turen: ingen bruger
    try:
        _session_med_ejer("chat-vaekning", "1246415163603816499")
        owner, session, run = t._principal(
            {"_runtime_session_id": "chat-vaekning", "_runtime_turn_id": "run-1"})
    finally:
        w.reset_context(tok)

    assert (owner, session, run) == ("1246415163603816499", "chat-vaekning", "run-1")


def test_ukendt_session_gaetter_ikke_en_ejer(isolated_runtime, monkeypatch):
    """En session der ikke findes maa ikke opfinde en ejer — gaten skal stadig lukke."""
    from core.identity import workspace_context as w
    from core.tools import agent_contract_tools as t

    monkeypatch.setattr(t, "_scoped_parent", lambda args: None)
    tok = w.set_context(workspace_name="bjorn", user_id="")
    try:
        owner, session, _ = t._principal({"_runtime_session_id": "findes-ikke"})
        uden_session, _, _ = t._principal({})
    finally:
        w.reset_context(tok)

    assert owner == "" and session == "findes-ikke"
    assert uden_session == ""


def test_brugerkonteksten_vinder_over_sessionen(isolated_runtime, monkeypatch):
    """Middleware-saettet bruger er staerkere end et DB-opslag — backfill er kun et fald tilbage."""
    from core.identity import workspace_context as w
    from core.tools import agent_contract_tools as t

    monkeypatch.setattr(t, "_scoped_parent", lambda args: None)
    tok = w.set_context(workspace_name="bjorn", user_id="fra-middleware")
    try:
        _session_med_ejer("chat-vaekning", "en-helt-anden-ejer")
        owner, _, _ = t._principal({"_runtime_session_id": "chat-vaekning"})
    finally:
        w.reset_context(tok)

    assert owner == "fra-middleware"


def test_review_agent_work_videresender_det_valgte_model_til_dispatch_review(tl, monkeypatch):
    """16/12-2026: model-parameteren blev lagt i _exec_followup_agent i stedet for her, saa
    reviewerens eksplicitte rute (codex-cli/agy-cli) blev ignoreret og faldt til puljen."""
    from core.services import agent_council

    seen: dict = {}

    def fake(**kw):
        seen.update(kw)
        return {"status": "captured"}

    monkeypatch.setattr(agent_council, "dispatch_review", fake)
    out = tl.t_._exec_review_agent_work(
        tl.args(builder_assignment_id="asg-x", requirements="krav", model="codex-cli"))

    assert out["status"] == "captured"
    assert seen["model"] == "codex-cli"


def test_followup_agent_taaler_sin_egen_signatur_og_et_model_felt_i_argumenterne(tl):
    """followup_agent() tager ikke imod model — et model-felt fra modellen maa ikke give TypeError."""
    tl.on()
    d = tl.t_._exec_dispatch_agent(tl.args(goal="find X"))
    for f in list(tl.started):
        f()
    out = tl.t_._exec_followup_agent(
        tl.args(agent_id=d["agent_id"], goal="nu y", model="codex-cli"))
    assert out["status"] == "accepted", out
