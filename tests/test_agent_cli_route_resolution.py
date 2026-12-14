"""Rute-fortolkningen skal have ÉT svar — ikke to.

MÅLT 6/12-2026: ``agent_cli_backend.parse_preference`` accepterede fem former som
``agent_task_facade``s rå sammenligning (``str(model).strip() in CLI_PROVIDERS``)
afviste: ``claude``, ``agy``, ``antigravity``, ``claude-cli/sonnet`` og
``codex-cli/gpt-5``.

Konsekvensen var ikke kosmetisk. Facaden lod ``wt_*``-værktøjerne stå på listen og
annoncerede dem for en agent der kører i en ekstern CLI uden dem — præcis den løgn
``_annoncerede_vaerktoejer`` blev skrevet for at fjerne (målt 14/11-2026:
``asg-dc669ecaebd54825`` ledte forgæves efter ``wt_bash``, ``asg-f32b7d7f86a940fc``
kørte nul test).

Testene her fæstner at facaden, model-policyen og dispatch læser samme funktion.
"""
from __future__ import annotations

import json

import pytest

#: De fem former den rå sammenligning afviste, men resolveren accepterer.
FEM_RUTER = [
    ("claude", ("claude-cli", "default")),
    ("agy", ("agy-cli", "default")),
    ("antigravity", ("agy-cli", "default")),
    ("claude-cli/sonnet", ("claude-cli", "sonnet")),
    ("codex-cli/gpt-5", ("codex-cli", "gpt-5")),
]


@pytest.mark.parametrize("streng,forventet", FEM_RUTER)
def test_alle_fem_rutenavne_resolveres(streng, forventet):
    from core.services.agent_cli_backend import cli_route

    assert cli_route(streng) == forventet


@pytest.mark.parametrize("streng", [
    "", "   ", "claudish", "claude-cli/", "claude-cli/   ", "openai/gpt-5",
    "gpt-5", "claude cli",
])
def test_ugyldige_eller_fremmede_ruter_giver_none(streng):
    """``None`` betyder «ikke en CLI-rute», ikke «ugyldig model»."""
    from core.services.agent_cli_backend import cli_route

    assert cli_route(streng) is None


@pytest.mark.parametrize("streng,forventet", [
    ("sonnet", ("claude-cli", "sonnet")),
    ("opus", ("claude-cli", "opus")),
    ("haiku", ("claude-cli", "haiku")),
])
def test_bare_claude_modelnavne_udleder_claude_ruten(streng, forventet):
    """(10/12-2026) ``sonnet`` stod i ``None``-listen herover indtil i dag.

    Beslutningen 6/12 var teknisk korrekt — strengen er ikke et provider-navn — men
    den havde en pris der blev målt 10/12: ``Task(model="sonnet")``, den dokumenterede
    måde at vælge sonnet, blev afvist som ``ukendt_model`` og faldt tavst til
    agent-puljen, hvor syv agenter i træk døde med ``MODEL_FAILOVER`` (~400.000
    tokens) mens claude-cli leverede samme nat. Navnene her er CLI'ens egne, så
    udledningen er ikke et gæt; ``gpt-5`` og ``openai/gpt-5`` forbliver ``None``,
    fordi de ikke peger på én CLI-provider.
    """
    from core.services.agent_cli_backend import cli_route

    assert cli_route(streng) == forventet


@pytest.mark.parametrize("streng,_forventet", FEM_RUTER)
def test_facaden_og_model_policyen_er_enige_om_hver_rute(streng, _forventet):
    """Den rå sammenligning er væk: to veje gennem koden, ét svar."""
    from core.services import agent_task_facade as facade
    from core.services.agent_model_policy import _split_requested

    assert facade._cli_rute(streng) == _split_requested(streng)


@pytest.mark.parametrize("streng,_forventet", FEM_RUTER)
def test_cli_rute_fjerner_wt_vaerktoejer_for_alle_fem_former(streng, _forventet):
    from core.services.agent_task_facade import _annoncerede_vaerktoejer

    tools = _annoncerede_vaerktoejer("worktree-write", streng, True)
    assert tools, "en skrivende CLI-agent skal have værktøjer, ikke nul"
    assert not [t for t in tools if t.startswith("wt_")], (
        f"facaden annoncerede wt_* for CLI-ruten {streng!r} — den agent leder "
        f"forgæves efter dem (målt 14/11-2026)"
    )


def test_api_rute_beholder_wt_vaerktoejerne():
    """Værnet må ikke blive en bred fjernelse: Jarvis' egen worker HAR wt_*."""
    from core.services.agent_task_facade import _annoncerede_vaerktoejer

    tools = _annoncerede_vaerktoejer("worktree-write", "deepseek-v4-pro", True)
    assert [t for t in tools if t.startswith("wt_")], (
        "API-ruten mistede wt_* — så kan dens executor ikke skrive i sit worktree"
    )


def _assignment(conn, c, *, assignment_id: str, agent_id: str) -> None:
    nu = "2026-12-06T13:00:00+00:00"
    conn.execute(
        "INSERT INTO agent_assignments (assignment_id, agent_id, owner_user_id, "
        "origin_session_id, goal, status, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?)",
        (assignment_id, agent_id, "owner", "sess", "goal", "active", nu, nu))
    conn.execute(
        "INSERT INTO agent_registry (agent_id, status, role, goal, provider, model, "
        "persistent, last_error, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
        (agent_id, "active", "executor", "goal", "claude-cli", "sonnet", 0, "", nu, nu))
    conn.commit()


def _route(assignment_id: str, agent_id: str, *, attempt: int = 1,
           provider: str = "claude-cli", model: str = "sonnet") -> None:
    from core.runtime import db_agent_route

    db_agent_route.record_decision(
        assignment_id=assignment_id, agent_id=agent_id, owner_user_id="owner",
        decision={"route_source": "explicit", "provider": provider, "model": model},
        attempt=attempt)


def _outcome(conn, assignment_id: str) -> dict:
    row = conn.execute("SELECT outcome_json FROM agent_assignments WHERE assignment_id=?",
                       (assignment_id,)).fetchone()
    return json.loads(row["outcome_json"] or "{}")


def _setup(isolated_runtime):
    import core.runtime.db_agent_contract as c
    from core.runtime.db_agent_artifacts import ensure_artifact_tables
    from core.runtime.db_agent_runtime import _ensure_agent_runtime_tables

    conn = c.connect()
    c.ensure_agent_contract_tables(conn)      # opretter også agent_route_decisions
    _ensure_agent_runtime_tables(conn)
    ensure_artifact_tables(conn)
    conn.commit()
    return c, conn


def test_ruten_persisteres_i_udfaldet_ved_succes(isolated_runtime):
    """Udfaldet skal selv bære ruten — ikke kun rute-tabellen ved siden af."""
    c, conn = _setup(isolated_runtime)
    _assignment(conn, c, assignment_id="asg-ok", agent_id="agent-ok")
    _route("asg-ok", "agent-ok", provider="agy-cli", model="default")

    c.commit_terminal_outcome(assignment_id="asg-ok", status="completed", summary="leveret")

    route = _outcome(conn, "asg-ok").get("route")
    assert route == {"attempt": 1, "route_source": "explicit",
                     "provider": "agy-cli", "model": "default",
                     "run_id": "", "started": False}


def test_started_skelner_valgt_rute_fra_faktisk_startet_forsoeg(isolated_runtime):
    """Rute-raekken beviser det sidste VALG — ikke at forsoeget blev spawnet.

    Maalt-krav (ekstern review 6/12-2026): et forsoeg kan falde foer start
    (queued timeout, admission-afvisning, annullering), og saa peger ruten paa en
    model der aldrig fik et kald. ``started`` skal derfor vaere falsk for et
    ``queued`` run og sand for et der faktisk gik i gang.
    """
    c, conn = _setup(isolated_runtime)
    _assignment(conn, c, assignment_id="asg-queued", agent_id="agent-q")
    _route("asg-queued", "agent-q", attempt=1, provider="claude-cli", model="sonnet")
    nu = "2026-12-06T13:00:00+00:00"
    conn.execute(
        "INSERT INTO agent_runs (run_id, agent_id, status, assignment_id, owner_user_id, "
        "attempt_no, started_at, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?)",
        ("run-q", "agent-q", "queued", "asg-queued", "owner", 1, "", nu, nu))
    conn.commit()

    c.commit_terminal_outcome(assignment_id="asg-queued", status="failed",
                              error_code="AGENT_FAILED", error_phase="model")
    route = _outcome(conn, "asg-queued")["route"]
    assert route["started"] is False, "et queued forsoeg startede aldrig — det maa ikke paastaa andet"
    assert route["run_id"] == "run-q"

    # Samme rute, men forsoeget naaede at starte: nu er det en faktisk koersel.
    _assignment(conn, c, assignment_id="asg-koert", agent_id="agent-k")
    _route("asg-koert", "agent-k", attempt=1, provider="claude-cli", model="sonnet")
    conn.execute(
        "INSERT INTO agent_runs (run_id, agent_id, status, assignment_id, owner_user_id, "
        "attempt_no, started_at, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?)",
        ("run-k", "agent-k", "failed", "asg-koert", "owner", 1, nu, nu, nu))
    conn.commit()

    c.commit_terminal_outcome(assignment_id="asg-koert", status="failed",
                              error_code="MODEL_FAILOVER", error_phase="model")
    route = _outcome(conn, "asg-koert")["route"]
    assert route["started"] is True
    assert route["run_id"] == "run-k"


def test_terminaliseret_aldrig_startet_run_maa_ikke_paastaa_start(isolated_runtime):
    """Et run der gaar fra queued til en TERMINAL status uden started_at startede ikke.

    Maalt-krav (ekstern review 6/12-2026): den foerste regel var ``started_at``
    ELLER ``status not in ('queued','starting')``. Den gav ``started=true`` for et
    forsoeg der blev terminaliseret fra ``queued`` — fx queued-timeout eller
    annullering foer spawn — og pegede dermed paa en model der aldrig fik et kald.
    Maalt i den levende database samme dag: 3 terminale runs uden ``started_at``,
    praecis den klasse. Status alene er ikke bevis for start.
    """
    c, conn = _setup(isolated_runtime)
    nu = "2026-12-06T13:00:00+00:00"
    for i, terminal in enumerate(("timed_out", "cancelled", "failed", "ukendt_status")):
        aid, rid = f"asg-term-{i}", f"run-term-{i}"
        _assignment(conn, c, assignment_id=aid, agent_id=f"agent-t{i}")
        _route(aid, f"agent-t{i}", attempt=1, provider="claude-cli", model="sonnet")
        conn.execute(
            "INSERT INTO agent_runs (run_id, agent_id, status, assignment_id, owner_user_id, "
            "attempt_no, started_at, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?)",
            (rid, f"agent-t{i}", terminal, aid, "owner", 1, "", nu, nu))
        conn.commit()

        c.commit_terminal_outcome(assignment_id=aid, status="failed",
                                  error_code="TIMED_OUT", error_phase="model")
        route = _outcome(conn, aid)["route"]
        assert route["started"] is False, (
            f"status={terminal!r} uden started_at er ikke bevis for at forsoeget startede"
        )
        assert route["run_id"] == rid


def test_ruten_persisteres_i_udfaldet_ved_fejl_og_peger_paa_sidste_forsoeg(isolated_runtime):
    """Ved failover er det den kandidat der faktisk kørte — ikke den ønskede."""
    c, conn = _setup(isolated_runtime)
    _assignment(conn, c, assignment_id="asg-fejl", agent_id="agent-fejl")
    _route("asg-fejl", "agent-fejl", attempt=1, provider="claude-cli", model="default")
    _route("asg-fejl", "agent-fejl", attempt=2, provider="freetheai", model="bbl/gpt-5.5-mini")

    c.commit_terminal_outcome(assignment_id="asg-fejl", status="failed",
                              error_code="AGENT_FAILED", error_phase="model")

    route = _outcome(conn, "asg-fejl").get("route")
    assert route["attempt"] == 2
    assert (route["provider"], route["model"]) == ("freetheai", "bbl/gpt-5.5-mini")


def test_et_assignment_uden_rute_raekke_faar_ikke_en_opdigtet_rute(isolated_runtime):
    """Manglende proveniens er «ukendt», ikke en gættet rute."""
    c, conn = _setup(isolated_runtime)
    _assignment(conn, c, assignment_id="asg-uden", agent_id="agent-uden")

    c.commit_terminal_outcome(assignment_id="asg-uden", status="completed", summary="ok")

    assert "route" not in _outcome(conn, "asg-uden")


def _run_med_output(conn, *, aid: str, rid: str, assignment_id: str, output) -> None:
    nu = "2026-12-06T13:00:00+00:00"
    conn.execute(
        "INSERT INTO agent_runs (run_id, agent_id, status, assignment_id, owner_user_id, "
        "attempt_no, started_at, created_at, updated_at, output_payload_json) "
        "VALUES (?,?,?,?,?,?,?,?,?,?)",
        (rid, aid, "completed", assignment_id, "owner", 1, nu, nu, nu, output))
    conn.commit()


def test_dommen_paa_runnet_lander_i_udfaldet(isolated_runtime):
    c, conn = _setup(isolated_runtime)
    _assignment(conn, c, assignment_id="asg-dom", agent_id="agent-dom")
    _run_med_output(conn, aid="agent-dom", rid="run-dom", assignment_id="asg-dom",
                    output=json.dumps({"delivery_verdict": "not_solved",
                                       "delivery_action": "retry",
                                       "delivery_reason": "ingen aendring"}))

    c.commit_terminal_outcome(assignment_id="asg-dom", status="completed", summary="ok")

    out = _outcome(conn, "asg-dom")
    assert out["delivery_verdict"] == "not_solved"
    assert out["delivery_action"] == "retry"
    assert out["delivery_reason"] == "ingen aendring"


def test_run_uden_dom_giver_ingen_dom_noegler_i_udfaldet(isolated_runtime):
    c, conn = _setup(isolated_runtime)
    for aid, output in (("asg-intet", "{}"), ("asg-raat", "ikke json"),
                        ("asg-liste", "[1]")):
        _assignment(conn, c, assignment_id=aid, agent_id=f"agent-{aid}")
        _run_med_output(conn, aid=f"agent-{aid}", rid=f"run-{aid}",
                        assignment_id=aid, output=output)
        c.commit_terminal_outcome(assignment_id=aid, status="completed", summary="ok")
        out = _outcome(conn, aid)
        assert out["status"] == "completed"
        assert not [k for k in out if k.startswith("delivery_")], out
