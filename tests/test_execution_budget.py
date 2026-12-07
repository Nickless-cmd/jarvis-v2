"""Levende execution-budget — de fire akser, holdt adskilt (Fase 4).

Bjørn: «Adskil følgende mekanismer eksplicit: antal bestilte, admittede,
dispatchede og afstemte kald; concurrency og samlet execution-budget;
tokenforbrug, økonomi, tid og antal execution-forsøg; Centralens adaptive
budgetter og ejerens hårde ressourcegrænser.»

Testene her låser den skelnen — og de tre ting der gør den sikker: reservationen
er atomisk under parallel belastning, en adaptiv justering kan kun SÆNKE
ejerens grænse, og reservationen er IDENTITETSBASERET så en bølge der køres
igen ikke tæller dobbelt.

## Den afgørende integrationstest

`test_afgoerende_otte_kald_boelge_tre_budget_fire` er den kontrakt Bjørn
efterspurgte: 8 bestilte kald, bølgestørrelse 3, autoriseret budget 4. Præcis
4 må dispatches, alle 8 skal have en disposition, og budgettet må ikke
nulstilles mellem bølgerne. Den kører bølge-løkken som `visible_tool_exec`
gør den — samme funktioner, ikke en efterligning af dem.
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
    assert eb.reserver(run, key, "c1") is True
    # Reservationen bandt pladsen; foerst her forlod kaldet serveren.
    assert eb.noter_dispatch(run, key, "c1") is True
    eb.afregn(run, key, call_id="c1", udfald="succeeded")

    st = eb.tilstand(run, key)
    assert st["bestilt"] == 10
    assert st["admitted"] == 5
    assert st["reserved"] == 1
    assert st["dispatched"] == 1
    assert st["settled"] == 1
    # Et kald kan være bestilt uden at være admitted: 5 af 10 slap igennem.
    assert st["bestilt"] > st["admitted"]


def test_uafgjorte_er_dispatchet_men_ikke_afregnet():
    """Det er dem en bølge eller oprydning skal tage stilling til."""
    run, key = _run(), "rk-1"
    eb.aabn_runde(run, key, bestilt=3)
    for i in range(3):
        assert eb.reserver(run, key, f"c{i}") is True
        eb.noter_dispatch(run, key, f"c{i}")
    eb.afregn(run, key, call_id="c0", udfald="succeeded")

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

    def forsøg(i: int):
        ok = eb.reserver(run, key, f"c{i}")
        with lock:
            resultater.append(ok)

    tråde = [threading.Thread(target=forsøg, args=(i,)) for i in range(20)]
    for t in tråde:
        t.start()
    for t in tråde:
        t.join()

    assert sum(resultater) == 4, f"forventede 4, fik {sum(resultater)}"
    assert eb.tilstand(run, key)["reserved"] == 4


# ── 3. Ingen stiltiende nulstilling ──────────────────────────────────────


def test_dobbelt_aabning_naegtes():
    """En ny åbning må ikke overskrive en igangværende rundes tællere."""
    run, key = _run(), "rk-1"
    eb.aabn_runde(run, key, bestilt=5)
    eb.reserver(run, key, "c1")

    with pytest.raises(eb.RundeFindes):
        eb.aabn_runde(run, key, bestilt=5)

    # Tælleren står stadig på 1 — nulstillingen blev afvist, ikke udført.
    assert eb.tilstand(run, key)["reserved"] == 1


def test_genaabn_bevarer_taellere():
    """Et retry af samme batch nulstiller ikke et forbrug der allerede er brugt."""
    run, key = _run(), "rk-1"
    eb.aabn_runde(run, key, bestilt=5)
    eb.reserver(run, key, "c1")

    eb.genaabn_runde(run, key)

    st = eb.tilstand(run, key)
    assert st["reserved"] == 1
    assert st["forsog"] == 1


# ── 4. Afregning kræver et udfald og en identitet ────────────────────────


def test_afregning_uden_udfald_naegtes():
    """Et uklassificeret kald må ikke se afregnet ud."""
    run, key = _run(), "rk-1"
    eb.aabn_runde(run, key, bestilt=1)
    eb.reserver(run, key, "c1")

    with pytest.raises(ValueError):
        eb.afregn(run, key, call_id="c1", udfald="")

    assert eb.tilstand(run, key)["settled"] == 0


def test_afregning_uden_identitet_naegtes():
    """Uden et call_id kan afregningen ikke gøres idempotent — så nægter vi."""
    run, key = _run(), "rk-1"
    eb.aabn_runde(run, key, bestilt=1)
    eb.reserver(run, key, "c1")

    with pytest.raises(ValueError):
        eb.afregn(run, key, call_id="", udfald="succeeded")


def test_reservation_uden_identitet_naegtes():
    """En anonym reservation er en tæller vi ikke kan efterprøve."""
    run, key = _run(), "rk-1"
    eb.aabn_runde(run, key, bestilt=1)

    assert eb.reserver(run, key, "") is False
    assert eb.tilstand(run, key)["dispatched"] == 0


# ── 5. Idempotent afregning på tværs af bølger ───────────────────────────


def test_afregning_er_idempotent():
    """Samme kald afregnet to gange tæller ÉN gang.

    Det er hvad «idempotent på tværs af bølger» betyder: en bølge der køres
    igen, eller et resultat der kommer to gange, må ikke få det til at se ud
    som om to kald blev gennemført.
    """
    run, key = _run(), "rk-1"
    eb.aabn_runde(run, key, bestilt=2)
    eb.reserver(run, key, "c1")
    eb.noter_dispatch(run, key, "c1")

    assert eb.afregn(run, key, call_id="c1", udfald="succeeded") is True
    assert eb.afregn(run, key, call_id="c1", udfald="succeeded") is False

    st = eb.tilstand(run, key)
    assert st["settled"] == 1
    assert st["dispatched"] == 1


def test_samme_kald_maa_ikke_dispatches_to_gange():
    """Et afregnet kald-ID må ikke reserveres igen i en senere bølge.

    Uden dette værn kunne en bølge der køres igen sende den samme mutation
    gennem vejen to gange — netop den skjulte fordobling budgettet findes for
    at forhindre.
    """
    run, key = _run(), "rk-1"
    eb.aabn_runde(run, key, bestilt=2)
    assert eb.reserver(run, key, "c1") is True
    eb.afregn(run, key, call_id="c1", udfald="succeeded")

    assert eb.reserver(run, key, "c1") is False
    assert eb.tilstand(run, key)["reserved"] == 1


# ── 6. Forsøg og tid HÅNDHÆVES ───────────────────────────────────────────


def test_forsoegsloft_haandhaeves():
    """`max_attempts` var et konfigurationsfelt uden en læser. Nu stopper det.

    Grænsen gælder den LOGISKE OPERATION, ikke det enkelte id (8/12-2026): et
    nyt call_id for det samme arbejde må ikke åbne et frisk forsøgsbudget.
    Samtidig må samme call_id kun reserveres ÉN gang — en anden reservation er
    det samme kald dispatchet to gange, ikke et nyt forsøg. De to ting blev før
    blandet sammen, fordi der kun fandtes ét tal.
    """
    run, key = _run(), "rk-1"
    eb.aabn_runde(run, key, bestilt=10)

    op = "samme-arbejde"
    assert eb.reserver(run, key, "c1", operation_key=op) is True
    assert eb.reserver(run, key, "c2", operation_key=op) is True
    assert eb.reserver(run, key, "c3", operation_key=op) is True
    assert eb.reserver(run, key, "c4", operation_key=op) is False, (
        "fjerde forsøg på samme operation skulle være nægtet"
    )
    # Samme id to gange er en dublet — ikke et forsøg, uanset loftet.
    assert eb.reserver(run, key, "c1", operation_key=op) is False


def test_tidsgraense_haandhaeves(monkeypatch):
    """`max_seconds` var også kun konfiguration. Nu afvises reservationen."""
    run, key = _run(), "rk-1"
    eb.aabn_runde(run, key, bestilt=10)
    # Sæt rundens åbningstid tilbage i tiden, så væg-tiden er overskredet.
    with eb._conn() as conn:
        eb._ensure(conn)
        conn.execute(
            "UPDATE execution_budget_ledger SET aabnet_at = datetime('now', '-120 seconds') "
            "WHERE run_id = ? AND round_key = ?",
            (run, key),
        )
        conn.commit()

    monkeypatch.setattr(eb, "haarde_graenser", lambda: eb.Graenser(
        max_dispatched=10, max_concurrent=5, max_attempts=3, max_seconds=60.0))

    assert eb.reserver(run, key, "c1") is False
    assert eb.tilstand(run, key)["dispatched"] == 0


# ── 7. Hård grænse vs adaptiv justering ─────────────────────────────────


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


# ── 8. Den afgørende integrationstest ────────────────────────────────────


def test_afgoerende_otte_kald_boelge_tre_budget_fire():
    """8 bestilte, bølgestørrelse 3, autoriseret budget 4.

    Præcis 4 må dispatches. Alle 8 skal have en disposition. Ingen
    budgetnulstilling mellem bølgerne.

    Løkken er den samme som `visible_tool_exec` kører: læs resterende plads,
    snit bølgen til min(concurrency, plads), reserver pr. kald, afregn pr.
    kald, og giv de resterende en terminal `deferred` — ikke en ny bølge der
    prøver igen i det uendelige.
    """
    run, key = _run(), "rk-1"
    eb.aabn_runde(run, key, bestilt=8, adaptiv=4)

    BOELGE = 3
    kald = [f"rt-{i}" for i in range(8)]
    koen = list(kald)
    dispatchet: list[str] = []
    disposition: dict[str, str] = {}
    boelger = 0

    while koen:
        plads = eb.resterende(run, key)
        cap = BOELGE if plads < 0 else min(BOELGE, plads)
        if cap <= 0:
            # Ingen plads tilbage: resten er terminalt udsat, ikke «prøv igen».
            for c in koen:
                disposition[c] = "deferred"
            koen.clear()
            break
        boelge = koen[:cap]
        koen = koen[cap:]
        boelger += 1
        for c in boelge:
            if eb.reserver(run, key, c):
                eb.noter_dispatch(run, key, c)
                dispatchet.append(c)
                eb.afregn(run, key, call_id=c, udfald="succeeded")
                disposition[c] = "succeeded"
            else:
                disposition[c] = "deferred"

    # 1. Præcis 4 dispatchet — ikke 8, ikke 3.
    assert len(dispatchet) == 4, f"dispatchede {len(dispatchet)}: {dispatchet}"
    # 2. Alle 8 har en disposition. Ingen kald forsvinder.
    assert len(disposition) == 8
    assert set(disposition) == set(kald)
    # 3. Fordelingen: 4 kørte, 4 blev udsat.
    assert sum(1 for v in disposition.values() if v == "succeeded") == 4
    assert sum(1 for v in disposition.values() if v == "deferred") == 4
    # 4. Bølgerne: 3 + 1, derefter stop. Ikke nulstillet imellem.
    assert boelger == 2, f"forventede 2 bølger, fik {boelger}"
    # 5. Ledgeren stemmer: forbrugt = 4, afregnet = 4, intet uafgjort.
    st = eb.tilstand(run, key)
    assert st["dispatched"] == 4
    assert st["settled"] == 4
    assert st["uafgjorte"] == 0
    assert st["bestilt"] == 8


def test_resterende_giver_minus_en_uden_loft():
    """Uden et loft er svaret «ubegrænset», ikke nul."""
    run, key = _run(), "rk-1"
    eb.aabn_runde(run, key, bestilt=5)
    assert eb.resterende(run, key) == -1


def test_resterende_taeller_ned_og_stopper_paa_nul():
    """Pladsen er loftet minus det allerede dispatchede."""
    run, key = _run(), "rk-1"
    eb.aabn_runde(run, key, bestilt=5, adaptiv=2)
    assert eb.resterende(run, key) == 2
    eb.reserver(run, key, "c1")
    assert eb.resterende(run, key) == 1
    eb.reserver(run, key, "c2")
    assert eb.resterende(run, key) == 0


# ── 9. Autonom-justeringen er genbrug, ikke en parallel mekanisme ────────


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
