"""En skrivefoer agent der IKKE skrev maa ikke lukke som `completed`.

MAALT 2/12-2026 (agent-koersel paa agy-cli): en skrivefoert executor kan slippe
afsted med falsk `completed` ad fire adskilte veje. De tre foerste sidder i
loopet og i CLI-backenden; den fjerde — og den eneste der rammer ALLE ruter —
var at dommen aldrig konsulterede den diff der allerede var maalt:

    snapshot_for_assignment() skrev files/commits/diff_bytes
    write_terminal_artifacts() brugte dem som artefakter
    commit_terminal_outcome() fik `completed` uden at se paa dem

`must_write` (agent_loop_core.py:961) findes kun i pool-loopet, mens CLI-ruten
stemmer `completed` naar teksten ikke er tom (agent_cli_backend.py:641).
`settle_agent_status` er den faelles som: den kaldes for enhver terminal
registry-status, uanset hvilken rute agenten kom fra.

Testene her holder FIRE ting fast — og de tre sidste er lige saa vigtige som den
foerste, fordi et falsk `AGENT_NO_WRITE` kasserer aegte arbejde (maalt
12/11-2026: en agent med 1933 bytes diff blev stemplet `AGENT_NO_WRITE` og lavet
om i haanden).
"""

from __future__ import annotations

import pytest

NU = "2026-12-02T22:00:00+00:00"
LEVERANCE = "Jeg har rettet fejlen i koden og kørt testene: 14 grønne.\n\nDÆKNING: 2"


def _contract_db():
    import core.runtime.db_agent_contract as c
    from core.runtime.db_agent_runtime import _ensure_agent_runtime_tables

    conn = c.connect()
    c.ensure_agent_contract_tables(conn)
    _ensure_agent_runtime_tables(conn)
    return c, conn


def _indsæt(
    conn,
    *,
    asg: str,
    agent: str,
    tekst: str = LEVERANCE,
    run_status: str = "completed",
    provider_status: str = "",
    output_payload: dict | None = None,
    tool_calls: int = 0,
    registry_status: str = "completed",
) -> None:
    import json

    conn.execute(
        "INSERT INTO agent_assignments (assignment_id, agent_id, owner_user_id, "
        "origin_session_id, goal, status, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?)",
        (asg, agent, "owner", "sess", "goal", "active", NU, NU))
    conn.execute(
        "INSERT INTO agent_registry (agent_id, status, role, goal, provider, model, "
        "persistent, last_error, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
        (agent, registry_status, "executor", "goal", "agy-cli", "default", 0, "", NU, NU))
    conn.execute(
        "INSERT INTO agent_runs (run_id, agent_id, status, created_at, updated_at, "
        "assignment_id, error_code, error_phase, provider_status, output_payload_json) "
        "VALUES (?,?,?,?,?,?,?,?,?,?)",
        (f"run-{asg}", agent, run_status, NU, NU, asg, "", "", provider_status,
         json.dumps(output_payload or {})))
    for i in range(tool_calls):
        conn.execute(
            "INSERT INTO agent_tool_calls (tool_call_id, run_id, agent_id, tool_name, "
            "status, created_at) VALUES (?,?,?,?,?,?)",
            (f"tc-{asg}-{i}", f"run-{asg}", agent, "read_file", "ok", NU))
    if tekst:
        conn.execute(
            "INSERT INTO agent_messages (message_id, thread_id, run_id, agent_id, direction, "
            "role, content, kind, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
            (f"msg-{asg}", "th", f"run-{asg}", agent, "agent->jarvis", "assistant",
             tekst, "result", NU))
    conn.commit()


def _stub_snapshot(monkeypatch, svar):
    """Erstat den git-laesende maaling med den form den FAKTISK returnerer.

    Formen er kopieret fra `agent_worktrees.snapshot_for_assignment` selv:
    `worktree_id`, `files`, `commits`, `diff_bytes`, `errors` (sidstnaevnte
    fyldes naar git-laesningen fejler, og betyder «ikke maalt»).
    """
    from core.services import agent_worktrees

    monkeypatch.setattr(agent_worktrees, "snapshot_for_assignment",
                        lambda *, assignment_id: svar, raising=True)


def test_nul_aendringer_bliver_ikke_completed(isolated_runtime, monkeypatch):
    """Den falske `completed`: agenten svarede, men skrev ikke ét tegn."""
    import core.runtime.db_agent_contract as c

    conn = _contract_db()[1]
    _indsæt(conn, asg="asg-nul", agent="agent-nul")
    _stub_snapshot(monkeypatch, {"worktree_id": "wt-nul", "branch": "b",
                                 "base_commit": "abc", "artifacts": {}, "errors": [],
                                 "files": 0, "commits": 0, "diff_bytes": 0})

    c.settle_agent_status(agent_id="agent-nul", registry_status="completed")

    a = conn.execute("SELECT status, outcome_json FROM agent_assignments "
                     "WHERE assignment_id='asg-nul'").fetchone()
    assert a["status"] == "failed", (
        f"assignmentet blev {a['status']!r} — en skrivefoer agent uden én eneste "
        f"aendring lukkede som fuldfoert")
    import json
    udfald = json.loads(a["outcome_json"] or "{}")
    assert udfald.get("error_code") == "AGENT_NO_WRITE", f"udfaldet bar {udfald!r}"
    assert udfald.get("error_phase") == "delivery"


def test_aegte_aendring_bliver_stadig_completed(isolated_runtime, monkeypatch):
    """Negativ kontrol: arbejde der FINDES maa ikke kasseres af vagten."""
    import core.runtime.db_agent_contract as c

    conn = _contract_db()[1]
    _indsæt(conn, asg="asg-ok", agent="agent-ok")
    _stub_snapshot(monkeypatch, {"worktree_id": "wt-ok", "branch": "b",
                                 "base_commit": "abc", "artifacts": {}, "errors": [],
                                 "files": 3, "commits": 1, "diff_bytes": 912})

    c.settle_agent_status(agent_id="agent-ok", registry_status="completed")

    a = conn.execute("SELECT status FROM agent_assignments "
                     "WHERE assignment_id='asg-ok'").fetchone()
    assert a["status"] == "completed", (
        f"en ægte leverance blev {a['status']!r} — vagten skal kun ramme den "
        f"agent der ikke skrev noget")


def test_fejlet_maaling_er_ikke_et_nul(isolated_runtime, monkeypatch):
    """Kan diffen ikke laeses, er nul et ukendt tal — ikke et maalt faktum."""
    import core.runtime.db_agent_contract as c

    conn = _contract_db()[1]
    _indsæt(conn, asg="asg-git", agent="agent-git")
    _stub_snapshot(monkeypatch, {"worktree_id": "wt-git", "branch": "b",
                                 "base_commit": "abc", "artifacts": {},
                                 "errors": ["git: bad revision"],
                                 "files": 0, "commits": 0, "diff_bytes": 0})

    c.settle_agent_status(agent_id="agent-git", registry_status="completed")

    a = conn.execute("SELECT status FROM agent_assignments "
                     "WHERE assignment_id='asg-git'").fetchone()
    assert a["status"] == "completed", (
        f"en FEJLET maaling blev laest som nul og gav {a['status']!r}")


def test_uden_worktree_doemmes_agenten_ikke(isolated_runtime, monkeypatch):
    """En laese-agent har intet worktree — der var intet sted at skrive."""
    import core.runtime.db_agent_contract as c

    conn = _contract_db()[1]
    _indsæt(conn, asg="asg-laes", agent="agent-laes")
    _stub_snapshot(monkeypatch, None)

    c.settle_agent_status(agent_id="agent-laes", registry_status="completed")

    a = conn.execute("SELECT status FROM agent_assignments "
                     "WHERE assignment_id='asg-laes'").fetchone()
    assert a["status"] == "completed", (
        f"en laese-agent uden worktree blev {a['status']!r} — der var intet "
        f"at skrive i")


NOOP_KONKLUSION = (
    "Undersøgelsen af core/runtime/db_agent_contract.py viser at rettelsen "
    "allerede ligger på HEAD (commit abc1234). Ingen kodeændring nødvendig.\n\n"
    "DÆKNING: leveret"
)

TOMT_WORKTREE = {
    "worktree_id": "wt-noop",
    "branch": "agent/asg-noop",
    "base_commit": "abc",
    "artifacts": {},
    "errors": [],
    "files": 0,
    "commits": 0,
    "diff_bytes": 0,
}


def test_noop_med_gyldig_konklusion_og_vaerktoejskald_bliver_completed(
    isolated_runtime, monkeypatch
):
    """Vej (a): ægte no-op-leverance (undersøgte med værktøjer + afsluttende konklusion + solved-dom) → completed.

    Siden no-op-gaten kræver en POSITIV dom (spec P1): en CLI-kørsel uden
    leverance-dom afvises som «CLI-run uden leverance-dom». Denne vej bærer derfor
    både bekræftede værktøjskald og en solved-dom i payloaden.
    """
    import json
    import core.runtime.db_agent_contract as c

    conn = _contract_db()[1]
    _indsæt(
        conn,
        asg="asg-noop",
        agent="agent-noop",
        tekst=NOOP_KONKLUSION,
        run_status="completed",
        provider_status="completed",
        output_payload={
            "status": "completed",
            "delivery_verdict": "solved",
            "delivery_action": "integrate",
        },
        tool_calls=3,
    )
    _stub_snapshot(monkeypatch, dict(TOMT_WORKTREE))

    c.settle_agent_status(agent_id="agent-noop", registry_status="completed")

    a = conn.execute(
        "SELECT status, outcome_json FROM agent_assignments WHERE assignment_id='asg-noop'"
    ).fetchone()
    assert a["status"] == "completed", (
        f"gyldig 0-diff no-op-leverance blev fejlagtigt stemplet {a['status']!r}"
    )
    udfald = json.loads(a["outcome_json"] or "{}")
    assert udfald.get("error_code") == "", f"uventet fejlkode: {udfald!r}"


def test_payload_taelling_uden_bekraeftede_kald_er_ikke_en_leverance(
    isolated_runtime, monkeypatch
):
    """Payloadens `total_tool_calls` alene er ikke et bekræftet udfald (spec regression 4).

    En CLI-backend kan rapportere `total_tool_calls` i payloaden uden at der findes
    bekræftede rækker i `agent_tool_calls`. Den tælling tæller ikke som aktivitet —
    uden et målt `ok`-udfald afvises leverancen, selv med en solved-dom.
    """
    import json
    import core.runtime.db_agent_contract as c

    conn = _contract_db()[1]
    _indsæt(
        conn,
        asg="asg-noop-cli",
        agent="agent-noop-cli",
        tekst="Triage-rapport: fejlen skyldes ekstern konfiguration, ingen kodeændring.\n\nDÆKNING: leveret",
        run_status="completed",
        provider_status="completed",
        output_payload={
            "status": "completed",
            "total_tool_calls": 4,
            "delivery_verdict": "solved",
            "delivery_action": "integrate",
        },
        tool_calls=0,
    )
    _stub_snapshot(monkeypatch, dict(TOMT_WORKTREE, worktree_id="wt-noop-cli"))

    c.settle_agent_status(agent_id="agent-noop-cli", registry_status="completed")

    a = conn.execute(
        "SELECT status, outcome_json FROM agent_assignments WHERE assignment_id='asg-noop-cli'"
    ).fetchone()
    assert a["status"] == "failed", (
        f"payload-tælling uden bekræftede kald blev {a['status']!r} — den er ikke en leverance"
    )
    udfald = json.loads(a["outcome_json"] or "{}")
    assert udfald.get("error_code") == "AGENT_NO_WRITE", f"uventet fejlkode: {udfald!r}"


def test_agent_der_doede_uden_svar_er_stadig_failed(isolated_runtime, monkeypatch):
    """Vej (b1): agent der døde uden svar (registry=failed, tom besked) → stadig failed."""
    import core.runtime.db_agent_contract as c

    conn = _contract_db()[1]
    _indsæt(
        conn,
        asg="asg-doed",
        agent="agent-doed",
        tekst="",
        run_status="failed",
        provider_status="failed",
        registry_status="failed",
        tool_calls=2,
    )
    _stub_snapshot(monkeypatch, dict(TOMT_WORKTREE, worktree_id="wt-doed"))

    c.settle_agent_status(agent_id="agent-doed", registry_status="failed")

    a = conn.execute(
        "SELECT status FROM agent_assignments WHERE assignment_id='asg-doed'"
    ).fetchone()
    assert a["status"] == "failed", f"død agent uden svar blev {a['status']!r}"


def test_completed_uden_svar_er_stadig_agent_no_write(isolated_runtime, monkeypatch):
    """Vej (b2): selv hvis registry melder completed + værktøjskald, må tomt svar stadig fejle."""
    import json
    import core.runtime.db_agent_contract as c

    conn = _contract_db()[1]
    _indsæt(
        conn,
        asg="asg-tomt-svar",
        agent="agent-tomt-svar",
        tekst="",
        run_status="completed",
        provider_status="completed",
        tool_calls=2,
    )
    _stub_snapshot(monkeypatch, dict(TOMT_WORKTREE, worktree_id="wt-tomt-svar"))

    c.settle_agent_status(agent_id="agent-tomt-svar", registry_status="completed")

    a = conn.execute(
        "SELECT status, outcome_json FROM agent_assignments WHERE assignment_id='asg-tomt-svar'"
    ).fetchone()
    assert a["status"] == "failed"
    udfald = json.loads(a["outcome_json"] or "{}")
    assert udfald.get("error_code") == "AGENT_NO_WRITE", f"udfaldet bar {udfald!r}"


def test_agent_der_gik_i_staa_med_arbejdsintention_er_stadig_agent_no_write(
    isolated_runtime, monkeypatch
):
    """Vej (b3): 0-diff agent der sluttede midt i undersøgelsen ('Lad os tjekke ...') → AGENT_NO_WRITE."""
    import json
    import core.runtime.db_agent_contract as c

    conn = _contract_db()[1]
    _indsæt(
        conn,
        asg="asg-staa",
        agent="agent-staa",
        tekst="Jeg har læst db_agent_contract.py. Lad os tjekke testene nu.",
        run_status="completed",
        provider_status="completed",
        tool_calls=3,
    )
    _stub_snapshot(monkeypatch, dict(TOMT_WORKTREE, worktree_id="wt-staa"))

    c.settle_agent_status(agent_id="agent-staa", registry_status="completed")

    a = conn.execute(
        "SELECT status, outcome_json FROM agent_assignments WHERE assignment_id='asg-staa'"
    ).fetchone()
    assert a["status"] == "failed"
    udfald = json.loads(a["outcome_json"] or "{}")
    assert udfald.get("error_code") == "AGENT_NO_WRITE", f"udfaldet bar {udfald!r}"


def test_noop_afvist_naar_delivery_verdict_er_partial(isolated_runtime, monkeypatch):
    """Vej (b4): 0-diff med partial-dom fra leverance-dommeren → stadig AGENT_NO_WRITE."""
    import json
    import core.runtime.db_agent_contract as c

    conn = _contract_db()[1]
    _indsæt(
        conn,
        asg="asg-partial",
        agent="agent-partial",
        tekst=NOOP_KONKLUSION,
        run_status="completed",
        provider_status="completed",
        output_payload={
            "status": "completed",
            "total_tool_calls": 4,
            "delivery_verdict": "partial",
            "delivery_action": "continue",
        },
        tool_calls=4,
    )
    _stub_snapshot(monkeypatch, dict(TOMT_WORKTREE, worktree_id="wt-partial"))

    c.settle_agent_status(agent_id="agent-partial", registry_status="completed")

    a = conn.execute(
        "SELECT status, outcome_json FROM agent_assignments WHERE assignment_id='asg-partial'"
    ).fetchone()
    assert a["status"] == "failed"
    udfald = json.loads(a["outcome_json"] or "{}")
    assert udfald.get("error_code") == "AGENT_NO_WRITE", f"udfaldet bar {udfald!r}"


def _kør_noop(isolated_runtime, monkeypatch, asg, *, reason, tekst=None, tool_calls=3):
    import json
    import core.runtime.db_agent_contract as c

    conn = _contract_db()[1]
    _indsæt(
        conn, asg=asg, agent=f"agent-{asg}", tekst=tekst or NOOP_KONKLUSION,
        run_status="completed", provider_status="completed",
        output_payload={"status": "completed", "delivery_verdict": "unverifiable",
                        "delivery_action": "investigate", "delivery_reason": reason},
        tool_calls=tool_calls,
    )
    _stub_snapshot(monkeypatch, dict(TOMT_WORKTREE, worktree_id=f"wt-{asg}"))
    c.settle_agent_status(agent_id=f"agent-{asg}", registry_status="completed")
    a = conn.execute("SELECT status, outcome_json FROM agent_assignments "
                     "WHERE assignment_id=?", (asg,)).fetchone()
    return a["status"], json.loads(a["outcome_json"] or "{}")


@pytest.mark.parametrize("reason", ["judge_unavailable", "judge_empty", "judge_unparsed"])
def test_unverifiable_judge_udfald_er_ikke_agent_no_write(isolated_runtime, monkeypatch, reason):
    """Dommeren kunne ikke kaldes + fuld leverance + bekræftet værktøjskald:
    IKKE failed. Udfaldet er completed og bærer delivery_unverified."""
    status, udfald = _kør_noop(isolated_runtime, monkeypatch, f"asg-ju-{reason}", reason=reason)
    assert status == "completed", udfald
    assert not udfald.get("error_code")
    assert udfald.get("delivery_unverified") is True
    assert udfald.get("delivery_reason") == reason


def test_unverifiable_mandate_truncated_er_stadig_agent_no_write(isolated_runtime, monkeypatch):
    status, udfald = _kør_noop(isolated_runtime, monkeypatch, "asg-mt", reason="mandate_truncated")
    assert status == "failed"
    assert udfald.get("error_code") == "AGENT_NO_WRITE"


def test_unverifiable_judge_unavailable_uden_vaerktoejskald_er_agent_no_write(
    isolated_runtime, monkeypatch
):
    status, udfald = _kør_noop(isolated_runtime, monkeypatch, "asg-ju0",
                               reason="judge_unavailable", tool_calls=0)
    assert status == "failed"
    assert udfald.get("error_code") == "AGENT_NO_WRITE"  # intet bekræftet kald: ægte afvisning


def test_unverifiable_judge_unavailable_med_ufuldstaendig_eller_intention_afvises(
    isolated_runtime, monkeypatch
):
    for i, tekst in enumerate(["Delvist undersøgt.\n\nUFULDSTÆNDIG: mangler resten",
                               "Jeg har læst filen. Lad os tjekke testene nu."]):
        status, udfald = _kør_noop(isolated_runtime, monkeypatch, f"asg-ux{i}",
                                   reason="judge_unavailable", tekst=tekst)
        assert status == "failed", tekst
        assert udfald.get("error_code") == "AGENT_NO_WRITE"


def test_judge_delivery_giver_judge_unavailable_naar_modellen_kaster(monkeypatch):
    from core.services import delivery_verdict as dv

    monkeypatch.setattr(dv, "judge_provider_is_free", lambda: True)
    monkeypatch.setattr(dv, "_prompt", lambda e: "p")

    def _kast(*a, **k):
        raise TimeoutError("nede")

    monkeypatch.setattr(dv, "_call_judge_model", _kast)
    dom = dv.judge_delivery({})
    assert dom["verdict"] == dv.UNVERIFIABLE
    assert dom["reason"] == "judge_unavailable"
    assert dom["error"] == "TimeoutError"
    assert dom["reason"] in dv.TRANSIENT_UNVERIFIABLE_REASONS
