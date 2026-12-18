"""Epoch og heartbeat: to signaler der ikke maa blandes sammen.

Maalt 8/12-2026 (Bjoern, efter GPT/Muse-review): revisionen er en
AENDRINGS-detektor, men `_REV` er proces-global. En servergenstart nulstiller
den til 0 mens iframen beholder sin `sidsteRev` — saa kan en frisk ramme blive
afvist som foraeldet, og fladen ser doed ud efter en genstart.

Samme review: uden en SEPARAT heartbeat ville en flade med uaendrede data se
foraeldet ud alene fordi indholdet ikke skiftede. Foraeldelse skal betyde «jeg
har ikke hoert fra kilden», ikke «tallet er det samme».

Testene her beviser begge, og at revisionen stadig er en aendrings-detektor.
"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

_ROD = Path(__file__).resolve().parents[1]


def _modul(sti: str, navn: str):
    spec = importlib.util.spec_from_file_location(navn, _ROD / sti)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture()
def live():
    return _modul("apps/api/jarvis_api/routes/widgets_live.py", "widgets_live_epoch_testmod")


@pytest.fixture()
def dok():
    return _modul("core/services/widget_dokument.py", "widget_dokument_epoch_testmod")


def test_epoken_findes_og_er_kort_og_unik(live):
    """Epoken skal vaere en proces-identitet, ikke et tidsstempel."""
    ep = getattr(live, "_EPOCH", None)
    assert isinstance(ep, str) and ep, "broen skal baere en epoch"
    assert 8 <= len(ep) <= 32, f"epoch-laengde {len(ep)} er ikke en kompakt generation-id"


def test_to_modul_loads_giver_forskellig_epoch(live):
    """En NY proces skal have en NY epoch — ellers kan klienten ikke se genstarten."""
    anden = _modul("apps/api/jarvis_api/routes/widgets_live.py", "widgets_live_epoch_testmod_2")
    assert anden._EPOCH != live._EPOCH, "to processer fik samme epoch — saa er den ikke en generation"


def test_revisionen_er_stadig_en_aendringsdetektor(live):
    """Epoch maa ikke svække den eksisterende revisionsregel."""
    foerste = {"tid": "2026-12-08T19:00:00+00:00", "load1": 1.5, "x": 1}
    samme_nyt_tid = {"tid": "2026-12-08T19:05:00+00:00", "load1": 1.5, "x": 1}
    aendret = {"tid": "2026-12-08T19:05:00+00:00", "load1": 2.9, "x": 1}

    r1 = live._revision_for("system", foerste)
    r2 = live._revision_for("system", samme_nyt_tid)
    assert r2 == r1, "uaendret indhold gav en ny revision — saa er den en tick-taeller"

    r3 = live._revision_for("system", aendret)
    assert r3 > r2, "en faktisk aendring gav ingen ny revision"


def test_sandkassen_skelner_heartbeat_fra_data(dok):
    """Heartbeat skal nulstille uret UDEN at kalde abonnenterne med data.

    Ret 9/12-2026 (GPT-review): rammens art ligger i `ramme`, ikke i `type`.
    Laa begge i `type`, kraevede heartbeat-grenen at typen var baade
    'jarvis-live' og 'heartbeat' — den var derfor utilgaengelig.
    """
    js = dok._live_js("system", 20_000)
    assert "'heartbeat'" in js, "sandkassen skal kende heartbeat-typen"
    # Heartbeat-grenen skal staa FOER revisionsfilteret og returnere.
    hb = js.find("d.ramme === 'heartbeat'")
    rev_filter = js.find("rev <= sidsteRev")
    assert hb != -1 and rev_filter != -1, "heartbeat skal laeses af `ramme`, ikke af `type`"
    assert hb < rev_filter, "heartbeat skal afgoeres foer revisionsfilteret"
    assert "arm(); return;" in js, "heartbeat skal nulstille uret og returnere"


def test_transporttypen_og_rammetypen_er_adskilt(dok):
    """`type` er TRANSPORTEN ('jarvis-live'); `ramme` er rammens art.

    Det er praecis den fejl GPT fandt: én type kan ikke vaere baade
    transporten og rammens art, og en gren der kraever begge er doed kode.
    """
    js = dok._live_js("system", 20_000)
    assert "d.type !== 'jarvis-live'" in js, "transporttypen skal stadig kraeves"
    assert "d.type === 'heartbeat'" not in js, (
        "heartbeat maa ikke afgoeres paa transporttypen — grenen kan aldrig naas"
    )
    assert "d.ramme === 'heartbeat'" in js


def test_sandkassen_nulstiller_revisionen_ved_ny_epoch(dok):
    """Efter en servergenstart skal en frisk ramme ikke afvises som foraeldet."""
    js = dok._live_js("system", 20_000)
    assert "ep !== EPOCH" in js, "sandkassen skal sammenligne epoch"
    assert "EPOCH = ep" in js and "sidsteRev = -1" in js, (
        "en ny epoch skal rydde revisionstaellingen, ellers afvises rev 1 <= 7"
    )


def test_data_tag_og_live_tag_er_json_ikke_kode(dok):
    """Datakontrakten maa ikke svækkes af epoch-tilfoejelsen."""
    tag = dok._live_tag({"kilde": "system", "stale_efter_s": 20})
    assert '<script type="application/json" id="jarvis-live">' in tag
    assert "\\u003c" not in tag or "<" not in tag.split(">", 1)[1]
    indre = tag.split(">", 1)[1].rsplit("<", 1)[0]
    json.loads(indre)  # skal kunne parses — en ugyldig escape ville kaste her


async def _foerste_ramme(response):
    blok = await response.body_iterator.__anext__()
    await response.body_iterator.aclose()
    tekst = blok.decode() if isinstance(blok, bytes) else blok
    assert tekst.startswith("data: ") and tekst.endswith("\n\n")
    return json.loads(tekst[6:-2])


@pytest.mark.asyncio
async def test_reconnect_med_gammelt_epoch_faar_frisk_snapshot_revision_1(live, monkeypatch):
    """Et brud ville lade klienten vente paa en delta fra en afsluttet generation."""
    monkeypatch.setattr(live, "_require_owner", lambda: None)
    monkeypatch.setitem(live._KILDER, "system", lambda: {"tid": "nu", "load1": 1.25})

    response = await live.widgets_live(
        "system", instans="flade-a", epoch="gammelt-epoch", siden_revision=17
    )
    ramme = await _foerste_ramme(response)

    assert ramme == {
        "kilde": "system",
        "instans": "flade-a",
        "epoch": live._EPOCH,
        "type": "data",
        "revision": 1,
        "data": {"tid": "nu", "load1": 1.25},
    }


@pytest.mark.asyncio
async def test_reconnect_med_aeldre_revision_faar_aktuelt_snapshot_straks(live, monkeypatch):
    """Et brud ville lade en stale klient vente selv om serveren er foran."""
    monkeypatch.setattr(live, "_require_owner", lambda: None)
    live._revision_for("system", {"tid": "t1", "load1": 1.0})
    aktuel = {"tid": "t2", "load1": 2.0}
    assert live._revision_for("system", aktuel) == 2
    monkeypatch.setitem(live._KILDER, "system", lambda: aktuel)

    response = await live.widgets_live(
        "system", instans="flade-b", epoch=live._EPOCH, siden_revision=1
    )
    ramme = await _foerste_ramme(response)

    assert ramme["type"] == "data"
    assert ramme["revision"] == 2
    assert ramme["data"] == aktuel
    assert ramme["instans"] == "flade-b"


@pytest.mark.asyncio
async def test_reconnect_med_aktuel_revision_faar_heartbeat_straks(live, monkeypatch):
    """Et brud ville lade stale-uret fortsaette trods en levende forbindelse."""
    monkeypatch.setattr(live, "_require_owner", lambda: None)
    aktuel = {"tid": "t1", "load1": 1.0}
    assert live._revision_for("system", aktuel) == 1
    monkeypatch.setitem(live._KILDER, "system", lambda: aktuel)

    response = await live.widgets_live(
        "system", instans="flade-c", epoch=live._EPOCH, siden_revision=1
    )
    ramme = await _foerste_ramme(response)

    assert ramme == {
        "kilde": "system",
        "instans": "flade-c",
        "epoch": live._EPOCH,
        "type": "heartbeat",
        "revision": 1,
    }


def test_live_kilder_match_mellem_route_og_dokument(live, dok):
    """Et brud ville tillade et symbol i dokumentet som routen ikke autoriserer."""
    assert dok.LIVE_KILDER == frozenset(live._KILDER)
    assert {"system", "visible_runs", "heartbeat"} <= dok.LIVE_KILDER


@pytest.mark.asyncio
async def test_gammelt_epoch_sender_serverens_aktuelle_revision(live, monkeypatch):
    """Reconnect får det aktuelle snapshot med dets faktiske revisionsnummer."""
    monkeypatch.setattr(live, "_require_owner", lambda: None)
    live._revision_for("system", {"tid": "t1", "load1": 1.0})
    aktuel = {"tid": "t2", "load1": 2.0}
    assert live._revision_for("system", aktuel) == 2
    monkeypatch.setitem(live._KILDER, "system", lambda: aktuel)

    response = await live.widgets_live(
        "system", instans="flade-a", epoch="gammelt-epoch", siden_revision=17,
    )
    ramme = await _foerste_ramme(response)
    assert ramme["type"] == "data"
    assert ramme["revision"] == 2
    assert ramme["data"] == aktuel


@pytest.mark.asyncio
async def test_tabt_patch_med_revisionshul_resynkes_med_fuldt_snapshot(live, monkeypatch):
    """Acceptrække 44: en klient der missede flere revisioner (tabt frame) får
    ét FULDT snapshot ved reconnect — aldrig en delta der forudsætter de tabte."""
    monkeypatch.setattr(live, "_require_owner", lambda: None)
    live._revision_for("system", {"a": 1, "b": 1})
    live._revision_for("system", {"a": 2, "b": 1})
    aktuel = {"a": 3, "b": 9, "c": "ny"}
    assert live._revision_for("system", aktuel) == 3
    monkeypatch.setitem(live._KILDER, "system", lambda: aktuel)

    response = await live.widgets_live(
        "system", instans="flade-tabt", epoch=live._EPOCH, siden_revision=1
    )
    ramme = await _foerste_ramme(response)

    assert ramme["type"] == "data"
    assert ramme["revision"] == 3
    assert ramme["data"] == aktuel  # hele tilstanden, ikke kun forskellen
