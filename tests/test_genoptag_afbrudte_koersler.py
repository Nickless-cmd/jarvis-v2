"""En crash-dræbt kørsel blev aldrig genoptaget — af TRE grunde.

## Målt 14/9-2026

I basen står 25 `runtime.visible_run_interrupted`-events. I den levende
direktørs 744 spor er der NUL om en afbrudt kørsel. Genoptagelsen har aldrig
fyret én eneste gang.

Bjørn: «Ja den skal ihf. Ikk død! Et run må aldrig død..» og «Tag dem».

## Grund 1 — eventet udgives før nogen lytter

Genstart-loggen, i rækkefølge:

    21:44:33  jarvis-runtime: session_boot_reconciler   ← stempler de døde
    21:44:34  jarvis-runtime: living_executive: listener started

`event_bus.subscribe()` lægger i en liste i PROCESSEN. Genopretteren — den
eneste der finder crash-dræbte kørsler — kører et sekund før lytteren
abonnerer, så eventet udgives til en tom abonnent-liste. Det er ikke et
kapløb; det er en fast rækkefølge, og den kan ikke vindes.

Derfor indhenter lytteren ved start: den læser afbrydelserne fra DB'en (som
er delt på tværs af processer) i stedet for at stole på at have været til
stede i det rigtige sekund.

## Grund 2 — nedkølingen behandlede «tabt arbejde» som ÉN ting

Nøglen var konstanten `"visible-run-interrupted"` med 900 sekunder. To
forskellige kørsler der dør tre minutter fra hinanden gav derfor ÉN
genoptagelse — og den anden blev droppet uden spor.

Målt i hans egne tal, i nedkølingens eget 15-minutters vindue:

| tabte kørsler i vinduet | vinduer |
|---|---|
| 1 | 191 |
| 2 | 31 |
| 3 | 10 |
| 4 | 6 |
| 5 | 4 |
| 6 | 2 |
| 17 | 1 |

54 af 245 vinduer (22%) havde mere end én. Lagt sammen: 111 af 356 tabte
kørsler kunne aldrig være blevet genoptaget. Nøglen står nu på kørslens id.
En nedkøling skal afvise DET SAMME tabte arbejde to gange — ikke tabt arbejde
i almindelighed.

## Grund 3 — genoptagelsen sagde ikke hvilken kørsel

Prompten var «Resume from interrupted visible run: {summary}». Uden id kan
den vækkede umuligt vide hvad der skal genoptages.

## Og loftet

Det ene vindue med 17 er grunden til at nøglen pr. kørsel ikke kan stå alene:
en masse-død ville ellers planlægge 17 vækninger på én gang. Loftet er derfor
5 pr. vindue — men det er IKKE tavst. At droppe uden spor er præcis den fejl
det hele handler om.
"""
from __future__ import annotations

import pytest

from core.services import living_executive as lex
from core.services import visible_runs_outcomes as _vro

_RIGTIG_VISIBLE_RUN_FINDES = _vro.visible_run_findes
_RIGTIG_RUN_ER_TERMINAL = _vro.run_er_terminal


@pytest.fixture(autouse=True)
def _ren_tilstand(monkeypatch):
    """Tilstanden i hukommelsen, så prøven aldrig rører hans rigtige."""
    bod: dict = {}

    def _load(key, default):
        return bod.get(key, default) if isinstance(bod.get(key), dict) else dict(default)

    def _save(key, value):
        bod[key] = value

    monkeypatch.setattr(lex, "load_json", _load)
    monkeypatch.setattr(lex, "save_json", _save)
    return bod


@pytest.fixture
def vaekninger(monkeypatch):
    """Fanger de planlagte vækninger i stedet for at vække ham."""
    kaldt: list[dict] = []

    def _falsk(*, kilde, sag, tekst, session_id, task_id):
        kaldt.append({
            "kilde": kilde,
            "sag": sag,
            "prompt": tekst,
            "session_id": session_id,
            "task_id": task_id,
        })
        return {"status": "queued", "kilde_id": f"w{len(kaldt)}"}

    import core.services.wake_gateway as wg
    monkeypatch.setattr(wg, "anmod_om_vaekning", _falsk)
    return kaldt


@pytest.fixture(autouse=True)
def _koersel_ikke_terminal(monkeypatch):
    """Denne fil har ingen base. Standarden er «findes og ikke terminal», saa
    de oevrige proever maaler nedkoelingen — ikke en tilfaeldig raekke i hans
    rigtige `visible_runs`. Den enkelte proev overskriver selv naar den vil."""
    monkeypatch.setattr(
        "core.services.visible_runs_outcomes.visible_run_findes",
        lambda rid: bool(str(rid or "").strip()),
    )
    monkeypatch.setattr(
        "core.services.visible_runs_outcomes.run_er_terminal", lambda rid: False)


def _afbrudt(run_id: str, *, event_id: int = 1) -> dict:
    return {
        "id": event_id,
        "kind": "runtime.visible_run_interrupted",
        # Resuméet maa IKKE naevne run_id: foerste udgave skrev «doede i
        # visible-ccc», og saa bestod prompt-testen paa sin egen fixture i
        # stedet for paa koden. Den var tom og saa groen ud.
        "payload": {"run_id": run_id, "summary": "gik i staa", "error": ""},
    }


# ───────────────────────────────────────────── nedkoelingen skelner koersler

def test_TO_forskellige_koersler_giver_TO_genoptagelser(vaekninger):
    """Bjørn: «Tag dem». Før gav to crash tre minutter fra hinanden ÉN."""
    lex.process_event(_afbrudt("visible-aaa", event_id=1))
    lex.process_event(_afbrudt("visible-bbb", event_id=2))
    assert len(vaekninger) == 2, vaekninger


def test_SAMME_koersel_to_gange_giver_kun_ÉN(vaekninger):
    """Nedkølingen skal stadig virke — den skal bare virke på det rigtige."""
    lex.process_event(_afbrudt("visible-aaa", event_id=1))
    lex.process_event(_afbrudt("visible-aaa", event_id=2))
    assert len(vaekninger) == 1, vaekninger


def test_uden_run_id_booker_IKKE_genoptagelse(vaekninger):
    """Guard (side-01a48ee1a4): uden run_id kan hændelsen ikke resolves til en
    reel visible_runs-række og må aldrig booke en vækning."""
    u = {"id": 1, "kind": "runtime.visible_run_interrupted",
         "payload": {"summary": "ukendt"}}
    assert lex.process_event(u) is None
    assert lex.process_event(dict(u, id=2)) is None
    assert vaekninger == []


def test_genoptagelsen_naevner_HVILKEN_koersel(vaekninger):
    """Uden id kan den vækkede ikke vide hvad der skal genoptages."""
    lex.process_event(_afbrudt("visible-ccc"))
    assert "visible-ccc" in str(vaekninger[0].get("prompt") or "")


def test_durabel_journal_ejer_genoptagelsen_uden_ekstra_vaekning(monkeypatch, vaekninger):
    monkeypatch.setattr("core.services.in_flight_runs.get_record", lambda rid: {
        "run_id": rid, "status": "recovering",
    })
    assert lex.process_event(_afbrudt("visible-journal")) is None
    assert vaekninger == []


def test_afsluttet_koersel_booker_IKKE_genoptagelse(monkeypatch, vaekninger):
    """Journalen kan ikke svare paa «er den faerdig» — `mark_completed` fjerner
    posten, saa `get_record` svarer `None` for baade en doed OG en faerdig
    koersel. Maalt 13/10-2026: to `interrupted`-koersler stod i `visible_runs`
    men manglede i journalen, og bookeren planlagde genoptagelse af forbi
    arbejde. Et afsluttet run maa ikke vaekkes igen."""
    monkeypatch.setattr(
        "core.services.visible_runs_outcomes.run_er_terminal", lambda rid: True)
    monkeypatch.setattr("core.services.in_flight_runs.get_record", lambda rid: None)
    assert lex.process_event(_afbrudt("visible-faerdig")) is None
    assert vaekninger == []


def test_doed_koersel_uden_journal_booker_STADIG(monkeypatch, vaekninger):
    """Negativ kontrol: en aegte zombie (ingen raekke, ikke terminal) SKAL
    genoptages. Ellers byttede fixet én defekt ud med en anden."""
    monkeypatch.setattr(
        "core.services.visible_runs_outcomes.run_er_terminal", lambda rid: False)
    monkeypatch.setattr("core.services.in_flight_runs.get_record", lambda rid: None)
    lex.process_event(_afbrudt("visible-zombie"))
    assert len(vaekninger) == 1, vaekninger


def test_ukendt_status_falder_tilbage_til_journalen(monkeypatch, vaekninger):
    """`run_er_terminal` kan svare `None` («kunne ikke afgoeres»). Saa maa
    journal-ejerskabet stadig gaelde — vi booker ikke i blinde."""
    monkeypatch.setattr(
        "core.services.visible_runs_outcomes.run_er_terminal", lambda rid: None)
    monkeypatch.setattr("core.services.in_flight_runs.get_record", lambda rid: {
        "run_id": rid, "status": "recovering",
    })
    assert lex.process_event(_afbrudt("visible-ukendt")) is None
    assert vaekninger == []


# ────────────────────────────────────────────────────────── indhentningen

def test_lytteren_indhenter_det_der_skete_FOER_den_abonnerede(monkeypatch, vaekninger):
    """Den ægte årsag: genopretteren stempler kl. :33, lytteren abonnerer
    kl. :34. Eventet udgives til en tom liste."""
    monkeypatch.setattr(lex, "_afbrudte_fra_db",
                        lambda **kw: [_afbrudt("visible-foer", event_id=7)])
    ud = lex.indhent_forsoemte_afbrydelser()
    assert len(vaekninger) == 1, vaekninger
    assert ud["genoptaget"] == 1


def test_indhentningen_genoptager_ALDRIG_den_samme_to_gange(monkeypatch, vaekninger):
    """Ellers ville hver genstart genoptage hele historikken forfra."""
    monkeypatch.setattr(lex, "_afbrudte_fra_db",
                        lambda **kw: [_afbrudt("visible-foer", event_id=7)])
    lex.indhent_forsoemte_afbrydelser()
    lex.indhent_forsoemte_afbrydelser()
    assert len(vaekninger) == 1, vaekninger


def test_indhentningen_tager_dem_ALLE_ikke_kun_den_foerste(monkeypatch, vaekninger):
    monkeypatch.setattr(lex, "_afbrudte_fra_db", lambda **kw: [
        _afbrudt("visible-a", event_id=1), _afbrudt("visible-b", event_id=2),
        _afbrudt("visible-c", event_id=3),
    ])
    lex.indhent_forsoemte_afbrydelser()
    assert len(vaekninger) == 3, vaekninger


# ───────────────────────────────────────────────────────────────── loftet

def test_et_massedoedsfald_har_et_loft(monkeypatch, vaekninger):
    """Ét vindue i hans historik havde 17. Sytten vækninger er ikke en
    redning, det er et stormløb."""
    monkeypatch.setattr(lex, "_afbrudte_fra_db", lambda **kw: [
        _afbrudt(f"visible-{i}", event_id=i) for i in range(17)
    ])
    lex.indhent_forsoemte_afbrydelser()
    assert len(vaekninger) == lex._MAKS_GENOPTAG_PR_VINDUE, len(vaekninger)


def test_loftet_er_IKKE_tavst(monkeypatch, vaekninger, _ren_tilstand):
    """At droppe uden spor er præcis den fejl det hele handler om."""
    monkeypatch.setattr(lex, "_afbrudte_fra_db", lambda **kw: [
        _afbrudt(f"visible-{i}", event_id=i) for i in range(17)
    ])
    lex.indhent_forsoemte_afbrydelser()
    spor = (_ren_tilstand.get("living_executive") or {}).get("traces") or []
    ramt = [t for t in spor if t.get("status") == "capped"]
    assert ramt, [t.get("status") for t in spor]


# ─────────────────────────────────────────────────────── og KALDER den nogen?

def test_lytter_start_kalder_indhentningen(monkeypatch):
    """Mutationen der overlevede: fjern kaldet fra `start_listener`, og alle
    ni andre tests blev grønne.

    De måler funktionen ved selv at kalde den — og en test der selv leverer
    inputtet kan aldrig se at INGEN leverer det. Det er husets hyppigste fejl,
    og her ville den have genindført præcis den fejl vi retter: mekanismen
    findes, kalderen mangler.
    """
    kaldt: list[int] = []
    monkeypatch.setattr(lex, "indhent_forsoemte_afbrydelser",
                        lambda **kw: kaldt.append(1) or {"set": 0, "genoptaget": 0})
    monkeypatch.setattr(lex, "_LISTENER_THREAD", None)
    try:
        lex.start_listener()
        assert kaldt, "start_listener indhenter ikke det der skete foer den lyttede"
    finally:
        lex.stop_listener()


# ───────────────────────────────────── selve forespoergslen, mod en RIGTIG base

@pytest.fixture
def base(monkeypatch):
    """En rigtig sqlite. De ovenstående tests udskifter `_afbrudte_fra_db`, så
    forespørgslen selv står utestet — og det er netop det led der kan give et
    stille nul (kind stavet forkert, tidsvinduet vendt om, halen skjult af et
    blankt limit)."""
    import sqlite3
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("CREATE TABLE events (id INTEGER PRIMARY KEY, kind TEXT, "
                 "payload_json TEXT, created_at TEXT)")

    class _Uden:
        def __enter__(self): return conn
        def __exit__(self, *a): return False

    import core.runtime.db as db
    monkeypatch.setattr(db, "connect", lambda: _Uden())
    return conn


def _laeg(conn, eid, kind, run_id, minutter_siden):
    import json
    conn.execute(
        "INSERT INTO events (id, kind, payload_json, created_at) "
        "VALUES (?,?,?, datetime('now', ?))",
        (eid, kind, json.dumps({"run_id": run_id}), f"-{minutter_siden} minutes"),
    )


def test_forespoergslen_tager_kun_afbrydelser(base):
    """Ét bogstav galt i arten giver nul rækker og ingen fejl."""
    _laeg(base, 1, "runtime.visible_run_interrupted", "visible-a", 2)
    _laeg(base, 2, "runtime.visible_run_completed", "visible-b", 2)
    ud = lex._afbrudte_fra_db()
    assert [e["payload"]["run_id"] for e in ud] == ["visible-a"]


def test_forespoergslen_lader_det_gamle_ligge(base):
    """Målt på hans base inden deploy: ét event i et 24-timers vindue, en
    autonom kørsel fra i GÅR. Det er ikke afbrudt arbejde, det er historie."""
    _laeg(base, 1, "runtime.visible_run_interrupted", "visible-ny", 5)
    _laeg(base, 2, "runtime.visible_run_interrupted", "visible-gammel", 300)
    ud = lex._afbrudte_fra_db()
    assert [e["payload"]["run_id"] for e in ud] == ["visible-ny"]


def test_forespoergslen_giver_AELDST_foerst(base):
    """Så loftet rammer de nyeste sidst, og sporet står i dødsrækkefølge."""
    _laeg(base, 1, "runtime.visible_run_interrupted", "visible-foerst", 9)
    _laeg(base, 2, "runtime.visible_run_interrupted", "visible-sidst", 1)
    ud = lex._afbrudte_fra_db()
    assert [e["payload"]["run_id"] for e in ud] == ["visible-foerst", "visible-sidst"]


# ───────────────────────── opstarts-fejning var ikke nok (målt 15/9-2026)

def test_lytteren_fejer_LOEBENDE_ikke_kun_ved_opstart(monkeypatch):
    """Den ægte hændelse: jeg genstartede jarvis-api, som udgav
    «api-nedlukning» for Bjørns kørsel — og lytteren bor i jarvis-runtime, som
    IKKE blev genstartet. Eventet lå i DB'en, ingen så det, og hans besked blev
    aldrig genoptaget.

    Event-bussens abonnenter er process-lokale; DB'en er den delte sandhed. En
    lytter der kun kigger ved sin egen opstart er blind for alt hvad den ANDEN
    proces udgiver imens.
    """
    import queue as _q
    import time as _t

    fejet: list[int] = []
    monkeypatch.setattr(lex, "indhent_forsoemte_afbrydelser",
                        lambda **kw: fejet.append(1) or {"set": 0, "genoptaget": 0})
    monkeypatch.setattr(lex, "_FEJE_INTERVAL_S", 0.0)

    kø: _q.Queue = _q.Queue()
    lex._LISTENER_STOP.clear()

    def _stop_snart():
        _t.sleep(0.25)
        lex._LISTENER_STOP.set()
        kø.put(None)

    import threading
    threading.Thread(target=_stop_snart, daemon=True).start()
    try:
        lex._listener_loop(kø)
    finally:
        lex._LISTENER_STOP.set()

    assert fejet, "lytteren fejede ikke mens den koerte"


def test_fejningen_har_et_interval_saa_den_ikke_hamrer_DBen():
    """Løkken tikker hvert sekund. Uden et interval ville den forespørge
    DB'en 86.400 gange i døgnet for noget der sker et par gange om ugen."""
    assert lex._FEJE_INTERVAL_S >= 30.0


def test_fejningen_holder_sin_takt_over_TID(monkeypatch):
    """Mutationen der overlevede: fjern `sidst_fejet = ...` inde i grenen.

    Så fejer den ved HVER tik efter første gang — samme skade som intet
    interval, ad en anden vej. En test på konstanten kan ikke se det, fordi
    konstanten er uændret. Takten skal måles over tid.
    """
    import queue as _q
    import threading
    from types import SimpleNamespace

    ur = {"t": 0.0}
    monkeypatch.setattr(lex, "time", SimpleNamespace(monotonic=lambda: ur["t"]))
    monkeypatch.setattr(lex, "_FEJE_INTERVAL_S", 5.0)

    fejet: list[float] = []
    monkeypatch.setattr(lex, "indhent_forsoemte_afbrydelser",
                        lambda **kw: fejet.append(ur["t"]) or {"set": 0, "genoptaget": 0})

    kø: _q.Queue = _q.Queue()
    for _ in range(20):
        kø.put({"kind": "noget.ligegyldigt", "payload": {}})

    lex._LISTENER_STOP.clear()
    rigtig_get = kø.get

    def _get_og_tik(*a, **kw):
        ur["t"] += 1.0          # ét sekund pr. tik
        v = rigtig_get(*a, **kw)
        if kø.empty():
            lex._LISTENER_STOP.set()
        return v

    monkeypatch.setattr(kø, "get", _get_og_tik)
    try:
        lex._listener_loop(kø)
    finally:
        lex._LISTENER_STOP.set()

    # 20 sekunder, interval 5 → et par gange. Uden nulstilling: ~16.
    assert 2 <= len(fejet) <= 5, f"{len(fejet)} fejninger paa 20 tik: {fejet}"


# ────────────────── er brugeren gaaet videre? (målt 15/9-2026)

@pytest.fixture
def koersels_base(monkeypatch):
    """En rigtig sqlite med visible_runs."""
    import sqlite3
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("CREATE TABLE visible_runs (run_id TEXT, status TEXT, "
                 "started_at TEXT, finished_at TEXT)")
    conn.execute("CREATE TABLE tool_router_decisions (run_id TEXT, session_id TEXT)")

    class _Uden:
        def __enter__(self): return conn
        def __exit__(self, *a): return False

    import core.runtime.db as db
    monkeypatch.setattr(db, "connect", lambda: _Uden())
    return conn


def _run(conn, rid, status, start, slut=None, session="s1"):
    conn.execute("INSERT INTO visible_runs VALUES (?,?,?,?)", (rid, status, start, slut))
    conn.execute("INSERT INTO tool_router_decisions VALUES (?,?)", (rid, session))


def test_en_senere_faerdig_koersel_betyder_gaaet_videre(koersels_base):
    """Det ægte forløb: afbrudt 10:41:31, ny kørsel 10:42:03 blev færdig, og
    Bjørn havde sit svar. En genoptagelse dér er ren støj."""
    _run(koersels_base, "visible-doed", "interrupted", "2026-09-15T08:41:27", "2026-09-15T08:41:31")
    _run(koersels_base, "visible-ny", "completed", "2026-09-15T08:42:03", "2026-09-15T08:42:38")
    assert lex._allerede_besvaret("visible-doed") is True


def test_ingen_senere_koersel_betyder_IKKE_besvaret(koersels_base):
    """Den almindelige sag: noget døde om natten og ingen har været der siden.
    Den SKAL genoptages — «Et run må aldrig dø»."""
    _run(koersels_base, "visible-doed", "interrupted", "2026-09-15T08:41:27", "2026-09-15T08:41:31")
    assert lex._allerede_besvaret("visible-doed") is False


def test_en_senere_koersel_der_ogsaa_DOEDE_taeller_ikke(koersels_base):
    """To crash i træk er ikke et svar. Ellers ville den anden død dække over
    den første."""
    _run(koersels_base, "visible-doed", "interrupted", "2026-09-15T08:41:27", "2026-09-15T08:41:31")
    _run(koersels_base, "visible-ogsaa-doed", "cancelled", "2026-09-15T08:42:03", "2026-09-15T08:57:00")
    assert lex._allerede_besvaret("visible-doed") is False


def test_en_TIDLIGERE_faerdig_koersel_taeller_ikke(koersels_base):
    """Svaret skal komme EFTER døden for at være et svar på den."""
    _run(koersels_base, "visible-foer", "completed", "2026-09-15T08:30:00", "2026-09-15T08:30:20")
    _run(koersels_base, "visible-doed", "interrupted", "2026-09-15T08:41:27", "2026-09-15T08:41:31")
    assert lex._allerede_besvaret("visible-doed") is False


def test_ukendt_run_genoptages(koersels_base):
    """Fejlretningen: tvivlen falder ud til fordel for at prøve."""
    assert lex._allerede_besvaret("visible-findes-ikke") is False
    assert lex._allerede_besvaret("") is False


def test_basen_utilgaengelig_giver_GENOPTAG(monkeypatch):
    """«Et run må aldrig dø». Kan vi ikke måle, skal vi prøve — ikke tie."""
    import core.runtime.db as db
    def _knald():
        raise RuntimeError("ingen base")
    monkeypatch.setattr(db, "connect", _knald)
    assert lex._allerede_besvaret("visible-hvadsomhelst") is False


def test_indhentningen_springer_de_besvarede_over(monkeypatch, vaekninger):
    monkeypatch.setattr(lex, "_afbrudte_fra_db", lambda **kw: [
        _afbrudt("visible-gammel", event_id=1), _afbrudt("visible-frisk", event_id=2),
    ])
    monkeypatch.setattr(lex, "_allerede_besvaret", lambda rid: rid == "visible-gammel")
    ud = lex.indhent_forsoemte_afbrydelser()
    assert ud["sprunget"] == 1
    assert len(vaekninger) == 1, vaekninger
    assert "visible-frisk" in str(vaekninger[0].get("prompt") or "")


# ────────── booking-guard mod falske run-id'er (side-01a48ee1a4) ──────────

def test_booking_afviser_falske_run_ids_mod_rigtig_visible_runs(
    tmp_path, monkeypatch, vaekninger, caplog,
):
    """Booking-test mod rigtig SQLite visible_runs: kun et run_id der resolves
    til en reel række må booke vækning. Falske id'er («r1»/«zombie-1») afvises."""
    import contextlib
    import sqlite3

    sti = str(tmp_path / "runs.db")
    con = sqlite3.connect(sti)
    con.execute(
        "CREATE TABLE visible_runs ("
        "run_id TEXT PRIMARY KEY, status TEXT, started_at TEXT, finished_at TEXT)"
    )
    con.execute(
        "INSERT INTO visible_runs VALUES (?,?,?,?)",
        ("visible-aegte-1", "running", "2026-12-16T17:50:00+00:00", ""),
    )
    con.commit()
    con.close()

    @contextlib.contextmanager
    def _c():
        c = sqlite3.connect(sti)
        c.row_factory = sqlite3.Row
        try:
            yield c
            c.commit()
        finally:
            c.close()

    monkeypatch.setattr(_vro, "connect", _c)
    monkeypatch.setattr(_vro, "visible_run_findes", _RIGTIG_VISIBLE_RUN_FINDES)
    monkeypatch.setattr(_vro, "run_er_terminal", _RIGTIG_RUN_ER_TERMINAL)
    monkeypatch.setattr("core.services.in_flight_runs.get_record", lambda rid: None)

    with caplog.at_level("WARNING", logger=lex.logger.name):
        assert lex.process_event(_afbrudt("r1", event_id=101)) is None
        assert lex.process_event(_afbrudt("zombie-1", event_id=102)) is None

    assert vaekninger == [], f"falske run-id'er maa ikke booke vaekning: {vaekninger}"
    advarsler = [r.getMessage() for r in caplog.records if r.levelname == "WARNING"]
    assert any("r1" in m and "visible_runs" in m for m in advarsler), advarsler
    assert any("zombie-1" in m and "visible_runs" in m for m in advarsler), advarsler

    # Positiv kontrol: en reel visible_runs-raekke booker fortsat vaekning.
    spor = lex.process_event(_afbrudt("visible-aegte-1", event_id=103))
    assert spor is not None and spor["status"] == "executed"
    assert len(vaekninger) == 1
    assert "visible-aegte-1" in str(vaekninger[0].get("prompt") or "")


def test_booking_afviser_ved_db_fejl_og_direkte_action_kald(monkeypatch, vaekninger):
    """Fail-closed: kan visible_runs ikke læses (None), eller kaldes
    _action_schedule_self_wakeup direkte med falsk run_id, bookes intet."""
    monkeypatch.setattr(_vro, "visible_run_findes", lambda rid: None)
    assert lex.process_event(_afbrudt("r1", event_id=201)) is None
    assert vaekninger == []

    monkeypatch.setattr(_vro, "visible_run_findes", lambda rid: False)
    ud = lex._action_schedule_self_wakeup({
        "impulse_id": "imp-1",
        "source_kind": lex._GENOPTAG_ART,
        "payload": {
            "delay_seconds": 30,
            "prompt": "Resume interrupted visible run r1: api-nedlukning",
            "reason": f"living-executive:{lex._GENOPTAG_NOEGLE}",
            "run_id": "r1",
        },
    })
    assert ud["status"] == "skipped"
    assert vaekninger == []
