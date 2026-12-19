"""Værnene i conftest skal kunne SES virke — og ses slippe en markeret test igennem.

`_guard_prod_db_path` og `_guard_prod_state_dir` har eksisteret siden 17/9-2026
uden en eneste test. De er autouse-fixtures: fjernes de, bliver hele suiten ved
med at være grøn, mens testfikstur siver ud i den ægte `~/.jarvis-v2`. Det er
præcis den tavshed de blev skrevet for at fjerne.

Målt 25/9-2026: med `_guard_prod_shared_dir` slået fra skrev fire testfiler i
den rigtige `~/.jarvis-v2/shared/runtime/dreaming_session.json` — og de 56
tests bestod i begge tilfælde. Forureningen er usynlig i testresultatet, så den
skal måles direkte.
"""
from __future__ import annotations

import pathlib

import pytest


def _aegte_hjem() -> pathlib.Path:
    return pathlib.Path.home() / ".jarvis-v2"


# ── shared/ og workspaces/ (_guard_prod_shared_dir) ─────────────────────────


def test_shared_dir_peger_IKKE_paa_den_aegte_mappe():
    """23 moduler skriver i `shared/runtime/`. Ingen af dem må ramme driften."""
    from core.runtime.workspace_paths import shared_dir

    assert shared_dir().resolve() != (_aegte_hjem() / "shared").resolve()


def test_en_skrivning_lander_uden_for_driften(tmp_path):
    """Ikke bare stien — den faktiske fil."""
    from core.runtime.workspace_paths import shared_dir

    maal = shared_dir() / "runtime" / "vaern_proeve.json"
    maal.parent.mkdir(parents=True, exist_ok=True)
    maal.write_text("{}", encoding="utf-8")
    try:
        assert not str(maal.resolve()).startswith(str(_aegte_hjem().resolve()))
    finally:
        maal.unlink(missing_ok=True)


@pytest.mark.real_home
def test_real_home_slipper_igennem():
    """Symmetrien: et værn der ikke kan slås fra bliver slået ud i stedet.

    `real_home` findes for benchmarks og lignende der MÅ måle mod maskinens
    egne data — se `test_memory_benchmarks.py::test_source_diversity`.
    """
    from core.runtime.workspace_paths import shared_dir

    assert shared_dir().resolve() == (_aegte_hjem() / "shared").resolve()


# ── state/ (_guard_prod_state_dir) ──────────────────────────────────────────


def test_state_store_peger_IKKE_paa_den_aegte_mappe():
    """Værnet fra 17/9 havde heller ingen test. Nu har det."""
    from core.runtime import state_store

    assert state_store._STATE_DIR.resolve() != (_aegte_hjem() / "state").resolve()


@pytest.mark.real_state
def test_real_state_slipper_igennem():
    from core.runtime import state_store

    assert state_store._STATE_DIR.resolve() == (_aegte_hjem() / "state").resolve()


# ── de to værn må ikke forveksles ───────────────────────────────────────────


def test_de_to_vaern_er_uafhaengige():
    """shared-værnet rører kun `shared/` og `workspaces/` — ikke config.

    `core.runtime.config` er env-styret og læses ved import; conftest loades og
    importerer config FØR nogen fixture rører env, så `config.JARVIS_HOME` står
    på produktionsdefaulten mens shared-værnet patcher `_jarvis_home`.
    """
    from core.runtime.config import JARVIS_HOME
    from core.runtime.workspace_paths import shared_dir

    assert JARVIS_HOME.resolve() == _aegte_hjem().resolve()
    assert shared_dir().resolve() != (_aegte_hjem() / "shared").resolve()


# ── env-styring + fail-closed DB-værn i hele procestræet ────────────────────

import os
import subprocess
import sys

_REPO = pathlib.Path(__file__).resolve().parents[1]
_PROD_DB = pathlib.Path.home() / ".jarvis-v2" / "state" / "jarvis.db"


def _koer_barn(kode: str) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    return subprocess.run(
        [sys.executable, "-c", kode], cwd=str(_REPO), env=env,
        capture_output=True, text=True, timeout=120,
    )


def test_config_er_env_styret_med_uaendret_default():
    """Uden env: produktionsdefaulten. Med env: variablen vinder."""
    kode = (
        "import sys; sys.path.insert(0, %r)\n"
        "from core.runtime import config\n"
        "print(config.JARVIS_HOME); print(config.STATE_DIR)\n" % str(_REPO)
    )
    ren = os.environ.copy()
    ren.pop("JARVIS_HOME", None)
    ren.pop("JARVIS_STATE_DIR", None)
    ud = subprocess.run([sys.executable, "-c", kode], cwd=str(_REPO), env=ren,
                        capture_output=True, text=True, timeout=120)
    assert ud.returncode == 0, ud.stderr[-600:]
    linjer = ud.stdout.strip().splitlines()
    assert linjer[0] == str(pathlib.Path.home() / ".jarvis-v2")
    assert linjer[1] == str(pathlib.Path.home() / ".jarvis-v2" / "state")

    med = dict(ren, JARVIS_HOME="/tmp/vaern-home", JARVIS_STATE_DIR="/tmp/vaern-state")
    ud2 = subprocess.run([sys.executable, "-c", kode], cwd=str(_REPO), env=med,
                         capture_output=True, text=True, timeout=120)
    assert ud2.returncode == 0, ud2.stderr[-600:]
    l2 = ud2.stdout.strip().splitlines()
    assert l2[0] == "/tmp/vaern-home" and l2[1] == "/tmp/vaern-state"


def test_barneproces_naegtes_at_aabne_prod_db():
    """Barnet arver JARVIS_TEST_GUARD og nægtes ved porten i db_core."""
    kode = (
        "import sys; sys.path.insert(0, %r)\n"
        "from pathlib import Path\n"
        "from core.runtime import db_core\n"
        "db_core.DB_PATH = Path(%r)\n"
        "try:\n"
        "    db_core.connect(); print('SLAP')\n"
        "except AssertionError as e:\n"
        "    print('BLOKERET', 'ÆGTE produktionsdatabase' in str(e))\n"
        % (str(_REPO), str(_PROD_DB))
    )
    ud = _koer_barn(kode)
    assert ud.returncode == 0, ud.stderr[-600:]
    assert "BLOKERET True" in ud.stdout, ud.stdout


def test_boernebarn_naegtes_ogsaa():
    """Børnebarnet arver env'en gennem mellemleddet og nægtes på samme vis."""
    indre = (
        "import sys; sys.path.insert(0, %r)\n"
        "import sqlite3\n"
        "from core.runtime import db_core\n"
        "try:\n"
        "    sqlite3.connect(%r); print('SLAP')\n"
        "except AssertionError:\n"
        "    print('BLOKERET')\n"
        % (str(_REPO), str(_PROD_DB))
    )
    ytre = (
        "import subprocess, sys\n"
        "r = subprocess.run([sys.executable, '-c', %r], capture_output=True, text=True)\n"
        "print('RC', r.returncode); print(r.stdout.strip())\n" % indre
    )
    ud = _koer_barn(ytre)
    assert ud.returncode == 0, ud.stderr[-600:]
    assert "BLOKERET" in ud.stdout, ud.stdout


def test_symlink_til_prod_db_afvises(tmp_path):
    import sqlite3

    link = tmp_path / "genvej.db"
    link.symlink_to(_PROD_DB)
    with pytest.raises(AssertionError, match="ÆGTE produktionsdatabase"):
        sqlite3.connect(str(link))


def test_relativ_sti_til_prod_db_afvises(monkeypatch):
    import sqlite3

    monkeypatch.chdir(_PROD_DB.parent)
    with pytest.raises(AssertionError, match="ÆGTE produktionsdatabase"):
        sqlite3.connect("jarvis.db")


def test_wal_og_shm_soeskende_afvises():
    import sqlite3

    for soesken in (f"{_PROD_DB}-wal", f"{_PROD_DB}-shm"):
        with pytest.raises(AssertionError, match="ÆGTE produktionsdatabase"):
            sqlite3.connect(soesken)


# ── bash_session-daemonen ───────────────────────────────────────────────────


def test_pid_filen_peger_ikke_paa_den_aegte_daemon():
    """`_PID_PATH` er porten ind til den ægte shell-daemon.

    `bash_session._STATE_DIR` beregnes ved import som
    `Path.home()/".jarvis-v2"/"state"` og læser ALDRIG `JARVIS_HOME`, så
    hverken `shared/`-værnet eller `state/`-værnet rammer den. Uden dette
    tredje værn kunne en test starte en shell-daemon på maskinen
    (`_ensure_daemon_running` spawner når der ingen er) og bagefter forhindre
    den i at lukke ned igen (enhver forespørgsel nulstiller uret bag
    selv-nedlukningen efter en time).
    """
    from core.tools import bash_session

    assert bash_session._PID_PATH.resolve() != (
        _aegte_hjem() / "state" / "bash_session.pid").resolve()
    assert not bash_session._PID_PATH.exists()
    assert bash_session._read_daemon_pid() is None


@pytest.mark.real_bash_daemon
def test_real_bash_daemon_slipper_igennem():
    from core.tools import bash_session

    assert bash_session._PID_PATH.resolve() == (
        _aegte_hjem() / "state" / "bash_session.pid").resolve()


# ── produktionsdatabasen (_afvis_skrivning_til_prod_db) ─────────────────────


def _prod_sti() -> pathlib.Path:
    from core.runtime.config import STATE_DIR

    return pathlib.Path(STATE_DIR) / "jarvis.db"


def test_skrivning_til_prod_db_afvises_ved_porten():
    """En modul-bundet `connect` må ikke kunne snige sig forbi DB_PATH-værnet.

    Målt 4/11-2026: `db_cadence_journal.py` bandt `connect` på modul-niveau.
    `_guard_prod_db_path` patcher kun den modul-instans der ligger i
    `sys.modules`; en funktionskopi fra en ældre instans rammer ikke den patch.
    121 rækker landede i den levende base mens suiten var grøn.
    """
    import sqlite3

    with pytest.raises(AssertionError, match="ÆGTE produktionsdatabase"):
        sqlite3.connect(str(_prod_sti()))


def test_skrivning_via_uri_uden_ro_afvises_ogsaa():
    """`file:`-URI er en anden indgang til samme fil — den skal også lukkes."""
    import sqlite3

    with pytest.raises(AssertionError, match="ÆGTE produktionsdatabase"):
        sqlite3.connect(f"file:{_prod_sti()}", uri=True)


@pytest.fixture(autouse=True)
def _syntetisk_prod_db(tmp_path, monkeypatch):
    """Negative kontroller måler mod en SYNTHETISK «produktion», ikke den ægte.

    Et værn der fejler må ikke selv kunne beskadige den levende base. Filen
    hedder `jarvis.db`, så den relative-sti-kontrol rammer samme navn.
    """
    import sqlite3 as _sq

    syn = tmp_path / "jarvis.db"
    c = _sq.connect(str(syn))
    c.execute("CREATE TABLE probe (x INTEGER)")
    c.commit()
    c.close()
    monkeypatch.setattr(sys.modules[__name__], "_PROD_DB", syn, raising=False)
    monkeypatch.setattr(sys.modules[__name__], "_prod_sti", lambda: syn, raising=False)
    monkeypatch.setenv("JARVIS_TEST_PROD_DB", str(syn))
    return syn


def test_laesning_af_prod_db_kun_for_skemakopien(monkeypatch):
    """Read-only mod prod er forbeholdt skemakopien — almindelige tests må ikke.

    Målt 17/12-2026: undtagelsen var «mode=ro» i bred forstand, så fem
    almindelige tests læste den levende base. Nu kræver læsning det interne
    flag som kun `_prod_db_shield_path` sætter (og nulstiller i finally).
    """
    import sqlite3

    import core.runtime.db_core as db_core

    prod = _prod_sti()
    with pytest.raises(AssertionError, match="skemakopien"):
        sqlite3.connect(f"file:{prod}?mode=ro", uri=True)
    monkeypatch.setattr(db_core, "_TEST_ALLOW_PROD_SCHEMA_READ", True, raising=False)
    conn = sqlite3.connect(f"file:{prod}?mode=ro", uri=True)
    try:
        assert conn.execute("SELECT count(*) FROM sqlite_master").fetchone()[0] > 0
    finally:
        conn.close()


@pytest.mark.real_db
def test_real_db_slipper_igennem():
    """Symmetrien: markøren findes for tests der bevidst må røre den ægte base."""
    import sqlite3

    prod = _prod_sti()
    if not prod.is_file():
        pytest.skip("ingen produktionsdatabase på denne maskine")
    conn = sqlite3.connect(str(prod))
    conn.close()
