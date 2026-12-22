"""Routine-listen: dekryptering sker kun naar de raa raekker er aendret (API-profil 22/12-2026: 16 % af tiden)."""
from __future__ import annotations

import pytest

from core.runtime import db_routines


class _Conn:
    def __init__(self, rows):
        self.rows = rows

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, *a, **k):
        return self

    def fetchall(self):
        return self.rows


@pytest.fixture
def liste(monkeypatch):
    state = {"rows": [("r1", "v1", b"\x01"), ("r2", "v1", b"\x02")], "dekrypteret": 0}
    monkeypatch.setattr(db_routines, "connect", lambda: _Conn(state["rows"]))
    monkeypatch.setattr(db_routines, "_ensure_tables", lambda conn: None)

    def vaerdier(row, decrypt_for=None):
        state["dekrypteret"] += 1
        return {"id": row[0], "version": row[1], "name": f"{row[0]}-{decrypt_for}"}
    monkeypatch.setattr(db_routines, "_routine_values", vaerdier)
    db_routines.clear_list_cache()
    yield state
    db_routines.clear_list_cache()


def _hent(**kw):
    return db_routines.list_routines(owner_user_id="o1", decrypt_for="o1", **kw)


def test_samme_raa_raekker_dekrypteres_kun_en_gang(liste):
    a = _hent()
    b = _hent()
    assert a == b and liste["dekrypteret"] == 2                 # 2 raekker, én dekryptering af hver


def test_aendrede_raekker_giver_et_nyt_svar_med_det_samme(liste):
    _hent()
    liste["rows"] = [("r1", "v2", b"\x01"), ("r2", "v1", b"\x02")]   # r1 redigeret
    nyt = _hent()
    assert [r["version"] for r in nyt] == ["v2", "v1"]
    assert liste["dekrypteret"] == 4


def test_ændret_blob_alene_er_nok_til_at_invalidere(liste):
    _hent()
    liste["rows"] = [("r1", "v1", b"\x09"), ("r2", "v1", b"\x02")]
    _hent()
    assert liste["dekrypteret"] == 4


def test_kaldere_kan_ikke_forurene_cachen(liste):
    for _ in range(2):                                           # foerste kald fylder cachen, andet er et HIT
        svar = _hent()
        svar[0]["name"] = "ÆNDRET AF KALDER"
        svar.append({"x": 1})
    ren = _hent()
    assert ren[0]["name"] == "r1-o1" and len(ren) == 2


def test_ttl_loeftet_goer_at_klartekst_ikke_bliver_for_evigt(liste, monkeypatch):
    _hent()
    monkeypatch.setattr(db_routines, "_LIST_CACHE_TTL_S", 0.0)
    _hent()
    assert liste["dekrypteret"] == 4


def test_forskellige_noegler_og_ejere_deler_ikke_cache(liste):
    _hent()
    db_routines.list_routines(owner_user_id="o1", decrypt_for="anden")
    assert liste["dekrypteret"] == 4


def test_uden_decrypt_for_cachees_intet(liste):
    db_routines.list_routines(owner_user_id="o1")
    db_routines.list_routines(owner_user_id="o1")
    assert liste["dekrypteret"] == 4 and db_routines._LIST_CACHE == {}
