"""Owner-authorized recovery for integrations that landed without a record.

A recovery is NOT an approval. It is the record of a deviation that the owner
accepted afterwards, and the reference gate may lean on it only for the exact
OID, ref and base it names. These tests assert that boundary: recovery rows are
kept apart from the approval table, consumed once, and never authorize a commit
whose base has moved.

Two corrections from the owner are asserted here, because both were real holes:

1. A typed approval id is not a decision. The id must resolve to a real
   ``kind='integration'`` approval (measured 9/12-2026).
2. A real approval is not necessarily an approval of *this* recovery. The
   approval must have approved the same repository, target ref, base commit and
   diff digest, for the recovery purpose, decided by its own owner — and one
   approval can back at most one recovery.

The approvals below are built through the REAL path (assignment → integration
request → human decision), not typed into the table.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time

import pytest

from core.services.integration_authorization import (
    consume_authorized_commits,
    find_authorization,
    record_authorization,
)
from core.services.integration_recovery import (
    RECOVERY_APPROVAL_KIND,
    RECOVERY_PURPOSE,
    authorize_recovery_mutation,
    consume_recoveries,
    find_recovery,
    record_recovery,
    request_recovery_approval,
    verify_owner_approval,
)

ENV = {
    **os.environ,
    "GIT_AUTHOR_NAME": "t",
    "GIT_AUTHOR_EMAIL": "t@t",
    "GIT_COMMITTER_NAME": "t",
    "GIT_COMMITTER_EMAIL": "t@t",
    "GIT_CONFIG_GLOBAL": "/dev/null",
}
O, S = "bjorn", "s1"


def sh(*a, cwd):
    return subprocess.run(a, cwd=cwd, env=ENV, check=True, capture_output=True, text=True).stdout


def mutate(sql: str, params: tuple = ()) -> int:
    """Run one write on ONE held connection and commit it.

    Measured 9/12-2026: ``appr._conn().execute(...)`` followed by
    ``appr._conn().commit()`` writes nothing — ``_conn()`` goes through
    ``db_core.connect()``, which rolls back an open transaction before handing
    the pooled connection back, so the commit lands on an empty transaction.
    The row must therefore be mutated through a connection held across both
    calls. The ``rowcount`` assertion in every test below is what makes that
    failure impossible to mistake for a passing test.
    """
    import core.runtime.db_agent_approvals as appr

    conn = appr._conn()
    cur = conn.execute(sql, params)
    conn.commit()
    return cur.rowcount


def run_two_db_processes(code: str, db_path: str, *args: str) -> list[str]:
    """Start two real interpreters against the isolated test database at once."""
    start_at = str(time.time() + 0.5)
    processes = [
        subprocess.Popen(
            [sys.executable, "-c", code, db_path, start_at, *args, str(index)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        for index in range(2)
    ]
    outputs: list[str] = []
    for process in processes:
        stdout, stderr = process.communicate(timeout=15)
        assert process.returncode == 0, stderr
        outputs.append(stdout.strip())
    return outputs


@pytest.fixture
def approved(isolated_runtime, monkeypatch, tmp_path):
    """A REAL owner-approved ``kind='integration'`` row, built through the service path."""
    import core.runtime.db_agent_approvals as appr
    import core.runtime.db_agent_contract as c
    import core.services.agent_contract_service as svc
    import core.services.agent_integration as I
    import core.services.agent_worktrees as W
    from core.runtime.db_agent_runtime import create_agent_registry_entry

    ws = tmp_path / "ws"
    repo = ws / "proj"
    repo.mkdir(parents=True)
    sh("git", "init", "-q", "-b", "main", cwd=repo)
    (repo / "a.txt").write_text("linje 1\nlinje 2\nlinje 3\n")
    sh("git", "add", "-A", cwd=repo)
    sh("git", "commit", "-q", "-m", "init", cwd=repo)
    monkeypatch.setenv("JARVIS_AGENT_WORKSPACE_ROOTS", str(ws))
    monkeypatch.setattr("core.identity.owner_resolver.owner_user_id", lambda: "platform-ejer")
    monkeypatch.setattr(svc, "_run_in_background", lambda fn: None)
    svc.set_capability(True, role="owner")

    create_agent_registry_entry(agent_id="a1", role="executor", goal="g")
    c.bind_agent_owner(agent_id="a1", owner_user_id=O, owner_session_id=S)
    acc = c.accept_assignment(
        agent_id="a1", owner_user_id=O, origin_session_id=S, goal="skriv",
        parent_agent_id="jarvis", parent_run_id="pr",
    )
    wt = W.provision(owner_user_id=O, assignment_id=acc["assignment_id"], repo_path=str(repo))
    with open(os.path.join(wt["path"], "a.txt"), "w") as fh:
        fh.write("linje 1\nAGENTENS linje 2\nlinje 3\n")
    c.commit_terminal_outcome(assignment_id=acc["assignment_id"], status="completed")
    W.snapshot_for_assignment(assignment_id=acc["assignment_id"])
    request = I.request_integration(
        owner_user_id=O, origin_session_id=S, assignment_id=acc["assignment_id"]
    )
    svc.decide_approval(
        approval_id=request["approval_id"], decision="approve", actor_user_id=O,
        actor_kind="human", digest=request["args_digest"], note="ok",
    )
    # The RAW row: the binding reads arguments_json, which the client view hides.
    return appr.get(approval_id=request["approval_id"])


@pytest.fixture
def recovery_approved(approved):
    """A separate owner-approved recovery decision for one exact ref mutation."""
    import core.runtime.db_agent_approvals as appr

    args = json.loads(approved["arguments_json"])
    request = request_recovery_approval(
        owner_user_id=O,
        origin_session_id=S,
        assignment_id=approved["assignment_id"],
        repo=args["repo"],
        target_ref=args["target_ref"],
        expected_oid=args["target_commit"],
        base_commit=args["target_commit"],
        target_commit="1" * 40,
        diff_sha256=args["diff_sha256"],
        purpose=RECOVERY_PURPOSE,
    )
    return appr.decide(
        approval_id=request["approval_id"],
        decision="approve",
        actor_user_id=O,
        actor_kind="human",
        digest=request["args_digest"],
        note="recover exactly this mutation",
    )


@pytest.fixture
def rec(recovery_approved):
    """A recovery that names exactly what the recovery approval approved."""
    args = json.loads(recovery_approved["arguments_json"])
    return {
        "recovery_id": "rec-1",
        "approval_id": recovery_approved["approval_id"],
        "repo": args["repo"],
        "target_ref": args["target_ref"],
        "integrate_commit": args["target_commit"],
        "target_commit": args["base_commit"],
        "expected_oid": args["expected_oid"],
        "diff_sha256": args["diff_sha256"],
        "purpose": RECOVERY_PURPOSE,
        "measured_at": "2026-12-09T12:00:00Z",
    }


# ── a typed id is not a decision ──────────────────────────────────────────────


def test_recovery_requires_an_explicit_owner_approval(rec) -> None:
    with pytest.raises(ValueError):
        record_recovery(**{**rec, "approval_id": "  "})


def test_a_typed_id_that_names_no_approval_is_refused(rec) -> None:
    """The exact hole the owner pointed at: a plausible string is not a decision."""
    with pytest.raises(ValueError, match="does not exist in agent_approvals"):
        record_recovery(**{**rec, "approval_id": "appr-20261209-mneiu-recovery"})


# ── a real approval is not necessarily an approval of THIS recovery ───────────


def test_a_pending_approval_cannot_back_a_recovery(recovery_approved, rec) -> None:
    """An approval that was never decided authorizes nothing."""
    rows = mutate(
        "UPDATE agent_approvals SET status='pending', decided_by='' WHERE approval_id=?",
        (recovery_approved["approval_id"],),
    )
    assert rows == 1, "mutationen ramte ingen raekke - testen ville vaere tom"

    with pytest.raises(ValueError, match="only approved can back a recovery"):
        record_recovery(**rec)


def test_a_denied_approval_cannot_back_a_recovery(recovery_approved, rec) -> None:
    rows = mutate(
        "UPDATE agent_approvals SET status='denied' WHERE approval_id=?",
        (recovery_approved["approval_id"],),
    )
    assert rows == 1, "mutationen ramte ingen raekke - testen ville vaere tom"

    with pytest.raises(ValueError, match="only approved can back a recovery"):
        record_recovery(**rec)


def test_a_tool_call_approval_cannot_back_a_recovery(recovery_approved, rec) -> None:
    """A recovery is about an integration; a tool_call approval is a different decision."""
    rows = mutate(
        "UPDATE agent_approvals SET kind='tool_call' WHERE approval_id=?",
        (recovery_approved["approval_id"],),
    )
    assert rows == 1, "mutationen ramte ingen raekke - testen ville vaere tom"

    with pytest.raises(ValueError, match="separate recovery approval"):
        record_recovery(**rec)


def test_an_approval_decided_by_someone_else_cannot_back_a_recovery(recovery_approved, rec) -> None:
    """Verified owner identity: the decision must be the owner's own."""
    rows = mutate(
        "UPDATE agent_approvals SET decided_by='nobody' WHERE approval_id=?",
        (recovery_approved["approval_id"],),
    )
    assert rows == 1

    with pytest.raises(ValueError, match="only the owner's own decision"):
        record_recovery(**rec)


def test_an_approval_without_a_decider_cannot_back_a_recovery(recovery_approved, rec) -> None:
    rows = mutate(
        "UPDATE agent_approvals SET decided_by='' WHERE approval_id=?",
        (recovery_approved["approval_id"],),
    )
    assert rows == 1

    with pytest.raises(ValueError, match="never decided by an owner"):
        record_recovery(**rec)


def test_a_recovery_for_another_purpose_is_refused(rec) -> None:
    """An approval made for another purpose cannot be repurposed into a recovery."""
    with pytest.raises(ValueError, match="cannot be repurposed into a recovery"):
        record_recovery(**{**rec, "purpose": "release-approval"})


def test_recovery_requires_an_explicit_purpose(rec) -> None:
    """A caller default must not manufacture the security purpose."""
    with pytest.raises(TypeError, match="purpose"):
        record_recovery(**{key: value for key, value in rec.items() if key != "purpose"})


def test_recovery_approval_payload_requires_purpose(recovery_approved, rec) -> None:
    payload = json.loads(recovery_approved["arguments_json"])
    payload.pop("purpose")
    rows = mutate(
        "UPDATE agent_approvals SET arguments_json=? WHERE approval_id=?",
        (json.dumps(payload), recovery_approved["approval_id"]),
    )
    assert rows == 1

    with pytest.raises(ValueError, match="authorizes purpose=''"):
        record_recovery(**rec)


def test_recovery_approval_payload_with_wrong_purpose_is_refused(
    recovery_approved, rec
) -> None:
    payload = json.loads(recovery_approved["arguments_json"])
    payload["purpose"] = "normal-integration"
    rows = mutate(
        "UPDATE agent_approvals SET arguments_json=? WHERE approval_id=?",
        (json.dumps(payload), recovery_approved["approval_id"]),
    )
    assert rows == 1

    with pytest.raises(ValueError, match="authorizes purpose='normal-integration'"):
        record_recovery(**rec)


def test_consumed_normal_integration_approval_cannot_back_recovery(approved, rec) -> None:
    """The approval used by the normal merge is not a recovery mandate."""
    rows = mutate(
        "UPDATE agent_approvals SET status='consumed' WHERE approval_id=?",
        (approved["approval_id"],),
    )
    assert rows == 1
    with pytest.raises(ValueError, match="separate recovery approval"):
        record_recovery(**{**rec, "approval_id": approved["approval_id"]})


def test_an_approval_for_another_repository_cannot_back_this_recovery(rec) -> None:
    with pytest.raises(ValueError, match="authorizes repo="):
        record_recovery(**{**rec, "repo": rec["repo"] + "-anden"})


def test_an_approval_for_another_target_ref_cannot_back_this_recovery(rec) -> None:
    with pytest.raises(ValueError, match="authorizes target_ref="):
        record_recovery(**{**rec, "target_ref": "refs/heads/release"})


def test_an_approval_for_another_base_cannot_back_this_recovery(rec) -> None:
    with pytest.raises(ValueError, match="authorizes base_commit="):
        record_recovery(**{**rec, "target_commit": "9" * 40})


def test_an_approval_for_another_diff_cannot_back_this_recovery(rec) -> None:
    with pytest.raises(ValueError, match="authorizes diff_sha256="):
        record_recovery(**{**rec, "diff_sha256": "8" * 64})


def test_one_approval_cannot_back_two_recoveries(rec) -> None:
    """A consumed recovery approval is spent; it cannot authorize a second commit."""
    record_recovery(**rec)

    with pytest.raises(ValueError, match="only approved can back a recovery"):
        record_recovery(
            **{**rec, "recovery_id": "rec-2", "integrate_commit": "2" * 40}
        )


def test_verify_owner_approval_returns_the_real_row(recovery_approved, rec) -> None:
    row = verify_owner_approval(
        approval_id=recovery_approved["approval_id"],
        repo=rec["repo"],
        target_ref=rec["target_ref"],
        expected_oid=rec["expected_oid"],
        base_commit=rec["target_commit"],
        target_commit=rec["integrate_commit"],
        diff_sha256=rec["diff_sha256"],
        purpose=rec["purpose"],
    )

    assert row["kind"] == RECOVERY_APPROVAL_KIND
    assert row["status"] == "approved"
    assert row["decided_by"] == O
    assert row["owner_user_id"] == O


def test_recovery_approval_payload_binds_every_mutation_dimension(
    recovery_approved, rec
) -> None:
    payload = json.loads(recovery_approved["arguments_json"])

    assert recovery_approved["approval_id"].startswith("appr-")
    assert payload == {
        "purpose": RECOVERY_PURPOSE,
        "repo": os.path.realpath(rec["repo"]),
        "target_ref": rec["target_ref"],
        "expected_oid": rec["expected_oid"],
        "base_commit": rec["target_commit"],
        "target_commit": rec["integrate_commit"],
        "diff_sha256": rec["diff_sha256"],
    }


# ── the row itself ────────────────────────────────────────────────────────────


def test_recorded_recovery_is_found_with_exact_values(rec) -> None:
    stored = record_recovery(**rec)

    assert stored["approval_id"] == rec["approval_id"]
    assert stored["integrate_commit"] == rec["integrate_commit"]
    assert stored["target_commit"] == rec["target_commit"]
    assert stored["diff_sha256"] == rec["diff_sha256"]
    assert stored["measured_at"] == rec["measured_at"]
    assert stored["purpose"] == RECOVERY_PURPOSE
    assert stored["consumed_at"] is None
    assert find_recovery(
        repo=rec["repo"],
        target_ref=rec["target_ref"],
        integrate_commit=rec["integrate_commit"],
    ) is not None


def test_a_recovery_is_not_an_approval_record(rec) -> None:
    record_recovery(**rec)

    assert find_authorization(
        repo=rec["repo"],
        target_ref=rec["target_ref"],
        integrate_commit=rec["integrate_commit"],
    ) is None


def test_consumed_recovery_is_no_longer_authorizing(rec) -> None:
    record_recovery(**rec)
    pairs = [(rec["target_ref"], rec["integrate_commit"])]

    assert consume_recoveries(repo=rec["repo"], target_ref_commits=pairs) is True
    assert find_recovery(
        repo=rec["repo"],
        target_ref=rec["target_ref"],
        integrate_commit=rec["integrate_commit"],
    ) is None
    assert consume_recoveries(repo=rec["repo"], target_ref_commits=pairs) is False


def test_two_processes_consuming_the_same_recovery_have_exactly_one_winner(rec) -> None:
    from core.runtime import db_core

    record_recovery(**rec)
    code = """
import sys, time
from pathlib import Path
from core.runtime import db_core
db_core.DB_PATH = Path(sys.argv[1])
from core.services.integration_recovery import consume_recoveries
delay = float(sys.argv[2]) - time.time()
if delay > 0:
    time.sleep(delay)
won = consume_recoveries(repo=sys.argv[3], target_ref_commits=[(sys.argv[4], sys.argv[5])])
print('won' if won else 'lost')
"""

    outcomes = run_two_db_processes(
        code,
        str(db_core.DB_PATH),
        rec["repo"],
        rec["target_ref"],
        rec["integrate_commit"],
    )

    assert sorted(outcomes) == ["lost", "won"]


def test_two_processes_authorizing_the_same_recovery_have_exactly_one_winner(rec) -> None:
    from core.runtime import db_core

    record_recovery(**rec)
    code = """
import sys, time
from pathlib import Path
from core.runtime import db_core
db_core.DB_PATH = Path(sys.argv[1])
from core.services.integration_recovery import authorize_recovery_mutation
delay = float(sys.argv[2]) - time.time()
if delay > 0:
    time.sleep(delay)
record = authorize_recovery_mutation(
    repo=sys.argv[3], target_ref=sys.argv[4], expected_oid=sys.argv[5],
    base_commit=sys.argv[6], target_commit=sys.argv[7], diff_sha256=sys.argv[8],
)
print('won' if record is not None else 'lost')
"""

    outcomes = run_two_db_processes(
        code,
        str(db_core.DB_PATH),
        rec["repo"],
        rec["target_ref"],
        rec["expected_oid"],
        rec["target_commit"],
        rec["integrate_commit"],
        rec["diff_sha256"],
    )

    assert sorted(outcomes) == ["lost", "won"]


def test_two_processes_cannot_create_recoveries_for_one_approval_and_two_commits(
    rec,
) -> None:
    from core.runtime import db_core

    record_recovery(**rec)
    mutate("DELETE FROM agent_integration_recoveries")
    code = """
import sqlite3, sys, time
conn = sqlite3.connect(sys.argv[1], timeout=5)
delay = float(sys.argv[2]) - time.time()
if delay > 0:
    time.sleep(delay)
commit = sys.argv[4] if sys.argv[6] == '0' else sys.argv[5]
try:
    conn.execute(
        "INSERT INTO agent_integration_recoveries "
        "(recovery_id, approval_id, repo_path, target_ref, integrate_commit, "
        "target_commit, diff_sha256, purpose, expected_oid, deviation, measured_at, created_at) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
        ('recovery-' + commit, sys.argv[3], '/repo', 'refs/heads/main', commit,
         'b' * 40, 'd' * 64, 'integration-recovery', 'e' * 40,
         'test deviation', '2026-12-09T12:00:00Z', '2026-12-09T12:00:00Z'),
    )
    conn.commit()
except sqlite3.IntegrityError:
    print('lost')
else:
    print('won')
"""

    outcomes = run_two_db_processes(
        code,
        str(db_core.DB_PATH),
        rec["approval_id"],
        "2" * 40,
        "3" * 40,
    )

    assert sorted(outcomes) == ["lost", "won"]


def test_historical_recovery_commits_remain_exempt_from_approval_uniqueness(rec) -> None:
    from core.runtime.db_agent_contract import _conn
    from core.services.integration_recovery import ensure_recovery_table

    record_recovery(**rec)
    mutate("DELETE FROM agent_integration_recoveries")
    conn = _conn()
    ensure_recovery_table(conn)
    commits = (
        "2cae52bf303ca390d9c546d62f418ec4b365b5b3",  # pragma: allowlist secret (git-OID)
        "6c99976a5c0652eebbd2c5982a3e65791bd092a0",  # pragma: allowlist secret (git-OID)
        "095918a77a31ef132d48d185f168815a6aaeaae4",  # pragma: allowlist secret (git-OID)
    )
    for index, commit in enumerate(commits):
        conn.execute(
            "INSERT INTO agent_integration_recoveries "
            "(recovery_id, approval_id, repo_path, target_ref, integrate_commit, "
            "target_commit, diff_sha256, deviation, measured_at, created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?)",
            (
                f"historical-{index}",
                "shared-historical-approval",
                "/repo",
                "refs/heads/main",
                commit,
                "b" * 40,
                "d" * 64,
                "historical evidence",
                "2026-12-09T12:00:00Z",
                "2026-12-09T12:00:00Z",
            ),
        )
    conn.commit()

    assert conn.execute(
        "SELECT COUNT(*) FROM agent_integration_recoveries "
        "WHERE approval_id='shared-historical-approval'"
    ).fetchone()[0] == 3


def test_one_valid_recovery_authorizes_the_exact_mutation(rec) -> None:
    record_recovery(**rec)

    authorized = authorize_recovery_mutation(
        repo=rec["repo"],
        target_ref=rec["target_ref"],
        expected_oid=rec["expected_oid"],
        base_commit=rec["target_commit"],
        target_commit=rec["integrate_commit"],
        diff_sha256=rec["diff_sha256"],
    )

    assert authorized is not None
    assert authorized["approval_id"] == rec["approval_id"]


def test_oid_drift_is_refused_at_mutation(rec) -> None:
    record_recovery(**rec)

    authorized = authorize_recovery_mutation(
        repo=rec["repo"],
        target_ref=rec["target_ref"],
        expected_oid="f" * 40,
        base_commit=rec["target_commit"],
        target_commit=rec["integrate_commit"],
        diff_sha256=rec["diff_sha256"],
    )

    assert authorized is None


def test_historical_recovery_row_is_preserved_but_is_not_a_new_mandate(rec) -> None:
    from core.runtime.db_agent_contract import _conn
    from core.services.integration_recovery import ensure_recovery_table

    conn = _conn()
    ensure_recovery_table(conn)
    conn.execute(
        "INSERT INTO agent_integration_recoveries "
        "(recovery_id, approval_id, repo_path, target_ref, integrate_commit, "
        "target_commit, diff_sha256, deviation, measured_at, created_at) "
        "VALUES (?,?,?,?,?,?,?,?,?,?)",
        (
            "legacy-rec",
            "legacy-normal-approval",
            os.path.realpath(rec["repo"]),
            rec["target_ref"],
            rec["integrate_commit"],
            rec["target_commit"],
            rec["diff_sha256"],
            "historical evidence",
            rec["measured_at"],
            rec["measured_at"],
        ),
    )
    conn.commit()

    assert find_recovery(
        repo=rec["repo"],
        target_ref=rec["target_ref"],
        integrate_commit=rec["integrate_commit"],
    ) is not None
    assert authorize_recovery_mutation(
        repo=rec["repo"],
        target_ref=rec["target_ref"],
        expected_oid=rec["expected_oid"],
        base_commit=rec["target_commit"],
        target_commit=rec["integrate_commit"],
        diff_sha256=rec["diff_sha256"],
    ) is None
    assert conn.execute(
        "SELECT COUNT(*) FROM agent_integration_recoveries WHERE recovery_id='legacy-rec'"
    ).fetchone()[0] == 1


def test_concurrent_recovery_mutation_consumers_exactly_one_wins(rec) -> None:
    import threading

    record_recovery(**rec)
    mutation = (
        rec["target_ref"],
        rec["integrate_commit"],
        rec["expected_oid"],
        rec["integrate_commit"],
    )
    results: list[bool] = []
    barrier = threading.Barrier(8)

    def worker() -> None:
        barrier.wait()
        results.append(
            consume_authorized_commits(
                repo=rec["repo"], target_ref_commits=[mutation]
            )
        )

    threads = [threading.Thread(target=worker) for _ in range(8)]
    [thread.start() for thread in threads]
    [thread.join() for thread in threads]

    assert results.count(True) == 1
    assert results.count(False) == 7


def test_consumption_covers_both_provenances_in_one_call(rec) -> None:
    approval = {
        "approval_id": "apr-2",
        "assignment_id": "asg-2",
        "repo": rec["repo"],
        "target_ref": rec["target_ref"],
        "target_commit": "4" * 40,
        "integrate_commit": "5" * 40,
        "diff_sha256": "6" * 64,
    }
    record_authorization(**approval)
    record_recovery(**rec)
    pairs = [
        (rec["target_ref"], approval["integrate_commit"]),
        (
            rec["target_ref"],
            rec["integrate_commit"],
            rec["expected_oid"],
            rec["integrate_commit"],
        ),
    ]

    assert consume_authorized_commits(repo=rec["repo"], target_ref_commits=pairs) is True
    assert find_authorization(
        repo=rec["repo"],
        target_ref=rec["target_ref"],
        integrate_commit=approval["integrate_commit"],
    ) is None
    assert find_recovery(
        repo=rec["repo"],
        target_ref=rec["target_ref"],
        integrate_commit=rec["integrate_commit"],
    ) is None


def test_a_commit_with_neither_row_burns_nothing(rec) -> None:
    record_recovery(**rec)
    unknown = "7" * 40
    pairs = [
        (rec["target_ref"], rec["integrate_commit"]),
        (rec["target_ref"], unknown),
    ]

    assert consume_authorized_commits(repo=rec["repo"], target_ref_commits=pairs) is False
    # The refusal must leave the recovery row unconsumed: otherwise a refused
    # update would burn the owner's acceptance and the ref could never move.
    assert find_recovery(
        repo=rec["repo"],
        target_ref=rec["target_ref"],
        integrate_commit=rec["integrate_commit"],
    ) is not None


def test_a_recovery_row_authorizes_a_commit_that_is_not_the_ref_tip(rec) -> None:
    """Measured 20/12-2026: consumption matched the recovery row to ``new`` (the
    tip), so a multi-commit fast-forward could not consume recoveries for the
    commits in between. Each row is bound to its own OID, so it matches the
    commit entering on the same terms as the tip."""
    record_recovery(**rec)
    tip = "9" * 40  # the ref tip is a DIFFERENT commit than the recovered one

    assert consume_authorized_commits(
        repo=rec["repo"],
        target_ref_commits=[
            (rec["target_ref"], rec["integrate_commit"], rec["expected_oid"], tip)
        ],
    ) is True
    assert find_recovery(
        repo=rec["repo"],
        target_ref=rec["target_ref"],
        integrate_commit=rec["integrate_commit"],
    ) is None


def test_a_missing_recovery_in_a_range_burns_nothing(rec) -> None:
    """The whole fast-forward is refused and no recovery row is consumed."""
    record_recovery(**rec)
    tip = "9" * 40
    pairs = [
        (rec["target_ref"], rec["integrate_commit"], rec["expected_oid"], tip),
        (rec["target_ref"], "7" * 40, rec["expected_oid"], tip),
    ]

    assert consume_authorized_commits(repo=rec["repo"], target_ref_commits=pairs) is False
    assert find_recovery(
        repo=rec["repo"],
        target_ref=rec["target_ref"],
        integrate_commit=rec["integrate_commit"],
    ) is not None


def test_a_recovery_expected_oid_must_match_the_ref_old_value_in_a_range(rec) -> None:
    """expected_oid is the ref's old value and is still enforced per commit."""
    record_recovery(**rec)
    tip = "9" * 40

    assert consume_authorized_commits(
        repo=rec["repo"],
        target_ref_commits=[
            (rec["target_ref"], rec["integrate_commit"], "f" * 40, tip)
        ],
    ) is False
    assert find_recovery(
        repo=rec["repo"],
        target_ref=rec["target_ref"],
        integrate_commit=rec["integrate_commit"],
    ) is not None
