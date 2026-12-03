"""Tests for ``workspace.snapshot``: version-bound, filtered, redacted repository export.

The operation used to be ``declared`` because the only snapshot path in the
house was ``agent_worktrees``, which mounts raw ``.git/objects`` and is bound to
internal quotas. These tests pin the replacement: ``git archive`` of ONE
resolved commit, credential-style filenames and binaries skipped with a
recorded reason, text passed through the workspace redaction rules, and a
manifest that binds the result to the full commit SHA and a tree hash.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from core.services import nexus_ops_workspace as mod
from core.services.nexus_ops_workspace import OperationRefused


def _git(repo: Path, *args: str) -> str:
    proc = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True)
    return proc.stdout


def _mandate(principal: str, caps: tuple[str, ...]) -> dict:
    return {"state": "active", "principal_id": principal, "capabilities": list(caps)}


@pytest.fixture()
def repo_and_workspaces(tmp_path, monkeypatch):
    """A throwaway repository with a clean file, a credential file, a PEM and a binary."""
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    _git(repo, "config", "user.email", "t@example.com")
    _git(repo, "config", "user.name", "T")
    (repo / "code.py").write_text("VALUE = 1\n", encoding="utf-8")
    (repo / "README.md").write_text("# hello\n", encoding="utf-8")
    (repo / ".env").write_text("API_KEY=abcdef\n", encoding="utf-8")
    # Built by concatenation so no complete credential literal sits in the source.
    # The fixture's POINT is that the exporter must redact exactly these bytes.
    _pem_block = "-----BEGIN " + "PRIVATE KEY-----" + "\nzzz\n" + "-----END " + "PRIVATE KEY-----\n"
    (repo / "server.pem").write_text(_pem_block, encoding="utf-8")
    _assignment = "API" + '_KEY = "sk-' + 'live-abcdef"\n'
    (repo / "secrets.py").write_text(_assignment, encoding="utf-8")
    (repo / "blob.bin").write_bytes(b"\x00\x01\x02binary")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "init")
    sha = _git(repo, "rev-parse", "HEAD").strip()

    workspaces = tmp_path / "workspaces"
    workspaces.mkdir()
    monkeypatch.setattr(mod, "REPOSITORY_ROOT", repo)
    monkeypatch.setattr(mod, "WORKSPACES_ROOT", workspaces)
    return repo, workspaces, sha


def test_snapshot_exports_the_commit_tree_without_git_metadata(repo_and_workspaces):
    _repo, workspaces, sha = repo_and_workspaces
    m = _mandate("peer-a", (mod.CAP_WRITE, mod.CAP_SNAPSHOT))
    mod.workspace_create(m, {"workspace_id": "probe"})

    out = mod.workspace_snapshot(m, {"workspace_id": "probe", "base_revision": sha[:12]})

    assert out["base_commit"] == sha
    assert out["raw_git_objects"] is False
    assert out["tree_sha256"]
    snap = workspaces / mod._principal_dirname("peer-a") / "probe" / "snapshots" / sha[:12]
    assert (snap / "code.py").read_text(encoding="utf-8") == "VALUE = 1\n"
    assert not (snap / ".git").exists()

    manifest = json.loads((snap / "MANIFEST.json").read_text(encoding="utf-8"))
    assert manifest["base_commit"] == sha
    assert manifest["raw_git_objects"] is False
    paths = {f["path"] for f in manifest["files"]}
    assert {"code.py", "README.md"} <= paths


def test_credential_files_and_binaries_are_skipped_with_a_reason(repo_and_workspaces):
    _repo, workspaces, sha = repo_and_workspaces
    m = _mandate("peer-a", (mod.CAP_WRITE, mod.CAP_SNAPSHOT))
    mod.workspace_create(m, {"workspace_id": "probe"})
    mod.workspace_snapshot(m, {"workspace_id": "probe", "base_revision": sha})

    snap = workspaces / mod._principal_dirname("peer-a") / "probe" / "snapshots" / sha[:12]
    manifest = json.loads((snap / "MANIFEST.json").read_text(encoding="utf-8"))
    skipped = {s["path"]: s["reason"] for s in manifest["skipped"]}

    assert skipped[".env"] == "credential-style filename"
    assert skipped["server.pem"] == "credential-style filename"
    assert skipped["blob.bin"] == "binary content"
    assert not (snap / ".env").exists()
    assert not (snap / "server.pem").exists()
    assert not (snap / "blob.bin").exists()


def test_secret_assignments_are_redacted_inside_exported_text(repo_and_workspaces):
    _repo, workspaces, sha = repo_and_workspaces
    m = _mandate("peer-a", (mod.CAP_WRITE, mod.CAP_SNAPSHOT))
    mod.workspace_create(m, {"workspace_id": "probe"})
    out = mod.workspace_snapshot(m, {"workspace_id": "probe", "base_revision": sha})

    snap = workspaces / mod._principal_dirname("peer-a") / "probe" / "snapshots" / sha[:12]
    exported = (snap / "secrets.py").read_text(encoding="utf-8")
    assert "sk-live-abcdef" not in exported
    assert exported.strip() == "[redacted]"
    assert out["counts"]["redacted"] >= 1


def test_unknown_revision_is_refused(repo_and_workspaces):
    _repo, _workspaces, _sha = repo_and_workspaces
    m = _mandate("peer-a", (mod.CAP_WRITE, mod.CAP_SNAPSHOT))
    mod.workspace_create(m, {"workspace_id": "probe"})

    with pytest.raises(OperationRefused) as exc:
        mod.workspace_snapshot(m, {"workspace_id": "probe", "base_revision": "does-not-exist"})
    assert exc.value.code == "INVALID_PARAMS"


def test_snapshot_requires_its_own_capability(repo_and_workspaces):
    _repo, _workspaces, sha = repo_and_workspaces
    m = _mandate("peer-a", (mod.CAP_WRITE,))
    mod.workspace_create(m, {"workspace_id": "probe"})

    with pytest.raises(OperationRefused) as exc:
        mod.workspace_snapshot(m, {"workspace_id": "probe", "base_revision": sha})
    assert exc.value.code == "DENIED"


def test_snapshot_is_principal_scoped(repo_and_workspaces):
    _repo, _workspaces, sha = repo_and_workspaces
    a = _mandate("peer-a", (mod.CAP_WRITE, mod.CAP_SNAPSHOT))
    b = _mandate("peer-b", (mod.CAP_WRITE, mod.CAP_SNAPSHOT))
    mod.workspace_create(a, {"workspace_id": "probe"})
    mod.workspace_snapshot(a, {"workspace_id": "probe", "base_revision": sha})

    with pytest.raises(OperationRefused) as exc:
        mod.workspace_snapshot(b, {"workspace_id": "probe", "base_revision": sha})
    assert exc.value.code == "NOT_FOUND"


@pytest.mark.parametrize("name", ["../escape", "/absolute", "dir/.git/config", "back\\slash", ""])
def test_unsafe_member_names_are_refused(name):
    with pytest.raises(OperationRefused):
        mod._snapshot_member_path(name)


def test_snapshot_operation_is_reachable_and_not_owner_gated():
    op = mod.OPERATIONS["workspace.snapshot"]
    assert op.status == "tested"
    assert op.load is not None
    assert op.approval == "none", "approval='owner' is refused unconditionally by nexus_operations.act"
    assert op.capability == mod.CAP_SNAPSHOT


def test_a_failed_export_leaves_no_partial_snapshot(repo_and_workspaces, monkeypatch):
    """Byte-loftet rammes midt i strømmen: intet halvfærdigt træ bliver stående.

    Measured 3/12-2026 (external:claude, fund p5): the export wrote straight
    into its final directory, so a failure halfway left hundreds of files that
    then counted against the principal's 250-file quota. Nothing was rolled back
    because no rollback existed.
    """
    _repo, workspaces, sha = repo_and_workspaces
    m = _mandate("peer-a", (mod.CAP_WRITE, mod.CAP_SNAPSHOT))
    mod.workspace_create(m, {"workspace_id": "probe"})
    # 10 bytes lader den foerste fil (README.md, 8 bytes) passere og rammer
    # foerst paa den naeste — ellers ville fejlen indtraeffe FOER noget blev
    # skrevet, og testen ville vaere groen selv uden rollback.
    monkeypatch.setattr(mod, "MAX_SNAPSHOT_BYTES", 10)

    with pytest.raises(OperationRefused) as exc:
        mod.workspace_snapshot(m, {"workspace_id": "probe", "base_revision": sha})
    assert exc.value.code == "LIMIT_EXCEEDED"

    ws = workspaces / mod._principal_dirname("peer-a") / "probe"
    snapshots = ws / "snapshots"
    assert not (snapshots / sha[:12]).exists(), "et fejlet snapshot maa ikke blive synligt"
    assert list(snapshots.iterdir()) == [], "staging-mappen skal vaere ryddet vaek"


def test_a_failed_export_does_not_consume_the_workspace_quota(repo_and_workspaces, monkeypatch):
    """Efter et fejlet snapshot skal principalen stadig kunne skrive normalt."""
    _repo, workspaces, sha = repo_and_workspaces
    m = _mandate("peer-a", (mod.CAP_WRITE, mod.CAP_SNAPSHOT))
    mod.workspace_create(m, {"workspace_id": "probe"})
    # Samme 10-byte-loft som partial-testen: den foerste fil skal naa at blive
    # skrevet, ellers rammer fejlen foer der er noget at rulle tilbage.
    monkeypatch.setattr(mod, "MAX_SNAPSHOT_BYTES", 10)

    with pytest.raises(OperationRefused):
        mod.workspace_snapshot(m, {"workspace_id": "probe", "base_revision": sha})

    # Kvoten maa ikke vaere spist af rester fra det fejlede snapshot.
    ws = workspaces / mod._principal_dirname("peer-a") / "probe"
    file_count, total_bytes = mod._workspace_stats(ws)
    assert file_count == 0
    assert total_bytes == 0

    out = mod.workspace_write(m, {"workspace_id": "probe", "path": "efter.md", "content": "ok\n"})
    assert out["bytes"] == 3


def test_file_cap_produces_a_truncated_snapshot_instead_of_a_git_error(
    repo_and_workspaces, monkeypatch,
):
    """Filloftet lukker pipen, saa git faar SIGPIPE — det er ikke en git-fejl.

    Measured 3/12-2026: ``git archive`` returned -13 (SIGPIPE) once the member
    loop broke at the cap, and the export reported "git archive failed" for a
    limit it had applied itself. The repository is padded past the 64 KiB pipe
    buffer here, because a small tree finishes writing before the cap is hit and
    then never produces the signal at all.
    """
    repo, workspaces, sha = repo_and_workspaces
    for i in range(300):
        (repo / f"pad_{i:03d}.txt").write_text(("x" * 2000) + "\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "pad")
    sha = _git(repo, "rev-parse", "HEAD").strip()

    m = _mandate("peer-a", (mod.CAP_WRITE, mod.CAP_SNAPSHOT))
    mod.workspace_create(m, {"workspace_id": "probe"})
    monkeypatch.setattr(mod, "MAX_SNAPSHOT_FILES", 1)

    out = mod.workspace_snapshot(m, {"workspace_id": "probe", "base_revision": sha})

    assert out["truncated"] is True
    snap = workspaces / mod._principal_dirname("peer-a") / "probe" / "snapshots" / sha[:12]
    manifest = json.loads((snap / "MANIFEST.json").read_text(encoding="utf-8"))
    assert manifest["truncated"] is True
    assert manifest["counts"]["included"] == 1
    assert any("file cap" in s["reason"] for s in manifest["skipped"])


def test_a_second_snapshot_replaces_the_first_without_leaving_debris(repo_and_workspaces):
    """Et nyt snapshot af samme commit skal erstatte det gamle, ikke efterlade rester."""
    _repo, workspaces, sha = repo_and_workspaces
    m = _mandate("peer-a", (mod.CAP_WRITE, mod.CAP_SNAPSHOT))
    mod.workspace_create(m, {"workspace_id": "probe"})

    first = mod.workspace_snapshot(m, {"workspace_id": "probe", "base_revision": sha})
    second = mod.workspace_snapshot(m, {"workspace_id": "probe", "base_revision": sha})

    assert first["tree_sha256"] == second["tree_sha256"]
    snapshots = workspaces / mod._principal_dirname("peer-a") / "probe" / "snapshots"
    names = sorted(p.name for p in snapshots.iterdir())
    assert names == [sha[:12]], f"ingen .partial- eller .old- rester maa staa tilbage, fik {names}"



def test_a_snapshot_does_not_eat_the_principals_own_quota(repo_and_workspaces, monkeypatch):
    """Et snapshot er en reference, ikke principalens egne filer.

    Målt 3/12-2026 (external:claude): ``_workspace_stats`` talte ``snapshots/`` med,
    så et lovligt snapshot kunne skubbe workspacet over ``MAX_WORKSPACE_BYTES`` og
    blokere enhver senere ``workspace.write`` — to kvoter der ikke kendte hinanden.
    """
    _repo, workspaces, sha = repo_and_workspaces
    m = _mandate("peer-a", (mod.CAP_WRITE, mod.CAP_SNAPSHOT))
    mod.workspace_create(m, {"workspace_id": "probe"})

    # Snapshot maa fylde mere end hele workspace-kvoten — det har sin egen graense.
    monkeypatch.setattr(mod, "MAX_WORKSPACE_BYTES", 64)
    out = mod.workspace_snapshot(m, {"workspace_id": "probe", "base_revision": sha})
    assert out["counts"]["included"] >= 1

    ws = workspaces / mod._principal_dirname("peer-a") / "probe"
    snap_bytes = sum(p.stat().st_size for p in (ws / "snapshots").rglob("*") if p.is_file())
    assert snap_bytes > 64, "snapshot skal fylde mere end kvoten for at testen beviser noget"

    # Principalens EGEN skrivning skal stadig vaere mulig.
    written = mod.workspace_write(m, {"workspace_id": "probe", "path": "reports/note.md", "content": "hej\n"})
    assert written["bytes"] == 4

    # Og kvote-tællingen skal ikke se snapshottet.
    files, total = mod._workspace_stats(ws)
    assert total < snap_bytes, f"snapshots maa ikke taelles med i kvoten, fik {total} bytes"
    files_all, total_all = mod._workspace_stats(ws, include_snapshots=True)
    assert total_all >= snap_bytes


def test_snapshot_count_is_bounded_because_it_no_longer_counts_in_the_quota(
        repo_and_workspaces, monkeypatch):
    """Naar snapshots ikke taeller i kvoten, skal ANTALLET vaere begraenset.

    Maalt 3/12-2026: `_workspace_stats` blev aendret til at springe `snapshots/`
    over. Uden et separat loft var diskforbruget derefter ubegraenset — hver ny
    commit ville efterlade sin egen mappe. En gentagen eksport af SAMME commit
    overskriver sin egen mappe og skal derfor stadig vaere tilladt ved loftet.
    """
    import pytest

    repo, workspaces, sha = repo_and_workspaces
    m = _mandate("peer-a", (mod.CAP_WRITE, mod.CAP_SNAPSHOT))
    mod.workspace_create(m, {"workspace_id": "probe"})
    monkeypatch.setattr(mod, "MAX_SNAPSHOTS_PER_WORKSPACE", 1)

    mod.workspace_snapshot(m, {"workspace_id": "probe", "base_revision": sha})
    # Samme commit igen: overskriver sin egen mappe — ikke et nyt snapshot.
    mod.workspace_snapshot(m, {"workspace_id": "probe", "base_revision": sha})

    (repo / "extra.py").write_text("X = 2\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "second")
    sha2 = _git(repo, "rev-parse", "HEAD").strip()

    with pytest.raises(mod.OperationRefused) as exc:
        mod.workspace_snapshot(m, {"workspace_id": "probe", "base_revision": sha2})
    assert exc.value.code == "LIMIT_EXCEEDED"

    snapshots = workspaces / mod._principal_dirname("peer-a") / "probe" / "snapshots"
    names = sorted(p.name for p in snapshots.iterdir())
    assert names == [sha[:12]], f"et afvist snapshot maa ikke efterlade rester, fik {names}"


def test_the_caps_admit_the_whole_tracked_tree():
    """Graenserne skal rumme den maalte trae, ikke skaere det over.

    Maalt 3/12-2026 mod den sporede trae: 8.319 filer, 105,9 MiB, 13,0 KiB i snit.
    Ved 2.000 filer / 32 MiB bandt FIL-loftet foerst (~25,5 MiB), saa byte-loftet
    var slet ikke den graense der gjorde snapshottet ufuldstaendigt.
    """
    assert mod.MAX_SNAPSHOT_FILES >= 8_319, (
        "fil-loftet skal rumme den sporede trae (8.319 filer)"
    )
    assert mod.MAX_SNAPSHOT_BYTES >= mod.MAX_SNAPSHOT_FILES * 13 * 1024, (
        "byte-loftet skal rumme fil-loftet ved den maalte gennemsnitsfil (13,0 KiB)"
    )
