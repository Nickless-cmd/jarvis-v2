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

NU = "2026-12-02T22:00:00+00:00"
LEVERANCE = "Jeg har rettet fejlen i koden og kørt testene: 14 grønne.\n\nDÆKNING: 2"


def _contract_db():
    import core.runtime.db_agent_contract as c
    from core.runtime.db_agent_runtime import _ensure_agent_runtime_tables

    conn = c.connect()
    c.ensure_agent_contract_tables(conn)
    _ensure_agent_runtime_tables(conn)
    return c, conn


def _indsæt(conn, *, asg: str, agent: str, tekst: str = LEVERANCE) -> None:
    conn.execute(
        "INSERT INTO agent_assignments (assignment_id, agent_id, owner_user_id, "
        "origin_session_id, goal, status, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?)",
        (asg, agent, "owner", "sess", "goal", "active", NU, NU))
    conn.execute(
        "INSERT INTO agent_registry (agent_id, status, role, goal, provider, model, "
        "persistent, last_error, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
        (agent, "completed", "executor", "goal", "agy-cli", "default", 0, "", NU, NU))
    conn.execute(
        "INSERT INTO agent_runs (run_id, agent_id, status, created_at, updated_at, "
        "assignment_id, error_code, error_phase) VALUES (?,?,?,?,?,?,?,?)",
        (f"run-{asg}", agent, "completed", NU, NU, asg, "", ""))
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
