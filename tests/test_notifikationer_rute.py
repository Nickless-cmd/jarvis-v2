# tests/test_notifikationer_rute.py
from __future__ import annotations

import pytest


@pytest.fixture()
def klient(isolated_runtime, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from apps.api.jarvis_api.routes import notifikationer as rute

    monkeypatch.setattr(rute, "_nuvaerende_bruger", lambda: ("bjorn", True))
    app = FastAPI()
    app.include_router(rute.router)
    return TestClient(app)


def test_feed_returnerer_aabne_med_antal(klient, monkeypatch) -> None:
    from core.services import notifikationer as n
    from core.services import approval_runtime

    n.opret(user_id="bjorn", slags="reminder", kilde="egen", titel="Husk mælk")
    monkeypatch.setattr(approval_runtime, "state", lambda aid: None)

    svar = klient.get("/notifikationer").json()
    assert svar["antal"] == 1
    assert svar["poster"][0]["titel"] == "Husk mælk"


def test_afgoer_en_godkendelse_kalder_decide(klient, monkeypatch) -> None:
    from core.services import notifikationer as n
    from core.services import approval_runtime

    nid = n.opret(user_id="bjorn", slags="approval", kilde="approval",
                  ref="a-1", titel="X")
    kaldt = {}
    monkeypatch.setattr(approval_runtime, "decide",
                        lambda aid, **kw: kaldt.update({"id": aid, **kw}) or {"ok": True})

    svar = klient.post(f"/notifikationer/{nid}/afgoer", json={"approved": True})
    assert svar.json()["ok"] is True
    assert kaldt["id"] == "a-1"
    assert kaldt["approved"] is True
    assert kaldt["answered_by"] == "bjorn"


def test_ruten_lukker_med_udfaldet_naar_svaret_gik_igennem(klient, monkeypatch) -> None:
    """Ruten lukker — men KUN naar decide() svarede ok, og MED udfaldet.

    Den gamle regel var «ruten lukker aldrig». Den var for grov i den anden
    ende: naar svaret ER sendt, venter ejeren ikke laengere, og historikken
    skal kunne se HVAD han svarede. Uden udfaldet her blev baade et ja og et
    nej lukket af hydreringen som «superseded» — to modsatte svar med samme
    ord, og «Tidligere»-fanen ville vaere tavs om hvad der var sket.
    """
    from core.services import notifikationer as n
    from core.services import approval_runtime

    nid = n.opret(user_id="bjorn", slags="approval", kilde="approval", ref="a-1", titel="X")
    monkeypatch.setattr(approval_runtime, "decide", lambda aid, **kw: {"ok": True})
    klient.post(f"/notifikationer/{nid}/afgoer", json={"approved": False})

    assert n.aabne("bjorn", er_owner=True) == []
    assert [r["udfald"] for r in n.afsluttede("bjorn")] == ["afvist"]


def test_ruten_lukker_IKKE_naar_decide_fejler(klient, monkeypatch) -> None:
    """Den DEL af den gamle regel der stadig gaelder, staar uaendret: et svar
    der IKKE gik igennem maa ikke fjerne kortet fra den der stadig venter."""
    from core.services import notifikationer as n
    from core.services import approval_runtime

    nid = n.opret(user_id="bjorn", slags="approval", kilde="approval", ref="a-1", titel="X")
    monkeypatch.setattr(approval_runtime, "decide",
                        lambda aid, **kw: {"status": "error", "error": "Kortet er væk."})
    klient.post(f"/notifikationer/{nid}/afgoer", json={"approved": True})

    assert len(n.aabne("bjorn", er_owner=True)) == 1
    assert n.afsluttede("bjorn") == []


def test_tidligere_returnerer_de_afgjorte_og_kun_dem(klient, monkeypatch) -> None:
    """Historikken: de klarede med deres udfald — og den aabne er IKKE med."""
    from core.services import notifikationer as n
    from core.services import approval_runtime

    aaben = n.opret(user_id="bjorn", slags="reminder", kilde="egen", titel="Husk mælk")
    lukket = n.opret(user_id="bjorn", slags="approval", kilde="approval", ref="a-1", titel="X")
    n.luk(lukket, "godkendt")
    monkeypatch.setattr(approval_runtime, "state", lambda aid: None)

    svar = klient.get("/notifikationer/tidligere").json()
    assert svar["antal"] == 1
    assert svar["poster"][0]["titel"] == "X"
    assert svar["poster"][0]["udfald_tekst"] == "Godkendt af dig"
    assert svar["poster"][0]["kan_afgoere"] is False
    assert all(p["id"] != aaben for p in svar["poster"])


def test_tidligere_uden_login_giver_401(klient, monkeypatch) -> None:
    """Samme regel som feed(): en tom liste og «jeg kunne ikke spoerge» maa
    ikke se ens ud."""
    from apps.api.jarvis_api.routes import notifikationer as rute

    monkeypatch.setattr(rute, "_nuvaerende_bruger", lambda: (None, True))
    assert klient.get("/notifikationer/tidligere").status_code == 401


def test_afgoer_afviser_en_raekke_der_ikke_kan_afgoeres(klient) -> None:
    from core.services import notifikationer as n

    nid = n.opret(user_id="bjorn", slags="reminder", kilde="egen", titel="X")
    svar = klient.post(f"/notifikationer/{nid}/afgoer", json={"approved": True}).json()
    assert svar["ok"] is False
    assert "kan ikke" in svar["fejl"]


def test_afgoer_afviser_en_anden_brugers_raekke(klient, monkeypatch) -> None:
    """Ellers kunne et id gaettet fra en anden bruger afgoeres herfra."""
    from core.services import notifikationer as n
    from core.services import approval_runtime

    nid = n.opret(user_id="mikkel", slags="approval", kilde="approval", ref="a-9", titel="X")
    monkeypatch.setattr(approval_runtime, "decide",
                        lambda aid, **kw: pytest.fail("maatte ikke kaldes"))
    svar = klient.post(f"/notifikationer/{nid}/afgoer", json={"approved": True}).json()
    assert svar["ok"] is False


def test_afgoer_laeser_decides_fejl_og_oversaetter_den(klient, monkeypatch) -> None:
    """Kernefejlen: decide() rejser ikke ved almindelige fejl, den returnerer
    {"status": "error", ...} roligt. Ignoreres returvaerdien, faar klienten
    ok=True for et svar der aldrig blev sendt. Denne udgang ("Approval not
    found or expired") er engelsk og skal oversaettes til brugeren."""
    from core.services import notifikationer as n
    from core.services import approval_runtime

    nid = n.opret(user_id="bjorn", slags="approval", kilde="approval",
                  ref="a-1", titel="X")
    monkeypatch.setattr(
        approval_runtime, "decide",
        lambda aid, **kw: {"error": "Approval not found or expired", "status": "error"},
    )

    svar = klient.post(f"/notifikationer/{nid}/afgoer", json={"approved": True}).json()
    assert svar["ok"] is False
    assert "engelsk" not in svar["fejl"].lower()
    assert "found or expired" not in svar["fejl"]
    assert "udloebet" in svar["fejl"] or "findes ikke" in svar["fejl"]


def test_afgoer_lykkes_svarer_stadig_ok_true(klient, monkeypatch) -> None:
    """Regressionsvaern: en reel succes (status != "error") skal stadig give
    ok=True, som foer denne rettelse."""
    from core.services import notifikationer as n
    from core.services import approval_runtime

    nid = n.opret(user_id="bjorn", slags="approval", kilde="approval",
                  ref="a-1", titel="X")
    monkeypatch.setattr(
        approval_runtime, "decide",
        lambda aid, **kw: {"status": "ok", "tool": "bash", "result_text": "1\n",
                           "chat_persisted": True},
    )

    svar = klient.post(f"/notifikationer/{nid}/afgoer", json={"approved": True}).json()
    assert svar["ok"] is True
    assert svar["fejl"] == ""


def test_afgoer_allerede_besvaret_oversaettes(klient, monkeypatch) -> None:
    from core.services import notifikationer as n
    from core.services import approval_runtime

    nid = n.opret(user_id="bjorn", slags="approval", kilde="approval",
                  ref="a-1", titel="X")
    monkeypatch.setattr(
        approval_runtime, "decide",
        lambda aid, **kw: {"error": "Approval already resolved", "status": "error"},
    )

    svar = klient.post(f"/notifikationer/{nid}/afgoer", json={"approved": True}).json()
    assert svar["ok"] is False
    assert "already resolved" not in svar["fejl"]
    assert "besvaret" in svar["fejl"]


def test_afgoer_krydsbruger_fejl_vises_uaendret(klient, monkeypatch) -> None:
    """Denne fejltekst er allerede dansk fra resolve_pending_approval() —
    oversaettelses-tabellen skal lade den passere uaendret."""
    from core.services import notifikationer as n
    from core.services import approval_runtime

    nid = n.opret(user_id="bjorn", slags="approval", kilde="approval",
                  ref="a-1", titel="X")
    monkeypatch.setattr(
        approval_runtime, "decide",
        lambda aid, **kw: {
            "status": "error",
            "tool": "bash",
            "error": "Den godkendelse tilhoerer en anden bruger.",
            "result_text": "[Godkendelsen tilhoerer en anden bruger]",
            "chat_persisted": False,
        },
    )

    svar = klient.post(f"/notifikationer/{nid}/afgoer", json={"approved": True}).json()
    assert svar["ok"] is False
    assert svar["fejl"] == "Den godkendelse tilhoerer en anden bruger."


def test_afgoer_udloebet_fejl_vises_uaendret(klient, monkeypatch) -> None:
    from core.services import notifikationer as n
    from core.services import approval_runtime

    nid = n.opret(user_id="bjorn", slags="approval", kilde="approval",
                  ref="a-1", titel="X")
    monkeypatch.setattr(
        approval_runtime, "decide",
        lambda aid, **kw: {
            "status": "error",
            "tool": "bash",
            "error": "Godkendelsen er udloebet (2.0 timer gammel). Bed om "
                     "handlingen igen, saa laver jeg et nyt kort.",
            "result_text": "[Godkendelsen er udloebet: 2.0 timer gammel]",
            "chat_persisted": False,
        },
    )

    svar = klient.post(f"/notifikationer/{nid}/afgoer", json={"approved": True}).json()
    assert svar["ok"] is False
    assert "udloebet" in svar["fejl"]


def test_afgoer_broen_afviste_fejl_vises_uaendret(klient, monkeypatch) -> None:
    from core.services import notifikationer as n
    from core.services import approval_runtime

    nid = n.opret(user_id="bjorn", slags="approval", kilde="approval",
                  ref="a-1", titel="X")
    monkeypatch.setattr(
        approval_runtime, "decide",
        lambda aid, **kw: {
            "status": "error",
            "tool": "bash",
            "error": "Godkendelsen kunne ikke overtages: raekken var laast",
            "result_text": "[Godkendelsen kunne ikke overtages: raekken var laast]",
            "chat_persisted": False,
            "approval_id": "a-1",
        },
    )

    svar = klient.post(f"/notifikationer/{nid}/afgoer", json={"approved": True}).json()
    assert svar["ok"] is False
    assert "kunne ikke overtages" in svar["fejl"]


def test_afgoer_kaldet_aendret_fejl_vises_uaendret(klient, monkeypatch) -> None:
    from core.services import notifikationer as n
    from core.services import approval_runtime

    nid = n.opret(user_id="bjorn", slags="approval", kilde="approval",
                  ref="a-1", titel="X")
    monkeypatch.setattr(
        approval_runtime, "decide",
        lambda aid, **kw: {
            "status": "error",
            "tool": "bash",
            "error": "Kaldet har aendret sig siden du godkendte det. Bed om "
                     "handlingen igen.",
            "result_text": "[Kaldet har aendret sig siden godkendelsen]",
            "chat_persisted": False,
        },
    )

    svar = klient.post(f"/notifikationer/{nid}/afgoer", json={"approved": True}).json()
    assert svar["ok"] is False
    assert "aendret sig" in svar["fejl"]


def test_set_lukker_en_uden_handling(klient) -> None:
    from core.services import notifikationer as n

    nid = n.opret(user_id="bjorn", slags="reminder", kilde="egen", titel="X")
    assert klient.post(f"/notifikationer/{nid}/set").json()["ok"] is True
    assert n.aabne("bjorn", er_owner=True) == []


# ── V6 (2026-09-22): «tom» lignede «brudt» ved roden ────────────────────────
# Uden en bunden bruger svarede `GET /notifikationer` 200 OK med
# {"poster": [], "antal": 0} — praecis samme form som en AEGTE tom feed.
# Klienterne viser saa «Ingen notifikationer — alt er klaret», og et
# udloebet token ser ud som «du er helt ajour».
def test_feed_uden_bruger_giver_401_ikke_et_tomt_svar(isolated_runtime, monkeypatch) -> None:
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from apps.api.jarvis_api.routes import notifikationer as rute

    monkeypatch.setattr(rute, "_nuvaerende_bruger", lambda: (None, True))
    app = FastAPI()
    app.include_router(rute.router)
    klient = TestClient(app)

    svar = klient.get("/notifikationer")
    assert svar.status_code == 401, (
        "et manglende token gav 200 OK med en TOM feed — umuligt at skelne "
        "fra at rent faktisk vaere ajour"
    )


def _indsæt_run(run_id: str, *, status: str = "completed", svar: str = "") -> None:
    from core.runtime.db import connect
    from core.runtime.db_visible import ensure_visible_tables
    with connect() as conn:
        ensure_visible_tables(conn)
        conn.execute(
            "INSERT INTO visible_runs"
            " (run_id, lane, provider, model, status, finished_at, text_preview)"
            " VALUES (?,?,?,?,?,?,?)",
            (run_id, "primary", "deepseek", "m", status,
             "2026-09-26T07:00:00+00:00", svar))
        conn.commit()


def test_feed_taeller_venter_uden_svar(klient, monkeypatch) -> None:
    """To tal: `antal` er alt aabent, `venter` er dem der kraever et svar.

    Maalt 26/9-2026 stod 100 `run_done` aabne samtidig. Et enkelt tal gjorde
    klokken til en konstant «9+» hvor intet ventede — forskellen skal kunne
    ses af klienten.
    """
    from core.services import notifikationer as n
    from core.services import approval_runtime

    monkeypatch.setattr(approval_runtime, "alle_pending_for_owner", lambda uid: [])
    _indsæt_run("r-1", svar="svaret")
    n.opret(user_id="bjorn", slags="reminder", kilde="egen", titel="Husk mælk")
    n.opret(user_id="bjorn", slags="run_done", kilde="run", ref="r-1",
            session_id="chat-x", titel="Svar klar")

    svar = klient.get("/notifikationer").json()
    assert svar["antal"] == 2
    assert svar["venter"] == 1


def test_feed_springer_svar_fra_aktiv_session_over(klient, monkeypatch) -> None:
    """`?aktiv=` er den samtale klienten SIDDER I. Svar fra den skjules."""
    from core.services import notifikationer as n
    from core.services import approval_runtime

    monkeypatch.setattr(approval_runtime, "alle_pending_for_owner", lambda uid: [])
    _indsæt_run("r-1")
    _indsæt_run("r-2")
    n.opret(user_id="bjorn", slags="run_done", kilde="run", ref="r-1",
            session_id="chat-her", titel="Svar klar i «her»")
    n.opret(user_id="bjorn", slags="run_done", kilde="run", ref="r-2",
            session_id="chat-der", titel="Svar klar i «der»")

    uden = klient.get("/notifikationer").json()
    assert uden["antal"] == 2

    med = klient.get("/notifikationer", params={"aktiv": "chat-her"}).json()
    assert med["antal"] == 1
    assert med["poster"][0]["titel"] == "Svar klar i «der»"


def test_feed_holder_event_loop_frit_og_deler_kun_samtidige_ens_opslag(monkeypatch):
    import asyncio
    import threading
    from apps.api.jarvis_api.routes import notifikationer as route

    calls = []
    ready = threading.Event()
    release = threading.Event()
    main_thread = threading.get_ident()

    def slow(uid, *, er_owner, aktiv_session):
        assert threading.get_ident() != main_thread
        calls.append((uid, er_owner, aktiv_session))
        ready.set()
        assert release.wait(3)
        return [{"slags": "reminder", "titel": uid}]

    monkeypatch.setattr(route._hyd, "feed", slow)

    async def verify():
        first = asyncio.create_task(route._hent_feed("a", False, "x"))
        assert await asyncio.to_thread(ready.wait, 1)
        again = asyncio.create_task(route._hent_feed("a", False, "x"))
        other = asyncio.create_task(route._hent_feed("b", False, "x"))
        different = asyncio.create_task(route._hent_feed("a", False, "y"))
        await asyncio.sleep(0)
        first.cancel()
        release.set()
        with pytest.raises(asyncio.CancelledError):
            await first
        a, b, _ = await asyncio.gather(again, other, different)
        assert a[0]["titel"] == "a"
        assert b[0]["titel"] == "b"
        assert sorted(calls) == [("a", False, "x"), ("a", False, "y"), ("b", False, "x")]
        assert not route._feeds
        await route._hent_feed("a", False, "x")
        assert len(calls) == 4

    asyncio.run(verify())
