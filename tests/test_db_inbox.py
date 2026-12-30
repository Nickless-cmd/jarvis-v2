"""Lageret bag indbakken — `inbox_items`' eget skema og dens atomare skrivninger.

`tests/test_inbox_state.py` måler REGLERNE (proveniens, bogføring) gennem
servicelaget. Denne fil måler **lageret selv**: skemaet, `UNIQUE`-betingelsen,
`INSERT OR IGNORE`-idempotensen, de to `UPDATE ... WHERE status = 'aaben'` der
gør afgørelse og påmindelse atomare, og ensure-én-gang-per-proces.

Hvorfor begge filer: et servicelag kan være rigtigt oven på et lager der taber
en skrivning i et kapløb, og en race ses ikke gennem en facade. Her kører to
rigtige forbindelser mod den samme fil.
"""
from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager

import pytest

from core.runtime import db_inbox

BRUGER = "bjorn"


@pytest.fixture
def db(monkeypatch, tmp_path):
    sti = tmp_path / "inbox.db"

    @contextmanager
    def _connect():
        k = sqlite3.connect(sti, timeout=5.0)
        k.row_factory = sqlite3.Row
        try:
            yield k
            k.commit()
        finally:
            k.close()

    monkeypatch.setattr(db_inbox, "connect", _connect)
    monkeypatch.setattr(db_inbox, "_skema_klar", False)
    return sti


def _opret(kilde_id: str, **kw):
    return db_inbox.opret_eller_hent(
        bruger_id=kw.pop("bruger_id", BRUGER),
        kildetype=kw.pop("kildetype", "job"),
        kilde_id=kilde_id, **kw)


# ── Skemaet ─────────────────────────────────────────────────────────────────

def test_skemaet_oprettes_doven_og_baerer_de_felter_visningen_kraever(db):
    """Visningen har seks felter per post (spec'ens afsnit «Felterne»). Mangler
    én i skemaet, opdager man det først når visningen bygges — og så er det en
    fejl i den anden fil."""
    _opret("job-1")
    with db_inbox.connect() as c:
        kolonner = {r[1] for r in c.execute("PRAGMA table_info(inbox_items)")}
    for n in ("bruger_id", "kildetype", "kilde_id", "oprettende_run_id",
              "verificeret_ejer", "kraever_handling", "status", "beskrivelse",
              "output_sti", "output_bytes", "paamindelser",
              "sidste_paamindelse_tur", "created_at", "afgjort_at"):
        assert n in kolonner, f"skemaet mangler {n}"


def test_UNIQUE_er_paa_bruger_OG_kildetype_OG_kilde_id(db):
    """Tre dele, ikke én. Samme kilde-id for to brugere er to poster; samme
    kilde-id med to kildetyper er også to. Var `UNIQUE` kun på kilde_id, kunne
    en brugers post blokere en andens registrering helt tavst."""
    _opret("delt", bruger_id=BRUGER, kildetype="job")
    _opret("delt", bruger_id="anden", kildetype="job")
    _opret("delt", bruger_id=BRUGER, kildetype="wakeup")
    with db_inbox.connect() as c:
        n = c.execute("SELECT count(*) FROM inbox_items WHERE kilde_id = 'delt'").fetchone()[0]
    assert n == 3


def test_ensure_koerer_DDL_en_gang_pr_proces(db, monkeypatch):
    """`CREATE TABLE IF NOT EXISTS` tager eksklusiv lås. Målt 9/9-2026 gav en
    ensure kaldt pr. brugerbesked «database is locked» med ~50 % frekvens.
    Vagten her er at flaget sættes, så anden skrivning springer DDL'en over."""
    assert db_inbox._skema_klar is False
    _opret("job-a")
    assert db_inbox._skema_klar is True
    # `sqlite3.Connection.execute` kan ikke patches (immutable type), og en
    # wrapper om forbindelsen ville maale MIN wrapper. `set_trace_callback` er
    # sqlites egen: den ser hver saetning der faktisk naar motoren, inklusive
    # dem der koeres af andre lag.
    ddl: list[str] = []

    @contextmanager
    def _sporende_connect():
        k = sqlite3.connect(db, timeout=5.0)
        k.row_factory = sqlite3.Row
        k.set_trace_callback(
            lambda sql: ddl.append(sql.strip()[:30])
            if "CREATE TABLE" in sql or "CREATE INDEX" in sql else None)
        try:
            yield k
            k.commit()
        finally:
            k.close()

    monkeypatch.setattr(db_inbox, "connect", _sporende_connect)
    _opret("job-b")
    db_inbox.liste(bruger_id=BRUGER)
    db_inbox.hent(bruger_id=BRUGER, kilde_id="job-b")
    assert ddl == [], f"DDL koerte igen: {ddl}"


# ── Opslag på generation (12/11-2026) ──────────────────────────────────────

def test_nyeste_for_kilde_finder_generation_2(db):
    """`hent` slår op på det PRÆCISE id, så den finder kun generation 1. En
    gentaget hændelse gemmes som `<id>-<generation>`, og uden denne funktion
    kunne netop gentagelser ikke lukke sig selv — post 262358.

    Målt mod en RIGTIG base: en mock på søgningen kan ikke se om WHERE-grenen
    faktisk rammer.
    """
    base = "background-cadence-producer-baggrundsjob_vagt"
    _opret(base)
    db_inbox.meld_kilde_faerdig(bruger_id=BRUGER, kilde_id=base, exit_kode=0)
    _opret(f"{base}-20261112141015")

    praecis = db_inbox.hent(bruger_id=BRUGER, kilde_id=base)
    assert praecis["status"] == db_inbox.STATUS_AFSLUTTET_AF_KILDE

    nyeste = db_inbox.nyeste_for_kilde(bruger_id=BRUGER, kilde_id=base)
    assert nyeste["kilde_id"] == f"{base}-20261112141015"
    assert nyeste["status"] == db_inbox.STATUS_AABEN


def test_nyeste_for_kilde_behandler_understreg_som_ET_BOGSTAV(db):
    """`_` er et LIKE-wildcard for ét vilkårligt tegn. Uden escape ville et
    opslag på `central_hypothesis_sampler` også ramme en ANDEN kildes post."""
    _opret("background-x-centralxhypothesisxsampler-1")
    assert db_inbox.nyeste_for_kilde(
        bruger_id=BRUGER, kilde_id="background-x-central_hypothesis_sampler",
    ) is None


# ── Idempotens og kapløb ────────────────────────────────────────────────────

def test_opret_to_gange_giver_SAMME_raekke_urort(db):
    a = _opret("job-i", beskrivelse="foerste")
    b = _opret("job-i", beskrivelse="anden-tekst-der-ikke-maa-vinde")
    assert a["post"]["created_at"] == b["post"]["created_at"]
    assert b["post"]["beskrivelse"] == "foerste", \
        "en genregistrering overskrev den oprindelige post"
    with db_inbox.connect() as c:
        assert c.execute("SELECT count(*) FROM inbox_items").fetchone()[0] == 1


def test_to_TRAADE_der_opretter_samtidigt_giver_EN_raekke(db):
    """Genlevering kan komme fra to processer. Taber en tråd kapløbet om
    indsættelsen, skal dens opslag finde den andens række — det ER det
    idempotente svar, og uden det ville den ene få en typet fejl."""
    _opret("varm-op")                      # skema klar foer traadene
    svar: list[dict] = []
    laas = threading.Barrier(2)

    def _kør():
        laas.wait()
        svar.append(_opret("job-samtidig"))

    t = [threading.Thread(target=_kør) for _ in range(2)]
    for x in t:
        x.start()
    for x in t:
        x.join()
    assert [s["status"] for s in svar] == ["ok", "ok"], svar
    with db_inbox.connect() as c:
        n = c.execute("SELECT count(*) FROM inbox_items WHERE kilde_id='job-samtidig'"
                      ).fetchone()[0]
    assert n == 1


def test_afgoer_to_gange_overskriver_IKKE_den_foerste_afgoerelse(db):
    _opret("job-d")
    a = db_inbox.afgoer(bruger_id=BRUGER, kilde_id="job-d",
                        ny_status=db_inbox.STATUS_DONE, grund="kvitteret")
    b = db_inbox.afgoer(bruger_id=BRUGER, kilde_id="job-d",
                        ny_status=db_inbox.STATUS_DROP, grund="noget andet")
    assert a["status"] == "ok"
    assert b == {"status": "allerede", "id": "job-d", "havde": db_inbox.STATUS_DONE}
    assert db_inbox.hent(bruger_id=BRUGER, kilde_id="job-d")["afgjort_grund"] == "kvitteret"


def test_afgoer_paa_et_UKENDT_id_melder_ukendt_ikke_ok(db):
    assert db_inbox.afgoer(bruger_id=BRUGER, kilde_id="nix",
                           ny_status=db_inbox.STATUS_DONE) == {"status": "ukendt",
                                                               "id": "nix"}


def test_afgoer_afviser_en_ikke_terminal_status(db):
    _opret("job-s")
    for s in (db_inbox.STATUS_AABEN, "noget-opdigtet", ""):
        r = db_inbox.afgoer(bruger_id=BRUGER, kilde_id="job-s", ny_status=s)
        assert r["status"] == "fejl", f"{s!r} slap igennem som terminal"


# ── Påmindelses-tælleren ────────────────────────────────────────────────────

def test_paamindelse_paa_en_LUKKET_post_taeller_ikke(db):
    """En afgjort post må ikke kunne samle påmindelser. Kunne den, ville
    Opgave 7's heed-rate blive målt på poster der aldrig gatede."""
    _opret("job-p")
    db_inbox.afgoer(bruger_id=BRUGER, kilde_id="job-p",
                    ny_status=db_inbox.STATUS_DROP, grund="nej")
    r = db_inbox.noter_paamindelse(bruger_id=BRUGER, kilde_id="job-p", tur="t1")
    assert r == {"status": "ikke_aaben", "id": "job-p", "havde": db_inbox.STATUS_DROP}
    assert db_inbox.hent(bruger_id=BRUGER, kilde_id="job-p")["paamindelser"] == 0


def test_paamindelse_paa_ukendt_id_melder_ukendt(db):
    _opret("varm-op")
    assert db_inbox.noter_paamindelse(bruger_id=BRUGER, kilde_id="nix",
                                      tur="t1")["status"] == "ukendt"


def test_paamindelse_uden_tur_er_en_TYPET_fejl(db):
    """Uden tur-nøgle kan samme runde tælle sig op til tærsklen. En tom tur er
    derfor ikke «ingen nøgle» — det er en fejl."""
    _opret("job-n")
    assert db_inbox.noter_paamindelse(bruger_id=BRUGER, kilde_id="job-n",
                                      tur="")["status"] == "fejl"
    assert db_inbox.hent(bruger_id=BRUGER, kilde_id="job-n")["paamindelser"] == 0


# ── Bruger-afgrænsningen ────────────────────────────────────────────────────

def test_liste_uden_bruger_giver_TOM_liste(db):
    _opret("job-1")
    _opret("job-2", bruger_id="anden")
    assert db_inbox.liste(bruger_id="") == []
    assert db_inbox.liste(bruger_id="   ") == []


def test_liste_kun_aabne_er_standard_og_kan_slaas_af(db):
    _opret("job-aaben")
    _opret("job-lukket")
    db_inbox.afgoer(bruger_id=BRUGER, kilde_id="job-lukket",
                    ny_status=db_inbox.STATUS_DONE)
    aabne = [p["id"] for p in db_inbox.liste(bruger_id=BRUGER)]
    alle = [p["id"] for p in db_inbox.liste(bruger_id=BRUGER, kun_aabne=False)]
    assert aabne == ["job-aaben"]
    assert sorted(alle) == ["job-aaben", "job-lukket"], \
        "en lukket post kunne ikke FINDES — «vaek fra forsiden» er ikke «slettet»"


def test_afgoer_og_hent_afviser_tom_bruger(db):
    _opret("job-x")
    assert db_inbox.afgoer(bruger_id="", kilde_id="job-x",
                           ny_status=db_inbox.STATUS_DONE)["status"] == "fejl"
    assert db_inbox.hent(bruger_id="", kilde_id="job-x") is None
    assert db_inbox.hent(bruger_id=BRUGER, kilde_id="job-x")["status"] == \
        db_inbox.STATUS_AABEN


def test_maks_loftet_respekteres_og_er_mindst_en(db):
    for i in range(5):
        _opret(f"job-{i}")
    assert len(db_inbox.liste(bruger_id=BRUGER, maks=3)) == 3
    # `max(int(maks), 1)`: et loft paa 0 eller negativt maa ikke blive til
    # «ingen graense» i SQL — det ville give hele tabellen.
    assert len(db_inbox.liste(bruger_id=BRUGER, maks=0)) == 1
    assert len(db_inbox.liste(bruger_id=BRUGER, maks=-7)) == 1


# ── Opgave 8: udløb ─────────────────────────────────────────────────────────

def _i(sek: float) -> str:
    from datetime import UTC, datetime, timedelta
    return (datetime.now(UTC) + timedelta(seconds=sek)).isoformat()


def test_en_UDLOEBET_post_gater_ikke_men_kan_stadig_laeses(db):
    """Udløb frigiver gaten, men forpligtelsen forbliver åben og synlig."""
    _opret("job-u", kraever_handling=True, bloker=True)
    db_inbox.saet_udloeb(bruger_id=BRUGER, kilde_id="job-u", expires_at=_i(-60))
    assert db_inbox.er_udloebet(db_inbox.hent(bruger_id=BRUGER, kilde_id="job-u")) is True
    db_inbox.fej_udloebne()
    p = db_inbox.hent(bruger_id=BRUGER, kilde_id="job-u")
    assert p["status"] == db_inbox.STATUS_AABEN
    assert p["kraever_handling"] is False
    assert p["bloker"] is False
    assert p["afgjort_grund"] == ""
    assert db_inbox.liste(bruger_id=BRUGER)[0]["kilde_id"] == "job-u"


def test_udloebet_digest_uden_behandlingsbevis_forbliver_aaben(db):
    _opret("digest-u", kildetype="digest", kraever_handling=False)
    db_inbox.saet_udloeb(bruger_id=BRUGER, kilde_id="digest-u", expires_at=_i(-60))
    assert db_inbox.fej_udloebne()["fejet"] == 0
    post = db_inbox.hent(bruger_id=BRUGER, kilde_id="digest-u")
    assert post["status"] == db_inbox.STATUS_AABEN
    assert post["udloebet"] is True
    assert post["afgjort_at"] == ""


def test_en_post_UDEN_frist_udloeber_ALDRIG(db):
    """Tom `expires_at` er et bevidst valg. Og den må ikke fejes: tom streng
    sorterer FØR enhver ISO-dato, så uden `expires_at != ''` i WHERE ville HVER
    post uden frist blive fejet."""
    _opret("job-evig")
    assert db_inbox.er_udloebet(db_inbox.hent(bruger_id=BRUGER, kilde_id="job-evig")) is False
    assert db_inbox.fej_udloebne()["fejet"] == 0
    assert db_inbox.hent(bruger_id=BRUGER,
                         kilde_id="job-evig")["status"] == db_inbox.STATUS_AABEN


# ── Oprydning af informerende poster (14/10-2026) ───────────────────────────

def test_gammel_run_closure_bevares_uden_kildespecifikt_bevis(db):
    """Et terminalt run beviser ikke, at dets advarsel er behandlet."""
    _opret("info-gammel", kildetype="run_closure", kraever_handling=False)
    with db_inbox.connect() as c:
        c.execute(
            "UPDATE inbox_items SET created_at = ?, vist_at = ? WHERE kilde_id = ?",
            (_i(-8 * 86400), _i(-8 * 86400), "info-gammel"))
    r = db_inbox.luk_forældede_informerende(dage=7)
    assert r["opryddet"] == 0
    p = db_inbox.hent(bruger_id=BRUGER, kilde_id="info-gammel")
    assert p["status"] == db_inbox.STATUS_AABEN
    assert p["kraever_handling"] is False


def test_fejeren_roerer_IKKE_en_ULAEST_post_uanset_alder(db):
    """DEN FAELDENDE TEST (21/10-2026).

    Bjoern: «du kan sku da ikk bare feje dem uden og laese dem! de kunne have
    vaeret vigtige ... det betyder sq ikk at de bare ubetinget skal ud uden de
    er laest.»

    Den foerste udgave af fejeren maalte ALDER alene. Maalt i drift: seks
    runtime-inspektioner med rigtige fund — «en ting der kraever dig», «tre
    ting kraever opmaerksomhed» — blev fejet ulaeste, fordi de var 6 timer
    gamle. Prompten viser kun `_PROMPT_LOFT` linjer per sektion, saa en post
    kunne staa i dagevis uden nogensinde at have vaeret paa skaermen.

    Alder er ikke det samme som «set». En post der aldrig har vaeret vist maa
    ikke kunne forsvinde — uanset hvor gammel den er.
    """
    _opret("info-ulaest", kildetype="recurring", kraever_handling=False)
    with db_inbox.connect() as c:
        # To doegn gammel, men ALDRIG vist: `vist_at` staar tom.
        c.execute("UPDATE inbox_items SET created_at = ? WHERE kilde_id = ?",
                  (_i(-48 * 3600), "info-ulaest"))
    assert db_inbox.luk_forældede_informerende()["opryddet"] == 0
    p = db_inbox.hent(bruger_id=BRUGER, kilde_id="info-ulaest")
    assert p["status"] == db_inbox.STATUS_AABEN
    assert p["vist_at"] == ""


def test_marker_vist_stempler_uden_at_afslutte_posten(db):
    """Et vist-stempel er transporthistorik, ikke en disposition."""
    _opret("info-set", kildetype="recurring", kraever_handling=False)
    with db_inbox.connect() as c:
        c.execute("UPDATE inbox_items SET created_at = ? WHERE kilde_id = ?",
                  (_i(-7 * 3600), "info-set"))
    # Ulaest: fejeren roerer den ikke.
    assert db_inbox.luk_forældede_informerende()["opryddet"] == 0
    # Nu stemples den som vist — og fristen taelles fra STEMPLET, ikke fra
    # oprettelsen. Den er derfor frisk igen og maa ikke fejes.
    assert db_inbox.marker_vist(["info-set"], bruger_id=BRUGER) == 1
    assert db_inbox.luk_forældede_informerende()["opryddet"] == 0
    # Selv efter seks timer er arbejdet ikke afgjort.
    with db_inbox.connect() as c:
        c.execute("UPDATE inbox_items SET vist_at = ? WHERE kilde_id = ?",
                  (_i(-7 * 3600), "info-set"))
    assert db_inbox.luk_forældede_informerende()["opryddet"] == 0
    assert db_inbox.hent(bruger_id=BRUGER,
                         kilde_id="info-set")["status"] == db_inbox.STATUS_AABEN


def test_marker_vist_er_idempotent_og_nulstiller_ikke_fristen(db):
    """Foerste stempel vinder.

    Blev `vist_at` sat igen ved hver visning, kunne en post holdes i live for
    evigt ved at blive vist — og saa ville fejeren aldrig kunne rulle noget.
    """
    _opret("info-igen", kildetype="recurring", kraever_handling=False)
    assert db_inbox.marker_vist(["info-igen"], bruger_id=BRUGER) == 1
    foerste = db_inbox.hent(bruger_id=BRUGER, kilde_id="info-igen")["vist_at"]
    assert foerste != ""
    # Andet kald roerer ingenting.
    assert db_inbox.marker_vist(["info-igen"], bruger_id=BRUGER) == 0
    assert db_inbox.hent(bruger_id=BRUGER, kilde_id="info-igen")["vist_at"] == foerste


def test_fejeren_roerer_IKKE_en_FRISK_informerende_post(db):
    """Modprøven. Uden den kunne en fejer der lukkede ALT bestå testen ovenfor."""
    _opret("info-frisk", kildetype="run_closure", kraever_handling=False)
    assert db_inbox.luk_forældede_informerende(dage=7)["opryddet"] == 0
    assert db_inbox.hent(bruger_id=BRUGER,
                         kilde_id="info-frisk")["status"] == db_inbox.STATUS_AABEN


def test_syvtimers_post_bevares_uden_disposition(db):
    _opret("info-7t", kildetype="recurring", kraever_handling=False)
    with db_inbox.connect() as c:
        c.execute(
            "UPDATE inbox_items SET created_at = ?, vist_at = ? WHERE kilde_id = ?",
            (_i(-7 * 3600), _i(-7 * 3600), "info-7t"))
    assert db_inbox.luk_forældede_informerende()["opryddet"] == 0


def test_fejeren_roerer_IKKE_en_FEM_TIMER_gammel_post(db):
    """Modprøven. Uden den kunne en frist der ramte ALT bestå testen ovenfor."""
    _opret("info-5t", kildetype="recurring", kraever_handling=False)
    with db_inbox.connect() as c:
        c.execute(
            "UPDATE inbox_items SET created_at = ?, vist_at = ? WHERE kilde_id = ?",
            (_i(-5 * 3600), _i(-5 * 3600), "info-5t"))
    assert db_inbox.luk_forældede_informerende()["opryddet"] == 0
    assert db_inbox.hent(bruger_id=BRUGER,
                         kilde_id="info-5t")["status"] == db_inbox.STATUS_AABEN


def test_fejeren_roerer_IKKE_en_GATENDE_post(db):
    """Frist-mekanismen er urørt.

    En post der kan nægte en mutation har sin EGEN vej ud (`fej_udloebne`), og
    de tre tests ovenfor værner det valg. Sweepen må ikke blive en bagdør der
    alligevel giver gatende poster en anden levetid.
    """
    _opret("gate-gammel", kildetype="job", kraever_handling=True)
    with db_inbox.connect() as c:
        c.execute("UPDATE inbox_items SET created_at = ? WHERE kilde_id = ?",
                  (_i(-8 * 86400), "gate-gammel"))
    assert db_inbox.luk_forældede_informerende(dage=7)["opryddet"] == 0
    assert db_inbox.hent(bruger_id=BRUGER,
                         kilde_id="gate-gammel")["status"] == db_inbox.STATUS_AABEN


def test_fejeren_uden_disposition_er_idempotent(db):
    _opret("info-2x", kildetype="run_closure", kraever_handling=False)
    with db_inbox.connect() as c:
        c.execute(
            "UPDATE inbox_items SET created_at = ?, vist_at = ? WHERE kilde_id = ?",
            (_i(-8 * 86400), _i(-8 * 86400), "info-2x"))
    assert db_inbox.luk_forældede_informerende(dage=7)["opryddet"] == 0
    assert db_inbox.luk_forældede_informerende(dage=7)["opryddet"] == 0


def test_en_UPARSABEL_frist_BEVARER_posten(db):
    """Fald mod at bevare. Godkendelsernes præcedens gør det modsatte
    (`except ValueError: expires_at = now`, altså «udløbet NU»), og det er
    forkert her: en skrivefejl i et tidsstempel må ikke lukke en forpligtelse."""
    _opret("job-skrald")
    db_inbox.saet_udloeb(bruger_id=BRUGER, kilde_id="job-skrald",
                         expires_at="i morgen engang")
    p = db_inbox.hent(bruger_id=BRUGER, kilde_id="job-skrald")
    assert db_inbox.er_udloebet(p) is False
    assert p["status"] == db_inbox.STATUS_AABEN


def test_en_FREMTIDIG_frist_udloeber_ikke(db):
    _opret("job-frem")
    db_inbox.saet_udloeb(bruger_id=BRUGER, kilde_id="job-frem", expires_at=_i(3600))
    assert db_inbox.fej_udloebne()["fejet"] == 0
    assert db_inbox.hent(bruger_id=BRUGER,
                         kilde_id="job-frem")["status"] == db_inbox.STATUS_AABEN


def test_et_NAIVT_tidsstempel_laeses_som_UTC_i_BEGGE_retninger(db):
    """Ellers sammenlignes æbler og pærer. `db_governance` gør det samme.

    BEGGE sider af nu, og det er ikke overdrevet: min første udgave målte kun
    den ene, og en mutation der læste naive stempler som UTC+12 slap igennem.
    Jeg havde fortegnet galt — en POSITIV offset gør et naivt stempel
    *tidligere* i UTC, så en post 1 time gammel blev 13 timer gammel og stadig
    var «udløbet». Testen bestod for den forkerte grund.

    Med et stempel på hver side af nu flipper mindst ét svar ved enhver forkert
    zone, uanset fortegn.
    """
    from datetime import UTC, datetime, timedelta
    nu = datetime.now(UTC)
    fortid = (nu - timedelta(hours=6)).replace(tzinfo=None).isoformat()
    fremtid = (nu + timedelta(hours=6)).replace(tzinfo=None).isoformat()
    assert db_inbox.er_udloebet({"expires_at": fortid, "kilde_id": "x"}, nu) is True
    assert db_inbox.er_udloebet({"expires_at": fremtid, "kilde_id": "x"}, nu) is False


def test_udloeb_PRAECIS_paa_graensen_er_udloebet(db):
    """Én side valgt og pinnet."""
    from datetime import UTC, datetime
    nu = datetime.now(UTC)
    assert db_inbox.er_udloebet({"expires_at": nu.isoformat(), "kilde_id": "x"}, nu) is True


def test_fejeren_koert_TO_gange_taeller_ikke_samme_post_to_gange(db):
    _opret("job-to", kraever_handling=True)
    db_inbox.saet_udloeb(bruger_id=BRUGER, kilde_id="job-to", expires_at=_i(-60))
    assert db_inbox.fej_udloebne()["fejet"] == 1
    assert db_inbox.fej_udloebne()["fejet"] == 0, "fejeren taalte samme post igen"


def test_fejeren_normaliserer_offset_og_bevarer_ugyldig_frist(db):
    from datetime import UTC, datetime, timedelta, timezone

    for kid in ("past-offset", "future-offset", "invalid"):
        _opret(kid, kraever_handling=True)
    past = (datetime.now(UTC) - timedelta(minutes=5)).astimezone(timezone(timedelta(hours=2)))
    future = (datetime.now(UTC) + timedelta(hours=5)).astimezone(timezone(timedelta(hours=-3)))
    for kid, stamp in (("past-offset", past.isoformat()),
                       ("future-offset", future.isoformat()), ("invalid", "ikke-en-dato")):
        db_inbox.saet_udloeb(bruger_id=BRUGER, kilde_id=kid, expires_at=stamp)
    assert db_inbox.fej_udloebne()["gate_frigivet"] == 1
    assert db_inbox.hent(bruger_id=BRUGER, kilde_id="past-offset")["kraever_handling"] is False
    assert db_inbox.hent(bruger_id=BRUGER, kilde_id="future-offset")["kraever_handling"] is True
    assert db_inbox.hent(bruger_id=BRUGER, kilde_id="invalid")["kraever_handling"] is True


def test_fejeren_roerer_ikke_en_AFGJORT_post(db):
    """En post jeg selv har kvitteret må ikke få sin status skrevet om til
    `udloebet` — det ville skjule at jeg traf en beslutning."""
    _opret("job-mit")
    db_inbox.saet_udloeb(bruger_id=BRUGER, kilde_id="job-mit", expires_at=_i(-60))
    db_inbox.afgoer(bruger_id=BRUGER, kilde_id="job-mit",
                    ny_status=db_inbox.STATUS_DONE, grund="kvitteret")
    db_inbox.fej_udloebne()
    assert db_inbox.hent(bruger_id=BRUGER,
                         kilde_id="job-mit")["status"] == db_inbox.STATUS_DONE


# ── Produsenten: hvem får en frist? (5/10-2026) ──────────────────────────────
#
# Funktionerne ovenfor var grundigt dækket. Det var FORBINDELSEN der manglede:
# `saet_udloeb` havde nul kaldere uden for tests, `er_udloebet` blev læst nul
# steder, og `fej_udloebne` blev aldrig kørt. Målt i drift: NUL poster havde
# nogensinde båret en frist, så hele subsystemet var virkningsløst — og de
# tests der fandtes, kunne ikke se det, fordi de kaldte funktionerne selv.

def test_en_GATENDE_post_faar_en_frist_og_en_informativ_goer_IKKE(db):
    """Reglen følger spec'ens egen sætning om HVORFOR udløb findes: «en post
    ikke kan gate i det uendelige ved at ingen rører den.»

    Derfor fristen på de poster der KAN nægte en mutation — ikke på alle. En
    informativ post uden frist er harmløs; en blokerende post uden frist er en
    permanent lås.
    """
    gatende = _opret("job-gater", kraever_handling=True)["post"]
    informativ = _opret("job-info")["post"]
    assert gatende["expires_at"] != "", "en gatende post fik ingen frist"
    assert db_inbox.er_udloebet(gatende) is False, "fristen laa i fortiden"
    assert informativ["expires_at"] == "", "en informativ post fik en frist"


def test_en_BLOKERENDE_brugerpost_faar_ogsaa_en_frist(db):
    """Bjørns `bloker` er den anden vej ind i gaten. Den skal bære samme
    grænse — ellers kunne netop den post låse ham fast for evigt, og det var
    dead-locken i `mark_wakeup_consumed` han selv pegede på."""
    p = _opret("bug-x", kildetype="bug", verificeret_ejer=db_inbox.EJER_BRUGER,
               kraever_handling=True, bloker=True)["post"]
    assert p["expires_at"] != ""


def test_en_genaabnet_post_arver_IKKE_en_doed_frist(db):
    """`genaabn_af_kilde` sætter `kraever_handling = 0`, så posten ikke længere
    kan gate. Ryddes fristen ikke SAMME sted, er posten død igen i samme
    sekund: `er_udloebet` er beregnet ved læsning, og den arvede frist ligger
    i fortiden. Genåbningen ville være en no-op der så ud som en succes."""
    _opret("job-gen", kraever_handling=True)
    db_inbox.saet_udloeb(bruger_id=BRUGER, kilde_id="job-gen", expires_at=_i(-60))
    db_inbox.afgoer(bruger_id=BRUGER, kilde_id="job-gen",
                    ny_status=db_inbox.STATUS_DROP, grund="udsat")
    g = db_inbox.genaabn_af_kilde(bruger_id=BRUGER, kilde_id="job-gen")
    assert g["status"] == "ok", g
    p = db_inbox.hent(bruger_id=BRUGER, kilde_id="job-gen")
    assert p["status"] == db_inbox.STATUS_AABEN
    assert p["expires_at"] == "", "den genaabnede post arvede en doed frist"
    assert db_inbox.er_udloebet(p) is False


def test_fejeren_BAGUDFYLDER_en_frist_paa_en_gatende_post_uden(db):
    """Produsenten sætter kun en frist ved INDSÆTTELSE. En post der blev
    oprettet før reglen fandtes stod derfor med tom frist — og tom betyder
    «udløber ALDRIG», altså den permanente lås Opgave 8 findes for at
    forhindre.

    Målt i drift 5/10-2026: `wake-467df5d319` (oprettet 04:57, før fixet kl.
    06:34) GATEDE med tom frist. Fejeren er den eneste vej der ser ALLE åbne
    poster, uanset hvem der skrev dem, så bagudfyldningen hører her.

    Rækken skrives i hånden med tom frist: `_opret` ville selv sætte den nu.
    """
    _opret("job-gammel", kraever_handling=True)
    with db_inbox.connect() as c:
        c.execute("UPDATE inbox_items SET expires_at = '' "
                  "WHERE bruger_id = ? AND kilde_id = ?", (BRUGER, "job-gammel"))
    assert db_inbox.hent(bruger_id=BRUGER,
                         kilde_id="job-gammel")["expires_at"] == ""
    r = db_inbox.fej_udloebne()
    assert r["bagudfyldt"] == 1, r
    p = db_inbox.hent(bruger_id=BRUGER, kilde_id="job-gammel")
    assert p["expires_at"] != "", "den gatende post fik stadig ingen frist"
    assert db_inbox.er_udloebet(p) is False, "bagudfyldningen lagde fristen i fortiden"


def test_bagudfyldningen_roerer_IKKE_en_informativ_post(db):
    """Samme grænse som produsenten: en informerende post uden frist er
    harmløs. Blev den bagudfyldt, ville hver eneste notifikation i huset
    pludselig kunne udløbe — og det er ikke hvad spec'en bad om."""
    _opret("job-info-gammel")
    with db_inbox.connect() as c:
        c.execute("UPDATE inbox_items SET expires_at = '' "
                  "WHERE bruger_id = ? AND kilde_id = ?", (BRUGER, "job-info-gammel"))
    r = db_inbox.fej_udloebne()
    assert r["bagudfyldt"] == 0, r
    assert db_inbox.hent(bruger_id=BRUGER,
                         kilde_id="job-info-gammel")["expires_at"] == ""


def test_bagudfyldningen_er_IDEMPOTENT(db):
    """Kørt to gange må den ikke give en NY frist hver gang — så ville en
    post aldrig kunne udløbe, uanset hvor længe den stod."""
    _opret("job-idem", kraever_handling=True)
    with db_inbox.connect() as c:
        c.execute("UPDATE inbox_items SET expires_at = '' "
                  "WHERE bruger_id = ? AND kilde_id = ?", (BRUGER, "job-idem"))
    assert db_inbox.fej_udloebne()["bagudfyldt"] == 1
    foerste = db_inbox.hent(bruger_id=BRUGER, kilde_id="job-idem")["expires_at"]
    assert db_inbox.fej_udloebne()["bagudfyldt"] == 0, "fristen blev sat igen"
    assert db_inbox.hent(bruger_id=BRUGER, kilde_id="job-idem")["expires_at"] == foerste


# ── Opgave 9: kildens terminale tilstand ────────────────────────────────────

def test_exit_0_NEDGRADERER_posten_uden_at_nogen_kaldte_done(db):
    """Den blokerede ligevægt: intet lukkede et job der er exit 0 af sig selv."""
    _opret("job-ok")
    r = db_inbox.meld_kilde_faerdig(bruger_id=BRUGER, kilde_id="job-ok", exit_kode=0)
    assert r["status"] == "ok"
    p = db_inbox.hent(bruger_id=BRUGER, kilde_id="job-ok")
    assert p["status"] == db_inbox.STATUS_AFSLUTTET_AF_KILDE
    assert p["kraever_handling"] is False
    # NEDGRADERING, ikke sletning — beviset staar.
    assert p["afgjort_grund"] == "kilden meldte exit 0"


def test_exit_1_lukker_IKKE_posten(db):
    """En fejlet opgave er netop en der kræver handling — det er hele grunden
    til at panelet findes."""
    _opret("job-fejl")
    r = db_inbox.meld_kilde_faerdig(bruger_id=BRUGER, kilde_id="job-fejl", exit_kode=1)
    assert r["status"] == "ikke_afgjort"
    assert "exit 1" in r["grund"]
    assert db_inbox.hent(bruger_id=BRUGER,
                         kilde_id="job-fejl")["status"] == db_inbox.STATUS_AABEN


def test_en_FORSVUNDET_kilde_er_hverken_lukket_eller_gatende_for_evigt(db):
    """`None` er «kilden er forsvundet», ikke «færdig». Posten står åben, og
    visningen giver den `status_ukendt` — sin egen klasse."""
    _opret("job-vaek")
    r = db_inbox.meld_kilde_faerdig(bruger_id=BRUGER, kilde_id="job-vaek", exit_kode=None)
    assert r["status"] == "ikke_afgjort"
    assert db_inbox.hent(bruger_id=BRUGER,
                         kilde_id="job-vaek")["status"] == db_inbox.STATUS_AABEN


def test_kilden_meldt_TO_gange_er_idempotent(db):
    _opret("job-2x")
    a = db_inbox.meld_kilde_faerdig(bruger_id=BRUGER, kilde_id="job-2x", exit_kode=0)
    b = db_inbox.meld_kilde_faerdig(bruger_id=BRUGER, kilde_id="job-2x", exit_kode=0)
    assert a["status"] == "ok"
    assert b == {"status": "allerede", "id": "job-2x",
                 "havde": db_inbox.STATUS_AFSLUTTET_AF_KILDE}


def test_kilden_kan_ikke_GENAABNE_en_post_jeg_har_lukket(db):
    _opret("job-lukket")
    db_inbox.afgoer(bruger_id=BRUGER, kilde_id="job-lukket",
                    ny_status=db_inbox.STATUS_DONE, grund="kvitteret")
    r = db_inbox.meld_kilde_faerdig(bruger_id=BRUGER, kilde_id="job-lukket", exit_kode=0)
    assert r["status"] == "allerede" and r["havde"] == db_inbox.STATUS_DONE
    assert db_inbox.hent(bruger_id=BRUGER,
                         kilde_id="job-lukket")["afgjort_grund"] == "kvitteret"


def test_en_UKENDT_kilde_melder_ukendt(db):
    _opret("varm-op")
    assert db_inbox.meld_kilde_faerdig(bruger_id=BRUGER, kilde_id="nix",
                                       exit_kode=0)["status"] == "ukendt"


# ── Opgave 11: retention ────────────────────────────────────────────────────

def _afgjort_for(kilde_id: str, dage: float):
    from datetime import UTC, datetime, timedelta
    ts = (datetime.now(UTC) - timedelta(days=dage)).isoformat()
    with db_inbox.connect() as c:
        c.execute("UPDATE inbox_items SET status = ?, afgjort_at = ? WHERE kilde_id = ?",
                  (db_inbox.STATUS_DONE, ts, kilde_id))


def test_en_LUKKET_post_uden_for_vinduet_falder_ud_af_den_aktive_visning(db):
    _opret("job-gammel")
    _afgjort_for("job-gammel", db_inbox._RETENTION_DAGE + 1)
    aktiv = [p["id"] for p in db_inbox.liste_aktiv(bruger_id=BRUGER)]
    assert "job-gammel" not in aktiv
    # Men den kan stadig FINDES. «Vaek fra forsiden» er ikke «slettet».
    alle = [p["id"] for p in db_inbox.liste(bruger_id=BRUGER, kun_aabne=False)]
    assert "job-gammel" in alle


def test_en_NYLIGT_lukket_post_er_stadig_i_den_aktive_visning(db):
    _opret("job-ny")
    _afgjort_for("job-ny", 1)
    assert "job-ny" in [p["id"] for p in db_inbox.liste_aktiv(bruger_id=BRUGER)]


def test_retention_fjerner_IKKE_en_post_der_stadig_gater(db):
    """Uanset alder. En åben post har ingen aldersgrænse her — kunne vinduet
    fjerne den, ville en blokering kunne skjule sig selv ved at blive gammel."""
    _opret("job-aaben")
    from datetime import UTC, datetime, timedelta
    gammel = (datetime.now(UTC) - timedelta(days=365)).isoformat()
    with db_inbox.connect() as c:
        c.execute("UPDATE inbox_items SET created_at = ? WHERE kilde_id = 'job-aaben'",
                  (gammel,))
    assert "job-aaben" in [p["id"] for p in db_inbox.liste_aktiv(bruger_id=BRUGER)]


def test_en_post_UDEN_lukke_tidspunkt_bevares(db):
    """Mangler tidsstemplet, må den ikke falde ud af vinduet ved et uheld."""
    _opret("job-intet-ts")
    with db_inbox.connect() as c:
        c.execute("UPDATE inbox_items SET status = ?, afgjort_at = '' "
                  "WHERE kilde_id = 'job-intet-ts'", (db_inbox.STATUS_DONE,))
    assert "job-intet-ts" in [p["id"] for p in db_inbox.liste_aktiv(bruger_id=BRUGER)]


def test_NUL_poster_uden_for_vinduet_lader_visningen_uaendret(db):
    for i in range(3):
        _opret(f"job-{i}")
    assert len(db_inbox.liste_aktiv(bruger_id=BRUGER)) == 3


def test_liste_aktiv_afviser_tom_bruger(db):
    _opret("job-x")
    assert db_inbox.liste_aktiv(bruger_id="") == []


# ── Kilden retter sin EGEN tekst (målt 5/10-2026) ───────────────────────────

def test_en_AABEN_post_faar_sin_tekst_rettet(db):
    """`opret_eller_hent` er `INSERT OR IGNORE`, så beskrivelsen blev skrevet ÉN
    gang og derefter FROSSET. Et levende tal i den — beslutnings-postens bånd og
    score — løj derfor fra det øjeblik det ændrede sig. Her måles at den kan
    rettes, og at svaret bærer den NYE tekst og ikke den gamle.
    """
    _opret("job-t", beskrivelse="[imperativ 33%] noget")
    r = db_inbox.opdater_beskrivelse(
        bruger_id=BRUGER, kilde_id="job-t", beskrivelse="[advisory 50%] noget")
    assert r["status"] == "ok", r
    assert r["post"]["beskrivelse"] == "[advisory 50%] noget"
    assert db_inbox.hent(bruger_id=BRUGER, kilde_id="job-t")["beskrivelse"] == \
        "[advisory 50%] noget"


def test_en_AFGJORT_post_faar_IKKE_ny_tekst(db):
    """`done` er udført arbejde, `afsluttet_af_kilde` betyder kilden er væk. Ny
    tekst ind i dem ville ændre en afsluttet historik — og `status = ?`-ledet i
    WHERE er det eneste der forhindrer det."""
    _opret("job-d", beskrivelse="gammel")
    with db_inbox.connect() as c:
        c.execute("UPDATE inbox_items SET status = ? WHERE kilde_id = 'job-d'",
                  (db_inbox.STATUS_DONE,))
    r = db_inbox.opdater_beskrivelse(
        bruger_id=BRUGER, kilde_id="job-d", beskrivelse="ny")
    assert r["status"] == "afgjort", r
    assert r["status_fundet"] == db_inbox.STATUS_DONE, r
    assert db_inbox.hent(bruger_id=BRUGER, kilde_id="job-d")["beskrivelse"] == "gammel"


def test_en_TOM_tekst_rydder_IKKE_beskrivelsen(db):
    """En kilde der et øjeblik ikke KENDER sin tekst må ikke kunne slette den
    eneste posten har."""
    _opret("job-e", beskrivelse="noget")
    r = db_inbox.opdater_beskrivelse(bruger_id=BRUGER, kilde_id="job-e", beskrivelse="")
    assert r["status"] == "allerede", r
    assert db_inbox.hent(bruger_id=BRUGER, kilde_id="job-e")["beskrivelse"] == "noget"


def test_UAENDRET_tekst_er_ikke_en_skrivning(db):
    """En kilde melder det samme hvert tick. Uden `beskrivelse != ?` ville hvert
    tick være en skrivning — og `uaendret` kunne ikke skelnes fra `ok`."""
    _opret("job-u", beskrivelse="samme")
    r = db_inbox.opdater_beskrivelse(
        bruger_id=BRUGER, kilde_id="job-u", beskrivelse="samme")
    assert r["status"] == "uaendret", r


def test_en_UKENDT_post_giver_ukendt_og_ikke_succes(db):
    """`ukendt` må aldrig komme ud som en succes: en kalder der læser «uaendret»
    om en post der ikke findes bygger på et fravær der ikke er der."""
    r = db_inbox.opdater_beskrivelse(
        bruger_id=BRUGER, kilde_id="findes-ikke", beskrivelse="x")
    assert r["status"] == "ukendt", r


# ── KOBLINGEN POST → RUN (12/11-2026) ────────────────────────────────────────
# `leveret_til_run_id` blev kun skrevet af `claim_high_for_run`, så feltet var
# tomt i alle 1.102 poster. Uden det kan udgiften til en vækning ikke findes.


def test_noter_leveret_til_run_binder_posten(db):
    db_inbox.opret_eller_hent(
        bruger_id=BRUGER, kildetype="wakeup", kilde_id="wake-bind1",
        session_id="chat-1",
    )

    r = db_inbox.noter_leveret_til_run(
        bruger_id=BRUGER, kilde_id="wake-bind1", run_id="visible-abc",
    )

    assert r["status"] == "ok", r
    post = db_inbox.hent(bruger_id=BRUGER, kilde_id="wake-bind1")
    assert post["leveret_til_run_id"] == "visible-abc"
    assert post["leveret_at"], "tidsstemplet skal sættes sammen med bindingen"
    assert post["session_id"] == "chat-1", \
        "postens egen samtale må ikke flyttes af et run der startede senere"


def test_noter_leveret_til_run_skriver_samtalen_kun_naar_den_mangler(db):
    db_inbox.opret_eller_hent(
        bruger_id=BRUGER, kildetype="wakeup", kilde_id="wake-bind2",
    )

    db_inbox.noter_leveret_til_run(
        bruger_id=BRUGER, kilde_id="wake-bind2", run_id="visible-def",
        session_id="chat-2",
    )

    post = db_inbox.hent(bruger_id=BRUGER, kilde_id="wake-bind2")
    assert post["session_id"] == "chat-2"
    assert post["status"] == db_inbox.STATUS_AABEN, \
        "en binding er et spor, ikke en afgørelse"


def test_noter_leveret_til_run_uden_post_svarer_ukendt(db):
    r = db_inbox.noter_leveret_til_run(
        bruger_id=BRUGER, kilde_id="findes-ikke", run_id="visible-xyz",
    )
    assert r["status"] == "ukendt", r


def test_forbrug_uden_costs_tabel_er_IKKE_kendt(db):
    """En læsefejl må ikke se ud som nul forbrug — så er loftet blindt."""
    r = db_inbox.vaeknings_forbrug_siden(
        bruger_id=BRUGER, siden_iso="2020-01-01T00:00:00+00:00",
    )
    assert r["usd_kendt"] is False, r
    assert r["usd"] == 0.0


# ── Forpligtende poster fejes aldrig af alder alene (spec 22/12-2026, 3.4) ────────────────────

@pytest.mark.parametrize("kildetype", ["nexus", "digest", "vaekning", "scheduled", "worktree_decision", "wakeup", "routine_event"])
def test_fejeren_lukker_aldrig_en_forpligtende_post_selv_efter_den_er_vist(db, kildetype):
    """Efter at «vist» igen kan stemples ville fejeren ellers droppe ALLE ikke-gatende poster 6 timer efter visning."""
    _opret(f"foerpl-{kildetype}", kildetype=kildetype, kraever_handling=False)
    with db_inbox.connect() as c:
        c.execute("UPDATE inbox_items SET vist_at = ? WHERE kilde_id = ?", (_i(-48 * 3600), f"foerpl-{kildetype}"))
    assert db_inbox.luk_forældede_informerende()["opryddet"] == 0
    assert db_inbox.hent(bruger_id=BRUGER, kilde_id=f"foerpl-{kildetype}")["status"] == db_inbox.STATUS_AABEN


def test_ren_observation_uden_disposition_bevares_efter_visning(db):
    _opret("obs-run-closure", kildetype="run_closure", kraever_handling=False)
    with db_inbox.connect() as c:
        c.execute("UPDATE inbox_items SET vist_at = ? WHERE kilde_id = ?", (_i(-48 * 3600), "obs-run-closure"))
    assert db_inbox.luk_forældede_informerende()["opryddet"] == 0


def test_ukendt_fremtidig_type_falder_ikke_gennem_en_denylist(db):
    _opret("future-1", kildetype="future_obligation", kraever_handling=False)
    with db_inbox.connect() as c:
        c.execute("UPDATE inbox_items SET vist_at = ? WHERE kilde_id = ?",
                  (_i(-48 * 3600), "future-1"))
    assert db_inbox.luk_forældede_informerende()["opryddet"] == 0
    assert db_inbox.hent(bruger_id=BRUGER, kilde_id="future-1")["status"] == db_inbox.STATUS_AABEN


def test_scoped_open_index_tracks_rebinding_and_closed_items(db):
    _opret("a", session_id="s")
    _opret("b", session_id="other")
    with sqlite3.connect(db) as con:
        query = ("SELECT * FROM inbox_items WHERE bruger_id IN (?) "
                 "AND status='aaben' AND session_id=? ORDER BY id")
        args = (BRUGER, "s")
        plan = list(con.execute("EXPLAIN QUERY PLAN " + query, args))
        assert any("idx_inbox_open_session" in r[-1] for r in plan)
        con.row_factory = sqlite3.Row
        assert [r["kilde_id"] for r in con.execute(query, args)] == ["a"]
        con.execute("UPDATE inbox_items SET status='done' WHERE kilde_id='a'")
        con.execute("UPDATE inbox_items SET session_id='s' WHERE kilde_id='b'")
        assert [r["kilde_id"] for r in con.execute(query, args)] == ["b"]
