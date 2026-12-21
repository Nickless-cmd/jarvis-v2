"""TF-IDF-fallbacken maa ikke fitte hele korpuset ved hvert opslag.

MAALT 21/12-2026 med py-spy paa jarvis-api (25 s, 3.036 samples): ~28 % af al
CPU stod i ``search_memory`` -> ``_tfidf_search``. Paa serveren har bjorns indeks
16.894 chunks, og ET fallback-opslag koster 3-3,6 s, fordi ``fit_transform``
koeres paa hele korpuset hver gang. Fallbacken rammes naar query-embeddet
fejler under belastning — saa belastningen selv goer hvert opslag dyrere.
"""
from __future__ import annotations

import pytest

from core.services import memory_search as m


def _chunks(*tekster):
    return [m.Chunk(text=t, source=f"f{i}.md", section=f"s{i}") for i, t in enumerate(tekster)]


@pytest.fixture(autouse=True)
def _tom_cache():
    m._TFIDF_CACHE.clear()
    yield
    m._TFIDF_CACHE.clear()


@pytest.fixture
def fits(monkeypatch):
    """Tael hvor mange gange en TfidfVectorizer faktisk fittes."""
    from sklearn.feature_extraction import text as sk_text

    antal = []
    orig = sk_text.TfidfVectorizer.fit_transform

    def taellende(self, raw, y=None):
        antal.append(len(list(raw)))
        return orig(self, raw, y)

    monkeypatch.setattr(sk_text.TfidfVectorizer, "fit_transform", taellende)
    return antal


KORPUS = [
    "kaffe og morgenmad i koekkenet",
    "serveren thrasher naar hukommelsen er fuld",
    "rutiner koerer via indbakken",
    "sansernes arkiv viser hvad der er set i hjemmet",
]


def test_gentagne_opslag_paa_samme_korpus_fitter_kun_en_gang(fits):
    chunks = _chunks(*KORPUS)
    foerste = m._tfidf_search("hukommelsen thrasher", chunks, 3)
    andet = m._tfidf_search("hukommelsen thrasher", chunks, 3)
    tredje = m._tfidf_search("rutiner indbakken", chunks, 3)

    assert fits == [len(KORPUS)], "modellen skal fittes praecis een gang for samme korpus"
    assert foerste == andet
    assert foerste and foerste[0]["source"] == "f1.md"
    assert tredje and tredje[0]["source"] == "f2.md"


def test_aendret_korpus_fittes_igen_og_giver_nye_resultater(fits):
    for korpus in (KORPUS, KORPUS + ["en helt ny fil om hukommelse"]):
        res = m._tfidf_search("hukommelse", _chunks(*korpus), 5)
    assert fits == [len(KORPUS), len(KORPUS) + 1]
    assert any(r["text"] == "en helt ny fil om hukommelse" for r in res)


def test_cachet_resultat_er_identisk_med_et_friskt_fit():
    chunks = _chunks(*KORPUS)
    friskt = m._tfidf_search("sansernes arkiv hjemmet", chunks, 4)
    m._TFIDF_CACHE.clear()
    m._tfidf_search("noget andet", chunks, 4)  # varmer cachen
    cachet = m._tfidf_search("sansernes arkiv hjemmet", chunks, 4)
    assert cachet == friskt
    assert all(r["method"] == "tfidf" for r in cachet)


def test_cachen_er_begraenset(fits):
    for i in range(m._TFIDF_CACHE_MAX + 3):
        m._tfidf_search("kaffe", _chunks(f"korpus nummer {i} kaffe", "andet"), 2)
    assert len(m._TFIDF_CACHE) == m._TFIDF_CACHE_MAX


def test_tomt_korpus_giver_tom_liste_og_kaster_ikke():
    assert m._tfidf_search("hvad som helst", [], 3) == []


def test_samme_antal_chunks_med_nyt_indhold_fittes_igen(fits):
    """En redigeret memory-fil giver typisk SAMME antal chunks — noeglen maa ikke kun vaere laengden."""
    foer = m._tfidf_search("hukommelse", _chunks("alfa", "beta hukommelse"), 2)
    efter = m._tfidf_search("hukommelse", _chunks("alfa hukommelse hukommelse", "beta"), 2)
    assert fits == [2, 2]
    assert foer[0]["source"] == "f1.md" and efter[0]["source"] == "f0.md"
