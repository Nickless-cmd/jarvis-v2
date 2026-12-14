"""Execute Git commits with canonical attribution and no staging side effects."""

from __future__ import annotations

import logging
import os
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

from core.services.commit_attribution import (
    AttributionError,
    CommitAttribution,
    render_attributed_message,
)


@dataclass(frozen=True)
class AttributedCommitResult:
    """Process result plus the resulting commit hash when successful."""

    returncode: int
    stdout: str = ""
    stderr: str = ""
    sha: str = ""
    #: Sat naar git meldte fejl men commit'en blev lavet alligevel. Strukturelt
    #: felt og ikke en linje i `stdout`: maalt 10/11-2026 tabte
    #: `commit_paths_as_jarvis` noten, fordi den kun laeser `stdout` naar
    #: returncode != 0 — og her ER returncode netop 0.
    note: str = ""


def _git(
    repo: Path,
    *args: str,
    timeout: int,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        timeout=timeout,
        env=env,
    )


logger = logging.getLogger(__name__)


def _linjer(tekst: str) -> list[str]:
    """Beskeden som git gemmer den: uden tomme linjer og hale-mellemrum."""
    return [l.strip() for l in str(tekst or "").splitlines() if l.strip()]


def _besked_afveg(root: str, *, sendt: str, timeout: float) -> str:
    """Staar der i repoet det vi bad om? Tom streng = ingen afvigelse fundet.

    Readbacken nedenfor spoerger `rev-parse HEAD`. Den beviser AT der blev
    skrevet - aldrig HVAD. Og beskeden er det eneste i en commit der ikke kan
    rettes bagefter: `--amend` naar kun HEAD, og `pre-rebase` blokerer vejen
    til alt aeldre. En forvansket besked opdaget to commits senere er
    permanent. Sandheden om beskeden staar ogsaa i repoet - den blev bare
    aldrig spurgt.

    GRAENSE, maalt 2026-09-12: dette fanger IKKE skal-substitution i
    `--message "... `navn` ..."`. Den sker foer argv findes, saa `sendt` baerer
    allerede skaden og de to sider er enige. Den vej lukkes af
    `--message-file`, ikke af en readback. Her fanges det der sker MELLEM
    vaerktoejet og repoet: hooks der omskriver, tab under skrivning, afkortning.
    """
    laest = _git(root, "log", "-1", "--format=%B", timeout=min(timeout, 10))
    if laest.returncode != 0:
        # TRE TILSTANDE, IKKE TO. Tom streng betoed baade "beskeden matchede"
        # og "jeg kunne ikke laese den". Det er samme sammenklapning som
        # run_er_terminal blev rettet for: en gren der tier, laest som et goed.
        # En readback der ikke koerte er ikke det samme som en der sagde ja.
        uvist = (
            "ADVARSEL: kunne ikke efterproeve commit-beskeden "
            f"(git log gav exit={laest.returncode}). Beskeden er IKKE verificeret."
        )
        logger.warning("attributed_git_commit: %s", uvist)
        return uvist
    if _linjer(laest.stdout) == _linjer(sendt):
        return ""
    besked = (
        "ADVARSEL: commit-beskeden i repoet er ikke den vi sendte "
        f"(sendt {len(_linjer(sendt))} linjer, landede {len(_linjer(laest.stdout))}). "
        "Se den faktiske med: git log -1 --format=%B"
    )
    # Maalt 2026-09-12: af syv kaldere laeser SEKS kun stdout naar
    # returncode != 0 - paa succes tager de .sha og smider resten vaek.
    # Advarslen her fyrer netop paa succes-vejen, saa stdout alene ville
    # goere den usynlig for alle Jarvis' autonome commit-veje. Derfor logges
    # den ogsaa, uafhaengigt af hvem der kaldte.
    logger.warning("attributed_git_commit: %s", besked)
    return besked


_BLANKET_PATHSPECS = frozenset({".", "./", "*", "-A", "--all", ":.", ":/"})


def normalize_repo_path(path: str, *, repo: Path | None = None) -> str:
    """Normalize a user/tool path into a clean repo-relative POSIX path."""
    raw = str(path or "").strip().replace("\\", "/")
    if not raw:
        return ""
    if repo is not None:
        candidate = Path(raw)
        if candidate.is_absolute():
            try:
                raw = candidate.resolve().relative_to(Path(repo).resolve()).as_posix()
            except ValueError:  # path outside repo root — keep raw normalized path
                pass
    while raw.startswith("./") and len(raw) > 2:
        raw = raw[2:]
    if raw.endswith("/") and raw not in ("/", "./"):
        raw = raw.rstrip("/")
    return raw


def validate_explicit_paths(
    paths: Sequence[str],
    *,
    repo: Path | None = None,
) -> tuple[tuple[str, ...], str]:
    """Validate explicit file paths for shared-worktree commit safety.

    Rejects empty selections, directories, git pathspec magic (``:(...)``),
    and blanket pathspecs (``.``, ``*``, ``-A``, ``--all``) that would sweep
    another concurrent session's uncommitted work into this commit (measured
    2026-12-02 in commit ``ec0b71186``).
    """
    normalized: list[str] = []
    seen: set[str] = set()
    repo_root = Path(repo).resolve() if repo is not None else None
    for raw in paths:
        token = str(raw or "").strip()
        if not token:
            continue
        if token in _BLANKET_PATHSPECS or token.startswith("-") or token.startswith(":("):
            return (), (
                f"blanket or flag pathspec {token!r} is forbidden — pass explicit "
                "file paths so another session's files cannot be swept into this commit"
            )
        norm = normalize_repo_path(token, repo=repo)
        if (
            not norm
            or norm in _BLANKET_PATHSPECS
            or norm.startswith(":(")
            or any(ch in norm for ch in ("*", "?", "["))
        ):
            return (), (
                f"blanket or wildcard pathspec {token!r} is forbidden — pass explicit "
                "file paths so another session's files cannot be swept into this commit"
            )
        if repo_root is not None and (repo_root / norm).is_dir():
            return (), (
                f"directory pathspec {token!r} is forbidden — pass explicit "
                "file paths so another session's files in that directory cannot be "
                "staged or committed"
            )
        if norm not in seen:
            seen.add(norm)
            normalized.append(norm)
    if not normalized:
        return (), (
            "explicit file paths are required — implicit 'git add -A' / full-index "
            "commit is forbidden in a shared working tree"
        )
    return tuple(normalized), ""


def foreign_staged_paths(
    repo: Path,
    selected: Sequence[str],
    *,
    timeout: int = 15,
) -> tuple[str, ...]:
    """Return paths currently staged in the index outside ``selected``."""
    try:
        staged = _git(repo, "diff", "--cached", "--name-only", timeout=timeout)
    except (OSError, subprocess.SubprocessError) as exc:
        logger.debug("foreign_staged_paths: git diff --cached failed: %s", exc)
        return ()
    if staged.returncode != 0:
        return ()
    selected_set = {normalize_repo_path(p, repo=repo) for p in selected if str(p).strip()}
    foreign = [
        norm
        for line in staged.stdout.splitlines()
        if (norm := normalize_repo_path(line, repo=repo)) and norm not in selected_set
    ]
    return tuple(sorted(set(foreign)))


def _verify_staged_paths(
    repo: Path,
    paths: tuple[str, ...],
    *,
    timeout: int,
) -> str:
    if not paths:
        return ""
    staged = _git(repo, "diff", "--cached", "--name-only", "--", *paths, timeout=timeout)
    if staged.returncode != 0:
        return (staged.stderr or staged.stdout or "could not inspect staged paths").strip()
    staged_paths = set(staged.stdout.splitlines())
    missing = [path for path in paths if path not in staged_paths]
    if missing:
        return "paths are not staged: " + ", ".join(missing)
    clean = _git(repo, "diff", "--quiet", "--", *paths, timeout=timeout)
    if clean.returncode == 1:
        return "paths changed after staging: " + ", ".join(paths)
    if clean.returncode != 0:
        return (clean.stderr or "could not compare staged paths").strip()
    return ""


def commit_with_attribution(
    *,
    repo: Path,
    message: str,
    attribution: CommitAttribution,
    paths: Sequence[str] = (),
    author: str = "",
    timeout: int = 120,
    amend: bool = False,
) -> AttributedCommitResult:
    """Commit already-staged content with canonical audit trailers.

    The caller retains ownership of staging and path selection. When paths are
    supplied, each must be staged and byte-identical between index and working
    tree before Git is invoked.
    """

    root = Path(repo).resolve()
    raw_selected = tuple(str(path) for path in paths if str(path).strip())
    try:
        rendered = render_attributed_message(message, attribution)
    except AttributionError as exc:
        return AttributedCommitResult(returncode=2, stderr=str(exc))

    selected: tuple[str, ...] = ()
    if raw_selected:
        selected, path_error = validate_explicit_paths(raw_selected, repo=root)
        if path_error:
            return AttributedCommitResult(returncode=2, stderr=path_error)
    elif attribution.actor_type == "agent" and not amend:
        return AttributedCommitResult(
            returncode=2,
            stderr=(
                "explicit --path is required for agent commits — implicit "
                "full-index commit is forbidden in a shared working tree"
            ),
        )

    staging_error = _verify_staged_paths(root, selected, timeout=min(timeout, 15))
    if staging_error:
        return AttributedCommitResult(returncode=2, stderr=staging_error)

    # Git forbids path-limited commits during a merge. Keep the caller's
    # selection guarantee by requiring the complete index before committing it.
    merging = _git(root, "rev-parse", "-q", "--verify", "MERGE_HEAD", timeout=min(timeout, 10)).returncode == 0
    if merging and selected:
        staged = _git(root, "diff", "--cached", "--name-only", timeout=min(timeout, 15))
        if staged.returncode != 0 or set(staged.stdout.splitlines()) != set(selected):
            return AttributedCommitResult(returncode=2, stderr="merge paths must match the complete staged index")

    foreign_staged: tuple[str, ...] = ()
    if selected and not merging:
        foreign_staged = foreign_staged_paths(root, selected, timeout=min(timeout, 15))
    foreign_warn = ""
    if foreign_staged:
        preview = ", ".join(foreign_staged[:5])
        extra = f" (+{len(foreign_staged) - 5} mere)" if len(foreign_staged) > 5 else ""
        foreign_warn = (
            f"ADVARSEL: {len(foreign_staged)} anden/andre staged fil(er) uden for "
            f"valgte stier blev IKKE committet (kan tilhøre en anden session): "
            f"{preview}{extra}"
        )
        logger.warning("attributed_git_commit: %s", foreign_warn)

    message_path = ""
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            prefix="jarvis-commit-",
            suffix=".msg",
            delete=False,
        ) as handle:
            message_path = handle.name
            os.chmod(message_path, 0o600)
            handle.write(rendered)
            handle.flush()
            os.fsync(handle.fileno())

        command = ["commit", "-F", message_path]
        if amend:
            command.append("--amend")
        if author:
            command.extend(["--author", author])
        if selected and not merging:
            command.extend(["--", *selected])
        commit_env = None
        if amend:
            commit_env = os.environ.copy()
            commit_env["JARVIS_ATTRIBUTED_REWRITE"] = "1"
        head_before = _git(root, "rev-parse", "HEAD", timeout=min(timeout, 10))
        _sha_before = head_before.stdout.strip() if head_before.returncode == 0 else ""
        committed = _git(root, *command, timeout=timeout, env=commit_env)
        if committed.returncode != 0:
            # SPØRG OM HEAD FLYTTEDE SIG — tro ikke på exit-koden alene.
            #
            # Jarvis 4. sep: «git commit showed exit 1 (pre-commit hooks
            # "Passed") and the tree was clean afterwards — I re-ran the commit
            # believing it failed.» En commit der melder fejl efter at være
            # lykkedes inviterer til dubletter, og det er en dyr fejl at rette
            # bagefter.
            #
            # Jeg kunne ikke genskabe præcis hvilken hook der meldte fejl. Men
            # svaret behøver ikke afhænge af det: hvis HEAD peger et nyt sted
            # bagefter, ER der committet, uanset hvem der råbte. Sandheden står
            # i repoet, ikke i exit-koden.
            after = _git(root, "rev-parse", "HEAD", timeout=min(timeout, 10))
            _sha_after = after.stdout.strip() if after.returncode == 0 else ""
            if _sha_after and _sha_after != _sha_before:
                note = (
                    "commit LYKKEDES (HEAD flyttede sig), men git meldte "
                    f"exit={committed.returncode}. Kør ikke igen — det ville give en dublet."
                )
                _afvig = _besked_afveg(root, sendt=rendered, timeout=timeout)
                if _afvig:
                    note = note + "\n" + _afvig
                if foreign_warn:
                    note = note + "\n" + foreign_warn
                return AttributedCommitResult(
                    returncode=0,
                    stdout=(committed.stdout or "") + "\n" + note,
                    stderr=committed.stderr,
                    sha=_sha_after,
                    note=note,
                )
            return AttributedCommitResult(
                returncode=committed.returncode,
                stdout=committed.stdout,
                stderr=committed.stderr,
            )
        resolved = _git(root, "rev-parse", "HEAD", timeout=min(timeout, 10))
        sha = resolved.stdout.strip() if resolved.returncode == 0 else ""
        _afvig = _besked_afveg(root, sendt=rendered, timeout=timeout)
        notes = [n for n in (_afvig, foreign_warn) if n]
        joined_notes = "\n".join(notes)
        return AttributedCommitResult(
            returncode=0,
            stdout=(committed.stdout or "") + ("\n" + joined_notes if joined_notes else ""),
            stderr=committed.stderr,
            sha=sha,
            note=joined_notes,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return AttributedCommitResult(returncode=2, stderr=str(exc))
    finally:
        if message_path:
            try:
                Path(message_path).unlink()
            except OSError:
                pass
