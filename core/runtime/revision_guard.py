"""Kontrakt-revisionsvagt mod blandede revisioner i sikkerhedslaget.

Målt 2/12-2026 (commits `294b4d1a0` og `a9dd10eee`): `jarvis-api` og
`jarvis-runtime` kørte direkte fra `/media/projects/jarvis-v2`. `mcp_server.py`
blev indlæst ved boot, mens `core/services/mcp_capabilities.py` først blev
lazy-importeret inde i `CapabilityGate.on_call_tool` EFTER filen var opdateret
på disk. Resultatet var gammel kalder (uden `uid`) mod ny callee (kræver `uid`)
→ alle MCP-kald afvist, også for owner.

Strukturelt løses fejlklassen kun ved at køre tjenesterne fra et uforanderligt
deploy-worktree pr. release-SHA. Dette modul leverer den afgrænsede vagt og
kontraktliste, som kan nægte opstart (eller afsløre drift efter boot) når en
kontrakt-bærende fil i sikkerhedslaget er nyere end processtart, afviger fra
`HEAD`, eller er ændret på disk efter processtart.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
from pathlib import Path
import subprocess
import time

#: Processtart-tidspunktet (Unix-epoch i sekunder), målt når modulet indlæses.
PROCESS_BOOT_EPOCH: float = time.time()

#: Afgrænset liste af kontrakt-bærende filer i sikkerheds-/autorisationslaget.
#: Dækker både boot-indlæste kaldere og lazy-only callees kortlagt 2/12-2026.
SECURITY_CONTRACT_FILES: tuple[str, ...] = (
    "apps/api/jarvis_api/mcp_server.py",
    "core/services/mcp_capabilities.py",
    "core/services/principal_mandate.py",
    "core/runtime/db_agent_mandate.py",
    "core/services/nexus_collaboration.py",
    "core/eventbus/bus.py",
    "core/eventbus/context.py",
    "apps/api/jarvis_api/middleware/jarvisx_user_routing.py",
    "apps/api/jarvis_api/middleware/security_headers.py",
    "apps/api/jarvis_api/middleware/internal_loopback.py",
    "apps/api/jarvis_api/middleware/anthropic_auth.py",
    "core/services/file_links.py",
    "core/runtime/jarvisx_auth.py",
    "core/runtime/db_devices.py",
    "core/runtime/token_renewal.py",
    "core/runtime/refresh_tokens.py",
    "core/runtime/ws_auth.py",
    "core/services/eventbus_central_bridge.py",
    "core/services/override_store.py",
    "core/identity/session_access.py",
    "core/identity/household.py",
    "core/identity/user_db.py",
)


class MixedRevisionError(RuntimeError):
    """Rejses når sikkerhedslagets filer på disk ikke matcher en samlet revision."""

    def __init__(self, violations: tuple[str, ...]) -> None:
        self.violations: tuple[str, ...] = tuple(violations)
        summary = "; ".join(self.violations)
        super().__init__(f"blandede revisioner i sikkerhedslaget: {summary}")


@dataclass(frozen=True)
class FileStamp:
    """Målt tilstand (mtime + sha256) for én kontrakt-bærende fil på disk."""

    rel_path: str
    mtime: float
    sha256: str


@dataclass(frozen=True)
class RevisionSnapshot:
    """Fastfrosset boot-øjebliksbillede af sikkerhedslagets kontrakt-filer."""

    repo_root: Path
    process_start_epoch: float
    head_sha: str | None
    files: dict[str, FileStamp]


def _sha256_file(path: Path) -> str:
    """Beregn SHA-256 hex-digest af en fil uden skjulte sideeffekter."""
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _git_head_sha(repo_root: Path) -> str | None:
    """Returnér HEAD-SHA hvis `repo_root` er et git-repo, ellers None."""
    try:
        proc = subprocess.run(
            ["git", "-C", str(repo_root), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):  # git er valgfri uden for et git-repo; manglende HEAD afvises kun ved require_clean_head=True
        return None
    if proc.returncode != 0:
        return None
    return proc.stdout.strip() or None


def _git_dirty_paths(repo_root: Path, rel_paths: tuple[str, ...]) -> tuple[str, ...]:
    """Returnér de stier blandt `rel_paths` der afviger fra git HEAD (inkl. untracked)."""
    if not rel_paths:
        return ()
    proc = subprocess.run(
        [
            "git",
            "-C",
            str(repo_root),
            "status",
            "--porcelain",
            "--untracked-files=all",
            "--",
            *rel_paths,
        ],
        capture_output=True,
        text=True,
        timeout=5,
        check=False,
    )
    if proc.returncode != 0:
        raise MixedRevisionError(
            (f"git status fejlede for {repo_root}: {(proc.stderr or '').strip()}",)
        )
    dirty: list[str] = []
    for line in proc.stdout.splitlines():
        if len(line) >= 4:
            dirty.append(line[3:].strip())
    return tuple(dirty)


def snapshot_contract_files(
    repo_root: Path | str,
    files: tuple[str, ...] = SECURITY_CONTRACT_FILES,
    *,
    process_start_epoch: float | None = None,
) -> RevisionSnapshot:
    """Læs mtime og SHA-256 for de angivne kontrakt-filer uden at afvise."""
    root = Path(repo_root).resolve()
    start = PROCESS_BOOT_EPOCH if process_start_epoch is None else float(process_start_epoch)
    stamps: dict[str, FileStamp] = {}
    missing: list[str] = []
    for rel in files:
        full = root / rel
        if not full.is_file():
            missing.append(f"missing_file:{rel}")
            continue
        stat = full.stat()
        stamps[rel] = FileStamp(
            rel_path=rel,
            mtime=float(stat.st_mtime),
            sha256=_sha256_file(full),
        )
    if missing:
        raise MixedRevisionError(tuple(missing))
    return RevisionSnapshot(
        repo_root=root,
        process_start_epoch=start,
        head_sha=_git_head_sha(root),
        files=stamps,
    )


def assert_boot_revision_consistent(
    repo_root: Path | str,
    files: tuple[str, ...] = SECURITY_CONTRACT_FILES,
    *,
    process_start_epoch: float | None = None,
    require_clean_head: bool = False,
) -> RevisionSnapshot:
    """Boot-vagt: nægt start hvis en kontrakt-bærende fil er nyere end processtart.

    Når `require_clean_head=True` afvises opstart også hvis en kontrakt-bærende
    fil i arbejdstræet afviger fra git `HEAD`.
    """
    snapshot = snapshot_contract_files(
        repo_root,
        files=files,
        process_start_epoch=process_start_epoch,
    )
    violations: list[str] = []
    for rel, stamp in snapshot.files.items():
        if stamp.mtime > snapshot.process_start_epoch:
            delta = stamp.mtime - snapshot.process_start_epoch
            violations.append(
                f"newer_than_boot:{rel} (+{delta:.3f}s efter processtart)"
            )
    if require_clean_head:
        if snapshot.head_sha is None:
            violations.append(f"no_git_head:{snapshot.repo_root}")
        else:
            for dirty in _git_dirty_paths(snapshot.repo_root, tuple(files)):
                violations.append(f"dirty_vs_head:{dirty}")
    if violations:
        raise MixedRevisionError(tuple(violations))
    return snapshot


def assert_runtime_unchanged(snapshot: RevisionSnapshot) -> None:
    """Runtime-vagt: afvis hvis en kontrakt-fil er ændret på disk efter boot.

    Fanger den præcise fejlklasse fra 2/12-2026: processen startede rent ved
    `snapshot.process_start_epoch`, men en fil på disk blev muteret før et
    senere lazy-import-kald.
    """
    violations: list[str] = []
    for rel, expected in snapshot.files.items():
        full = snapshot.repo_root / rel
        if not full.is_file():
            violations.append(f"missing_file:{rel}")
            continue
        current_mtime = float(full.stat().st_mtime)
        current_sha = _sha256_file(full)
        if current_mtime > snapshot.process_start_epoch:
            delta = current_mtime - snapshot.process_start_epoch
            violations.append(
                f"newer_than_boot:{rel} (+{delta:.3f}s efter processtart)"
            )
        if current_sha != expected.sha256:
            violations.append(
                f"content_changed:{rel} ({expected.sha256[:12]}->{current_sha[:12]})"
            )
    if violations:
        raise MixedRevisionError(tuple(violations))
