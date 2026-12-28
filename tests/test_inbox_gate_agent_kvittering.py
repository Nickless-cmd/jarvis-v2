"""Inbox-værn: muterende værktøjer låses til afsluttede agent-kørsler er kvitteret.

Rigtig sqlite og den ÆGTE kvittering (`agent_contract_projection.acknowledge`),
så beviset for at betingelsen kan opfyldes ikke er en fake.

Rev3: gaten kræver autentificeret code-scope og bundne assignments
(`source_binding_json`), skelner sikkert læsearbejde fra mutationer via
`inbox_gate_effect.applicable_mutation`, og frigives kun af eksplicit
kvittering (`inbox_ack` / `acknowledge`) — ikke model-claim eller bagdør.
"""
from __future__ import annotations

import pytest

from core.services.inbox_gate import evaluer_inbox_mutation
from tests.inbox_admission_support import world  # noqa: F401

A, B = "owner", "other"


@pytest.fixture
def agenter(world, monkeypatch):
    import core.runtime.db_agent_contract as c
    from core.eventbus.bus import event_bus
    from core.identity.workspace_context import reset_context, set_context
    from core.runtime.db_agent_runtime import create_agent_registry_entry
    from core.services import chat_sessions, inbox_binding

    _, _, _, a_code_sid, _, _, _ = world
    monkeypatch.setattr(event_bus, "publish", lambda *a, **k: None)
    monkeypatch.setattr(inbox_binding, "canonical_owner", lambda v: str(v or "").strip())

    # Opret også en rigtig code-session til B (`other`), så B's assignments
    # får ægte `source_binding_json` og bruger-isolation måles mod en gyldig post.
    tok_other = set_context(workspace_name=B, user_id=B, role="member")
    try:
        b_code_sid = chat_sessions.create_chat_session(
            kind="code", workspace_kind="container", workspace_root="/fixture/other-code",
        )["id"]
    finally:
        reset_context(tok_other)

    sessions = {A: a_code_sid, B: b_code_sid}
    roles = {A: "owner", B: "member"}
    token = set_context(workspace_name=A, user_id=A, role="owner", session_id=a_code_sid)

    class H:
        c_ = c
        session_id = a_code_sid

        def opret(self, navn, status="failed", owner=A):
            sid = sessions[owner]
            create_agent_registry_entry(agent_id=navn, role="r", goal="g")
            c.bind_agent_owner(agent_id=navn, owner_user_id=owner, owner_session_id=sid)
            if owner != A:
                tok = set_context(
                    workspace_name=owner, user_id=owner, role=roles[owner], session_id=sid,
                )
            else:
                tok = None
            try:
                asg = c.accept_assignment(
                    agent_id=navn, owner_user_id=owner, origin_session_id=sid,
                    goal="g", parent_agent_id="jarvis", parent_run_id="pr",
                )
            finally:
                if tok is not None:
                    reset_context(tok)
            c.commit_terminal_outcome(
                assignment_id=asg["assignment_id"], status=status, summary="s",
            )
            return asg["assignment_id"]

    try:
        yield H()
    finally:
        reset_context(token)


# Rev3: `applicable_mutation` klassificerer `ls` som sikker læsning (`ikke en mutation`);
# standardkommandoen i hjælperen er derfor en reel mutation (`touch /fixture/x`).
def _bash(bruger=A, navn="bash", kommando="touch /fixture/x"):
    return evaluer_inbox_mutation(bruger, navn, {"command": kommando}, tur="t1")


def test_gate_fyrer_ved_ukvitteret_failed_og_navngiver_id_og_handling(agenter):
    aid = agenter.opret("a1")
    r = _bash()
    assert r["blokeret"] is True
    assert aid in r["poster"]
    assert aid in r["varsel"]
    # Rev3: kvitteringshandlingen i varslet er det native værktøj `inbox_ack(id)`
    # i stedet for HTTP-ruten `/acknowledge`.
    assert "inbox_ack" in r["varsel"]


def test_gate_laaser_ogsaa_en_laeseagtig_bash_kommando(agenter):
    """Rev3-ændring: `applicable_mutation` kører før agent-kvitteringsgaten,
    så sikre read-only shell-kommandoer (`ls`) forbliver tilgængelige til
    inspektion, mens muterende `bash`-kommandoer blokeres."""
    agenter.opret("a1")
    r_read = _bash(kommando="ls")
    assert r_read["blokeret"] is False
    assert r_read["grund"] == "ikke en mutation"
    assert _bash(kommando="touch /fixture/x")["blokeret"] is True


def test_kvittering_aabner_gaten(agenter):
    from core.services import agent_contract_projection as proj
    aid = agenter.opret("a1")
    assert _bash()["blokeret"] is True
    assert proj.acknowledge(A, aid)["acknowledged"] is True
    assert _bash()["blokeret"] is False


def test_kun_den_ukvitterede_bliver_i_beskeden(agenter):
    from core.services import agent_contract_projection as proj
    a1, a2 = agenter.opret("a1"), agenter.opret("a2")
    assert proj.acknowledge(A, a1)["acknowledged"] is True
    r = _bash()
    assert r["blokeret"] is True
    assert r["poster"] == [a2]
    assert a1 not in r["varsel"]


def test_completed_med_accepted_resultat_blokerer_og_kvittering_aabner(agenter):
    from core.services import agent_contract_projection as proj
    aid = agenter.opret("a1", status="completed")
    ds = agenter.c_._conn().execute(
        "SELECT delivery_status FROM agent_result_outbox WHERE assignment_id=?",
        (aid,)).fetchone()["delivery_status"]
    assert ds == "accepted"
    r = _bash()
    assert r["blokeret"] is True and aid in r["varsel"]
    assert proj.acknowledge(A, aid)["acknowledged"] is True
    assert _bash()["blokeret"] is False


def test_claimet_resultat_er_leveret_til_konteksten_og_blokerer_ikke(agenter):
    """Rev3-ændring: model-claim (`claimed_by_model_step`) kvitterer IKKE et
    agent-resultat. Kun eksplicit `inbox_ack(id)` / `acknowledge` frigiver gaten."""
    from core.services import agent_contract_projection as proj

    aid = agenter.opret("a1", status="completed")

    claimed = agenter.c_.claim_pending_results(
        owner_user_id=A, origin_session_id=agenter.session_id,
    )

    assert [row["assignment_id"] for row in claimed] == [aid]
    assert claimed[0]["delivery_status"] == "claimed_by_model_step"
    assert _bash()["blokeret"] is True
    assert proj.acknowledge(A, aid)["acknowledged"] is True
    assert _bash()["blokeret"] is False


def test_failed_uden_kvittering_blokerer_stadig(agenter):
    agenter.opret("a1", status="failed")
    assert _bash()["blokeret"] is True


def test_en_andens_failed_assignment_laaser_ikke(agenter):
    agenter.opret("a1", owner=B)
    assert _bash(bruger=A)["blokeret"] is False


@pytest.mark.parametrize("navn", ["bash_session_run", "bash_session_open",
                                  "operator_bash_session_run"])
def test_bash_session_rammes_ikke(agenter, navn):
    """Rev3-ændring: transport-bagdøren (`grund == 'bagdoer'`) er fjernet, så
    muterende shell-sessioner (`rm -rf x`) blokeres på lige fod med `bash`.
    Sikre læsekommandoer (`ls /fixture`) på shell-sessioner slipper stadig igennem."""
    aid = agenter.opret("a1")
    r = evaluer_inbox_mutation(A, navn, {"command": "rm -rf x"}, tur="t1")
    assert r["blokeret"] is True
    assert aid in r["poster"]
    if navn in ("bash_session_run", "operator_bash_session_run"):
        r_read = evaluer_inbox_mutation(A, navn, {"command": "ls /fixture"}, tur="t1")
        assert r_read["blokeret"] is False


def test_db_fejl_standser_og_logger_grunden(agenter, monkeypatch, caplog):
    import core.services.inbox_gate as g

    def _boom(_):
        raise RuntimeError("db nede")
    monkeypatch.setattr(g, "_ukvitterede_fejlede_agenter", _boom)
    with caplog.at_level("WARNING"):
        r = _bash()
    assert r["blokeret"] is True
    assert "fail-closed" in r["grund"]
    assert "db nede" in caplog.text
    # Rev3: muterende `bash_session_run` er ikke længere en bagdør og fejler også
    # fail-closed; den åbne flugtvej er recovery-værktøjerne (`inbox`, `inbox_ack`)
    # og sikre læsekommandoer (`ls`).
    assert evaluer_inbox_mutation(A, "bash_session_run", {"command": "x"})["blokeret"] is True
    assert evaluer_inbox_mutation(A, "inbox", {})["blokeret"] is False
    assert evaluer_inbox_mutation(A, "inbox_ack", {"id": "asg-1"})["blokeret"] is False
    assert evaluer_inbox_mutation(A, "bash_session_run", {"command": "ls"})["blokeret"] is False


def test_en_agent_koersel_laases_ikke_af_sin_ejers_ukvitterede_resultater(agenter, monkeypatch):
    """Gaten hører til ejerens tur. En worker kan ikke kvittere — og bærer ejerens id.

    Uden undtagelsen ville en færdig agents ukvitterede resultat låse dens endnu
    kørende søskende midt i arbejdet. Patchen rammer den ÆGTE detektor
    (`er_i_agent_koersel`), ikke gaten, så testen beviser at den bliver spurgt.
    """
    import core.runtime.db_agent_lease as lease

    agenter.opret("a1")
    monkeypatch.setattr(lease, "er_i_agent_koersel", lambda: True)

    assert _bash()["blokeret"] is False


def test_uden_for_en_agent_koersel_laaser_det_samme_resultat_stadig(agenter, monkeypatch):
    """Modstykket: undtagelsen må ikke gøre gaten tandløs for ejeren selv."""
    import core.runtime.db_agent_lease as lease

    agenter.opret("a1")
    monkeypatch.setattr(lease, "er_i_agent_koersel", lambda: False)

    assert _bash()["blokeret"] is True
