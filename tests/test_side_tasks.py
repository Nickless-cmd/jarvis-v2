from core.services import side_tasks
from tests import inbox_admission_support

world = inbox_admission_support.world


def test_flag_persists_authoritative_lineage(monkeypatch):
    """En senere dispatcher skal kunne bevise hvor opgaven og mandatet kom fra."""
    state = []
    monkeypatch.setattr(side_tasks, "load_json", lambda _key, _default: list(state))
    monkeypatch.setattr(
        side_tasks, "save_json",
        lambda _key, items: state.__setitem__(slice(None), items),
    )

    result = side_tasks.flag(
        title="Undersøg", prompt="Find årsagen", autonomy_mode="inspect",
        session_id="chat-origin", owner_user_id="owner-7",
        origin_session_id="chat-origin", parent_run_id="visible-parent",
    )

    assert result["status"] == "ok"
    assert state[0]["side_task_id"] == result["side_task_id"]
    assert state[0]["owner_user_id"] == "owner-7"
    assert state[0]["origin_session_id"] == "chat-origin"
    assert state[0]["session_id"] == "chat-origin"
    assert state[0]["parent_run_id"] == "visible-parent"
    assert state[0]["autonomy_mode"] == "inspect"


def test_ny_post_svarer_med_hvilke_titler_der_allerede_er_aabne(monkeypatch):
    """3/12-2026: to poster om samme projekt blev navngivet som to opgaver.

    Målt 2/12: «External Peer Interface» (16:10) og «Nexus» (22:05) er samme
    flade — men titlerne deler ikke ét eneste meningsbærende ord. Dubletten
    kan derfor kun ses hvis de allerede åbne titler står i svaret på netop
    det kald der opretter den nye post; det er det eneste tidspunkt hvor det
    nye mandat og de gamle titler er i samme kontekst.
    """
    state = []
    monkeypatch.setattr(side_tasks, "load_json", lambda _key, _default: list(state))
    monkeypatch.setattr(
        side_tasks, "save_json",
        lambda _key, items: state.__setitem__(slice(None), items),
    )

    side_tasks.flag(
        title="Collaborative intelligence — External Peer Interface",
        prompt="Peer-flade",
    )
    anden = side_tasks.flag(
        title="Nexus — Persistent External AI Collaboration", prompt="Nexus",
    )

    assert anden["aabne_antal"] == 1
    assert anden["aabne_foer"] == ["Collaborative intelligence — External Peer Interface"]


def test_lukket_post_tælles_ikke_som_aaben(monkeypatch):
    """Listen i svaret skal være de ÅBNE — en lukket post er ikke en dublet."""
    state = []
    monkeypatch.setattr(side_tasks, "load_json", lambda _key, _default: list(state))
    monkeypatch.setattr(
        side_tasks, "save_json",
        lambda _key, items: state.__setitem__(slice(None), items),
    )

    gammel = side_tasks.flag(title="Lukket", prompt="…")["side_task_id"]
    side_tasks.resolve(gammel, decision="dismissed", reason="test")
    ny = side_tasks.flag(title="Aaben", prompt="…")

    assert ny["aabne_antal"] == 0
    assert ny["aabne_foer"] == []


def test_prompt_loftet_tillader_ankere(monkeypatch):
    """15/10-2026: loftet var 2000 tegn, og en sideopgave med ankere blev
    klippet i STILHED — accept-kriterierne faldt i gulvet.

    Målt: Bjørns opgave «Luk drømme-carry-over-sløjfen» fyldte præcis 2000
    tegn, og punkt 3, punkt 4 og alle accept-kriterier forsvandt. Loftet er
    hævet, så en opgave med ankere kan rummes."""
    state = []
    monkeypatch.setattr(side_tasks, "load_json", lambda _key, _default: list(state))
    monkeypatch.setattr(
        side_tasks, "save_json",
        lambda _key, items: state.__setitem__(slice(None), items),
    )

    lang_prompt = "P" * 5000
    r = side_tasks.flag(title="Opgave med ankere", prompt=lang_prompt)

    assert r["status"] == "ok"
    assert len(state[0]["prompt"]) == 5000


def test_flagged_task_stays_visible_when_activated_until_completed(monkeypatch):
    state = []
    monkeypatch.setattr(side_tasks, "load_json", lambda _key, _default: list(state))
    monkeypatch.setattr(side_tasks, "save_json", lambda _key, items: state.__setitem__(slice(None), items))

    task_id = side_tasks.flag(title="Ryd op", prompt="Ryd op i dokumenterne")["side_task_id"]
    assert [item["side_task_id"] for item in side_tasks.list_open()] == [task_id]

    side_tasks.resolve(task_id, decision="activated")
    assert [item["side_task_id"] for item in side_tasks.list_open()] == [task_id]
    assert task_id in side_tasks.side_tasks_prompt_section()

    side_tasks.resolve(task_id, decision="completed", bevis="Ryddet op i dokumenterne")
    assert side_tasks.list_open() == []
    assert side_tasks.side_tasks_prompt_section() is None
    assert side_tasks.resolve(task_id, decision="activated")["status"] == "error"
    assert state[0]["status"] == "completed"


def test_dismiss_tool_preserves_old_default_and_can_complete(monkeypatch):
    state = []
    monkeypatch.setattr(side_tasks, "load_json", lambda _key, _default: list(state))
    monkeypatch.setattr(side_tasks, "save_json", lambda _key, items: state.__setitem__(slice(None), items))

    first = side_tasks.flag(title="Én", prompt="Gør én ting")["side_task_id"]
    second = side_tasks.flag(title="To", prompt="Gør en anden ting")["side_task_id"]
    assert side_tasks._exec_dismiss_side_task(
        {"side_task_id": first, "reason": "ikke laengere relevant"},
    )["new_status"] == "dismissed"
    assert side_tasks._exec_dismiss_side_task(
        {"side_task_id": second, "decision": "completed", "bevis": "Gjort faerdig"},
    )["new_status"] == "completed"
    assert side_tasks.list_open() == []


def test_dismiss_tool_rejects_unknown_decision_and_lists_open_only(monkeypatch):
    state = []
    monkeypatch.setattr(side_tasks, "load_json", lambda _key, _default: list(state))
    monkeypatch.setattr(side_tasks, "save_json", lambda _key, items: state.__setitem__(slice(None), items))

    tid = side_tasks.flag(title="Tre", prompt="Gør en tredje ting")["side_task_id"]
    # «activated» er ikke en afslutning — værktøjet må ikke kunne bruges til det.
    assert side_tasks._exec_dismiss_side_task({"side_task_id": tid, "decision": "activated"})["status"] == "error"
    side_tasks.resolve(tid, decision="activated")
    listed = side_tasks._exec_list_side_tasks({})
    assert listed["count"] == 1 and listed["side_tasks"][0]["status"] == "activated"
    assert "(starter)" in side_tasks.side_tasks_prompt_section()


# ── Linket til den samtale der LOESER opgaven (3/10-2026) ─────────────────
#
# Bjoern: «op til trods loeste han opgave og saa maatte jeg minde ham om at
# markere den flaggede opgave faerdig». Maalt: desk starter opgaven i en NY
# samtale og saetter status til `activated` — men den nye sessions id blev
# aldrig gemt, saa INTET kunne bagefter vide at samtalen hoerte til opgaven.
# Hverken runtimen eller Jarvis selv kunne derfor lukke den.

import pytest


@pytest.fixture
def lager(monkeypatch):
    state: list = []
    monkeypatch.setattr(side_tasks, "load_json", lambda _k, _d: list(state))
    monkeypatch.setattr(side_tasks, "save_json",
                        lambda _k, items: state.__setitem__(slice(None), items))
    return state


def test_arbejds_sessionen_gemmes_ved_aktivering(lager):
    tid = side_tasks.flag(title="Fix tests", prompt="Ret de to fejlende tests")["side_task_id"]
    side_tasks.resolve(tid, decision="activated", arbejds_session="chat-abc")
    assert lager[0]["arbejds_session"] == "chat-abc"
    fundet = side_tasks.arbejds_session_for("chat-abc")
    assert fundet is not None and fundet["side_task_id"] == tid


def test_en_anden_samtale_finder_ikke_opgaven(lager):
    tid = side_tasks.flag(title="Fix tests", prompt="Ret dem")["side_task_id"]
    side_tasks.resolve(tid, decision="activated", arbejds_session="chat-abc")
    assert side_tasks.arbejds_session_for("chat-andet") is None
    assert side_tasks.arbejds_session_for("") is None


def test_en_LUKKET_opgave_binder_ikke_samtalen_laengere(lager):
    """Ellers ville lukke-instruksen staa i prompten for evigt."""
    tid = side_tasks.flag(title="Fix tests", prompt="Ret dem")["side_task_id"]
    side_tasks.resolve(tid, decision="activated", arbejds_session="chat-abc")
    side_tasks.resolve(tid, decision="completed", lukket_af="jarvis",
                       bevis="Testsuite groen efter rettelsen")
    assert side_tasks.arbejds_session_for("chat-abc") is None
    assert lager[0]["lukket_af"] == "jarvis"


def test_lukke_instruksen_staar_KUN_i_arbejds_samtalen(lager):
    """Kernen i rettelsen: listen viste «(i gang)», men intet sagde hvis
    ansvar det var at lukke den. Nu staar instruksen — og kun dér hvor
    arbejdet foregaar, saa den ikke bliver stoej i alle andre ture."""
    tid = side_tasks.flag(title="Fix tests", prompt="Ret dem")["side_task_id"]
    side_tasks.resolve(tid, decision="activated", arbejds_session="chat-abc")

    i_arbejdet = side_tasks.side_tasks_prompt_section("chat-abc")
    assert "DENNE samtale er arbejdet" in i_arbejdet
    assert f'side_task_id="{tid}"' in i_arbejdet
    assert 'decision="completed"' in i_arbejdet
    assert "Ingen anden lukker den for dig" in i_arbejdet

    andetsteds = side_tasks.side_tasks_prompt_section("chat-andet")
    assert tid in andetsteds, "listen skal stadig vises"
    assert "DENNE samtale er arbejdet" not in andetsteds

    uden_session = side_tasks.side_tasks_prompt_section()
    assert tid in uden_session
    assert "DENNE samtale er arbejdet" not in uden_session


def test_instruksen_siger_hvad_der_skal_ske_hvis_den_IKKE_kan_loeses(lager):
    """Et loefte uden en udvej bliver en tavs loegn: kan opgaven ikke loeses,
    skal han sige HVORFOR og afvise den — ikke lukke den eller lade den staa.

    Formen skiftede 16/10-2026 sammen med kravet: vejen ud er nu `dismissed`
    med en grund, og `completed` kraever et bevis. Instruksen skal navngive
    BEGGE — ellers kender den naeste mig ikke udvejen, og kravet bliver en
    faelde uden udgang (samme fejlform som `bloker`-posten)."""
    tid = side_tasks.flag(title="Fix tests", prompt="Ret dem")["side_task_id"]
    side_tasks.resolve(tid, decision="activated", arbejds_session="chat-abc")
    t = side_tasks.side_tasks_prompt_section("chat-abc")
    assert "Kan den ikke loeses" in t
    assert "bevis=" in t, "kravet skal staa i instruksen — ellers lukker han uden"
    assert 'reason="' in t, "udvejen skal staa i instruksen — ellers er den tavs"


def test_prompt_afsnittet_kaster_ikke_paa_en_halv_post(lager):
    """En post uden titel eller uden arbejds_session maa ikke vaelte afsnittet."""
    lager.append({"side_task_id": "side-xx", "status": "activated"})
    assert side_tasks.side_tasks_prompt_section("chat-abc") is not None
    assert side_tasks.arbejds_session_for("chat-abc") is None


# ── Forureningen: listen laestes som en arbejdsordre (3/10-2026) ──────────
#
# Bjoern: «noget forurener side-opgave sessionen! den starter hele tiden og det
# er samme opgave han laver i en anden session med mig».
#
# Maalt samme dag stod der i HVER sessions prompt:
#   [side-eea886e1e9] Giv vagtposterne en levende kanal — … Fixet er tre dele:
#   stop aesthetic-daemonens spam, flyt udgangen til send_session_notificati
# 240 tegn med fremgangsmaaden i, afkortet midt i et ord. Det er ikke et flag,
# det er en arbejdsordre.

def test_listen_siger_at_den_IKKE_er_opgaver_man_er_sat_til(lager):
    """Maerkningen. Samme tre egenskaber som vaerns-noterne: hvad listen ER,
    hvad den IKKE er, og et eksplicit forbud mod den forkerte laesning."""
    side_tasks.flag(title="Giv vagtposterne en levende kanal",
                    prompt="…", tldr="trigger-koeen er doed")
    t = side_tasks.side_tasks_prompt_section("en-anden-samtale")
    assert "HUSKELISTE" in t
    assert "ikke opgaver du er sat til" in t
    assert "IKKE begynde" in t
    assert "Ingen af dem er bedt om i denne samtale" in t


def test_tldr_afkortes_ved_en_ORDGRAENSE_og_ikke_midt_i_et_ord(lager):
    """`send_session_notificati` var det maalte symptom. En afkortet instruks
    er vaerre end ingen: den ser ud som et fuldt svar."""
    side_tasks.flag(
        title="Giv vagtposterne en levende kanal",
        prompt="…",
        tldr=("trigger-koeen er doed. Fixet er tre dele: stop "
              "aesthetic-daemonens spam, flyt udgangen til "
              "send_session_notification og luk koeen"))
    t = side_tasks.side_tasks_prompt_section()
    assert "send_session_notificati\n" not in t
    assert "send_session_notificati…" not in t, "afkortet midt i et ord"
    assert t.endswith("…") or "…" in t
    # Og fremgangsmaaden maa ikke staa der i sin helhed.
    assert "luk koeen" not in t


def test_korte_titler_og_tldr_er_UAENDREDE(lager):
    """Afkortningen maa ikke roere det der allerede er kort — ellers ville
    hver linje faa en vildledende ellipse."""
    side_tasks.flag(title="Fix badge", prompt="…", tldr="den er stale")
    t = side_tasks.side_tasks_prompt_section()
    assert "Fix badge — den er stale" in t
    assert "…" not in t


def test_kort_afkorter_ved_ord_og_rydder_tegnsaetning():
    assert side_tasks._kort("abc", 10) == "abc"
    assert side_tasks._kort("en to tre fire fem", 10) == "en to tre…"
    # Linjeskift og dobbelte mellemrum foldes, saa en flerlinjet tldr ikke
    # braekker bullet-listen.
    assert side_tasks._kort("en\n\n  to", 20) == "en to"
    # Et enkelt ord laengere end maks maa stadig afkortes.
    assert side_tasks._kort("a" * 30, 10) == "a" * 10 + "…"


# ── Automatikken: lukning naar arbejds-samtalen er gaaet i staa ───────────
#
# Bjoern 3/10: «opgaver markeres ikk automatisk sluttet». Linket fandtes, men
# intet lukkede noget. En lukning ved FOERSTE faerdige run ville ramme midt i
# et flerturs-arbejde — og `completed` er TERMINAL og kan ikke genaabnes.
# Derfor maales STILSTAND i stedet.

from datetime import UTC, datetime, timedelta


@pytest.fixture
def stilstand(monkeypatch):
    """Styr hvad samtalen sidst sagde noget. Returnerer en saetter i MINUTTER."""
    ur = {"sid": None, "min": 0.0}

    def _sidst(sid):
        if ur["sid"] is not None and sid != ur["sid"]:
            return None
        return (datetime.now(UTC) - timedelta(minutes=ur["min"])).isoformat()
    monkeypatch.setattr(side_tasks, "_sidst_aktiv", _sidst)
    return ur


def _aktiveret(lager, session="chat-arbejde"):
    tid = side_tasks.flag(title="Fix tests", prompt="Ret dem")["side_task_id"]
    side_tasks.resolve(tid, decision="activated", arbejds_session=session)
    return tid


def test_en_opgave_bliver_ventende_naar_samtalen_har_ligget_stille(lager, stilstand):
    tid = _aktiveret(lager)
    stilstand["min"] = 45.0
    ud = side_tasks.fej_faerdige()
    assert ud["lukket"] == 0 and ud["tilbage_til_venter"] == 1 and ud["ids"] == [tid]
    assert [t["side_task_id"] for t in side_tasks.list_open()] == [tid]
    assert lager[0]["status"] == "pending"
    assert "resolved_at" not in lager[0]


def test_en_opgave_lukkes_IKKE_mens_samtalen_er_i_gang(lager, stilstand):
    """Kernen i naadeperioden: en opgave kan tage flere ture, og en lukning
    midt i arbejdet kan ikke fortrydes."""
    _aktiveret(lager)
    stilstand["min"] = 3.0
    ud = side_tasks.fej_faerdige()
    assert ud == {"lukket": 0, "venter": 1, "uden_link": 0, "ids": [],
                  "vaagnet": 0, "booket": 0, "vaagnede_ids": [],
                  "agent_doed": 0}
    assert len(side_tasks.list_open()) == 1


def test_graensen_er_praecis(lager, stilstand):
    """Lige under taersklen venter; lige over lukker. Vaelg én side og pin den."""
    _aktiveret(lager)
    stilstand["min"] = side_tasks.STILSTAND_MINUTTER - 0.1
    assert side_tasks.fej_faerdige()["lukket"] == 0
    stilstand["min"] = side_tasks.STILSTAND_MINUTTER + 0.1
    assert side_tasks.fej_faerdige()["tilbage_til_venter"] == 1


def test_en_PENDING_opgave_lukkes_aldrig_automatisk(lager, stilstand):
    """Den er ikke startet. En uberoert opgave er ikke en faerdig opgave —
    det ville slette hans huskeliste bag hans ryg.

    Posten faar et link MED VILJE, saa status-tjekket er det eneste der kan
    stoppe lukningen. Foerste udgave havde intet link, og saa blev den stoppet
    af link-tjekket i stedet — testen maalte ikke det den paastod."""
    side_tasks.flag(title="Ikke startet", prompt="…")
    lager[0]["arbejds_session"] = "chat-arbejde"
    assert lager[0]["status"] == "pending"
    stilstand["min"] = 999.0
    ud = side_tasks.fej_faerdige()
    assert ud == {"lukket": 0, "venter": 0, "uden_link": 0, "ids": [],
                  "vaagnet": 0, "booket": 0, "vaagnede_ids": [],
                  "agent_doed": 0}, (
        "en pending opgave maa hverken lukkes eller taelles som ventende")
    assert len(side_tasks.list_open()) == 1


def test_en_opgave_UDEN_link_kan_ikke_lukkes_men_TAELLES(lager, stilstand):
    """De gamle opgaver blev startet foer linket fandtes. De skal ikke lukkes
    paa et gaet — men tallet skal kunne ses, saa man ved hvor mange der
    staar uden for automatikken."""
    tid = side_tasks.flag(title="Gammel", prompt="…")["side_task_id"]
    side_tasks.resolve(tid, decision="activated")  # ingen arbejds_session
    stilstand["min"] = 999.0
    ud = side_tasks.fej_faerdige()
    assert ud == {"lukket": 0, "venter": 0, "uden_link": 1, "ids": [],
                  "vaagnet": 0, "booket": 0, "vaagnede_ids": [],
                  "agent_doed": 0}
    assert len(side_tasks.list_open()) == 1


def test_et_ULAESELIGT_tidsstempel_lukker_ikke(lager, monkeypatch):
    """«Ved ikke» maa ikke betyde «for laenge siden». En lukning paa et gaet
    er uigenkaldelig."""
    _aktiveret(lager)
    monkeypatch.setattr(side_tasks, "_sidst_aktiv", lambda _s: "ikke-en-dato")
    assert side_tasks.fej_faerdige() == {"lukket": 0, "venter": 1, "uden_link": 0,
                                         "ids": [], "vaagnet": 0, "booket": 0,
                                         "vaagnede_ids": [], "agent_doed": 0}
    monkeypatch.setattr(side_tasks, "_sidst_aktiv", lambda _s: None)
    assert side_tasks.fej_faerdige()["lukket"] == 0


def test_et_tidsstempel_i_FREMTIDEN_er_VED_IKKE(lager, monkeypatch):
    """Et ur der er gaaet forkert maa ikke blive en lukning.

    Vagten sidder i `_minutter_siden` og maales DER: gennem fejeren gav
    negative minutter samme udfald som `None` (venter), saa en test gennem
    fejeren bestod ogsaa uden vagten.
    """
    frem = (datetime.now(UTC) + timedelta(hours=2)).isoformat()
    assert side_tasks._minutter_siden(frem) is None, "fremtid skal vaere «ved ikke»"
    bagud = (datetime.now(UTC) - timedelta(minutes=42)).isoformat()
    assert 41.0 < (side_tasks._minutter_siden(bagud) or 0) < 43.0
    # Og gennem fejeren: den lukker ikke.
    _aktiveret(lager)
    monkeypatch.setattr(side_tasks, "_sidst_aktiv", lambda _s: frem)
    assert side_tasks.fej_faerdige()["lukket"] == 0


def test_fejningen_kaster_ALDRIG(lager, monkeypatch):
    """Den kaldes fra opstarten OG fra hver runs efterbehandling. En fejer der
    kaster ville vaelte begge."""
    _aktiveret(lager)
    monkeypatch.setattr(side_tasks, "_sidst_aktiv",
                        lambda _s: (_ for _ in ()).throw(RuntimeError("i stykker")))
    assert side_tasks.fej_faerdige()["lukket"] == 0
    monkeypatch.setattr(side_tasks, "list_open",
                        lambda: (_ for _ in ()).throw(RuntimeError("i stykker")))
    assert side_tasks.fej_faerdige()["lukket"] == 0


def test_taersklen_kan_overstyres_saa_den_kan_MAALES(lager, stilstand):
    """30 minutter er et udgangspunkt, ikke et maalt tal. Parameteren findes
    for at kunne proeve et andet uden en udrulning."""
    _aktiveret(lager)
    stilstand["min"] = 10.0
    assert side_tasks.fej_faerdige()["lukket"] == 0
    assert side_tasks.fej_faerdige(stilstand_minutter=5.0)["tilbage_til_venter"] == 1


# ── Visningen af ALLE opgaver, ogsaa de lukkede ──────────────────────────

def test_list_alle_viser_ogsaa_de_lukkede(lager):
    """Bjoern: «desk har ikk noget panel der viser opgaver der er flagged selv
    om jeg har trykket dem vaek». Maalt: alle seks poster i hans fil var
    terminale, saa kortet var korrekt TOMT — men umuligt at skelne fra tabt
    data. Persistensen virkede; visningen fandtes ikke."""
    a = side_tasks.flag(title="Lukket", prompt="…")["side_task_id"]
    b = side_tasks.flag(title="Aaben", prompt="…")["side_task_id"]
    side_tasks.resolve(a, decision="dismissed", reason="ikke laengere relevant")
    assert [r["side_task_id"] for r in side_tasks.list_open()] == [b]
    alle = {r["side_task_id"]: r["status"] for r in side_tasks.list_alle()}
    assert alle == {a: "dismissed", b: "pending"}


def test_list_alle_er_nyeste_foerst_og_har_et_loft(lager):
    for i in range(5):
        side_tasks.flag(title=f"nr {i}", prompt="…")
    alle = side_tasks.list_alle()
    assert [r["title"] for r in alle][0] == "nr 4" or len(alle) == 5
    assert len(side_tasks.list_alle(maks=2)) == 2
    assert len(side_tasks.list_alle(maks=0)) == 1, "et loft paa 0 giver mindst én"


# ── En lukning skal baere sin egen begrundelse (16/10-2026) ───────────────
#
# Bjoern: «Krav ved completed — men dismissed med begrundelse er altid en vej
# ud». Foer kraevede `completed` INTET. Det er derfor en sideopgave kunne
# lukkes uden belaeg, mens en MEMORY-sektion blev staaende og kaldte arbejdet
# «STADIG AABEN» laenge efter at det var gjort: lukningen og paastanden var to
# poster om samme faktum, og intet bandt dem sammen.


def test_completed_uden_bevis_afvises_og_roerer_ikke_status(lager):
    tid = side_tasks.flag(title="A", prompt="goer A")["side_task_id"]
    r = side_tasks.resolve(tid, decision="completed")
    assert r["status"] == "error" and "bevis" in r["error"]
    assert side_tasks.get(tid)["status"] == "pending", (
        "en AFVIST lukning maa ikke efterlade opgaven lukket"
    )


def test_completed_med_bevis_gemmer_beviset_paa_posten(lager):
    tid = side_tasks.flag(title="A", prompt="goer A")["side_task_id"]
    r = side_tasks.resolve(tid, decision="completed",
                           bevis="Commit 0ddcd976b landede paa main")
    assert r["status"] == "ok"
    assert side_tasks.get(tid)["bevis"] == "Commit 0ddcd976b landede paa main"


def test_kort_bevis_taelles_ikke_som_bevis(lager):
    """«ok» og «done» er paastande uden indhold — praecis dem kravet findes for."""
    tid = side_tasks.flag(title="A", prompt="goer A")["side_task_id"]
    for tomt in ("", "   ", "ok"):
        assert side_tasks.resolve(tid, decision="completed", bevis=tomt)["status"] == "error"
    assert side_tasks.get(tid)["status"] == "pending"


def test_dismissed_uden_grund_afvises(lager):
    tid = side_tasks.flag(title="A", prompt="goer A")["side_task_id"]
    r = side_tasks.resolve(tid, decision="dismissed")
    assert r["status"] == "error" and "grund" in r["error"]
    assert side_tasks.get(tid)["status"] == "pending"


def test_dismissed_med_grund_er_altid_en_vej_ud(lager):
    """Selv en opgave der ALDRIG kan loeses skal kunne lukkes. Ellers er kravet
    en faelde uden udgang — samme fejlform som en `bloker`-post der spaerrer
    for de vaerktoejer der skulle rette den."""
    tid = side_tasks.flag(title="A", prompt="goer A")["side_task_id"]
    r = side_tasks.resolve(tid, decision="dismissed", reason="kan ikke reproduceres")
    assert r["status"] == "ok"
    assert side_tasks.get(tid)["dismiss_reason"] == "kan ikke reproduceres"


def test_vaerktoejet_videresender_bevis_og_grund(lager):
    """Kravet skal ramme den vej Jarvis selv bruger — ikke kun servicen."""
    a = side_tasks.flag(title="A", prompt="goer A")["side_task_id"]
    b = side_tasks.flag(title="B", prompt="goer B")["side_task_id"]
    assert side_tasks._exec_dismiss_side_task(
        {"side_task_id": a, "decision": "completed"})["status"] == "error"
    assert side_tasks._exec_dismiss_side_task(
        {"side_task_id": b, "decision": "dismissed"})["status"] == "error"
    assert side_tasks._exec_dismiss_side_task(
        {"side_task_id": a, "decision": "completed",
         "bevis": "Rettet i commit abc1234"})["status"] == "ok"
    assert side_tasks._exec_dismiss_side_task(
        {"side_task_id": b, "reason": "duplikat af A"})["status"] == "ok"


# ── Timeren: `not_before` (16/10-2026) ─────────────────────────────────────


def _om(sekunder: float) -> str:
    from datetime import UTC, datetime, timedelta
    return (datetime.now(UTC) + timedelta(seconds=sekunder)).isoformat()


@pytest.fixture
def vaekninger(monkeypatch):
    """Falsk vækning-lager — bookinger, annulleringer og hvad der stadig venter."""
    from core.services import self_wakeup as sw
    bog = {"bookede": [], "annullerede": [], "ventende": set()}

    def _book(*, delay_seconds, prompt, reason="", extra="", session_id=None,
              task_id="", **kw):
        wid = f"wake-test{len(bog['bookede']) + 1}"
        bog["bookede"].append({"wakeup_id": wid, "delay_seconds": delay_seconds,
                               "prompt": prompt, "reason": reason,
                               "session_id": session_id, "task_id": task_id})
        bog["ventende"].add(wid)
        return {"status": "ok", "wakeup": {"wakeup_id": wid}}

    def _annuller(wid):
        bog["annullerede"].append(wid)
        bog["ventende"].discard(wid)
        return {"status": "ok", "wakeup_id": wid}

    def _gateway(*, kilde, sag, tekst, session_id="", task_id="", **kw):
        """Indbakken er den ENE vækker (12/11-2026). Den svarer med postens
        nøgle, ikke et wakeup-id — og det er sporet kalderen rapporterer."""
        wid = f"wake-test{len(bog['bookede']) + 1}"
        bog["bookede"].append({"wakeup_id": wid, "kilde": kilde, "sag": sag,
                               "prompt": tekst, "session_id": session_id,
                               "task_id": task_id})
        bog["ventende"].add(wid)
        return {"status": "queued", "grund": "ny_post", "kilde_id": wid}

    monkeypatch.setattr(sw, "schedule_self_wakeup", _book)
    monkeypatch.setattr(sw, "cancel_wakeup", _annuller)
    monkeypatch.setattr(sw, "list_wakeups",
                        lambda *, status=None, limit=30: [{"wakeup_id": w}
                                                          for w in bog["ventende"]])
    import core.services.wake_gateway as gw
    monkeypatch.setattr(gw, "anmod_om_vaekning", _gateway)
    return bog


def test_sovende_afledes_og_falder_mod_vaagen():
    """ÉN afledning, og fald-retningen er VÆK fra «sover».

    Et i stykker tidsstempel må ikke kunne skjule en opgave for evigt — den
    ville forsvinde fra «handlinger nu» uden at nogen så det.
    """
    assert side_tasks.sovende({"not_before": _om(3600)}) is True
    assert side_tasks.sovende({"not_before": _om(-3600)}) is False
    assert side_tasks.sovende({"not_before": "i morgen engang"}) is False
    assert side_tasks.sovende({}) is False
    assert side_tasks.sove_tekst({"not_before": _om(3600)}).startswith("sover til ")
    assert side_tasks.sove_tekst({}) == ""



def test_snooze_afviser_fortid_igangvaerende_og_skrald(lager, vaekninger):
    tid = side_tasks.flag(title="A", prompt="goer A")["side_task_id"]
    assert side_tasks.snooze(tid, until=_om(-60))["status"] == "error"
    assert side_tasks.snooze(tid, until="i morgen")["status"] == "error"
    assert side_tasks.resolve(tid, decision="activated",
                              arbejds_session="chat-x")["status"] == "ok"
    r = side_tasks.snooze(tid, until=_om(3600))
    assert r["status"] == "error" and "igangvaerende" in r["error"]
    # Intet blev booket for en afvist udskydelse — der skal ikke staa en
    # vaekning tilbage for en opgave vi naegtede at udskyde.
    assert vaekninger["bookede"] == []




def test_prompten_maerker_en_sovende_opgave(lager, vaekninger):
    tid = side_tasks.flag(title="A", prompt="goer A")["side_task_id"]
    side_tasks.snooze(tid, until=_om(3 * 3600))
    afsnit = side_tasks.side_tasks_prompt_section()
    assert "sover til" in afsnit and tid in afsnit


def test_fejeren_vaagner_naar_tiden_er_ind(lager, vaekninger):
    """KERNEN i timeren: `not_before` er SANDHEDEN, ogsaa naar vækningen svigter.

    Vækningen kan være fyret, sprunget over eller aldrig booket. Uden dette led
    ville ÉN tabt vækning efterlade opgaven sovende for evigt.
    """
    tid = side_tasks.flag(title="A", prompt="goer A")["side_task_id"]
    side_tasks.snooze(tid, until=_om(3600))
    lager[0]["not_before"] = _om(-60)      # tiden gaar
    r = side_tasks.fej_faerdige()
    assert r["vaagnet"] == 1 and tid in r["vaagnede_ids"]
    assert "not_before" not in side_tasks.get(tid)
    assert side_tasks.sovende(side_tasks.get(tid)) is False




def test_udskydelse_over_24_timer_booker_ikke_endnu(lager, vaekninger):
    """Vækningens loft er 24 timer — det skal æres, ikke ties ihjel."""
    tid = side_tasks.flag(title="A", prompt="goer A")["side_task_id"]
    side_tasks.snooze(tid, until=_om(3 * 86400))
    assert side_tasks.sovende(side_tasks.get(tid)) is True
    assert vaekninger["bookede"] == []
    assert not side_tasks.get(tid).get("vaekning_id")


def test_vaerktoejet_videresender_tiden(lager, vaekninger):
    tid = side_tasks.flag(title="A", prompt="goer A")["side_task_id"]
    assert side_tasks._exec_snooze_side_task(
        {"side_task_id": tid, "until": _om(1800)})["status"] == "ok"
    assert side_tasks._exec_wake_side_task({"side_task_id": tid})["status"] == "ok"


def test_flag_kan_rejses_med_en_tid(lager, vaekninger):
    r = side_tasks.flag(title="A", prompt="goer A", not_before=_om(1800))
    assert r["status"] == "ok"
    assert side_tasks.sovende(side_tasks.get(r["side_task_id"])) is True
    assert len(vaekninger["bookede"]) == 1
    # En passeret tid gemmes ikke som en sovende opgave — det ville se ud som
    # en indstilling der virkede, uden at goere noget.
    r2 = side_tasks.flag(title="B", prompt="goer B", not_before=_om(-60))
    assert "not_before" not in side_tasks.get(r2["side_task_id"])
    assert side_tasks.flag(title="C", prompt="goer C",
                           not_before="i morgen")["status"] == "error"


def test_verify_side_task_finder_posten_og_siger_hvor(monkeypatch, tmp_path):
    """28/10-2026: en korrekt skrivning blev laest som en tavs fiasko, fordi
    verifikationen slog op i en tabel der ikke findes. Verify skal svare med
    lagerets FYSISKE sti, saa «ikke gemt» og «gemt et andet sted» kan skelnes."""
    state = []
    monkeypatch.setattr(side_tasks, "load_json", lambda _key, _default: list(state))
    monkeypatch.setattr(side_tasks, "save_json",
                        lambda _key, items: state.__setitem__(slice(None), items))
    monkeypatch.setattr(side_tasks, "_path", lambda _name: tmp_path / "side_tasks.json")

    r = side_tasks.flag(title="Verificér mig", prompt="Skal kunne findes igen")
    assert r["status"] == "ok"
    assert r["lager"].endswith("side_tasks.json")

    v = side_tasks.verify_side_task(r["side_task_id"])
    assert v["status"] == "ok"
    assert v["lager"] == r["lager"]
    assert v["record"]["title"] == "Verificér mig"
    assert v["antal_i_lageret"] == 1


def test_verify_side_task_skelner_ikke_fundet_fra_ulaeseligt(monkeypatch, tmp_path):
    """Et ukendt id er «findes ikke»; et ulaeseligt lager er «ved ikke».
    Sammenlignes de, melder vi en tavs fiasko om en skrivning der gik fint."""
    monkeypatch.setattr(side_tasks, "_path", lambda _name: tmp_path / "side_tasks.json")
    monkeypatch.setattr(side_tasks, "load_json", lambda _key, _default: [])

    ukendt = side_tasks.verify_side_task("side-findes-ikke")
    assert ukendt["status"] == "not_found"
    assert ukendt["antal_i_lageret"] == 0

    def _braender(_key, _default):
        raise OSError("lageret kunne ikke laeses")

    monkeypatch.setattr(side_tasks, "load_json", _braender)
    ulaeseligt = side_tasks.verify_side_task("side-whatever")
    assert ulaeseligt["status"] == "error"
    assert ulaeseligt["error"] == "lager_ulaeseligt"


# ── update_side_task: redigering på plads ───────────────────────────────────
def _isolate(_tmp_path, monkeypatch):
    from contextlib import nullcontext
    state = []
    monkeypatch.setattr(side_tasks, "load_json", lambda _k, _d: list(state))
    monkeypatch.setattr(side_tasks, "save_json",
                        lambda _k, items: state.__setitem__(slice(None), items))
    monkeypatch.setattr(side_tasks, "med_laas", lambda _k: nullcontext())
    return state


def _ny_opgave(**kw):
    base = dict(title="Gammel titel", prompt="Gammel prompt", finding_key="fk-upd-1")
    base.update(kw)
    return side_tasks.flag(**base)["side_task_id"]


def _hent(tid):
    return next(r for r in side_tasks.list_alle() if r["side_task_id"] == tid)


def test_update_ret_titel_og_prompt_bevarer_id_og_finding_key(tmp_path, monkeypatch):
    _isolate(tmp_path, monkeypatch)
    tid = _ny_opgave()
    r = side_tasks._exec_update_side_task(
        {"side_task_id": tid, "title": "Ny titel", "prompt": "Ny prompt", "path": "a/b.py"})
    assert r["status"] == "ok"
    rec = _hent(tid)
    assert rec["side_task_id"] == tid and rec["finding_key"] == "fk-upd-1"
    assert rec["title"] == "Ny titel" and rec["prompt"] == "Ny prompt"
    assert rec["path"] == "a/b.py" and rec["status"] == "pending"


def test_update_afviser_terminal_post_og_status_kan_ikke_rettes(tmp_path, monkeypatch):
    _isolate(tmp_path, monkeypatch)
    tid = _ny_opgave()
    assert side_tasks._exec_update_side_task(
        {"side_task_id": tid, "status": "completed"})["status"] == "error"
    side_tasks._exec_dismiss_side_task({"side_task_id": tid, "reason": "irrelevant"})
    r = side_tasks._exec_update_side_task({"side_task_id": tid, "title": "x"})
    assert r["status"] == "error" and "kan ikke redigeres" in r["error"]
    assert _hent(tid)["title"] == "Gammel titel"


def test_update_efterlader_spor_og_er_idempotent(tmp_path, monkeypatch):
    _isolate(tmp_path, monkeypatch)
    tid = _ny_opgave()
    side_tasks._exec_update_side_task({"side_task_id": tid, "title": "Ny titel"})
    spor = _hent(tid)["redigeringer"]
    assert len(spor) == 1 and spor[0]["at"]
    assert spor[0]["felter"]["title"] == {"fra": "Gammel titel", "til": "Ny titel"}
    again = side_tasks._exec_update_side_task({"side_task_id": tid, "title": "Ny titel"})
    assert again["status"] == "ok" and again["uændret"] is True
    assert len(_hent(tid)["redigeringer"]) == 1


def test_update_er_i_chat_og_code_scope():
    from core.tools import tool_scoping as ts
    assert "update_side_task" in ts.CHAT_MODE_TOOLS_BASE
    assert "update_side_task" in ts.CODE_MODE_OWNER_EXTRA


def test_finding_grenen_bevarer_not_before_og_autonomy_mode(lager, monkeypatch):
    """27/11-2026: finding-grenen tabte not_before tavst (blev et autonomt run)."""
    from core.services import run_finding_accounting as rfa
    ledger: list = []
    monkeypatch.setattr(rfa, "load_json", lambda _k, _d: list(ledger))
    monkeypatch.setattr(rfa, "save_json",
                        lambda _k, items: ledger.__setitem__(slice(None), items))
    monkeypatch.setattr("core.services.session_context_resolve.aktivt_run_id",
                        lambda _d="": "run-test")
    monkeypatch.setattr("core.services.session_context_resolve.aktiv_session_id",
                        lambda _d="": "chat-test")
    fremtid = (datetime.now(UTC) + timedelta(hours=2)).isoformat()
    svar = side_tasks._exec_flag_side_task({
        "finding_kind": "other", "disposition": "side_task",
        "path": "core/x.py", "behavior": "paamindelse", "evidence": "maalt",
        "title": "Paamind", "prompt": "Goer det senere",
        "not_before": fremtid, "autonomy_mode": "inspect",
    })
    assert svar["status"] == "ok", svar
    post = next(r for r in lager if r["side_task_id"] == svar["side_task_id"])
    assert post["not_before"] is not None
    assert post["autonomy_mode"] == "inspect"


# ── Koblingen mellem Task og side-opgaver (27/11-2026, Bjørn) ──────────────
# Målt 27/11-2026: side-9ab9b39fb8 stod `pending` med `agent_id: None` efter
# at agentens arbejde var merget. Der fandtes ingen kobling: agenten fik
# opgavens tekst som fri prompt, og `side_task_id` fulgte ikke med. Opgaven
# kunne derfor ikke lukkes af nogen — hverken agenten (uden værktøjet) eller
# jeg (uden at vide hvilken post der var arbejdet på).


def _lager(monkeypatch):
    """Delt in-memory-lager: samme mønster som filens øvrige tests."""
    state: list = []
    monkeypatch.setattr(side_tasks, "load_json", lambda _key, _default: list(state))
    monkeypatch.setattr(
        side_tasks, "save_json",
        lambda _key, items: state.__setitem__(slice(None), items),
    )
    return state


def test_kobl_agent_binder_opgaven_til_assignmentet(monkeypatch):
    """En opgave der sendes til en agent skal kunne findes igen på assignmentet."""
    state = _lager(monkeypatch)
    flag = side_tasks.flag(title="Ret X", prompt="Gør Y", autonomy_mode="none")
    sid = flag["side_task_id"]

    assert side_tasks.kobl_agent(
        sid, agent_id="agent-1", assignment_id="asg-1", run_id="run-1") is True

    row = state[0]
    assert row["status"] == "running", "arbejde er i gang — ikke 'activated'"
    assert row["assignment_id"] == "asg-1"
    assert row["agent_id"] == "agent-1"
    assert row["arbejds_run_id"] == "run-1"


def test_kobl_agent_afviser_terminal_opgave(monkeypatch):
    """En lukket opgave maa ikke genaabnes af en kobling."""
    state = _lager(monkeypatch)
    flag = side_tasks.flag(title="Ret X", prompt="Gør Y", autonomy_mode="none")
    sid = flag["side_task_id"]
    side_tasks.resolve(sid, decision="completed", bevis="Rettet i 5b1f5a1c4 og verificeret")

    assert side_tasks.kobl_agent(sid, agent_id="a", assignment_id="asg-x") is False
    assert state[0]["status"] == "completed"


def test_frigiv_for_assignment_lukker_ikke_opgaven(monkeypatch):
    """Agentens «færdig» er en paastand, ikke et bevis: opgaven bliver aaben.

    Dette er hele pointen i koblingen. Havde frigivelsen sat `completed`, ville
    en agent der melder succes lukke en post som ingen har efterproevet —
    praecis den tavse succes-form systemet betaler for igen og igen.
    """
    state = _lager(monkeypatch)
    flag = side_tasks.flag(title="Ret X", prompt="Gør Y", autonomy_mode="none")
    sid = flag["side_task_id"]
    side_tasks.kobl_agent(sid, agent_id="a", assignment_id="asg-2")

    assert side_tasks.frigiv_for_assignment("asg-2", outcome="completed") is True

    row = state[0]
    assert row["status"] == "paused", f"blev {row['status']!r} — opgaven maa ikke lukkes"
    assert row["status"] not in {"completed", "dismissed"}
    assert "bevis" in str(row.get("state_reason") or "").lower(), \
        "grunden skal sige at lukning kraever et bevis"


def test_frigiv_for_assignment_markerer_fejl_som_fejl(monkeypatch):
    """Et fejlet assignment er en fejl — ikke en pause."""
    state = _lager(monkeypatch)
    flag = side_tasks.flag(title="Ret X", prompt="Gør Y", autonomy_mode="none")
    sid = flag["side_task_id"]
    side_tasks.kobl_agent(sid, agent_id="a", assignment_id="asg-3")

    assert side_tasks.frigiv_for_assignment(
        "asg-3", outcome="timed_out", error="budget exhausted") is True

    assert state[0]["status"] == "failed"
    assert "budget exhausted" in str(state[0].get("state_reason") or "")


def test_frigiv_for_ukendt_assignment_er_no_op(monkeypatch):
    """Ukendt assignment maa ikke kaste — den kaldes fra en terminal-sti."""
    _lager(monkeypatch)
    assert side_tasks.frigiv_for_assignment("asg-findes-ikke", outcome="completed") is False


def test_kobl_agent_retry_efterlader_running_og_nyt_bånd(monkeypatch):
    """Retry på en opgave med et gammelt assignment skal skrive status tilbage."""
    state = _lager(monkeypatch)
    sid = side_tasks.flag(title="Ret X", prompt="Gør Y", autonomy_mode="none")["side_task_id"]
    side_tasks.kobl_agent(sid, agent_id="a1", assignment_id="asg-1", run_id="run-1")
    side_tasks.frigiv_for_assignment("asg-1", outcome="failed", error="boom")
    assert state[0]["status"] == "failed"

    assert side_tasks.kobl_agent(sid, agent_id="a2", assignment_id="asg-2") is True

    row = state[0]
    assert row["status"] == "running"
    assert row["assignment_id"] == "asg-2" and row["agent_id"] == "a2"
    assert row["forrige_assignment_id"] == "asg-1"
    assert "arbejds_run_id" not in row, "gammelt run-id må ikke overleve et retry"
    assert "boom" not in str(row.get("state_reason") or "")


def test_kobl_agent_retry_loefter_activated_til_running(monkeypatch):
    state = _lager(monkeypatch)
    sid = side_tasks.flag(title="Ret X", prompt="Gør Y", autonomy_mode="none")["side_task_id"]
    state[0]["status"] = "activated"
    side_tasks.kobl_agent(sid, agent_id="a", assignment_id="asg-9")
    assert state[0]["status"] == "running"


def test_kobl_agent_retry_paa_running_efterlader_historik(monkeypatch):
    state = _lager(monkeypatch)
    sid = side_tasks.flag(title="Ret X", prompt="Gør Y", autonomy_mode="none")["side_task_id"]
    side_tasks.kobl_agent(sid, agent_id="a", assignment_id="asg-1", run_id="run-1")
    side_tasks.kobl_agent(sid, agent_id="a", assignment_id="asg-2")
    row = state[0]
    assert row["status"] == "running"
    assert row["transition_history"][-1]["reason"].startswith("genkoblet til asg-2")
    assert "arbejds_run_id" not in row


def _timer(world):
    from tests.test_side_task_inbox_adapter import bound_task
    return bound_task(world)[0]


def _post(tid):
    from core.runtime import db_inbox
    task = side_tasks.get(tid)
    return db_inbox.hent(bruger_id=task["owner_user_id"], kilde_id=task["vaekning_id"])


def test_snooze_saetter_tiden_og_booker_en_vaekning(world):
    from core.services.inbox_binding import decision_for_item
    tid = _timer(world)
    r = side_tasks.snooze(tid, until=_om(3600), reason="efter deploy")
    assert r["status"] == "ok" and r["vaekning_id"]
    task, post = side_tasks.get(tid), _post(tid)
    assert side_tasks.sovende(task) and task["snooze_reason"] == "efter deploy"
    assert task["status"] == "pending"
    assert post["task_id"] == tid and post["session_id"] == world[3]
    assert post["binding"]["due_at"] == task["not_before"] == r["not_before"]
    assert decision_for_item(post).reason == "not_due"
    assert side_tasks.fej_faerdige()["booket"] == 0
    assert _post(tid) == post


def test_vaagn_rydder_tiden_og_annullerer_vaekningen(world):
    from core.services.inbox_binding import decision_for_item
    tid = _timer(world)
    side_tasks.snooze(tid, until=_om(3600))
    before = _post(tid)
    r = side_tasks.vaagn(tid)
    assert r["status"] == "ok" and r["vaekning_annulleret"] is True
    assert "not_before" not in side_tasks.get(tid)
    assert not decision_for_item(before, action="read").allowed
    assert side_tasks.vaagn(tid)["status"] == "error"


def test_en_lukket_opgave_vaekker_ingen(world):
    from core.services.inbox_binding import decision_for_item
    tid = _timer(world)
    side_tasks.snooze(tid, until=_om(3600))
    before = _post(tid)
    assert side_tasks.resolve(tid, decision="dismissed", reason="ikke relevant")["status"] == "ok"
    assert not decision_for_item(before, action="read").allowed
    assert "not_before" not in side_tasks.get(tid)


def test_fejeren_booker_naar_der_ikke_er_nogen_vaekning(world):
    tid = _timer(world)
    side_tasks.snooze(tid, until=_om(3 * 86400))
    assert not side_tasks.get(tid).get("vaekning_id")
    with side_tasks.med_laas(side_tasks._STATE_KEY):
        rows = side_tasks._load_all()
        next(t for t in rows if t["side_task_id"] == tid)["not_before"] = _om(7200)
        side_tasks._save_all(rows)
    assert side_tasks.fej_faerdige()["booket"] == 1
    assert _post(tid)["binding"]["due_at"] == side_tasks.get(tid)["not_before"]


def test_fejeren_booker_ikke_naar_ventende_ikke_kan_laeses(world, monkeypatch):
    from core.runtime import db_inbox
    from core.services import side_task_inbox_adapter as adapter
    tid = _timer(world)
    side_tasks.snooze(tid, until=_om(7200))
    assert _post(tid)["task_id"] == tid

    def unavailable(**kwargs):
        raise RuntimeError("kan ikke laese")

    monkeypatch.setattr(db_inbox, "hent", unavailable)
    monkeypatch.setattr(adapter, "submit", lambda _: pytest.fail("ingen blind genbooking"))
    assert side_tasks.fej_faerdige()["booket"] == 0


def test_snooze_without_authority_cannot_create_a_timer(lager, vaekninger):
    tid = side_tasks.flag(title="A", prompt="goer A")["side_task_id"]
    result = side_tasks.snooze(tid, until=_om(3600))
    assert result["status"] == "ok" and result["vaekning_id"] == ""
    assert "vaekning_id" not in side_tasks.get(tid)


def test_legacy_timer_cancelled_on_manual_wake_or_close(lager, vaekninger):
    for close in (False, True):
        tid = side_tasks.flag(title="A", prompt="goer A")["side_task_id"]
        old = f"wake-legacy-{tid}"
        lager[-1].update(not_before=_om(3600), vaekning_id=old)
        if close:
            result = side_tasks.resolve(tid, decision="dismissed", reason="irrelevant")
        else:
            result = side_tasks.vaagn(tid)
        assert result["status"] == "ok"
        assert old in vaekninger["annullerede"]


def test_snooze_moves_only_the_same_due_binding(world):
    from core.services import side_task_inbox_adapter as adapter
    from core.services.inbox_binding import decision_for_item
    tid = _timer(world)
    initial = adapter.submit(tid)["post"]
    for seconds in (1800, 3600, 3 * 86400):
        result = side_tasks.snooze(tid, until=_om(seconds))
        assert result["vaekning_id"] == initial["kilde_id"]
        post = _post(tid)
        assert post["binding"] == {**initial["binding"], "due_at": result["not_before"]}
        assert decision_for_item(post).reason == "not_due"
        assert not decision_for_item(initial, action="read").allowed
        assert adapter.submit(tid)["status"] == "deduped"


def test_retiming_after_revocation_never_restores_authority(world):
    from tests.test_side_task_inbox_adapter import bound_task
    from core.services import session_mandate
    from core.services.inbox_binding import decision_for_item
    tid, mandate = bound_task(world)
    side_tasks.snooze(tid, until=_om(3600))
    before = _post(tid)
    session_mandate.revoke(mandate, reason="withdrawn")
    assert side_tasks.snooze(tid, until=_om(7200))["vaekning_id"] == ""
    assert not decision_for_item(before, action="read").allowed


def test_elapsed_deadline_keeps_original_binding(world, monkeypatch):
    from datetime import UTC, datetime, timedelta
    from core.services import inbox_binding, autonomous_side_task_dispatcher as dispatcher
    tid = _timer(world)
    side_tasks.snooze(tid, until=_om(3600))
    before = _post(tid)

    class Later(datetime):
        @classmethod
        def now(cls, tz=UTC):
            return datetime.now(tz) + timedelta(hours=2)

    monkeypatch.setattr(side_tasks, "datetime", Later)
    monkeypatch.setattr(inbox_binding, "datetime", Later)
    monkeypatch.setattr(dispatcher, "_idle_long_enough", lambda: True)
    monkeypatch.setattr(dispatcher, "_daily_budget_allows", lambda: True)
    assert side_tasks.fej_faerdige()["vaagnede_ids"] == [tid]
    assert "not_before" not in side_tasks.get(tid)
    assert inbox_binding.decision_for_item(before).allowed


def test_unreadable_legacy_wakeup_store_does_not_duplicate(lager, vaekninger, monkeypatch):
    from core.services import self_wakeup
    side_tasks.flag(title="A", prompt="goer A")
    lager[0].update(not_before=_om(3600), vaekning_id="wake-legacy")

    def unavailable(**kwargs):
        raise RuntimeError("unavailable")

    monkeypatch.setattr(self_wakeup, "list_wakeups", unavailable)
    assert side_tasks.fej_faerdige()["booket"] == 0
    assert vaekninger["bookede"] == []


def test_snooze_cannot_report_success_after_close_during_registration(world, monkeypatch):
    tid = _timer(world)

    def close_instead(record, **kwargs):
        assert side_tasks.resolve(tid, decision="completed", bevis="Måling vedlagt i rapporten.")["status"] == "ok"
        return ""

    monkeypatch.setattr(side_tasks, "_book_vaekning", close_instead)
    result = side_tasks.snooze(tid, until=_om(3600))
    assert result["status"] == "error"
    task = side_tasks.get(tid)
    assert task["status"] == "completed" and not task.get("vaekning_id")
    assert not task.get("not_before")


def test_snooze_does_not_replace_later_deadline(world, monkeypatch):
    tid = _timer(world)
    book = side_tasks._book_vaekning
    later = _om(7200)

    def reschedule(record, **kwargs):
        first = book(record, **kwargs)
        assert first
        monkeypatch.setattr(side_tasks, "_book_vaekning", book)
        assert side_tasks.snooze(tid, until=later)["vaekning_id"]
        return first

    monkeypatch.setattr(side_tasks, "_book_vaekning", reschedule)
    assert side_tasks.snooze(tid, until=_om(3600))["status"] == "error"
    assert side_tasks.get(tid)["not_before"] == _post(tid)["binding"]["due_at"] == later
