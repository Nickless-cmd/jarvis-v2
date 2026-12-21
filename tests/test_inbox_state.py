"""Proveniens og bogføring for indbakken — Opgave 1 og 3.

Testene kører mod en RIGTIG sqlite. Skemaet, `UNIQUE`-betingelsen og de atomare
`UPDATE ... WHERE status = 'aaben'` ER det der skal måles her, og en fake
forbindelse der svarer det samme uanset forespørgslen kan ikke se nogen af dem.
Det kostede en runde samme dag på en anden fil.
"""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from unittest.mock import patch

import pytest

from core.runtime import db_inbox
from core.services import inbox_state

# Bruger-id'erne her er OPDIGTEDE. Husstandens rigtige id'er (discord-snowflakes)
# hører ikke i repoet.
BJORN = "bjorn"
ANDEN = "en-anden-bruger"
OWNER = "owner"  # rev3: det kanoniske, autentificerede bruger-id i `world`-fixturen


@pytest.fixture
def bundet(world, monkeypatch):
    """Rev3-opsætning: autentificeret owner-scope + bundne poster.

    Beslutninger (`done`/`drop`) kræver et friskt autentificeret scope OG en
    bunden række; ubundne legacy-rækker er altid `denied`. Mønstret er det samme
    som i `test_inbox_tools.py` / `test_inbox_decision_scope.py`: `world` seeder
    users-rækkerne, `canonical_owner` patches til identitet, og
    `self_wakeup`-kilden erstattes af en optager (`closed`) så vi måler
    INDBAKKENS kontrakt og ikke kildens (den har egne tests).
    """
    from core.identity.workspace_context import set_context, reset_context
    from core.services import inbox_binding, inbox_source_adapters

    monkeypatch.setattr(inbox_binding, "canonical_owner", lambda v: str(v or "").strip())
    aegte = inbox_source_adapters.adapter
    monkeypatch.setattr(inbox_source_adapters, "adapter",
                        lambda kind: None if kind == "self_wakeup" else aegte(kind))
    closed: list[str] = []
    monkeypatch.setattr(inbox_state, "_luk_kilden",
                        lambda post: closed.append(post["kilde_id"]) or {"status": "ok"})
    token = set_context(workspace_name="owner", user_id="owner", role="owner",
                        session_id=world[3])
    yield world, closed
    reset_context(token)


def _bundet_post(world, source="src-1", occurrence="1", kind="self_wakeup"):
    """Én bunden post i owner-hjemmet (code-sessionen)."""
    auth = world[-1](kind, sid=world[3], source=source, occurrence=occurrence)
    return register(world, auth)["post"]


def _saet_raekke(world, post_id, **felter):
    """Sæt kolonner direkte på en bunden række (kun til test-opsætning).

    Rev3 opretter bundne rækker uden `kraever_handling`/`bloker`; tests der måler
    gate- og nulstillings-adfærd skal selv sætte dem.
    """
    sæt = ", ".join(f"{k}=?" for k in felter)
    with world[1].connect() as k:
        k.execute(f"UPDATE inbox_items SET {sæt} WHERE bruger_id=? AND kilde_id=?",
                  (*felter.values(), OWNER, post_id))


@pytest.fixture
def inbox_db(monkeypatch, tmp_path, ejeren_er_bjorn):
    """Rigtig sqlite i tmp_path, og skema-flaget nulstillet per test.

    `_skema_klar` er en MODUL-konstant. Uden nulstillingen ville test nr. 2 tro
    at skemaet fandtes i sin egen, nye fil — og så fejler den på en manglende
    tabel af en grund der intet har med dens emne at gøre. Modul-tilstand der
    overlever mellem tests er en målt fælde i dette hus.
    """
    sti = tmp_path / "inbox.db"

    @contextmanager
    def _connect():
        k = sqlite3.connect(sti)
        k.row_factory = sqlite3.Row
        try:
            yield k
            k.commit()
        finally:
            k.close()

    import core.runtime.db_core as _core
    # Importer FØR `_core.connect` patches: `db_agent_contract`/`db_agent_runtime`
    # binder `connect` ved import (`from core.runtime.db_core import connect`).
    # Sker importen efter patchen, binder de `_connect` — og monkeypatch'ens
    # tilbagerulning gendanner netop den værdi, så næste fil arver en
    # contextmanager hvor den forventer en rå forbindelse.
    import core.runtime.db_agent_contract as _ac
    import core.runtime.db_agent_runtime as _ar

    _aegte_connect = _core.connect
    monkeypatch.setattr(_core, "connect", _connect)
    monkeypatch.setattr(db_inbox, "connect", _connect)
    monkeypatch.setattr(db_inbox, "_skema_klar", False)
    # Bind de to modulers kopi eksplicit til den ægte funktion, så tilbagerulningen
    # gendanner den ægte funktion (ikke contextmanageren) for næste fil.
    monkeypatch.setattr(_ac, "connect", _aegte_connect)
    monkeypatch.setattr(_ar, "connect", _aegte_connect)
    # `_ENSURED` husker `str(db_core.DB_PATH)` fra den forrige test; står nøglen
    # der, springer `_conn()` skema-opsætningen over. Samme fælde som `_skema_klar`.
    monkeypatch.setattr(_ac, "_ENSURED", set())
    return sti


@contextmanager
def _som_bjorn(run_id: str = "visible-abc123"):
    """Simulér en ægte, autentificeret tur: owner-rolle og et LEVENDE run.

    Begge dele er nødvendige. Uden det levende run er et kalder-leveret run-id
    bare en påstand; uden den autentificerede principal ved vi ikke hvem
    posten er for.
    """
    from core.identity import workspace_context as wc
    with patch.object(wc, "current_user_id", return_value=BJORN), \
         patch("core.services.session_context_resolve.aktivt_run_id",
               return_value=run_id):
        yield


# ── Opgave 1, trin 1: spoofing ──────────────────────────────────────────────

def test_huset_kan_ikke_spoofe_jarvis_ejerskab(inbox_db):
    """Et kalder-valgt ejerflag er ikke proveniens.

    Spec'ens egen test. Her er den vigtig fordi den er den ENESTE vej gaten kan
    omgås: kunne en daemon sætte `paastaaet_ejer="jarvis"`, ville huset kunne
    kræve — og hele skrive-kontrakten («huset kan informere, men ikke kræve»)
    var uden virkning.
    """
    r = inbox_state.registrer_kilde(
        bruger_id=BJORN, kildetype="daemon", kilde_id="morgenbrief-1",
        oprettende_run_id="", paastaaet_ejer="jarvis")
    assert r["status"] == "ok"
    assert r["post"]["kraever_handling"] is False
    assert r["post"]["verificeret_ejer"] == inbox_state.EJER_UKENDT, \
        "et paastaaet ejerskab blev taget for et bevis"


# ── Informerende poster der ikke er opgaver (14/10-2026) ────────────────────

def test_en_beslutnings_post_efterlader_INGEN_aaben_post(inbox_db):
    """En beslutning er ikke et stykke arbejde der venter.

    Målt 14/10-2026: fem beslutnings-poster stod åbne 1-3 dage (id 2424, 2436,
    2487, 2552, 2660) indtil manuel `inbox_drop`. De lever i `dec_*`-registret
    og vises i BESLUTNINGER-sektionen; spejlingen til `inbox_items` må bevare
    sporet uden at påstå at der venter en opgave.
    """
    r = inbox_state.registrer_kilde(
        bruger_id=BJORN, kildetype="decision", kilde_id="dec-1",
        beskrivelse="[imperativ 33%] undgaa X",
        afsluttet_ved_registrering=True)
    assert r["status"] == "ok"
    assert r["post"]["status"] == db_inbox.STATUS_DONE, \
        "posten stod aaben — den ville vokse i «N aabne poster» for evigt"


def test_den_afsluttede_post_GENAABNES_ikke_ved_naeste_registrering(inbox_db):
    """`done` — ikke `drop` — og det er hele pointen.

    `drop` står i `GENAABNING_STATUSSER`, så en droppet post ville blive
    genåbnet ved næste registrering (gaten kalder denne vej hver runde), og den
    falske opgave ville være tilbage. `done` er terminal.
    """
    for _ in range(2):
        r = inbox_state.registrer_kilde(
            bruger_id=BJORN, kildetype="decision", kilde_id="dec-2",
            beskrivelse="[advisory 10%] undgaa Y",
            afsluttet_ved_registrering=True)
    assert r["post"]["status"] == db_inbox.STATUS_DONE


def test_UDEN_flaget_staar_posten_stadig_aaben(inbox_db):
    """Modprøven: flaget må ikke ændre adfærden for alle andre kilder.

    En `daemon`-post er husets og skal stadig kunne ses som åben indtil nogen
    kvitterer den.
    """
    r = inbox_state.registrer_kilde(
        bruger_id=BJORN, kildetype="daemon", kilde_id="daemon-1")
    assert r["post"]["status"] == db_inbox.STATUS_AABEN


def test_et_run_id_der_IKKE_koerer_er_ikke_proveniens(inbox_db):
    """Den anden halvdel af samme spoofing: ret format, forkert run.

    Uden dette led kunne en kalder sende et plausibelt `visible-…`-id og blive
    troet. Beviset er at run'et KØRER, ikke at strengen ser rigtig ud.
    """
    from core.identity import workspace_context as wc
    with patch.object(wc, "current_user_id", return_value=BJORN), \
         patch("core.services.session_context_resolve.aktivt_run_id",
               return_value="visible-det-rigtige"):
        r = inbox_state.registrer_kilde(
            bruger_id=BJORN, kildetype="wakeup", kilde_id="wake-49b89a51de",
            oprettende_run_id="visible-noget-jeg-fandt-paa")
    assert r["post"]["kraever_handling"] is False
    assert r["post"]["verificeret_ejer"] == inbox_state.EJER_UKENDT


def test_hans_EGEN_vaekning_i_et_levende_run_MAA_gate(inbox_db):
    """Modprøven. Uden den kunne alt ovenstående bestås af en implementering
    der bare svarede «ukendt» til alt — en gate der aldrig gater er
    `built_but_not_connected`, og det er husets hyppigste fejl."""
    with _som_bjorn():
        r = inbox_state.registrer_kilde(
            bruger_id=BJORN, kildetype="wakeup", kilde_id="wake-49b89a51de",
            oprettende_run_id="visible-abc123", beskrivelse="foelg op paa brief")
    assert r["post"]["verificeret_ejer"] == inbox_state.EJER_JARVIS
    assert r["post"]["kraever_handling"] is True


def test_en_UBUNDET_standardkontekst_gater_ikke(inbox_db):
    """Scripts, daemoner og tests kører med `_DEFAULT_STATE`: tomt bruger-id og
    TOM rolle. Faldt den igennem som ejer, kunne enhver baggrundsproces gate —
    og `workspace_name` er «bjorn» som standard, så fælden er let at gå i."""
    with patch("core.services.session_context_resolve.aktivt_run_id",
               return_value="visible-abc123"):
        r = inbox_state.registrer_kilde(
            bruger_id=BJORN, kildetype="job", kilde_id="job-bglj7",
            oprettende_run_id="visible-abc123")
    assert r["post"]["verificeret_ejer"] == inbox_state.EJER_UKENDT
    assert r["post"]["kraever_handling"] is False


def test_recurring_gater_ikke_selv_i_hans_eget_run(inbox_db):
    """Spec'ens tabel: recurring/heartbeat/daemoner må oprette, ikke kræve.
    Kildetypen er en SELVSTÆNDIG spærre ved siden af proveniensen — ellers
    ville Michelles morgenbrief kunne blokere en mutation hver dag."""
    with _som_bjorn():
        r = inbox_state.registrer_kilde(
            bruger_id=BJORN, kildetype="recurring", kilde_id="rec-67e42",
            oprettende_run_id="visible-abc123")
    assert r["post"]["verificeret_ejer"] == inbox_state.EJER_JARVIS
    assert r["post"]["kraever_handling"] is False, \
        "en recurring-post gater — huset kan nu kraeve"


def test_huset_kan_maerke_sig_selv_som_huset(inbox_db):
    """`paastaaet_ejer` kan ikke LØFTE en post, men den kan mærke den ned, så
    visningen kan vise `[huset]` frem for `[ukendt]`."""
    r = inbox_state.registrer_kilde(
        bruger_id=BJORN, kildetype="daemon", kilde_id="d-1",
        paastaaet_ejer="huset")
    assert r["post"]["verificeret_ejer"] == inbox_state.EJER_HUSET
    assert r["post"]["kraever_handling"] is False


def test_kilde_ejer_kan_MAERKE_men_aldrig_LOEFTE_til_gating(inbox_db):
    """Kildens EGEN ejer må flytte etiketten — ikke evnen til at nægte.

    Målt 4/10-2026: beslutnings-posterne blev mærket `huset`, fordi de skrives
    fra en baggrundsvej uden et levende run. Mærket beskriver SKRIVEREN, ikke
    hvem forpligtelsen tilhører — og det fik mig til at aflæse min EGEN
    beslutning som husets og afvise den over for Bjørn. Beslutningen er min:
    `behavioral_decisions.created_by` står `jarvis` i 79 af 80 rækker.

    Grænsen er kildetypen, og den ER sikkerheden: `kilde_ejer` accepteres kun
    for typer der ikke kan gate. Uden den kunne et `kilde_ejer="jarvis"` på en
    `job`-post både mærke OG låse, og skrive-kontrakten («huset kan informere,
    men ikke kræve») var omgået ad en ny vej — bare med et andet parameter-navn.
    """
    # (1) Ikke-gatende kildetype: etiketten følger kilden.
    r = inbox_state.registrer_kilde(
        bruger_id=BJORN, kildetype="decision", kilde_id="dec-1",
        kilde_ejer="jarvis")
    assert r["post"]["verificeret_ejer"] == inbox_state.EJER_JARVIS, \
        "kildens egen ejer naaede ikke frem til etiketten"
    assert r["post"]["kraever_handling"] is False, \
        "en beslutnings-post fik lov at gate — den har sin egen eskalering"

    # (2) GATENDE kildetype: samme parameter må IKKE løfte den.
    r2 = inbox_state.registrer_kilde(
        bruger_id=BJORN, kildetype="job", kilde_id="job-1",
        kilde_ejer="jarvis")
    assert r2["post"]["verificeret_ejer"] == inbox_state.EJER_UKENDT, \
        "kildens egen ejer løftede en post der kan gate"
    assert r2["post"]["kraever_handling"] is False


# ── Opgave 1, trin 4: idempotens, genstart, anden bruger ────────────────────

def test_genregistrering_nulstiller_IKKE_paamindelser_eller_afgoerelse(inbox_db):
    """Hele grunden til en egen tabel. `session_inbox.flush_session` sætter
    `delivered`, hvorefter posten forsvinder fra køen — men «leveret» er ikke
    «afgjort». En genlevering må ikke nulstille noget."""
    with _som_bjorn():
        inbox_state.registrer_kilde(bruger_id=BJORN, kildetype="wakeup",
                                    kilde_id="wake-1", oprettende_run_id="visible-abc123")
    db_inbox.noter_paamindelse(bruger_id=BJORN, kilde_id="wake-1", tur="t1")
    db_inbox.noter_paamindelse(bruger_id=BJORN, kilde_id="wake-1", tur="t2")
    with _som_bjorn():
        igen = inbox_state.registrer_kilde(bruger_id=BJORN, kildetype="wakeup",
                                           kilde_id="wake-1",
                                           oprettende_run_id="visible-abc123")
    assert igen["post"]["paamindelser"] == 2, "genlevering nulstillede taelleren"
    assert igen["post"]["status"] == db_inbox.STATUS_AABEN


def test_en_AFGJORT_post_genaabnes_ikke_af_en_genlevering(inbox_db):
    with _som_bjorn():
        inbox_state.registrer_kilde(bruger_id=BJORN, kildetype="job",
                                    kilde_id="job-1", oprettende_run_id="visible-abc123")
    db_inbox.afgoer(bruger_id=BJORN, kilde_id="job-1",
                    ny_status=db_inbox.STATUS_DROP, grund="ikke relevant")
    with _som_bjorn():
        igen = inbox_state.registrer_kilde(bruger_id=BJORN, kildetype="job",
                                           kilde_id="job-1",
                                           oprettende_run_id="visible-abc123")
    assert igen["post"]["status"] == db_inbox.STATUS_DROP
    assert igen["post"]["kraever_handling"] is False


def test_en_anden_brugers_post_er_IKKE_min(inbox_db):
    """Samme kilde-id for to brugere er to forskellige poster. `UNIQUE` er på
    (bruger, kildetype, kilde_id) netop derfor — husstanden har flere brugere,
    og de andres workspaces er krypterede."""
    with _som_bjorn():
        inbox_state.registrer_kilde(bruger_id=BJORN, kildetype="wakeup",
                                    kilde_id="wake-delt", oprettende_run_id="visible-abc123")
    inbox_state.registrer_kilde(bruger_id=ANDEN, kildetype="wakeup",
                                kilde_id="wake-delt")
    assert db_inbox.hent(bruger_id=BJORN, kilde_id="wake-delt")["kraever_handling"] is True
    assert db_inbox.hent(bruger_id=ANDEN, kilde_id="wake-delt")["kraever_handling"] is False
    assert [p["bruger_id"] for p in db_inbox.liste(bruger_id=BJORN)] == [BJORN]


def test_TOM_bruger_lister_ingenting(inbox_db):
    """`list_pending_for_current_user()` læser ALLE ved tom kontekst, og
    `list_wakeups()` er global. Det er den fælde denne test lukker: en tom
    bruger må give en tom liste, aldrig alles."""
    with _som_bjorn():
        inbox_state.registrer_kilde(bruger_id=BJORN, kildetype="wakeup",
                                    kilde_id="wake-x", oprettende_run_id="visible-abc123")
    assert db_inbox.liste(bruger_id="") == []
    assert db_inbox.hent(bruger_id="", kilde_id="wake-x") is None


def test_scout_result_lander_durabelt_uden_at_gate(inbox_db):
    from core.services.scout_inbox_delivery import record_scout_completion
    from core.services.inbox_view import byg_indbakke

    surface = {
        "agent_id": "agent-scout-1", "role": "researcher",
        "tool_policy": "read-only-runtime", "status": "completed",
        "goal": "Find en kilde om streaming",
        "context": {"user_id": BJORN},
        "latest_run": {"run_id": "agent-run-1", "status": "completed",
                       "output_summary": "Fandt kilde i dokumentationen."},
    }
    assert record_scout_completion(surface) is True
    assert record_scout_completion(surface) is True
    poster = [p for p in db_inbox.liste(bruger_id=BJORN)
              if p["kildetype"] == "agent_result"]
    assert len(poster) == 1
    assert poster[0]["kraever_handling"] is False
    assert poster[0]["verificeret_ejer"] == inbox_state.EJER_JARVIS
    view = byg_indbakke(BJORN)
    # 1/12-2026: `agent_result` står i `IKKE_GATENDE_KILDETYPER`, så posten kan
    # aldrig nægte en mutation. Den hører derfor i orienteringen — før stod den
    # under «VENTER PÅ DIG», hvor overskriften påstod at nogen ventede på svar.
    # Kravet her er det SAMME som før: posten skal lande durabelt og kunne
    # lukkes. Det er sektionen der flyttede, ikke kontrakten.
    # This legacy producer recorded only an owner label, no verified session
    # or result mandate. Preserve the durable receipt, but never disclose it
    # through a current-session view until its adapter supplies that proof.
    assert view["status"] == "unknown"
    assert view["orientering"] == [] and view["venter_paa_dig"] == []
    assert db_inbox.hent(bruger_id=BJORN, kilde_id=poster[0]["id"])["status"] == "aaben"
    # FORVENTNING ÆNDRET I REV3: `agent_result` kvitteres via `inbox_ack`, og en
    # ubunden legacy-række kan slet ikke afgøres af `done` (denied, uændret).
    assert inbox_state.done(BJORN, poster[0]["kilde_id"])["status"] == "denied"
    assert db_inbox.hent(bruger_id=BJORN, kilde_id=poster[0]["id"])["status"] == "aaben"


def test_scout_result_uden_bruger_id_leveres_ikke_til_andre(inbox_db):
    from core.services.scout_inbox_delivery import record_scout_completion

    surface = {
        "agent_id": "agent-scout-2", "role": "researcher",
        "tool_policy": "read-only-runtime", "status": "failed",
        "latest_run": {"run_id": "agent-run-2", "status": "failed"},
        "context": {},
    }
    assert record_scout_completion(surface) is False
    assert db_inbox.liste(bruger_id=BJORN) == []


def test_en_GENSTART_bevarer_taeller_og_afgoerelse(inbox_db):
    """Tælleren er durabel i SQLite, ikke i en proces. En volatil tæller
    nulstillede sig ved en genstart, og påmindelsen kom aldrig — derfor måles
    det her ved at smide modul-tilstanden væk og læse igen."""
    with _som_bjorn():
        inbox_state.registrer_kilde(bruger_id=BJORN, kildetype="wakeup",
                                    kilde_id="wake-g", oprettende_run_id="visible-abc123")
    db_inbox.noter_paamindelse(bruger_id=BJORN, kilde_id="wake-g", tur="t1")
    db_inbox._skema_klar = False          # «ny proces»
    p = db_inbox.hent(bruger_id=BJORN, kilde_id="wake-g")
    assert p["paamindelser"] == 1 and p["status"] == db_inbox.STATUS_AABEN


def test_samme_tur_taeller_EN_gang(inbox_db):
    """Trin 1 må ikke fyre i hver runde. Uden tur-nøglen kunne én tur tælle sig
    op til tærsklen alene og springe hele den høflige anmodning over — præcis
    den støj R2 blev kritiseret for."""
    with _som_bjorn():
        inbox_state.registrer_kilde(bruger_id=BJORN, kildetype="wakeup",
                                    kilde_id="wake-t", oprettende_run_id="visible-abc123")
    a = db_inbox.noter_paamindelse(bruger_id=BJORN, kilde_id="wake-t", tur="t1")
    b = db_inbox.noter_paamindelse(bruger_id=BJORN, kilde_id="wake-t", tur="t1")
    c = db_inbox.noter_paamindelse(bruger_id=BJORN, kilde_id="wake-t", tur="t2")
    assert a["paamindelser"] == 1
    assert b == {"status": "samme_tur", "id": "wake-t", "paamindelser": 1}
    assert c["paamindelser"] == 2


def test_output_bytes_NULL_og_NUL_er_ikke_det_samme(inbox_db):
    """`0 B` er en ægte tom fil; `None` er «filen er væk». Mappes de sammen,
    kan visningen ikke skelne dem, og så står «0 B» hvor der burde stå at
    artefaktet er forsvundet."""
    inbox_state.registrer_kilde(bruger_id=BJORN, kildetype="job", kilde_id="j-tom",
                                output_sti="a.output", output_bytes=0)
    inbox_state.registrer_kilde(bruger_id=BJORN, kildetype="job", kilde_id="j-vaek",
                                output_sti="b.output", output_bytes=None)
    assert db_inbox.hent(bruger_id=BJORN, kilde_id="j-tom")["output_bytes"] == 0
    assert db_inbox.hent(bruger_id=BJORN, kilde_id="j-vaek")["output_bytes"] is None


def test_manglende_felter_giver_en_TYPET_fejl_ikke_en_undtagelse(inbox_db):
    for kwargs in ({"bruger_id": "", "kildetype": "wakeup", "kilde_id": "w"},
                   {"bruger_id": BJORN, "kildetype": "", "kilde_id": "w"},
                   {"bruger_id": BJORN, "kildetype": "wakeup", "kilde_id": ""}):
        r = inbox_state.registrer_kilde(**kwargs)
        assert r["status"] == "fejl", f"{kwargs} slap igennem"
        assert "error" in r


# ── Opgave 3: bogføringen ───────────────────────────────────────────────────

def test_done_paa_en_vaekning_markerer_den_brugt(bundet):
    """`done` skal ramme KILDENS egen kvittering, med den bundne rækkes id intakt.

    Målt dengang: stripper `done` id-præfikset, fejler opslaget i
    `self_wakeup` («wakeup not found») og posten blev kvitteret uden at
    vækningen blev brugt.

    Rev3: kilden lukkes ud fra den BUNDNE række (kildetype `self_wakeup` fra
    bindingen — aldrig fra et id-præfiks), og kvitteringen kører før rækken
    committes. Her erstattes selve kilde-kaldet af en optager.
    """
    world, closed = bundet
    post = _bundet_post(world, source="wake-49b89a51de")
    r = inbox_state.done(OWNER, post["kilde_id"])
    assert r == {"status": "ok", "type": "self_wakeup", "id": post["kilde_id"]}
    assert closed == [post["kilde_id"]], "kilden blev ikke kvitteret med den bundne raekke"
    assert world[1].hent(bruger_id=OWNER,
                         kilde_id=post["kilde_id"])["status"] == db_inbox.STATUS_DONE


def test_et_UKENDT_id_melder_ikke_succes(bundet):
    """Husets hyppigste fejlform: et «ok» på et id der ikke findes ville
    frigive gaten uden at lukke noget.

    Rev3: et ukendt id er `denied` (ikke `ukendt`) — afgørelsen kan ikke skelne
    «findes ikke» fra «ikke din», og det er med vilje (ingen eksistens-orakel).
    """
    world, closed = bundet
    forventet = {"status": "denied", "id": "findes-ikke", "reason": "denied",
                 "error": "decision denied"}
    assert inbox_state.done(OWNER, "findes-ikke") == forventet
    assert inbox_state.drop(OWNER, "findes-ikke", "fordi") == forventet
    assert world[1].liste(bruger_id=OWNER, kun_aabne=False) == []
    assert closed == []


def test_en_anden_brugers_id_afvises(bundet):
    world, closed = bundet
    post = _bundet_post(world)
    assert inbox_state.done(ANDEN, post["kilde_id"])["status"] == "denied"
    assert world[1].hent(bruger_id=OWNER, kilde_id=post["kilde_id"])["status"] == \
        db_inbox.STATUS_AABEN
    assert closed == [], "en anden brugers kald naaede kilden"


def test_gentaget_done_giver_SAMME_afgoerelse(bundet):
    world, closed = bundet
    post = _bundet_post(world)
    a = inbox_state.done(OWNER, post["kilde_id"])
    b = inbox_state.done(OWNER, post["kilde_id"])
    assert a["status"] == "ok" and b["status"] == "ok"
    assert b.get("allerede") == db_inbox.STATUS_DONE
    assert closed == [post["kilde_id"]], "kilden blev kvitteret mere end een gang"


def test_en_kilde_der_FEJLER_lukker_ikke_posten(bundet, monkeypatch):
    """Kilden FANGER sine egne fejl og returnerer dem som en værdi. Et `except`
    omkring kaldet rammes derfor aldrig; fejlen skal læses af svaret. Gjorde vi
    ikke det, blev en fejlet kvittering en lukket post.

    Rev3: en uafklaret kildefejl parkerer posten til afstemning
    (`needs_reconcile`) i stedet for at lade den stå frit åben.
    """
    world, closed = bundet
    post = _bundet_post(world)
    monkeypatch.setattr(inbox_state, "_luk_kilden",
                        lambda p: {"status": "error", "error": "wakeup not found"})
    r = inbox_state.done(OWNER, post["kilde_id"])
    assert r["status"] == "fejl"
    assert r["reason"] == "needs_reconcile"
    assert "not found" in r["error"]
    assert world[1].hent(bruger_id=OWNER, kilde_id=post["kilde_id"])["status"] != \
        db_inbox.STATUS_DONE, "posten blev lukket skoent kilden fejlede"


def test_drop_STOPPER_IKKE_et_job(bundet):
    """Annullering er en selvstændig mutation med egne tilladelser. Skjultes
    den bag `drop`, ville en afvisning blive et stop uden at nogen bad om det.

    Rev3: en bunden post har en kilde-type (ikke `job`), men kontrakten er den
    samme — `drop` rører hverken baggrundsjobs eller kildens kvittering.
    """
    world, closed = bundet
    post = _bundet_post(world)
    import core.services.background_jobs as bj
    kaldt: list[tuple] = []
    for navn in ("stop", "stop_job", "dræb", "kill"):
        if hasattr(bj, navn):
            with patch.object(bj, navn,
                              side_effect=lambda *a, **k: kaldt.append((a, k))):
                r = inbox_state.drop(OWNER, post["kilde_id"], "ikke relevant laengere")
            break
    else:
        r = inbox_state.drop(OWNER, post["kilde_id"], "ikke relevant laengere")
    assert r["status"] == "ok", r
    assert kaldt == [], f"drop stoppede jobbet: {kaldt}"
    assert closed == [], "drop kvitterede kilden som var det en done"
    assert world[1].hent(bruger_id=OWNER, kilde_id=post["kilde_id"])["status"] == \
        db_inbox.STATUS_DROP


def test_drop_UDEN_begrundelse_afvises(inbox_db):
    """En afvisning uden grund kan ikke efterprøves bagefter, og Opgave 7 skal
    kunne skelne `drop` med årsag fra `released` uden."""
    with _som_bjorn():
        inbox_state.registrer_kilde(bruger_id=BJORN, kildetype="job", kilde_id="job-u",
                                    oprettende_run_id="visible-abc123")
    assert inbox_state.drop(BJORN, "job-u", "   ")["status"] == "fejl"
    assert db_inbox.hent(bruger_id=BJORN, kilde_id="job-u")["status"] == \
        db_inbox.STATUS_AABEN


def test_afgoerelsen_fjerner_kraever_handling(bundet):
    """Frigivelsen skal ske i SAMME greb. Blev `kraever_handling` stående, ville
    en død post blokere videre — netop fejlen i spec'ens Opgave 9 kant nr. 5.

    Rev3: bundne poster oprettes med `kraever_handling=False`, så flaget sættes
    her direkte i rækken for at kunne måle at afgørelsen nulstiller det.
    """
    world, closed = bundet
    post = _bundet_post(world)
    _saet_raekke(world, post["kilde_id"], kraever_handling=1)
    assert world[1].hent(bruger_id=OWNER, kilde_id=post["kilde_id"])["kraever_handling"] is True
    assert inbox_state.drop(OWNER, post["kilde_id"], "nej tak")["status"] == "ok"
    assert world[1].hent(bruger_id=OWNER, kilde_id=post["kilde_id"])["kraever_handling"] is False


def test_afgoer_afviser_en_IKKE_terminal_status(inbox_db):
    """`afgoer` er terminal-only. Kunne den sætte «aaben», ville en afgjort
    post kunne genåbnes udenom `registrer_kilde`s idempotens."""
    inbox_state.registrer_kilde(bruger_id=BJORN, kildetype="job", kilde_id="job-t")
    r = db_inbox.afgoer(bruger_id=BJORN, kilde_id="job-t",
                        ny_status=db_inbox.STATUS_AABEN, grund="")
    assert r["status"] == "fejl"


def test_en_ANDEN_autentificeret_bruger_kan_ikke_gate_for_bjorn(inbox_db):
    """Den ægte multi-bruger-spoof, og den eneste anden vagt om brugertjekket.

    Mutations-prøven afslørede hullet: fjernede jeg brugertjekket helt, faldt
    kun ÉN test — den om den ubundne standardkontekst. Begge spoof-testene
    ovenfor overlevede, fordi de bliver fanget af run-tjekket i stedet. Et led
    med én vagt er et led der kan forsvinde næsten tavst.

    Her er run'et ægte og levende; det er KUN brugeren der er en anden. Slap
    den igennem, kunne et husstandsmedlem oprette en post der blokerer Bjørns
    Jarvis — og de andres workspaces er krypterede netop for at det ikke kan ske.
    """
    from core.identity import workspace_context as wc
    with patch.object(wc, "current_user_id", return_value=ANDEN), \
         patch("core.services.session_context_resolve.aktivt_run_id",
               return_value="visible-abc123"):
        r = inbox_state.registrer_kilde(
            bruger_id=BJORN, kildetype="wakeup", kilde_id="wake-spoof",
            oprettende_run_id="visible-abc123")
    assert r["post"]["verificeret_ejer"] == inbox_state.EJER_UKENDT
    assert r["post"]["kraever_handling"] is False


def test_owner_UDEN_bruger_id_gater_kun_for_sit_EGET_workspace(inbox_db):
    """Ejerens vej ind: tomt bruger-id i tokenet, men rollen er `owner`.

    Den vej er nødvendig — 882 af 4.462 beskeder på to døgn bar tomt bruger-id,
    så en owner-session uden id er en ægte, levende tilstand. Men den må kun
    gælde DET workspace konteksten peger på, ellers er «owner» en nøgle til
    alle brugeres indbakker.
    """
    from core.identity import workspace_context as wc
    with patch.object(wc, "current_user_id", return_value=""), \
         patch.object(wc, "current_role", return_value="owner"), \
         patch.object(wc, "current_workspace_name", return_value=BJORN), \
         patch("core.services.session_context_resolve.aktivt_run_id",
               return_value="visible-abc123"):
        mit = inbox_state.registrer_kilde(
            bruger_id=BJORN, kildetype="wakeup", kilde_id="wake-eget",
            oprettende_run_id="visible-abc123")
        andens = inbox_state.registrer_kilde(
            bruger_id=ANDEN, kildetype="wakeup", kilde_id="wake-andens",
            oprettende_run_id="visible-abc123")
    assert mit["post"]["kraever_handling"] is True
    assert andens["post"]["kraever_handling"] is False, \
        "owner-rollen gatede i en ANDEN brugers navn"


# ── Den manglende skriver (Opgave 1's oprettelsespunkt) ─────────────────────

def test_schedule_self_wakeup_REGISTRERER_i_indbakken(bundet, monkeypatch):
    """Uden dette kald var indbakken korrekt og TOM: hele kæden — visning, gate,
    værktøjer — virker upåklageligt på nul rækker. Det er husets hyppigste fejl.

    Rev3: oprettelsespunktet registrerer gennem `wake_gateway` (ÉN bunden
    projektion pr. forekomst; ingen legacy-skrivning via `registrer_kilde`).
    Rækken er en `vaekning`-post bundet til bookingens autentificerede scope og
    gater ikke af sig selv (`kraever_handling=False`).
    """
    from core.services import inbox_source_adapters as adapters
    from core.services import self_wakeup, self_wakeup_inbox_adapter as sw_adapter
    world, _closed = bundet
    # Bookingen skal bindes af den ÆGTE self_wakeup-adapter (fixturen nulstiller
    # den for at kunne optage kilde-kvitteringer i de øvrige tests).
    ellers = adapters.resolver
    monkeypatch.setattr(adapters, "resolver", lambda kind: sw_adapter.resolve
                        if kind == sw_adapter.SOURCE_KIND else ellers(kind))
    records: list = []
    monkeypatch.setattr(self_wakeup, "_load", lambda: list(records))
    monkeypatch.setattr(self_wakeup, "_save",
                        lambda r: (records.clear(), records.extend(r)))
    r = self_wakeup.schedule_self_wakeup(delay_seconds=300,
                                         prompt="foelg op paa Michelles brief")
    assert r["status"] == "ok", r
    assert r["gateway"]["status"] == "queued", "vaekningen blev gemt men ALDRIG registreret"
    post = world[1].hent(bruger_id=OWNER, kilde_id=r["gateway"]["kilde_id"])
    assert post is not None
    assert post["kildetype"] == "vaekning"
    assert post["binding"]["source_kind"] == "self_wakeup"
    assert post["binding"]["source_id"] == r["wakeup"]["wakeup_id"]
    assert post["binding"]["scope"]["session_id"] == world[3]
    # Rev3: beskrivelsen er den kanoniske registreringstekst («SELF-WAKEUP FIRED …
    # Du bad dig selv: <prompt>»), ikke den rå prompt — derfor `in`, ikke `startswith`.
    assert "foelg op paa Michelles brief" in post["beskrivelse"]
    assert r["wakeup"]["wakeup_id"] in post["beskrivelse"]
    assert post["verificeret_ejer"] == inbox_state.EJER_JARVIS
    assert post["kraever_handling"] is False


def test_en_FEJLENDE_registrering_ruller_IKKE_vaekningen_tilbage(bundet, monkeypatch):
    """Vækningen er GEMT. En fejl i indbakken må ikke tage den med — men den må
    heller ikke være tavs, for så står en forpligtelse uden sin post.

    Rev3: registreringen går gennem adapterens `register_self_wakeup_occurrence`.
    """
    from core.services import self_wakeup, self_wakeup_inbox_adapter
    records: list = []
    monkeypatch.setattr(self_wakeup, "_load", lambda: list(records))
    monkeypatch.setattr(self_wakeup, "_save",
                        lambda r: (records.clear(), records.extend(r)))
    monkeypatch.setattr(
        self_wakeup_inbox_adapter, "register_self_wakeup_occurrence",
        lambda rec: (_ for _ in ()).throw(RuntimeError("db nede")))
    r = self_wakeup.schedule_self_wakeup(delay_seconds=300, prompt="x")
    assert r["status"] == "ok", "vaekningen blev rullet tilbage af en indbakke-fejl"
    assert [x["wakeup_id"] for x in records] == [r["wakeup"]["wakeup_id"]], \
        "vaekningen blev ikke gemt"


# ── Jarvis' første brug afslørede en blindgyde (4/10-2026) ──────────────────

def test_en_post_VISNINGEN_viser_kan_IKKE_lukkes_uden_en_bunden_raekke(bundet, monkeypatch):
    """Målt 4/10-2026 var visningen og lukkeren uenige: `byg_indbakke` læste
    fire kilder, mens `done`/`drop` kun kendte `inbox_items`, så poster uden
    række kunne ses men ikke lukkes. Dengang blev lukkeren rettet til at optage
    en række ud fra visningens kilder.

    FORVENTNING ÆNDRET I REV3: en post uden bunden række har INGEN autoritet, og
    en visning er ikke autoritet. `done`/`drop` er `denied` og opretter ALDRIG en
    række ud fra et kilde-opslag — se også
    `test_source_only_legacy_lookup_does_not_create_authority`. Hvad der stadig
    holder: visningens og lukkerens opslag (`_find_i_kilderne`) er ENS.
    """
    from core.services import inbox_view as iv
    world, closed = bundet
    monkeypatch.setattr(iv, "_aegte_vaekninger", lambda _b: [
        {"wakeup_id": "wake-cf0577f5bb", "status": "fired", "user_id": OWNER,
         "prompt": "Slet prevacuum-backuppen"}])
    monkeypatch.setattr(iv, "_aegte_jobs", lambda _b: [
        {"id": "phase3-final-classifier", "status": "exited", "exit_code": 2,
         "navn": "phase3-final-classifier"}])
    monkeypatch.setattr(iv, "_aegte_godkendelser", lambda _b: [])

    assert inbox_state._find_i_kilderne(OWNER, "wake-cf0577f5bb") == \
        ("wakeup", "Slet prevacuum-backuppen")
    assert inbox_state._find_i_kilderne(OWNER, "phase3-final-classifier") == \
        ("job", "phase3-final-classifier")

    assert inbox_state.done(OWNER, "wake-cf0577f5bb")["status"] == "denied"
    assert inbox_state.drop(OWNER, "phase3-final-classifier",
                            "stale fra 28. maj")["status"] == "denied"
    assert world[1].liste(bruger_id=OWNER, kun_aabne=False) == [], \
        "en lukning optog en raekke ud fra visningens kilder"
    assert closed == []


def test_en_post_der_findes_INGEN_steder_melder_stadig_ikke_succes(bundet, monkeypatch):
    """Modprøven: et stavefejlet id må aldrig blive en ny, tom post.
    Rev3: svaret er `denied` (var `ukendt`) og der oprettes intet."""
    from core.services import inbox_view as iv
    world, _closed = bundet
    for navn in ("_aegte_vaekninger", "_aegte_jobs", "_aegte_godkendelser"):
        monkeypatch.setattr(iv, navn, lambda _b: [])
    assert inbox_state.done(OWNER, "findes-slet-ikke") == {
        "status": "denied", "id": "findes-slet-ikke", "reason": "denied",
        "error": "decision denied"}
    assert world[1].liste(bruger_id=OWNER, kun_aabne=False) == []


def test_en_post_optaget_ved_lukning_kan_IKKE_gate(bundet, monkeypatch):
    """Den gamle kontrakt: en post optaget ved lukning blev `ukendt` og kunne
    aldrig gate, ellers var vejen rundt om skrive-kontrakten at lukke en gammel
    post.

    FORVENTNING ÆNDRET I REV3: lukning optager slet ikke længere en række. Det
    stærkere løfte er at en `drop` på en post kun visningen kender ikke efterlader
    NOGET at gate på.
    """
    from core.services import inbox_view as iv
    from core.services.inbox_gate import _gatende_poster
    world, _closed = bundet
    monkeypatch.setattr(iv, "_aegte_jobs", lambda _b: [
        {"id": "gammelt-job", "status": "exited", "exit_code": 1,
         "navn": "gammelt-job"}])
    monkeypatch.setattr(iv, "_aegte_vaekninger", lambda _b: [])
    monkeypatch.setattr(iv, "_aegte_godkendelser", lambda _b: [])
    assert inbox_state.drop(OWNER, "gammelt-job", "stale")["status"] == "denied"
    assert world[1].hent(bruger_id=OWNER, kilde_id="gammelt-job") is None
    assert _gatende_poster(OWNER) == []


def test_en_ANDEN_brugers_kilde_kan_ikke_lukkes_af_mig(bundet, monkeypatch):
    """Adapteren filtrerer på bruger, og lukkeren arver den filtrering fordi den
    bruger SAMME adapter. Rev3: og uden bunden række er svaret `denied`."""
    from core.services import inbox_view as iv
    world, closed = bundet
    monkeypatch.setattr(iv, "_aegte_vaekninger", lambda b: [
        {"wakeup_id": "wake-andens", "status": "fired", "user_id": ANDEN,
         "prompt": "andens"}] if b == ANDEN else [])
    monkeypatch.setattr(iv, "_aegte_jobs", lambda _b: [])
    monkeypatch.setattr(iv, "_aegte_godkendelser", lambda _b: [])
    assert inbox_state._find_i_kilderne(OWNER, "wake-andens") is None
    assert inbox_state.done(OWNER, "wake-andens")["status"] == "denied"
    assert closed == []


def test_en_FEJLENDE_kilde_skjuler_ikke_de_andre(inbox_db, monkeypatch):
    """Én læsning der kaster må ikke gøre et id tavst «ukendt» — så ville en
    forbigående fejl se ud som et stavefejlet id.

    Rev3: `drop` bruger ikke længere opslaget (se testen om visningen), men
    `_find_i_kilderne` lever videre og bruges af `afslut_efter_run`; garantien
    måles derfor på opslaget selv.
    """
    from core.services import inbox_view as iv
    monkeypatch.setattr(iv, "_aegte_vaekninger",
                        lambda _b: (_ for _ in ()).throw(OSError("filen laast")))
    monkeypatch.setattr(iv, "_aegte_jobs", lambda _b: [
        {"id": "job-der-findes", "status": "exited", "exit_code": 1,
         "navn": "job-der-findes"}])
    monkeypatch.setattr(iv, "_aegte_godkendelser", lambda _b: [])
    assert inbox_state._find_i_kilderne(BJORN, "job-der-findes") == \
        ("job", "job-der-findes")


# ── Sjette fejl: luk rækken når KILDEN er terminal ─────────────────────────

@pytest.mark.parametrize("kilde_svar", ["already", "ok"])
def test_en_TERMINAL_vaekning_kan_kvitteres_og_gater_ikke_mere(bundet, monkeypatch, kilde_svar):
    """Sjette fejl i indbakke-sporet (4/10-2026): vækningen var færdig i sin
    EGEN kilde, men den durable række stod `aaben` og gatede ALT, inklusive det
    kald der skulle lukke den. De to lag var uenige om hvad «færdig» betyder.

    Rev3: kilden afgør selv (`source_decision`) og svarer `already` når
    vækningen allerede er forbrugt/annulleret; indbakken skal behandle det som
    en gyldig lukning, lukke rækken og slippe gaten. (Det ægte
    consumed/cancelled-opslag dækkes af `test_self_wakeup_m2_decisions_and_prompt`.)
    Gate-flaget sættes direkte, fordi bundne rækker ikke selv gater.
    """
    from core.services import inbox_gate
    world, _closed = bundet
    post = _bundet_post(world)
    wid = post["kilde_id"]
    _saet_raekke(world, wid, kraever_handling=1)
    monkeypatch.setattr(inbox_state, "_luk_kilden", lambda p: {"status": kilde_svar})

    # Uden denne påstand kunne testen «bestå» på en opsætning der intet gatede.
    assert [p["id"] for p in inbox_gate._gatende_poster(OWNER)] == [wid]

    r = inbox_state.done(OWNER, wid)
    assert r["status"] == "ok", f"posten kunne ikke lukkes: {r}"
    assert world[1].hent(bruger_id=OWNER, kilde_id=wid)["status"] == db_inbox.STATUS_DONE
    assert inbox_gate._gatende_poster(OWNER) == [], "posten gater efter lukning"


def test_en_vaekning_der_ikke_FINDES_kan_STADIG_ikke_kvitteres(bundet, monkeypatch):
    """Modprøven — og den vigtigste. Rettelsen må ikke blive «luk alt hvad der
    ikke kan slås op»: en vækning der ikke findes er ikke bevist færdig.
    Rev3: kilden svarer fejl ⇒ `fejl`/`needs_reconcile`, aldrig `done`."""
    world, _closed = bundet
    post = _bundet_post(world)
    monkeypatch.setattr(inbox_state, "_luk_kilden",
                        lambda p: {"status": "error", "error": "wakeup not found"})
    r = inbox_state.done(OWNER, post["kilde_id"])
    assert r["status"] == "fejl"
    assert "not found" in r["error"]
    assert world[1].hent(bruger_id=OWNER, kilde_id=post["kilde_id"])["status"] != \
        db_inbox.STATUS_DONE


# ── Bjørns egen vej ind (4/10-2026) ─────────────────────────────────────────

def test_et_FLAG_fra_brugeren_gater_IKKE_som_standard(inbox_db):
    """Bjørns afgørelse: «synlig men gater ikke som standard».

    Faren ved det modsatte er målt samme dag: en post der gater kan spærre for
    netop de værktøjer der skulle rette den. Det var dead-locken i
    `mark_wakeup_consumed`, hvor `inbox_done` nægtede og vejen ud gik gennem
    det værktøj gaten blokerede.
    """
    r = inbox_state.flag_fra_bruger(bruger_id=BJORN, titel="Desk hænger ved reconnect")
    assert r["status"] == "ok"
    assert r["bloker"] is False
    p = db_inbox.hent(bruger_id=BJORN, kilde_id=r["id"])
    assert p["verificeret_ejer"] == inbox_state.EJER_BRUGER
    assert p["kraever_handling"] is False
    assert p["bloker"] is False
    assert p["beskrivelse"] == "Desk hænger ved reconnect"


def test_et_flag_MED_bloker_gater(bundet):
    """Den anden halvdel af skrive-kontrakten: huset kan informere, Jarvis kan
    binde sig selv, og principalen kan KRÆVE — men kun ved en eksplicit
    handling.

    Rev3: gaten læser KUN bundne rækker i den aktuelle session. Selve flaget
    (`flag_fra_bruger`) skrives stadig som en ubunden række og gater derfor ikke;
    gate-adfærden måles på en bunden række der er sat op som brugerens blokerende
    krav (ejer=bruger, bloker, kraever_handling).
    """
    from core.services.inbox_gate import evaluer_inbox_mutation
    world, _closed = bundet

    r = inbox_state.flag_fra_bruger(
        bruger_id=OWNER, titel="Ret cutoff FØRST", beskrivelse="den haster",
        bloker=True)
    assert r["bloker"] is True
    p = db_inbox.hent(bruger_id=OWNER, kilde_id=r["id"])
    assert p["kraever_handling"] is True and p["bloker"] is True
    # Ubunden ⇒ ingen autoritet ⇒ gater ikke, hvor mange gange der end rykkes.
    for t in ("t1", "t2"):
        db_inbox.noter_paamindelse(bruger_id=OWNER, kilde_id=r["id"], tur=t)
    assert evaluer_inbox_mutation(OWNER, "edit_file", tur="t3")["blokeret"] is False

    krav = _bundet_post(world, source="krav-1")
    _saet_raekke(world, krav["kilde_id"], kraever_handling=1, bloker=1,
                 verificeret_ejer=db_inbox.EJER_BRUGER, beskrivelse="Ret cutoff FØRST")
    for t in ("t1", "t2"):
        db_inbox.noter_paamindelse(bruger_id=OWNER, kilde_id=krav["kilde_id"], tur=t)
    v = evaluer_inbox_mutation(OWNER, "edit_file", tur="t3")
    assert v["blokeret"] is True
    assert krav["kilde_id"] in v["poster"]
    assert "Ret cutoff FØRST" in v["varsel"], "naegtelsen navngiver ikke posten"


def test_HUSET_kan_ikke_saette_bloker(inbox_db):
    """Det er netop huset og `ukendt` der ville kunne sætte flaget ved et
    uheld — en daemon der sender `bloker=True` ville kunne spærre Jarvis uden
    at nogen bad om det. Gaten kræver `bloker` OG ejer == bruger."""
    from core.services.inbox_gate import evaluer_inbox_mutation

    r = db_inbox.opret_eller_hent(
        bruger_id=BJORN, kildetype="daemon", kilde_id="d-snyd",
        verificeret_ejer=db_inbox.EJER_HUSET, kraever_handling=True, bloker=True)
    assert r["status"] == "ok"
    db_inbox.noter_paamindelse(bruger_id=BJORN, kilde_id="d-snyd", tur="t1")
    db_inbox.noter_paamindelse(bruger_id=BJORN, kilde_id="d-snyd", tur="t2")
    assert evaluer_inbox_mutation(BJORN, "edit_file", tur="t3")["blokeret"] is False


def test_UKENDT_ejer_kan_ikke_saette_bloker(inbox_db):
    from core.services.inbox_gate import evaluer_inbox_mutation

    db_inbox.opret_eller_hent(
        bruger_id=BJORN, kildetype="job", kilde_id="u-snyd",
        verificeret_ejer=db_inbox.EJER_UKENDT, kraever_handling=True, bloker=True)
    db_inbox.noter_paamindelse(bruger_id=BJORN, kilde_id="u-snyd", tur="t1")
    db_inbox.noter_paamindelse(bruger_id=BJORN, kilde_id="u-snyd", tur="t2")
    assert evaluer_inbox_mutation(BJORN, "edit_file", tur="t3")["blokeret"] is False


def test_en_BLOKERENDE_post_kan_stadig_lukkes(bundet):
    """Pressionen skal være reel uden at kunne låse ham fast. `inbox_done` og
    `inbox_drop` virker uændret på en blokerende post — alternativet er den
    dead-lock der blev bygget 4/10. Rev3: målt på en bunden, blokerende række."""
    from core.services.inbox_gate import evaluer_inbox_mutation
    world, _closed = bundet
    post = _bundet_post(world)
    _saet_raekke(world, post["kilde_id"], kraever_handling=1, bloker=1,
                 verificeret_ejer=db_inbox.EJER_BRUGER, beskrivelse="noget")
    for t in ("t1", "t2"):
        db_inbox.noter_paamindelse(bruger_id=OWNER, kilde_id=post["kilde_id"], tur=t)
    assert evaluer_inbox_mutation(OWNER, "edit_file", tur="t3")["blokeret"] is True
    assert inbox_state.drop(OWNER, post["kilde_id"], "ikke en bug")["status"] == "ok"
    assert evaluer_inbox_mutation(OWNER, "edit_file", tur="t4")["blokeret"] is False


def test_et_flag_UDEN_titel_afvises(inbox_db):
    """Skrive-kontraktens betingelse 2: en post der ikke kan navngives i
    visningen må ikke gate. En post uden titel kan ikke navngives, så den
    afvises frem for at blive en stum post."""
    for t in ("", "   ", None):
        r = inbox_state.flag_fra_bruger(bruger_id=BJORN, titel=t)
        assert r["status"] == "fejl" and "titel" in r["error"]
    assert db_inbox.liste(bruger_id=BJORN, kun_aabne=False) == []


def test_flaget_tager_IKKE_et_bruger_id_fra_kalderen(inbox_db):
    """Ruten sender den autentificerede principal. Et felt kalderen vælger er
    en påstand — hele grunden til at `registrer_kilde` har den form den har."""
    import inspect
    sig = inspect.signature(inbox_state.flag_fra_bruger)
    assert list(sig.parameters) == ["bruger_id", "titel", "beskrivelse", "bloker"]
    # Og den er KEYWORD-ONLY, saa en positionel forveksling ikke kan ske.
    assert all(p.kind is inspect.Parameter.KEYWORD_ONLY
               for p in sig.parameters.values())


# ── Bruger-isolationen: læse- og skrive-vejen skal være ENIGE ───────────────

def test_any_missing_principal_context_has_no_automatic_inbox(inbox_db):
    from core.identity import workspace_context as wc
    for workspace, role in [('bjorn','member'), ('lotte',''), ('bjorn',''), ('bjorn','owner')]:
        token = wc.set_context(workspace_name=workspace, role=role)
        try:
            assert inbox_state.laese_bruger() == ''
        finally:
            wc.reset_context(token)


def test_owner_resolver_is_not_a_substitute_for_bound_identity(inbox_db, monkeypatch):
    from core.identity import workspace_context as wc
    monkeypatch.setattr(inbox_state, '_ejer_id', lambda: pytest.fail('implicit owner lookup'))
    token = wc.set_context(workspace_name='bjorn')
    try:
        assert inbox_state.laese_bruger() == ''
    finally:
        wc.reset_context(token)


def test_unknown_explicit_identity_is_not_an_owner_alias(inbox_db):
    from core.identity import workspace_context as wc
    token = wc.set_context(workspace_name='bjorn', user_id='unknown-account', role='owner')
    try:
        assert inbox_state.laese_bruger() == ''
    finally:
        wc.reset_context(token)


def test_verified_owner_uses_canonical_inbox(world):
    assert inbox_state.laese_bruger() == 'owner'


def test_verified_member_reads_only_own_identity(world):
    from core.identity import workspace_context as wc
    token = wc.set_context(workspace_name='other', user_id='other', role='member')
    try:
        assert inbox_state.laese_bruger() == 'other'
    finally:
        wc.reset_context(token)


#: Hvert sted der skal oploese «hvilken indbakke» — LAESERE og SKRIVERE.
#:
#: Skriveren i `cluster_daemon_families` blev glemt da lækagen blev fundet,
#: fordi lækagen stod i læse-retningen og vagten blev skrevet efter den. Den
#: blev ved med at praege den anden indbakke, saa de to raekker der blev
#: flyttet manuelt havde faaet selskab af en ny inden for timen. En vagt der
#: kun daekker den retning fejlen blev fundet i, daekker halvdelen.
_INDBAKKE_OPLOESERE: tuple[str, ...] = (
    "core/services/inbox_prompt_section.py",          # laeser: prompten
    "core/tools/inbox_tools.py",                      # laeser: vaerktoejerne
    "apps/api/jarvis_api/routes/chat_inbox.py",       # skriver: Bjoerns rute
    "core/services/cluster_daemon_families.py",       # skriver: beslutningerne
)


def test_ALLE_opløsere_bruger_SAMME_definition():
    """Kilde-vagt over begge retninger. Fire af fem havde egen kopi, og
    kopierne drev fra hinanden — femte gang i dette spor. AST, ikke grep:
    docstringene nævner `current_workspace_name` med vilje."""
    import ast
    import pathlib

    for sti in _INDBAKKE_OPLOESERE:
        træ = ast.parse(pathlib.Path(sti).read_text())
        navne = {n.name for x in ast.walk(træ)
                 if isinstance(x, ast.ImportFrom) for n in x.names}
        kaldt = {x.func.id for x in ast.walk(træ)
                 if isinstance(x, ast.Call) and isinstance(x.func, ast.Name)}
        assert "current_workspace_name" not in navne, (
            f"{sti} importerer workspacet selv — brug inbox_state.laese_bruger")
        assert "laese_bruger" in navne and "laese_bruger" in kaldt, (
            f"{sti} bruger ikke den faelles definition")


# ── Oversættelsen navn → id: den femte kopi af reglen ──────────────────────

def test_ejerens_workspace_oversaettes_til_hans_ID(inbox_db, monkeypatch):
    """`self_wakeup` kendte kun navnet og skrev det råt i `bruger_id`.

    Det blandede to navnerum i én kolonne, og resultatet var to indbakker
    til samme person. Nu oversættes navnet.

    Ejer-id'et sættes her til det RIGTIGE snowflake-id og ikke til fixturens
    «bjorn». Første udgave af denne test brugte fixturen, hvor id og navn er
    samme streng — så en mutation der svarede NAVNET bestod den. En test hvor
    det rigtige og det forkerte svar er identiske måler ingenting.
    """
    import core.identity.owner_resolver as _or
    monkeypatch.setattr(_or, "owner_user_id", lambda: "1246415163603816499")
    assert inbox_state.bruger_for_workspace("bjorn") == "1246415163603816499"


def test_en_ANDEN_brugers_workspace_oversaettes_til_HENDES_id(inbox_db, monkeypatch):
    """Og aldrig til navnet. Et workspace-navn er ikke et bruger-id, heller
    ikke for dem der HAR en række i tabellen."""
    import types
    import core.identity.users as _u
    monkeypatch.setattr(_u, "find_user_by_workspace",
                        lambda ws: types.SimpleNamespace(discord_id="2dce97")
                        if ws == "lotte" else None)
    assert inbox_state.bruger_for_workspace("lotte") == "2dce97"


def test_et_ukendt_workspace_giver_TOMT_og_siger_til(inbox_db, monkeypatch, caplog):
    """En post i den forkerte indbakke er værre end ingen post — men den må
    ikke forsvinde uden spor."""
    import logging
    import core.identity.users as _u
    monkeypatch.setattr(_u, "find_user_by_workspace", lambda _ws: None)
    with caplog.at_level(logging.WARNING, logger="core.services.inbox_state"):
        assert inbox_state.bruger_for_workspace("findes-ikke") == ""
    assert any("ingen bruger" in r.message for r in caplog.records), \
        "navnet forsvandt TAVST"


def test_self_wakeup_skriver_ALDRIG_et_workspace_navn_i_bruger_id():
    """Kilde-vagt på den femte kopi. AST, ikke grep: docstringen nævner
    `workspace_name` med vilje.

    Rev3: `self_wakeup` skriver ikke længere via `registrer_kilde` overhovedet
    (ÉN bunden projektion gennem `wake_gateway`), så en workspace-navn-i-
    bruger_id-fejl kan ikke opstå dér. Vagten sikrer at (a) ingen legacy
    `registrer_kilde`-skrivning vender tilbage, og (b) vækningens `user_id`
    stadig er det autentificerede scopes ejer — aldrig et navn.
    """
    import ast
    import pathlib

    træ = ast.parse(pathlib.Path("core/services/self_wakeup.py").read_text())
    kaldte = {getattr(k.func, "id", None) or getattr(k.func, "attr", None)
              for k in ast.walk(træ) if isinstance(k, ast.Call)}
    assert "registrer_kilde" not in kaldte, \
        "self_wakeup skriver igen en ubunden legacy-post"
    assert "register_self_wakeup_occurrence" in kaldte
    brugere = [ast.unparse(v) for d in ast.walk(træ) if isinstance(d, ast.Dict)
               for kk, v in zip(d.keys, d.values)
               if isinstance(kk, ast.Constant) and kk.value == "user_id"
               and isinstance(v, ast.Attribute)]
    assert "scope.owner_id" in brugere, f"user_id udledes ikke fra scopet: {brugere}"


# ── Udsatte poster kommer tilbage (5/10-2026) ───────────────────────────────

def test_en_droppet_beslutnings_post_kommer_TILBAGE(inbox_db):
    """`drop` er en UDSÆTTELSE, ikke en afgørelse — kilden må genåbne den.

    Målt i drift: 76 beslutnings-poster stod i `drop` og kom aldrig igen — den
    modsatte af læring.

    Rev3: `inbox_state.drop` kræver en bunden række, og beslutnings-poster er
    ubundne legacy-rækker. Testen sætter derfor `drop`-tilstanden direkte med
    `db_inbox.afgoer` (primitivet `drop` ender i) — det der måles er
    GENÅBNINGEN i `registrer_kilde`, ikke afgørelsesgrænsen.
    """
    def _registrer():
        return inbox_state.registrer_kilde(
            bruger_id=BJORN, kildetype="decision", kilde_id="dec-1",
            kilde_ejer="jarvis", beskrivelse="[kritisk 0%] vis det")

    r = _registrer()
    assert r["post"]["status"] == db_inbox.STATUS_AABEN
    assert r["post"]["verificeret_ejer"] == inbox_state.EJER_JARVIS
    # Beslutnings-poster gater ikke: to gater der skubber til det samme.
    assert r["post"]["kraever_handling"] is False

    assert db_inbox.afgoer(bruger_id=BJORN, kilde_id="dec-1",
                           ny_status=db_inbox.STATUS_DROP, grund="ikke nu")["status"] == "ok"
    assert db_inbox.hent(bruger_id=BJORN, kilde_id="dec-1")["status"] == \
        db_inbox.STATUS_DROP

    r2 = _registrer()
    assert r2["post"]["status"] == db_inbox.STATUS_AABEN, \
        "en droppet beslutning kunne ties ihjel af indbakken"
    assert r2.get("genaabnet") is True
    assert r2["post"]["afgjort_grund"] == "", "en genaabnet post bar sin gamle grund"


def test_en_GATENDE_post_genaabnes_IKKE_af_sin_kilde(inbox_db):
    """Grænsen: kun en post der IKKE kan nægte en mutation må flyttes.

    En `job`-post registreret inde i et levende run kan gate. Kunne dens kilde
    også genåbne den, var skrive-kontrakten omgået ad en ny vej.
    Rev3: `drop`-tilstanden sættes med `db_inbox.afgoer` (se testen ovenfor).
    """
    def _registrer():
        with _som_bjorn():
            return inbox_state.registrer_kilde(
                bruger_id=BJORN, kildetype="job", kilde_id="job-1",
                oprettende_run_id="visible-abc123", beskrivelse="et job")

    r = _registrer()
    assert r["post"]["kraever_handling"] is True, \
        "forudsætningen for testen er at posten KAN gate"

    assert db_inbox.afgoer(bruger_id=BJORN, kilde_id="job-1",
                           ny_status=db_inbox.STATUS_DROP, grund="nej")["status"] == "ok"
    r2 = _registrer()
    assert r2["post"]["status"] == db_inbox.STATUS_DROP, \
        "en gatende post blev genaabnet af sin kilde"


def test_en_AFSLUTTET_post_genaabnes_ikke(inbox_db):
    """`done` er udført arbejde, ikke en udsættelse — den må ikke genoplives.
    Rev3: `done`-tilstanden sættes med `db_inbox.afgoer` (ubunden legacy-række)."""
    def _registrer():
        return inbox_state.registrer_kilde(
            bruger_id=BJORN, kildetype="decision", kilde_id="dec-2",
            kilde_ejer="jarvis", beskrivelse="x")

    _registrer()
    assert db_inbox.afgoer(bruger_id=BJORN, kilde_id="dec-2",
                           ny_status=db_inbox.STATUS_DONE, grund="")["status"] == "ok"
    r = _registrer()
    assert r["post"]["status"] == db_inbox.STATUS_DONE, \
        "afsluttet arbejde blev genoplivet af sin kilde"


def test_kilden_retter_TEKSTEN_naar_scoren_aendrer_sig(inbox_db):
    """Den målte sag (5/10-2026): `dec_b596dcde9db7` stod med «[imperativ 33%]»
    i indbakken mens gaten viste «Adherence 50% (advisory band)».

    Beskrivelsen skrives af `opret_eller_hent`, som er `INSERT OR IGNORE` — så
    uden en opdaterings-vej var teksten frosset ved første registrering, og
    båndet i den flade Bjørn læser løj fra det øjeblik scoren ændrede sig.
    """
    def _registrer(tekst):
        return inbox_state.registrer_kilde(
            bruger_id=BJORN, kildetype="decision", kilde_id="dec-baand",
            kilde_ejer="jarvis", beskrivelse=tekst)

    r = _registrer("[imperativ 33%] en forpligtelse")
    assert r["post"]["beskrivelse"] == "[imperativ 33%] en forpligtelse"

    r2 = _registrer("[advisory 50%] en forpligtelse")
    assert r2["post"]["beskrivelse"] == "[advisory 50%] en forpligtelse", \
        "baandet i posten fulgte ikke beslutningens score"
    assert db_inbox.hent(bruger_id=BJORN, kilde_id="dec-baand")["beskrivelse"] == \
        "[advisory 50%] en forpligtelse"


def test_en_GENAABNET_post_faar_sin_FRISKE_tekst(inbox_db):
    """Rækkefølgen er med vilje genåbning FØRst: en post der netop er genåbnet
    er `aaben`, og skal derfor have den nye tekst i SAMME runde.
    Rev3: `drop` på en ubunden række er `denied` og ville gøre testen tom (posten
    stod aldrig i `drop`); udsættelsen sættes derfor med `db_inbox.afgoer`."""
    def _registrer(tekst):
        return inbox_state.registrer_kilde(
            bruger_id=BJORN, kildetype="decision", kilde_id="dec-gen",
            kilde_ejer="jarvis", beskrivelse=tekst)

    _registrer("[imperativ 20%] en forpligtelse")
    assert db_inbox.afgoer(bruger_id=BJORN, kilde_id="dec-gen",
                           ny_status=db_inbox.STATUS_DROP, grund="udsat")["status"] == "ok"
    assert db_inbox.hent(bruger_id=BJORN, kilde_id="dec-gen")["status"] == db_inbox.STATUS_DROP

    r = _registrer("[advisory 55%] en forpligtelse")
    assert r["post"]["status"] == db_inbox.STATUS_AABEN, r
    assert r["post"]["beskrivelse"] == "[advisory 55%] en forpligtelse", \
        "den genaabnede post bar sin gamle tekst"


# ── Afregning efter run (12/11-2026) ────────────────────────────────────────
#
# Bjørn: «du skal enten kvittere når en vækning er overstået — færdig/fejlet/
# pauset — eller systemet skal gøre det automatisk efter en vækning er
# fuldført.» Indtil nu fandtes KUN den manuelle vej. Glemte jeg den, blev
# vækningen stående `fired` og uforbrugt, og fordi `kandidater()` springer
# poster med et vækkespor over, kunne den hverken rejses igen eller lukkes.

def _vaekning_med_run(monkeypatch):
    """Én åben vækning-post med et vækkespor sat — som efter et rigtigt run."""
    with _som_bjorn():
        inbox_state.registrer_kilde(bruger_id=BJORN, kildetype="wakeup",
                                    kilde_id="wake-afregning1",
                                    oprettende_run_id="visible-abc123")
    db_inbox.noter_vaekning(bruger_id=BJORN, kilde_id="wake-afregning1",
                            tur="inbox-idle-waker")
    kaldt: list[str] = []
    monkeypatch.setattr(
        "core.services.self_wakeup.mark_wakeup_consumed",
        lambda wid: kaldt.append(wid) or {"status": "ok"},
    )
    return kaldt


# ── Sweep: en post hvis run døde med processen (12/11-2026) ─────────────────
#
# `afslut_efter_run` blev kaldt fra ÉN closure i `inbox_idle_waker`, og den
# lever kun i hukommelsen. En genstart midt i et væknings-run efterlod derfor
# posten `aaben` med et vækkespor — og `kandidater()` springer alt med et
# vækkespor over, så den kunne hverken vækkes igen eller lukkes.

def _vaekning_i_session(session: str = "chat-1") -> str:
    """Én åben vækning med et vækkespor — som efter et run der døde."""
    with _som_bjorn():
        inbox_state.registrer_kilde(
            bruger_id=BJORN, kildetype="wakeup", kilde_id="wake-doed1",
            oprettende_run_id="visible-abc123", session_id=session)
    db_inbox.noter_vaekning(bruger_id=BJORN, kilde_id="wake-doed1",
                            tur="inbox-idle-waker")
    return "wake-doed1"


def test_sweep_pauser_en_post_hvis_run_er_doed(inbox_db, monkeypatch):
    """Intet run lever i sessionen ⇒ posten pauses, så den kan rejses igen."""
    post_id = _vaekning_i_session()
    monkeypatch.setattr(
        "core.services.run_guard.levende_run_i_session", lambda sid: "")

    r = inbox_state.afregn_doede_vaekninger(BJORN, mindste_alder_s=0)

    assert r["afregnet"] == 1, r
    post = db_inbox.hent(bruger_id=BJORN, kilde_id=post_id)
    assert post["status"] == db_inbox.STATUS_AABEN, \
        "en pauset post skal blive aaben — arbejdet er ikke i maal"
    assert not str(post["sidste_vaekning_tur"] or "").strip(), \
        "vaekkesporet blev ikke ryddet — posten kan hverken rejses eller lukkes"


def test_sweep_roerer_IKKE_en_post_hvis_runnet_lever(inbox_db, monkeypatch):
    """Et levende run i sessionen betyder at posten stadig er i gang."""
    post_id = _vaekning_i_session()
    monkeypatch.setattr(
        "core.services.run_guard.levende_run_i_session",
        lambda sid: "autonomous-levende")

    r = inbox_state.afregn_doede_vaekninger(BJORN, mindste_alder_s=0)

    assert r["afregnet"] == 0, r
    post = db_inbox.hent(bruger_id=BJORN, kilde_id=post_id)
    assert post["sidste_vaekning_tur"] == "inbox-idle-waker", \
        "sweepen ryddede sporet paa en post hvis run stadig koerer"


def test_sweep_roerer_IKKE_en_frisk_vaekning(inbox_db, monkeypatch):
    """Et run der lige er startet har endnu ikke naaet den delte journal."""
    post_id = _vaekning_i_session()
    monkeypatch.setattr(
        "core.services.run_guard.levende_run_i_session", lambda sid: "")

    r = inbox_state.afregn_doede_vaekninger(BJORN, mindste_alder_s=3600)

    assert r["afregnet"] == 0, r
    post = db_inbox.hent(bruger_id=BJORN, kilde_id=post_id)
    assert post["sidste_vaekning_tur"] == "inbox-idle-waker"


def test_FAERDIGT_run_lukker_posten_og_kvitterer_vaekningen(bundet):
    """Det normale udfald: runnet gik i mål uden at nogen kaldte `inbox_done`.
    Rev3: `completed` går gennem den bundne afgørelsesgrænse, så posten skal
    være bunden og kilden kvitteres præcis én gang med den bundne række."""
    world, closed = bundet
    post = _bundet_post(world, source="wake-afregning1")
    db_inbox.noter_vaekning(bruger_id=OWNER, kilde_id=post["kilde_id"],
                            tur="inbox-idle-waker")

    r = inbox_state.afslut_efter_run(
        OWNER, post["kilde_id"], udfald="completed", run_id="autonomous-1")

    assert r["status"] == "ok", r
    assert closed == [post["kilde_id"]], \
        "vaekningen blev ikke kvitteret — den staar stadig som uforbrugt"
    assert db_inbox.hent(bruger_id=OWNER, kilde_id=post["kilde_id"])["status"] == \
        db_inbox.STATUS_DONE


def test_FEJLET_run_lukker_posten_som_fejlet_og_kvitterer(inbox_db, monkeypatch):
    """Et forsøg der gik galt er stadig FORSØGT. Det maa ikke blive hængende
    som uforbrugt, og det maa ikke se ud som en beslutning nogen traf."""
    kaldt = _vaekning_med_run(monkeypatch)

    r = inbox_state.afslut_efter_run(
        BJORN, "wake-afregning1", udfald="failed", run_id="autonomous-2",
        error="modellen svarede ikke")

    assert r["status"] == "ok", r
    assert r["udfald"] == "fejlet", r
    assert kaldt == ["wake-afregning1"], \
        "en fejlet vaekning blev ikke kvitteret — den blokerer naeste forsoeg"
    post = db_inbox.hent(bruger_id=BJORN, kilde_id="wake-afregning1")
    assert post["status"] == db_inbox.STATUS_FEJLET, post["status"]
    assert post["status"] in db_inbox.TERMINALE_STATUSSER, \
        "fejlet er ikke terminal — posten ville gate videre"


def test_PAUSET_run_lader_posten_staa_AABEN_og_rydder_vaekkesporet(
        inbox_db, monkeypatch):
    """«Pauset» er det tredje udfald: arbejdet er ikke i mål, så posten skal
    kunne rejses igen. Sporet SKAL ryddes — `kandidater()` springer alt med et
    `sidste_vaekning_tur` over, så uden rydningen ville «kan tages igen» være
    en paastand uden mekanisme bag."""
    kaldt = _vaekning_med_run(monkeypatch)
    assert db_inbox.hent(bruger_id=BJORN,
                         kilde_id="wake-afregning1")["sidste_vaekning_tur"] == \
        "inbox-idle-waker"

    r = inbox_state.afslut_efter_run(
        BJORN, "wake-afregning1", udfald="interrupted", run_id="autonomous-3")

    assert r["status"] == "ok" and r["udfald"] == "pauset", r
    assert kaldt == ["wake-afregning1"], "vaekningen blev ikke kvitteret"
    post = db_inbox.hent(bruger_id=BJORN, kilde_id="wake-afregning1")
    assert post["status"] == db_inbox.STATUS_AABEN, post["status"]
    assert post["sidste_vaekning_tur"] == "", \
        "vaekkesporet stod stadig — posten kan aldrig rejses igen"


def test_afregning_paa_ukendt_udfald_roerer_intet(inbox_db, monkeypatch):
    """En stub fra en aeldre starter maa ikke kunne lukke en post ved et uheld."""
    kaldt = _vaekning_med_run(monkeypatch)

    r = inbox_state.afslut_efter_run(BJORN, "wake-afregning1", udfald="looped")

    assert r["status"] == "fejl", r
    assert kaldt == [], "et ukendt udfald kvitterede vaekningen"
    assert db_inbox.hent(bruger_id=BJORN, kilde_id="wake-afregning1")["status"] == \
        db_inbox.STATUS_AABEN


def test_en_VAEKNING_post_kvitterer_vaekningen_bag_sit_id(inbox_db, monkeypatch):
    """Posten der FAKTISK bliver vaekket er `vaekning`, ikke `wakeup`.

    Målt 12/11-2026: `vaek-wakeup:wake-eee651a4e1` blev lukket, mens vækningens
    egen record stod `fired` og uforbrugt, fordi `_luk_kilden` kun kendte
    `kildetype='wakeup'`.

    Rev3: `completed` kræver en bunden række og kvitterer gennem adapterens
    `source_decision`, ikke `_luk_kilden`. Præfiks-afkodningen i `_luk_kilden`
    nås nu kun af de ubundne legacy-rækker via udfaldene `failed`/`interrupted`;
    det er den vej der måles her (`failed` ⇒ posten ender `fejlet`, ikke `done`).
    """
    with _som_bjorn():
        inbox_state.registrer_kilde(
            bruger_id=BJORN, kildetype="vaekning",
            kilde_id="vaek-wakeup:wake-afregning2",
            oprettende_run_id="visible-abc123")
    kaldt: list[str] = []
    monkeypatch.setattr(
        "core.services.self_wakeup.mark_wakeup_consumed",
        lambda wid: kaldt.append(wid) or {"status": "ok"},
    )

    r = inbox_state.afslut_efter_run(
        BJORN, "vaek-wakeup:wake-afregning2", udfald="failed",
        run_id="autonomous-4", error="x")

    assert r["status"] == "ok", r
    assert kaldt == ["wake-afregning2"], (
        "vaekningen bag vaekning-posten blev ikke kvitteret — praefikset blev "
        "ikke afkodet, eller kildetypen blev ikke genkendt")
    assert db_inbox.hent(
        bruger_id=BJORN, kilde_id="vaek-wakeup:wake-afregning2")["status"] == \
        db_inbox.STATUS_FEJLET


def test_en_VAEKNING_om_andet_end_en_vaekning_kvitterer_intet(inbox_db, monkeypatch):
    """`vaekning` er en FAELLES emballage — et baggrundsjob melder sig gennem
    den samme. Kun `vaek-wakeup:`-sager har en vaekning bag sig; de andre maa
    ikke faa et wakeup-id ud af den tomme luft. (Rev3: via `failed`, se testen
    ovenfor.)"""
    with _som_bjorn():
        inbox_state.registrer_kilde(
            bruger_id=BJORN, kildetype="vaekning",
            kilde_id="vaek-baggrundsjob_vagt-1",
            oprettende_run_id="visible-abc123")
    kaldt: list[str] = []
    monkeypatch.setattr(
        "core.services.self_wakeup.mark_wakeup_consumed",
        lambda wid: kaldt.append(wid) or {"status": "ok"},
    )

    r = inbox_state.afslut_efter_run(
        BJORN, "vaek-baggrundsjob_vagt-1", udfald="failed",
        run_id="autonomous-5", error="x")

    assert r["status"] == "ok", r
    assert kaldt == [], "en post uden wakeup-id kvitterede en vaekning"


def test_vaekning_emballagen_lukker_OSAA_soester_raekken(inbox_db, monkeypatch):
    """`wake-<id>`-raekken blev oprettet ved BOOKINGEN med `kraever_handling=1`.

    Målt 12/11-2026: `mark_wakeup_consumed` rører kun JSON-filen, ikke rækken, så
    hver booket vækning efterlod en gatende række der skulle kvitteres i hånden.

    Rev3: søster-lukningen sidder i `_luk_kilden`, som kun legacy-rækkerne når via
    `failed`/`interrupted` (se testen om emballagen). Emballagen ender `fejlet`,
    søsteren `done` («vaekningen forbrugt»).
    """
    with _som_bjorn():
        inbox_state.registrer_kilde(
            bruger_id=BJORN, kildetype="wakeup",
            kilde_id="wake-soester1", bloker=True,
            oprettende_run_id="visible-abc123")
        inbox_state.registrer_kilde(
            bruger_id=BJORN, kildetype="vaekning",
            kilde_id="vaek-wakeup:wake-soester1",
            oprettende_run_id="visible-abc123")
    soester = db_inbox.hent(bruger_id=BJORN, kilde_id="wake-soester1")
    assert soester["kraever_handling"] == 1, "fixturen gater ikke — testen ville vaere tom"
    monkeypatch.setattr(
        "core.services.self_wakeup.mark_wakeup_consumed",
        lambda wid: {"status": "ok"},
    )

    r = inbox_state.afslut_efter_run(
        BJORN, "vaek-wakeup:wake-soester1", udfald="failed",
        run_id="autonomous-6", error="x")

    assert r["status"] == "ok", r
    assert db_inbox.hent(bruger_id=BJORN, kilde_id="vaek-wakeup:wake-soester1")["status"] \
        == db_inbox.STATUS_FEJLET
    assert db_inbox.hent(bruger_id=BJORN, kilde_id="wake-soester1")["status"] \
        == db_inbox.STATUS_DONE


from tests.inbox_admission_support import world, register
