"""Fase E: dommen skal styre udfaldet — ikke bare være et felt.

Hvorfor filen findes
--------------------
`delivery_action` blev sat på CLI-resultatet, men havde nul produktions-
forbrugere: dommen var ren information på et run der gik videre uanset hvad.
Det er præcis fejlformen ved `resume_deferred`, som Bjørn afviste 6/12-2026.

`_delivery_verdict_outcome` er forbrugeren. Testene her fæstner hver gren:

  reject      -> runnet lukkes som ``declined`` (leverancen er ikke løst)
  integrate   -> den EKSISTERENDE integrationskontrol anmodes
  investigate -> Centralen får et signal Jarvis kan se
  continue    -> feedbacken bæres i payloaden; udfaldet ændres ikke

Og den vigtigste: en dom der fejler må ALDRIG vælte et run der ellers
sluttede. En observatør må ikke kunne vælte det den observerer.
"""

from __future__ import annotations


def test_reject_lukker_runnet_som_declined():
    """En leverance der ikke løste opgaven må ikke stå som `completed`."""
    from core.services import agent_runtime_spawn as s

    status, kode, fase = s._delivery_verdict_outcome(
        "a1", {"delivery_action": "reject", "delivery_verdict": "not_solved"}
    )
    assert status == "declined"
    assert kode == "DELIVERY_NOT_SOLVED"
    assert fase == "delivery"


def test_integrate_anmoder_den_eksisterende_kontrol(monkeypatch):
    """`solved` skal gå videre til integrationskontrollen — ikke merges selv."""
    from core.runtime import db_agent_contract as dc
    from core.services import agent_integration as ai
    from core.services import agent_runtime_spawn as s

    kaldt: dict = {}
    monkeypatch.setattr(
        ai, "request_integration",
        lambda **k: kaldt.update(k) or {"status": "approval_requested"},
    )
    monkeypatch.setattr(
        dc, "open_assignment_for_agent",
        lambda aid: {"assignment_id": "asg-1", "owner_user_id": "bjorn",
                     "origin_session_id": "sess-9"},
    )

    status, kode, fase = s._delivery_verdict_outcome("a1", {"delivery_action": "integrate"})
    assert (status, kode, fase) == ("", "", "")
    assert kaldt["assignment_id"] == "asg-1", kaldt
    assert kaldt["owner_user_id"] == "bjorn", kaldt
    assert kaldt["origin_session_id"] == "sess-9", kaldt


def test_integrate_fejl_vaelter_ikke_runnet(monkeypatch):
    """Et læsende run har intet worktree — anmodningen kaster, runnet må ikke."""
    from core.runtime import db_agent_contract as dc
    from core.services import agent_integration as ai
    from core.services import agent_runtime_spawn as s

    def _kast(**k):
        raise RuntimeError("agenten har ikke aendret noget at integrere")

    monkeypatch.setattr(ai, "request_integration", _kast)
    monkeypatch.setattr(dc, "open_assignment_for_agent", lambda aid: {"assignment_id": "asg-1"})

    assert s._delivery_verdict_outcome("a1", {"delivery_action": "integrate"}) == ("", "", "")


def test_investigate_sender_signal_til_centralen(monkeypatch):
    """`unverifiable` er hverken ja eller nej — Jarvis skal kunne se den."""
    from core.services import agent_runtime_spawn as s
    import core.services.central_core as cc

    fanget: dict = {}

    class _C:
        def observe(self, payload):
            fanget.update(payload)

    monkeypatch.setattr(cc, "central", lambda: _C())

    status, kode, fase = s._delivery_verdict_outcome(
        "a1", {"delivery_action": "investigate", "delivery_verdict": "unverifiable",
               "delivery_reason": "sporet kunne ikke læses"},
    )
    assert (status, kode, fase) == ("", "", "")
    assert fanget["nerve"] == "delivery_unverifiable"
    assert fanget["verdict"] == "unverifiable"
    assert fanget["agent_id"] == "a1"


def test_continue_sender_agenten_tilbage_med_feedback(monkeypatch):
    """`partial` skal UDLØSE en fortsættelse — ikke bare bære en note.

    (6/12-2026) Indtil nu blev feedbacken lagt i payloaden og agenten aldrig
    sendt tilbage: en mangelfuld leverance var i praksis en fejlet agent.
    Fortsættelsen genbruger `followup_agent` — nyt assignment, nyt run, samme
    agent-id — frem for en egen gen-dispatch.
    """
    from core.runtime import db_agent_contract as dc
    from core.runtime import db_agent_runtime as dr
    from core.services import agent_contract_service as svc
    from core.services import agent_runtime_spawn as s

    kaldt: dict = {}
    monkeypatch.setattr(
        dc, "open_assignment_for_agent",
        lambda aid: {"assignment_id": "asg-7", "owner_user_id": "bjorn",
                     "origin_session_id": "sess-1", "parent_run_id": "run-0",
                     "goal": "byg X", "expected_result": "X virker"},
    )
    monkeypatch.setattr(dr, "get_agent_registry_entry", lambda aid: {"budget_tokens": 4000})
    monkeypatch.setattr("core.services.agent_delivery_continuation._fortsaettelser_brugt", lambda **k: 0)
    monkeypatch.setattr(
        svc, "followup_agent",
        lambda **k: kaldt.update(k) or {"status": "accepted", "assignment_id": "asg-8"},
    )

    status, kode, fase = s._delivery_verdict_outcome(
        "a1", {"delivery_action": "continue", "delivery_verdict": "partial",
               "delivery_reason": "testen er ikke skrevet"},
    )
    assert (status, kode, fase) == ("", "", ""), "fortsættelsen må ikke lukke runnet"
    assert kaldt["agent_id"] == "a1"
    assert kaldt["operation"] == "delivery_continue"
    assert "testen er ikke skrevet" in kaldt["goal"], kaldt["goal"]
    assert "byg X" in kaldt["goal"], "det oprindelige mandat forsvandt"
    assert kaldt["budget_tokens"] == 4000, "budgetmandatet blev ikke arvet"


def test_continue_har_et_loft_saa_den_ikke_koerer_i_ring(monkeypatch):
    """En dommer der svarer `partial` hver gang må ikke sende agenten i ring."""
    from core.runtime import db_agent_contract as dc
    from core.runtime import db_agent_runtime as dr
    from core.services import agent_contract_service as svc
    from core.services import agent_runtime_spawn as s

    kaldt: list = []
    monkeypatch.setattr(
        dc, "open_assignment_for_agent",
        lambda aid: {"assignment_id": "asg-7", "owner_user_id": "bjorn",
                     "origin_session_id": "sess-1", "goal": "byg X"},
    )
    monkeypatch.setattr(dr, "get_agent_registry_entry", lambda aid: {"budget_tokens": 4000})
    monkeypatch.setattr("core.services.agent_delivery_continuation._fortsaettelser_brugt", lambda **k: s._MAX_DELIVERY_CONTINUATIONS)
    monkeypatch.setattr(svc, "followup_agent", lambda **k: kaldt.append(k) or {"status": "accepted"})

    status, kode, fase = s._delivery_verdict_outcome("a1", {"delivery_action": "continue"})
    assert status == "declined", "loftet blev ikke håndhævet"
    assert kode == "DELIVERY_NOT_SOLVED"
    assert kaldt == [], "der blev startet en fortsættelse efter loftet"


def test_continue_der_ikke_kan_oprettes_lukker_som_ikke_loest(monkeypatch):
    """Kan fortsættelsen ikke oprettes, må runnet ikke se ud som en succes."""
    from core.runtime import db_agent_contract as dc
    from core.runtime import db_agent_runtime as dr
    from core.services import agent_contract_service as svc
    from core.services import agent_runtime_spawn as s

    monkeypatch.setattr(
        dc, "open_assignment_for_agent",
        lambda aid: {"assignment_id": "asg-7", "owner_user_id": "bjorn",
                     "origin_session_id": "sess-1", "goal": "byg X"},
    )
    monkeypatch.setattr(dr, "get_agent_registry_entry", lambda aid: {"budget_tokens": 4000})
    monkeypatch.setattr("core.services.agent_delivery_continuation._fortsaettelser_brugt", lambda **k: 0)
    monkeypatch.setattr(
        svc, "followup_agent",
        lambda **k: {"status": "error", "error_code": "POLICY_DENIED"},
    )

    status, kode, fase = s._delivery_verdict_outcome("a1", {"delivery_action": "continue"})
    assert (status, kode, fase) == ("declined", "DELIVERY_NOT_SOLVED", "delivery")


def test_continue_arver_det_resterende_budget_ikke_loftet(monkeypatch):
    """Fortsættelsen må ikke give ny kvote — kun det der er tilbage.

    (6/12-2026) Første version sendte agentens `budget_tokens` videre, så to
    fortsættelser gav tre gange opgavens kvote. Bjørn bad om at fase G
    verificar at fortsættelsen bevarer det RESTERENDE budget.
    """
    from core.runtime import db_agent_contract as dc
    from core.runtime import db_agent_runtime as dr
    from core.services import agent_contract_service as svc
    from core.services import agent_runtime_spawn as s

    kaldt: dict = {}
    monkeypatch.setattr(
        dc, "open_assignment_for_agent",
        lambda aid: {"assignment_id": "asg-7", "owner_user_id": "bjorn",
                     "origin_session_id": "sess-1", "goal": "byg X"},
    )
    monkeypatch.setattr(
        dr, "get_agent_registry_entry",
        lambda aid: {"budget_tokens": 4000, "tokens_burned": 1500},
    )
    monkeypatch.setattr("core.services.agent_delivery_continuation._fortsaettelser_brugt", lambda **k: 0)
    monkeypatch.setattr(
        svc, "followup_agent",
        lambda **k: kaldt.update(k) or {"status": "accepted"},
    )

    status, _, _ = s._delivery_verdict_outcome("a1", {"delivery_action": "continue"})
    assert (status, kaldt["budget_tokens"]) == ("", 2500), kaldt


def test_continue_med_opbrugt_budget_lukker_som_ikke_loest(monkeypatch):
    """En fortsættelse uden kvote ville starte et run der ikke kan fuldføre."""
    from core.runtime import db_agent_contract as dc
    from core.runtime import db_agent_runtime as dr
    from core.services import agent_contract_service as svc
    from core.services import agent_runtime_spawn as s

    kaldt: list = []
    monkeypatch.setattr(
        dc, "open_assignment_for_agent",
        lambda aid: {"assignment_id": "asg-7", "owner_user_id": "bjorn",
                     "origin_session_id": "sess-1", "goal": "byg X"},
    )
    monkeypatch.setattr(
        dr, "get_agent_registry_entry",
        lambda aid: {"budget_tokens": 4000, "tokens_burned": 4000},
    )
    monkeypatch.setattr("core.services.agent_delivery_continuation._fortsaettelser_brugt", lambda **k: 0)
    monkeypatch.setattr(svc, "followup_agent", lambda **k: kaldt.append(k) or {"status": "accepted"})

    status, kode, fase = s._delivery_verdict_outcome("a1", {"delivery_action": "continue"})
    assert (status, kode, fase) == ("declined", "DELIVERY_NOT_SOLVED", "delivery")
    assert kaldt == [], "der blev startet en fortsættelse uden kvote"


def test_continue_uden_assignment_aendrer_intet(monkeypatch):
    """Uden et assignment findes der ingen opgave at fortsætte."""
    from core.runtime import db_agent_contract as dc
    from core.services import agent_runtime_spawn as s

    monkeypatch.setattr(dc, "open_assignment_for_agent", lambda aid: None)
    status, kode, fase = s._delivery_verdict_outcome("a1", {"delivery_action": "continue"})
    assert (status, kode, fase) == ("declined", "DELIVERY_NOT_SOLVED", "delivery")


def test_uden_dom_aendres_intet():
    """Et run uden dom (legacy/testrute) må ikke ændre udfald."""
    from core.services import agent_runtime_spawn as s

    assert s._delivery_verdict_outcome("a1", {}) == ("", "", "")


def _koer_cli_agent_ende_til_ende(isolated_runtime, monkeypatch, *, dom_fn):
    """Kør hele kæden: spawn -> execute_agent_task -> run_task_cli -> settle -> artefakt/outcome."""
    import io
    import json

    import core.runtime.db_agent_artifacts as art
    import core.runtime.db_agent_contract as c
    from core.services import agent_cli_backend as b
    from core.services import agent_runtime_spawn as s
    from core.services import delivery_verdict as dv

    stream = "\n".join([
        json.dumps({"type": "system", "subtype": "init", "session_id": "sess-e2e"}),
        json.dumps({"type": "result", "subtype": "success", "session_id": "sess-e2e",
                    "result": "Opgaven er gennemført.\n\nDÆKNING: leveret",
                    "usage": {"input_tokens": 12, "output_tokens": 8}}),
    ]) + "\n"

    class _FakeProc:
        def __init__(self, *a, **k):
            self.stdout = io.StringIO(stream)
            self.stderr = io.StringIO("")
            self.returncode = 0
            self.pid = 4242

        def poll(self):
            return 0

        def wait(self, timeout=None):
            return 0

    monkeypatch.setattr(b, "resolve_executable", lambda p: "/usr/bin/claude")
    monkeypatch.setattr(b, "admission_reason", lambda p: "")
    monkeypatch.setattr(b.subprocess, "Popen", _FakeProc)
    monkeypatch.setattr(dv, "delivery_verdict_for_cli_run", dom_fn)
    monkeypatch.setattr(s, "_snapshot_tools", lambda agent: [])

    agent = s.spawn_agent_task(
        role="researcher",
        goal="Verificér at dommen persisteres",
        provider="claude-cli",
        model="sonnet",
        respekter_model=True,
        auto_execute=False,
        context={"user_id": "bjorn", "parent_session_id": "sess-e2e", "parent_run_id": "pr-1"},
    )
    aid = agent["agent_id"]
    s.execute_agent_task(agent_id=aid)

    conn = c._conn()
    asg = conn.execute(
        "SELECT assignment_id, status, outcome_json FROM agent_assignments WHERE agent_id=? "
        "ORDER BY created_at DESC LIMIT 1", (aid,)
    ).fetchone()
    run = conn.execute(
        "SELECT run_id, status, error_code, error_phase, output_payload_json "
        "FROM agent_runs WHERE assignment_id=? ORDER BY attempt_no DESC LIMIT 1",
        (asg["assignment_id"],),
    ).fetchone()
    outbox = conn.execute(
        "SELECT payload_json FROM agent_result_outbox WHERE assignment_id=?",
        (asg["assignment_id"],),
    ).fetchone()
    res_art = art.read_artifact(owner_user_id="bjorn", ref=f"{run['run_id']}/result.json", limit=20_000)
    return {
        "agent_id": aid,
        "assignment": dict(asg),
        "outcome": json.loads(asg["outcome_json"]),
        "run": dict(run),
        "run_payload": json.loads(run["output_payload_json"]),
        "outbox": json.loads(outbox["payload_json"]),
        "result_json": json.loads(res_art["content"]),
        "evidens_record": art.get_artifact_record(run_id=run["run_id"], name="delivery_evidence.json"),
    }


def test_cli_run_persisterer_dom_i_run_artefakt_og_outcome(isolated_runtime, monkeypatch):
    """Ende-til-ende: dommen fra `run_task_cli` skal lande i både run, result.json og outcome_json."""
    out = _koer_cli_agent_ende_til_ende(
        isolated_runtime,
        monkeypatch,
        dom_fn=lambda **k: {
            "verdict": "solved",
            "action": "integrate",
            "reason": "alle krav er opfyldt",
            "evidence": {"provider": "claude-cli", "stream_parsed": True},
        },
    )

    assert out["assignment"]["status"] == "completed"
    for navn, doc in (
        ("agent_runs.output_payload_json", out["run_payload"]),
        ("result.json", out["result_json"]),
        ("agent_assignments.outcome_json", out["outcome"]),
        ("agent_result_outbox.payload_json", out["outbox"]),
    ):
        assert doc.get("delivery_verdict") == "solved", f"{navn} manglede delivery_verdict: {doc!r}"
        assert doc.get("delivery_action") == "integrate", f"{navn} manglede delivery_action: {doc!r}"
        assert doc.get("delivery_reason") == "alle krav er opfyldt", f"{navn} manglede delivery_reason: {doc!r}"
    assert out["evidens_record"] is not None, "delivery_evidence.json blev ikke skrevet"


def test_cli_run_not_solved_lukker_assignment_og_artefakt_som_declined(isolated_runtime, monkeypatch):
    """En `not_solved`-dom må ikke efterlade assignmentet eller result.json som `completed`."""
    out = _koer_cli_agent_ende_til_ende(
        isolated_runtime,
        monkeypatch,
        dom_fn=lambda **k: {
            "verdict": "not_solved",
            "action": "reject",
            "reason": "evidensen modsiger kravet",
            "evidence": {"provider": "claude-cli", "stream_parsed": True},
        },
    )

    assert out["run"]["status"] == "declined"
    assert out["run"]["error_code"] == "DELIVERY_NOT_SOLVED"
    assert out["run"]["error_phase"] == "delivery"
    assert out["assignment"]["status"] == "declined", (
        f"not_solved-assignmentet blev {out['assignment']['status']!r} i stedet for 'declined'"
    )
    for navn, doc in (
        ("result.json", out["result_json"]),
        ("agent_assignments.outcome_json", out["outcome"]),
        ("agent_result_outbox.payload_json", out["outbox"]),
    ):
        assert doc["status"] == "declined", f"{navn} stod som {doc['status']!r}"
        assert doc["error_code"] == "DELIVERY_NOT_SOLVED", f"{navn} manglede fejlkode: {doc!r}"
        assert doc["error_phase"] == "delivery", f"{navn} manglede fase: {doc!r}"
        assert doc.get("delivery_verdict") == "not_solved", f"{navn} manglede verdict: {doc!r}"
        assert doc.get("delivery_action") == "reject", f"{navn} manglede action: {doc!r}"
        assert doc.get("delivery_reason") == "evidensen modsiger kravet", f"{navn} manglede reason: {doc!r}"


def test_dommer_exception_i_run_task_cli_saetter_baade_verdict_og_action(isolated_runtime, monkeypatch):
    """Fejler dommer-blokken med en exception, skal både verdict og action sættes så spawn reagerer."""
    import core.services.central_core as cc

    signaler: list[dict] = []

    class _C:
        def observe(self, payload):
            signaler.append(dict(payload))

    monkeypatch.setattr(cc, "central", lambda: _C())

    def _kast(**k):
        raise RuntimeError("dommer eksploderede")

    out = _koer_cli_agent_ende_til_ende(isolated_runtime, monkeypatch, dom_fn=_kast)

    for navn, doc in (
        ("agent_runs.output_payload_json", out["run_payload"]),
        ("result.json", out["result_json"]),
        ("agent_assignments.outcome_json", out["outcome"]),
    ):
        assert doc.get("delivery_verdict") == "unverifiable", f"{navn}: {doc!r}"
        assert doc.get("delivery_action") == "investigate", f"{navn}: {doc!r}"
    assert any(sig.get("nerve") == "delivery_unverifiable" for sig in signaler), signaler


def test_result_json_uden_dom_bevarer_eksisterende_noegler(isolated_runtime):
    """Negativ kontrol: et run uden dom må ikke få tomme `delivery_*`-nøgler i result.json."""
    import json

    import core.runtime.db_agent_artifacts as art
    import core.runtime.db_agent_contract as c
    from core.runtime.db_agent_runtime import (
        create_agent_message,
        create_agent_registry_entry,
        update_agent_registry_entry,
    )

    create_agent_registry_entry(agent_id="a-uden-dom", role="r", goal="g")
    c.bind_agent_owner(agent_id="a-uden-dom", owner_user_id="bjorn", owner_session_id="s1")
    acc = c.accept_assignment(
        agent_id="a-uden-dom", owner_user_id="bjorn", origin_session_id="s1",
        goal="g", parent_agent_id="jarvis", parent_run_id="pr",
    )
    create_agent_message(
        message_id="m-uden", thread_id="t", agent_id="a-uden-dom",
        direction="agent->jarvis", role="assistant", kind="result", content="færdig",
    )
    update_agent_registry_entry("a-uden-dom", status="completed")

    res = json.loads(
        art.read_artifact(owner_user_id="bjorn", ref=f"{acc['run_id']}/result.json")["content"]
    )
    assert not [k for k in res if k.startswith("delivery_")], res
