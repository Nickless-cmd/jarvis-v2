from pathlib import Path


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
    import subprocess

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
    import subprocess
    import textwrap

    workflow = (
        Path(__file__).resolve().parents[1] / ".github" / "workflows" / "ci.yml"
    ).read_text(encoding="utf-8")
    start = workflow.index('if [[ "$PRE_COMMIT_REF_TYPE" == "tag" ]]')
    end = workflow.index("python scripts/validate_commit_attribution.py --pre-push")
    guard = textwrap.dedent(workflow[start:end])

    env = {**os.environ, **env_overrides}
    result = subprocess.run(
        ["bash", "-c", guard + '\nprintf "%s" "$PRE_COMMIT_FROM_REF"'],
        cwd=repo,
        env=env,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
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


def test_guard_uses_merge_base_when_force_push_makes_from_ref_unreachable(
    tmp_path: Path,
):
    """Målt 10/12-2026: force-push gav "fatal: Invalid revision range" i CI.

    Tom from-ref var første rettelse, men den validerer hele historikken
    siden baseline og fejler på historiske placeholder Run-ID'er (målt
    28/12-2026 på PR #58). Merge-basen giver rangen med præcis de
    force-push'ede commits.
    """
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    _git(repo, "config", "user.email", "t@example.com")
    _git(repo, "config", "user.name", "T")
    common = _commit(repo, "one")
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
        == common
    )


def test_guard_uses_merge_base_when_pull_request_base_moved(tmp_path: Path):
    """PR #58 28/12-2026: base.sha er base-tippen, ikke merge-basen.

    Main var flyttet siden PR-branch blev skabt, så base-tippen var ikke
    ancestor til head, from-ref blev tom, og jobbet genvaliderede hele
    historikken siden baseline (51 historiske placeholder-fejl), mens
    PR'ens egne commits validerede rent mod merge-basen.
    """
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    _git(repo, "config", "user.email", "t@example.com")
    _git(repo, "config", "user.name", "T")
    merge_base = _commit(repo, "base at branch point")
    _git(repo, "checkout", "-qb", "pr")
    pr_tip = _commit(repo, "pr work")
    _git(repo, "checkout", "-q", "-B", "main", merge_base)
    moved_base_tip = _commit(repo, "main moved on")

    resolved = _run_guard(
        repo,
        PRE_COMMIT_REF_TYPE="branch",
        PRE_COMMIT_FROM_REF=moved_base_tip,
        PRE_COMMIT_TO_REF=pr_tip,
    )

    assert resolved == merge_base
    assert _git(repo, "rev-list", f"{resolved}..{pr_tip}") == pr_tip


def test_guard_clears_from_ref_when_it_is_missing_from_history(tmp_path: Path):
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
            PRE_COMMIT_FROM_REF="f" * 40,
            PRE_COMMIT_TO_REF=tip,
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
