"""H1–H7: post-run-kæden kan ikke tabe arbejde ved crash, og kan ikke dobbeltkøre.

HVORFOR DENNE FIL FINDES (7/12-2026): ``test_post_run_stage_tilstand.py`` var
grøn, men ramte aldrig den brudte gren. Den testede DB-helperne isoleret, mens
fejlen sad i *rækkefølgen* i ``_persist_visible_run_outcome``: den returnerede
på et afvist claim FØR den læste stage-tilstanden, så genoptagelsen præcis ikke
kunne nås i det scenarie den var bygget til. Grønne tests på en komponent er
ikke bevis for den sammensatte brug — det er den fejlform H8 findes for.

Testene her maaler de egenskaber der faktisk kan gå galt:

* H1 — fencing: en gammel ejer kan ikke skrive efter en overtagelse.
* H1 — lease: en udloebet lease kan overtages, en gyldig kan ikke.
* H2 — completion kommer fra workeren, ikke fra dispatch.
* H3 — en foraeldreloes stage bliver fundet og genoptaget.
* H5 — en stage der har brugt alle forsoeg er terminal, ikke uendelig.
* H6 — request_id bliver faktisk skrevet til costs.
* H7 — cloud og lokal GPU er to populationer og summeres ikke.
"""

from __future__ import annotations

import threading
import time
from datetime import UTC, datetime, timedelta

import pytest

from core.runtime import db_core
from core.runtime.db_visible import (
    STAGE_ATTEMPTS_MAX,
    abandon_post_run_stage,
    claim_post_run_stage,
    ensure_visible_tables,
    exhausted_post_run_stages,
    fenced_stages_done,
    mark_post_run_stage_fenced,
    release_post_run_stage,
    stale_post_run_stages,
)


@pytest.fixture
def db(tmp_path, monkeypatch):
    """Isoleret DB med én afsluttet kørsel. DB_PATH patches i db_core."""
    p = tmp_path / "t.db"
    monkeypatch.setattr(db_core, "DB_PATH", p)
    with db_core.connect() as c:
        ensure_visible_tables(c)
        # costs oprettes her fordi fixturen er isoleret: uden den kan H6's
        # request_id ikke maales, og testen ville fejle paa en manglende tabel
        # i stedet for paa det den skal bevise.
        c.execute(
            """
            CREATE TABLE IF NOT EXISTS costs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                lane TEXT NOT NULL,
                provider TEXT NOT NULL,
                model TEXT NOT NULL,
                input_tokens INTEGER NOT NULL DEFAULT 0,
                output_tokens INTEGER NOT NULL DEFAULT 0,
                cost_usd REAL NOT NULL DEFAULT 0,
                cache_hit_tokens INTEGER NOT NULL DEFAULT 0,
                cache_miss_tokens INTEGER NOT NULL DEFAULT 0,
                reasoning_tokens INTEGER NOT NULL DEFAULT 0,
                user_id TEXT NOT NULL DEFAULT '',
                run_id TEXT NOT NULL DEFAULT '',
                request_id TEXT NOT NULL DEFAULT '',
                attempt_id TEXT NOT NULL DEFAULT '',
                producer TEXT NOT NULL DEFAULT '',
                purpose TEXT NOT NULL DEFAULT '',
                provider_request_id TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            )
            """
        )
        c.execute(
            "INSERT INTO visible_runs "
            "(run_id, lane, provider, model, status, started_at, finished_at) "
            "VALUES ('r1','visible','p','m','completed',"
            "'2026-12-07T00:00:00Z','2026-12-07T00:01:00Z')"
        )
        c.commit()
    return p


def _udloeb_lease(run_id: str, stage: str) -> None:
    """Skub leasen bagud i tid — som om processen døde for længe siden."""
    gammel = (datetime.now(UTC) - timedelta(hours=1)).isoformat()
    with db_core.connect() as c:
        c.execute(
            "UPDATE visible_post_run_stages SET lease_expires_at = ? "
            "WHERE run_id = ? AND stage = ?",
            (gammel, run_id, stage),
        )
        c.commit()


# ── H1: lease ───────────────────────────────────────────────────────────────


def test_foerste_claim_vinder(db):
    assert claim_post_run_stage("r1", "private_layers", "proc-a") == 1


def test_anden_proces_kan_ikke_tage_en_gyldig_lease(db):
    assert claim_post_run_stage("r1", "private_layers", "proc-a") == 1
    assert claim_post_run_stage("r1", "private_layers", "proc-b") == 0


def test_samme_ejer_kan_ikke_tage_sin_egen_levende_lease(db):
    """GPT-review defekt 4: ``OR owner = ?`` gav re-entrancy, ikke fornyelse.

    Der findes ingen fornyelses-forbruger for post-run-stages, så grenen
    betød i praksis at en proces der kaldte kæden to gange i træk fik stagen
    igen mens dens egen worker stadig kørte — og arbejdet blev gjort dobbelt.
    Målt før rettelsen: tre kognitive kald for samme run.

    Uden denne test kunne grenen blive genindført som «fornyelse» uden at
    nogen opdagede at den ikke har en forbruger.
    """
    foerste = claim_post_run_stage("r1", "private_layers", "proc-a")
    assert foerste == 1
    assert claim_post_run_stage("r1", "private_layers", "proc-a") == 0, (
        "samme ejer må ikke kunne tage sin egen levende lease — det er "
        "re-entrancy, ikke fornyelse"
    )


def test_udloebet_lease_kan_overtages_med_nyt_token(db):
    foerste = claim_post_run_stage("r1", "private_layers", "proc-a")
    assert foerste == 1
    _udloeb_lease("r1", "private_layers")
    andet = claim_post_run_stage("r1", "private_layers", "proc-b")
    assert andet == 2, "overtagelse skal udstede et NYT token — ellers virker fencing ikke"


def test_gammel_ejer_kan_ikke_stemple_efter_overtagelse(db):
    """Det er dette der gør fencing nødvendigt: tid alene kan ikke skelne en
    langsom proces fra en død."""
    gammel_tok = claim_post_run_stage("r1", "private_layers", "proc-a")
    _udloeb_lease("r1", "private_layers")
    ny_tok = claim_post_run_stage("r1", "private_layers", "proc-b")
    assert ny_tok != gammel_tok

    assert mark_post_run_stage_fenced("r1", "private_layers", gammel_tok) is False
    assert fenced_stages_done("r1") == set()

    assert mark_post_run_stage_fenced("r1", "private_layers", ny_tok) is True
    assert fenced_stages_done("r1") == {"private_layers"}


def test_faerdig_stage_kan_ikke_tages_igen(db):
    tok = claim_post_run_stage("r1", "cognitive", "proc-a")
    mark_post_run_stage_fenced("r1", "cognitive", tok)
    assert claim_post_run_stage("r1", "cognitive", "proc-b") == 0


def test_release_frigiver_med_det_samme(db):
    tok = claim_post_run_stage("r1", "private_layers", "proc-a")
    assert claim_post_run_stage("r1", "private_layers", "proc-b") == 0
    assert release_post_run_stage("r1", "private_layers", tok) is True
    assert claim_post_run_stage("r1", "private_layers", "proc-b") == 2


def test_to_processer_i_samtid_kan_ikke_begge_vinde(db):
    """Den egenskab claimet findes for. En proces-dict kunne ikke give den."""
    resultater: list[int] = []
    laas = threading.Lock()

    def tag(navn: str) -> None:
        t = claim_post_run_stage("r1", "private_layers", navn)
        with laas:
            resultater.append(t)

    traade = [threading.Thread(target=tag, args=(f"proc-{i}",)) for i in range(6)]
    for t in traade:
        t.start()
    for t in traade:
        t.join()

    vundet = [t for t in resultater if t > 0]
    assert len(vundet) == 1, f"praecis én maa vinde, fik {vundet}"


# ── H3: forældreløse stages ─────────────────────────────────────────────────


def test_gyldig_lease_er_ikke_en_sweep_kandidat(db):
    claim_post_run_stage("r1", "private_layers", "proc-a")
    assert stale_post_run_stages() == []


def test_udloebet_lease_bliver_en_sweep_kandidat(db):
    claim_post_run_stage("r1", "private_layers", "proc-a")
    _udloeb_lease("r1", "private_layers")
    kandidater = stale_post_run_stages()
    assert len(kandidater) == 1
    assert kandidater[0]["run_id"] == "r1"
    assert kandidater[0]["stage"] == "private_layers"


def test_sweep_genoptager_private_layers(db, monkeypatch):
    """Sweepen skal FAKTISK gøre noget — ellers er H1 og H2 handlingsløse."""
    from core.services import visible_runs_outcomes as vro

    kaldt: list[str] = []

    def falsk_lag(**kwargs):
        kaldt.append(str(kwargs.get("run_id")))

    monkeypatch.setattr(vro, "write_private_terminal_layers", falsk_lag)
    claim_post_run_stage("r1", "private_layers", "proc-a")
    _udloeb_lease("r1", "private_layers")

    ud = vro.sweep_post_run_stages()
    assert ud["candidates"] == 1
    assert ud["resumed"] == 1
    assert kaldt == ["r1"]
    assert "private_layers" in fenced_stages_done("r1")


def test_run_der_doede_foer_dispatch_bliver_fundet_og_genoptaget(db, monkeypatch):
    """H8 — crash FØR dispatch: rækken findes, men ingen stage blev oprettet.

    MÅLT 7/12-2026: ``stale_post_run_stages`` kræver en række i
    ``visible_post_run_stages``. Et run der blev dræbt før
    ``_persist_visible_run_outcome`` nåede sit første claim har ingen — og
    sweep'en ledte derfor aldrig efter den. I drift havde syv af otte runs
    efter den nyeste udrulning seks stage-rækker; det ottende havde nul og lå
    død uden at nogen samlede den op.

    Deterministisk: rækken oprettes af testen selv og sweep'en kaldes direkte.
    Ingen timing, ingen tråde, ingen netværk — den kan ikke blive grøn ved et
    tilfælde.
    """
    from core.services import visible_runs_outcomes as vro

    kaldt: list[str] = []

    def falsk_lag(**kwargs):
        kaldt.append(str(kwargs.get("run_id")))

    monkeypatch.setattr(vro, "write_private_terminal_layers", falsk_lag)
    # Terminalt run uden session_id: kæden kan genoptages, men cognitive-stagen
    # kan ikke afgøre autonomi og abandonneres — det er den ærlige gren, og den
    # er testet separat. Her er pointen at runnet bliver FUNDET.
    gammel = (datetime.now(UTC) - timedelta(hours=2)).isoformat()
    with db_core.connect() as c:
        c.execute(
            "INSERT INTO visible_runs "
            "(run_id, lane, provider, model, status, started_at, finished_at, "
            " session_id) VALUES "
            "('doed-foer-dispatch','visible','p','m','interrupted',?,?,'')",
            (gammel, gammel),
        )
        c.commit()

    assert stale_post_run_stages() == [], (
        "ingen stage-raekke findes — praecis det Hul H8 handler om")

    ud = vro.sweep_post_run_stages()
    assert "doed-foer-dispatch" in kaldt, (
        "et run der doede foer sin foerste claim skal samles op, ikke ligge "
        f"doed for evigt (fik: {ud}, kaldt: {kaldt})")
    assert ud["resumed"] >= 1
    assert "private_layers" in fenced_stages_done("doed-foer-dispatch")


# ── H5: loft pr. stage ──────────────────────────────────────────────────────


def test_stage_der_har_brugt_alle_forsoeg_er_terminal(db):
    """Uden loft kan en sweep genoptage i det uendelige — det modsatte af dens
    formaal."""
    for _ in range(STAGE_ATTEMPTS_MAX):
        tok = claim_post_run_stage("r1", "private_layers", "proc-a")
        assert tok > 0
        _udloeb_lease("r1", "private_layers")

    assert claim_post_run_stage("r1", "private_layers", "proc-b") == 0
    assert stale_post_run_stages() == [], "en terminal stage maa ikke blive ved med at være kandidat"
    terminale = exhausted_post_run_stages()
    assert len(terminale) == 1
    assert terminale[0]["stage"] == "private_layers"


def test_abandon_goer_stagen_terminal_og_synlig(db):
    claim_post_run_stage("r1", "cognitive", "proc-a")
    assert abandon_post_run_stage("r1", "cognitive", "kan ikke genoptages") is True
    assert stale_post_run_stages() == []
    assert [r["stage"] for r in exhausted_post_run_stages()] == ["cognitive"]
    assert fenced_stages_done("r1") == set(), "opgivet er ikke faerdig"


# ── H2: completion kommer fra workeren ──────────────────────────────────────


def test_completion_kaldes_naar_workeren_er_faerdig(db):
    """Dispatch er ikke completion. Callbacket skal foerst kalde efter kroppen."""
    from core.services import visible_runs as vr

    raekkefoelge: list[str] = []
    faerdig = threading.Event()

    def falsk_arbejde(**_kwargs):
        """Samme returform som de rigtige producenter: en faerdig traad.

        Fixturen returnerede foer None, hvilket de rigtige aldrig goer — og
        efter at kontraktbrud blev klassificeret som fejl, maalte den derfor
        sin egen stub i stedet for kaeden.
        """
        raekkefoelge.append("arbejde")
        traad = threading.Thread(target=lambda: None, daemon=True)
        traad.start()
        traad.join()
        return traad

    def kvittering(udfald: str = "unknown") -> None:
        raekkefoelge.append(("completion", udfald))
        faerdig.set()

    # Alle FIRE traad-producenter isoleres. De skriver til DB, og
    # `create_experiential_memory_from_run` kalder desuden netvaerket, som
    # test-vagten blokerer. Testen maaler RAEKKEFOELGEN mellem arbejde og
    # completion — ikke om en LLM kan naas. Uden isolation meldte den
    # ok=False af en grund der intet har med dens paastand at goere.
    import core.services.personality_vector as pv
    import core.services.taste_profile as tp
    import core.services.relationship_texture as rt
    import core.services.experiential_memory as em

    patche = [
        (pv, "update_personality_vector_async"),
        (tp, "update_taste_async"),
        (rt, "update_relationship_async"),
        (em, "create_experiential_memory_async"),
    ]
    oprindelige = [(m, n, getattr(m, n)) for m, n in patche]
    for modul, navn in patche:
        setattr(modul, navn, falsk_arbejde)
    try:
        vr._update_cognitive_systems_async(
            run_id="run-h2-test",
            session_id="s1",
            model="m",
            user_message="hej",
            assistant_response="svar",
            outcome_status="completed",
            completion=kvittering,
        )
        assert faerdig.wait(timeout=5), "completion blev aldrig kaldt"
    finally:
        for modul, navn, oprindelig in oprindelige:
            setattr(modul, navn, oprindelig)
        vr._COGNITIVE_SEEN.pop("run-h2-test", None)

    assert raekkefoelge[0] == "arbejde"
    assert raekkefoelge[-1] == ("completion", "done"), (
        "en vellykket worker skal melde «done» — ellers frigives leasen "
        "for arbejde der faktisk blev gjort")


def test_fejlende_producent_goer_ok_false(db):
    """ok=True kraever EFFEKTEN — ikke at traaden blev startet.

    Fire producenter (personality, taste, relationship, experiential) starter
    deres egen traad og sluger deres fejl, saa de ikke vaelter turen. Foer
    blev cognitive-stagen stemplet faerdig i det ojeblik kaeden returnerede,
    hvilket kun beviste at ingen traadstart kastede. En producent kunne fejle
    sekunder senere og stagen stod som fuldfort — usynligt for sweep'en.

    Maalt 7/12-2026: `experiential_memory` fejlede i testmiljoeet (netvaerk
    blokeret), og det var FORST da fejlen blev baaret tilbage til workeren at
    nogen kunne se den. Testen beviser den baerevej.
    """
    from core.services import visible_runs as vr
    import core.services.personality_vector as pv
    import core.services.taste_profile as tp
    import core.services.relationship_texture as rt
    import core.services.experiential_memory as em

    modtaget: list[str] = []
    kaldt = threading.Event()

    def kvittering(udfald: str = "unknown") -> None:
        modtaget.append(udfald)
        kaldt.set()

    def no_op(**_kwargs):
        """Samme returform som de rigtige producenter: en faerdig traad.

        Returnerede foer None. Siden kontraktbrud (None fra en ``*_async``)
        blev klassificeret som en observeret fejl, ville stubben ellers selv
        producere den fejl testen proevede at isolere.
        """
        traad = threading.Thread(target=lambda: None, daemon=True)
        traad.start()
        traad.join()
        return traad

    def fejlende(**_kwargs):
        """En producent der fejler inde i sin EGEN traad — som de rigtige."""
        traad = threading.Thread(target=lambda: None, daemon=True)
        traad.start()
        traad.join()
        traad.fejl = RuntimeError("producenten fejlede i sin egen traad")
        return traad

    patche = [
        (pv, "update_personality_vector_async"),
        (tp, "update_taste_async"),
        (rt, "update_relationship_async"),
        (em, "create_experiential_memory_async"),
    ]
    oprindelige = [(m, n, getattr(m, n)) for m, n in patche]
    # Kun personality fejler; de tre andre er rene no-ops. Dermed beviser
    # testen at EN fejlende producent er nok — ikke at alt skal fejle.
    setattr(pv, "update_personality_vector_async", fejlende)
    for modul, navn in patche[1:]:
        setattr(modul, navn, no_op)
    try:
        vr._update_cognitive_systems_async(
            run_id="run-h2-producent-fejl",
            session_id="s1",
            model="m",
            user_message="hej",
            assistant_response="svar",
            outcome_status="completed",
            completion=kvittering,
        )
        assert kaldt.wait(timeout=10), "completion blev aldrig kaldt"
    finally:
        for modul, navn, oprindelig in oprindelige:
            setattr(modul, navn, oprindelig)
        vr._COGNITIVE_SEEN.pop("run-h2-producent-fejl", None)

    assert modtaget == ["failed"], (
        "en producent der fejler inde i sin egen traad skal give «failed» — "
        f"fik {modtaget}. «done» ville stemple en stage faerdig hvis arbejde "
        "aldrig landede")


def test_completion_kaldes_ogsaa_paa_den_tidlige_retur(db):
    """Anden gang samme run rammer `_COGNITIVE_SEEN`. Uden completion her
    holder den tidlige retur stagen laast, og en sweep genoptager arbejde der
    faktisk er gjort."""
    from core.services import visible_runs as vr

    kaldt = threading.Event()
    modtaget: list[str] = []

    def kvittering(udfald: str = "unknown") -> None:
        modtaget.append(udfald)
        kaldt.set()

    vr._COGNITIVE_SEEN["run-h2-dublet"] = None
    try:
        vr._update_cognitive_systems_async(
            run_id="run-h2-dublet",
            session_id="s1",
            model="m",
            user_message="hej",
            assistant_response="svar",
            outcome_status="completed",
            completion=kvittering,
        )
        assert kaldt.is_set(), "completion skal kaldes ogsaa naar kroppen springes over"
        # Rettet 7/12-2026 efter GPT-review: den tidlige retur betyder at en
        # ANDEN traad stadig koerer. `ok=False` faar kalderen til at FRIGIVE
        # sin lease — ikke stemple stagen faerdig midt i den anden traads arbejde.
        assert modtaget == ["unknown"], (
            "tidlig retur skal melde «unknown» — en ANDEN traad koerer stagen "
            f"lige nu, saa en frigivelse ville starte en tvilling. Fik {modtaget}")
    finally:
        vr._COGNITIVE_SEEN.pop("run-h2-dublet", None)


def test_fejlende_worker_melder_ok_false(db):
    """En worker der kaster skal melde ok=False — ikke stemple stagen faerdig.

    HVORFOR: `_worker` kaldte foer `completion()` uden udfald, saa en fejlende
    worker stemplede sit arbejde som FULDFOERT og sweep'en genoptog det aldrig.

    HVORFOR netop dette kald: `_run()` pakker hvert eneste producent-kald i
    `try/except: pass` (self-safe — en fejlende kognitiv opdatering maa ikke
    vaelte turen). Kun `_run_visible_cadence_updates` kaldes uden en saadan
    vagt, saa det er den ENESTE gren der kan kaste videre til `_worker`.
    Testen rammer derfor den smalle virkelige vej, ikke en konstrueret en.
    """
    from core.services import visible_runs as vr

    modtaget: list[str] = []
    kaldt = threading.Event()

    def kvittering(udfald: str = "unknown") -> None:
        modtaget.append(udfald)
        kaldt.set()

    def kaster(**_kwargs):
        raise RuntimeError("cadence-producenten fejlede")

    oprindelig = getattr(vr, "_run_visible_cadence_updates")
    setattr(vr, "_run_visible_cadence_updates", kaster)
    try:
        vr._update_cognitive_systems_async(
            run_id="run-h2-fejl",
            session_id="s1",
            model="m",
            user_message="hej",
            assistant_response="svar",
            outcome_status="completed",
            completion=kvittering,
        )
        assert kaldt.wait(timeout=5), "completion blev aldrig kaldt"
    finally:
        setattr(vr, "_run_visible_cadence_updates", oprindelig)
        vr._COGNITIVE_SEEN.pop("run-h2-fejl", None)

    assert modtaget == ["failed"], (
        f"en kastende worker skal melde «failed», fik {modtaget} — "
        "«done» ville stemple uafgjort arbejde som faerdigt")


def test_frigivet_stage_kan_tages_igen_med_det_samme(db):
    """Genoptagelsesgrenen: ok=False frigiver, saa naeste forsoeg vinder straks.

    Uden frigivelsen maatte et nyt forsoeg vente LEASE_SECONDS_DEFAULT (600 s)
    paa at leasen udloeb — og i mellemtiden stod stagen reelt uden ejer, mens
    den saa faerdig ud for enhver der kun laeste `done_at`.
    """
    tok = claim_post_run_stage("r1", "cognitive", "proc-a")
    assert tok > 0
    assert claim_post_run_stage("r1", "cognitive", "proc-b") == 0, "gyldig lease skal holde"

    assert release_post_run_stage("r1", "cognitive", tok) is True
    nyt = claim_post_run_stage("r1", "cognitive", "proc-b")
    assert nyt > tok, (
        "efter frigivelse skal et nyt forsoeg vinde med et HOEJERE token — "
        f"fik {nyt} mod {tok}")


# ── H6: request_id ──────────────────────────────────────────────────────────


def test_request_id_skrives_til_costs(db):
    from core.costing.ledger import record_cost

    record_cost(
        lane="visible", provider="deepseek", model="deepseek-v4-flash",
        input_tokens=10, output_tokens=5, cost_usd=0.01,
        run_id="r1", request_id="req-abc-123",
    )
    with db_core.connect() as c:
        row = c.execute(
            "SELECT request_id, run_id FROM costs ORDER BY id DESC LIMIT 1").fetchone()
    assert row["request_id"] == "req-abc-123"
    assert row["run_id"] == "r1"


def test_tom_request_id_er_ikke_en_dubletmarkering(db):
    from core.costing.ledger import record_cost

    record_cost(lane="visible", provider="p", model="m", cost_usd=0.01)
    with db_core.connect() as c:
        row = c.execute(
            "SELECT request_id FROM costs ORDER BY id DESC LIMIT 1").fetchone()
    assert row["request_id"] == ""


# ── H7: cloud og lokal er to populationer ───────────────────────────────────


def test_cloud_og_lokal_summeres_ikke():
    from core.costing.ledger import split_cloud_local

    ud = split_cloud_local([
        {"provider": "ollama", "model": "deepseek-v4.1-flash:cloud",
         "cost_usd": 22.11, "input_tokens": 183_660_000, "output_tokens": 6_210_000},
        {"provider": "ollama", "model": "qwen3:4b-instruct-2507-q4_K_M",
         "cost_usd": 0.03, "input_tokens": 1_280_000, "output_tokens": 100_000},
    ])
    assert ud["cloud"]["rows"] == 1
    assert ud["local"]["rows"] == 1
    assert ud["cloud"]["usd"] == pytest.approx(22.11)
    assert ud["local"]["usd"] == pytest.approx(0.03)
    # Summen af de to er praecis den fejl der blev maalt: +15,7 % «afvigelse»
    # der i virkeligheden var to forskellige populationer.
    # Det var praecis denne sammenblanding der blev maalt som +15,7 %
    # «afvigelse» mod provideren. Cloud alene er den rigtige maalestok.
    assert ud["cloud"]["rows"] + ud["local"]["rows"] == 2
    assert ud["cloud"]["input_tokens"] == pytest.approx(183_660_000)


def test_andre_providere_er_cloud_pr_definition():
    from core.costing.ledger import split_cloud_local

    ud = split_cloud_local([
        {"provider": "deepseek", "model": "deepseek-v4-pro",
         "cost_usd": 1.0, "input_tokens": 100, "output_tokens": 10},
    ])
    assert ud["cloud"]["rows"] == 1
    assert ud["local"]["rows"] == 0


def test_tom_provider_er_ukendt_ikke_lokal():
    from core.costing.ledger import split_cloud_local

    ud = split_cloud_local([{"provider": "", "model": "", "cost_usd": 0.0}])
    assert ud["unknown"]["rows"] == 1
    assert ud["local"]["rows"] == 0


# ── H3 + defekt 3: genoptagelse af cognitive kræver session-konteksten ──────


def test_cognitive_genoptages_naar_raekken_baerer_session_id(db):
    """Defekt 3 (7/12-2026): uden session-id paa raekken blev cognitive
    ABANDONNERET, saa genoptagelsen var handlingsloes for netop den stage der
    holder mest arbejde. Nu skal den dispatches — og autonomi afgoeres ud fra
    session-id'et, ikke gaettes.
    """
    from core.services import visible_runs as vr
    from core.services import visible_runs_outcomes as vro

    with db_core.connect() as c:
        c.execute(
            "INSERT INTO visible_runs (run_id, lane, provider, model, status, "
            "started_at, finished_at, session_id, user_message_preview, text_preview) "
            "VALUES ('r-session','visible','p','m','completed',"
            "'2026-12-07T00:00:00Z','2026-12-07T00:01:00Z','auto-dream-20261207',"
            "'bruger-besked','svar-tekst')"
        )
        c.commit()
    # Isolér testen til cognitive-grenen: private_layers maa ikke vaere den
    # stage der fejler, ellers maaler testen ikke det den paastaar.
    tok_pl = claim_post_run_stage("r-session", "private_layers", "test")
    assert mark_post_run_stage_fenced("r-session", "private_layers", tok_pl) is True

    modtaget: dict = {}

    def falsk_kognitiv(**kwargs):
        modtaget.update(kwargs)
        kwargs["completion"]("done")

    oprindelig = vr._update_cognitive_systems_async
    setattr(vr, "_update_cognitive_systems_async", falsk_kognitiv)
    try:
        ud = vro.resume_post_run_chain("r-session")
    finally:
        setattr(vr, "_update_cognitive_systems_async", oprindelig)

    assert ud["status"] == "ok", ud
    assert "cognitive:dispatched" in ud["stages"], ud
    assert "cognitive:abandoned" not in ud["stages"], ud
    assert modtaget.get("session_id") == "auto-dream-20261207"
    assert modtaget.get("user_message") == "", (
        "et autonomt run maa ikke faa brugerbeskeden med — det var fejlen fra 1/10-2026")
    assert "cognitive" in fenced_stages_done("r-session")


def test_cognitive_abandonneres_naar_raekken_mangler_session_id(db):
    """Raekker skrevet FOER 7/12-2026 baerer ikke session-id'et. Vi maa ikke
    gaette autonomi — stagen abandonneres og bliver synlig i stedet for at
    koere med tomme data."""
    from core.services import visible_runs_outcomes as vro

    tok_pl = claim_post_run_stage("r1", "private_layers", "test")
    assert mark_post_run_stage_fenced("r1", "private_layers", tok_pl) is True

    ud = vro.resume_post_run_chain("r1")

    assert ud["status"] == "ok", ud
    assert "cognitive:abandoned" in ud["stages"], ud
    assert [r["stage"] for r in exhausted_post_run_stages()] == ["cognitive"]


def test_timeout_melder_unknown_og_beholder_leasen(db, monkeypatch):
    """GPT-review 7/12-2026: «timeout må ikke blive dobbeltarbejde».

    HVORFOR den er svaer: et timeout er ikke en observeret fejl. Traaden
    KOERER stadig, og effekten kan lande om lidt. Blev leasen frigivet her,
    ville sweep'en starte et nyt forsoeg oven i det der allerede er i gang —
    to konkurrerende tvillinger paa samme arbejde. Foer denne rettelse blev
    timeout og observeret fejl behandlet ens, saa netop det skete.

    Testen maaler begge halvdele: workeren melder «unknown», og stagen bliver
    IKKE frigivet til et nyt forsoeg.
    """
    from core.services import visible_runs as vr
    import core.services.personality_vector as pv
    import core.services.taste_profile as tp
    import core.services.relationship_texture as rt
    import core.services.experiential_memory as em

    modtaget: list[str] = []
    kaldt = threading.Event()

    def kvittering(udfald: str = "unknown") -> None:
        modtaget.append(udfald)
        kaldt.set()

    def haengende(**_kwargs):
        """En producent hvis traad ALDRIG bliver faerdig inden for ventetiden."""
        traad = threading.Thread(target=lambda: time.sleep(30), daemon=True)
        traad.start()
        return traad

    def no_op(**_kwargs):
        """Samme returform som de rigtige producenter: en faerdig traad.

        Returnerede foer None. Siden kontraktbrud (None fra en ``*_async``)
        blev klassificeret som en observeret fejl, ville stubben ellers selv
        producere den fejl testen proevede at isolere.
        """
        traad = threading.Thread(target=lambda: None, daemon=True)
        traad.start()
        traad.join()
        return traad

    # Ventetiden saettes ned, saa testen maaler skellet og ikke 120 sekunder.
    monkeypatch.setattr(vr, "PRODUCER_WAIT_SECONDS", 0.05)

    patche = [
        (pv, "update_personality_vector_async"),
        (tp, "update_taste_async"),
        (rt, "update_relationship_async"),
        (em, "create_experiential_memory_async"),
    ]
    oprindelige = [(m, n, getattr(m, n)) for m, n in patche]
    setattr(pv, "update_personality_vector_async", haengende)
    for modul, navn in patche[1:]:
        setattr(modul, navn, no_op)
    try:
        vr._update_cognitive_systems_async(
            run_id="run-timeout-unknown",
            session_id="s1",
            model="m",
            user_message="hej",
            assistant_response="svar",
            outcome_status="completed",
            completion=kvittering,
        )
        assert kaldt.wait(timeout=15), "completion blev aldrig kaldt"
    finally:
        for modul, navn, oprindelig in oprindelige:
            setattr(modul, navn, oprindelig)
        vr._COGNITIVE_SEEN.pop("run-timeout-unknown", None)

    assert modtaget == ["unknown"], (
        "en traad der stadig koerer er et UKENDT udfald, ikke en fejl — "
        f"fik {modtaget}. «failed» ville frigive leasen og starte en tvilling")


def test_unknown_frigiver_ikke_stagen(db):
    """«unknown» maa hverken stemple faerdig eller frigive.

    Stemplede den faerdig, ville sweep'en aldrig samle arbejdet op naar
    traaden doede uden at lande. Frigav den, ville et nyt forsoeg koere oven i
    den traad der stadig arbejder. Tilbage er den eneste rigtige handling:
    gør intet, og lad leasen udloebe af sig selv.
    """
    tok = claim_post_run_stage("r-unknown", "cognitive", "proc-a")
    assert tok > 0

    # En tvilling maa ikke kunne tage stagen mens leasen loeber.
    assert claim_post_run_stage("r-unknown", "cognitive", "proc-b") == 0, (
        "stagen blev frigivet til et nyt forsoeg mens arbejdet stadig koerer")

    # Stagen er heller ikke stemplet faerdig — den er aerligt uafklaret.
    assert fenced_stages_done("r-unknown") == set()

    # Ejeren kan stadig afslutte den, hvis effekten lander efter ventetiden.
    assert mark_post_run_stage_fenced("r-unknown", "cognitive", tok) is True


# ── Én stage-noegle pr. producent (7/12-2026) ───────────────────────────────


def _producent_stub(navn: str, kaldte: list[str], fejler: bool = False):
    """Producent-stub med producentens VIRKELIGE returform: en faerdig traad.

    ``fejler=True`` saetter ``fejl`` paa traaden — samme baerevej som de
    rigtige ``*_async``-wrappers, saa testen maaler kaeden og ikke sin egen
    stub.
    """
    def _kald(**_kwargs):
        kaldte.append(navn)
        traad = threading.Thread(target=lambda: None, daemon=True)
        traad.start()
        traad.join()
        if fejler:
            traad.fejl = RuntimeError("producenten fejlede i sin egen traad")
        return traad
    return _kald


def _fire_producenter(kaldte: list[str], fejlende: str | None = None):
    """Patch alle fire traad-producenter og returnér (patche, oprindelige)."""
    import core.services.personality_vector as pv
    import core.services.taste_profile as tp
    import core.services.relationship_texture as rt
    import core.services.experiential_memory as em

    patche = [
        (pv, "update_personality_vector_async", "personality_vector"),
        (tp, "update_taste_async", "taste_profile"),
        (rt, "update_relationship_async", "relationship"),
        (em, "create_experiential_memory_async", "experiential_memory"),
    ]
    oprindelige = [(m, n, getattr(m, n)) for m, n, _ in patche]
    for modul, navn, etiket in patche:
        setattr(modul, navn, _producent_stub(etiket, kaldte, fejler=(etiket == fejlende)))
    return patche, oprindelige


def _koer_kaeden(rid: str, kvittering) -> None:
    from core.services import visible_runs as vr
    vr._update_cognitive_systems_async(
        run_id=rid,
        session_id="session-x",
        model="m",
        user_message="besked",
        assistant_response="svar",
        outcome_status="completed",
        completion=kvittering,
    )


def test_faerdig_producent_springes_over_ved_genoptagelse(db):
    """En genoptagelse maa kun koere det der IKKE landede.

    Maalt 7/12-2026: «failed» frigav HELE cognitive-stagen, saa én fejlende
    producent fik sweep'en til at koere alle atten igen — ogsaa dem der
    allerede var landet. Falsk succes blev byttet for dobbeltarbejde.

    Testen stiller tilstanden som et tidligere forsoeg efterlader den: én
    producents noegle er stemplet faerdig. Den maa ikke kaldes igen.
    """
    from core.services import visible_runs as vr

    rid = "run-producent-noegle"
    tok = claim_post_run_stage(rid, "cognitive:personality_vector", "proc-a")
    assert tok > 0
    assert mark_post_run_stage_fenced(
        rid, "cognitive:personality_vector", tok) is True

    kaldte: list[str] = []
    faerdig = threading.Event()
    patche, oprindelige = _fire_producenter(kaldte)
    try:
        _koer_kaeden(rid, lambda udfald="unknown": faerdig.set())
        assert faerdig.wait(timeout=15), "completion blev aldrig kaldt"
    finally:
        for modul, navn, oprindelig in oprindelige:
            setattr(modul, navn, oprindelig)
        vr._COGNITIVE_SEEN.pop(rid, None)

    assert "personality_vector" not in kaldte, (
        "en producent hvis stage-noegle var stemplet blev koert igen — "
        f"det er praecis dobbeltarbejdet. kaldte={kaldte}")
    assert set(kaldte) == {"taste_profile", "relationship", "experiential_memory"}, (
        f"de tre uafsluttede producenter skulle koere. kaldte={kaldte}")


def test_fejlende_producent_frigiver_kun_sin_egen_noegle(db):
    """En observeret fejl rammer ÉN noegle — ikke hele kaeden.

    De tre producenter der landede skal staa stemplet, saa en genoptagelse
    springer dem over. Den fejlendes noegle skal vaere frigivet, saa netop den
    kan tages med det samme i stedet for at vente paa lease-udloeb.
    """
    from core.services import visible_runs as vr

    rid = "run-producent-fejl-noegle"
    kaldte: list[str] = []
    modtaget: list[str] = []
    faerdig = threading.Event()

    def kvittering(udfald: str = "unknown") -> None:
        modtaget.append(udfald)
        faerdig.set()

    patche, oprindelige = _fire_producenter(kaldte, fejlende="personality_vector")
    try:
        _koer_kaeden(rid, kvittering)
        assert faerdig.wait(timeout=15), "completion blev aldrig kaldt"
    finally:
        for modul, navn, oprindelig in oprindelige:
            setattr(modul, navn, oprindelig)
        vr._COGNITIVE_SEEN.pop(rid, None)

    assert modtaget == ["failed"], (
        f"en observeret producentfejl skal melde «failed». fik {modtaget}")

    faerdige = fenced_stages_done(rid)
    assert "cognitive:personality_vector" not in faerdige, (
        "den fejlende producents noegle blev stemplet faerdig — saa koeres den "
        "aldrig igen, og fejlen bliver tavs")
    assert {
        "cognitive:taste_profile",
        "cognitive:relationship",
        "cognitive:experiential_memory",
    } <= faerdige, f"de landede producenter skulle staa stemplet. fik {faerdige}"

    # Noeglen skal faktisk vaere TAGET. Uden denne kontrol er testen tom: en
    # producent der slet ikke foerer stage-bogfoering bestaar alle led ovenfor,
    # fordi «ikke stemplet» og «aldrig claimet» ser ens ud fra fenced_stages_done.
    with db_core.connect() as c:
        raekke = c.execute(
            "SELECT attempts, COALESCE(done_at, '') FROM visible_post_run_stages "
            "WHERE run_id = ? AND stage = ?",
            (rid, "cognitive:personality_vector"),
        ).fetchone()
    assert raekke is not None, (
        "den fejlende producent fik aldrig sin egen stage-noegle — den koeres "
        "uden bogfoering, saa en genoptagelse kan ikke se hvad der landede")
    assert raekke[1] == "", "den fejlende noegle stod stemplet faerdig"

    # Den fejlendes lease er frigivet: et nyt forsoeg kan tage den straks.
    assert claim_post_run_stage(
        rid, "cognitive:personality_vector", "proc-b") > 0, (
        "den fejlende noegle blev ikke frigivet — naeste forsoeg maa vente paa "
        "at leasen udloeber af sig selv")


# ── H1b: fence ved EFFEKTEN, ikke kun ved stemplingen ───────────────────────

def test_foraeldet_token_skriver_ikke_effekten(db):
    """En overtaget ejer kan ikke skrive sin række — fencen sidder på effekten.

    HVORFOR: ``mark_post_run_stage_fenced`` beviser kun hvem der må STEMPLE
    stagen færdig. Den siger intet om hvem der må SKRIVE effekten: en ejer hvis
    lease er udløbet og overtaget kan stadig kalde sin producent, og rækken
    bliver skrevet. Leasen udløber efter ``LEASE_SECONDS_DEFAULT``, men en tråd
    der lever længere end det skriver ind i den nye ejers arbejde.

    Testen går den virkelige vej: claim → lad leasen udløbe → ny ejer overtager
    → den GAMLE ejer forsøger at skrive. Rækken må ikke ændre sig.
    """
    from core.runtime.db_cognitive import (
        get_latest_cognitive_taste_profile,
        upsert_cognitive_taste_profile,
    )

    stage = "cognitive:taste_profile"
    gammel = claim_post_run_stage("r-effekt", stage, "proc-a")
    assert gammel > 0

    # proc-a's lease udløber (uden at proc-a selv ved det — den kører videre).
    with db_core.connect() as c:
        udloebet = (datetime.now(UTC) - timedelta(seconds=1200)).isoformat()
        c.execute(
            "UPDATE visible_post_run_stages SET lease_expires_at = ? "
            " WHERE run_id = ? AND stage = ?",
            (udloebet, "r-effekt", stage),
        )

    ny = claim_post_run_stage("r-effekt", stage, "proc-b")
    assert ny > gammel, "overtagelsen skal give et NYERE fencing-token"

    foer = get_latest_cognitive_taste_profile()

    # proc-a vågner og skriver med sit forældede token.
    afvist = upsert_cognitive_taste_profile(
        fence=("r-effekt", stage, gammel),
        code_taste="{}", design_taste="{}", communication_taste="{}",
        evidence_count=99,
    )
    assert afvist is None, (
        "en ejer hvis lease er overtaget maa ikke kunne skrive effekten — "
        "ellers er fencen kun paa stemplingen")
    efter = get_latest_cognitive_taste_profile()
    assert (efter or {}).get("evidence_count") == (foer or {}).get("evidence_count"), (
        "den foraeldede skrivning maa ikke have aendret raekken")

    # Den nye ejer kan skrive.
    skrevet = upsert_cognitive_taste_profile(
        fence=("r-effekt", stage, ny),
        code_taste="{}", design_taste="{}", communication_taste="{}",
        evidence_count=7,
    )
    assert skrevet is not None, "den aktuelle ejer skal kunne skrive"
    assert get_latest_cognitive_taste_profile()["evidence_count"] == 7


def test_uden_fence_skrives_effekten_som_før(db):
    """Uden ``fence`` er skrivevejen uændret — fencen er opt-in, ikke et brud.

    Alle kald uden for post-run-kæden (heartbeat-drift, post-injection,
    manuelle rettelser) har intet stage-token og maa skrive som de altid har
    gjort. Uden denne gren ville rettelsen brække hver skriver der ikke er en
    producent.
    """
    from core.runtime.db_cognitive import (
        get_latest_cognitive_taste_profile,
        upsert_cognitive_taste_profile,
    )

    result = upsert_cognitive_taste_profile(
        code_taste="{}", design_taste="{}", communication_taste="{}",
        evidence_count=42,
    )
    assert result is not None
    assert get_latest_cognitive_taste_profile()["evidence_count"] == 42


def test_worker_traad_baerer_contextvar(db, monkeypatch):
    """ContextVar'en (user_id) skal følge med ind i worker-tråden.

    Målt 30/12-2026: workeren startede med ``threading.Thread(target=_worker)``
    uden copy_context, så ``recall_scheduler.trigger_background_recall`` så en
    tom bruger og sprang baggrunds-recall over i stilhed.
    """
    from core.identity import workspace_context as wc
    from core.services import visible_runs as vr
    import core.services.personality_vector as pv
    import core.services.taste_profile as tp
    import core.services.relationship_texture as rt
    import core.services.experiential_memory as em
    import core.services.recall_scheduler as rs

    set_token = wc.set_context(workspace_name="bjorn", user_id="user-ctx-test")
    seen: dict[str, object] = {}
    done = threading.Event()

    def falsk_arbejde(**_kwargs):
        traad = threading.Thread(target=lambda: None, daemon=True)
        traad.start()
        traad.join()
        return traad

    def falsk_trigger(_msg, _emo=None):
        seen["user_id"] = wc.current_user_id()
        done.set()
        return True

    patche = [
        (pv, "update_personality_vector_async"),
        (tp, "update_taste_async"),
        (rt, "update_relationship_async"),
        (em, "create_experiential_memory_async"),
    ]
    oprindelige = [(m, n, getattr(m, n)) for m, n in patche]
    for modul, navn in patche:
        monkeypatch.setattr(modul, navn, falsk_arbejde)
    monkeypatch.setattr(rs, "trigger_background_recall", falsk_trigger)
    try:
        vr._update_cognitive_systems_async(
            run_id="run-ctxvar-test",
            session_id="s1",
            model="m",
            user_message="hej",
            assistant_response="svar",
            outcome_status="completed",
        )
        assert done.wait(timeout=5), "workeren kaldte ikke trigger_background_recall"
    finally:
        wc.reset_context(set_token)
        vr._COGNITIVE_SEEN.pop("run-ctxvar-test", None)

    assert seen["user_id"] == "user-ctx-test"
