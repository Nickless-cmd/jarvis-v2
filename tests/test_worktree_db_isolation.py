"""Tests for JARVIS_DB_PATH og fail-closed worktree-DB-resolver (side-0eb36dbc61).

Beviser at kode i en agent-worktree ikke kan pege på eller åbne den delte
produktionsdatabase (hverken via default, JARVIS_DB_PATH, symlink, relativ sti,
SQLite file:-URI, WAL/SHM-søskende eller spoofet HOME), mens en eksplicit
isoleret JARVIS_DB_PATH / JARVIS_STATE_DIR / JARVIS_HOME virker som forventet.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from core.runtime import config

_REPO_ROOT = Path(__file__).resolve().parents[1]


def _lav_main_checkout(base: Path) -> Path:
    repo = base / "jarvis-v2"
    (repo / ".git").mkdir(parents=True)
    return repo


def _lav_agent_worktree(base: Path) -> Path:
    wt = base / "state" / "agent-worktrees" / "agent-abc" / "asg-123"
    wt.mkdir(parents=True)
    (wt / ".git").write_text(
        f"gitdir: {base}/jarvis-v2/.git/worktrees/asg-123\n",
        encoding="utf-8",
    )
    return wt


def _lav_linked_worktree(base: Path) -> Path:
    wt = base / "ekstern-checkout"
    wt.mkdir(parents=True)
    (wt / ".git").write_text(
        f"gitdir: {base}/jarvis-v2/.git/worktrees/asg-999\n",
        encoding="utf-8",
    )
    return wt


def _lav_privat_gitdir_worktree(base: Path) -> Path:
    wt = base / "sandbox-work"
    wt.mkdir(parents=True)
    (wt / ".git").write_text(
        f"gitdir: {base}/asg-777.gitdir\n",
        encoding="utf-8",
    )
    return wt


# ── Detektion af agent-worktree ─────────────────────────────────────────────


def test_is_agent_worktree_genkender_worktree_typer_og_frikender_main(tmp_path):
    main_repo = _lav_main_checkout(tmp_path)
    agent_wt = _lav_agent_worktree(tmp_path)
    linked_wt = _lav_linked_worktree(tmp_path)
    privat_wt = _lav_privat_gitdir_worktree(tmp_path)
    sti_uden_git = tmp_path / "agent-worktrees" / "agent-1" / "asg-1"
    sti_uden_git.mkdir(parents=True)

    assert config.is_agent_worktree(project_root=main_repo) is False
    assert config.is_agent_worktree(project_root=agent_wt) is True
    assert config.is_agent_worktree(project_root=linked_wt) is True
    assert config.is_agent_worktree(project_root=privat_wt) is True
    assert config.is_agent_worktree(project_root=sti_uden_git) is True
    assert config.is_agent_worktree(project_root=main_repo, cwd=agent_wt) is True


# ── Fail-closed resolver mod delt live-DB ───────────────────────────────────


def test_resolver_naegter_delt_live_db_fra_agent_worktree(tmp_path):
    live_home = tmp_path / "bruger"
    live_db = live_home / ".jarvis-v2" / "state" / "jarvis.db"
    live_db.parent.mkdir(parents=True)
    wt = _lav_agent_worktree(tmp_path)

    # 1) Default uden env-variabler
    with pytest.raises(config.WorktreeLiveDbError, match="delt"):
        config.resolve_db_path(
            environ={"HOME": str(live_home)},
            project_root=wt,
            live_db=live_db,
        )

    # 2) Eksplicit JARVIS_DB_PATH der peger direkte på live-DB
    with pytest.raises(config.WorktreeLiveDbError):
        config.resolve_db_path(
            environ={"HOME": str(tmp_path / "anden"), "JARVIS_DB_PATH": str(live_db)},
            project_root=wt,
            live_db=live_db,
        )

    # 3) Symlink til live-DB
    link = tmp_path / "snedig.db"
    link.symlink_to(live_db)
    with pytest.raises(config.WorktreeLiveDbError):
        config.resolve_db_path(
            environ={"JARVIS_DB_PATH": str(link)},
            project_root=wt,
            live_db=live_db,
        )

    # 4) Relativ sti der opløses til live-DB
    rel_target = live_db.parent / "agent-worktrees" / "agent-abc" / "asg-123" / ".." / ".." / ".." / "jarvis.db"
    with pytest.raises(config.WorktreeLiveDbError):
        config.resolve_db_path(
            environ={"JARVIS_DB_PATH": str(rel_target)},
            project_root=wt,
            live_db=live_db,
        )

    # 5) WAL/SHM-søskende samt anden fil i produktionens delte state-mappe
    for forbudt in (
        f"{live_db}-wal",
        f"{live_db}-shm",
        f"{live_db}-journal",
        str(live_db.parent / "anden.db"),
        f"file:{live_db}?mode=ro",
        f"file://{live_db}?mode=rw",
    ):
        with pytest.raises(config.WorktreeLiveDbError):
            config.ensure_safe_db_path(forbudt, project_root=wt, live_db=live_db)


def test_resolver_tillader_isoleret_jarvis_db_path_fra_worktree(tmp_path):
    live_db = tmp_path / "bruger" / ".jarvis-v2" / "state" / "jarvis.db"
    wt = _lav_agent_worktree(tmp_path)

    # Isoleret DB i tmp
    iso_tmp = tmp_path / "isoleret" / "jarvis.db"
    assert (
        config.resolve_db_path(
            environ={"JARVIS_DB_PATH": str(iso_tmp)},
            project_root=wt,
            live_db=live_db,
        )
        == iso_tmp
    )

    # Isoleret DB inde i selve worktree-mappen (under state/agent-worktrees/...)
    wt_under_live_state = live_db.parent / "agent-worktrees" / "agent-abc" / "asg-123"
    wt_under_live_state.mkdir(parents=True)
    wt_local_db = wt_under_live_state / ".runtime" / "jarvis.db"
    assert (
        config.resolve_db_path(
            environ={"JARVIS_DB_PATH": str(wt_local_db)},
            project_root=wt_under_live_state,
            live_db=live_db,
        )
        == wt_local_db
    )

    # JARVIS_DB_PATH slår JARVIS_STATE_DIR og JARVIS_HOME
    assert (
        config.resolve_db_path(
            environ={
                "JARVIS_HOME": str(tmp_path / "h"),
                "JARVIS_STATE_DIR": str(tmp_path / "s"),
                "JARVIS_DB_PATH": str(iso_tmp),
            },
            project_root=wt,
            live_db=live_db,
        )
        == iso_tmp
    )


def test_resolver_tillader_live_db_fra_hovedrepo(tmp_path):
    live_home = tmp_path / "bruger"
    live_db = live_home / ".jarvis-v2" / "state" / "jarvis.db"
    main_repo = _lav_main_checkout(tmp_path)

    got = config.resolve_db_path(
        environ={"HOME": str(live_home)},
        project_root=main_repo,
        live_db=live_db,
    )
    assert got == live_db


# ── End-to-end subprocess-bevis uden pytest-test-vagt ───────────────────────


def _clean_agent_env(*, extra: dict[str, str] | None = None) -> dict[str, str]:
    """Miljø uden pytest-vagter, så kun worktree-resolveren/-vagten beskytter live-DB."""
    env = {
        k: v
        for k, v in os.environ.items()
        if k
        not in (
            "JARVIS_TEST_GUARD",
            "JARVIS_TEST_PROD_DB",
            "PYTEST_CURRENT_TEST",
            "JARVIS_HOME",
            "JARVIS_STATE_DIR",
            "JARVIS_DB_PATH",
        )
    }
    if extra:
        env.update(extra)
    return env


def test_subprocess_i_worktree_kan_ikke_ramme_live_db_uden_pytest_vagt(tmp_path):
    """Beviser at en ren Python-proces i et worktree (uden JARVIS_TEST_GUARD)
    afvises fail-closed ved resolve_db_path(), db_core.connect(), init_db() og
    direkte sqlite3.connect(), og at JARVIS_DB_PATH til isoleret sti virker."""
    fake_wt = _lav_agent_worktree(tmp_path)
    isolated_db = tmp_path / "wt-isolated" / "jarvis.db"

    # 1) Uden JARVIS_DB_PATH og med cwd i en agent-worktree skal alle 4 veje afvise live-DB.
    kode_afvis = (
        "import sqlite3, sys\n"
        "sys.path.insert(0, %r)\n"
        "from core.runtime import config, db_core, db\n"
        "live = config.live_db_path()\n"
        "assert config.is_agent_worktree(), 'forventede worktree-detektion'\n"
        "def tjek(navn, fn):\n"
        "    try:\n"
        "        fn()\n"
        "    except config.WorktreeLiveDbError:\n"
        "        print(f'BLOKERET:{navn}')\n"
        "        return\n"
        "    raise SystemExit(f'SLAP_IGENNEM:{navn}')\n"
        "tjek('resolve', lambda: config.resolve_db_path())\n"
        "tjek('connect', lambda: db_core.connect())\n"
        "tjek('init_db', lambda: db.init_db())\n"
        "tjek('sqlite3', lambda: sqlite3.connect(str(live)))\n"
        % str(_REPO_ROOT)
    )
    ud = subprocess.run(
        [sys.executable, "-c", kode_afvis],
        cwd=str(fake_wt),
        env=_clean_agent_env(),
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert ud.returncode == 0, f"stdout={ud.stdout}\nstderr={ud.stderr}"
    for navn in ("resolve", "connect", "init_db", "sqlite3"):
        assert f"BLOKERET:{navn}" in ud.stdout, ud.stdout

    # 1b) Selv med spoofet HOME og eksplicit JARVIS_DB_PATH pegende på live-DB afvises worktree.
    live_db = config.live_db_path()
    ud_spoof = subprocess.run(
        [sys.executable, "-c", kode_afvis],
        cwd=str(fake_wt),
        env=_clean_agent_env(extra={"HOME": str(tmp_path / "fake-home"), "JARVIS_DB_PATH": str(live_db)}),
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert ud_spoof.returncode == 0, f"stdout={ud_spoof.stdout}\nstderr={ud_spoof.stderr}"
    for navn in ("resolve", "connect", "init_db", "sqlite3"):
        assert f"BLOKERET:{navn}" in ud_spoof.stdout, ud_spoof.stdout

    # 2) Med eksplicit JARVIS_DB_PATH til en isoleret fil skal resolve + connect virke.
    kode_tillad = (
        "import sys\n"
        "from pathlib import Path\n"
        "sys.path.insert(0, %r)\n"
        "from core.runtime import config, db_core\n"
        "expected = Path(%r)\n"
        "assert config.DB_PATH == expected, config.DB_PATH\n"
        "assert db_core.DB_PATH == expected, db_core.DB_PATH\n"
        "assert config.resolve_db_path() == expected\n"
        "with db_core.connect() as conn:\n"
        "    conn.execute('CREATE TABLE probe(v TEXT)')\n"
        "    conn.execute(\"INSERT INTO probe(v) VALUES ('ok')\")\n"
        "    conn.commit()\n"
        "    val = conn.execute('SELECT v FROM probe').fetchone()[0]\n"
        "print('OK:' + val)\n"
        % (str(_REPO_ROOT), str(isolated_db))
    )
    ud2 = subprocess.run(
        [sys.executable, "-c", kode_tillad],
        cwd=str(fake_wt),
        env=_clean_agent_env(extra={"JARVIS_DB_PATH": str(isolated_db)}),
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert ud2.returncode == 0, f"stdout={ud2.stdout}\nstderr={ud2.stderr}"
    assert "OK:ok" in ud2.stdout
    assert isolated_db.is_file()
