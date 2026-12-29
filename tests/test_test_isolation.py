"""OS-håndhævet testisolation: bwrap-argv'en, maskeringen og de negative kontroller.

Grænsen er mount-namespace'et: produktions-state erstattes af en tom, read-only
tmpfs, så hverken barn, børnebarn eller direkte ``sqlite3.connect`` kan åbne
basen — uanset miljøflag, HOME eller monkeypatch. Negative kontroller måler mod
den maskerede (tomme) produktions-state i det kørende namespace, så et fejlet
værn ikke selv kan ramme den ægte. Nestede navnerum er ikke tilladt i containeren
(målt 17/12-2026), så kontrollerne kører i det namespace conftest allerede har
etableret.
"""
from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from core.services import test_isolation as ti

_REPO = Path(__file__).resolve().parents[1]


def test_prod_state_dirs_daekker_home_env_og_state_dir(tmp_path):
    env = {
        "HOME": str(tmp_path),
        "JARVIS_HOME": str(tmp_path / "flyttet"),
        "JARVIS_STATE_DIR": str(tmp_path / "egen-state"),
    }
    dirs = ti.prod_state_dirs(env, home=tmp_path)
    assert (tmp_path / ".jarvis-v2" / "state").resolve() in dirs
    assert (tmp_path / "flyttet" / "state").resolve() in dirs
    assert (tmp_path / "egen-state").resolve() in dirs


def test_prod_state_dirs_udleder_symlink_til_maalet(tmp_path):
    ægte = tmp_path / "ægte-state"
    ægte.mkdir()
    link = tmp_path / ".jarvis-v2" / "state"
    link.parent.mkdir(parents=True)
    link.symlink_to(ægte)
    dirs = ti.prod_state_dirs({"HOME": str(tmp_path)}, home=tmp_path)
    assert ægte.resolve() in dirs


def test_build_bwrap_argv_er_readonly_rod_og_maskerer_prod(tmp_path):
    syn = tmp_path / "syntetisk-produktion"
    syn.mkdir()
    argv = ti.build_bwrap_argv(
        sys.executable, ["tests/x.py", "-q"], prod_dirs=[syn], cwd=str(_REPO)
    )
    assert "--ro-bind" in argv and argv[argv.index("--ro-bind") + 1 :][:2] == ["/", "/"]
    assert "--bind" not in argv, "ingen generel skrivbar binding"
    i = argv.index(str(syn))
    assert argv[i - 1] == "--tmpfs"
    assert argv[i + 1] == "--remount-ro" and argv[i + 2] == str(syn)
    assert "JARVIS_TEST_NS" in argv and "1" in argv


def test_agent_worktree_under_skygget_state_bindes_tilbage_mellem_tmpfs_og_remount(tmp_path):
    """Worktree'et ligger inde i den skyggede state-mappe: uden bindet tilbage dør --chdir."""
    state = tmp_path / ".jarvis-v2" / "state"
    wt = state / "agent-worktrees" / "agent-abc" / "asg-1"
    (wt / "apps").mkdir(parents=True)
    argv = ti.build_bwrap_argv(
        sys.executable, ["tests/x.py", "-q"], prod_dirs=[state], cwd=str(wt / "apps")
    )
    tmpfs_i = argv.index(str(state))
    bind_i = argv.index(str(wt))
    ro_i = argv.index("--remount-ro")
    assert argv[tmpfs_i - 1] == "--tmpfs"
    assert argv[bind_i - 1] == "--bind" and argv[bind_i + 1] == str(wt)
    assert tmpfs_i < bind_i < ro_i, "bindet skal ligge EFTER tmpfs og FØR remount-ro"
    assert not any(a == "--bind" and argv[j + 2] == str(state) for j, a in enumerate(argv))


def test_cwd_i_den_skyggede_mappe_selv_bindes_ikke_tilbage(tmp_path):
    """Produktions-state selv må aldrig bindes tilbage — kun en agent-worktree under den."""
    state = tmp_path / ".jarvis-v2" / "state"
    state.mkdir(parents=True)
    argv = ti.build_bwrap_argv(
        sys.executable, ["tests/x.py", "-q"], prod_dirs=[state], cwd=str(state)
    )
    assert "--bind" not in argv


def test_ensure_isolated_er_fail_closed_naar_marker_sat_men_prod_synlig(tmp_path, monkeypatch):
    hjem = tmp_path / "hjem"
    (hjem / ".jarvis-v2" / "state").mkdir(parents=True)
    (hjem / ".jarvis-v2" / "state" / "jarvis.db").write_bytes(b"")
    monkeypatch.setenv("HOME", str(hjem))
    monkeypatch.delenv("JARVIS_HOME", raising=False)
    monkeypatch.delenv("JARVIS_STATE_DIR", raising=False)
    monkeypatch.setenv(ti.NS_ENV, "1")
    with pytest.raises(RuntimeError, match="stadig synlig"):
        ti.ensure_isolated([])


def test_miljoevariablen_alene_erklærer_ikke_isolation(tmp_path, monkeypatch):
    """Et state-dir der ikke er dækket af tmpfs er ikke isoleret — uanset flaget.

    `mount_fstype` monkeypatches fordi tmp_path ligger under /tmp, som ER en tmpfs
    inde i det isolerede namespace — ellers ville målingen se «maskeret» på et
    tilfældigt tmp-dir.
    """
    hjem = tmp_path / "hjem"
    (hjem / ".jarvis-v2" / "state").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(hjem))
    monkeypatch.delenv("JARVIS_HOME", raising=False)
    monkeypatch.delenv("JARVIS_STATE_DIR", raising=False)
    monkeypatch.setenv(ti.NS_ENV, "1")
    monkeypatch.setattr(ti, "mount_fstype", lambda p: "ext4")
    with pytest.raises(RuntimeError, match="erklærer ingen isolation"):
        ti.ensure_isolated([])


def test_ensure_isolated_er_noedt_naar_ingen_prod_findes(tmp_path, monkeypatch):
    monkeypatch.delenv(ti.NS_ENV, raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("JARVIS_HOME", raising=False)
    monkeypatch.delenv("JARVIS_STATE_DIR", raising=False)
    assert ti.ensure_isolated([]) is False


def _kraev_isolerede_namespace() -> Path:
    """Kun i den isolerede testvej (conftest har re-exec'et under bwrap)."""
    if os.environ.get(ti.NS_ENV) != "1":
        pytest.skip("kun relevant i det isolerede namespace")
    return Path(os.environ[ti.PROD_ENV])


def test_negative_kontrol_produktionsstien_er_usynlig_og_kan_ikke_aabnes():
    prod = _kraev_isolerede_namespace()
    assert not prod.exists(), f"produktionsdatabasen er synlig: {prod}"
    assert not (prod.parent / "jarvis.db-wal").exists()
    # In-process kan tripwiret i conftest fyre før OS-grænsen; begge er blokering.
    # OS-grænsen måles i børnene nedenfor (strippet env ⇒ tripwiret er inaktivt).
    with pytest.raises((sqlite3.OperationalError, AssertionError)):
        sqlite3.connect(str(prod))


def test_negative_kontrol_symlink_til_produktionen_kan_ikke_aabnes(tmp_path):
    prod = _kraev_isolerede_namespace()
    link = tmp_path / "genvej.db"
    link.symlink_to(prod)
    with pytest.raises((sqlite3.OperationalError, AssertionError)):
        sqlite3.connect(str(link))


def test_negative_kontrol_barn_med_strippet_env_blokeres():
    prod = _kraev_isolerede_namespace()
    kode = (
        "import sqlite3, sys\n"
        "try:\n"
        "    sqlite3.connect(sys.argv[1]); print('SLAP')\n"
        "except Exception as e:\n"
        "    print('BLOKERET', type(e).__name__)\n"
    )
    ud = subprocess.run(
        [sys.executable, "-c", kode, str(prod)],
        env={"PATH": "/usr/bin"},
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert ud.returncode == 0, ud.stderr[-600:]
    assert "BLOKERET" in ud.stdout and "SLAP" not in ud.stdout, ud.stdout


def test_negative_kontrol_boernebarn_direkte_sqlite3_blokeres():
    prod = _kraev_isolerede_namespace()
    indre = (
        "import sqlite3, sys\n"
        "try:\n"
        "    sqlite3.connect(sys.argv[1]); print('SLAP')\n"
        "except Exception as e:\n"
        "    print('BLOKERET', type(e).__name__)\n"
    )
    ytre = (
        "import subprocess, sys\n"
        "p = subprocess.run([sys.executable, '-c', %r, %r], capture_output=True, "
        "text=True, env={'PATH': '/usr/bin'})\n"
        "print(p.stdout.strip())\n"
    ) % (indre, str(prod))
    ud = subprocess.run(
        [sys.executable, "-c", ytre],
        env={"PATH": "/usr/bin"},
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert ud.returncode == 0, ud.stderr[-600:]
    assert "BLOKERET" in ud.stdout and "SLAP" not in ud.stdout, ud.stdout


def test_conftest_kalder_ensure_isolated():
    """Den autoritative testvej: conftest re-exec'er under bwrap — ikke et script."""
    tekst = (_REPO / "tests" / "conftest.py").read_text(encoding="utf-8")
    assert "from core.services.test_isolation import ensure_isolated" in tekst
    assert "_ensure_isolated(sys.argv[1:])" in tekst


def test_samlet_pid_graense_er_sat_og_arves_af_boern():
    """Den SAMLEDE testgrænse (cgroup TasksMax paa yder-scope'et) — ikke agentens
    individuelle grænse. Maaler: pids.max ≤ TEST_PIDS_MAX her, og at et subprocess-
    barn staar i samme cgroup med samme pids.max. Grænsen dækker dermed hele træet."""
    _kraev_isolerede_namespace()
    assert ti.scope_verified(), f"pids.max={ti.current_pids_max()} (krav ≤ {ti.TEST_PIDS_MAX})"
    kode = (
        "import pathlib\n"
        "s = pathlib.Path('/proc/self/cgroup').read_text().strip().split('::', 1)[-1]\n"
        "m = pathlib.Path('/sys/fs/cgroup' + s + '/pids.max').read_text().strip()\n"
        "print(m)\n"
    )
    ud = subprocess.run([sys.executable, "-c", kode], capture_output=True, text=True, timeout=60)
    assert ud.returncode == 0, ud.stderr[-400:]
    assert int(ud.stdout.strip()) <= ti.TEST_PIDS_MAX, ud.stdout


def test_agentens_individuelle_graense_er_en_anden_mekanisme_end_testgraensen():
    """Skellet: den samlede testgrænse er en cgroup; agentens EGEN grænse kan ikke
    oprettes fra et pid-namespace (sd-bus), saa agent_sandbox bruger RLIMIT_NPROC der
    — men KUN fordi dette miljoe er maalt verificeret (maskeret prod-state + aktiv
    overordnet cgroup), ikke fordi vi er i et pid-namespace.

    Den ene erstatter ikke den anden: pids.max her er TEST_PIDS_MAX, mens
    nproc_limit(48) giver 48 — og cgroup-vejen er stadig den autoritative uden for
    testmiljoeet (testet i test_agent_sandbox_pids).
    """
    _kraev_isolerede_namespace()
    from core.services import agent_sandbox as sb

    assert ti.masking_verified() and ti.scope_verified()
    assert sb.nproc_fallback_allowed() is True
    assert sb.cgroup_pids_available(force=True)[0] is False
    assert sb.nproc_limit(48) == 48


def test_nproc_fallback_kraever_baade_maskering_og_overordnet_cgroup(monkeypatch):
    """En miljoevariabel eller et pid-namespace erklærer ikke testmiljoeet: begge
    maalte forhold skal vaere til stede for RLIMIT_NPROC-fallbacket."""
    monkeypatch.setattr(ti, "masking_verified", lambda *a: False)
    monkeypatch.setattr(ti, "scope_verified", lambda: True)
    assert ti.nproc_fallback_allowed() is False
    monkeypatch.setattr(ti, "masking_verified", lambda *a: True)
    monkeypatch.setattr(ti, "scope_verified", lambda: False)
    assert ti.nproc_fallback_allowed() is False
    monkeypatch.setattr(ti, "scope_verified", lambda: True)
    assert ti.nproc_fallback_allowed() is True


# --- run_in_own_scope: en subprocess ud af kaldeprocessens cgroup ---------


def test_run_in_own_scope_laegger_systemd_run_foran(monkeypatch):
    """MÅLT 20/12/2026: vitest blev bogført på runtime-cgroup'en og gav ni OOM-kills.
    Kommandoen skal derfor startes gennem systemd-run --scope, i sin EGEN cgroup."""
    fanget: dict = {}

    class _Proc:
        returncode = 0

        def communicate(self, timeout=None):
            return ("ud", "fejl")

        def kill(self):
            pass

    def _popen(argv, **kw):
        fanget["argv"] = argv
        fanget["kw"] = kw
        return _Proc()

    monkeypatch.setattr(
        ti, "scope_prefix", lambda limit=0: ["/usr/bin/systemd-run", "--user", "--scope"]
    )
    monkeypatch.setattr(ti.subprocess, "Popen", _popen)
    r = ti.run_in_own_scope(["npx", "vitest", "run"], timeout_s=5)

    argv = fanget["argv"]
    assert argv[:2] == ["/usr/bin/systemd-run", "--user"]
    assert "RuntimeMaxSec=10s" in argv
    assert "MemoryMax=4G" in argv
    assert "MemorySwapMax=512M" in argv
    assert any(a.startswith("--unit=jarvis-maaling-") for a in argv)
    assert argv[argv.index("--") + 1 :] == ["npx", "vitest", "run"]
    assert r.returncode == 0


def test_timeout_stopper_hele_scope_enheden(monkeypatch):
    """subprocess.run(timeout=) dræber kun det direkte barn — MÅLT: dræbes systemd-run
    med SIGKILL, lever kommandoen videre i scope'en. Timeout skal derfor stoppe enheden."""
    stoppet: list[str] = []

    class _Proc:
        returncode = 0

        def __init__(self):
            self.kald = 0

        def communicate(self, timeout=None):
            self.kald += 1
            if self.kald == 1:
                raise ti.subprocess.TimeoutExpired(cmd="npx", timeout=1)
            return ("", "")

        def kill(self):
            pass

    monkeypatch.setattr(
        ti, "scope_prefix", lambda limit=0: ["/usr/bin/systemd-run", "--user", "--scope"]
    )
    monkeypatch.setattr(ti.subprocess, "Popen", lambda *a, **k: _Proc())
    monkeypatch.setattr(ti, "stop_scope", lambda unit: stoppet.append(unit) or True)

    with pytest.raises(ti.subprocess.TimeoutExpired):
        ti.run_in_own_scope(["npx", "vitest", "run"], timeout_s=1)

    assert len(stoppet) == 1 and stoppet[0].startswith("jarvis-maaling-")


def test_uden_systemd_run_koeres_kommandoen_direkte(monkeypatch):
    """CI uden systemd: så findes scope-prefixet ikke, og kommandoen kører som før."""
    fanget: dict = {}

    def _run(argv, **kw):
        fanget["argv"] = argv
        return ti.subprocess.CompletedProcess(argv, 0, "ok", "")

    monkeypatch.setattr(ti, "scope_prefix", lambda limit=0: [])
    monkeypatch.setattr(ti.subprocess, "run", _run)
    r = ti.run_in_own_scope(["npx", "vitest", "run"], timeout_s=5)

    assert fanget["argv"] == ["npx", "vitest", "run"]
    assert r.returncode == 0
