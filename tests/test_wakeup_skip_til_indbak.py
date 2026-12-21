"""Wakeup-dispatch-skip → indbakken (13/10-2026).

Bjørn: «Så kør wakeup dispatch skip i indbak».

Dispatcheren springer en fyret vækning over når en tur kører i dens session.
For afvisningen `user_active` prøver den den ALDRIG igen — vækningen stod
derfor kun i awareness. Nu løfter `inbox_idle_waker` den når intet kører.

Den TREDJE klasse (`KAN_DISPATCHES_KILDETYPER`) er hele forskellen: en post
der MÅ starte et run, men ALDRIG må nægte en mutation.

Det farlige led er modenheden. Vækningens post oprettes ved BOOKINGEN, ikke
ved fyringen — så uden `_er_moden` ville vækkeren starte et run for en vækning
der først fyrer i morgen, og gøre det hver eneste poll-runde.
"""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta

import pytest

from core.runtime import db_inbox
from tests.inbox_admission_support import record_admitted_starts, world  # noqa: F401


@pytest.fixture
def inbox_db(monkeypatch, tmp_path):
    sti = tmp_path / "skip.db"

    @contextmanager
    def _connect():
        k = sqlite3.connect(sti)
        k.row_factory = sqlite3.Row
        try:
            yield k
            k.commit()
        finally:
            k.close()

    monkeypatch.setattr(db_inbox, "connect", _connect)
    monkeypatch.setattr(db_inbox, "_skema_klar", False)
    return sti


def _vaeknings_post(bruger="bjorn", id="wake-abc", **kw) -> dict:
    """En væknings indbakke-post som bookingen skriver den.

    Målt 13/10-2026: `kraever_handling=0` — vækninger gater ikke i praksis,
    fordi `opret_eller_hent` giver gatende poster en frist der udløber.
    """
    r = db_inbox.opret_eller_hent(
        bruger_id=bruger, kildetype=kw.pop("kildetype", "wakeup"), kilde_id=id,
        oprettende_run_id="visible-abc",
        verificeret_ejer=kw.pop("ejer", db_inbox.EJER_JARVIS),
        kraever_handling=kw.pop("kraever_handling", False),
        beskrivelse=kw.pop("beskrivelse", "foelg op"), **kw)
    assert r["status"] == "ok", r
    return r["post"]


def _record(wid="wake-abc", **kw) -> dict:
    r = {"wakeup_id": wid, "status": "fired", "prompt": "Tjek CI",
         "reason": "r1", "session_id": "chat-1"}
    r.update(kw)
    return r


# ── den tredje klasse ───────────────────────────────────────────────────────

def test_wakeup_er_dispatchbar_men_ikke_gatende():
    """Sættet siger «må starte et run» — det rører ikke gating-flaget."""
    from core.services.inbox_state import KAN_DISPATCHES_KILDETYPER, kan_dispatch

    assert kan_dispatch("wakeup") is True
    assert kan_dispatch("run_closure") is False
    # Grænsen: de to sæt er UAFHÆNGIGE. Blev «må dispatche» blandet sammen med
    # «må gate», ville en vækning kunne låse det næste værktøjskald.
    assert "wakeup" not in KAN_DISPATCHES_KILDETYPER.symmetric_difference({"wakeup"})


# ── modenhed: fyret OG sprunget ─────────────────────────────────────────────

def test_ufyret_vaekning_loeftes_ikke(inbox_db, monkeypatch):
    """Posten findes fra bookingen. Uden modenheds-test ville den køre nu."""
    from core.services import inbox_idle_waker as w

    _vaeknings_post(id="wake-abc")
    monkeypatch.setattr(w, "_wakeup_records", lambda: {})

    assert w.kandidater("bjorn") == []


def test_ufyret_frisk_gatende_vaekning_loeftes_ikke(inbox_db, monkeypatch):
    """En frisk booking maa ikke omgaa sit ur via det generelle opgaveflag.

    En Jarvis-ejet wakeup registreres med ``kraever_handling=1`` mens det run,
    der booker den, stadig lever. Efter en genstart er runnet væk, og
    indbakke-vækkeren poller straks. Kildens tomme modenheds-svar er stadig
    autoritativt: wakeup'en er ikke fyret og må derfor ikke blive kandidat.
    """
    from core.services import inbox_idle_waker as w

    _vaeknings_post(id="wake-fremtid", kraever_handling=True)
    monkeypatch.setattr(w, "_wakeup_records", lambda: {})

    assert w.kandidater("bjorn") == []


def test_sprunget_vaekning_loeftes(inbox_db, monkeypatch):
    from core.services import inbox_idle_waker as w

    _vaeknings_post(id="wake-abc")
    monkeypatch.setattr(w, "_wakeup_records", lambda: {"wake-abc": _record()})

    ids = [p["kilde_id"] for p in w.kandidater("bjorn")]
    assert ids == ["wake-abc"]


def test_ventende_efter_skip_kraever_fired_og_sprunget(monkeypatch):
    """Kilden er den eneste der kan svare på «er den moden»."""
    import core.services.self_wakeup as sw

    poster = [
        _record("w-fyret-sprunget", dispatch_skipped=True),
        _record("w-pending", status="pending", dispatch_skipped=True),
        _record("w-fyret-uden-skip"),
        _record("w-allerede-dispatchet", dispatch_skipped=True, dispatched=True),
        _record("w-forbrugt", status="consumed", dispatch_skipped=True),
    ]
    monkeypatch.setattr(sw, "_load", lambda: list(poster))

    ids = [r["wakeup_id"] for r in sw.ventende_efter_skip()]
    assert ids == ["w-fyret-sprunget"], (
        "kun FYRET + SPRUNGET + ikke-dispatchet + ikke-forbrugt må løftes"
    )


def test_allerede_dispatchet_loeftes_ikke(inbox_db, monkeypatch):
    """En vækning der BLEV dispatchet i et senere tick bærer stadig sit
    skip-flag. Uden `dispatched`-guarden ville vækkeren starte et run oveni
    — den dublet vi fjerner."""
    import core.services.self_wakeup as sw

    monkeypatch.setattr(sw, "_load", lambda: [
        _record("w-disp", dispatch_skipped=True, dispatched=True)])
    assert sw.ventende_efter_skip() == []


# ── rev3: bundne vækninger ──────────────────────────────────────────────────
#
# En vækning er nu en KANONISK, bundet indbakke-række (`m1_binding` på recordet
# + `register_self_wakeup_occurrence` ved fyring). Vækkeren løfter kun rækker
# med registreret authority, og teksten bygges af kildens adapter ved start.
# Opsætningen bruger derfor den ægte kæde: `schedule_self_wakeup` →
# `dispatch_due_wakeups` → `vaek_paa_aabne_poster`; kun transporten er stubbet.

@pytest.fixture
def sw_world(world, monkeypatch):  # noqa: F811
    from core.services import inbox_source_adapters, self_wakeup_inbox_adapter as ad
    from core.services import wakeup_dispatcher as wd

    orig_resolver = getattr(inbox_source_adapters, "resolver", None)
    orig_adapter = getattr(inbox_source_adapters, "adapter", None)

    monkeypatch.setattr(inbox_source_adapters, "resolver",
                        lambda k: ad.resolve if k == ad.SOURCE_KIND
                        else (orig_resolver(k) if callable(orig_resolver) else None))
    monkeypatch.setattr(inbox_source_adapters, "adapter",
                        lambda k: ad if k == ad.SOURCE_KIND
                        else (orig_adapter(k) if callable(orig_adapter) else None))
    monkeypatch.setattr(inbox_source_adapters, "source_event",
                        lambda post, event: ad.source_event(post, event)
                        if ((post or {}).get("binding") or {}).get("source_kind") == ad.SOURCE_KIND
                        else True)
    monkeypatch.setattr(wd, "_deliver_due_notification",
                        lambda **kw: {"status": "delivered", "target": {}})
    monkeypatch.setattr(wd, "_udloes_heartbeat_tick",
                        lambda: pytest.fail("vækning må aldrig starte heartbeat"))
    return world


def _book(sw_world, monkeypatch, prompt="Tjek CI", *, fyret=True, **kw) -> str:
    """Book en ægte bundet vækning i chat-sessionen og lad den evt. fyre."""
    from core.identity.workspace_context import reset_context, set_context
    from core.runtime.state_store import med_laas
    from core.services import self_wakeup as sw
    from core.services import wakeup_dispatcher as wd

    _db, dbi, _binding, _code, chat_sid, _state, _add = sw_world
    monkeypatch.setattr(sw, "_vaeknings_forbrug_sidste_doegn",
                        lambda bruger: {"usd": 0.0, "runs": 0, "usd_kendt": True})
    tok = set_context(workspace_name="owner", user_id="owner", role="owner",
                      session_id=chat_sid)
    try:
        res = sw.schedule_self_wakeup(delay_seconds=300, prompt=prompt,
                                      reason="r1", **kw)
    finally:
        reset_context(tok)
    assert res["status"] == "ok", res
    wid = res["wakeup"]["wakeup_id"]
    if fyret:
        faerdig = datetime.now(UTC) - timedelta(seconds=10)
        with med_laas(sw._STATE_KEY):
            recs = sw._load()
            for r in recs:
                if r["wakeup_id"] == wid:
                    r["fire_at"] = faerdig.isoformat()
                    r["m1_binding"]["due_at"] = faerdig.isoformat()
            sw._save(recs)
        _sync_binding_due(dbi, wid, faerdig)
        assert wd.dispatch_due_wakeups()["queued_ids"] == [wid]
    return wid


def _sync_binding_due(dbi, wid: str, due: datetime) -> None:
    """Bookingens indbakke-række skal bære samme `due_at` som recordet."""
    import hashlib
    import json
    from core.runtime import db_inbox_admission as adm

    with dbi.connect() as conn:
        dbi._ensure_skema(conn)
        for row in conn.execute("SELECT * FROM inbox_items WHERE bruger_id='owner'").fetchall():
            if not row["binding_json"]:
                continue
            b = json.loads(row["binding_json"])
            if b.get("source_id") != wid:
                continue
            b["due_at"] = due.isoformat()
            payload = {"tekst": row["beskrivelse"], "origin": row["origin"],
                       "task_id": row["task_id"], "importance": row["importance"],
                       "max_tool_calls": row["max_tool_calls"],
                       "max_seconds": row["max_seconds"]}
            fp = hashlib.sha256(adm._json([payload, b]).encode()).hexdigest()
            conn.execute("UPDATE inbox_items SET binding_json=?, payload_hash=? WHERE id=?",
                         (adm._json(b), fp, row["id"]))


def _vaekningens_post(dbi, wid: str) -> dict:
    with dbi.connect() as conn:
        dbi._ensure_skema(conn)
        rows = conn.execute("SELECT * FROM inbox_items WHERE bruger_id='owner' "
                            "ORDER BY id").fetchall()
    poster = [dbi._post_fra_raekke(r) for r in rows]
    return next(p for p in poster if (p.get("binding") or {}).get("source_id") == wid)


# ── hvad runnet får med ─────────────────────────────────────────────────────

def test_loeftet_run_bruger_vaekningens_direktiv_og_session(sw_world, monkeypatch):
    """Runnet skal køre i DEN SAMTALE vækningen blev booket fra — og med den
    samme instruktion dispatcheren ville have givet."""
    from core.services import inbox_idle_waker as w

    wid = _book(sw_world, monkeypatch)
    seen = record_admitted_starts(monkeypatch)

    r = w.vaek_paa_aabne_poster(bruger_id="owner")

    assert r["vaekket"] == 1
    assert len(seen) == 1
    assert wid in seen[0]["text"], "direktivet skal navngive vækningen"
    assert "[wakeup:no-update]" in seen[0]["text"], "5/10-reglen skal med"
    assert seen[0]["session_id"] == sw_world[4], (
        "en sprunget vækning hører til sin egen samtale, ikke en auto-session"
    )


def test_booket_lang_vaekning_fyrer_gennem_indbakken_med_maerkning(
        sw_world, monkeypatch):
    """Booking-rækken må ikke afkorte ordren, og fyringen skal mærkes nu.

    Regressionen kræver begge led i den virkelige kæde: ``schedule_self_wakeup``
    skriver posten, og ``inbox_idle_waker`` løfter netop den række efter fyring.
    En test af ``direktiv_for`` alene kan ikke opdage, at indbakke-grenen i
    stedet læser den gamle, afkortede ``beskrivelse``.
    """
    from core.services import inbox_idle_waker as w
    from core.services import self_wakeup as sw
    from core.services import wakeup_staleness

    dbi = sw_world[1]
    prompt = "Undersøg den lange produktionsstatus: " + ("detalje " * 35) + "SLUT"
    wid = _book(sw_world, monkeypatch, prompt, fyret=False)
    post = _vaekningens_post(dbi, wid)
    assert prompt in post["beskrivelse"], (
        "booking-rækken klippede den ordre, som fallback-visningen bygger på"
    )

    # Bookingen er 24 timer gammel ved fyring → direktivet skal mærkes.
    from core.runtime.state_store import med_laas
    nu = datetime.now(UTC)
    with med_laas(sw._STATE_KEY):
        recs = sw._load()
        for r in recs:
            if r["wakeup_id"] == wid:
                r["scheduled_at"] = (nu - timedelta(hours=24)).isoformat()
                r["fire_at"] = (nu - timedelta(seconds=10)).isoformat()
                r["m1_binding"]["due_at"] = r["fire_at"]
        sw._save(recs)
    _sync_binding_due(dbi, wid, nu - timedelta(seconds=10))
    from core.services import wakeup_dispatcher as wd
    assert wd.dispatch_due_wakeups()["queued_ids"] == [wid]

    monkeypatch.setattr(wakeup_staleness, "_side_opgave_fakta", lambda r: None)
    monkeypatch.setattr(wakeup_staleness, "_senere_post_fakta", lambda r: None)
    monkeypatch.setattr(wakeup_staleness, "_samtale_fakta", lambda r: None)
    seen = record_admitted_starts(monkeypatch)

    svar = w.vaek_paa_aabne_poster(bruger_id="owner")

    assert svar["vaekket"] == 1
    assert len(seen) == 1
    assert prompt in seen[0]["text"]
    assert "MULIGVIS FORÆLDET" in seen[0]["text"]


def test_loeftet_post_gater_stadig_ikke(sw_world, monkeypatch):
    """Vækkeren må ikke give posten magt ved at løfte den."""
    from core.services import inbox_idle_waker as w

    wid = _book(sw_world, monkeypatch)
    dbi = sw_world[1]
    record_admitted_starts(monkeypatch)

    assert w.vaek_paa_aabne_poster(bruger_id="owner")["vaekket"] == 1
    post = _vaekningens_post(dbi, wid)
    assert post["kraever_handling"] == 0
    assert post["verificeret_ejer"] == db_inbox.EJER_JARVIS


def test_samme_vaekning_loeftes_kun_en_gang(sw_world, monkeypatch):
    from core.services import inbox_idle_waker as w

    _book(sw_world, monkeypatch)
    seen = record_admitted_starts(monkeypatch)

    assert w.vaek_paa_aabne_poster(bruger_id="owner")["vaekket"] == 1
    assert w.vaek_paa_aabne_poster(bruger_id="owner")["vaekket"] == 0
    assert len(seen) == 1


# ── én definition af direktivet ─────────────────────────────────────────────

def test_dispatcheren_bruger_den_faelles_tekst(sw_world, monkeypatch):
    """To kopier ville drive fra hinanden — den ene ville mangle 5/10-reglen.

    Rev3: dispatcheren starter hverken run eller afleverer tekst; den
    registrerer den fyrede vækning hos gatewayen, og teksten bygges først ved
    start af kildens adapter. Ærindet er uændret: ÉN fælles tekstkilde
    (`direktiv_for`) — adapteren kalder den, ikke en privat kopi.
    """
    import core.services.self_wakeup as sw
    from core.services import inbox_idle_waker as w

    kaldt: list[dict] = []
    ægte = sw.direktiv_for
    monkeypatch.setattr(sw, "direktiv_for",
                        lambda rec: kaldt.append(rec) or ("FELLES " + ægte(rec)))
    wid = _book(sw_world, monkeypatch)   # kører dispatch_due_wakeups
    seen = record_admitted_starts(monkeypatch)

    assert w.vaek_paa_aabne_poster(bruger_id="owner")["vaekket"] == 1
    assert kaldt and kaldt[0]["wakeup_id"] == wid
    assert seen[0]["text"].startswith("FELLES "), "teksten skal komme fra direktiv_for"
