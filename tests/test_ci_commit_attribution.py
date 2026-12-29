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


def _load_validator():
    import importlib.util
    import sys

    root = Path(__file__).resolve().parents[1]
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    spec = importlib.util.spec_from_file_location(
        "validate_commit_attribution",
        root / "scripts" / "validate_commit_attribution.py",
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_historical_github_merge_exceptions_are_exactly_the_named_three():
    """29/12-2026: kun de tre allerede mergede GitHub-merges er undtaget.

    Listen er historisk og lukket. En generel merge-undtagelse ville lade
    fremtidige GitHub-standardmerges uden trailere passere, og det er netop
    den vej, der gjorde main rød på PR #68.
    """
    validator = _load_validator()

    assert validator.HISTORICAL_GITHUB_MERGE_EXCEPTIONS == {
        "a34f8f9dd177cf7578ae3b42051def7106827aa8": (
            "Merge pull request #63 from "
            "Nickless-cmd/muse/companion-fase1-navigation-outbox"
        ),
        "fdeb38ec8da20ef61131a15379ad3369d4ae43cd": (
            "Merge pull request #64 from "
            "Nickless-cmd/muse/companion-fase1-push-aabn"
        ),
        "6a7e00f7daa90b6e3790e2a44223b45002b39980": (
            "Merge pull request #68 from "
            "Nickless-cmd/finch/fase2-familie-deling"
        ),
    }


def _repo_with_merge(tmp_path: Path) -> tuple[Path, str, str]:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    _git(repo, "config", "user.email", "t@example.com")
    _git(repo, "config", "user.name", "T")
    _commit(repo, "base")
    _git(repo, "checkout", "-qb", "side")
    (repo / "side.txt").write_text("side\n", encoding="utf-8")
    _git(repo, "add", "side.txt")
    _git(repo, "commit", "-qm", "side work")
    _git(repo, "checkout", "-q", "-")
    (repo / "main.txt").write_text("main\n", encoding="utf-8")
    _git(repo, "add", "main.txt")
    _git(repo, "commit", "-qm", "main work")
    subject = "Merge pull request #999 from example/side"
    _git(repo, "merge", "-q", "--no-ff", "-m", subject, "side")
    return repo, _git(repo, "rev-parse", "HEAD"), subject


def test_named_historical_merge_passes_but_new_merge_without_trailers_fails(
    tmp_path: Path, monkeypatch
):
    validator = _load_validator()
    repo, merge_commit, subject = _repo_with_merge(tmp_path)

    # Ikke på listen: en ny GitHub-lignende merge uden trailere fejler.
    failures = validator.validate_range(repo, (merge_commit,))
    assert merge_commit in failures
    assert any("Actor must appear exactly once" in e for e in failures[merge_commit])

    # På listen med præcis emne og to forældre: den historiske undtagelse.
    monkeypatch.setattr(
        validator,
        "HISTORICAL_GITHUB_MERGE_EXCEPTIONS",
        {merge_commit: subject},
    )
    assert validator.validate_range(repo, (merge_commit,)) == {}

    # På listen, men emnet stemmer ikke: ingen undtagelse.
    monkeypatch.setattr(
        validator,
        "HISTORICAL_GITHUB_MERGE_EXCEPTIONS",
        {merge_commit: "Merge pull request #1000 from example/other"},
    )
    assert merge_commit in validator.validate_range(repo, (merge_commit,))


def test_historical_exception_does_not_cover_a_non_merge_commit(
    tmp_path: Path, monkeypatch
):
    validator = _load_validator()
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    _git(repo, "config", "user.email", "t@example.com")
    _git(repo, "config", "user.name", "T")
    subject = "Merge pull request #999 from example/side"
    commit = _commit(repo, subject)

    monkeypatch.setattr(
        validator,
        "HISTORICAL_GITHUB_MERGE_EXCEPTIONS",
        {commit: subject},
    )
    assert commit in validator.validate_range(repo, (commit,))
