from __future__ import annotations

import os

import pytest

from core.runtime import state_store


def test_save_json_strict_propagates_atomic_replace_failure(tmp_path, monkeypatch):
    monkeypatch.setattr(state_store, "_STATE_DIR", tmp_path)

    def fail_replace(source, destination):
        raise OSError("disk unavailable")

    monkeypatch.setattr(os, "replace", fail_replace)

    with pytest.raises(OSError, match="disk unavailable"):
        state_store.save_json_strict("recovery", {"run": "r1"})


def test_save_json_remains_self_safe(tmp_path, monkeypatch):
    monkeypatch.setattr(state_store, "_STATE_DIR", tmp_path)
    monkeypatch.setattr(
        state_store,
        "save_json_strict",
        lambda name, data: (_ for _ in ()).throw(OSError("disk unavailable")),
    )

    state_store.save_json("recovery", {"run": "r1"})


def test_aendret_ns_er_nul_for_fil_der_ikke_findes():
    from core.runtime import state_store

    assert state_store.aendret_ns("findes-slet-ikke") == 0


def test_aendret_ns_rykker_naar_filen_skrives():
    from core.runtime import state_store

    foer = state_store.aendret_ns("mtime-proeve")
    state_store.save_json("mtime-proeve", {"a": 1})
    efter = state_store.aendret_ns("mtime-proeve")

    assert foer == 0
    assert efter > 0


# ── Skrive- og laeseFEJL skal vaere SYNLIGE (17/10-2026) ────────────────────
# Driften koerer INFO, mens begge stier loggede paa `debug`. En fejlet
# skrivning var derfor 100 % usynlig: 80 wakeups forsvandt uden et eneste spor.


def test_fejlet_skrivning_logges_som_warning(tmp_path, monkeypatch, caplog):
    """En fejlet skrivning skal staa i loggen paa driftsniveau, ikke debug."""
    monkeypatch.setattr(state_store, "_STATE_DIR", tmp_path)
    monkeypatch.setattr(
        state_store,
        "save_json_strict",
        lambda name, data: (_ for _ in ()).throw(OSError("disk unavailable")),
    )

    with caplog.at_level("INFO", logger="core.runtime.state_store"):
        state_store.save_json("recovery", {"run": "r1"})

    advarsler = [r for r in caplog.records if r.levelname == "WARNING"]
    assert advarsler, "en fejlet skrivning efterlod INGEN advarsel paa INFO-niveau"
    assert "recovery" in advarsler[0].getMessage()


def test_fejlet_skrivning_registreres_i_anomali_kanalen(tmp_path, monkeypatch):
    """WARNING'en alene er ikke nok — Centralen skal ogsaa se fejlen."""
    monkeypatch.setattr(state_store, "_STATE_DIR", tmp_path)
    monkeypatch.setattr(
        state_store,
        "save_json_strict",
        lambda name, data: (_ for _ in ()).throw(OSError("disk unavailable")),
    )
    kald = []

    import core.services.central_anomaly as ca

    monkeypatch.setattr(
        ca, "record_anomaly", lambda **kw: kald.append(kw), raising=True
    )

    state_store.save_json("recovery", {"run": "r1"})

    assert kald, "anomali-kanalen blev aldrig kaldt"
    assert kald[0]["exc_type"] == "OSError"
    assert "recovery" in kald[0]["message"]


def test_anomali_kanal_i_stykker_vaelter_ikke_skrivestien(tmp_path, monkeypatch):
    """At rapportere en fejl maa aldrig selv fejle — WARNING'en staar tilbage."""
    monkeypatch.setattr(state_store, "_STATE_DIR", tmp_path)
    monkeypatch.setattr(
        state_store,
        "save_json_strict",
        lambda name, data: (_ for _ in ()).throw(OSError("disk unavailable")),
    )

    import core.services.central_anomaly as ca

    def spræng(**kw):
        raise RuntimeError("anomali-kanalen er nede")

    monkeypatch.setattr(ca, "record_anomaly", spræng, raising=True)

    # Kontrakten: ingen exception ud til de 83 kaldesteder.
    state_store.save_json("recovery", {"run": "r1"})


def test_korrupt_fil_logges_som_warning(tmp_path, monkeypatch, caplog):
    """En korrupt fil er en fejl — laeseren maa ikke stiltiende se default."""
    monkeypatch.setattr(state_store, "_STATE_DIR", tmp_path)
    (tmp_path / "oedelagt.json").write_text("{ikke json", encoding="utf-8")

    with caplog.at_level("INFO", logger="core.runtime.state_store"):
        svar = state_store.load_json("oedelagt", {"fallback": True})

    assert svar == {"fallback": True}
    assert [r for r in caplog.records if r.levelname == "WARNING"], (
        "en korrupt fil blev laest uden en advarsel"
    )


def test_manglende_fil_logges_IKKE(tmp_path, monkeypatch, caplog):
    """Filen findes ikke = normal drift. Stoej her ville goere signalet vaerdiloest."""
    monkeypatch.setattr(state_store, "_STATE_DIR", tmp_path)

    with caplog.at_level("INFO", logger="core.runtime.state_store"):
        svar = state_store.load_json("findes-ikke", {"fallback": True})

    assert svar == {"fallback": True}
    assert not [r for r in caplog.records if r.levelname == "WARNING"]


# ------------------------------------------------------------------------------ private, fail-closed stores
# Measured 3/12-2026: save_json_strict creates its temp file 0644 and the caller chmods afterwards, and
# ~/.jarvis-v2/state is 0775 on CT105, so a secret was readable in that window.

def _private_dir(tmp_path, monkeypatch):
    import core.runtime.state_store as ss

    monkeypatch.setattr(ss, "_STATE_DIR", tmp_path)
    return ss


def test_the_temporary_file_is_created_0600_so_no_umask_can_widen_it_even_for_a_moment(tmp_path, monkeypatch):
    import os
    import stat

    ss = _private_dir(tmp_path, monkeypatch)
    seen = []
    real = os.replace

    def spy(src, dst):
        seen.append(stat.S_IMODE(os.stat(src).st_mode))
        return real(src, dst)
    monkeypatch.setattr(os, "replace", spy)
    old = os.umask(0)  # the most permissive umask there is
    try:
        ss.save_json_private("secret_store", {"k": "v"})
    finally:
        os.umask(old)
    assert seen == [0o600]
    assert stat.S_IMODE(os.stat(tmp_path / "secret_store.json").st_mode) == 0o600
    assert not [p for p in tmp_path.iterdir() if p.name.endswith(".priv")]


@pytest.mark.parametrize("breaker", ["replace", "fsync"])
def test_a_failed_private_write_raises_removes_its_temp_file_and_leaves_the_old_content_intact(tmp_path, monkeypatch, breaker):
    import os

    ss = _private_dir(tmp_path, monkeypatch)
    ss.save_json_private("secret_store", {"v": 1})

    def boom(*a, **k):
        raise OSError("disk says no")
    monkeypatch.setattr(os, breaker, boom)
    with pytest.raises(ss.PrivateStoreError):
        ss.save_json_private("secret_store", {"v": "the-new-secret"})
    monkeypatch.undo()
    monkeypatch.setattr(ss, "_STATE_DIR", tmp_path)
    assert ss.load_json("secret_store", None) == {"v": 1}
    assert sorted(p.name for p in tmp_path.iterdir()) == ["secret_store.json"]
    assert "the-new-secret" not in (tmp_path / "secret_store.json").read_text()


def test_a_planted_symlink_at_the_temp_name_is_never_written_through(tmp_path, monkeypatch):
    import os
    import threading

    ss = _private_dir(tmp_path, monkeypatch)
    victim = tmp_path / "victim.txt"
    victim.write_text("untouched")
    planted = tmp_path / f"secret_store.json.{os.getpid()}.{threading.get_ident()}.priv"
    planted.symlink_to(victim)
    with pytest.raises(ss.PrivateStoreError):
        ss.save_json_private("secret_store", {"v": "secret"})
    assert victim.read_text() == "untouched"


def test_loading_a_private_store_tightens_a_loose_file_and_refuses_one_it_cannot_restrict(tmp_path, monkeypatch):
    import os
    import stat

    ss = _private_dir(tmp_path, monkeypatch)
    loose = tmp_path / "secret_store.json"
    loose.write_text('{"v": 1}')
    os.chmod(loose, 0o644)
    assert ss.load_json_private("secret_store", None) == {"v": 1}
    assert stat.S_IMODE(os.stat(loose).st_mode) == 0o600
    os.chmod(loose, 0o644)
    monkeypatch.setattr(os, "chmod", lambda *a, **k: (_ for _ in ()).throw(PermissionError("no")))
    with pytest.raises(ss.PrivateStoreError):
        ss.load_json_private("secret_store", None)
    monkeypatch.undo()
    monkeypatch.setattr(ss, "_STATE_DIR", tmp_path)
    assert ss.load_json_private("missing_store", "fallback") == "fallback"
