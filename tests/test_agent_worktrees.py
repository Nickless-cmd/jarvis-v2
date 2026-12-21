"""C5a: worktree-manageren - rigtig git, rigtig sqlite, kvoter, aflevering og retention."""
from __future__ import annotations

import json
import os
import subprocess
import threading
from datetime import UTC, datetime, timedelta

import pytest

from core.services import agent_worktree_git as g

ENV = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
       "GIT_COMMITTER_EMAIL": "t@t", "GIT_CONFIG_GLOBAL": "/dev/null"}
NOW = datetime(2026, 11, 1, 12, 0, tzinfo=UTC)


def sh(*a, cwd):
    return subprocess.run(a, cwd=cwd, env=ENV, check=True, capture_output=True, text=True).stdout


@pytest.fixture
def wt(isolated_runtime, monkeypatch, tmp_path):
    import core.runtime.db_agent_contract as c
    import core.services.agent_worktrees as W
    from core.runtime.db_agent_runtime import create_agent_registry_entry

    ws = tmp_path / "ws"
    repo = ws / "proj"
    repo.mkdir(parents=True)
    sh("git", "init", "-q", "-b", "main", cwd=repo)
    (repo / "a.txt").write_text("a\n")
    sh("git", "add", "-A", cwd=repo)
    sh("git", "commit", "-q", "-m", "init", cwd=repo)
    monkeypatch.setenv("JARVIS_AGENT_WORKSPACE_ROOTS", str(ws))

    class H:
        c_, W_, repo_ = c, W, str(repo)

        def task(self, name="a1", owner="bjorn"):
            create_agent_registry_entry(agent_id=name, role="executor", goal="g")
            c.bind_agent_owner(agent_id=name, owner_user_id=owner, owner_session_id="s1")
            return c.accept_assignment(agent_id=name, owner_user_id=owner, origin_session_id="s1",
                                       goal="skriv kode", parent_agent_id="jarvis", parent_run_id="pr")

        def prov(self, acc=None, **kw):
            acc = acc or self.task()
            return W.provision(owner_user_id="bjorn", assignment_id=acc["assignment_id"],
                               repo_path=kw.pop("repo", str(repo)), **kw), acc

        def rows(self):
            return [dict(r) for r in c._conn().execute("SELECT * FROM agent_worktrees")]

        def head(self):
            return sh("git", "rev-parse", "HEAD", cwd=repo).strip()

    return H()


# --- oprettelse ------------------------------------------------------------------------------------------

def test_provision_creates_an_isolated_worktree_bound_to_owner_agent_and_assignment(wt):
    w, acc = wt.prov()
    assert (w["status"], w["owner_user_id"], w["agent_id"], w["assignment_id"], w["target"]) == (
        "active", "bjorn", "a1", acc["assignment_id"], "runtime-container")
    assert w["branch"] == f"agent/{acc['assignment_id']}" and w["base_commit"] == wt.head()
    assert w["path"].startswith(str(wt.W_.worktree_root())) and (os.path.isdir(w["path"]))
    assert open(os.path.join(w["path"], "a.txt")).read() == "a\n"
    assert w["gitdir"].startswith(os.path.join(wt.repo_, ".git", "worktrees"))
    assert w["reserved_bytes"] >= wt.W_.WORKING_ALLOWANCE_BYTES


def test_two_assignments_never_share_a_writable_worktree(wt):
    w1, _ = wt.prov(wt.task("a1"))
    w2, _ = wt.prov(wt.task("a2"))
    assert w1["path"] != w2["path"] and w1["branch"] != w2["branch"]
    open(os.path.join(w1["path"], "kun-a1.txt"), "w").write("x")
    assert not os.path.exists(os.path.join(w2["path"], "kun-a1.txt"))


@pytest.mark.parametrize("case", ["anden-ejer", "afsluttet", "dublet", "udenfor-rod", "ugyldig-ref", "ukendt"])
def test_reserve_refuses_without_leaving_anything_behind(wt, case, tmp_path):
    acc = wt.task()
    owner, aid, repo, ref = "bjorn", acc["assignment_id"], wt.repo_, "HEAD"
    if case == "anden-ejer":
        owner = "anden"
    elif case == "afsluttet":
        wt.c_.commit_terminal_outcome(assignment_id=aid, status="completed")
    elif case == "dublet":
        wt.prov(acc)
    elif case == "udenfor-rod":
        other = tmp_path / "udenfor"; other.mkdir(); sh("git", "init", "-q", cwd=other)
        repo = str(other)
    elif case == "ugyldig-ref":
        ref = "--upload-pack=x"
    elif case == "ukendt":
        aid = "asg-findes-ikke"
    before = len(wt.rows())
    with pytest.raises(wt.c_.ContractError) as e:
        wt.W_.reserve(owner_user_id=owner, assignment_id=aid, repo_path=repo, base_ref=ref)
    assert e.value.code == "INVALID_SCOPE" and len(wt.rows()) == before


def test_a_failed_creation_leaves_no_half_worktree_and_frees_the_reservation(wt, monkeypatch):
    def boom(*a, **k):
        os.makedirs(a[1], exist_ok=True)
        open(os.path.join(a[1], "halvt"), "w").write("x")
        raise g.GitError("diskfuld")

    monkeypatch.setattr(g, "add_worktree", boom)
    acc = wt.task()
    with pytest.raises(wt.c_.ContractError):
        wt.W_.provision(owner_user_id="bjorn", assignment_id=acc["assignment_id"], repo_path=wt.repo_)
    (row,) = wt.rows()
    assert row["status"] == "failed" and "diskfuld" in row["last_error"] and not os.path.exists(row["path"])
    q = wt.W_.quota_status()
    assert (q["writing"], q["retained"], q["bytes"]) == (0, 0, 0)


# --- kvoter ------------------------------------------------------------------------------------------------

def test_concurrent_writing_limit_blocks_the_next_without_creating_it(wt, monkeypatch):
    monkeypatch.setattr(wt.W_, "MAX_CONCURRENT_WRITING", 2)
    wt.prov(wt.task("a1")); wt.prov(wt.task("a2"))
    acc = wt.task("a3")
    with pytest.raises(wt.c_.ContractError) as e:
        wt.W_.reserve(owner_user_id="bjorn", assignment_id=acc["assignment_id"], repo_path=wt.repo_)
    assert e.value.code == "CAPACITY" and "samtidige" in e.value.detail and len(wt.rows()) == 2


def test_the_retained_limit_counts_retained_worktrees_too(wt, monkeypatch):
    monkeypatch.setattr(wt.W_, "MAX_RETAINED", 2)
    w1, a1 = wt.prov(wt.task("a1")); wt.prov(wt.task("a2"))
    wt.c_.commit_terminal_outcome(assignment_id=a1["assignment_id"], status="completed")
    wt.W_.snapshot_for_assignment(assignment_id=a1["assignment_id"])         # a1 er nu retained, ikke fri
    acc = wt.task("a3")
    with pytest.raises(wt.c_.ContractError) as e:
        wt.W_.reserve(owner_user_id="bjorn", assignment_id=acc["assignment_id"], repo_path=wt.repo_)
    assert e.value.code == "CAPACITY" and "bevarede" in e.value.detail


@pytest.mark.parametrize("attr,value,needle", [
    ("PER_ASSIGNMENT_BYTES", 10, "pr. assignment"),
    ("TARGET_TOTAL_BYTES", 10, "samlede"),
])
def test_byte_quotas_refuse_before_anything_is_created(wt, monkeypatch, attr, value, needle):
    monkeypatch.setattr(wt.W_, attr, value)
    acc = wt.task()
    with pytest.raises(wt.c_.ContractError) as e:
        wt.W_.reserve(owner_user_id="bjorn", assignment_id=acc["assignment_id"], repo_path=wt.repo_)
    assert e.value.code == "CAPACITY" and needle in e.value.detail and wt.rows() == []


def test_the_free_space_floor_wins_over_the_quota(wt, monkeypatch):
    monkeypatch.setattr(wt.W_, "_free_floor", lambda path: (10 * 1024 ** 3, 10 * 1024 ** 3))
    acc = wt.task()
    with pytest.raises(wt.c_.ContractError) as e:
        wt.W_.reserve(owner_user_id="bjorn", assignment_id=acc["assignment_id"], repo_path=wt.repo_)
    assert e.value.code == "CAPACITY" and "ledig plads" in e.value.detail


def test_simultaneous_reservations_cannot_overshoot_the_limit(wt, monkeypatch):
    monkeypatch.setattr(wt.W_, "MAX_CONCURRENT_WRITING", 1)
    accs = [wt.task(f"a{i}") for i in range(4)]
    results = []

    def go(acc):
        try:
            wt.W_.reserve(owner_user_id="bjorn", assignment_id=acc["assignment_id"], repo_path=wt.repo_)
            results.append("ok")
        except wt.c_.ContractError as exc:
            results.append(exc.code)

    ts = [threading.Thread(target=go, args=(a,)) for a in accs]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert sorted(results) == ["CAPACITY"] * 3 + ["ok"] and len(wt.rows()) == 1


def test_growth_over_the_quota_stops_new_writes_and_deletes_nothing(wt, monkeypatch):
    w, _ = wt.prov()
    assert wt.W_.writes_allowed(worktree_id=w["worktree_id"]) is True
    open(os.path.join(w["path"], "stor.bin"), "wb").write(b"x" * 5000)
    monkeypatch.setattr(wt.W_, "PER_ASSIGNMENT_BYTES", 1000)
    out = wt.W_.check_growth(worktree_id=w["worktree_id"])
    assert out["over_quota"] is True and out["size_bytes"] >= 5000
    assert wt.W_.writes_allowed(worktree_id=w["worktree_id"]) is False
    assert os.path.exists(os.path.join(w["path"], "stor.bin"))              # tilstanden bevares


# --- aflevering ---------------------------------------------------------------------------------------------

def _work(w):
    open(os.path.join(w["path"], "a.txt"), "w").write("a\nagentens linje\n")
    open(os.path.join(w["path"], "ny.py"), "w").write("print('ny')\n")


def test_terminal_settlement_delivers_diff_files_and_keeps_the_worktree_unmerged(wt):
    from core.runtime import db_agent_artifacts as art
    from core.runtime.db_agent_runtime import update_agent_registry_entry

    w, acc = wt.prov()
    head_before = wt.head()
    _work(w)
    update_agent_registry_entry("a1", status="completed")
    (m,) = wt.c_.list_pending_results(owner_user_id="bjorn", origin_session_id="s1")
    payload = json.loads(m["payload_json"])
    result = json.loads(art.read_artifact(owner_user_id="bjorn", ref=payload["artifact_ref"])["content"])
    ws = result["worktree"]
    assert (ws["files"], ws["commits"], ws["errors"]) == (2, 0, []) and ws["branch"] == w["branch"]
    run_id = payload["last_run_id"]
    diff = art.read_artifact(owner_user_id="bjorn", ref=f"{run_id}/diff.patch")["content"]
    changes = json.loads(art.read_artifact(owner_user_id="bjorn", ref=f"{run_id}/changes.json")["content"])
    assert "+agentens linje" in diff and "ny.py" in diff
    assert {f["path"] for f in changes["files"]} == {"a.txt", "ny.py"}
    row = wt.rows()[0]
    assert row["status"] == "retained" and row["size_bytes"] > 0 and os.path.isdir(w["path"])
    assert wt.head() == head_before and "main" in sh("git", "branch", "--show-current", cwd=wt.repo_)
    assert open(os.path.join(wt.repo_, "a.txt")).read() == "a\n"              # hovedgrenen er roert ikke


def test_snapshot_includes_commit_from_the_linked_worktree(wt):
    from core.runtime import db_agent_artifacts as art
    from core.runtime.db_agent_runtime import update_agent_registry_entry

    w, _ = wt.prov()
    _work(w)
    sh("git", "add", "--", "a.txt", "ny.py", cwd=w["path"])
    sh("git", "commit", "-qm", "builder work", cwd=w["path"])
    commit = sh("git", "rev-parse", "HEAD", cwd=w["path"]).strip()
    update_agent_registry_entry("a1", status="completed")
    (result,) = wt.c_.list_pending_results(owner_user_id="bjorn", origin_session_id="s1")
    run_id = json.loads(result["payload_json"])["last_run_id"]
    changes = json.loads(art.read_artifact(owner_user_id="bjorn", ref=f"{run_id}/changes.json")["content"])
    assert changes["commits"] == [commit]
    assert wt.head() == w["base_commit"]


def test_the_artifacts_are_only_readable_by_the_owner(wt):
    from core.runtime import db_agent_artifacts as art
    from core.runtime.db_agent_runtime import update_agent_registry_entry

    w, acc = wt.prov()
    _work(w)
    update_agent_registry_entry("a1", status="completed")
    run_id = wt.c_._conn().execute("SELECT run_id FROM agent_runs").fetchone()["run_id"]
    assert art.read_artifact(owner_user_id="anden", ref=f"{run_id}/diff.patch")["status"] == "NOT_FOUND"


def test_a_diff_over_the_artifact_limit_keeps_the_worktree_and_says_so(wt, monkeypatch):
    from core.runtime import db_agent_artifacts as art

    w, acc = wt.prov()
    _work(w)
    monkeypatch.setattr(art, "MAX_RUN_BYTES", 60)
    wt.c_.commit_terminal_outcome(assignment_id=acc["assignment_id"], status="completed")
    summary = wt.W_.snapshot_for_assignment(assignment_id=acc["assignment_id"])
    assert any("diff.patch" in e for e in summary["errors"])
    row = wt.rows()[0]
    assert row["status"] == "retained" and "ArtifactTooLarge" in row["last_error"] and os.path.isdir(w["path"])


def test_an_assignment_without_a_worktree_is_untouched_by_settlement(wt):
    from core.runtime.db_agent_runtime import update_agent_registry_entry

    wt.task()
    update_agent_registry_entry("a1", status="completed")
    (m,) = wt.c_.list_pending_results(owner_user_id="bjorn", origin_session_id="s1")
    assert m and wt.rows() == []


# --- beslutning og retention ----------------------------------------------------------------------------------

def _retained(wt, name="a1"):
    w, acc = wt.prov(wt.task(name))
    _work(w)
    wt.c_.commit_terminal_outcome(assignment_id=acc["assignment_id"], status="completed")
    wt.W_.snapshot_for_assignment(assignment_id=acc["assignment_id"])
    return wt.W_.get(worktree_id=w["worktree_id"])


def test_decide_is_owner_checked_and_only_from_retained(wt):
    w = _retained(wt)
    with pytest.raises(wt.c_.ContractError):
        wt.W_.decide(owner_user_id="anden", worktree_id=w["worktree_id"], decision="discarded")
    with pytest.raises(wt.c_.ContractError):
        wt.W_.decide(owner_user_id="bjorn", worktree_id=w["worktree_id"], decision="merged")
    d = wt.W_.decide(owner_user_id="bjorn", worktree_id=w["worktree_id"], decision="discarded")
    assert (d["status"], d["decision"]) == ("decided", "discarded")
    with pytest.raises(wt.c_.ContractError):
        wt.W_.decide(owner_user_id="bjorn", worktree_id=w["worktree_id"], decision="discarded")


def test_redecide_retter_en_afgjort_post_og_naegter_andre_tilstande(wt):
    """En beslutning truffet paa et ufuldstaendigt grundlag skal kunne rettes af ejeren.

    Maalt 20/12-2026: tre worktrees blev sat til ``kept`` foer arbejdet var maalt mod
    hovedgrenen. ``decide()`` naegter at koere igen ("kan ikke afgoeres fra decided"),
    saa den rettede beslutning kunne ikke registreres.
    """
    w = _retained(wt)
    d = wt.W_.decide(owner_user_id="bjorn", worktree_id=w["worktree_id"], decision="kept")
    with pytest.raises(wt.c_.ContractError):
        wt.W_.redecide(owner_user_id="anden", worktree_id=w["worktree_id"], decision="discarded")
    with pytest.raises(wt.c_.ContractError):
        wt.W_.redecide(owner_user_id="bjorn", worktree_id=w["worktree_id"], decision="merged")
    r = wt.W_.redecide(owner_user_id="bjorn", worktree_id=w["worktree_id"], decision="discarded")
    assert (r["status"], r["decision"]) == ("decided", "discarded")
    assert r["decided_at"] >= d["decided_at"]
    same = wt.W_.redecide(owner_user_id="bjorn", worktree_id=w["worktree_id"], decision="discarded")
    assert same["decided_at"] == r["decided_at"]        # uaendret beslutning forlaenger ikke fristen
    w2 = _retained(wt, "a2")
    with pytest.raises(wt.c_.ContractError):
        wt.W_.redecide(owner_user_id="bjorn", worktree_id=w2["worktree_id"], decision="discarded")


def test_a_decided_worktree_is_removed_after_seven_days_and_only_then(wt):
    w = _retained(wt)
    d = wt.W_.decide(owner_user_id="bjorn", worktree_id=w["worktree_id"], decision="integrated")
    t0 = datetime.fromisoformat(d["decided_at"].replace("Z", "+00:00"))
    assert wt.W_.sweep(now=t0 + timedelta(days=6, hours=23))["removed"] == []
    assert os.path.isdir(w["path"])
    out = wt.W_.sweep(now=t0 + timedelta(days=7, minutes=1))
    assert out["removed"] == [w["worktree_id"]] and not os.path.exists(w["path"])
    assert wt.rows()[0]["status"] == "removed"
    assert wt.W_.quota_status()["retained"] == 0                         # kvoten frigives foerst nu


def test_an_already_vanished_decided_worktree_frees_the_quota_at_once(wt):
    """En afgjort raekke hvis worktree ALLEREDE er væk bevarer intet.

    Maalt 14/11-2026: 20 ``decided`` + 4 ``retained`` stod som 24/24 paa et target hvor
    ``state/agent-worktrees`` var 4 KB og indeholdt nul mapper. Al skrivende uddelegering
    blev afvist med "24 bevarede worktrees" — en bogholderifejl, ikke kapacitet. Fristen paa
    syv dage findes for at nogen kan fortryde FOER worktree'et rives ned; er det allerede
    væk, er der ingen fortrydelsesret at værne om, og arbejdet ligger i artefakterne.
    """
    import shutil

    w = _retained(wt)
    d = wt.W_.decide(owner_user_id="bjorn", worktree_id=w["worktree_id"], decision="integrated")
    shutil.rmtree(w["path"])                                            # forsvinder for tidligt
    assert not os.path.exists(w["path"])
    t0 = datetime.fromisoformat(d["decided_at"].replace("Z", "+00:00"))

    out = wt.W_.sweep(now=t0 + timedelta(minutes=1))                    # langt foer syv dage
    assert out["removed"] == [w["worktree_id"]]
    assert wt.rows()[0]["status"] == "removed"
    assert wt.W_.quota_status()["retained"] == 0


def test_a_decided_worktree_that_still_exists_waits_the_seven_days(wt):
    """Modstykket: minuttet efter beslutningen maa den IKKE ryddes naar den faktisk ligger der.

    Uden denne kunne fixet ovenfor let blive til "fjern alle afgjorte med det samme".
    """
    w = _retained(wt)
    d = wt.W_.decide(owner_user_id="bjorn", worktree_id=w["worktree_id"], decision="integrated")
    t0 = datetime.fromisoformat(d["decided_at"].replace("Z", "+00:00"))
    assert os.path.isdir(w["path"])
    assert wt.W_.sweep(now=t0 + timedelta(minutes=1))["removed"] == []
    assert wt.rows()[0]["status"] == "decided"
    assert wt.W_.quota_status()["retained"] == 0        # afgjort taeller ikke i antal-loftet (disk-bytes goer)


def test_an_undecided_worktree_needs_attention_at_14_days_and_is_archived_at_30(wt):
    from core.runtime import db_agent_artifacts as art

    w = _retained(wt)
    t0 = datetime.fromisoformat(w["retained_at"].replace("Z", "+00:00"))
    assert wt.W_.sweep(now=t0 + timedelta(days=13))["attention"] == []
    assert wt.W_.sweep(now=t0 + timedelta(days=15))["attention"] == [w["worktree_id"]]
    assert os.path.isdir(w["path"])
    out = wt.W_.sweep(now=t0 + timedelta(days=31))
    assert out["archived"] == [w["worktree_id"]] and not os.path.exists(w["path"])
    run_id = wt.c_._conn().execute("SELECT run_id FROM agent_runs").fetchone()["run_id"]
    assert "+agentens linje" in art.read_artifact(owner_user_id="bjorn", ref=f"{run_id}/diff.patch")["content"]
    assert wt.rows()[0]["status"] == "archived"


def test_archiving_failure_keeps_the_worktree(wt, monkeypatch):
    w = _retained(wt)
    monkeypatch.setattr(wt.W_, "_archive", lambda wt_: False)
    t0 = datetime.fromisoformat(w["retained_at"].replace("Z", "+00:00"))
    out = wt.W_.sweep(now=t0 + timedelta(days=31))
    assert out["archived"] == [] and out["blocked"] == [w["worktree_id"]] and os.path.isdir(w["path"])


def test_unknown_and_stale_creating_states_block_all_cleanup(wt):
    w, _ = wt.prov()
    wt.W_._set(w["worktree_id"], status="unknown")
    out = wt.W_.sweep(now=NOW + timedelta(days=400))
    assert out["blocked"] == [w["worktree_id"]] and os.path.isdir(w["path"])
    w2, _ = wt.prov(wt.task("a2"))
    wt.W_._set(w2["worktree_id"], status="creating")
    out = wt.W_.sweep(now=datetime.now(UTC) + timedelta(hours=2))
    assert out["stale"] == [w2["worktree_id"]] and wt.W_.get(worktree_id=w2["worktree_id"])["status"] == "unknown"


def test_cleanup_refuses_a_tampered_path_and_a_mismatched_owner_never_touching_other_agents(wt, tmp_path):
    w1 = _retained(wt, "a1")
    w2 = _retained(wt, "a2")
    for w in (w1, w2):
        wt.W_.decide(owner_user_id="bjorn", worktree_id=w["worktree_id"], decision="discarded")
    later = datetime.now(UTC) + timedelta(days=10)
    precious = tmp_path / "bjorns-egne-filer"; precious.mkdir(); (precious / "vigtig.txt").write_text("!")
    wt.W_._set(w1["worktree_id"], path=str(precious))                     # databasen pege paa noget andet
    c = wt.c_._conn()
    c.execute("UPDATE agent_assignments SET owner_user_id='anden' WHERE assignment_id=?", (w2["assignment_id"],))
    c.commit()
    out = wt.W_.sweep(now=later)
    assert out["removed"] == []
    assert (precious / "vigtig.txt").exists() and os.path.isdir(w2["path"])


def test_reconcile_marks_a_vanished_worktree_unknown_never_removed(wt):
    import shutil

    w, _ = wt.prov()
    shutil.rmtree(w["path"])
    assert wt.W_.reconcile() == [w["worktree_id"]]
    assert wt.rows()[0]["status"] == "unknown"


def test_quota_status_reports_the_numbers_and_ignores_other_targets(wt):
    wt.prov(wt.task("a1"))
    q = wt.W_.quota_status()
    assert (q["writing"], q["retained"], q["max_writing"], q["max_retained"]) == (1, 1, 12, 24)
    assert q["bytes"] >= wt.W_.WORKING_ALLOWANCE_BYTES
    assert wt.W_.quota_status(target="client:laptop")["writing"] == 0


def test_a_crash_during_creation_leaves_a_creating_trace(wt, monkeypatch):
    def crash(*a, **k):
        raise SystemExit("proces doede midt i git")

    monkeypatch.setattr(g, "add_worktree", crash)
    acc = wt.task()
    w = wt.W_.reserve(owner_user_id="bjorn", assignment_id=acc["assignment_id"], repo_path=wt.repo_)
    with pytest.raises(SystemExit):
        wt.W_.materialize(worktree_id=w["worktree_id"])
    assert wt.rows()[0]["status"] == "creating"                          # sporet findes til genoprettelsen


def test_the_reservation_check_and_insert_are_one_atomic_step(wt, monkeypatch):
    """Tving et vindue mellem taelling og INSERT: uden en skrivelaas ville alle fire komme igennem."""
    import time

    monkeypatch.setattr(wt.W_, "MAX_CONCURRENT_WRITING", 1)
    real = wt.W_._quota

    def slow(conn, target):
        out = real(conn, target)
        time.sleep(0.25)
        return out

    monkeypatch.setattr(wt.W_, "_quota", slow)
    accs = [wt.task(f"a{i}") for i in range(4)]
    results = []

    def go(acc):
        try:
            wt.W_.reserve(owner_user_id="bjorn", assignment_id=acc["assignment_id"], repo_path=wt.repo_)
            results.append("ok")
        except wt.c_.ContractError as exc:
            results.append(exc.code)
        except Exception as exc:
            results.append(type(exc).__name__)

    ts = [threading.Thread(target=go, args=(a,)) for a in accs]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert sorted(results) == ["CAPACITY"] * 3 + ["ok"] and len(wt.rows()) == 1


def test_a_record_pointing_at_ANOTHER_agents_valid_worktree_never_removes_it(wt):
    """Den farlige variant: stien er et ægte worktree - bare ikke dette assignments."""
    w1 = _retained(wt, "a1")
    w2 = _retained(wt, "a2")
    wt.W_.decide(owner_user_id="bjorn", worktree_id=w1["worktree_id"], decision="discarded")
    wt.W_._set(w1["worktree_id"], path=w2["path"], branch=w2["branch"])
    out = wt.W_.sweep(now=datetime.now(UTC) + timedelta(days=10))
    assert out["removed"] == [] and os.path.isdir(w2["path"])
    assert os.path.exists(os.path.join(w2["path"], "ny.py"))


def test_nedrivning_fjerner_den_tomme_foraelder(wt):
    """12/10-2026: ``materialize()`` opretter ``agent-<hash>/``, men oprydningen fjernede
    kun barnet. Maalt: to tomme skaller stod tilbage fra 8/10 — samme fejlklasse som
    ``workspaces/t`` (en oprettelsesvej uden en tilsvarende oprydning)."""
    w = _retained(wt)
    parent = os.path.dirname(w["path"])
    assert os.path.isdir(parent) and parent != str(wt.W_.worktree_root())
    d = wt.W_.decide(owner_user_id="bjorn", worktree_id=w["worktree_id"], decision="integrated")
    t0 = datetime.fromisoformat(d["decided_at"].replace("Z", "+00:00"))
    out = wt.W_.sweep(now=t0 + timedelta(days=7, minutes=1))
    assert out["removed"] == [w["worktree_id"]]
    assert not os.path.exists(w["path"])
    assert not os.path.exists(parent), "den tomme foraelder agent-<hash>/ blev efterladt"
    assert os.path.isdir(str(wt.W_.worktree_root())), "roden selv maa ikke forsvinde"


def test_en_ikke_tom_foraelder_bevares(wt):
    """Sikkerheden: oprydningen maa ALDRIG tage indhold med. Deler to assignments en
    foraelder, er den ikke tom naar den ene rives ned — ``os.rmdir`` fejler, og det er
    meningen. Samme klasse som de to rigtige worktrees der stadig ligger der."""
    w = _retained(wt)
    parent = os.path.dirname(w["path"])
    fremmed = os.path.join(parent, "andet-arbejde.txt")
    open(fremmed, "w").write("bevar mig")
    d = wt.W_.decide(owner_user_id="bjorn", worktree_id=w["worktree_id"], decision="integrated")
    t0 = datetime.fromisoformat(d["decided_at"].replace("Z", "+00:00"))
    wt.W_.sweep(now=t0 + timedelta(days=7, minutes=1))
    assert not os.path.exists(w["path"])
    assert os.path.isdir(parent) and os.path.exists(fremmed)

# ── Beslutningskravet måler ARBEJDE, ikke rækker (16/11-2026) ────────────────
#
# Målt 16/11 kl. 19:20: 18 af 20 «venter på beslutning»-poster pegede på en sti
# der ikke fandtes på disken, og de to resterende grene var allerede merget i
# main. Indbakken bad altså om et svar på arbejde der forlængst var på plads.
# Et krav om en beslutning der allerede ER taget er ikke et værn — det er støj
# der lærer Bjørn at ignorere posten.

class _FakeConn:
    """Kun til at levere rækker: filtreringen der testes ligger i PYTHON, ikke i SQL."""

    def __init__(self, rows):
        self._rows = rows

    def execute(self, *_a, **_k):
        return self

    def fetchall(self):
        return self._rows


def _raekke(*, aid, path, branch):
    nu = datetime.now(UTC).isoformat()
    return {"worktree_id": f"wt-{aid}", "assignment_id": aid, "agent_id": "a",
            "path": path, "branch": branch, "repo_path": "/repo",
            "status": "retained", "decision": "", "retained_at": nu,
            "updated_at": nu, "created_at": nu, "owner_user_id": "bjorn",
            "size_bytes": 0}


def test_worktree_uden_sti_paa_disken_kraever_ingen_beslutning(monkeypatch, tmp_path):
    import core.services.agent_worktrees as W

    r = _raekke(aid="asg-borte", path=str(tmp_path / "findes-ikke"), branch="agent/asg-borte")
    monkeypatch.setattr(W, "_conn", lambda: _FakeConn([r]))
    monkeypatch.setattr(W, "_mergede_grene", lambda repo, cache: set())

    assert W.pending_decisions() == []


def test_gren_der_er_merget_kraever_ingen_beslutning(monkeypatch, tmp_path):
    import core.services.agent_worktrees as W

    d = tmp_path / "wt"
    d.mkdir()
    r = _raekke(aid="asg-merget", path=str(d), branch="agent/asg-merget")
    monkeypatch.setattr(W, "_conn", lambda: _FakeConn([r]))
    monkeypatch.setattr(W, "_mergede_grene", lambda repo, cache: {"agent/asg-merget"})

    assert W.pending_decisions() == []


def test_ugrenet_arbejde_kraever_stadig_en_beslutning(monkeypatch, tmp_path):
    """Sikkerheden: filteret må ikke skjule arbejde der faktisk ikke er integreret."""
    import core.services.agent_worktrees as W

    d = tmp_path / "wt"
    d.mkdir()
    r = _raekke(aid="asg-aaben", path=str(d), branch="agent/asg-aaben")
    monkeypatch.setattr(W, "_conn", lambda: _FakeConn([r]))
    monkeypatch.setattr(W, "_mergede_grene", lambda repo, cache: set())

    ud = W.pending_decisions()

    assert [w["assignment_id"] for w in ud] == ["asg-aaben"]
    assert ud[0]["age_days"] >= 0


def test_mergede_grene_fejler_sikkert_uden_repo():
    """Kan vi ikke læse git, filtrerer vi intet væk på en påstand vi ikke kan underbygge."""
    import core.services.agent_worktrees as W

    assert W._mergede_grene("", {}) == set()


# --- spogelsesposter: retained uden mappe (16/11-2026: 9 af 107 raekker) -------------------------------

def _vanish(wt, w):
    """Riv worktree + gren ned uden om databasen, som en manuel oprydning goer."""
    import shutil

    shutil.rmtree(w["path"])
    sh("git", "worktree", "prune", cwd=wt.repo_)
    sh("git", "branch", "-D", w["branch"], cwd=wt.repo_)


def test_sweep_releases_a_retained_ghost_with_no_unique_work_and_is_idempotent(wt):
    w = _retained(wt)
    _vanish(wt, w)
    assert wt.W_.drift_report()["ghost_count"] == 1
    assert wt.W_.sweep(now=NOW)["removed"] == [w["worktree_id"]]
    row = wt.rows()[0]
    assert row["status"] == "removed" and not os.path.exists(wt.W_.agd.gitdir_path(w["path"]))
    assert wt.W_.quota_status()["retained"] == 0 and wt.W_.drift_report()["ghost_count"] == 0
    assert wt.W_.sweep(now=NOW)["removed"] == []


def test_sweep_keeps_a_retained_ghost_whose_work_is_unmerged(wt):
    w, _ = wt.prov()
    gd = wt.W_.agd.gitdir_path(w["path"])
    env = {**ENV, "GIT_DIR": gd, "GIT_WORK_TREE": w["path"]}
    open(os.path.join(w["path"], "ny.txt"), "w").write("unik\n")
    subprocess.run(["git", "add", "-A"], env=env, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-q", "-m", "unik"], env=env, check=True, capture_output=True)
    wt.W_.snapshot_for_assignment(assignment_id=w["assignment_id"])
    assert wt.rows()[0]["status"] == "retained"
    import shutil

    shutil.rmtree(w["path"])
    out = wt.W_.sweep(now=NOW)
    assert out["removed"] == [] and out["blocked"] == [w["worktree_id"]]
    assert wt.rows()[0]["status"] == "retained" and os.path.isdir(gd)
    assert sh("git", "rev-parse", "--verify", wt.W_.agd.work_ref(w["assignment_id"]), cwd=wt.repo_).strip()


def test_sweep_leaves_a_live_retained_worktree_alone(wt):
    w = _retained(wt)
    assert wt.W_.sweep(now=NOW)["removed"] == [] and os.path.isdir(w["path"])
    assert wt.W_.drift_report()["ghost_count"] == 0


def test_sweep_releases_an_active_ghost_that_held_a_quota_slot(wt):
    """Maalt 15/12-2026: en ``active``-raekke hvis mappe var vaek talte i COUNTED mod MAX_RETAINED,
    men sweep gennemloeb kun 'retained','decided','unknown','creating' — spoegelsesposten blokerede
    delegering permanent (tre Task-kald afvist med CAPACITY)."""
    w, _ = wt.prov()
    assert wt.rows()[0]["status"] == "active"
    _vanish(wt, w)
    assert wt.W_.drift_report()["ghost_count"] == 1
    assert wt.W_.quota_status()["retained"] == 1              # pladsen var reel, arbejdet var ikke

    out = wt.W_.sweep(now=NOW)

    assert out["removed"] == [w["worktree_id"]] and out["blocked"] == []
    assert wt.rows()[0]["status"] == "removed"
    assert wt.W_.quota_status()["retained"] == 0
    assert wt.W_.drift_report()["ghost_count"] == 0
    assert wt.W_.sweep(now=NOW)["removed"] == []              # idempotent


def test_sweep_does_not_touch_a_live_active_worktree(wt):
    """Sikkerheden: grenen maa ikke ramme et assignment der stadig arbejder."""
    w, _ = wt.prov()
    out = wt.W_.sweep(now=NOW)
    assert out["removed"] == [] and out["blocked"] == []
    assert os.path.isdir(w["path"]) and wt.rows()[0]["status"] == "active"


# --- kapacitets-faelde: decided-raekker maa ikke laase antal-loftet ------------------------------------------

def _ved_loftet(wt, monkeypatch, *, decide_one):
    """Loft paa 2: a1 og a2 er retained; a1 afgoeres hvis decide_one. Returnerer (a1-worktree, a3-assignment)."""
    monkeypatch.setattr(wt.W_, "MAX_RETAINED", 2)
    w1, a1 = wt.prov(wt.task("a1"))
    w2, a2 = wt.prov(wt.task("a2"))
    for a in (a1, a2):
        wt.c_.commit_terminal_outcome(assignment_id=a["assignment_id"], status="completed")
        wt.W_.snapshot_for_assignment(assignment_id=a["assignment_id"])
    d = None
    if decide_one:
        d = wt.W_.decide(owner_user_id="bjorn", worktree_id=w1["worktree_id"], decision="integrated")
    return (w1, d), wt.task("a3")


def test_a_decided_worktree_does_not_block_a_new_task_at_the_cap(wt, monkeypatch):
    (w1, d), acc = _ved_loftet(wt, monkeypatch, decide_one=True)
    assert os.path.isdir(w1["path"]) and wt.W_.get(worktree_id=w1["worktree_id"])["status"] == "decided"
    assert wt.W_.quota_status()["retained"] == 1
    res = wt.W_.reserve(owner_user_id="bjorn", assignment_id=acc["assignment_id"], repo_path=wt.repo_)
    assert res                                                           # ingen CAPACITY


def test_retained_rows_still_block_at_the_cap(wt, monkeypatch):
    _, acc = _ved_loftet(wt, monkeypatch, decide_one=False)
    assert wt.W_.quota_status()["retained"] == 2
    with pytest.raises(wt.c_.ContractError) as e:
        wt.W_.reserve(owner_user_id="bjorn", assignment_id=acc["assignment_id"], repo_path=wt.repo_)
    assert e.value.code == "CAPACITY" and "bevarede" in e.value.detail


def test_sweep_still_removes_a_decided_row_after_the_deadline_even_when_uncounted(wt, monkeypatch):
    (w1, d), _ = _ved_loftet(wt, monkeypatch, decide_one=True)
    t0 = datetime.fromisoformat(d["decided_at"].replace("Z", "+00:00"))
    assert wt.W_.sweep(now=t0 + timedelta(days=6))["removed"] == [] and os.path.isdir(w1["path"])
    out = wt.W_.sweep(now=t0 + timedelta(days=7, minutes=1))
    assert out["removed"] == [w1["worktree_id"]] and not os.path.exists(w1["path"])
    assert wt.W_.get(worktree_id=w1["worktree_id"])["status"] == "removed"


def test_a_decided_worktree_still_counts_toward_the_disk_byte_quota(wt, monkeypatch):
    """Antal-loftet slækkes, men disken er stadig optaget indtil sweep: bytes-kvoten skal stadig se den."""
    (w1, _), _ = _ved_loftet(wt, monkeypatch, decide_one=True)
    with wt.c_._conn() as conn:
        assert wt.W_._holding_bytes(conn, "runtime-container") > 0
        assert "decided" in wt.W_.HOLDING and "decided" not in wt.W_.COUNTED


def test_decided_worktree_counts_its_measured_size_not_the_stale_reservation(wt, monkeypatch):
    """reserved_bytes skrives kun ved reservation og opdateres aldrig. En afsluttet worktree
    (decided) skal taelle sin faktiske size_bytes — ellers overvurderes kvoten og blokerer
    uddelegering. Maalt 18/12-2026: 148 decided-raekker holdt 99,8 GB bogfoert mod 29,4 GB reelt."""
    (w1, _), _ = _ved_loftet(wt, monkeypatch, decide_one=True)
    with wt.c_._conn() as conn:
        row = conn.execute("SELECT reserved_bytes, size_bytes FROM agent_worktrees "
                           "WHERE worktree_id=?", (w1["worktree_id"],)).fetchone()
        reserved, size = int(row["reserved_bytes"]), int(row["size_bytes"])
        assert reserved > 0
        before = wt.W_._holding_bytes(conn, "runtime-container")
        conn.execute("UPDATE agent_worktrees SET size_bytes=? WHERE worktree_id=?",
                     (1_000_000, w1["worktree_id"]))
        conn.commit()
        after = wt.W_._holding_bytes(conn, "runtime-container")
    assert after == before - size + 1_000_000


def test_two_session_workspaces_pin_distinct_shas_even_when_source_advances(wt, monkeypatch):
    """The session's checkout determines the base, not the main repo's HEAD."""
    from pathlib import Path
    from core.services import agent_task_facade as facade

    repo = Path(wt.repo_)
    other = repo.parent / "session-two"
    sha_one = wt.head()
    sh("git", "worktree", "add", "-b", "session-two", str(other), cwd=repo)
    (other / "second.txt").write_text("session two\n")
    sh("git", "add", "second.txt", cwd=other)
    sh("git", "commit", "-m", "second", cwd=other)
    sha_two = sh("git", "rev-parse", "HEAD", cwd=other).strip()
    sessions = {"one": str(repo), "two": str(other)}
    monkeypatch.setattr(facade, "_session_scope", lambda owner, sid: ("repo", sessions[sid]))
    pinned = []
    for session in sessions:
        plan = facade.derive(owner_user_id="bjorn", origin_session_id=session,
                             parent_run_id="parent", parent_agent_id="jarvis", description="Implement",
                             prompt="Change the source", subagent_type="executor", model="", run_in_background=True)
        assignment = wt.task("agent-" + session)
        worktree, _ = wt.prov(assignment, repo=plan["workspace"])
        pinned.append(worktree)
    assert [w["base_commit"] for w in pinned] == [sha_one, sha_two]
    (other / "second.txt").write_text("advanced\n")
    sh("git", "add", "second.txt", cwd=other)
    sh("git", "commit", "-m", "advance source", cwd=other)
    assert sh("git", "rev-parse", "HEAD", cwd=other).strip() != sha_two
    assert sh("git", "rev-parse", "HEAD", cwd=pinned[1]["path"]).strip() == sha_two
    assert wt.W_.get(worktree_id=pinned[1]["worktree_id"])["base_commit"] == sha_two


def test_reserve_heals_ghost_rows_before_refusing_with_capacity(wt, monkeypatch):
    """Maalt 14/12-2026: «24 bevarede worktrees» var spoegelsesraekker (mapper revet ned uden om DB).

    reserve() koerer den idempotente sweep FOER afvisningen naar antal-loftet er naaet — ellers er
    afvisningen en falsk kapacitetsfejl i vinduet mellem manuel oprydning og naeste planlagte runde.
    """
    import shutil

    monkeypatch.setattr(wt.W_, "MAX_RETAINED", 1)
    w1, a1 = wt.prov(wt.task("a1"))
    wt.c_.commit_terminal_outcome(assignment_id=a1["assignment_id"], status="completed")
    wt.W_.snapshot_for_assignment(assignment_id=a1["assignment_id"])        # retained, ingen aendringer
    shutil.rmtree(w1["path"])                                               # spoegelsespost
    assert wt.W_.quota_status()["retained"] == 1

    w2, _ = wt.prov(wt.task("a2"))                                          # maa IKKE give CAPACITY
    assert w2["status"] in ("active", "reserved", "creating")
    by_id = {r["worktree_id"]: r["status"] for r in wt.rows()}
    assert by_id[w1["worktree_id"]] == "removed"


def test_reserve_still_refuses_when_the_retained_worktree_really_exists(wt, monkeypatch):
    """Modstykket: en rigtig bevaret worktree (mappen findes) maa sweep'en IKKE frigive."""
    monkeypatch.setattr(wt.W_, "MAX_RETAINED", 1)
    w1, a1 = wt.prov(wt.task("a1"))
    wt.c_.commit_terminal_outcome(assignment_id=a1["assignment_id"], status="completed")
    wt.W_.snapshot_for_assignment(assignment_id=a1["assignment_id"])
    acc = wt.task("a2")
    with pytest.raises(wt.c_.ContractError) as e:
        wt.W_.reserve(owner_user_id="bjorn", assignment_id=acc["assignment_id"], repo_path=wt.repo_)
    assert e.value.code == "CAPACITY" and "bevarede" in e.value.detail
    assert os.path.isdir(w1["path"])


# --- diff.patch ved flere rettelser i samme worktree (side-e0331f6789) ---------------------------------------

def test_a_second_edit_in_a_retained_worktree_refreshes_diff_patch_and_review_prefers_fresh_diff(wt):
    from core.runtime import db_agent_artifacts as art
    from core.services import agent_council as council

    w, acc = wt.prov()
    aid = acc["assignment_id"]
    path = os.path.join(w["path"], "a.txt")
    open(path, "a").write("foerste rettelse\n")
    wt.c_.commit_terminal_outcome(assignment_id=aid, status="completed")
    wt.W_.snapshot_for_assignment(assignment_id=aid)
    assert wt.W_.get(worktree_id=w["worktree_id"])["status"] == "retained"
    run_id = wt.c_._conn().execute("SELECT run_id FROM agent_runs WHERE assignment_id=? ORDER BY attempt_no DESC "
                                   "LIMIT 1", (aid,)).fetchone()
    run_id = run_id["run_id"] if run_id else ""

    def stored():
        row = wt.c_._conn().execute("SELECT path FROM agent_artifacts WHERE assignment_id=? AND name='diff.patch' "
                                    "AND run_id=?", (aid, run_id)).fetchone()
        return open(row["path"], "rb").read().decode()

    assert "foerste rettelse" in stored()
    open(path, "a").write("anden rettelse\n")
    summary = wt.W_.snapshot_for_assignment(assignment_id=aid)
    assert summary is not None and summary["diff_bytes"] > 0
    assert "anden rettelse" in stored()

    # review: selv med en tom artefakt vinder den friske diff fra worktreet
    row = wt.W_.get(worktree_id=w["worktree_id"])
    assert "anden rettelse" in council._fresh_worktree_diff(row)
    assert council._fresh_worktree_diff({**row, "status": "removed"}) == ""


def test_fresh_review_diff_does_not_change_builders_index(wt):
    from core.services import agent_council as council

    w, acc = wt.prov()
    path = os.path.join(w["path"], "a.txt")
    with open(path, "a") as f:
        f.write("staged first\n")
    g.stage_all(w["gitdir"], w["path"])
    with open(path, "a") as f:
        f.write("unstaged second\n")
    wt.c_.commit_terminal_outcome(assignment_id=acc["assignment_id"], status="completed")
    # This status change does not take a snapshot or touch the Git index.
    wt.W_._set(w["worktree_id"], status="retained")
    row = wt.W_.get(worktree_id=w["worktree_id"])
    env = g._wt_env(w["gitdir"], w["path"])
    before = g.run_git(["diff", "--cached", "--binary", w["base_commit"]], cwd=w["path"], env=env).stdout
    diff = council._fresh_worktree_diff(row)
    after = g.run_git(["diff", "--cached", "--binary", w["base_commit"]], cwd=w["path"], env=env).stdout
    assert "staged first" in diff and "unstaged second" in diff
    assert after == before


# --- foraeldreloese rester og forsvundne decided-worktrees (side-b9f92b8a3e) ----------------------------------

def test_vanished_decided_worktree_also_cleans_private_gitdir_branch_and_empty_parent(wt):
    """Maalt 21/12-2026: 104 foraeldreloese .gitdir-mapper laa tilbage efter forsvundne decided-worktrees."""
    import shutil

    w = _retained(wt)
    d = wt.W_.decide(owner_user_id="bjorn", worktree_id=w["worktree_id"], decision="integrated")
    gd = wt.W_.agd.gitdir_path(w["path"])
    parent = os.path.dirname(w["path"])
    assert os.path.isdir(gd)

    shutil.rmtree(w["path"])
    t0 = datetime.fromisoformat(d["decided_at"].replace("Z", "+00:00"))
    out = wt.W_.sweep(now=t0 + timedelta(minutes=1))

    assert out["removed"] == [w["worktree_id"]]
    assert not os.path.exists(gd)
    assert not os.path.exists(parent)
    branches = sh("git", "branch", "--list", w["branch"], cwd=wt.repo_).strip()
    assert branches == ""


def test_prune_orphan_worktrees_removes_merged_gitdir_and_clean_orphan_but_preserves_unmerged_and_held(wt):
    """Fail-closed orphan-oprydning under worktree_root(): fjerner kun beviseligt merget/rent affald."""
    import shutil

    # 1. Aktiv (HOLDING) worktree maa ALDRIG roeres selv naar den er gammel og ren
    w_held, _ = wt.prov(wt.task("a-held"))

    # 2. Foraeldreloes .gitdir (worktree-mappe vaek, DB-raekke allerede 'removed', refs i main) -> fjernes
    w_gd_merged, _ = wt.prov(wt.task("a-gd-merged"))
    gd_merged = wt.W_.agd.gitdir_path(w_gd_merged["path"])
    shutil.rmtree(w_gd_merged["path"])
    wt.W_._set(w_gd_merged["worktree_id"], status="removed")

    # 3. Foraeldreloes .gitdir med unmerged commit -> BEVARES
    w_gd_unmerged, _ = wt.prov(wt.task("a-gd-unmerged"))
    gd_unmerged = wt.W_.agd.gitdir_path(w_gd_unmerged["path"])
    env = {**ENV, "GIT_DIR": gd_unmerged, "GIT_WORK_TREE": w_gd_unmerged["path"]}
    open(os.path.join(w_gd_unmerged["path"], "unmerged.txt"), "w").write("bevar mig\n")
    subprocess.run(["git", "add", "-A"], env=env, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-q", "-m", "unmerged work"], env=env, check=True, capture_output=True)
    shutil.rmtree(w_gd_unmerged["path"])
    wt.W_._set(w_gd_unmerged["worktree_id"], status="removed")

    # 4. Foraeldreloes REN worktree (DB-raekke 'removed', HEAD i main, ren) -> fjernes
    w_wt_clean, _ = wt.prov(wt.task("a-wt-clean"))
    wt.W_._set(w_wt_clean["worktree_id"], status="removed")

    # 5. Foraeldreloes DIRTY worktree (DB-raekke 'removed', men ucommitteret fil) -> BEVARES
    w_wt_dirty, _ = wt.prov(wt.task("a-wt-dirty"))
    open(os.path.join(w_wt_dirty["path"], "ucommitteret.txt"), "w").write("vigtig\n")
    wt.W_._set(w_wt_dirty["worktree_id"], status="removed")

    # 6. Tom agent-skalmappe -> fjernes
    empty_shell = wt.W_.worktree_root() / "agent-tom-skal"
    empty_shell.mkdir(parents=True, exist_ok=True)

    later = datetime.now(UTC) + timedelta(days=2)
    out = wt.W_.prune_orphan_worktrees(now=later, min_age=timedelta(hours=24))

    assert gd_merged in out["gitdirs_removed"] and not os.path.exists(gd_merged)
    assert w_wt_clean["path"] in out["worktrees_removed"] and not os.path.exists(w_wt_clean["path"])
    assert str(empty_shell) in out["empty_dirs_removed"] and not empty_shell.exists()

    assert gd_unmerged in out["skipped_unmerged"] and os.path.isdir(gd_unmerged)
    assert w_wt_dirty["path"] in out["skipped_unmerged"] and os.path.isdir(w_wt_dirty["path"])
    assert os.path.isdir(w_held["path"])

