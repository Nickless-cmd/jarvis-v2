#!/usr/bin/env python3
"""Lav et renset, skrivebeskyttet inspect-snapshot til Nexus-workeren.

Snapshotet er kildekode + git-historik — uden hemmeligheder (.env, nøgler),
state, logs, byggeartefakter og node_modules. Det bruges af
``nexus_inspect_worker.py`` som eneste læserod.

Kør på Nexus (lokalt på maskinen, så rsync ikke går over nettet):

    python3 scripts/nexus_inspect_snapshot.py \
        --source /media/projects/jarvis-v2 --dest /srv/nexus-inspect/snapshot

Efter rsync gøres hele træet read-only (``chmod -R a-w``). Et eksisterende
snapshot gøres skrivbart først, så en ny kørsel kan overskrive det.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

EXCLUDES = [
    ".env", ".env.*", ".secrets.baseline",
    "node_modules/", "__pycache__/", "*.pyc",
    ".pytest_cache/", ".ruff_cache/",
    ".ab-eval/", ".worktrees/", ".dil-lag3-wip/", ".serena/", ".claude/", ".codex/",
    ".agents/", ".superpowers/", ".agent-briefs/", ".gpt-rea-tekst/",
    "apps/jarvis-desk/node_modules/", "apps/jarvis-desk/release/", "apps/jarvis-desk/dist-web*/",
    "apps/jarvisx/node_modules/", "apps/jarvisx/release/", "apps/jarvisx/dist/",
    "apps/mobile/node_modules/", "apps/mobile/android/",
    "*.db", "*.sqlite", "*.sqlite3", "*.pem", "*.key",
    "state/", "logs/",
]


def _git_restore_tracked(root: Path) -> None:
    """Gendan tracked filer som rensningen ekskluderede (de er offentlige i git).

    Uden dette ville ``inspect.status`` vise dem som slettede. Kun tracked
    filer gendannes — ekskluderede untracked filer (``.env``, state, logs,
    node_modules) kommer ikke tilbage.
    """
    if not (root / ".git").exists():
        return
    proc = subprocess.run(
        ["git", "-c", "core.hooksPath=/dev/null", "-C", str(root), "checkout", "--", "."],
        capture_output=True, text=True,
    )
    if proc.returncode != 0:
        raise RuntimeError((proc.stderr or "").strip()[:300] or f"git checkout exit {proc.returncode}")


def _chmod_tree(root: Path, *, writable: bool) -> None:
    mode_flag = "u+w" if writable else "a-w"
    proc = subprocess.run(["chmod", "-R", mode_flag, str(root)], capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError((proc.stderr or "").strip()[:300] or f"chmod exit {proc.returncode}")


def build_snapshot(source: Path, dest: Path) -> dict[str, object]:
    """Spejl ``source`` til ``dest`` med rensning og gør ``dest`` read-only."""
    if not source.is_dir():
        raise RuntimeError(f"kilden findes ikke: {source}")
    dest.mkdir(parents=True, exist_ok=True)
    if any(dest.iterdir()):
        _chmod_tree(dest, writable=True)
    cmd = ["rsync", "-a", "--delete"]
    for pattern in EXCLUDES:
        cmd.extend(["--exclude", pattern])
    cmd.extend([str(source) + "/", str(dest) + "/"])
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError((proc.stderr or "").strip()[:500] or f"rsync exit {proc.returncode}")
    _git_restore_tracked(dest)
    _chmod_tree(dest, writable=False)
    return {"source": str(source), "dest": str(dest), "readonly": True}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Renset read-only inspect-snapshot til Nexus")
    parser.add_argument("--source", default="/media/projects/jarvis-v2")
    parser.add_argument("--dest", default="/srv/nexus-inspect/snapshot")
    args = parser.parse_args(argv)
    result = build_snapshot(Path(args.source), Path(args.dest))
    sys.stdout.write(f"snapshot: {result['dest']} (read-only)\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
