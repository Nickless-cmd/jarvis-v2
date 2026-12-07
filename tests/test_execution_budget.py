"""Levende execution-budget — de fire akser, holdt adskilt (Fase 4, 7/12-2026).

Bjørn: «Adskil følgende mekanismer eksplicit: antal bestilte, admittede,
dispatchede og afstemte kald; concurrency og samlet execution-budget;
tokenforbrug, økonomi, tid og antal execution-forsøg; Centralens adaptive
budgetter og ejerens hårde ressourcegrænser.»

Testene her låser den skelnen — og de to ting der gør den sikker: reservationen
er atomisk under parallel belastning, og en adaptiv justering kan kun SÆNKE
ejerens grænse.
"""
from __future__ import annotations

import threading

import pytest

from core.services import execution_budget as eb


@pytest.fixture(autouse=True)
def _isoleret_db(tmp_path, monkeypatch):
    """Tests må ALDRIG skrive til den levende drifts-DB.

    Målt 7/12-2026: den første version af denne fil brugte `db_core.connect()`
    direkte, så en testkørsel oprettede `execution_budget_ledger` i
    ~/.jarvis-v2/state/jarvis.db og fik schema-vagten til at melde en ny tabel.
    En test der ændrer driftstilstanden er ikke en test — den er en mutation
    med et grønt resultat.
    """
    import sqlite3
    db = tmp_path / "budget.db"

    def _conn():
        c = sqlite3.connect(str(db))
        c.execute("PRAGMA busy_timeout = 5000")
        return c

    monkeypatch.setattr(eb, "_conn", _conn)
    yield


def _run() -> str:
    import uuid
    return f"test-{uuid.uuid4().hex[:10]}"


# ── 1. Kald-tælling: fire tal, ikke ét ───────────────────────────────────


def test_fire_taellere_er_adskilte():
    """Bestilt, admitted, dispatched og settled er fire forskellige tal."""
    run, key = _run(), "rk-1"
    eb.aabn_runde(run, key, bestilt=10)
    eb.noter_admitted(run, key, 5)
    assert eb.reserver(run, key, 1) is True
    eb.afregn(run, key, udfald="succeeded")

    st = eb.tilstand(run, key)
    assert st["bestilt"] == 10
    assert st["admitted"] == 5
    assert st["dispatched"] == 1
    assert st["settled"] == 1
    # Et kald kan være bestilt uden at være admitted: 5 af 10 slap igennem.
    assert st["bestilt"] > st["admitted"]


def test_uafgjorte_er_dispatchet_men_ikke_afregnet():
    """Det er dem en bølge eller oprydning skal tage stilling til."""
    run, key = _run(), "rk-1"
    eb.aabn_runde(run, key, bestilt=3)
    for _ in range(3):
        assert eb.reserver(run, key, 1) is True
    eb.afregn(run, key, udfald="succeeded")

    st = eb.tilstand(run, key)
    assert st["dispatched"] == 3
    assert st["settled"] == 1
    assert st["uafgjorte"] == 2


# ── 2. Atomisk reservation under parallel belastning ─────────────────────


def test_parallel_reservation_overskrider_aldrig_loftet():
    """20 tråde, loft 4: præcis 4 slipper igennem — ikke 5, ikke 20.

    Det er den eneste påstand der betyder noget: betingelsen står i WHERE, så
    databasen selv afgør kapløbet. En tæller i hukommelsen ville kunne lade to
    tråde læse samme tal og begge konkludere «der er plads».
    """
    run, key = _run(), "rk-1"
    eb.aabn_runde(run, key, bestilt=20, adaptiv=4)

    resultater: list[bool] = []
    lock = threading.Lock()

    def forsøg():
        ok = eb.reserver(run, key, 1)
        with lock:
            resultater.append(ok)

    tråde = [threading.Thread(target=forsøg) for _ in range(20)]
    for t in tråde:
        t.start()
    for t in tråde:
        t.join()

    assert sum(resultater) == 4, f"forventede 4, fik {sum(resultater)}"
    assert eb.tilstand(run, key)["dispatched"] == 4


# ── 3. Ingen stiltiende nulstilling ──────────────────────────────────────


def test_dobbelt_aabning_naegtes():
    """En ny åbning må ikke overskrive en igangværende rundes tællere."""
    run, key = _run(), "rk-1"
    eb.aabn_runde(run, key, bestilt=5)
    eb.reserver(run, key, 1)

    with pytest.raises(eb.RundeFindes):
        eb.aabn_runde(run, key, bestilt=5)

    # Tælleren står stadig på 1 — nulstillingen blev afvist, ikke udført.
    assert eb.tilstand(run, key)["dispatched"] == 1


def test_genaabn_bevarer_taellere():
    """Et retry af samme batch nulstiller ikke et forbrug der allerede er brugt."""
    run, key = _run(), "rk-1"
    eb.aabn_runde(run, key, bestilt=5)
    eb.reserver(run, key, 1)

    eb.genaabn_runde(run, key)

    st = eb.tilstand(run, key)
    assert st["dispatched"] == 1
    assert st["forsog"] == 1


# ── 4. Afregning kræver et udfald ────────────────────────────────────────


def test_afregning_uden_udfald_naegtes():
    """Et uklassificeret kald må ikke se afregnet ud."""
    run, key = _run(), "rk-1"
    eb.aabn_runde(run, key, bestilt=1)
    eb.reserver(run, key, 1)

    with pytest.raises(ValueError):
        eb.afregn(run, key, udfald="")

    assert eb.tilstand(run, key)["settled"] == 0


# ── 5. Hård grænse vs adaptiv justering ─────────────────────────────────


def test_adaptiv_kan_saenke_men_ikke_haave():
    """`effektiv = min(adaptiv, hård)`. Centralen må ikke give sig selv mere."""
    hård = eb.Graenser(max_dispatched=10, max_concurrent=5)

    sænket = hård.med_adaptiv(max_dispatched=3)
    assert sænket.max_dispatched == 3

    # Adaptiv VIL hæve over ejerens loft: den bliver klemt ned til 10.
    hævet = hård.med_adaptiv(max_dispatched=99)
    assert hævet.max_dispatched == 10


def test_adaptiv_kan_saette_graense_hvor_der_ingen_var():
    """Ejerens «ubegrænset» (0) må gerne indskrænkes af en adaptiv værdi."""
    ubegrænset = eb.Graenser(max_dispatched=0)
    justeret = ubegrænset.med_adaptiv(max_dispatched=4)
    assert justeret.max_dispatched == 4


def test_concurrency_og_samlet_budget_er_to_tal():
    """Bølgestørrelse og rundens loft er forskellige akser."""
    g = eb.Graenser(max_dispatched=20, max_concurrent=3)
    assert g.max_dispatched == 20
    assert g.max_concurrent == 3
    # At sænke concurrency rører ikke det samlede loft.
    assert g.med_adaptiv(max_concurrent=2).max_dispatched == 20


# ── 6. Autonom-justeringen er genbrug, ikke en parallel mekanisme ────────


def test_autonom_justering_laeser_den_eksisterende_mekanisme(monkeypatch):
    """`run_autonomy_context` ejer den autonome loft — vi læser den, ejer den ikke."""
    from core.services import run_autonomy_context as rac

    monkeypatch.setattr(rac, "autonomous_budget_state", lambda: {
        "max_tool_calls": 7, "tool_calls_used": 2,
        "deadline_set": False, "seconds_remaining": 0.0,
    })
    kald, concurrent = eb.autonom_justering()
    assert kald == 7
    assert concurrent is None  # den har intet concurrency-tal


def test_autonom_justering_uden_budget_giver_none(monkeypatch):
    """Ingen autonom kontekst = ingen justering. Ikke et gæt på nul."""
    from core.services import run_autonomy_context as rac

    monkeypatch.setattr(rac, "autonomous_budget_state", lambda: {
        "max_tool_calls": 0, "tool_calls_used": 0,
        "deadline_set": False, "seconds_remaining": 0.0,
    })
    kald, concurrent = eb.autonom_justering()
    assert kald is None
    assert concurrent is None
