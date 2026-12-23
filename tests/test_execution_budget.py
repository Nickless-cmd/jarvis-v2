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

import json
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


def _tool_completed_event(
    *, run: str, round_key: str, call_id: str, operation_key: str,
    scope: dict[str, str], status: str = "ok", tool: str = "verify_file_contains",
    reconciliation_evidence: dict[str, str] | None = None,
) -> None:
    """Insert the real durable event shape into the same isolated SQLite source."""
    payload = {
        "tool": tool,
        "status": status,
        "run_id": run,
        "round_key": round_key,
        "tool_use_id": call_id,
        "call_id": call_id,
        "operation_key": operation_key,
        "owner": scope.get("owner", ""),
        "workspace": scope.get("workspace", ""),
        "execution_target": scope.get("target", ""),
        "mandate": scope.get("mandate", ""),
    }
    if reconciliation_evidence is not None:
        payload["reconciliation_evidence"] = dict(reconciliation_evidence)
    with eb._conn() as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS events ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, "
            "payload_json TEXT NOT NULL, created_at TEXT NOT NULL)"
        )
        conn.execute(
            "INSERT INTO events(kind, payload_json, created_at) VALUES (?,?,?)",
            ("tool.completed", json.dumps(payload), "2026-12-08T12:00:00+00:00"),
        )


def _unknown_and_verifier(
    *, verifier_scope: dict[str, str] | None = None,
    evidence_conclusion: str = "confirmed_absent",
    evidence_policy: str = "",
):
    run, rk = _run(), "rk-receipt"
    target_scope = {
        "owner": "bjorn", "workspace": "main", "target": "server:interactive",
        "session_id": "s1", "mandate": "mandate-1", "tool_scope": "all",
    }
    verifier_scope = dict(verifier_scope or target_scope)
    eb.aabn_runde(run, rk, bestilt=2)
    assert eb.reserver(
        run, rk, "target-1", operation_key="target-op",
        effect_class="non_idempotent_write", operation_scope=target_scope,
    )
    assert eb.noter_dispatch(run, rk, "target-1")
    assert eb.noter_ukendt_udfald(run, rk, "target-1")
    assert eb.reserver(
        run, rk, "verify-1", operation_key="verify-op",
        effect_class="read_only", operation_scope=verifier_scope,
    )
    assert eb.noter_dispatch(run, rk, "verify-1")
    assert eb.afregn(run, rk, call_id="verify-1", udfald="ok")
    _tool_completed_event(
        run=run, round_key=rk, call_id="verify-1", operation_key="verify-op",
        scope=verifier_scope,
        reconciliation_evidence={
            "target_call_id": "target-1",
            "target_operation_key": "target-op",
            "conclusion": evidence_conclusion,
            "detail": "målet findes ikke" if evidence_conclusion != "compensated"
            else "rollback verificeret",
            **({"compensation_policy": evidence_policy} if evidence_policy else {}),
        },
    )
    return run, rk, target_scope, verifier_scope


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


# ── 10. Cancellation og fire durable udfaldstilstande ────────────────────


def _call_row(run_id: str, call_id: str) -> dict:
    with eb._conn() as conn:
        eb._ensure(conn)
        conn.row_factory = __import__("sqlite3").Row
        row = conn.execute(
            "SELECT call_id, dispatched, settled, outcome_state, receipt, "
            "       effect_class, idempotency_key, reconciled "
            "FROM execution_budget_calls WHERE run_id = ? AND call_id = ?",
            (run_id, call_id),
        ).fetchone()
        return dict(row) if row is not None else {}


def test_durable_tilstand_requested_bevarer_uafgjort_og_blokerer_retry():
    """Tilstand 1 (`requested`): afbrydelse anmodet, kaldet kan stadig køre (`settled=0`)."""
    run, rk = _run(), "rk-req"
    eb.aabn_runde(run, rk, bestilt=2)
    assert eb.reserver(
        run, rk, "c1", operation_key="op-req", effect_class="non_idempotent_write",
    ) is True
    assert eb.noter_dispatch(run, rk, "c1") is True

    assert eb.noter_ukendt_udfald(
        run, rk, "c1", tilstand="requested", grund="user_abort", receipt="sig-abort-1",
    ) is True

    row = _call_row(run, "c1")
    assert row["dispatched"] == 1
    assert row["settled"] == 0
    assert row["outcome_state"] == "requested"
    assert row["receipt"] == "sig-abort-1"
    st = eb.tilstand(run, rk)
    assert (st["dispatched"], st["settled"], st["uafgjorte"]) == (1, 0, 1)
    assert eb.operation_tilstand(run, operation_key="op-req")["outcome_state"] == "requested"
    # `afregn` med `requested` må ikke afslutte rækken.
    assert eb.afregn(run, rk, call_id="c1", udfald="requested") is False
    # Mens kaldet stadig kan køre (`requested`), afvises retry gennem `reserver`.
    assert eb.reserver(
        run, rk, "c2", operation_key="op-req", effect_class="non_idempotent_write",
    ) is False


def test_durable_tilstand_requested_til_confirmed_afregner_og_aabner_retry():
    """`confirmed_absent`: værten bekræftede stop UDEN effekt.

    Kaldet er afsluttet (`settled=1`), men intet blev udført — så et nyt
    autoriseret forsøg skal kunne åbnes. Den bare `confirmed` er den
    legacy-etiket der betød præcis dette; den præcise tilstand er
    `confirmed_absent` (GPT + Bjoern, 8/12-2026), og kun den åbner retry.
    """
    run, rk = _run(), "rk-conf"
    eb.aabn_runde(run, rk, bestilt=2)
    assert eb.reserver(
        run, rk, "c1", operation_key="op-conf", effect_class="non_idempotent_write",
    ) is True
    assert eb.noter_dispatch(run, rk, "c1") is True
    assert eb.noter_ukendt_udfald(run, rk, "c1", tilstand="requested", grund="abort") is True

    assert eb.noter_ukendt_udfald(
        run, rk, "c1", tilstand="confirmed_absent", receipt="host-stopped-clean",
    ) is True

    row = _call_row(run, "c1")
    assert row["dispatched"] == 1
    assert row["settled"] == 1
    assert row["outcome_state"] == "confirmed_absent"
    assert row["receipt"] == "host-stopped-clean"
    st = eb.tilstand(run, rk)
    assert (st["dispatched"], st["settled"], st["uafgjorte"]) == (1, 1, 0)
    assert eb.run_tilstand(run)["settled"] == 1
    # Idempotent: en gentagen `confirmed_absent` må ikke tælle dobbelt.
    assert eb.noter_ukendt_udfald(run, rk, "c1", tilstand="confirmed_absent") is False
    assert eb.tilstand(run, rk)["settled"] == 1
    # Da intet blev udført, må operationen retries med nyt call_id.
    assert eb.reserver(
        run, rk, "c2", operation_key="op-conf", effect_class="non_idempotent_write",
    ) is True


def test_durable_tilstand_requested_til_known_effect_afregner_i_ledger():
    """Tilstand 3 (`known_effect`): kaldet blev udført, effekten er kendt og afregnet."""
    run, rk = _run(), "rk-known"
    eb.aabn_runde(run, rk, bestilt=2)
    assert eb.reserver(
        run, rk, "c1", operation_key="op-known", effect_class="non_idempotent_write",
    ) is True
    assert eb.noter_dispatch(run, rk, "c1") is True
    assert eb.noter_ukendt_udfald(run, rk, "c1", tilstand="requested", grund="abort") is True

    assert eb.noter_ukendt_udfald(
        run, rk, "c1", tilstand="known_effect", receipt="commit-sha-99",
    ) is True

    row = _call_row(run, "c1")
    assert row["dispatched"] == 1
    assert row["settled"] == 1
    assert row["outcome_state"] == "known_effect"
    assert row["receipt"] == "commit-sha-99"
    st = eb.tilstand(run, rk)
    assert (st["dispatched"], st["settled"], st["uafgjorte"]) == (1, 1, 0)
    assert eb.run_tilstand(run)["settled"] == 1
    # Terminal: må ikke ændres tilbage til requested eller unknown_outcome.
    assert eb.noter_ukendt_udfald(run, rk, "c1", tilstand="unknown_outcome") is False
    assert _call_row(run, "c1")["outcome_state"] == "known_effect"


def test_durable_tilstand_unknown_outcome_kan_aldrig_afregnes_som_ren_fejl():
    """Tilstand 4 (`unknown_outcome`) bevarer `settled=0` og afviser ren fejl-afregning."""
    run, rk = _run(), "rk-unk"
    eb.aabn_runde(run, rk, bestilt=2)
    assert eb.reserver(
        run, rk, "c1", operation_key="op-unk", effect_class="non_idempotent_write",
    ) is True
    assert eb.noter_dispatch(run, rk, "c1") is True
    assert eb.noter_ukendt_udfald(run, rk, "c1", tilstand="requested", grund="timeout") is True
    assert eb.noter_ukendt_udfald(
        run, rk, "c1", tilstand="unknown_outcome", receipt="abandoned-after-grace",
    ) is True

    row = _call_row(run, "c1")
    assert row["dispatched"] == 1
    assert row["settled"] == 0
    assert row["outcome_state"] == "unknown_outcome"
    assert row["receipt"] == "abandoned-after-grace"

    # Tilstand 4 må ALDRIG afregnes som en ren fejl eller nedgraderes uden reconciliation.
    for udfald in ("error", "failed_documented", "cancelled", "confirmed", "unknown_outcome"):
        assert eb.afregn(run, rk, call_id="c1", udfald=udfald) is False
    assert eb.noter_ukendt_udfald(run, rk, "c1", tilstand="requested") is False
    assert eb.noter_ukendt_udfald(run, rk, "c1", tilstand="confirmed") is False

    row_efter = _call_row(run, "c1")
    assert row_efter["settled"] == 0
    assert row_efter["outcome_state"] == "unknown_outcome"
    assert eb.tilstand(run, rk)["uafgjorte"] == 1


def test_unknown_outcome_blokerer_mutation_men_ikke_read_only_eller_idempotensnoegle():
    """Tilstand 4 blokerer replay af mutation uden idempotensnøgle, men tillader
    beviseligt `read_only` og mutation med samme idempotensnøgle gennem `reserver`."""
    run, rk0, rk1 = _run(), "rk-0", "rk-1"
    eb.aabn_runde(run, rk0, bestilt=3)
    eb.aabn_runde(run, rk1, bestilt=6)

    # 1. Mutation uden idempotensnøgle -> unknown_outcome -> BLOKERET i reserver.
    assert eb.reserver(
        run, rk0, "m1", operation_key="op-mut", effect_class="non_idempotent_write",
    ) is True
    assert eb.noter_dispatch(run, rk0, "m1") is True
    assert eb.noter_ukendt_udfald(run, rk0, "m1", tilstand="unknown_outcome") is True

    assert eb.reserver(
        run, rk1, "m2", operation_key="op-mut", effect_class="non_idempotent_write",
    ) is False
    # Må ikke omgås ved at omklassificere retry til read_only eller eftermontere nøgle.
    assert eb.reserver(
        run, rk1, "m3", operation_key="op-mut", effect_class="read_only",
    ) is False
    assert eb.reserver(
        run, rk1, "m4", operation_key="op-mut",
        effect_class="non_idempotent_write", idempotency_key="eftermonteret",
    ) is False

    # 2. Beviseligt `read_only`-kald -> unknown_outcome -> TILLADT i reserver.
    assert eb.reserver(
        run, rk0, "r1", operation_key="op-read", effect_class="read_only",
    ) is True
    assert eb.noter_dispatch(run, rk0, "r1") is True
    assert eb.noter_ukendt_udfald(run, rk0, "r1", tilstand="unknown_outcome") is True

    assert eb.reserver(
        run, rk1, "r2", operation_key="op-read", effect_class="read_only",
    ) is True

    # 3. Mutation MED idempotensnøgle -> unknown_outcome. Nøglen alene er IKKE et
    #    bevis (8/12-2026): kun når den UDFØRENDE tjeneste selv håndhæver den, må
    #    et retry slippe igennem. Ellers ville nøglen være en undskyldning for at
    #    udføre mutationen igen.
    assert eb.reserver(
        run, rk0, "i1", operation_key="op-idem",
        effect_class="non_idempotent_write", idempotency_key="idem-key-42",
        tool_name="nexus_post",
    ) is True
    assert eb.noter_dispatch(run, rk0, "i1") is True
    assert eb.noter_ukendt_udfald(run, rk0, "i1", tilstand="unknown_outcome") is True
    assert _call_row(run, "i1")["idempotency_key"] == "idem-key-42"

    assert eb.reserver(
        run, rk1, "i2", operation_key="op-idem",
        effect_class="non_idempotent_write", idempotency_key="",
    ) is False
    assert eb.reserver(
        run, rk1, "i3", operation_key="op-idem",
        effect_class="non_idempotent_write", idempotency_key="forkert-noegle",
    ) is False
    # Samme nøgle, men INTET værktøj der beviseligt håndhæver den -> BLOKERET.
    assert eb.reserver(
        run, rk1, "i4", operation_key="op-idem",
        effect_class="non_idempotent_write", idempotency_key="idem-key-42",
    ) is False
    # Samme nøgle OG et værktøj hvis tjeneste selv håndhæver den -> TILLADT.
    assert eb.reserver(
        run, rk1, "i5", operation_key="op-idem",
        effect_class="non_idempotent_write", idempotency_key="idem-key-42",
        tool_name="nexus_post",
    ) is True


def test_tool_completed_receipt_slaas_op_paa_call_og_operation_sammen():
    """Mutation: lookup på kun call_id eller kun operation_key accepterer krydsbinding."""
    run, rk, _target_scope, verifier_scope = _unknown_and_verifier()

    receipt = eb.valider_tool_completed_receipt(
        "verify-1", "verify-op", run_id=run,
    )

    assert receipt["call_id"] == "verify-1"
    assert receipt["operation_key"] == "verify-op"
    assert receipt["event_id"] > 0
    assert receipt["owner"] == verifier_scope["owner"]
    with pytest.raises(ValueError, match="operation"):
        eb.valider_tool_completed_receipt("verify-1", "fremmed-op", run_id=run)
    with pytest.raises(ValueError, match="call_id"):
        eb.valider_tool_completed_receipt("fremmed-call", "verify-op", run_id=run)


def test_reconciliation_evidens_bevarer_legacy_positional_felter():
    """Mutation: indsæt nye felter før den gamle konklusion/detalje-signatur."""
    evidence = eb.ReconciliationEvidens(
        "target-1", "verify-1", "bjorn", "confirmed_applied", "applied",
    )

    assert evidence.konklusion == "confirmed_applied"
    assert evidence.detalje == "applied"
    assert evidence.receipt_operation_key == ""


def test_tool_completed_receipt_afviser_tvetydige_dubletter():
    """Mutation: vælg blot første event, når samme binding findes to gange."""
    run, rk, _target_scope, verifier_scope = _unknown_and_verifier()
    _tool_completed_event(
        run=run, round_key=rk, call_id="verify-1", operation_key="verify-op",
        scope=verifier_scope,
    )

    with pytest.raises(ValueError, match="tvetydig"):
        eb.valider_tool_completed_receipt("verify-1", "verify-op", run_id=run)


def test_completed_event_alene_er_ikke_bevis_for_ekstern_virkning():
    """Selv callerens fritekst må ikke gøre en generisk `status=ok` til effektbevis."""
    run, rk, _target_scope, verifier_scope = _unknown_and_verifier()
    with eb._conn() as conn:
        conn.execute(
            "DELETE FROM events WHERE kind = 'tool.completed' AND "
            "json_extract(payload_json, '$.call_id') = 'verify-1'"
        )
    _tool_completed_event(
        run=run, round_key=rk, call_id="verify-1", operation_key="verify-op",
        scope=verifier_scope,
    )

    with pytest.raises(ValueError, match="struktureret.*domænebevis"):
        eb.afklar_operation(
            run, "target-op",
            evidens=eb.ReconciliationEvidens(
                call_id="target-1", receipt_id="verify-1",
                receipt_operation_key="verify-op", verified_by="bjorn",
                konklusion="confirmed_applied", detalje="caller siger anvendt",
            ),
        )

    assert eb.operation_tilstand(run, operation_key="target-op")["outcome_state"] == "unknown_outcome"


def test_verifierens_domaenebevis_skal_matche_maal_og_konklusion():
    """Mutation: accepter et struktureret bevis for en anden effektkonklusion."""
    run, _rk, _target_scope, _verifier_scope = _unknown_and_verifier(
        evidence_conclusion="confirmed_absent",
    )

    with pytest.raises(ValueError, match="mål-call.*mål-operation.*konklusion"):
        eb.afklar_operation(
            run, "target-op",
            evidens=eb.ReconciliationEvidens(
                call_id="target-1", receipt_id="verify-1",
                receipt_operation_key="verify-op", verified_by="bjorn",
                konklusion="confirmed_applied", detalje="caller siger anvendt",
            ),
        )

    assert eb.operation_tilstand(run, operation_key="target-op")["outcome_state"] == "unknown_outcome"


def test_verifikationsoperation_kraever_samme_autoritet_som_maaloperationen():
    """Mutation: fjern sammenligningen af owner/workspace/target/mandat."""
    foreign = {
        "owner": "michelle", "workspace": "other", "target": "server:interactive",
        "session_id": "s2", "mandate": "mandate-foreign", "tool_scope": "all",
    }
    run, _rk, _target_scope, _verifier_scope = _unknown_and_verifier(
        verifier_scope=foreign,
    )

    with pytest.raises(ValueError, match="autoritet"):
        eb.afklar_operation(
            run, "target-op",
            evidens=eb.ReconciliationEvidens(
                call_id="target-1", receipt_id="verify-1",
                receipt_operation_key="verify-op", verified_by="michelle",
                konklusion="confirmed_absent", detalje="målet findes ikke",
            ),
        )

    assert eb.operation_tilstand(run, operation_key="target-op")["outcome_state"] == "unknown_outcome"


def test_autoriseret_verifier_kan_afklare_eksplicit_bundet_operation():
    """Den positive kontrakt: target + verifier + receipt + autoritet er eksplicitte."""
    run, _rk, _target_scope, _verifier_scope = _unknown_and_verifier()

    changed = eb.afklar_operation(
        run, "target-op",
        evidens=eb.ReconciliationEvidens(
            call_id="target-1", receipt_id="verify-1",
            receipt_operation_key="verify-op", verified_by="bjorn",
            konklusion="confirmed_absent", detalje="målet findes ikke",
        ),
    )

    assert changed == 1
    assert eb.operation_tilstand(run, operation_key="target-op")["outcome_state"] == ""
    # Den afklarede række er ikke længere uafklaret; replay er åbent for absent.
    assert eb.reserver(
        run, "rk-receipt", "target-2", operation_key="target-op",
        effect_class="non_idempotent_write", operation_scope=_target_scope,
    ) is True


def test_compensated_kraever_selvstaendig_policy_reference():
    """Mutation: behandl compensation som en almindelig receipt-konklusion."""
    policy = "policy:write-file-rollback:v1"
    run, _rk, _target_scope, _verifier_scope = _unknown_and_verifier(
        evidence_conclusion="compensated", evidence_policy=policy,
    )
    base = dict(
        call_id="target-1", receipt_id="verify-1",
        receipt_operation_key="verify-op", verified_by="bjorn",
        konklusion="compensated", detalje="rollback verificeret",
    )

    with pytest.raises(ValueError, match="compensation_policy"):
        eb.afklar_operation(run, "target-op", evidens=eb.ReconciliationEvidens(**base))
    assert eb.operation_tilstand(run, operation_key="target-op")["outcome_state"] == "unknown_outcome"

    assert eb.afklar_operation(
        run, "target-op",
        evidens=eb.ReconciliationEvidens(
            **base, compensation_policy=policy,
        ),
    ) == 1


def test_adaptiv_loft_begraenser_top_level_og_ptc_paa_samme_runde(monkeypatch):
    """HUL 3: `adaptiv_loft` i ledgeren begrænser både top-level reservationer
    og PTC-subkald på samme `(run_id, round_key)`, og kan kun sænke ejerens loft."""
    from core.services import ptc_dispatch as pd
    from core.services.ptc_bridge import Call

    monkeypatch.setattr(
        eb, "haarde_graenser",
        lambda: eb.Graenser(max_dispatched=10, max_concurrent=5, max_attempts=3),
    )
    monkeypatch.setattr("core.tools.tool_scoping.is_tool_allowed", lambda **_: True)

    run, rk = _run(), "rk-adaptiv-ptc"
    eb.aabn_runde(run, rk, bestilt=4, adaptiv=2)

    assert eb.resterende(run, rk) == 2
    # 1. Top-level kald reserverer 1 af 2.
    assert eb.reserver(run, rk, "top-1", operation_key="op-top-1", effect_class="read_only") is True
    assert eb.resterende(run, rk) == 1

    # 2. PTC-subkald på samme runde forbruger 2 af 2.
    ctx = pd.for_run(
        run_id=run, round_key=rk, session_id="s-ptc", tool_scope="",
        role="owner", mandate="m-ptc", target="server:autonomous",
        owner="bjorn", workspace="bjorn", parent_call_id="top-1",
    )
    dispatch = pd.build_dispatch(ctx, execute=lambda _n, _a: {"status": "ok"})
    first_sub = dispatch(Call(1, "read_file", {"path": "/tmp/p1.txt"}))
    assert first_sub.ok is True
    assert eb.resterende(run, rk) == 0

    # 3. Næste PTC-subkald afvises, fordi adaptiv_loft=2 er udtømt.
    second_sub = dispatch(Call(2, "read_file", {"path": "/tmp/p2.txt"}))
    assert second_sub.ok is False
    assert "budgettet" in second_sub.error
    # Og et ekstra top-level kald afvises ligeledes.
    assert eb.reserver(run, rk, "top-2", operation_key="op-top-2", effect_class="read_only") is False
