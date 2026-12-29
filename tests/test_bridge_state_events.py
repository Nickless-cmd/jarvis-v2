"""bridge_state_events: payloads, stabil identitet og monoton generation.

Registrets brug af modulet testes i test_jarvisx_bridge_liveness.py.

Stabil identitet (Bjørn, efter Codex' review af 1b3e1ac16): emnet må ikke skifte ved en genstart, ellers kan en
offline-episode aldrig lukkes af den nye proces; og generationen må ikke nulstilles, ellers afviser projektionens
generationsvagt den nye proces' lave tal som «ældre».
"""
from __future__ import annotations

import json
import os
import stat

import pytest

from core.runtime import state_store
from core.services import bridge_state_events as bse


@pytest.fixture(autouse=True)
def isolated_identity(tmp_path, monkeypatch):
    """Hver test får sin EGEN state-mappe og en frisk identitets-cache (= en ny proces)."""
    monkeypatch.setattr(state_store, "_STATE_DIR", tmp_path)
    monkeypatch.setattr(bse, "_IDENTITY", None)
    return tmp_path


def restart(monkeypatch):
    """Simulér en genstart af processen: cachen er tom, state-filen består."""
    monkeypatch.setattr(bse, "_IDENTITY", None)


@pytest.fixture
def emitted(monkeypatch):
    seen: list[tuple[str, dict]] = []
    monkeypatch.setattr(bse, "_submit", lambda kind, payload: seen.append((kind, payload)))
    return seen


# ── payloads ────────────────────────────────────────────────────────────────

def test_offline_baerer_kun_emne_generation_og_aarsag(emitted):
    bse.publish_offline(user_key="u", client_key="c", generation=4, reason="disconnected")
    assert emitted == [("channel.bridge_offline", {"subject": bse.subject_for("u", "c"), "generation": 4,
                                                   "reason": "disconnected"})]


def test_recovered_baerer_baade_den_nye_og_den_forsvundne_generation(emitted):
    bse.publish_recovered(user_key="u", client_key="c", generation=9, previous_generation=4)
    assert emitted == [("channel.bridge_recovered", {"subject": bse.subject_for("u", "c"), "generation": 9,
                                                     "previous_generation": 4})]


def test_online_baerer_kun_emne_og_generation(emitted):
    bse.publish_online(user_key="u", client_key="c", generation=12)
    assert emitted == [("channel.bridge_online", {"subject": bse.subject_for("u", "c"), "generation": 12})]


def test_generationer_tvinges_til_tal(emitted):
    bse.publish_offline(user_key="u", client_key="c", generation="7", reason="x")
    assert emitted[0][1]["generation"] == 7 and isinstance(emitted[0][1]["generation"], int)


# ── emne: stabilt, uigennemsigtigt, pr. installation ───────────────────────

def test_samme_forbindelse_har_samme_emne_og_forskellige_forbindelser_har_forskellige():
    assert bse.subject_for("u", "c") == bse.subject_for("u", "c")
    assert len({bse.subject_for("u", "c"), bse.subject_for("u", "d"), bse.subject_for("v", "c")}) == 3


def test_emnet_er_uigennemsigtigt():
    subject = bse.subject_for("bjorn-privat", "enhed-42")
    assert subject.startswith("bridge-") and len(subject) == len("bridge-") + 10
    assert "bjorn" not in subject and "enhed" not in subject


def test_emnet_overlever_en_genstart(monkeypatch):
    before = bse.subject_for("bjorn-privat", "enhed-42")
    restart(monkeypatch)
    assert bse.subject_for("bjorn-privat", "enhed-42") == before


def test_en_anden_installation_faar_et_andet_emne(tmp_path, monkeypatch):
    here = bse.subject_for("u", "c")
    monkeypatch.setattr(state_store, "_STATE_DIR", tmp_path / "anden-installation")
    restart(monkeypatch)
    assert bse.subject_for("u", "c") != here    # saltet er pr. installation: ingen opslag på tværs


def test_saltet_ligger_privat_og_er_ikke_ejer_eller_klient_id(isolated_identity):
    bse.subject_for("bjorn-privat", "enhed-42")
    path = isolated_identity / f"{bse.IDENTITY_KEY}.json"
    assert stat.S_IMODE(os.stat(path).st_mode) == 0o600
    raw = path.read_text()
    assert "bjorn" not in raw and "enhed" not in raw
    assert set(json.loads(raw)) == {"salt", "boot"} and len(json.loads(raw)["salt"]) == 32


# ── generation: monoton på tværs af genstarter ─────────────────────────────

def test_generationen_stiger_med_registreringsraekkefoelgen_i_en_proces():
    base = bse.generation_base()
    assert [bse.generation_for(base, n) for n in (1, 2, 3)] == [base + 1, base + 2, base + 3]


def test_en_ny_proces_har_altid_en_hoejere_generation_end_alle_foer_den(monkeypatch):
    """Det en nulstillet reg_seq ville bryde: proces 2's ALLERFØRSTE registrering må slå proces 1's SIDSTE."""
    monkeypatch.setattr(bse.time, "time", lambda: 1_800_000_000.0)
    first = bse.generation_base()
    last_of_first = bse.generation_for(first, 999_999)
    restart(monkeypatch)
    monkeypatch.setattr(bse.time, "time", lambda: 1_800_000_000.0)   # SAMME sekund: tælleren er det der garanterer det
    second = bse.generation_base()
    assert bse.generation_for(second, 1) > last_of_first


def test_et_ur_der_gaar_tilbage_giver_ikke_en_lavere_generation(monkeypatch):
    monkeypatch.setattr(bse.time, "time", lambda: 1_800_000_500.0)
    first = bse.generation_base()
    restart(monkeypatch)
    monkeypatch.setattr(bse.time, "time", lambda: 1_700_000_000.0)   # uret er stillet langt tilbage
    assert bse.generation_base() > first


def test_et_ur_der_er_foran_slaar_igennem(monkeypatch):
    monkeypatch.setattr(bse.time, "time", lambda: 5.0)
    small = bse.generation_base()
    restart(monkeypatch)
    monkeypatch.setattr(bse.time, "time", lambda: 1_800_000_000.0)
    assert bse.generation_base() == 1_800_000_000 * bse.GENERATION_SPAN > small


def test_registreringsnummeret_klemmes_saa_det_aldrig_boelger_ind_i_naeste_proces():
    base = bse.generation_base()
    assert bse.generation_for(base, 5_000_000) == base + bse.GENERATION_SPAN - 1


def test_en_genstart_laeser_og_gemmer_taelleren_under_laas(monkeypatch, isolated_identity):
    locks: list[str] = []
    real = state_store.med_laas

    def recording(name):
        locks.append(name)
        return real(name)

    monkeypatch.setattr(state_store, "med_laas", recording)
    bse.generation_base()
    assert locks == [bse.IDENTITY_KEY]
    assert json.loads((isolated_identity / f"{bse.IDENTITY_KEY}.json").read_text())["boot"] > 0


# ── fejl: aldrig et nedbrud, og aldrig en tavs ustabilitet ──────────────────

def test_en_ulaeselig_identitetsfil_giver_proceslokal_identitet_uden_at_overskrive_den(isolated_identity, caplog):
    path = isolated_identity / f"{bse.IDENTITY_KEY}.json"
    path.write_text("{ikke json")
    os.chmod(path, 0o600)
    subject = bse.subject_for("u", "c")
    assert subject.startswith("bridge-") and subject == bse.subject_for("u", "c")   # stabilt i processen
    assert path.read_text() == "{ikke json"          # korruptionen overskrives ikke i tavshed
    assert "proceslokal" in caplog.text


def test_en_fil_uden_gyldigt_salt_faar_et_nyt_og_bevarer_taelleren(isolated_identity):
    path = isolated_identity / f"{bse.IDENTITY_KEY}.json"
    path.write_text(json.dumps({"salt": "x", "boot": 41}))
    os.chmod(path, 0o600)
    base = bse.generation_base()
    saved = json.loads(path.read_text())
    assert len(saved["salt"]) == 32 and saved["boot"] > 41 and base == saved["boot"] * bse.GENERATION_SPAN


def test_en_state_der_ikke_kan_skrives_giver_proceslokal_identitet_og_en_advarsel(monkeypatch, caplog):
    def boom(name, data):
        raise state_store.PrivateStoreError("skrivebeskyttet")

    monkeypatch.setattr(state_store, "save_json_private", boom)
    assert bse.generation_base() > 0 and bse.subject_for("u", "c").startswith("bridge-")
    assert "proceslokal" in caplog.text


def test_identiteten_hentes_kun_en_gang_pr_proces(monkeypatch):
    calls: list[int] = []
    real = state_store.save_json_private
    monkeypatch.setattr(state_store, "save_json_private", lambda n, d: (calls.append(1), real(n, d))[1])
    for _ in range(5):
        bse.subject_for("u", "c")
        bse.generation_base()
    assert calls == [1]


# ── hullerne mutationerne fandt ─────────────────────────────────────────────

@pytest.mark.parametrize("previous", [True, False, -5, "7", 3.5, None, [], {}])
def test_en_ugyldig_boot_taeller_tages_ikke_for_gode_varer(isolated_identity, monkeypatch, previous):
    """Uret sat til 0, så kun tællerens egen validering afgør: en ugyldig tæller regnes som 0, aldrig som 1, -5 eller 7."""
    path = isolated_identity / f"{bse.IDENTITY_KEY}.json"
    path.write_text(json.dumps({"salt": "a" * 32, "boot": previous}))
    os.chmod(path, 0o600)
    monkeypatch.setattr(bse.time, "time", lambda: 0.0)
    assert bse.generation_base() == 1 * bse.GENERATION_SPAN       # max(0 + 1, 0)


def test_en_gyldig_boot_taeller_haeves_med_een(isolated_identity, monkeypatch):
    path = isolated_identity / f"{bse.IDENTITY_KEY}.json"
    path.write_text(json.dumps({"salt": "b" * 32, "boot": 40}))
    os.chmod(path, 0o600)
    monkeypatch.setattr(bse.time, "time", lambda: 0.0)
    assert bse.generation_base() == 41 * bse.GENERATION_SPAN


def test_mange_traade_der_starter_samtidigt_henter_identiteten_praecis_en_gang(monkeypatch):
    import threading

    saves: list[int] = []
    real = state_store.save_json_private
    monkeypatch.setattr(state_store, "save_json_private", lambda n, d: (saves.append(1), real(n, d))[1])
    barrier = threading.Barrier(12)
    subjects: list[str] = []

    def first_use():
        barrier.wait()
        subjects.append(bse.subject_for("u", "c"))

    threads = [threading.Thread(target=first_use) for _ in range(12)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(10)
    assert saves == [1] and len(set(subjects)) == 1


