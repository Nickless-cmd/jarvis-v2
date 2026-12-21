"""Én forladt opgave genoptages præcis én gang — og kun af API-processen.

Opgave 4. To dispatchere, eller en dispatcher i begge processer, ville enten
starte den samme opgave to gange eller lade den ligge. Testene her holder de
tre ting fast: præcis én start, ingen dispatch i runtime-processen, og at et
krav gives tilbage når starten fejler.
"""
from __future__ import annotations

import pytest

from core.services import in_flight_runs as ifr
from core.services import visible_run_recovery_dispatcher as D


@pytest.fixture(autouse=True)
def _isolerede_poster(monkeypatch):
    poster: dict[str, dict] = {}
    monkeypatch.setattr(ifr, "_load", lambda: {k: dict(v) for k, v in poster.items()})
    monkeypatch.setattr(ifr, "_save", lambda v: (poster.clear(),
                                                 poster.update({k: dict(x) for k, x in v.items()})))
    monkeypatch.setattr(ifr, "owner_still_alive", lambda owner: False)
    monkeypatch.delenv("JARVIS_ENABLE_RUNTIME_SERVICES", raising=False)
    return poster


@pytest.fixture
def spawn(monkeypatch):
    kald: list[dict] = []

    def _start(**kw):
        kald.append(kw)
        return f"visible-{len(kald)}"

    monkeypatch.setattr(
        "core.services.visible_runs_sections.detached_run.start_user_run_detached", _start)
    return kald


def _forladt_opgave(run_id: str = "task-1", *, besked: str = "ret cheap lane") -> None:
    ifr.mark_started(run_id=run_id, session_id="chat-1", user_message=besked)
    ifr.settle_recovering(run_id, reason="shutdown", summary="shutdown")


def test_en_forladt_opgave_genoptages_praecis_EN_gang(spawn):
    _forladt_opgave()
    assert D.recover_due_once()["started"] == 1
    assert D.recover_due_once()["started"] == 0
    assert len(spawn) == 1
    assert spawn[0]["session_id"] == "chat-1"
    assert spawn[0]["message"] == "ret cheap lane"
    assert spawn[0]["recovery_task_id"] == "task-1"
    assert spawn[0]["recovery_generation"] == 1


def test_halv_relay_post_uden_anmodning_maa_ikke_starte_betalt_run(spawn):
    """Den ydre stream har et andet id end modellens run og bærer ingen tekst."""
    ifr.stempl_genoptagelse(
        run_id="relay-1", session_id="chat-1", task_id="old-task",
        recovery_attempt=2, recovery_generation=2,
    )
    ifr.settle_recovering("relay-1", reason="shutdown")

    assert D.recover_due_once()["started"] == 0
    assert spawn == []
    post = ifr.get_record("relay-1")
    assert post["status"] == "failed_terminal"
    assert post["notice_pending"] is False


def test_genoptagelse_bevarer_composer_og_afsenderflade(spawn, monkeypatch):
    monkeypatch.setattr("core.services.session_permission.hent_permission", lambda sid: "trust")
    ifr.mark_started(
        run_id="task-context", session_id="chat-1", user_message="ret koden",
        approval_mode="trust", thinking_mode="deep", tool_scope="code",
        surface="desk", force_user_id="owner-1", local_tool_exec=True,
    )
    ifr.settle_recovering("task-context", reason="shutdown")
    assert D.recover_due_once()["started"] == 1
    assert {k: spawn[0][k] for k in (
        "approval_mode", "thinking_mode", "tool_scope", "surface",
        "force_user_id", "local_tool_exec",
    )} == {
        "approval_mode": "trust", "thinking_mode": "deep", "tool_scope": "code",
        "surface": "desk", "force_user_id": "owner-1", "local_tool_exec": True,
    }


def test_to_dispatchere_kan_ikke_tage_den_samme_opgave(spawn):
    """Kravet er atomisk: den anden finder ingenting, ikke den samme opgave."""
    _forladt_opgave()
    foerste = D.recover_due_once(owner="100:1")
    anden = D.recover_due_once(owner="200:2")
    assert foerste["started"] == 1 and anden["started"] == 0
    assert len(spawn) == 1


def test_runtime_processen_dispatcher_ikke(monkeypatch):
    monkeypatch.setenv("JARVIS_ENABLE_RUNTIME_SERVICES", "1")
    assert D.start_recovery_dispatcher() is False


def test_api_processen_starter_EN_dispatcher(monkeypatch):
    monkeypatch.setattr(D, "_loop", lambda: None)
    try:
        assert D.start_recovery_dispatcher() is True
        assert D.start_recovery_dispatcher() is True   # idempotent
    finally:
        D.stop_recovery_dispatcher()


def test_en_mislykket_start_giver_kravet_tilbage(monkeypatch):
    _forladt_opgave()

    def _boom(**kw):
        raise RuntimeError("ingen plads til flere kørsler")

    monkeypatch.setattr(
        "core.services.visible_runs_sections.detached_run.start_user_run_detached", _boom)
    svar = D.recover_due_once()
    assert svar["started"] == 0 and svar["released"] == 1
    post = ifr._load()["task-1"]
    assert post["status"] == "recovering", "opgaven skal kunne tages igen"
    assert post["next_attempt_at"], "og først efter en pause"


def test_en_opgave_uden_session_startes_ikke(spawn):
    """En fortsættelse uden samtale ville lande et tilfældigt sted."""
    ifr.mark_started(run_id="task-2", session_id="", user_message="noget")
    ifr.settle_recovering("task-2", reason="shutdown")
    svar = D.recover_due_once()
    assert svar["started"] == 0 and svar["released"] == 1 and not spawn


def test_intet_forfaldent_giver_ingen_stoej(spawn):
    assert D.recover_due_once() == {"started": 0, "released": 0, "claimed": ""}
    assert not spawn


def test_sidste_runde_beder_om_en_AFSLUTNING_ikke_mere_arbejde(spawn):
    """Er forsøgene brugt op, må den sidste runde ikke gå med at grave videre."""
    ifr.mark_started(run_id="task-9", session_id="chat-1", user_message="den store opgave")
    ifr.settle_recovering("task-9", reason="provider-round-timeout",
                          summary="den store opgave", recovery_limit=1,
                          final_synthesis_pending=True)
    assert D.recover_due_once()["started"] == 1
    besked = spawn[0]["message"]
    assert "sidste runde" in besked and "Start ikke nyt arbejde" in besked
    assert "den store opgave" in besked, "opgaven skal stadig stå i beskeden"


# ───────── en FAERDIG fortsaettelse maa ikke tages igen (Bjørn 17/9-2026)
#
# Maalt i produktionen: den samme opgave blev genoptaget TRE gange — 21:48:12,
# 21:50:13, 21:52:14 — og hver gang svarede Jarvis faerdigt paa det samme
# spoergsmaal. Afstanden var praecis lejemaalets 120 sekunder, og dét var hele
# forklaringen: `recovery_task_id` blev kun LOGGET af den detachede koersel.
# Kravet stod som «running» i journalen, ingen lukkede det, lejemaalet udloeb,
# og opgaven var forfalden igen. Tre betalte ture paa ét spoergsmaal.

def test_et_udloebet_lejemaal_tager_opgaven_igen(spawn):
    """Mekanismen bag fejlen — den skal blive ved at virke, for det er den der
    redder en opgave hvis processen doer midt i fortsaettelsen."""
    from datetime import datetime, timedelta, UTC
    _forladt_opgave()
    assert D.recover_due_once()["started"] == 1
    senere = datetime.now(UTC) + timedelta(seconds=D.LEASE_SECONDS + 5)
    assert ifr.claim_due_recovery(owner="ny", now=senere) is not None


def test_en_FAERDIG_fortsaettelse_tages_IKKE_igen(spawn):
    """Og her er fejlen: naar fortsaettelsen blev faerdig, skal opgaven vaere
    lukket — ogsaa efter at lejemaalet er udloebet."""
    from datetime import datetime, timedelta, UTC
    _forladt_opgave()
    assert D.recover_due_once()["started"] == 1
    ifr.mark_completed("task-1")            # det den detachede koersel nu goer
    senere = datetime.now(UTC) + timedelta(seconds=D.LEASE_SECONDS + 5)
    assert ifr.claim_due_recovery(owner="ny", now=senere) is None
    assert len(spawn) == 1, "opgaven blev fortsat en gang for meget"


def test_den_detachede_koersel_lukker_opgaven_naar_turen_ER_terminal():
    """Kilde-vagt paa koblingen. `recovery_task_id` blev baaret hele vejen ind
    og saa kun skrevet i loggen — derfor kunne journalen ikke se at opgaven var
    loest, og lejemaalet blev den eneste ting der styrede."""
    import inspect
    from core.services.visible_runs_sections import detached_run
    kilde = inspect.getsource(detached_run)
    assert "_afregn_genoptaget_run(" in kilde
    # Den synkrone journal er sandhed; DB-outcome skrives i en baggrundstraad.
    assert "settle_terminal(" in kilde
    assert "get_record(inner_run_id)" in kilde


# ── Én kørsel ad gangen i en samtale (Bjørn 20/9-2026) ──────────────────────
def test_en_forts_starter_IKKE_naar_samtalen_har_et_levende_run(spawn, monkeypatch):
    """«I en session med en bruger må han aldrig køre flere sideløbende runs.»

    Single-flight bor i `start_or_attach_user_run`; dispatcheren gik uden om
    den. Målt 20/9-2026: 456 afbrudte kørsler i køen, 189 af dem i ÉN samtale,
    og fire fortsættelser spawnet på to sekunder efter en genstart.
    """
    from core.services import run_event_log as rel
    monkeypatch.setattr(rel, "active_run_for_session",
                        lambda sid: "visible-koerer-allerede" if sid == "chat-1" else None)
    _forladt_opgave()
    r = D.recover_due_once()
    assert r["started"] == 0 and r["released"] == 1
    assert r["error"] == "session-optaget"
    assert spawn == []                      # der blev IKKE startet noget


def test_kravet_er_ikke_tabt_men_tages_naar_samtalen_er_fri(spawn, monkeypatch):
    """Køen er durabel: en udskudt fortsættelse skal komme igen."""
    from core.services import run_event_log as rel
    optaget = {"ja": True}
    monkeypatch.setattr(rel, "active_run_for_session",
                        lambda sid: "visible-x" if optaget["ja"] else None)
    monkeypatch.setattr(D, "BACKOFF_SECONDS", 0)
    _forladt_opgave()
    assert D.recover_due_once()["started"] == 0
    optaget["ja"] = False                   # turen er slut
    assert D.recover_due_once()["started"] == 1
    assert spawn[0]["session_id"] == "chat-1"


def test_en_anden_samtale_blokerer_ikke(spawn, monkeypatch):
    """Reglen er pr. samtale — ikke en global kø."""
    from core.services import run_event_log as rel
    monkeypatch.setattr(rel, "active_run_for_session",
                        lambda sid: "visible-y" if sid == "en-anden" else None)
    _forladt_opgave()
    assert D.recover_due_once()["started"] == 1


def test_en_ulaeselig_runlog_blokerer_ikke_genoptagelsen(spawn, monkeypatch):
    """Self-safe: kan vi ikke se efter, må arbejdet ikke gå i stå."""
    from core.services import run_event_log as rel

    def _braekker(_sid):
        raise RuntimeError("loggen er væk")
    monkeypatch.setattr(rel, "active_run_for_session", _braekker)
    _forladt_opgave()
    assert D.recover_due_once()["started"] == 1


# ── En udskydelse er ikke et forsoeg (24/9-2026) ────────────────────────────
def test_tre_udskydelser_braender_ikke_hele_genoptagelses_budgettet(spawn, monkeypatch):
    """En samtale der er optaget i 90 sekunder maa ikke koste opgaven ALT.

    Maalt 24/9-2026 paa CT105: 12 poster stod som `recovering` med
    ``recovery_attempt=3``, ``recovery_limit=3`` og
    ``exit_reason="samtalen har et levende run"`` — alle tolv. Ikke EN af dem
    var nogensinde blevet startet. `claim_due_recovery` taeller et forsoeg naar
    kravet TAGES, og dispatcheren tager et krav for overhovedet at kunne se
    hvilken session opgaven hoerer til. Tre udskydelser a 30 sekunder var nok:
    bagefter sprang `claim_due_recovery` posten over for evigt
    (``exhausted = attempt >= limit``), og arbejdet laa der uden at nogen
    hentede det.

    Budgettet er til FORSOEG paa at fortsaette, ikke til opslag.
    """
    from core.services import run_event_log as rel
    optaget = {"ja": True}
    monkeypatch.setattr(rel, "active_run_for_session",
                        lambda sid: "visible-x" if optaget["ja"] else None)
    monkeypatch.setattr(D, "BACKOFF_SECONDS", 0)
    _forladt_opgave()

    for _ in range(5):                      # laengere end `recovery_limit`
        assert D.recover_due_once()["error"] == "session-optaget"

    optaget["ja"] = False
    assert D.recover_due_once()["started"] == 1, (
        "budgettet blev braendt paa udskydelser — opgaven hentes aldrig"
    )


def test_en_udskydelse_spiser_ikke_den_sidste_slutrunde(spawn, monkeypatch):
    """`final_synthesis_pending` maa ikke forsvinde paa et krav der ikke startede.

    Kravet saetter ``recovery_mode="final_synthesis"`` og rydder flaget i SAMME
    mutation. Gives kravet tilbage uden at noget blev startet, er retten til en
    afsluttende sammenfatning vaek — og saa svarer han aldrig paa det han
    naaede.
    """
    from core.services import run_event_log as rel
    optaget = {"ja": True}
    monkeypatch.setattr(rel, "active_run_for_session",
                        lambda sid: "visible-x" if optaget["ja"] else None)
    monkeypatch.setattr(D, "BACKOFF_SECONDS", 0)
    ifr.mark_started(run_id="task-fs", session_id="chat-1", user_message="ret cheap lane")
    ifr.settle_recovering("task-fs", reason="tom", summary="tom",
                          final_synthesis_pending=True)

    assert D.recover_due_once()["error"] == "session-optaget"
    assert ifr.get_record("task-fs").get("final_synthesis_pending") is True

    optaget["ja"] = False
    assert D.recover_due_once()["started"] == 1
    assert spawn[0]["message"].startswith("Din sidste runde")


def test_en_start_der_FEJLER_taeller_stadig_som_et_forsoeg(monkeypatch):
    """Rullede vi ogsaa den tilbage, ville en permanent brudt start proeve evigt.

    Skellet er hele pointen: et opslag er ikke et forsoeg, men et forsoeg der
    gik galt er et forsoeg.
    """
    def _braekker(**kw):
        raise RuntimeError("provider nede")
    monkeypatch.setattr(
        "core.services.visible_runs_sections.detached_run.start_user_run_detached",
        _braekker)
    monkeypatch.setattr(D, "BACKOFF_SECONDS", 0)
    _forladt_opgave()

    for _ in range(3):
        assert D.recover_due_once()["started"] == 0
    # Budgettet er brugt — fjerde gang findes posten ikke laengere som forfalden.
    assert D.recover_due_once() == {"started": 0, "released": 0, "claimed": ""}
    assert int(ifr.get_record("task-1")["recovery_attempt"]) == 3


def test_udskydelserne_venter_laengere_og_laengere_men_ikke_uendeligt():
    """En optaget samtale maa ikke blive til et bank paa doeren hvert 30. sekund."""
    assert D._udskydelses_backoff(0) == D.BACKOFF_SECONDS
    assert D._udskydelses_backoff(1) == 2 * D.BACKOFF_SECONDS
    assert D._udskydelses_backoff(3) == 8 * D.BACKOFF_SECONDS      # 240s, under loftet
    assert D._udskydelses_backoff(50) == D.MAX_UDSKYDELSE_SECONDS


def test_udskydelser_nulstilles_naar_et_nyt_segment_doer(spawn, monkeypatch):
    """Ventetiden arves ikke: en ny afregning starter en ny serie."""
    from core.services import run_event_log as rel
    monkeypatch.setattr(rel, "active_run_for_session", lambda sid: "visible-x")
    monkeypatch.setattr(D, "BACKOFF_SECONDS", 0)
    _forladt_opgave()
    for _ in range(3):
        D.recover_due_once()
    assert int(ifr.get_record("task-1")["recovery_deferrals"]) == 3

    ifr.settle_recovering("task-1", reason="shutdown igen", summary="shutdown igen")
    assert int(ifr.get_record("task-1")["recovery_deferrals"]) == 0


def test_en_opgave_der_er_for_gammel_genoptages_ikke_men_afregnes(spawn, monkeypatch):
    """Et spoergsmaal fra i forgaars fortsaettes ikke — det afsluttes synligt.

    Aldersgraensen fandtes kun i `interrupted_for_session`; claim-stien havde
    ingen. Det gjorde ikke noget saa laenge udskydelser braendte budgettet paa
    halvandet minut, for saa stoppede opgaven af sig selv. Naar den fejl er
    rettet, er aldersgraensen det eneste der er tilbage — og uden den ville
    rettelsen goere det VAERRE: en fortsaettelse af et 71 timer gammelt
    spoergsmaal midt i en samtale der for laengst er gaaet videre.

    Maalt 24/9-2026 paa CT105: de aeldste fire af de tolv fastlaaste var
    62-71 timer gamle.
    """
    from datetime import UTC, datetime, timedelta
    _forladt_opgave()
    gammel = (datetime.now(UTC) - timedelta(
        hours=ifr.GENOPTAGELSES_VINDUE_TIMER + 1)).isoformat()
    poster = ifr._load()
    n = ifr._record_key(poster, "task-1")
    poster[n]["settled_at"] = gammel
    poster[n]["interrupted_at"] = gammel
    ifr._save(poster)

    assert D.recover_due_once()["started"] == 0
    assert spawn == []
    efter = ifr.get_record("task-1")
    # Den maa ikke bare springes over: saa ville den ligge som `recovering`
    # for evigt og LIGNE noget der stadig kunne hentes.
    assert efter["status"] == "failed_terminal"
    assert efter["exit_reason"] == "genoptagelses-vinduet udloeb"
    assert efter["notice_pending"] is True


def test_en_opgivet_opgave_forsvinder_ikke_tavst_fra_klienten(spawn, monkeypatch):
    """Loeb en opgave toer, skal han FAA det at vide — praecis en gang.

    `recovery_snapshot` saa kun paa `recovering`/`running`. En opgave der blev
    opgivet forsvandt derfor bare fra klienten: indikatoren slukkede, og der
    stod ingenting om at spoergsmaalet var droppet. Det er samme fejlklasse som
    den vi retter her — arbejde der stille holder op med at findes.
    """
    from datetime import UTC, datetime, timedelta
    _forladt_opgave()
    gammel = (datetime.now(UTC) - timedelta(
        hours=ifr.GENOPTAGELSES_VINDUE_TIMER + 1)).isoformat()
    poster = ifr._load()
    n = ifr._record_key(poster, "task-1")
    poster[n]["settled_at"] = gammel
    poster[n]["interrupted_at"] = gammel
    ifr._save(poster)
    D.recover_due_once()

    snap = ifr.recovery_snapshot("chat-1")
    assert snap is not None, "den opgivne opgave blev aldrig fortalt"
    assert snap["state"] == "failed_terminal"
    assert snap["notice"]

    # ... og kun EN gang. Ellers ville den staa som «afbrudt» i et doegn og
    # ligne noget der stadig skete.
    assert ifr.recovery_snapshot("chat-1") is None


# ── Varslets tekst skal vaere sand (24/9-2026) ──────────────────────────────
def test_et_opgivet_run_faar_ikke_at_vide_at_checkpointet_kan_genoptages():
    """Standardteksten lover «Checkpointet er bevaret» — det passer ikke her.

    Begge de nye grunde faldt tilbage paa `recovery_notice`s standardtekst, og
    den siger at automatisk recovery er opbrugt MEN at checkpointet er bevaret.
    For et run hvis genoptagelses-vindue er udloebet — eller som er opgivet
    efter aftale — er der ikke noget at vente paa. Saa skal beskeden sige hvad
    han kan goere i stedet: skrive den igen.
    """
    from core.services.visible_terminal_policy import recovery_notice

    udloebet = recovery_notice("genoptagelses-vinduet udloeb", continuing=False)
    assert "Skriv den igen" in udloebet["message"]
    assert "bevaret" not in udloebet["message"]
    assert udloebet["continuing"] is False

    opgivet = recovery_notice("opgivet efter aftale — budgettet var braendt", continuing=False)
    assert "opgivet efter aftale" in opgivet["message"].lower()
    assert "Skriv den igen" in opgivet["message"]
    assert opgivet["continuing"] is False

    # De levende grunde skal stadig love fortsaettelse — ellers har jeg
    # slukket varslet for alt det der FAKTISK fortsaetter.
    lever = recovery_notice("pending-tool-intent", continuing=True)
    assert "fortsaetter automatisk" in lever["message"]
    assert lever["continuing"] is True


# ── Samtalen der gik videre (3/10-2026) ─────────────────────────────────────
#
# Maalt 3/10-2026: `visible-6d1c15e7` doede 13:24:48 uden at svare. Den blev
# genoptaget 13:43:31 — nitten minutter senere — og en fortsaettelse faar HELE
# samtale-historikken med. Saa den svarede paa Bjoerns NYESTE besked, som en
# levende koersel havde besvaret 26 sekunder foer. Ét spoergsmaal, to svar.
#
# Vaernet fandtes ikke: `recover_due_once` spurgte kun «koerer der noget LIGE
# NU». Det spoergsmaal er sandt i et kort vindue og falsk igen bagefter — det
# ser ikke at samtalen er gaaet videre imens posten ventede.
#
# Reglen: har brugeren skrevet noget NYT i denne samtale efter posten doede, er
# opgaven forladt. Ikke et tab: skrev han noget, findes der et nyere run der
# baerer hans spoergsmaal, og det bliver genoptaget for sig selv hvis det ogsaa
# doer. Vi dropper kun det gamle.

def _falsk_chat(rows: list[tuple[str, str, str]]):
    """En RIGTIG SQLite-forbindelse med en `chat_messages`-tabel.

    Vi tester SQL'en og ikke et mock. Fejlen her var et spoergsmaal der aldrig
    blev stillet, og et mock ville svare paa hvad vi nu engang skrev ned.
    `datetime()`-sammenligningen er hele pointen: den laeser baade `+00:00` og
    `Z`, og giver NULL paa skrald.
    """
    import sqlite3
    from contextlib import contextmanager

    @contextmanager
    def _connect():
        conn = sqlite3.connect(":memory:")
        conn.execute(
            "CREATE TABLE chat_messages (session_id TEXT, role TEXT, created_at TEXT)")
        conn.executemany("INSERT INTO chat_messages VALUES (?, ?, ?)", rows)
        yield conn
        conn.close()

    return _connect


def _doede_for(run_id: str, *, minutter: int) -> None:
    """Flyt postens doedstidspunkt tilbage i tiden."""
    from datetime import UTC, datetime, timedelta
    poster = ifr._load()
    n = ifr._record_key(poster, run_id)
    t = (datetime.now(UTC) - timedelta(minutes=minutter)).isoformat()
    poster[n]["settled_at"] = t
    poster[n]["interrupted_at"] = t
    poster[n]["first_interrupted_at"] = t
    ifr._save(poster)


def _besked_for(minutter_siden: int, *, rolle: str = "user",
                session: str = "chat-1") -> tuple[str, str, str]:
    from datetime import UTC, datetime, timedelta
    t = (datetime.now(UTC) - timedelta(minutes=minutter_siden)).isoformat()
    return (session, rolle, t)


def test_en_forladt_opgave_droppes_naar_brugeren_skrev_noget_nyere(spawn, monkeypatch):
    """Det praecise tilfaelde: posten ventede, og imens gik samtalen videre."""
    monkeypatch.setattr(
        "core.runtime.db.connect",
        _falsk_chat([_besked_for(10)]),
    )
    _forladt_opgave()
    _doede_for("task-1", minutter=20)       # doede for 20 min siden
    # ... og han skrev for 10 min siden: samtalen er gaaet videre

    svar = D.recover_due_once()
    assert svar["started"] == 0 and svar["error"] == "samtalen-gik-videre"
    assert spawn == [], "der blev startet en fortsaettelse han ikke ventede paa"


def test_ny_besked_mellem_to_afbrydelser_opgiver_den_gamle_opgave(spawn, monkeypatch):
    """En senere retry maa ikke flytte graensen for om brugeren gik videre."""
    monkeypatch.setattr("core.runtime.db.connect", _falsk_chat([
        _besked_for(10, rolle="user"),
    ]))
    _forladt_opgave()
    _doede_for("task-1", minutter=5)
    poster = ifr._load()
    poster["task-1"]["first_interrupted_at"] = _besked_for(20)[2]
    ifr._save(poster)

    svar = D.recover_due_once()
    assert svar["error"] == "samtalen-gik-videre"
    assert spawn == []


def test_foerste_afbrydelse_bevares_naar_samme_opgave_dor_igen():
    _forladt_opgave()
    foerste = ifr.get_record("task-1")["first_interrupted_at"]
    ifr.settle_recovering("task-1", reason="shutdown")
    assert ifr.get_record("task-1")["first_interrupted_at"] == foerste


def test_en_forladt_opgave_uden_nye_beskeder_genoptages_stadig(spawn, monkeypatch):
    """Modproeven — og den vigtigste. Vaernet maa ikke draebe al genoptagelse.

    Skrev han INTET efter den doede, venter han stadig. Saa skal opgaven
    fortsaettes, uanset hvor laenge den har ligget.
    """
    monkeypatch.setattr(
        "core.runtime.db.connect",
        _falsk_chat([_besked_for(30)]),      # hans besked kom FOER den doede
    )
    _forladt_opgave()
    _doede_for("task-1", minutter=20)

    assert D.recover_due_once()["started"] == 1
    assert spawn[0]["session_id"] == "chat-1"


def test_en_forladt_opgave_lukkes_og_bliver_ikke_liggende(spawn, monkeypatch):
    """Den maa ikke bare springes over: saa laa den som `recovering` for evigt
    og LIGNEDE noget der stadig kunne hentes — og naeste tick tog den igen."""
    monkeypatch.setattr("core.runtime.db.connect", _falsk_chat([_besked_for(10)]))
    _forladt_opgave()
    _doede_for("task-1", minutter=20)
    D.recover_due_once()

    post = ifr.get_record("task-1")
    assert post["status"] == "cancelled"
    assert post["exit_reason"] == "samtalen gik videre efter afbrydelsen"
    assert post["notice_pending"] is False, "en foraeldet opgave skal ikke varsle"
    # ... og den kan ikke tages en gang til.
    assert D.recover_due_once() == {"started": 0, "released": 0, "claimed": ""}
    assert spawn == []


def test_en_proaktiv_besked_er_ikke_ham_der_gik_videre(spawn, monkeypatch):
    """Graensen gaar paa ROLLE. En heartbeat-ping i samtalen er ikke et svar.

    Talte vi ogsaa assistent-beskeder, ville enhver proaktiv besked droppe en
    opgave han stadig ventede paa.
    """
    monkeypatch.setattr(
        "core.runtime.db.connect",
        _falsk_chat([_besked_for(5, rolle="assistant")]),
    )
    _forladt_opgave()
    _doede_for("task-1", minutter=20)

    assert D.recover_due_once()["started"] == 1
    assert spawn[0]["session_id"] == "chat-1"


def test_en_anden_samtales_beskeder_taeller_ikke(spawn, monkeypatch):
    """Reglen er pr. SAMTALE — praecis den fejl `_allerede_besvaret` har.

    `living_executive` spoerger `visible_runs` uden sessions-filter, saa en
    afsluttet koersel i ENHVER samtale kan droppe genoptagelsen her.
    """
    monkeypatch.setattr(
        "core.runtime.db.connect",
        _falsk_chat([_besked_for(5, session="chat-en-helt-anden")]),
    )
    _forladt_opgave()
    _doede_for("task-1", minutter=20)

    assert D.recover_due_once()["started"] == 1


def test_en_ulaeselig_chat_tabel_blokerer_ikke_genoptagelsen(spawn, monkeypatch):
    """Self-safe: kan vi ikke se efter, maa arbejdet ikke gaa i staa.

    Samme afvejning som `active_run_for_session`: et run maa aldrig doe tavst,
    saa tvivlen falder ud til fordel for at proeve.
    """
    def _braekker():
        raise RuntimeError("databasen er vaek")
    monkeypatch.setattr("core.runtime.db.connect", _braekker)
    _forladt_opgave()
    _doede_for("task-1", minutter=20)

    assert D.recover_due_once()["started"] == 1


def test_et_ulaeseligt_tidsstempel_dropper_ikke_opgaven(spawn, monkeypatch):
    """`datetime()` giver NULL paa skrald — og saa skal vi genoptage.

    Uden det ville en raa streng-sammenligning se skrald som «senere end» alt
    og droppe en opgave i utide.
    """
    monkeypatch.setattr(
        "core.runtime.db.connect",
        _falsk_chat([("chat-1", "user", "ikke-et-tidspunkt")]),
    )
    _forladt_opgave()
    _doede_for("task-1", minutter=20)

    assert D.recover_due_once()["started"] == 1


# ── Lease-traaden gennem den AEGTE genoptagelses-vej (14/10-2026) ───────────
#
# Maalt-behov: i drift udloeb et lejemaal midt i et koerende run
# (`visible-a8323914`, 20:17:38 → opgaven taget igen 20:25:09), og spoergsmaalet
# «fornyede traaden overhovedet?» kunne ikke afgoeres bagud: sporet fandtes ikke,
# og posten var ryddet.
#
# Jeg skrev FOERST at fornyelsen rammer en post hvis `status != "running"` og
# derfor fejler. Det var maalt i en repro hvor jeg SELV konstruerede
# journaltilstanden — og den tilstand er ikke den oprettelsesvejen producerer.
# Kilden siger det modsatte: `claim_due_recovery` saetter `recovery_owner` paa
# ORIGINALEN, og `mark_started` skriver `recovery_owner: ""` paa GENOPTAGELSEN.
# `_record_key` rammer originalen, som HAR ejerskabet — saa fornyelsen burde
# lykkes. Praemissen blev trukket tilbage, og her maales den i stedet gennem
# den vej der faktisk koerer:
#
#     recover_due_once() → claim_due_recovery() → start_user_run_detached()
#     → mark_started() → lease-traaden


def _gennem_den_aege_vej(monkeypatch, *, opgave: str = "task-1"):
    """Kør en forladt opgave gennem den ægte genoptagelses-vej.

    Kun model-laget patches — `run_event_log`s IO og `start_visible_run`s
    stream. Dispatcheren, `claim_due_recovery`, `stempl_genoptagelse`,
    `mark_started`, `renew_recovery_lease` og lease-traaden er ALLE de ægte.

    Turen holdes i live af et event, saa lease-traaden ikke dør af sig selv
    mens vi maaler — praecis som et rigtigt run der arbejder i minutter.
    Returnerer `(frigiv, oprettede)`; kalderen SKAL saette `frigiv`.
    """
    import asyncio
    import threading
    import time

    from core.services import run_event_log as rel
    import core.services.visible_runs as vr
    import core.services.visible_runs_sse_v2 as v2

    frigiv = threading.Event()
    oprettede: list[str] = []

    monkeypatch.setattr(rel, "create", lambda rid, sid: oprettede.append(rid))
    monkeypatch.setattr(rel, "set_surface", lambda rid, s: None)
    monkeypatch.setattr(rel, "append", lambda rid, f: None)
    monkeypatch.setattr(rel, "mark_done", lambda rid: None)
    monkeypatch.setattr(rel, "prune", lambda: None)
    monkeypatch.setattr(rel, "active_run_for_session", lambda sid: None)

    def _start(**kw):
        # Den ægte skrivevej er `start_visible_run` → `mark_visible_run_started`
        # → `mark_started`. Vi kalder den ÆGTE `mark_started` med de samme
        # parametre — ikke en efterligning — og holder saa turen i live.
        ifr.mark_started(
            run_id=oprettede[-1],
            session_id=str(kw.get("session_id") or ""),
            user_message=str(kw.get("message") or ""),
            kind="visible",
        )

        async def _gen():
            while not frigiv.is_set():
                await asyncio.sleep(0.02)
            return
            yield  # pragma: no cover

        return _gen()

    monkeypatch.setattr(vr, "start_visible_run", _start)
    monkeypatch.setattr(v2, "translate_to_v2", lambda it, **kw: it)

    _forladt_opgave(opgave)
    svar = D.recover_due_once()
    assert svar["started"] == 1, "den forladte opgave skulle genoptages"
    # Traaden foedes et oejeblik EFTER posterne skrives: `stempl_genoptagelse`
    # og `mark_started` skriver synkront inde i `start_user_run_detached`, mens
    # traaden startes i `_in_thread` bagefter. Maalt 14/10-2026 — uden
    # ventetiden her maalte testen sin EGEN race og meldte «traaden blev aldrig
    # foedt» om en traad der var der ~30 ms senere.
    for _ in range(250):
        if "jarvis-recovery-lease" in [t.name for t in threading.enumerate()]:
            break
        time.sleep(0.02)
    return frigiv, oprettede


def _stop_lease_traaden(frigiv) -> None:
    import threading

    frigiv.set()
    for t in threading.enumerate():
        if t.name == "jarvis-recovery-lease":
            t.join(timeout=2.0)


def test_lease_traaden_bliver_foedt_og_fornyer_gennem_den_aege_vej(monkeypatch):
    """(a) bliver traaden foedt, og (b) lykkes dens fornyelse?

    Det er praecis de to spoergsmaal sporet i loggen skal kunne svare paa, og
    her maales de uden at vente 30 sekunder: traaden skal LEVE, og fornyelsen
    kaldes mod den tilstand vejen FAKTISK gav — ikke en jeg selv byggede.
    """
    import threading

    frigiv, _ = _gennem_den_aege_vej(monkeypatch)
    try:
        # (a) BLEV TRAADEN FOEDT? — ventetiden ligger i `_gennem_den_aege_vej`.
        navne = [t.name for t in threading.enumerate()]
        assert "jarvis-recovery-lease" in navne, (
            "lease-traaden blev aldrig foedt — udfald (c) i spooret, og det "
            "ville betyde at betingelsen i start_user_run_detached svigtede"
        )

        # (b) LYKKES FORNYELSEN MOD DEN TILSTAND VEJEN GAV?
        generation = int(ifr.get_record("task-1")["recovery_generation"])
        assert ifr.renew_recovery_lease(
            "task-1", generation, owner=ifr.current_owner()
        ) is True, (
            "fornyelsen ramte ikke kravet — her er fejlen, og den er denne "
            "gang maalt gennem den aegte oprettelsesvej"
        )
    finally:
        _stop_lease_traaden(frigiv)


def test_originalen_beholder_ejerskabet_gennem_hele_oprettelsen(monkeypatch):
    """Hvem har kravet EFTER den ægte vej har skrevet begge poster?

    Kilden siger: `claim_due_recovery` saetter `recovery_owner` paa ORIGINALEN,
    og `mark_started` skriver `recovery_owner: ""` paa GENOPTAGELSEN. Det er
    den modsatte fordeling af hvad jeg foerst skrev — og hele grunden til at
    fornyelsen kan lykkes. Maalt her, ikke laest.
    """
    import time

    frigiv, oprettede = _gennem_den_aege_vej(monkeypatch)
    try:
        for _ in range(200):
            if len(ifr._load()) >= 2:
                break
            time.sleep(0.02)

        original = ifr.get_record("task-1")
        genoptagelse = ifr.get_record(oprettede[-1])

        assert original["status"] == "running"
        assert original["recovery_owner"] == ifr.current_owner(), (
            "originalen skal baere kravet — det er den lease-traaden fornyer"
        )
        assert original["recovery_generation"] == 1

        assert genoptagelse["task_id"] == "task-1", (
            "genoptagelsen skal arve OPGAVENS id, ikke faa sit eget"
        )
        assert genoptagelse["recovery_owner"] == "", (
            "genoptagelsens post skrives med tom owner — kravet bor paa originalen"
        )
    finally:
        _stop_lease_traaden(frigiv)


def test_fornyelsen_fejler_naar_originalens_status_er_skiftet(monkeypatch):
    """MODPROEVEN: hvis originalen ikke laengere er `running`, fejler den.

    Uden den ville testen ovenfor kun bevise at funktionen kan svare ja. Her
    flyttes den ene af `renew_recovery_lease`s fire betingelser — `status` — og
    fornyelsen skal svare nej. Det er den gren der skal fyre advarslen med
    tallet i loggen.
    """
    import time

    frigiv, _ = _gennem_den_aege_vej(monkeypatch)
    try:
        for _ in range(200):
            if len(ifr._load()) >= 2:
                break
            time.sleep(0.02)

        generation = int(ifr.get_record("task-1")["recovery_generation"])
        poster = ifr._load()
        noegle = ifr._record_key(poster, "task-1")
        poster[noegle]["status"] = "interrupted"
        ifr._save(poster)

        assert ifr.renew_recovery_lease(
            "task-1", generation, owner=ifr.current_owner()
        ) is False, (
            "fornyelsen skal fejle naar posten ikke laengere er `running` — "
            "ellers er det ikke status der styrer den"
        )
    finally:
        _stop_lease_traaden(frigiv)


@pytest.mark.parametrize("samtalens_niveau", ["trust", "ask"])
def test_en_agent_vaekning_arver_samtalens_niveau_ikke_et_haardkodet_ask(
        isolated_runtime, spawn, monkeypatch, samtalens_niveau):
    """`stage_wake` must keep `approval_mode=""` so legitimate wakes inherit
    the recorded home's permission level (never hardcoded `ask`). Same-run
    technical recovery preserves its recorded approval mode; unbound wakes park and
    never start via the legacy direct recovery dispatcher."""
    from core.services import agent_wake_intentions as aw

    monkeypatch.setattr("core.services.session_permission.hent_permission",
                        lambda sid: samtalens_niveau)
    aw.stage_wake(task_id="agentwake-wait-1", session_id="chat-1",
                  owner_user_id="owner-1", message="[SYSTEM — agentvækning]")
    assert ifr._load()["agentwake-wait-1"]["approval_mode"] == ""

    # Unbound wake parks via legacy dispatcher (registration/park only, started == 0).
    parked = D.recover_due_once()
    assert parked["started"] == 0 and parked.get("parked") == 1
    assert ifr._load()["agentwake-wait-1"]["status"] == "parked"
    assert spawn == []

    # True same-run technical recovery preserves the approval level recorded at start.
    ifr.mark_started(run_id="task-inherit", session_id="chat-1",
                     user_message="ret koden", approval_mode=samtalens_niveau)
    ifr.settle_recovering("task-inherit", reason="shutdown")
    assert D.recover_due_once()["started"] == 1
    assert spawn[0]["approval_mode"] == samtalens_niveau


def test_en_agent_vaekning_meldes_som_selvstaendig_tur_almindelig_genoptagelse_ikke(
        isolated_runtime, spawn, monkeypatch):
    """Unbound wake rows must park without starving legitimate same-run
    technical recoveries (`origin == ''`), while canonical bound wakes register
    in `inbox_items` with `origin == 'agent-wake'` (separate turn)."""
    from core.services import agent_wake_intentions as aw

    monkeypatch.setattr("core.services.session_permission.hent_permission", lambda sid: "ask")
    aw.stage_wake(task_id="agentwake-wait-2", session_id="chat-1",
                  owner_user_id="owner-1", message="[SYSTEM — agentvækning]")
    _forladt_opgave("task-bruger", besked="ret koden")
    ifr.mark_started(run_id="task-bruger-2", session_id="chat-2", user_message="ret mere")
    ifr.settle_recovering("task-bruger-2", reason="shutdown")

    while D.recover_due_once()["started"]:
        pass
    af_opgave = {k["recovery_task_id"]: k.get("origin", "") for k in spawn}
    assert af_opgave == {"task-bruger": "", "task-bruger-2": ""}
    assert ifr._load()["agentwake-wait-2"]["status"] == "parked"
