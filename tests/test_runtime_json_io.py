"""Sikkerhedsspor: runtime-config-skriveren. runtime.json bærer nøgler i klartekst — filen, den midlertidige fil og backups skal være 0600 FRA FØRSTE
ØJEBLIK (uafhængigt af umask), skrivere må ikke dele tmp-navn, og samtidige skrivere må ikke tabe hinandens opdateringer."""
from __future__ import annotations

import json
import logging
import multiprocessing
import os
import stat
import time
from pathlib import Path

import pytest

from core.runtime import runtime_json_io as rj

HEMMELIG = "sk-test-hemmelig-vaerdi-1234567890"


def _mode(p: Path) -> int:
    return stat.S_IMODE(os.stat(p).st_mode)


@pytest.fixture
def sti(tmp_path):
    p = tmp_path / "config" / "runtime.json"
    p.parent.mkdir()
    return p


@pytest.fixture
def umask():
    gammel = os.umask(0o022)
    yield lambda m: os.umask(m)
    os.umask(gammel)


@pytest.mark.parametrize("maske", [0o000, 0o002, 0o022, 0o077])
def test_fil_tmp_lock_og_backup_er_0600_uanset_umask(sti, umask, maske):
    umask(maske)
    rj.write_runtime_merged({"a": 1}, path=sti)
    rj.write_runtime_merged({"b": HEMMELIG}, path=sti)                    # anden skrivning opretter en backup af den første
    backups = sorted(sti.parent.glob("runtime.json.autobackup-*"))
    assert backups
    for f in [sti, sti.parent / ".runtime.json.lock", *backups]:
        assert _mode(f) == 0o600, (f.name, oct(_mode(f)))


def test_en_eksisterende_loes_fil_strammes_til_0600_ved_naeste_skrivning(sti):
    sti.write_text(json.dumps({"x": 1}))
    os.chmod(sti, 0o664)                                                  # tilstanden på CT105: 0664
    rj.write_runtime_merged({"y": 2}, path=sti)
    assert _mode(sti) == 0o600 and json.loads(sti.read_text()) == {"x": 1, "y": 2}


def test_filer_oprettes_0600_fra_foerste_oejeblik_ikke_chmod_bagefter(sti, monkeypatch, umask):
    """Slå ALLE chmod-veje fra: er filen stadig 0600, så blev den OPRETTET 0600 (ingen vindue med umask-rettigheder)."""
    umask(0o000)
    monkeypatch.setattr(os, "fchmod", lambda *a, **k: None)
    monkeypatch.setattr(os, "chmod", lambda *a, **k: None)
    rj.write_runtime_merged({"a": 1}, path=sti)
    rj.write_runtime_merged({"b": 2}, path=sti)
    for f in [sti, *sti.parent.glob("runtime.json.autobackup-*"), sti.parent / ".runtime.json.lock"]:
        assert _mode(f) == 0o600, (f.name, oct(_mode(f)))


def test_tmp_filen_har_unikt_navn_aldrig_det_faste_runtime_json_tmp_og_efterlades_ikke(sti, monkeypatch):
    set_ = []
    orig = os.replace
    monkeypatch.setattr(os, "replace", lambda a, b: (set_.append((Path(a).name, _mode(Path(a)))), orig(a, b))[1])
    rj.write_runtime_merged({"a": 1}, path=sti)
    rj.write_runtime_merged({"b": 2}, path=sti)
    assert len(set_) == 2 and set_[0][0] != set_[1][0]
    assert all(n != "runtime.json.tmp" and m == 0o600 for n, m in set_), set_
    assert [p.name for p in sti.parent.iterdir() if p.name.endswith(".tmp")] == []


def test_fejl_midt_i_skrivningen_efterlader_hverken_tmp_eller_aendret_fil(sti, monkeypatch):
    rj.write_runtime_merged({"a": 1}, path=sti)
    foer = sti.read_bytes()
    monkeypatch.setattr(os, "replace", lambda a, b: (_ for _ in ()).throw(OSError("diskfuld")))
    with pytest.raises(OSError):
        rj.write_runtime_merged({"b": 2}, path=sti)
    assert sti.read_bytes() == foer and [p for p in sti.parent.iterdir() if p.name.endswith(".tmp")] == []


def test_ulaeselig_runtime_json_overskrives_aldrig(sti):
    sti.write_text("{ikke json")
    with pytest.raises(rj.RuntimeJsonUlaeselig):
        rj.write_runtime_merged({"a": 1}, path=sti)
    assert sti.read_text() == "{ikke json"                               # den bærer stadig nøglerne og kan måske reddes
    sti.write_text("[1,2,3]")
    with pytest.raises(rj.RuntimeJsonUlaeselig):
        rj.write_runtime_merged({"a": 1}, path=sti)


def test_samme_sekund_giver_to_backups_uden_overskrivning(sti):
    rj.write_runtime_merged({"a": 1}, path=sti)
    for i in range(3):
        rj.write_runtime_merged({"b": i}, path=sti)
    backups = list(sti.parent.glob("runtime.json.autobackup-*"))
    assert len(backups) >= 3 and len({b.name for b in backups}) == len(backups)


def _skriv_mange(args):
    sti, proces, n = args
    from core.runtime import runtime_json_io as r
    for i in range(n):
        r.write_runtime_merged({f"p{proces}_k{i}": f"v{i}"}, path=Path(sti))
    return proces


def test_samtidige_processer_taber_ingen_opdateringer(sti):
    sti.write_text(json.dumps({"eksisterende": "bevaret"}))
    with multiprocessing.get_context("fork").Pool(6) as pool:
        pool.map(_skriv_mange, [(str(sti), p, 15) for p in range(6)])
    d = json.loads(sti.read_text())
    mangler = [f"p{p}_k{i}" for p in range(6) for i in range(15) if f"p{p}_k{i}" not in d]
    assert mangler == [] and d["eksisterende"] == "bevaret" and len(d) == 91
    assert _mode(sti) == 0o600


def _saet(args):
    sti, vaerdi = args
    from core.runtime import runtime_json_io as r
    return r.set_if_absent("engangsnoegle", vaerdi, path=Path(sti))


def test_samtidig_generering_af_en_engangsnoegle_ender_med_en_enkelt_vaerdi(sti):
    sti.write_text(json.dumps({"andet": 1}))
    with multiprocessing.get_context("fork").Pool(8) as pool:
        resultater = pool.map(_saet, [(str(sti), f"kandidat-{i}") for i in range(8)])
    assert len(set(resultater)) == 1                                       # alle processer bruger SAMME værdi
    assert json.loads(sti.read_text())["engangsnoegle"] == resultater[0] and json.loads(sti.read_text())["andet"] == 1


def test_set_if_absent_overskriver_aldrig_en_eksisterende_vaerdi(sti):
    sti.write_text(json.dumps({"k": "den-oprindelige"}))
    assert rj.set_if_absent("k", "ny", path=sti) == "den-oprindelige"
    assert rj.set_if_absent("tom", "ny", path=sti) == "ny"


def test_auditsporet_logger_noeglenavne_men_aldrig_vaerdier(sti, caplog):
    caplog.set_level(logging.INFO, logger="core.runtime.runtime_json_io")
    rj.write_runtime_merged({"min_nogle": HEMMELIG, "flag": "on"}, path=sti)
    tekst = "\n".join(r.getMessage() for r in caplog.records)
    assert "min_nogle" in tekst and "flag" in tekst and "pid=" in tekst
    assert HEMMELIG not in tekst and "'on'" not in tekst


def test_create_if_missing_opretter_0600_og_overskriver_aldrig(sti, umask):
    umask(0o000)
    assert rj.create_if_missing('{"a": 1}\n', path=sti) is True and _mode(sti) == 0o600
    assert rj.create_if_missing('{"b": 2}\n', path=sti) is False and json.loads(sti.read_text()) == {"a": 1}


# --- de tre øvrige skrivere der før delte tmp-navn og skrev hele dokumentet ---------------------------------------------------------

def test_keyring_kek_genereres_via_den_centrale_skriver_0600_og_bevarer_andre_noegler(sti, monkeypatch, umask):
    from core.runtime import config
    from core.services import keyring_store as ks
    umask(0o000)
    sti.write_text(json.dumps({"anden": "bevaret"}))
    os.chmod(sti, 0o664)
    monkeypatch.setattr(config, "SETTINGS_FILE", sti)
    monkeypatch.delenv("JARVISX_ENCRYPTION_KEK", raising=False)
    ks._kek_cache.clear()
    kek = ks._get_or_create_kek()
    d = json.loads(sti.read_text())
    assert d["anden"] == "bevaret" and bytes.fromhex(d["encryption_kek"]) == kek
    assert _mode(sti) == 0o600 and not [p for p in sti.parent.iterdir() if p.name.endswith(".tmp")]


def test_jarvisx_auth_secret_bruger_den_centrale_skriver_og_det_doede_hel_dokument_api_er_vaek(sti, monkeypatch, umask):
    from core.runtime import jarvisx_auth as ja
    umask(0o000)
    monkeypatch.setattr(ja, "_SETTINGS_FILE", sti)
    monkeypatch.delenv("JARVISX_AUTH_SECRET", raising=False)
    sti.write_text(json.dumps({"flag": "on"}))
    os.chmod(sti, 0o664)
    s = ja._read_secret()
    d = json.loads(sti.read_text())
    assert d[ja._SECRET_KEY] == s and d["flag"] == "on" and _mode(sti) == 0o600
    assert not hasattr(ja, "_save_settings")                               # hel-dokument-skriveren (stale overskrivning) er fjernet


# --- rev. 2: fail-closed, holdbarhed, backupintegritet, audit, stale payload, test-isolation -----------------------------------------------

@pytest.mark.parametrize("indhold", [b"", b"   ", b"\n\n\t ", b"\xef\xbb\xbf"])
def test_tom_eller_whitespace_only_runtime_json_er_fail_closed_ikke_en_manglende_fil(sti, indhold):
    sti.write_bytes(indhold)
    with pytest.raises(rj.RuntimeJsonUlaeselig):
        rj.write_runtime_merged({"a": 1}, path=sti)
    with pytest.raises(rj.RuntimeJsonUlaeselig):
        rj.set_if_absent("a", 1, path=sti)
    assert sti.read_bytes() == indhold                                     # urørt
    assert list(sti.parent.glob("runtime.json.autobackup-*")) == []        # og INGEN backup af en tom fil der ville se gyldig ud
    assert rj.create_if_missing("{}", path=sti) is False and sti.read_bytes() == indhold


def test_en_manglende_fil_er_stadig_ok(sti):
    assert not sti.exists()
    assert rj.write_runtime_merged({"a": 1}, path=sti) == {"a": 1}


def test_holdbarhed_fsync_af_filen_foer_replace_og_af_mappen_efter(sti, monkeypatch):
    haendelser = []
    orig_fsync, orig_replace = os.fsync, os.replace

    def fsync(fd):
        haendelser.append("fsync-mappe" if stat.S_ISDIR(os.fstat(fd).st_mode) else "fsync-fil")
        return orig_fsync(fd)

    def replace(a, b):
        haendelser.append("replace")
        return orig_replace(a, b)
    monkeypatch.setattr(os, "fsync", fsync)
    monkeypatch.setattr(os, "replace", replace)
    rj.write_runtime_merged({"a": 1}, path=sti)
    assert haendelser == ["fsync-fil", "replace", "fsync-mappe"], haendelser
    haendelser.clear()
    rj.write_runtime_merged({"b": 2}, path=sti)                            # nu med en backup: backup-fil fsync'es, publiceres, mappe fsync'es FØR hovedfilen
    assert haendelser == ["fsync-fil", "fsync-mappe", "fsync-fil", "replace", "fsync-mappe"], haendelser


def _gyldige_backups(mappe):
    ud = []
    for b in sorted(mappe.glob("runtime.json.autobackup-*")):
        ud.append(json.loads(b.read_text()))                               # SKAL være komplet, gyldig JSON
    return ud


def test_backup_publiceres_kun_komplet_og_verificeret_og_tmp_efterlades_ikke(sti):
    rj.write_runtime_merged({"a": 1}, path=sti)
    rj.write_runtime_merged({"b": 2}, path=sti)
    assert _gyldige_backups(sti.parent) == [{"a": 1}]
    assert [p.name for p in sti.parent.iterdir() if "tmp" in p.name] == []


def _crash_barn(sti, trin):
    """Barneproces der DØR (os._exit, som kill -9) ved et bestemt trin i skrivningen."""
    import tempfile
    from core.runtime import runtime_json_io as r
    taeller = {"fsync": 0, "mkstemp": 0}
    o_fsync, o_replace, o_mkstemp = os.fsync, os.replace, tempfile.mkstemp

    def fsync(fd):
        taeller["fsync"] += 1
        if trin == "efter_foerste_fsync" and taeller["fsync"] == 1:          # backup-tmp skrevet+fsync'et, endnu ikke publiceret
            os._exit(137)
        return o_fsync(fd)

    def replace(a, b):
        if trin == "foer_replace":                                           # hoved-tmp fuldt skrevet, endnu ikke omdøbt
            os._exit(137)
        o_replace(a, b)
        if trin == "efter_replace":                                          # omdøbt, men prune/audit ikke kørt
            os._exit(137)

    def mkstemp(*a, **k):
        taeller["mkstemp"] += 1
        if trin == "efter_backup_publiceret" and taeller["mkstemp"] == 2:    # backup er publiceret; hovedfilens tmp oprettes ikke
            os._exit(137)
        return o_mkstemp(*a, **k)
    os.fsync, os.replace, tempfile.mkstemp = fsync, replace, mkstemp
    r.write_runtime_merged({"ny": 1}, path=Path(sti))


@pytest.mark.parametrize("trin", ["efter_foerste_fsync", "efter_backup_publiceret", "foer_replace", "efter_replace"])
def test_processtop_paa_hvert_trin_efterlader_aldrig_en_delvis_hovedfil_eller_delvis_backup(sti, trin):
    sti.write_text(json.dumps({"gammel": "bevaret"}))
    for i in range(3):                                                       # nogle eksisterende backups at tabe
        (sti.parent / f"runtime.json.autobackup-2026010{i}-000000").write_text(json.dumps({"hist": i}))
    for p in sti.parent.glob("runtime.json.autobackup-*"):
        os.chmod(p, 0o600)
    antal_foer = len(list(sti.parent.glob("runtime.json.autobackup-*")))
    proc = multiprocessing.get_context("fork").Process(target=_crash_barn, args=(str(sti), trin))
    proc.start()
    proc.join(30)
    assert proc.exitcode == 137, proc.exitcode
    d = json.loads(sti.read_text())                                          # hovedfilen er ALTID komplet gyldig JSON
    assert d in ({"gammel": "bevaret"}, {"gammel": "bevaret", "ny": 1}), d
    backups = _gyldige_backups(sti.parent)                                   # og hver endeligt navngiven backup er komplet
    assert all(isinstance(b, dict) for b in backups)
    assert len(list(sti.parent.glob("runtime.json.autobackup-*"))) >= antal_foer       # processtoppet har aldrig FJERNET recovery-muligheder
    assert not any(p.name.startswith("runtime.json.autobackup-") and p.stat().st_size == 0 for p in sti.parent.iterdir())
    rj.write_runtime_merged({"efter": 1}, path=sti)                          # og næste skrivning virker uden manuel oprydning
    assert json.loads(sti.read_text())["efter"] == 1


def _fyld_fejl(sti, hvornaar):
    import errno
    from core.runtime import runtime_json_io as r
    taeller = {"n": 0}
    o_fsync = os.fsync

    def fsync(fd):
        taeller["n"] += 1
        if taeller["n"] == hvornaar:
            raise OSError(errno.ENOSPC, "No space left on device")
        return o_fsync(fd)
    os.fsync = fsync
    try:
        r.write_runtime_merged({"ny": 1}, path=Path(sti))
    except OSError as exc:
        os._exit(0 if exc.errno == errno.ENOSPC or "backup" in str(exc) else 3)
    except Exception as exc:  # noqa: BLE001
        os._exit(0 if "backup" in str(exc).lower() or "No space" in str(exc) else 4)
    os._exit(5)


@pytest.mark.parametrize("hvornaar,navn", [(1, "backup"), (3, "hovedfil")])
def test_disk_fuld_afbryder_uden_at_roere_hovedfilen_og_uden_at_rotere_backups(sti, hvornaar, navn):
    sti.write_text(json.dumps({"gammel": 1}))
    for i in range(12):                                                      # FLERE end rotationsgrænsen (10)
        f = sti.parent / f"runtime.json.autobackup-202601{i:02d}-000000"
        f.write_text(json.dumps({"hist": i}))
        os.chmod(f, 0o600)
    proc = multiprocessing.get_context("fork").Process(target=_fyld_fejl, args=(str(sti), hvornaar))
    proc.start()
    proc.join(30)
    assert proc.exitcode == 0, f"processen skulle fejle på ENOSPC (exit {proc.exitcode})"
    assert json.loads(sti.read_text()) == {"gammel": 1}                      # urørt
    final = sorted(sti.parent.glob("runtime.json.autobackup-*"))
    # INGEN rotation før en vellykket hovedskrivning: de 12 eksisterende er der stadig (+ evt. den nye, verificerede backup af det der skulle overskrives)
    assert len(final) == 12 + (0 if navn == "backup" else 1), [f.name for f in final]
    assert all(isinstance(json.loads(b.read_text()), dict) for b in final)   # ingen delvis backup under et endeligt navn
    assert navn == "backup" or any(json.loads(b.read_text()) == {"gammel": 1} for b in final)   # backup af den gamle fil findes ved fejl i hovedskrivningen
    assert [p.name for p in sti.parent.iterdir() if p.name.endswith(".tmp") or "-tmp." in p.name] == []     # og ingen tmp-rester


def test_rotation_sker_efter_en_vellykket_hovedskrivning(sti):
    sti.write_text(json.dumps({"a": 0}))
    for i in range(12):
        f = sti.parent / f"runtime.json.autobackup-202601{i:02d}-000000"
        f.write_text("{}")
    rj.write_runtime_merged({"a": 1}, path=sti)
    assert len(list(sti.parent.glob("runtime.json.autobackup-*"))) == 10


def test_en_fejlet_hovedskrivning_ruller_ikke_backups(sti, monkeypatch):
    sti.write_text(json.dumps({"a": 0}))
    for i in range(12):
        (sti.parent / f"runtime.json.autobackup-202601{i:02d}-000000").write_text("{}")
    monkeypatch.setattr(os, "replace", lambda a, b: (_ for _ in ()).throw(OSError("fejl")))
    with pytest.raises(OSError):
        rj.write_runtime_merged({"a": 1}, path=sti)
    assert len(list(sti.parent.glob("runtime.json.autobackup-*"))) >= 12


def test_efterladte_gamle_tmp_filer_ryddes_men_aldrig_endelige_navne(sti):
    rj.write_runtime_merged({"a": 1}, path=sti)
    gammel = sti.parent / ".runtime.json.afbrudt.tmp"
    gammel.write_text("halv")
    frisk = sti.parent / ".runtime.json.igang.tmp"
    frisk.write_text("halv")
    os.utime(gammel, (time.time() - 7200, time.time() - 7200))
    rj.write_runtime_merged({"b": 2}, path=sti)
    assert not gammel.exists() and frisk.exists() and sti.exists()


def _auditlinjer(caplog):
    return [r.getMessage() for r in caplog.records if r.getMessage().startswith("runtime_json_write")]


def test_audit_skelner_ny_aendret_eksplicit_null_og_ny_null(sti, caplog):
    rj.write_runtime_merged({"a": 1, "b": 2, "c": 3}, path=sti)
    caplog.set_level(logging.INFO, logger="core.runtime.runtime_json_io")
    caplog.clear()
    rj.write_runtime_merged({"a": 99, "b": None, "ny": 5, "ny_nul": None, "c": 3}, path=sti)
    linje = _auditlinjer(caplog)[-1]
    assert "ny=['ny']" in linje and "aendret=['a']" in linje and "sat_null=['b']" in linje and "ny_null=['ny_nul']" in linje
    assert "'c'" not in linje and "n_i_alt=4" in linje and "afkortet=False" in linje and "skjult=0" in linje


def test_audit_registrerer_afkortning_af_noeglelisten_og_viser_aldrig_vaerdier(sti, caplog):
    rj.write_runtime_merged({"x": 1}, path=sti)
    caplog.set_level(logging.INFO, logger="core.runtime.runtime_json_io")
    caplog.clear()
    rj.write_runtime_merged({f"nogle_{i:03d}": HEMMELIG for i in range(5)}, path=sti, tillad_helt_dokument=True)
    for batch in range(1):
        pass
    rj.write_runtime_merged({f"stor_{i:03d}": HEMMELIG for i in range(60)}, path=sti, tillad_helt_dokument=True)
    linje = _auditlinjer(caplog)[-1]
    assert "n_i_alt=60" in linje and "afkortet=True" in linje
    skjult = int(linje.split("skjult=")[1].split()[0])
    synlige = linje.count("stor_")
    assert skjult > 0 and synlige + skjult == 60                            # intet forsvinder uregistreret
    assert HEMMELIG not in linje


def test_forventet_er_compare_and_set_mod_stale_enkeltvaerdier(sti):
    rj.write_runtime_merged({"flag": "on"}, path=sti)
    rj.write_runtime_merged({"flag": None}, path=sti, forventet={"flag": "on"})
    with pytest.raises(rj.RuntimeJsonKonflikt):
        rj.write_runtime_merged({"flag": "x"}, path=sti, forventet={"flag": "on"})   # den er ikke længere «on»
    assert json.loads(sti.read_text())["flag"] is None


def test_stale_hel_dokument_payload_afvises_men_smaa_aendringer_og_bevidst_helt_dokument_tillades(sti):
    stort = {f"k{i}": i for i in range(40)}
    rj.write_runtime_merged(stort, path=sti, tillad_helt_dokument=True)
    stale = {**stort, "k0": "STALE"}
    with pytest.raises(rj.RuntimeJsonStalePayload):
        rj.write_runtime_merged(stale, path=sti)
    assert json.loads(sti.read_text())["k0"] == 0
    rj.write_runtime_merged({"k0": "ny"}, path=sti)
    assert json.loads(sti.read_text())["k0"] == "ny"
    rj.write_runtime_merged(stale, path=sti, tillad_helt_dokument=True)
    assert json.loads(sti.read_text())["k0"] == "STALE"


def test_alle_kaldere_sender_enkeltaendringer_ikke_hele_dokumenter():
    """Statisk revision af ALLE kaldesteder af write_runtime_merged: kun dict-literals med få nøgler (eller en navngiven, gennemgået delta-variabel)."""
    import ast
    rod = Path(__file__).resolve().parents[1]
    tilladt_navne = {("core/runtime/settings.py", "updates")}               # delta bygget af eksplicitte argumenter (gennemgået)
    fund = []
    for mappe in ("core", "apps", "scripts"):
        for f in (rod / mappe).rglob("*.py"):
            rel = str(f.relative_to(rod))
            if rel.endswith("runtime_json_io.py"):
                continue
            try:
                tree = ast.parse(f.read_text(encoding="utf-8"))
            except SyntaxError:
                continue
            for n in ast.walk(tree):
                if isinstance(n, ast.Call) and getattr(n.func, "id", getattr(n.func, "attr", "")) == "write_runtime_merged" and n.args:
                    a = n.args[0]
                    if isinstance(a, ast.Dict) and len(a.keys) <= 5:
                        continue
                    if isinstance(a, ast.Name) and (rel, a.id) in tilladt_navne:
                        continue
                    fund.append((rel, n.lineno, ast.dump(a)[:60]))
    assert fund == [], f"kaldesteder der ikke beviseligt sender enkeltændringer: {fund}"
    assert fund == [] and not (rod / "core/runtime/jarvisx_auth.py").read_text().count("_save_settings")


def test_settings_updates_er_kun_de_eksplicitte_argumenter():
    """core/runtime/settings.py's delta er opbygget af eksplicitte argumenter — aldrig det hele settings-objekt."""
    kilde = (Path(__file__).resolve().parents[1] / "core/runtime/settings.py").read_text()
    i = kilde.index("write_runtime_merged(updates)")
    blok = kilde[max(0, i - 2500):i]
    assert "updates: dict" in blok or "updates = {}" in blok
    assert "to_dict()" not in kilde[i - 600:i + 50]


# --- test-/worktree-isolation (genbrug af husets værn) --------------------------------------------------------------------------------

def test_testproces_kan_ikke_skrive_i_produktionens_config_mappe(monkeypatch, tmp_path):
    from core.runtime import config
    live = tmp_path / "prod_home" / ".jarvis-v2" / "config"
    live.mkdir(parents=True)
    monkeypatch.setattr(config, "live_config_dir", lambda: live.resolve())
    for navn in ("runtime.json", ".runtime.json.lock", "runtime.json.autobackup-1"):
        with pytest.raises(config.ProdConfigWriteError):
            rj.write_runtime_merged({"a": 1}, path=live / navn)
    assert list(live.iterdir()) == []                                        # intet blev skrevet, ikke engang en lås


def test_manglende_isolation_afvises_i_stedet_for_fallback_til_produktion(monkeypatch, tmp_path):
    from core.runtime import config
    live = tmp_path / "prod" / "config"
    live.mkdir(parents=True)
    monkeypatch.setattr(config, "live_config_dir", lambda: live.resolve())
    ikke_isoleret = Path("/var/tmp") / f"jarvis-ikke-isoleret-{os.getpid()}" / "runtime.json"      # hverken under tmp eller en eksplicit JARVIS_HOME
    monkeypatch.setattr("tempfile.gettempdir", lambda: str(tmp_path / "kun-dette-er-tmp"))
    monkeypatch.delenv("JARVIS_HOME", raising=False)
    with pytest.raises(config.ProdConfigWriteError, match="isolationen er ikke bevist"):
        rj.write_runtime_merged({"a": 1}, path=ikke_isoleret)
    assert not ikke_isoleret.parent.exists()


def test_eksplicit_jarvis_home_er_bevis_for_isolation(monkeypatch, tmp_path):
    from core.runtime import config
    monkeypatch.setattr("tempfile.gettempdir", lambda: str(tmp_path / "andet"))
    monkeypatch.setenv("JARVIS_HOME", str(tmp_path / "min_home"))
    p = tmp_path / "min_home" / "config" / "runtime.json"
    assert config.ensure_safe_config_path(p) == p
    rj.write_runtime_merged({"a": 1}, path=p)
    assert json.loads(p.read_text()) == {"a": 1}


def test_vaernet_er_inert_i_drift(monkeypatch, tmp_path):
    from core.runtime import config
    live = tmp_path / "prod" / "config"
    live.mkdir(parents=True)
    monkeypatch.setattr(config, "live_config_dir", lambda: live.resolve())
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)
    monkeypatch.delenv("JARVIS_TEST_GUARD", raising=False)
    monkeypatch.setattr(config, "is_agent_worktree", lambda *a, **k: False)
    assert config.ensure_safe_config_path(live / "runtime.json") == live / "runtime.json"   # produktion må skrive (værnet kun i test/worktree)


def test_agent_worktree_kan_ikke_skrive_i_produktionens_config(monkeypatch, tmp_path):
    from core.runtime import config
    live = tmp_path / "prod" / "config"
    live.mkdir(parents=True)
    monkeypatch.setattr(config, "live_config_dir", lambda: live.resolve())
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)
    monkeypatch.delenv("JARVIS_TEST_GUARD", raising=False)
    monkeypatch.setattr(config, "is_agent_worktree", lambda *a, **k: True)
    with pytest.raises(config.ProdConfigWriteError):
        config.ensure_safe_config_path(live / "runtime.json")
    assert config.ensure_safe_config_path(tmp_path / "isoleret" / "runtime.json")           # en isoleret sti fra en worktree er fint


def test_os_noeglering_afvises_i_en_testproces_medmindre_der_er_eksplicit_opt_in(monkeypatch):
    from core.services import keyring_store as ks
    monkeypatch.setattr(ks, "_KEYRING_BLOKERET", False)
    monkeypatch.delenv("JARVIS_TEST_ALLOW_OS_KEYRING", raising=False)
    assert ks._keyring() is None                                             # pytest-markøren er sat → afvist, ingen probe af den rigtige nøglering
    monkeypatch.setenv("JARVIS_TEST_ALLOW_OS_KEYRING", "1")
    monkeypatch.setattr(ks, "_KEYRING_BLOKERET", True)                       # opt-in slipper forbi værnet (her stoppes ved den kendte blokering — ingen probe)
    assert ks._keyring() is None


def test_kek_generering_i_en_testproces_afvises_mod_produktions_config(monkeypatch, tmp_path):
    from core.runtime import config
    from core.services import keyring_store as ks
    live = tmp_path / "prod" / "config"
    live.mkdir(parents=True)
    monkeypatch.setattr(config, "live_config_dir", lambda: live.resolve())
    monkeypatch.setattr(config, "SETTINGS_FILE", live / "runtime.json")      # testen har «glemt» sin isolation → faldt tilbage til produktion
    monkeypatch.delenv("JARVISX_ENCRYPTION_KEK", raising=False)
    ks._kek_cache.clear()
    with pytest.raises(config.ProdConfigWriteError):
        ks._get_or_create_kek()
    assert list(live.iterdir()) == []


def test_stille_korruption_af_backup_under_skrivning_opdages_og_afbryder_hovedskrivningen(sti, monkeypatch):
    """Skrivningen «lykkes», men indholdet er halvt (fx en afkortet write): backup'en SKAL afvises, intet publiceres, hovedfilen urørt."""
    sti.write_text(json.dumps({"gammel": 1}))
    o_fdopen = os.fdopen
    kald = {"n": 0}

    def fdopen(fd, mode="r", *a, **k):
        f = o_fdopen(fd, mode, *a, **k)
        kald["n"] += 1
        if kald["n"] == 1 and "b" in mode:                                  # første fdopen = backup-tmp'en
            skriv = f.write
            f.write = lambda data: skriv(data[: len(data) // 2])
        return f
    monkeypatch.setattr(os, "fdopen", fdopen)
    with pytest.raises(rj.RuntimeJsonBackupFejl, match="verificeres"):
        rj.write_runtime_merged({"ny": 1}, path=sti)
    assert json.loads(sti.read_text()) == {"gammel": 1}
    assert list(sti.parent.glob("runtime.json.autobackup-*")) == []


def test_produktionens_config_findes_fra_passwd_ikke_fra_home(monkeypatch, tmp_path):
    """En test der glemmer/ændrer HOME må ikke kunne narre værnet til at tro at en tmp-mappe er produktionen (og dermed tillade den rigtige)."""
    from core.runtime import config
    monkeypatch.setenv("HOME", str(tmp_path / "falsk_home"))
    assert config.live_config_dir() == (config.account_home() / ".jarvis-v2" / "config").resolve()
    assert str(tmp_path) not in str(config.live_config_dir())
