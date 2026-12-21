"""Unit tests for wakeup_dispatcher (rev3-kontrakten for unified inbox).

KONTRAKT: dispatcheren starter ALDRIG selv et run og kvitterer aldrig
accepted/dispatched/consumed. Den afleverer en BUNDET vækning til
`wake_gateway.anmod_om_vaekning` (via `register_self_wakeup_occurrence`);
`queued` betyder «afleveret til indbakken», og `dispatched` er ALTID 0 i
resultatet — det hører til når `inbox_idle_waker` starter runnet. En vækning
kræver en registreret authority (`m1_binding`): en ubundet række parkeres, den
gættes aldrig. Aktiv-guarden (`_active_turn_blocks`) bor i wakeren, og
heartbeat-tick'et er helt væk fra brugervækninger.
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from core.services.wakeup_dispatcher import dispatch_due_wakeups
from tests.inbox_admission_support import world  # noqa: F401

GATEWAY = "core.services.wake_gateway.anmod_om_vaekning"
_KOEET = {"status": "queued", "grund": ""}


def _goer_forfalden(db_inbox, owner: str, wakeup_id: str, *, fire_at: datetime) -> None:
    """Gør en bundet vækning forfalden — i statefilen OG i indbakke-bindingen."""
    import hashlib
    import json

    from core.runtime import db_inbox_admission as adm
    from core.runtime.state_store import med_laas
    from core.services import self_wakeup as sw

    iso = fire_at.isoformat()
    with med_laas(sw._STATE_KEY):
        records = sw._load()
        for r in records:
            if r.get("wakeup_id") == wakeup_id:
                r["fire_at"] = iso
                if isinstance(r.get("m1_binding"), dict):
                    r["m1_binding"]["due_at"] = iso
        sw._save(records)
    with db_inbox.connect() as conn:
        db_inbox._ensure_skema(conn)
        for row in conn.execute("SELECT * FROM inbox_items WHERE bruger_id=?", (owner,)).fetchall():
            if not row["binding_json"]:
                continue
            b = json.loads(row["binding_json"])
            if b.get("source_id") != wakeup_id:
                continue
            b["due_at"] = iso
            payload = {
                "tekst": row["beskrivelse"], "origin": row["origin"],
                "task_id": row["task_id"], "importance": row["importance"],
                "max_tool_calls": row["max_tool_calls"], "max_seconds": row["max_seconds"],
            }
            fp = hashlib.sha256(adm._json([payload, b]).encode()).hexdigest()
            conn.execute(
                "UPDATE inbox_items SET binding_json=?, payload_hash=?, expires_at=? WHERE id=?",
                (adm._json(b), fp, b.get("expires_at", ""), row["id"]),
            )


@pytest.fixture
def env(world, monkeypatch):  # noqa: F811
    """Rev3-verdenen: rigtig SQLite + statefil, bundne bookinger, transport-
    optagere. Heartbeat-tick'et må aldrig røres af en brugervækning."""
    from core.identity.workspace_context import reset_context, set_context
    from core.runtime import settings as rt_settings
    from core.services import outbound_nudges, self_wakeup as sw
    from core.services import wakeup_dispatcher as wd

    db, db_inbox, binding, code_sid, chat_sid, _state, _add = world
    monkeypatch.setattr(rt_settings, "load_settings",
                        lambda: SimpleNamespace(nudge_system_enabled=True))
    nudges: list[dict] = []

    def _push(**kw):
        nudges.append(kw)
        return {"status": "ok"}

    monkeypatch.setattr(outbound_nudges, "push_nudge", _push)
    ticks: list[str] = []
    monkeypatch.setattr(wd, "_udloes_heartbeat_tick", lambda: ticks.append("tick"))

    def book(prompt="p", reason="r", session=None, **kw) -> str:
        tok = set_context(workspace_name="owner", user_id="owner", role="owner",
                          session_id=session or code_sid)
        try:
            res = sw.schedule_self_wakeup(delay_seconds=60, prompt=prompt, reason=reason, **kw)
        finally:
            reset_context(tok)
        assert res["status"] == "ok", res
        wid = res["wakeup"]["wakeup_id"]
        _goer_forfalden(db_inbox, "owner", wid, fire_at=datetime.now(UTC) - timedelta(seconds=10))
        return wid

    def record(wid: str) -> dict:
        return next(r for r in sw._load() if r["wakeup_id"] == wid)

    return SimpleNamespace(code=code_sid, chat=chat_sid, nudges=nudges, ticks=ticks,
                           book=book, record=record, sw=sw, wd=wd, db_inbox=db_inbox)


def test_dispatch_no_fired_returns_zero():
    with patch("core.services.self_wakeup.due_wakeups", return_value=[]):
        result = dispatch_due_wakeups()
    assert result["dispatched"] == 0
    assert result["queued"] == 0


def test_dispatch_fires_webchat_and_marks_dispatched(env):
    # Rev3: «dispatched» betyder afleveret til indbakken, og tallet ligger i
    # `queued`; `dispatched` er ALTID 0. Recorden får gateway_registered, men
    # aldrig `dispatched`/`m1_accepted` — det ejer indbakke-vækkeren.
    wid = env.book(prompt="check confidence", reason="test")
    with patch(GATEWAY, return_value=_KOEET) as fake_gw:
        result = dispatch_due_wakeups()
        _ventende_tick()
    assert result["queued"] == 1
    assert wid in result["queued_ids"]
    assert result["dispatched"] == 0
    assert result["dispatched_ids"] == []
    fake_gw.assert_called_once()
    assert len(env.nudges) == 1
    assert env.ticks == [], "en brugervækning må aldrig udløse heartbeat-tick"
    rec = env.record(wid)
    assert rec["gateway_registered"] is True
    assert rec["due_notify_status"] == "delivered"
    assert not rec.get("dispatched")
    assert rec.get("m1_accepted") is None


def test_dispatch_hands_wakeup_to_gateway_with_origin_session(env):
    wid = env.book(prompt="p", reason="r", session=env.chat)
    with patch(GATEWAY, return_value=_KOEET) as fake_gw:
        result = dispatch_due_wakeups()

    assert result["queued"] == 1
    assert result["dispatched"] == 0
    fake_gw.assert_called_once()
    _kwargs = dict(fake_gw.call_args.kwargs)
    # PERMISSIONS-KILDEN: vækningen bærer sin oprindelses-samtale (fra den
    # bundne authority), så niveauet læses der og ikke fra `auto-*`-siloen.
    assert _kwargs["permission_session"] == env.chat
    assert _kwargs["session_id"] == env.chat
    assert _kwargs["kilde"] == "self_wakeup"
    assert _kwargs["sag"] == f"wakeup:{wid}"
    assert _kwargs["task_id"] == ""


def test_dispatch_skips_already_dispatched():
    state = [{"wakeup_id": "w1", "prompt": "p", "reason": "r", "status": "fired", "dispatched": True}]
    fired = state
    with patch("core.services.self_wakeup.due_wakeups", return_value=fired), \
         patch("core.services.self_wakeup._load", return_value=state), \
         patch("core.services.self_wakeup._save"), \
         patch("core.services.notification_bridge.send_session_notification") as fake_send:
        result = dispatch_due_wakeups()
    assert result["dispatched"] == 0
    fake_send.assert_not_called()


def test_dispatch_skips_already_skipped_without_repeating_side_effects():
    """Et skip ligger i den durable indbakke og må ikke slå hjertet hvert minut."""
    state = [{
        "wakeup_id": "w1",
        "prompt": "p",
        "reason": "r",
        "status": "fired",
        "dispatch_skipped": True,
        "dispatch_skipped_reason": "session_har_levende_run",
    }]
    with patch("core.services.self_wakeup.due_wakeups", return_value=state), \
         patch("core.services.outbound_nudges.push_nudge") as fake_push, \
         patch("core.services.heartbeat_phases.tick_with_phases") as fake_tick, \
         patch(GATEWAY) as fake_gw:
        result = dispatch_due_wakeups()

    assert result["dispatched"] == 0
    fake_push.assert_not_called()
    fake_tick.assert_not_called()
    fake_gw.assert_not_called()


def test_dispatch_continues_if_webchat_fails(env):
    wid = env.book()

    def _boom(**kw):
        raise Exception("webchat down")

    with patch("core.services.outbound_nudges.push_nudge", side_effect=_boom), \
         patch(GATEWAY, return_value=_KOEET):
        result = dispatch_due_wakeups()
    # Nudget fejlede, men afleveringen til indbakken er sket: vækningen er
    # stadig queued — og fejlen er sandfærdigt noteret, ikke skjult.
    assert result["queued"] == 1
    assert result["queued_ids"] == [wid]
    rec = env.record(wid)
    assert rec["gateway_registered"] is True
    assert rec["due_notify_status"] == "failed"
    assert rec["due_notified_at"] is None
    assert not rec.get("dispatched")


def test_dispatch_handles_multiple_fired(env):
    w1 = env.book(prompt="p1", reason="r1")
    w2 = env.book(prompt="p2", reason="r2")
    with patch(GATEWAY, return_value=_KOEET) as fake_gw:
        result = dispatch_due_wakeups()
    assert result["queued"] == 2
    assert result["dispatched"] == 0
    assert sorted(c.kwargs["sag"] for c in fake_gw.call_args_list) == sorted(
        [f"wakeup:{w1}", f"wakeup:{w2}"])


def test_dispatch_carries_task_session_and_permission_through_gateway(env):
    """Den vigtigste: migreringen må ikke tabe task_id / session / permissions.

    Recorden er booket i code-samtalen og hører til opgave `opg-7`. Gatewayen
    skal modtage præcis de værdier — ellers mister indbakke-vækkeren dem.
    """
    env.book(task_id="opg-7")
    fanget: list[dict] = []

    def _gw(**kwargs):
        fanget.append(kwargs)
        return dict(_KOEET)

    with patch(GATEWAY, side_effect=_gw):
        result = dispatch_due_wakeups()

    assert result["queued"] == 1
    assert result["dispatched"] == 0
    assert len(fanget) == 1
    kw = fanget[0]
    assert kw["task_id"] == "opg-7"
    assert kw["session_id"] == env.code
    assert kw["permission_session"] == env.code
    assert kw["bruger_id"] == "owner"
    assert kw["tool_scope"] == "code"
    assert kw["importance"] == "normal"


def test_dispatch_does_not_mark_delivered_when_gateway_raises(env):
    wid = env.book()
    with patch(GATEWAY, side_effect=RuntimeError("start failed")):
        result = dispatch_due_wakeups()

    assert result["queued"] == 0
    assert result["dispatched"] == 0
    # Gatewayen svigtede: intet er leveret, intet nudge sendt, og recorden er
    # hverken registreret, accepteret eller dispatched — den står fyret og
    # prøves igen ved næste tick (sporet er `skipped`, ikke et falsk flag).
    assert result["skipped_ids"] == [wid]
    assert env.nudges == []
    rec = env.record(wid)
    assert rec["status"] == "fired"
    assert not rec.get("dispatched")
    assert rec.get("m1_accepted") is None
    assert not rec.get("due_notified_at")
    assert not rec.get("due_notify_status")


# ── Discord-routing-guard (Bjørn 2026-06-13: wakeup landede på Discord) ──
from core.services.wakeup_dispatcher import pick_wakeup_run_target


def _ext(sid):
    """Test-stub: sessioner der starter med 'disc-' er Discord-kanaler."""
    return str(sid).startswith("disc-")


def test_app_wakeup_never_routes_to_discord_via_owner_resolver():
    # Rev3 (M2): resolverne er FORBUDT som fallback. owner-resolveren ville
    # vælge en Discord-session, app-resolveren en app-session — ingen af dem
    # må gætte en adresse en ubundet post ikke har. Posten venter (None).
    kaldt: list[str] = []

    def _app():
        kaldt.append("app")
        return "app-42"

    def _owner():
        kaldt.append("owner")
        return "disc-99"  # ville lække til Discord

    target = pick_wakeup_run_target(
        channel="app", record_session="",
        app_resolver=_app,
        owner_resolver=_owner,
        is_external=_ext,
    )
    assert target is None
    assert kaldt == [], "ingen resolver må spørges — adressen gættes aldrig"


def test_app_wakeup_does_not_redirect_an_explicit_discord_origin():
    # En eksplicit origin er autoritativ. App-vejen maa ikke levere til Discord,
    # men den maa heller ikke erstatte origin med en tilfældig app-session.
    target = pick_wakeup_run_target(
        channel="app", record_session="disc-7",
        app_resolver=lambda: "app-1",
        owner_resolver=lambda: "disc-7",
        is_external=_ext,
    )
    assert target is None


def test_app_wakeup_falls_back_to_fresh_when_no_app_session():
    # Ingen app-session findes → None (kalderen opretter en frisk app-session),
    # ALDRIG en Discord-session.
    target = pick_wakeup_run_target(
        channel="app", record_session="",
        app_resolver=lambda: "",
        owner_resolver=lambda: "disc-3",
        is_external=_ext,
    )
    assert target is None


def test_default_channel_is_app_guarded():
    # Tom/ukendt channel behandles som app → guardet.
    target = pick_wakeup_run_target(
        channel="", record_session="disc-x",
        app_resolver=lambda: "app-9",
        owner_resolver=lambda: "disc-x",
        is_external=_ext,
    )
    assert target is None


def test_uden_adresse_og_uden_gaette_tilladelse_giver_ingen_target():
    """En post uden hjem må ikke få et hjem ved at gætte (17/11-2026).

    Bjørn: «lad self-wakeups kræve en samtale som vækkeren — posten venter i
    stedet». Uden dette flag ville `app_resolver` give posten en adresse den
    ikke har, og vækkeren kunne ikke længere se at den skulle have ventet.

    MUTATIONSBEVIS: fjernes `if not allow_guess: return None`, svarer kaldet
    «app-42» og testen fejler.
    """
    kaldt: list[str] = []

    def app_resolver() -> str:
        kaldt.append("app")
        return "app-42"

    target = pick_wakeup_run_target(
        channel="app", record_session="",
        app_resolver=app_resolver,
        owner_resolver=lambda: "disc-99",
        is_external=_ext,
        allow_guess=False,
    )
    assert target is None, "en vækning uden adresse skal vente, ikke gættes"
    assert kaldt == [], "resolveren må slet ikke spørges når der ikke må gættes"


def test_en_eksplicit_adresse_bruges_ogsaa_naar_gaet_er_forbudt():
    """Flaget forbyder GÆT — ikke adresser. En post der bærer sin samtale skal
    stadig kunne vække, ellers ville rettelsen dræbe alle ægte vækninger.
    """
    target = pick_wakeup_run_target(
        channel="app", record_session="chat-7",
        app_resolver=lambda: "app-42",
        owner_resolver=lambda: "disc-99",
        is_external=_ext,
        allow_guess=False,
    )
    assert target == "chat-7"


def test_en_auto_silo_er_ikke_en_modtager():
    """Målt 12.–17/11-2026: 7 self-wakeup-poster landte i `auto-heartbeat-*`.

    Vækningen var booket inde fra siloen og arvede dens session, så adressen
    var EKSPLICIT — ikke et gæt. Men en silo er en logbog uden læser, ikke en
    samtale, så posten skal vente.

    MUTATIONSBEVIS: fjernes `cand.startswith("auto-")`-grenen, svarer kaldet
    «auto-heartbeat-20261117» og testen fejler.
    """
    target = pick_wakeup_run_target(
        channel="app", record_session="auto-heartbeat-20261117",
        app_resolver=lambda: "app-42",
        owner_resolver=lambda: "disc-99",
        is_external=_ext,
    )
    assert target is None, "en autonom silo må ikke være en væknings adresse"


def test_explicit_discord_channel_still_allowed():
    # Rev3: en eksplicit ekstern kanal er KUN leverings-opt-in (notify_only) og
    # giver aldrig et autonomt vækningsmål — heller ikke Discord. Før returnerede
    # den «disc-5»; nu er svaret None og dispatcheren leverer kun notifikationen.
    target = pick_wakeup_run_target(
        channel="discord", record_session="disc-5",
        app_resolver=lambda: "app-1",
        owner_resolver=lambda: "disc-9",
        is_external=_ext,
    )
    assert target is None


# ── Selv-direktivets rapporterings-regel (5/10-2026) ────────────────────────
#
# Her stod «og rapportér resultatet kort til Bjørn» — ubetinget, paa HVER
# vaekning. Det var aarsagen til at han fik 3-5 beskeder pr. svar: mellem hans
# «Check ci» kl. 11:32 og hans klage kl. 14:35 kom fem beskeder, hvoraf én var
# svar paa spoergsmaalet. Instruktionen skabte adfaerden.
#
# Rev3: dispatcheren bærer ikke længere direktivet selv (gatewayen får den
# kanoniske registreringstekst). Direktivet, som vækkeren kører med, er ÉN
# definition: `self_wakeup.direktiv_for` — dér måles reglen.

def _fang_direktivet() -> str:
    from core.services.self_wakeup import direktiv_for

    return str(direktiv_for({
        "wakeup_id": "w1", "prompt": "tjek ci", "reason": "efterkontrol",
        "status": "fired", "channel": "app", "session_id": "chat-origin",
    }))


def test_direktivet_beder_IKKE_ubetinget_om_en_rapport():
    """Den ubetingede ordre er vaek — det er hele rettelsen."""
    d = _fang_direktivet()
    assert "rapportér resultatet kort til Bjørn" not in d


def test_direktivet_goer_rapporten_BETINGET():
    d = _fang_direktivet()
    assert "RAPPORTÉR KUN" in d
    assert "noget NYT" in d
    assert "UDEN at skrive" in d, "der skal staa hvad han goer naar der intet er"


def test_direktivet_beder_om_intern_tavs_afslutning_naar_intet_er_nyt():
    """Nudget routes som telemetri og er ikke en leveret chatbesked."""
    d = _fang_direktivet()
    assert "allerede fået besked" not in d
    assert "[wakeup:no-update]" in d
    assert "notify_user" in d


def test_direktivet_forbyder_at_booke_en_ny_naar_intet_aendrede_sig():
    """Kaedens braendstof. Loftet i self_wakeup er bagstopperen; dette er
    instruktionen der goer at den ikke skal bruges."""
    d = _fang_direktivet()
    assert "book ikke en ny kontrol" in d
    assert "kæde" in d


def test_direktivet_beder_stadig_om_mark_wakeup_consumed(env):
    """Reglen maa ikke fjerne afslutningen — en vaekning der aldrig forbruges
    bliver staaende i awareness og gentager sig. Måles både i direktivet og i
    den tekst dispatcheren afleverer til gatewayen."""
    d = _fang_direktivet()
    assert "mark_wakeup_consumed" in d
    assert "w1" in d

    wid = env.book()
    with patch(GATEWAY, return_value=_KOEET) as fake_gw:
        dispatch_due_wakeups()
    tekst = str(fake_gw.call_args.kwargs["tekst"])
    assert "mark_wakeup_consumed" in tekst
    assert wid in tekst


def _fanget_eventbus(monkeypatch) -> list[tuple[str, dict]]:
    from core.eventbus.bus import event_bus

    set_: list[tuple[str, dict]] = []
    monkeypatch.setattr(event_bus, "publish", lambda kind, payload=None, **kw: set_.append((kind, payload or {})))
    return set_


def test_afleveringen_til_indbakken_hedder_queued_ikke_dispatched(env, monkeypatch):
    """Målt 12/11-2026: en vækning blev `dispatched` 18:15:39 og startede først
    18:22:20 — syv minutter hvor eventet påstod noget der ikke var sket. Hand-off
    til indbakken er `queued`; `dispatched` hører til når runnet starter (se
    `inbox_idle_waker`)."""
    wid = env.book(reason="test")
    publiceret = _fanget_eventbus(monkeypatch)
    with patch(GATEWAY, return_value=_KOEET):
        result = dispatch_due_wakeups()
    kinds = [k for k, _ in publiceret if k.startswith("self_wakeup.")]
    # `fired` er forfaldet (due_wakeups); afleveringen hedder queued — aldrig dispatched.
    assert kinds == ["self_wakeup.fired", "self_wakeup.queued"]
    assert "self_wakeup.dispatched" not in kinds
    assert dict(publiceret)["self_wakeup.queued"]["wakeup_id"] == wid
    assert (result["queued"], result["dispatched"]) == (1, 0)


# ── En vækning kvitteret UNDER dispatchen må ikke afleveres bagefter ───────────
#
# Målt 12/11-2026 (wake-bd36c1b2ea): fyrede 18:04:29; dispatcheren tog et snapshot
# og startede et heartbeat-tick, der tog 2 min 37 s; Jarvis kvitterede den 18:05:50
# (inbox_done + consumed); dispatcheren genoptog med det GAMLE snapshot og
# afleverede den til indbakken 18:07:22 — og den vækkede ham 18:11:20 til en
# opgave han allerede havde løst. `marker_dispatch` er race-bevidst og var et
# no-op, men afleveringen sker FØR den.
def _kvitter_imens(env, wid: str, status: str) -> None:
    """Jarvis kvitterer (consumed, via det rigtige værktøj) eller en anden proces
    annullerer (cancelled, skrevet direkte i lageret) EFTER dispatcherens snapshot."""
    from core.identity.workspace_context import reset_context, set_context
    from core.runtime.state_store import med_laas

    if status == "consumed":
        tok = set_context(workspace_name="owner", user_id="owner", role="owner",
                          session_id=env.code)
        try:
            assert env.sw.mark_wakeup_consumed(wid)["status"] == "ok"
        finally:
            reset_context(tok)
        return
    with med_laas(env.sw._STATE_KEY):
        records = env.sw._load()
        for r in records:
            if r["wakeup_id"] == wid:
                r["status"] = status
        env.sw._save(records)


@pytest.mark.parametrize("status_imens", ["consumed", "cancelled"])
def test_en_vaekning_kvitteret_efter_snapshottet_men_foer_afleveringen_afleveres_ikke(
        env, monkeypatch, status_imens):
    """Vinduet er nu snapshot → re-læsning (`er_stadig_fyret`) → aflevering."""
    wid = env.book()
    publiceret = _fanget_eventbus(monkeypatch)
    rigtig_due = env.sw.due_wakeups

    def _due_og_kvittér(**kw):
        snapshot = rigtig_due(**kw)         # dispatcheren har sit snapshot …
        _kvitter_imens(env, wid, status_imens)
        return snapshot

    with patch("core.services.self_wakeup.due_wakeups", side_effect=_due_og_kvittér), \
         patch(GATEWAY, return_value=_KOEET) as fake_gw:
        result = dispatch_due_wakeups()

    fake_gw.assert_not_called()
    assert result["queued"] == 0
    assert result["queued_ids"] == []
    assert result["dispatched"] == 0
    assert result["consumed_during"] == [wid]
    assert env.nudges == []
    # Ingen aflevering må være meldt (fired/consumed er ikke afleveringer).
    assert "self_wakeup.queued" not in [k for k, _ in publiceret]
    assert "self_wakeup.dispatched" not in [k for k, _ in publiceret]


def test_en_vaekning_der_stadig_er_fyret_efter_ticket_afleveres_som_for(env):
    wid = env.book()
    with patch(GATEWAY, return_value=_KOEET) as fake_gw:
        result = dispatch_due_wakeups()

    fake_gw.assert_called_once()
    assert (result["queued"], result["dispatched"], result["consumed_during"]) == (1, 0, [])
    assert result["queued_ids"] == [wid]


def test_kan_lageret_ikke_laeses_afleveres_vaekningen_hellere_end_at_forsvinde(env):
    """En vækning må ikke FORSVINDE på en læsefejl.

    Rev3: `er_stadig_fyret` er nu fail-closed (kan den ikke læse, melder den
    «ikke fyret»), så en læsefejl FØR afleveringen udsætter vækningen i stedet
    for at aflevere den blindt. Kontrakten der bevares er at intet går tabt:
    recorden er urørt (stadig `fyret`, ikke terminal, ikke registreret), og
    næste dispatch med et læsbart lager afleverer den præcis én gang.
    """
    import traceback

    wid = env.book()
    rigtig_load = env.sw._load
    fejlet = {"n": 0}

    def _load_fejler_i_re_laesningen():
        kaldere = {f.name for f in traceback.extract_stack(limit=6)}
        if "er_stadig_fyret" in kaldere:
            fejlet["n"] += 1
            raise RuntimeError("væk")
        return rigtig_load()

    with patch("core.services.self_wakeup._load", side_effect=_load_fejler_i_re_laesningen), \
         patch(GATEWAY, return_value=_KOEET) as fake_gw:
        foerste = dispatch_due_wakeups()

    assert fejlet["n"] == 1
    fake_gw.assert_not_called()
    assert foerste["queued"] == 0
    assert foerste["dispatched"] == 0
    rec = env.record(wid)
    assert rec["status"] == "fired" and not rec.get("m1_terminal")
    assert not rec.get("due_notify_status")     # ingen aflevering/notifikation

    with patch(GATEWAY, return_value=_KOEET) as fake_gw:
        anden = dispatch_due_wakeups()
    fake_gw.assert_called_once()
    assert anden["queued_ids"] == [wid]


# ── Aflever FØRST, ingen heartbeat-tick overhovedet (Bjørn 12/11-2026) ─────────
#
# Tick'et (`tick_with_phases`) lå INDE i løkken FØR afleveringen, under
# `_dispatch_lock`. Målt: 2 min 37 s for wake-bd36c1b2ea, og 57/59/173 s fyret →
# afleveret for de tre vækninger vi har tal for. Rev3 gik skridtet videre: en
# brugervækning udløser slet ikke noget system-heartbeat — `wake_gateway` +
# `inbox_idle_waker` ejer vækningen alene.
def _ventende_tick():
    from core.services import wakeup_dispatcher as wd

    traad = wd._tick_traad
    if traad is not None:
        traad.join(timeout=5.0)


def test_afleveringen_sker_foer_heartbeat_tick(env):
    raekkefoelge: list[str] = []
    env.book()
    with patch("core.services.outbound_nudges.push_nudge",
               side_effect=lambda **kw: raekkefoelge.append("nudge") or {"status": "ok"}), \
         patch(GATEWAY, side_effect=lambda **kw: raekkefoelge.append("gateway") or _KOEET):
        dispatch_due_wakeups()
        _ventende_tick()

    # Gatewayen først, så den rene notifikation — og intet tick efter.
    assert raekkefoelge == ["gateway", "nudge"]
    assert env.ticks == []


def test_et_langsomt_tick_holder_hverken_dispatchen_eller_laasen_fast(env):
    import threading
    import time

    frigiv = threading.Event()
    env.book()
    try:
        with patch("core.services.heartbeat_phases.tick_with_phases",
                   side_effect=lambda **kw: frigiv.wait(30)) as fake_tick, \
             patch(GATEWAY, return_value=_KOEET):
            t = time.monotonic()
            result = dispatch_due_wakeups()
            brugt = time.monotonic() - t

            assert result["queued"] == 1
            assert result["dispatched"] == 0
            assert brugt < 2.0, f"dispatchen ventede paa tick'et ({brugt:.1f}s)"
            assert not env.wd._dispatch_lock.locked()
            fake_tick.assert_not_called()
    finally:
        frigiv.set()
        _ventende_tick()


def test_der_koerer_hoejst_eet_heartbeat_tick_ad_gangen(env):
    import threading

    frigiv = threading.Event()
    tick = patch("core.services.heartbeat_phases.tick_with_phases",
                 side_effect=lambda **kw: frigiv.wait(30))
    env.book()
    try:
        with tick as fake_tick, patch(GATEWAY, return_value=_KOEET):
            første = dispatch_due_wakeups()
            env.book()
            anden = dispatch_due_wakeups()
            assert (første["queued"], anden["queued"]) == (1, 1)
            # Højst ét ad gangen — rev3: slet ingen, og ingen tick-tråd.
            assert fake_tick.call_count == 0
            assert env.ticks == []
    finally:
        frigiv.set()
        _ventende_tick()
