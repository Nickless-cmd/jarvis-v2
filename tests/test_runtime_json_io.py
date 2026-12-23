"""Sikkerhedsspor: runtime-config-skriveren. runtime.json bærer nøgler i klartekst — filen, den midlertidige fil og backups skal være 0600 FRA FØRSTE
ØJEBLIK (uafhængigt af umask), skrivere må ikke dele tmp-navn, og samtidige skrivere må ikke tabe hinandens opdateringer."""
from __future__ import annotations

import json
import logging
import multiprocessing
import os
import stat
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


def test_jarvisx_auth_secret_og_save_settings_bruger_den_centrale_skriver(sti, monkeypatch, umask):
    from core.runtime import jarvisx_auth as ja
    umask(0o000)
    monkeypatch.setattr(ja, "_SETTINGS_FILE", sti)
    monkeypatch.delenv("JARVISX_AUTH_SECRET", raising=False)
    sti.write_text(json.dumps({"flag": "on"}))
    os.chmod(sti, 0o664)
    s = ja._read_secret()
    d = json.loads(sti.read_text())
    assert d[ja._SECRET_KEY] == s and d["flag"] == "on" and _mode(sti) == 0o600
    stale = {ja._SECRET_KEY: s}                                           # en STALE kopi af dokumentet må ikke slette «flag»
    rj.write_runtime_merged({"flag": "off", "ny": 1}, path=sti)
    ja._save_settings(stale)
    assert json.loads(sti.read_text())["flag"] == "off" and json.loads(sti.read_text())["ny"] == 1
