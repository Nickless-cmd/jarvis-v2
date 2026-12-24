"""Ejer-filtrerede agent-opslag skal finde rækker under begge identitetsformer.

Målt 24/12-2026: samme bruger stod under det kanoniske id i nogle rækker og det
eksterne (Discord-)id i andre. Opslag der sammenlignede ``owner_user_id`` raat
svarede «ukendt builder-assignment» (review) og «intet worktree for denne ejer»
(integrate) for arbejde der fandtes. Reglen er den samme som ``db_inbox_alias``:
præcist match først, og de verificerede aliaser kun når det går tomt.
"""
from __future__ import annotations

from datetime import UTC, datetime

import pytest

KANONISK = "bruger-kanonisk"
EKSTERN = "1246415163603816499"
FREMMED = "bruger-fremmed"


@pytest.fixture
def aliaser(isolated_runtime, monkeypatch):
    """Kanonisk og ekstern er samme bruger — verificeret alias-par."""
    from core.identity import session_access

    def _slå_op(uid: str) -> tuple[str, ...]:
        if str(uid) in (KANONISK, EKSTERN):
            return tuple(sorted({KANONISK, EKSTERN}))
        return (str(uid),)

    monkeypatch.setattr(session_access, "identitetsaliaser_for_bruger", _slå_op)


def _assignment(assignment_id: str, ejer: str, agent_id: str = "agent-x") -> None:
    from core.runtime import db_agent_contract as c

    now = datetime.now(UTC).isoformat()
    conn = c._conn()
    conn.execute(
        "INSERT INTO agent_assignments (assignment_id, agent_id, owner_user_id, origin_session_id, "
        "goal, status, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?)",
        (assignment_id, agent_id, ejer, "chat-1", "opgave", "completed", now, now))
    conn.commit()


def _worktree(assignment_id: str, ejer: str) -> None:
    from core.runtime import db_agent_contract as c
    from core.services import agent_worktrees as wtm

    now = datetime.now(UTC).isoformat()
    conn = c._conn()
    wtm.ensure_worktree_tables(conn)
    conn.execute(
        "INSERT INTO agent_worktrees (worktree_id, assignment_id, agent_id, owner_user_id, repo_path, "
        "base_commit, branch, path, status, created_at, updated_at) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (f"wt-{assignment_id}", assignment_id, "agent-x", ejer, "/tmp/repo", "abc123",
         f"agent/{assignment_id}", "/tmp/wt", "retained", now, now))
    conn.commit()


def _artifact(assignment_id: str, ejer: str, run_id: str = "run-1") -> None:
    from core.runtime import db_agent_artifacts as art

    art.ensure_artifact_tables(art._conn())
    art.write_artifact(agent_id="agent-x", run_id=run_id, name="changes.json",
                       data='{"files":["x"]}', assignment_id=assignment_id, owner_user_id=ejer)


def test_ejer_former_ukendt_giver_kun_eget_id(isolated_runtime) -> None:
    from core.runtime.db_agent_contract import ejer_former

    assert ejer_former("ukendt-bruger") == ("ukendt-bruger",)
    assert ejer_former("") == ()


def test_get_assignment_finder_raekken_under_alias(aliaser) -> None:
    from core.runtime import db_agent_contract as c

    _assignment("asg-alias", EKSTERN)
    assert c.get_assignment(assignment_id="asg-alias", owner_user_id=KANONISK) is not None
    assert c.get_assignment(assignment_id="asg-alias", owner_user_id=EKSTERN) is not None
    assert c.get_assignment(assignment_id="asg-alias", owner_user_id=FREMMED) is None


def test_worktree_opslag_finder_raekken_under_alias(aliaser) -> None:
    from core.services import agent_worktrees as wtm

    _worktree("asg-wt", EKSTERN)
    assert wtm.get_for_assignment(owner_user_id=KANONISK, assignment_id="asg-wt") is not None
    assert wtm.get_for_assignment(owner_user_id=FREMMED, assignment_id="asg-wt") is None


def test_artefakt_laesning_finder_raekken_under_alias(aliaser) -> None:
    from core.runtime import db_agent_artifacts as art

    _artifact("asg-art", EKSTERN)
    got = art.read_artifact(owner_user_id=KANONISK, ref="run-1/changes.json")
    assert got["status"] == "ok" and '"x"' in got["content"]
    assert art.read_artifact(owner_user_id=FREMMED, ref="run-1/changes.json")["status"] == "NOT_FOUND"


def test_council_read_finder_artefaktet_under_alias(aliaser) -> None:
    from core.services import agent_council as A

    _artifact("asg-read", EKSTERN)
    indhold, sha = A._read(KANONISK, "asg-read", "changes.json", 1000, run_id="run-1")
    assert indhold and sha


def test_uden_alias_er_opslaget_stadig_strengt(isolated_runtime) -> None:
    """Uden verificeret alias maa en fremmed ejer aldrig matche."""
    from core.runtime import db_agent_contract as c

    _assignment("asg-streng", EKSTERN)
    assert c.get_assignment(assignment_id="asg-streng", owner_user_id=FREMMED) is None
    assert c.get_assignment(assignment_id="asg-streng", owner_user_id=KANONISK) is None


def test_record_review_accepterer_alias_ejer(aliaser, monkeypatch) -> None:
    from core.services import agent_integration as ai
    from core.services import agent_integration_policy as pol

    _assignment("asg-b", EKSTERN, agent_id="agent-byg")
    _assignment("asg-r", KANONISK, agent_id="agent-rev")
    monkeypatch.setattr(ai, "_retained_worktree", lambda o, a: {"path": "/tmp", "status": "retained"})
    monkeypatch.setattr(ai, "_snapshot", lambda wt: {"diff_sha256": "x"})
    out = pol.record_review(owner_user_id=KANONISK, builder_assignment_id="asg-b",
                            reviewer_assignment_id="asg-r", verdict="approved")
    assert out.get("code") != "INVALID_SCOPE"
