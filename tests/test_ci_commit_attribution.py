from pathlib import Path
import subprocess

import pytest


def test_ci_validates_commit_attribution_for_push_and_pull_request():
    workflow = (
        Path(__file__).resolve().parents[1] / ".github" / "workflows" / "ci.yml"
    ).read_text(encoding="utf-8")

    assert "commit-attribution:" in workflow
    assert "fetch-depth: 0" in workflow
    assert "github.event.pull_request.base.sha" in workflow
    assert "github.event.before" in workflow
    assert "PRE_COMMIT_REF_TYPE: ${{ github.ref_type }}" in workflow
    assert 'PRE_COMMIT_FROM_REF="${PRE_COMMIT_TO_REF}^"' in workflow
    assert "scripts/validate_commit_attribution.py --pre-push" in workflow


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=repo, check=True, capture_output=True, text=True
    ).stdout.strip()


def _commit(repo: Path, message: str) -> str:
    (repo / "file.txt").write_text(message + "\n", encoding="utf-8")
    _git(repo, "add", "file.txt")
    _git(repo, "commit", "-qm", message)
    return _git(repo, "rev-parse", "HEAD")


def _run_guard(repo: Path, **env_overrides: str) -> str:
    """Kør den faktiske vagt-blok fra ci.yml og returnér den resulterende from-ref."""
    import os
    import textwrap

    workflow = (
        Path(__file__).resolve().parents[1] / ".github" / "workflows" / "ci.yml"
    ).read_text(encoding="utf-8")
    block = "        run: |\n"
    start = workflow.index(block, workflow.index("Validate outgoing commit attribution")) + len(block)
    end = workflow.index("python scripts/validate_commit_attribution.py --pre-push")
    guard = textwrap.dedent(workflow[start:end])

    env = {**os.environ, "GITHUB_EVENT_NAME": "push", **env_overrides}
    result = subprocess.run(
        ["bash", "-e", "-c", guard + '\nprintf "%s" "$PRE_COMMIT_FROM_REF"'],
        cwd=repo,
        env=env,
        capture_output=True,
        text=True,
    )
    result.check_returncode()
    return result.stdout


def test_guard_keeps_from_ref_when_it_is_an_ancestor(tmp_path: Path):
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    _git(repo, "config", "user.email", "t@example.com")
    _git(repo, "config", "user.name", "T")
    first = _commit(repo, "one")
    second = _commit(repo, "two")

    assert (
        _run_guard(
            repo,
            PRE_COMMIT_REF_TYPE="branch",
            PRE_COMMIT_FROM_REF=first,
            PRE_COMMIT_TO_REF=second,
        )
        == first
    )


def test_guard_clears_from_ref_when_force_push_makes_it_unreachable(tmp_path: Path):
    """Målt 10/12-2026: force-push gav "fatal: Invalid revision range" i CI."""
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    _git(repo, "config", "user.email", "t@example.com")
    _git(repo, "config", "user.name", "T")
    _commit(repo, "one")
    _git(repo, "checkout", "-qb", "side")
    abandoned = _commit(repo, "abandoned tip")
    _git(repo, "checkout", "-q", "-B", "main", "HEAD~1")
    new_tip = _commit(repo, "rebased tip")

    assert _git(repo, "cat-file", "-e", f"{abandoned}^{{commit}}") == ""

    assert (
        _run_guard(
            repo,
            PRE_COMMIT_REF_TYPE="branch",
            PRE_COMMIT_FROM_REF=abandoned,
            PRE_COMMIT_TO_REF=new_tip,
        )
        == ""
    )


def test_guard_clears_from_ref_for_zero_sha_and_tag_pushes(tmp_path: Path):
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    _git(repo, "config", "user.email", "t@example.com")
    _git(repo, "config", "user.name", "T")
    tip = _commit(repo, "one")

    assert (
        _run_guard(
            repo,
            PRE_COMMIT_REF_TYPE="branch",
            PRE_COMMIT_FROM_REF="0" * 40,
            PRE_COMMIT_TO_REF=tip,
        )
        == ""
    )
    assert (
        _run_guard(
            repo,
            PRE_COMMIT_REF_TYPE="tag",
            PRE_COMMIT_FROM_REF="0" * 40,
            PRE_COMMIT_TO_REF=tip,
        )
        == f"{tip}^"
    )


def _pr_guard(repo, base, head):
    return _run_guard(
        repo, GITHUB_EVENT_NAME="pull_request", PRE_COMMIT_REF_TYPE="branch",
        PRE_COMMIT_FROM_REF=base, PRE_COMMIT_TO_REF=head,
    )


def test_pr_validates_only_branch_commits_when_base_advances(tmp_path: Path):
    from scripts.validate_commit_attribution import commits_in_enforced_range, validate_range

    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "user.email", "t@example.com")
    _git(tmp_path, "config", "user.name", "T")
    baseline = _commit(tmp_path, "baseline")
    fork = _commit(tmp_path, "already on main, no trailers")
    base = _commit(tmp_path, "main advanced")
    _git(tmp_path, "checkout", "-qb", "feature", fork)
    head = _commit(tmp_path, "new PR commit without attribution")
    for tip in (fork, base):
        start = _pr_guard(tmp_path, tip, head)
        commits = commits_in_enforced_range(tmp_path, baseline, start, head)
        assert commits == (head,)
        assert set(validate_range(tmp_path, commits)) == {head}


def test_pr_refuses_missing_or_unrelated_history(tmp_path: Path):
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "user.email", "t@example.com")
    _git(tmp_path, "config", "user.name", "T")
    base = _commit(tmp_path, "main")
    _git(tmp_path, "checkout", "--orphan", "other")
    unrelated = _commit(tmp_path, "unrelated")
    for invalid in ("", "0" * 40, "a" * 40, unrelated):
        with pytest.raises(subprocess.CalledProcessError):
            _pr_guard(tmp_path, base, invalid)
        with pytest.raises(subprocess.CalledProcessError):
            _pr_guard(tmp_path, invalid, base)
