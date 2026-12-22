"""Kortvarig DEK/KEK-cache (API-profil 22/12-2026): get_user_key tog 12,9 ms og blev kaldt pr. routine-raekke."""
from __future__ import annotations

import os

import pytest


# ---- DEK/KEK ---------------------------------------------------------------------------------------

@pytest.fixture
def nogler(isolated_runtime, monkeypatch):
    from core.services import keyring_store as ks

    monkeypatch.setattr(ks, "_keyring", lambda: None)  # headless-stien
    monkeypatch.delenv("JARVISX_ENCRYPTION_KEK", raising=False)
    ks.clear_key_caches()
    yield ks
    ks.clear_key_caches()


def test_dek_hentes_kun_en_gang_inden_for_ttl(nogler, monkeypatch):
    ks = nogler
    forste = ks.get_user_key("u-cache")
    kald = []
    import core.runtime.db as db
    orig = db.get_runtime_state_value
    monkeypatch.setattr(db, "get_runtime_state_value", lambda *a, **k: (kald.append(a), orig(*a, **k))[1])
    assert ks.get_user_key("u-cache") == forste
    assert kald == []                                         # ingen DB-opslag og ingen KEK-fil-laesning


def test_dek_udloeber_efter_ttl(nogler, monkeypatch):
    ks = nogler
    ks.get_user_key("u-ttl")
    (key,) = [k for k in ks._dek_cache if k[1] == "u-ttl"]
    dek, _ = ks._dek_cache[key]
    ks._dek_cache[key] = (dek, 0.0)                           # udloebet
    kald = []
    import core.runtime.db as db
    orig = db.get_runtime_state_value
    monkeypatch.setattr(db, "get_runtime_state_value", lambda *a, **k: (kald.append(a), orig(*a, **k))[1])
    assert ks.get_user_key("u-ttl") == dek                    # samme noegle, men nu slaaet op igen
    assert len(kald) == 1


def test_sletning_rydder_cachen_saa_noeglen_ikke_genbruges(nogler):
    ks = nogler
    gammel = ks.get_user_key("u-slet")
    assert ks.delete_user_key("u-slet") is True
    ny = ks.get_user_key("u-slet")
    assert ny != gammel                                       # en NY noegle, ikke den slettede fra cachen


def test_kek_cachen_foelger_filens_aendringer(nogler, tmp_path, monkeypatch):
    ks = nogler
    from core.runtime import config

    fil = tmp_path / "runtime.json"
    fil.write_text('{"encryption_kek": "' + "11" * 32 + '"}')
    monkeypatch.setattr(config, "SETTINGS_FILE", fil)
    assert ks._get_or_create_kek() == bytes.fromhex("11" * 32)
    fil.write_text('{"encryption_kek": "' + "22" * 32 + '"}')
    os.utime(fil, ns=(1, fil.stat().st_mtime_ns + 5_000_000))  # sikrer en aendret mtime
    assert ks._get_or_create_kek() == bytes.fromhex("22" * 32)
