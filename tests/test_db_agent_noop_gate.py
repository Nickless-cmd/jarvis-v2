"""No-op-porten kræver en POSITIV dom, bekræftet værktøjsudfald og ét run.

Adversarial review af 309a680 (nxm_160cd4879a0d49a6a4ef): porten var en negativ
liste — «ingen dom», fejlede værktøjskald og et andet runs tekst gav alle
``completed``.
"""

from __future__ import annotations

import json

import pytest

NU = "2026-12-09T20:00:00+00:00"
SENERE = "2026-12-09T21:00:00+00:00"
BACKENDS = ("claude-cli", "agy-cli", "codex-cli", "copilot-premium")
CLI = BACKENDS[:3]
KONKLUSION = ("Rettelsen ligger allerede på HEAD (commit abc1234). Ingen kodeændring "
              "nødvendig.\n\nDÆKNING: leveret")
SOLVED = {"status": "completed", "delivery_verdict": "solved", "delivery_action": "integrate"}
TOMT = {"worktree_id": "wt", "branch": "b", "base_commit": "abc", "artifacts": {},
        "errors": [], "files": 0, "commits": 0, "diff_bytes": 0}


@pytest.fixture
def porten(isolated_runtime, monkeypatch):
    import core.runtime.db_agent_contract as c
    from core.runtime.db_agent_runtime import _ensure_agent_runtime_tables
    from core.services import agent_worktrees, delivery_verdict

    conn = c.connect()
    c.ensure_agent_contract_tables(conn)
    _ensure_agent_runtime_tables(conn)
    monkeypatch.setattr(agent_worktrees, "snapshot_for_assignment",
                        lambda *, assignment_id: dict(TOMT))
    dommer: list[dict] = []
    svar = {"verdict": "unverifiable", "action": "investigate", "reason": "mandate_truncated"}

    def _judge(evidence, **_kw):
        dommer.append(evidence)
        return dict(svar)

    monkeypatch.setattr(delivery_verdict, "judge_delivery", _judge)
    return Porten(c, conn, dommer, svar)


class Porten:
    def __init__(self, c, conn, dommer, svar):
        self.c, self.conn, self.dommer, self.svar = c, conn, dommer, svar

    def assignment(self, backend, asg="asg-1", agent="agent-1"):
        self.conn.execute(
            "INSERT INTO agent_assignments (assignment_id, agent_id, owner_user_id, "
            "origin_session_id, goal, status, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?)",
            (asg, agent, "owner", "sess", "Undersøg om fejlen er rettet", "active", NU, NU))
        self.conn.execute(
            "INSERT OR IGNORE INTO agent_registry (agent_id, status, role, goal, provider, "
            "model, persistent, last_error, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (agent, "completed", "executor", "g", backend, "default", 0, "", NU, NU))
        self.conn.commit()

    def run(self, run_id, *, payload, kald=("ok",), tekst=KONKLUSION, asg="asg-1",
            agent="agent-1", attempt=1, status="completed", naar=NU, kind="result"):
        raa = payload if isinstance(payload, str) else json.dumps(payload)
        self.conn.execute(
            "INSERT INTO agent_runs (run_id, agent_id, status, created_at, updated_at, "
            "assignment_id, attempt_no, provider_status, output_payload_json) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            (run_id, agent, status, naar, naar, asg, attempt, "completed", raa))
        for i, udfald in enumerate(kald):
            self.conn.execute(
                "INSERT INTO agent_tool_calls (tool_call_id, run_id, agent_id, tool_name, "
                "status, created_at) VALUES (?,?,?,?,?,?)",
                (f"{run_id}-{i}", run_id, agent, "read_file", udfald, naar))
        if tekst:
            self.besked(f"msg-{run_id}", run_id, tekst, kind=kind, agent=agent, naar=naar)
        self.conn.commit()

    def besked(self, mid, run_id, tekst, *, kind="result", agent="agent-1", naar=NU):
        self.conn.execute(
            "INSERT INTO agent_messages (message_id, thread_id, run_id, agent_id, direction, "
            "role, content, kind, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
            (mid, "th", run_id, agent, "agent->jarvis", "assistant", tekst, kind, naar))
        self.conn.commit()

    def settle(self, asg="asg-1", agent="agent-1"):
        self.c.settle_agent_status(agent_id=agent, registry_status="completed")
        a = self.conn.execute("SELECT status, outcome_json FROM agent_assignments "
                              "WHERE assignment_id=?", (asg,)).fetchone()
        return a["status"], json.loads(a["outcome_json"] or "{}")


# --- P1: værktøjsudfald (spec 1-5, 18-20) ------------------------------------

@pytest.mark.parametrize("backend", BACKENDS)
@pytest.mark.parametrize("kald", [("error", "error"), ("unknown",), ("queued", "running")])
def test_kald_uden_bekraeftet_succes_baerer_ikke_en_noop(porten, backend, kald):
    porten.assignment(backend)
    porten.run("run-1", payload=SOLVED, kald=kald)
    assert porten.settle()[0] == "failed"


@pytest.mark.parametrize("backend", BACKENDS)
def test_payload_taelling_alene_er_ikke_et_udfald(porten, backend):
    porten.assignment(backend)
    porten.run("run-1", payload=dict(SOLVED, total_tool_calls=7, tool_calls=7), kald=())
    assert porten.settle()[0] == "failed"


@pytest.mark.parametrize("backend", BACKENDS)
def test_fejl_efterfulgt_af_succes_er_legitimt(porten, backend):
    porten.assignment(backend)
    porten.run("run-1", payload=SOLVED, kald=("error", "ok"))
    assert porten.settle()[0] == "completed"


# --- P1: positiv dom (spec 7-12) ---------------------------------------------

@pytest.mark.parametrize("backend", BACKENDS)
@pytest.mark.parametrize("dom", [
    {},
    {"delivery_verdict": "unverifiable", "delivery_action": "investigate"},
    {"delivery_verdict": "insufficient_evidence", "delivery_action": "investigate"},
    {"delivery_verdict": "maybe", "delivery_action": "integrate"},
    {"delivery_verdict": "solved", "delivery_action": "shrug"},
    {"delivery_verdict": "solved", "delivery_action": "reject"},
    {"delivery_verdict": "solved"},
])
def test_kun_solved_integrate_er_en_godkendelse(porten, backend, dom):
    porten.assignment(backend)
    porten.run("run-1", payload=dict(dom, status="completed"))
    status, udfald = porten.settle()
    assert status == "failed"
    assert udfald["error_code"] == "AGENT_NO_WRITE"


@pytest.mark.parametrize("backend", BACKENDS)
def test_korrupt_payload_er_ikke_en_godkendelse(porten, backend):
    porten.assignment(backend)
    porten.run("run-1", payload="{ikke json")
    porten.svar.update(verdict="solved", action="integrate")
    assert porten.settle()[0] == "failed"
    assert porten.dommer == []


# --- P1: ét run (spec 13-17, 27) ---------------------------------------------

def test_tidligere_runs_tekst_baerer_ikke_det_sidste_run(porten):
    porten.assignment("claude-cli")
    porten.run("run-a", payload=SOLVED)
    porten.run("run-b", payload=SOLVED, tekst="", attempt=2, naar=SENERE)
    assert porten.settle()[0] == "failed"


def test_gammel_failure_forurener_ikke_nyt_resultat(porten):
    porten.assignment("claude-cli")
    porten.run("run-a", payload={}, tekst="UFULDSTÆNDIG (1) — agentens tekst:\ngammel",
               kind="failure", status="failed")
    porten.run("run-b", payload=SOLVED, attempt=2, naar=SENERE)
    status, udfald = porten.settle()
    assert status == "completed"
    assert "UFULDSTÆNDIG" not in udfald["summary"]
    assert udfald["last_run_id"] == "run-b"


def test_tidligere_assignment_med_samme_agent_arves_ikke(porten):
    porten.assignment("claude-cli", asg="asg-gammel")
    porten.run("run-gammel", payload=SOLVED, asg="asg-gammel")
    porten.conn.execute("UPDATE agent_assignments SET status='completed' "
                        "WHERE assignment_id='asg-gammel'")
    porten.assignment("claude-cli")
    porten.run("run-ny", payload=SOLVED, tekst="", naar=SENERE)
    status, udfald = porten.settle()
    assert status == "failed"
    assert udfald["summary"] == ""


def test_besked_uden_run_proveniens_baerer_ikke_det_sidste_run(porten):
    porten.assignment("claude-cli")
    porten.besked("msg-legacy", "", KONKLUSION)
    porten.run("run-ny", payload=SOLVED, tekst="", naar=SENERE)
    status, udfald = porten.settle()
    assert status == "failed"
    assert udfald["summary"] == ""


def test_nyt_run_foer_terminalisering_overtager_ikke(porten, monkeypatch):
    """Et run oprettet efter snapshottet må ikke få dommen skrevet i sit navn."""
    from core.services import agent_worktrees

    porten.assignment("claude-cli")
    porten.run("run-a", payload=SOLVED)

    def _snapshot(*, assignment_id):
        porten.run("run-b", payload={}, tekst="", attempt=2, naar=SENERE, status="running")
        return dict(TOMT)

    monkeypatch.setattr(agent_worktrees, "snapshot_for_assignment", _snapshot)
    porten.c.settle_agent_status(agent_id="agent-1", registry_status="completed")
    a = porten.conn.execute("SELECT status FROM agent_assignments").fetchone()
    assert a["status"] == "active"
    assert porten.conn.execute("SELECT COUNT(*) FROM agent_result_outbox").fetchone()[0] == 0


def test_sidste_run_fejlet_efter_tidligere_succes(porten):
    porten.assignment("claude-cli")
    porten.run("run-a", payload=SOLVED)
    porten.run("run-b", payload={}, attempt=2, naar=SENERE, status="failed")
    assert porten.settle()[0] == "failed"


def test_gentagen_settlement_er_idempotent(porten):
    porten.assignment("copilot-premium")
    porten.run("run-1", payload={})
    porten.svar.update(verdict="solved", action="integrate")
    assert porten.settle()[0] == "completed"
    assert porten.settle()[0] == "completed"
    assert len(porten.dommer) == 1
    assert porten.conn.execute("SELECT COUNT(*) FROM agent_result_outbox").fetchone()[0] == 1


# --- native: eksisterende dommer, kun når der ingen dom er (spec 21) ----------

def test_native_noop_doemmes_af_den_eksisterende_dommer(porten):
    porten.assignment("copilot-premium")
    porten.run("run-1", payload={"status": "completed"})
    porten.svar.update(verdict="solved", action="integrate", reason="på HEAD")
    status, udfald = porten.settle()
    assert status == "completed"
    assert udfald["delivery_verdict"] == "solved"
    assert len(porten.dommer) == 1
    assert "Undersøg om fejlen er rettet" in porten.dommer[0]["mandate"]


@pytest.mark.parametrize("backend", CLI)
def test_cli_dom_doemmes_ikke_to_gange(porten, backend):
    porten.assignment(backend)
    porten.run("run-1", payload={"delivery_verdict": "unverifiable",
                                 "delivery_action": "investigate"})
    porten.svar.update(verdict="solved", action="integrate")
    assert porten.settle()[0] == "failed"
    assert porten.dommer == []


# --- de fem legitime 0-diff-leverancer (4 no-op + 1 triage, 9/12) ------------

# (assignment, backend, målte udfald i produktionens agent_tool_calls)
FEM = [
    ("asg-4d34c54366cd4f0a", "claude-cli", ("ok",) * 17),                       # triage
    ("asg-9e060aaf9a454259", "agy-cli", ("ok",) * 9 + ("unknown",) * 9),
    ("asg-008b9b8423ef4a8a", "claude-cli", ("ok",) * 11),
    ("asg-10b691af4db645e1", "claude-cli", ("ok",) * 6 + ("error", "unknown")),
    ("asg-0061bff7d0244dbd", "claude-cli", ("ok",) * 12 + ("error",) * 3 + ("unknown",) * 3),
]


@pytest.mark.parametrize("asg,backend,kald", FEM, ids=[f[0] for f in FEM])
def test_de_fem_bestaar_naar_dommeren_siger_solved(porten, asg, backend, kald):
    porten.assignment(backend, asg=asg)
    porten.run("run-1", payload=SOLVED, kald=kald, asg=asg)
    assert porten.settle(asg=asg)[0] == "completed"


@pytest.mark.parametrize("backend", [b for b in BACKENDS if b not in CLI])
def test_native_run_hvor_dommeren_er_utilgaengelig_mangler_positiv_dom(porten, backend):
    porten.assignment(backend)
    porten.run("run-1", payload={"status": "completed"})
    porten.svar.update(verdict="unverifiable", action="investigate", reason="judge_unavailable")
    # utilgængelig dommer er ikke et agent-svigt: completed (delivery_unverified)
    assert porten.settle()[0] == "completed"
