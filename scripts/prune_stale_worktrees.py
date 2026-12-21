#!/usr/bin/env python3
"""Sikker, dry-run-first audit og oprydning af foraeldede git-worktrees.

Formaal:
  Beregnet til at opdage og fjerne akkumulerede stale worktrees (fx ad-hoc
  ``deploy-nexus-*``, ``jarvis-v2-deploy-*``, merge-/rebase-checkouts eller
  tomme agent-worktrees uden ucommitterede aendringer) UDEN nogensinde at slette
  levende eller uintegreret arbejde.

Sikkerhedsregler (fail-closed):
  * Hovedrepoet roeres aldrig.
  * Worktrees i brug af en koerende proces (tjekket mod ``/proc/*/cwd``, ``exe``
    og ``cmdline``) roeres aldrig.
  * Worktrees yngre end ``--min-age-days`` (default 1.0) roeres aldrig.
  * Worktrees hvis ``HEAD`` ikke er ancestor af ``--target-ref`` (default ``main``)
    roeres aldrig.
  * Dirty worktrees roeres aldrig — med den eneste smalle undtagelse af
    ``deploy-nexus-*``-worktrees hvor den ENESTE untracked post i
    ``git status --porcelain`` er ``apps/nexus/node_modules``.
  * Worktrees med en soester-``.gitdir`` eller ``refs/agent-work/<asg>`` med
    unmergede commits roeres aldrig.
  * Default er ``--dry-run`` (skriver/sletter intet). Angiv ``--apply`` for at
    udfoere sletningen.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable

_DEPLOY_NEXUS_NODE_MODULES = frozenset({
    "?? apps/nexus/node_modules",
    "?? apps/nexus/node_modules/",
})
_ASG_RE = re.compile(r"(asg-[0-9a-f]+)")


def _is_deploy_nexus_node_modules_only(st_lines: list[str]) -> bool:
    """Sandt kun hvis samtlige status-linjer er untracked ``apps/nexus/node_modules``."""
    for line in st_lines:
        stripped = line.strip()
        if stripped in _DEPLOY_NEXUS_NODE_MODULES:
            continue
        if stripped.startswith("?? apps/nexus/node_modules/"):
            continue
        return False
    return True


@dataclass(frozen=True)
class WorktreeAuditEntry:
    """Klassifikation af ét registreret git-worktree."""

    path: str
    head: str
    branch: str
    detached: bool
    exists: bool
    age_days: float | None
    in_use: bool
    on_target: bool
    dirty: bool
    action: str  # "keep" | "remove"
    reason: str


def _git(args: list[str], *, cwd: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )


def _active_process_blob() -> str:
    """Saml læsbare cwd/exe/cmdline-strenge fra /proc til proces-kollisionstjek."""
    if not os.path.isdir("/proc"):
        return ""
    parts: list[str] = []
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        for sub in ("cwd", "exe"):
            try:
                parts.append(os.readlink(f"/proc/{pid}/{sub}"))
            except OSError:  # processen forsvandt mellem listdir og readlink
                pass
        try:
            raw = Path(f"/proc/{pid}/cmdline").read_bytes()
        except OSError:  # processen forsvandt mellem listdir og læsning
            continue
        if raw:
            parts.append(raw.replace(b"\x00", b" ").decode("utf-8", "replace"))
    return "\n".join(parts)


def parse_worktree_porcelain(raw: str) -> list[dict[str, str | bool]]:
    """Parse ``git worktree list --porcelain`` til en liste af dicts."""
    entries: list[dict[str, str | bool]] = []
    cur: dict[str, str | bool] = {}
    for line in raw.splitlines():
        if not line.strip():
            if cur:
                entries.append(cur)
                cur = {}
            continue
        parts = line.split(" ", 1)
        cur[parts[0]] = parts[1] if len(parts) > 1 else True
    if cur:
        entries.append(cur)
    return entries


def _is_ancestor(repo: str, commit: str, target_ref: str) -> bool:
    if not commit:
        return False
    return _git(["merge-base", "--is-ancestor", commit, target_ref], cwd=repo).returncode == 0


def _gitdir_all_merged(repo: str, gitdir: str, target_ref: str) -> bool:
    proc = _git(["--git-dir", gitdir, "for-each-ref", "--format=%(objectname)"], cwd=repo)
    if proc.returncode != 0:
        return False
    shas = [s.strip() for s in proc.stdout.splitlines() if s.strip()]
    return all(_is_ancestor(repo, sha, target_ref) for sha in shas)


def audit_worktrees(
    repo: str,
    *,
    target_ref: str = "main",
    min_age_days: float = 1.0,
    now_ts: float | None = None,
    active_blob: str | None = None,
    protect_substrings: Iterable[str] = (),
) -> list[WorktreeAuditEntry]:
    """Auditér alle registrerede worktrees i ``repo`` uden bivirkninger."""
    repo_real = os.path.realpath(repo)
    now = time.time() if now_ts is None else now_ts
    proc_blob = _active_process_blob() if active_blob is None else active_blob
    protected = tuple(s for s in protect_substrings if s)

    wt_proc = _git(["worktree", "list", "--porcelain"], cwd=repo_real)
    if wt_proc.returncode != 0:
        raise RuntimeError(f"git worktree list fejlede: {wt_proc.stderr.strip()}")
    raw_entries = parse_worktree_porcelain(wt_proc.stdout)

    out: list[WorktreeAuditEntry] = []
    for idx, entry in enumerate(raw_entries):
        wt_path = str(entry.get("worktree") or "")
        head = str(entry.get("HEAD") or "")
        branch = str(entry.get("branch") or "")
        detached = bool(entry.get("detached", False))
        exists = os.path.isdir(wt_path)
        wt_real = os.path.realpath(wt_path) if wt_path else ""

        if idx == 0 or wt_real == repo_real:
            out.append(WorktreeAuditEntry(wt_path, head[:12], branch, detached, exists, None, True, True, False, "keep", "main_repo"))
            continue

        in_use = bool(wt_path and (wt_path in proc_blob or (wt_real and wt_real in proc_blob)))
        if any(tok in wt_path for tok in protected):
            in_use = True

        age_days: float | None = None
        if exists:
            try:
                mtime = os.stat(wt_path).st_mtime
                git_file = os.path.join(wt_path, ".git")
                if os.path.exists(git_file):
                    mtime = max(mtime, os.stat(git_file).st_mtime)
                age_days = round(max(0.0, (now - mtime) / 86400.0), 2)
            except OSError:
                age_days = None

        on_target = _is_ancestor(repo_real, head, target_ref)

        if in_use:
            out.append(WorktreeAuditEntry(wt_path, head[:12], branch, detached, exists, age_days, True, on_target, False, "keep", "active_process"))
            continue
        if not exists:
            out.append(WorktreeAuditEntry(wt_path, head[:12], branch, detached, False, None, False, on_target, False, "remove" if on_target else "keep", "prunable_missing_dir" if on_target else "missing_dir_unmerged"))
            continue
        if entry.get("locked"):
            out.append(WorktreeAuditEntry(wt_path, head[:12], branch, detached, True, age_days, False, on_target, False, "keep", "locked"))
            continue

        is_deploy_nexus = os.path.basename(wt_path).startswith("deploy-nexus-")
        status_args = ["-C", wt_path, "status", "--porcelain"]
        if is_deploy_nexus:
            status_args.append("--untracked-files=all")
        st_proc = _git(status_args, cwd=repo_real)
        if st_proc.returncode != 0:
            out.append(WorktreeAuditEntry(wt_path, head[:12], branch, detached, True, age_days, False, on_target, True, "keep", "status_error"))
            continue
        st_lines = [line for line in st_proc.stdout.splitlines() if line.strip()]
        if is_deploy_nexus:
            dirty = bool(st_lines) and not _is_deploy_nexus_node_modules_only(st_lines)
        else:
            dirty = bool(st_lines)

        if dirty:
            out.append(WorktreeAuditEntry(wt_path, head[:12], branch, detached, True, age_days, False, on_target, True, "keep", "uncommitted_changes"))
            continue
        if not on_target:
            out.append(WorktreeAuditEntry(wt_path, head[:12], branch, detached, True, age_days, False, False, False, "keep", "unmerged_commits"))
            continue
        if age_days is None or age_days < min_age_days:
            out.append(WorktreeAuditEntry(wt_path, head[:12], branch, detached, True, age_days, False, True, False, "keep", "too_recent"))
            continue

        gd = wt_path.rstrip("/") + ".gitdir"
        if os.path.isdir(gd) and not _gitdir_all_merged(repo_real, gd, target_ref):
            out.append(WorktreeAuditEntry(wt_path, head[:12], branch, detached, True, age_days, False, True, False, "keep", "unmerged_private_gitdir"))
            continue
        asg_m = _ASG_RE.search(wt_path)
        if asg_m:
            aw_ref = f"refs/agent-work/{asg_m.group(1)}"
            aw_proc = _git(["rev-parse", "--verify", "--quiet", aw_ref], cwd=repo_real)
            if aw_proc.returncode == 0 and not _is_ancestor(repo_real, aw_proc.stdout.strip(), target_ref):
                out.append(WorktreeAuditEntry(wt_path, head[:12], branch, detached, True, age_days, False, True, False, "keep", "unmerged_agent_work_ref"))
                continue

        reason = "stale_deploy_nexus" if is_deploy_nexus else "stale_clean_on_target"
        out.append(WorktreeAuditEntry(wt_path, head[:12], branch, detached, True, age_days, False, True, False, "remove", reason))

    return out


def apply_removals(repo: str, entries: list[WorktreeAuditEntry]) -> dict[str, object]:
    """Fjern kun de poster som ``audit_worktrees`` har markeret ``action='remove'``."""
    repo_real = os.path.realpath(repo)
    removed: list[str] = []
    errors: list[dict[str, str]] = []
    for entry in entries:
        if entry.action != "remove":
            continue
        if entry.exists:
            rm = _git(["worktree", "remove", "--force", entry.path], cwd=repo_real)
            if rm.returncode != 0:
                errors.append({"path": entry.path, "error": rm.stderr.strip() or rm.stdout.strip()})
                continue
        gd = entry.path.rstrip("/") + ".gitdir"
        if os.path.isdir(gd):
            shutil.rmtree(gd, ignore_errors=True)
        asg_m = _ASG_RE.search(entry.path)
        if asg_m:
            _git(["update-ref", "-d", f"refs/agent-work/{asg_m.group(1)}"], cwd=repo_real)
        if entry.branch.startswith("refs/heads/agent/"):
            _git(["branch", "-d", entry.branch.removeprefix("refs/heads/")], cwd=repo_real)
        if "/agent-worktrees/" in entry.path:
            try:
                os.rmdir(os.path.dirname(entry.path))
            except OSError:  # ikke tom eller allerede fjernet — intet at rydde
                pass
        removed.append(entry.path)
    _git(["worktree", "prune"], cwd=repo_real)
    return {"removed": removed, "errors": errors}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Dry-run-first audit og oprydning af stale git-worktrees.")
    parser.add_argument("--repo", default="/media/projects/jarvis-v2", help="Sti til git-repoet")
    parser.add_argument("--target-ref", default="main", help="Ref som HEAD skal være merget i (default: main)")
    parser.add_argument("--min-age-days", type=float, default=1.0, help="Minimumsalder i dage før sletning (default: 1.0)")
    parser.add_argument("--apply", action="store_true", help="Udfør sletning (default er dry-run)")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Skriv maskinlæsbart JSON-resultat")
    args = parser.parse_args(argv)

    entries = audit_worktrees(args.repo, target_ref=args.target_ref, min_age_days=args.min_age_days)
    to_remove = [e for e in entries if e.action == "remove"]
    to_keep = [e for e in entries if e.action == "keep"]
    applied = apply_removals(args.repo, entries) if args.apply else None

    payload = {
        "mode": "apply" if args.apply else "dry-run",
        "total": len(entries),
        "remove_candidates": len(to_remove),
        "keep_count": len(to_keep),
        "applied": applied,
        "entries": [asdict(e) for e in entries],
    }
    if args.as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        print(f"mode={payload['mode']} total={payload['total']} remove={payload['remove_candidates']} keep={payload['keep_count']}")
        if applied is not None:
            print(f"removed={len(applied['removed'])} errors={len(applied['errors'])}")
    return 0 if not (applied and applied["errors"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
