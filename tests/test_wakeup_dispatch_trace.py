"""Wakeup-dispatcherens spor + awareness-skelnen — 12/9-2026.

Baggrund (målt, ikke gættet): wake-d07eaea13d fyrede 16:57:35 midt i en aktiv
tur. Den blev ALDRIG dispatchet — intet `dispatched`-flag, intet autonomt run,
ingen nudge — men den stod alligevel som 'fired' i awareness uden forklaring.
wake-bc9c4ebdbc (samme dag, ingen aktiv tur) blev dispatchet: flag sat +0,76 s
efter fired_at, med et autonomt run.

Koden kunne ikke skelne de to. `if not run_started: continue` sprang `_save()`
over, så sporet forsvandt. Disse tests låser at sporet bliver efterladt, at
awareness-linjen siger det højt, og at Bjørns `extra` bæres med hele vejen.
"""
from __future__ import annotations

import types
from datetime import UTC, datetime, timedelta

import pytest

import core.services.self_wakeup as sw
import core.services.wakeup_dispatcher as wd
from tests.inbox_admission_support import world  # noqa: F401

# KONTRAKT (rev3, unified inbox): dispatcheren afleverer til indbakken via
# gatewayen og starter aldrig selv et run. `dispatch_due_wakeups` returnerer
# `dispatched: 0` ALTID — «afleveret» tælles i `queued`. `dispatched=True` på
# recorden sættes kun af M1-accepted-callbacket, aldrig af dispatcheren.
# Afviste/parkerede vækninger får `gateway_parked` + `gateway_reason`.
# Records er rigtige bookinger (m1_binding + registreret authority).
GATEWAY = "core.services.wake_gateway.anmod_om_vaekning"


def _past() -> str:
    return (datetime.now(UTC) - timedelta(seconds=10)).isoformat()


@pytest.fixture
def isolated(monkeypatch):
    """Isolér dispatcheren: ingen nudge, ingen heartbeat, ingen DB-session."""
    monkeypatch.setattr(
        "core.runtime.settings.load_settings",
        lambda: types.SimpleNamespace(nudge_system_enabled=False),
    )
    monkeypatch.setattr(
        "core.services.notification_bridge.send_session_notification",
        lambda *a, **k: None,
    )
    monkeypatch.setattr(
        "core.services.heartbeat_phases.tick_with_phases",
        lambda *a, **k: None,
    )
    monkeypatch.setattr(wd, "pick_wakeup_run_target", lambda **k: "sess-1")


@pytest.fixture
def sw_world(world, monkeypatch):  # noqa: F811
    """Rigtig SQLite-authority + self_wakeup-adapteren, kode-session som kontekst."""
    from core.identity.workspace_context import reset_context, set_context
    from core.services import inbox_source_adapters, self_wakeup_inbox_adapter as ad

    orig_resolver = inbox_source_adapters.resolver
    orig_adapter = inbox_source_adapters.adapter
    monkeypatch.setattr(
        inbox_source_adapters, "resolver",
        lambda kind: ad.resolve if kind == ad.SOURCE_KIND else orig_resolver(kind),
    )
    monkeypatch.setattr(
        inbox_source_adapters, "adapter",
        lambda kind: ad if kind == ad.SOURCE_KIND else orig_adapter(kind),
    )
    monkeypatch.setattr(
        inbox_source_adapters, "source_event",
        lambda post, event: (
            ad.source_event(post, event)
            if ((post or {}).get("binding") or {}).get("source_kind") == ad.SOURCE_KIND
            else True
        ),
    )
    code_sid = world[3]
    token = set_context(workspace_name="owner", user_id="owner", role="owner",
                        session_id=code_sid)
    yield world
    reset_context(token)


def _book(prompt: str = "Tjek X", reason: str = "r1", *, fired: bool = True, **kw) -> str:
    """Book en rigtig vækning i den aktuelle kode-session; lad den evt. fyre."""
    res = sw.schedule_self_wakeup(delay_seconds=60, prompt=prompt, reason=reason, **kw)
    assert res["status"] == "ok", res
    wid = res["wakeup"]["wakeup_id"]
    if fired:
        _fire(wid)
    return wid


def _fire(wid: str) -> None:
    """Flyt fire_at (og bindingens due_at) tilbage og lad due_wakeups() fyre den."""
    from core.runtime.state_store import med_laas

    past = _past()
    with med_laas(sw._STATE_KEY):
        records = sw._load()
        for r in records:
            if r.get("wakeup_id") == wid:
                r["fire_at"] = past
                if isinstance(r.get("m1_binding"), dict):
                    r["m1_binding"]["due_at"] = past
        sw._save(records)
    sw.due_wakeups()


def _rec(wid: str) -> dict:
    return next(r for r in sw._load() if r["wakeup_id"] == wid)


# ── Punkt 1: sporet efterlades når runnet ikke starter ─────────────


def test_dispatch_leaves_skip_trace_when_run_fails(monkeypatch, isolated, sw_world):
    """Afviser gatewayen vækningen, skal recorden bære HVORFOR — ikke tie."""
    wid = _book("Tjek X", "r1")
    monkeypatch.setattr(
        GATEWAY, lambda **k: {"status": "rejected", "grund": "db_nede"}
    )

    result = wd.dispatch_due_wakeups()

    assert result["dispatched"] == 0
    assert result["queued"] == 0
    assert result["skipped"] == 1
    assert result["skipped_ids"] == [wid]
    assert result["parked_ids"] == [wid]
    rec = _rec(wid)
    assert rec["gateway_parked"] is True
    assert rec["gateway_parked_at"]
    assert rec["gateway_status"] == "rejected"
    assert "db_nede" in rec["gateway_reason"]
    assert rec.get("dispatched") is not True


def test_dispatch_marks_dispatched_when_run_starts(monkeypatch, isolated, sw_world):
    """Den sunde vej: gatewayen koeer vaekningen → queued + gateway_registered.

    rev3: dispatcheren sætter ALDRIG `dispatched` — «afleveret» er `queued`;
    `dispatched=True` kommer først ved M1-accepted.
    """
    wid = _book("Tjek Y", "r2")
    monkeypatch.setattr(GATEWAY, lambda **k: {"status": "queued"})

    result = wd.dispatch_due_wakeups()

    assert result["queued"] == 1
    assert result["queued_ids"] == [wid]
    assert result["dispatched"] == 0
    assert result["skipped"] == 0
    rec = _rec(wid)
    assert rec["gateway_registered"] is True
    assert rec["gateway_status"] == "queued"
    assert rec.get("dispatched") is not True
    assert rec.get("m1_accepted") is None
    assert rec.get("dispatch_skipped") is not True
    assert rec.get("gateway_parked") is not True


def test_dispatch_counts_deduped_as_delivered_but_not_as_new_run(monkeypatch, isolated, sw_world):
    """Dedup = allerede afleveret. Tælles som queued, men er INTET nyt run:
    dispatcheren starter aldrig selv et run, og der skrives intet skip-spor."""
    wid = _book("Tjek D", "r5")
    monkeypatch.setattr(GATEWAY, lambda **k: {"status": "deduped"})
    starter_kaldt: list = []
    for navn in ("start_autonomous_stream_run", "start_autonomous_run"):
        monkeypatch.setattr(
            f"core.services.autonomous_stream_run.{navn}",
            lambda *a, **k: starter_kaldt.append(a),
            raising=False,
        )

    result = wd.dispatch_due_wakeups()

    assert result["queued"] == 1
    assert result["dispatched"] == 0
    assert result["skipped"] == 0
    rec = _rec(wid)
    assert rec["gateway_registered"] is True
    assert rec["gateway_status"] == "deduped"
    assert rec.get("dispatched") is not True
    assert rec.get("dispatch_skipped") is not True
    assert starter_kaldt == [], "dispatcheren startede selv et run"


# ── Punkt 2: awareness-linjen skelner de to ────────────────────────


def test_section_marks_undispatched_wakeup(sw_world):
    wid = _book("Tjek X", "r")
    assert sw.marker_dispatch(
        wid, dispatched=False, skip_reason="run_start_failed: no run today",
    )["status"] == "ok"
    section = sw.self_wakeup_section()
    assert section is not None
    assert "IKKE dispatchet" in section
    assert "run_start_failed" in section


def test_section_omits_skip_marker_when_dispatched(sw_world):
    wid = _book("Tjek Y", "r")
    section = sw.self_wakeup_section()
    assert section is not None
    assert wid in section
    assert "IKKE dispatchet" not in section


# ── Punkt 3: Bjørns extra bæres med ───────────────────────────────


def test_add_wakeup_extra_appends(sw_world):
    wid = _book("p", "r", extra="første")

    res = sw.add_wakeup_extra(wid, "anden")

    assert res["status"] == "ok"
    assert _rec(wid)["extra"] == "første\nanden"
    assert _rec(wid)["extra_updated_at"]


def test_add_wakeup_extra_rejects_consumed(monkeypatch):
    state = [{"wakeup_id": "w1", "status": "consumed", "prompt": "p"}]
    monkeypatch.setattr(sw, "_load", lambda: list(state))
    monkeypatch.setattr(sw, "_save", lambda r: None)
    res = sw.add_wakeup_extra("w1", "for sent")
    assert res["status"] == "error"


def test_section_shows_extra(sw_world):
    _book("Tjek X", "r", extra="husk at tjekke Y")
    section = sw.self_wakeup_section()
    assert section is not None
    assert "husk at tjekke Y" in section


def test_dispatch_carries_extra_into_directive(monkeypatch, isolated, sw_world):
    """Extra må ikke dø i recorden. rev3: den kanoniske registreringstekst er
    UFORANDERLIG (byte-identisk fra booking til dispatch, ellers
    `occurrence_changed`), så extra bæres i recorden og ind i run-direktivet
    (`direktiv_for`), ikke i gateway-teksten."""
    captured: dict[str, str] = {}
    wid = _book("Tjek Z", "r3", extra="husk at tjekke Y")
    monkeypatch.setattr(
        GATEWAY,
        lambda **k: captured.__setitem__("msg", k["tekst"]) or {"status": "queued"},
    )

    result = wd.dispatch_due_wakeups()

    assert result["queued"] == 1
    assert result["dispatched"] == 0
    from core.services.self_wakeup_inbox_adapter import canonical_registration_text

    rec = _rec(wid)
    assert captured["msg"] == canonical_registration_text(rec)
    assert rec["extra"] == "husk at tjekke Y"
    assert "husk at tjekke Y" in sw.direktiv_for(rec)


def test_schedule_persists_extra(sw_world):
    res = sw.schedule_self_wakeup(
        delay_seconds=120, prompt="resume X", reason="t", extra="husk Y",
    )
    assert res["status"] == "ok"
    assert res["wakeup"]["extra"] == "husk Y"
    assert res["wakeup"]["m1_binding"]


# ── Punkt 4: aktiv-guarden er FLYTTET (12/9 → 11/11-2026) ──────────
#
# Målt 12/9: wake-d07eaea13d fyrede 16:57:35, mens Bjørn skrev 16:58:01. Dengang
# nægtede dispatcheren selv at starte et konkurrerende run. Siden 11/11-2026
# starter dispatcheren aldrig et run — den afleverer til indbakken, og
# `inbox_idle_waker` (som importerer `_active_turn_blocks` herfra) bærer
# aktiv-guarden. Guardens egen logik testes i `test_wakeup_aktiv_samtale_guard.py`
# og waker-testene; her bevises kun at dispatcheren IKKE længere spørger.


def _active_state(*, session: str = "sess-1", age_s: float = 1.0) -> dict:
    ts = (datetime.now(UTC) - timedelta(seconds=age_s)).isoformat()
    return {
        "active": True,
        "run_id": "visible-abc",
        "session_id": session,
        "started_at": ts,
        "last_activity_at": ts,
    }


def _patch_active(monkeypatch, state) -> None:
    monkeypatch.setattr(
        "core.services.visible_runs._get_active_visible_run_state",
        lambda: state,
    )


def _wakeup_record(**over) -> dict:
    rec = {
        "wakeup_id": "w1", "status": "pending", "fire_at": _past(),
        "prompt": "Tjek X", "reason": "r1", "channel": "app",
    }
    rec.update(over)
    return rec


def test_dispatcher_kalder_gatewayen_uanset_aktiv_tur(monkeypatch, isolated, sw_world):
    """Aktiv tur i samme session → gatewayen kaldes ALLIGEVEL, og dispatcheren
    spørger ikke `_active_turn_blocks` (guarden bor i `inbox_idle_waker`)."""
    kaldt: list = []
    spurgt: list = []
    wid = _book("Tjek X", "r1")
    _patch_active(monkeypatch, _active_state(session=sw_world[3]))
    monkeypatch.setattr(wd, "_active_turn_blocks",
                        lambda sid: spurgt.append(sid) or "user_active")
    monkeypatch.setattr(
        GATEWAY, lambda **k: kaldt.append(k) or {"status": "queued"}
    )

    result = wd.dispatch_due_wakeups()

    assert spurgt == [], "dispatcheren spurgte stadig aktiv-guarden"
    assert len(kaldt) == 1
    assert result["queued_ids"] == [wid]
    assert result["dispatched"] == 0
    assert result["skipped"] == 0
    assert _rec(wid).get("dispatch_skipped") is not True


def test_active_turn_blocks_er_stadig_defineret_til_wakeren():
    """Wakeren importerer guarden herfra — den må ikke forsvinde med migreringen."""
    import inspect

    from core.services import inbox_idle_waker as w

    assert callable(wd._active_turn_blocks)
    # Importen i wakeren er funktions-lokal, så vi læser kilden.
    assert "from core.services.wakeup_dispatcher import _active_turn_blocks" in (
        inspect.getsource(w)
    )


def test_user_active_skip_is_not_retried(monkeypatch, isolated):
    """En user_active-afvisning må ikke prøve igen ved hver tick."""
    started: list = []
    state = [_wakeup_record(
        dispatch_skipped=True, dispatch_skipped_reason="user_active",
    )]
    monkeypatch.setattr(sw, "_load", lambda: list(state))
    monkeypatch.setattr(sw, "_save", lambda r: state.clear() or state.extend(r))
    _patch_active(monkeypatch, _active_state(session="sess-1"))
    monkeypatch.setattr(GATEWAY, lambda **k: started.append(k) or {"status": "queued"})

    result = wd.dispatch_due_wakeups()

    assert started == []
    assert result["dispatched"] == 0
    assert result["skipped"] == 0, "den blev behandlet igen — ikke terminal"


def test_section_shows_user_active_reason(sw_world):
    """Bjørn skal kunne se at den blev afvist FORDI han var der."""
    wid = _book("Tjek X", "r")
    sw.marker_dispatch(wid, dispatched=False, skip_reason="user_active")
    section = sw.self_wakeup_section()
    assert section is not None
    assert "user_active" in section
    assert "IKKE dispatchet" in section


# ── Punkt 5: kvitteret FØR dispatcher-tick (12/9-2026) ─────────────
#
# Sidste stille kant. Dispatcheren filtrerer på status=='fired', så en FYRET
# wakeup der kvitteres før næste 60 s-tick er usynlig for den: hverken
# `dispatched` eller `dispatch_skipped` nåede at blive sat. Instruktionerne
# overlevede (awareness bar dem), men sporet manglede. Sporet sættes nu ved
# kvitteringen — det eneste sted der VED at den fyrede ubehandlet.


def test_consume_before_dispatch_leaves_trace(sw_world):
    """Fyret + kvitteret uden dispatch → sporet skal stå på recorden."""
    wid = _book("Tjek X", "r")
    assert _rec(wid)["status"] == "fired"

    res = sw.mark_wakeup_consumed(wid)

    assert res["status"] == "ok"
    rec = _rec(wid)
    assert rec["status"] == "consumed"
    assert rec["consumed_without_dispatch"] is True
    assert rec["consumed_without_dispatch_reason"] == "consumed_before_dispatch_tick"


def test_consume_after_dispatch_leaves_no_trace(monkeypatch):
    """Blev den dispatchet, er der intet hul at dække."""
    state = [{"wakeup_id": "w1", "status": "fired", "prompt": "p", "dispatched": True}]
    monkeypatch.setattr(sw, "_load", lambda: list(state))
    monkeypatch.setattr(sw, "_save", lambda r: state.clear() or state.extend(r))

    sw.mark_wakeup_consumed("w1")

    assert state[0].get("consumed_without_dispatch") is not True


def test_consume_after_skip_leaves_no_trace(monkeypatch):
    """Blev den afvist MED spor (user_active), er den allerede forklaret."""
    state = [{
        "wakeup_id": "w1", "status": "fired", "prompt": "p",
        "dispatch_skipped": True, "dispatch_skipped_reason": "user_active",
    }]
    monkeypatch.setattr(sw, "_load", lambda: list(state))
    monkeypatch.setattr(sw, "_save", lambda r: state.clear() or state.extend(r))

    sw.mark_wakeup_consumed("w1")

    assert state[0].get("consumed_without_dispatch") is not True


def test_consume_pending_leaves_no_trace(monkeypatch):
    """En wakeup der aldrig fyrede har intet dispatch at mangle."""
    state = [{"wakeup_id": "w1", "status": "pending", "prompt": "p"}]
    monkeypatch.setattr(sw, "_load", lambda: list(state))
    monkeypatch.setattr(sw, "_save", lambda r: state.clear() or state.extend(r))

    sw.mark_wakeup_consumed("w1")

    assert state[0].get("consumed_without_dispatch") is not True


def test_consume_before_tick_is_invisible_to_dispatcher(monkeypatch, isolated, sw_world):
    """Bevis på hullet selv: dispatcheren ser INTET når den kvitteres først —
    og netop derfor skal sporet sættes ved kvitteringen, ikke af dispatcheren."""
    kaldt: list = []
    wid = _book("Tjek X", "r")
    monkeypatch.setattr(GATEWAY, lambda **k: kaldt.append(k) or {"status": "queued"})

    sw.mark_wakeup_consumed(wid)           # kvitteret FØR dispatcheren ser den
    result = wd.dispatch_due_wakeups()     # tick'en kommer bagefter

    assert result["dispatched"] == 0
    assert result["queued"] == 0
    assert result.get("skipped", 0) == 0, "dispatcheren behandlede en kvitteret wakeup"
    assert kaldt == [], "gatewayen blev kaldt for en kvitteret wakeup"
    rec = _rec(wid)
    assert rec.get("dispatched") is None
    assert rec.get("dispatch_skipped") is None
    assert rec["consumed_without_dispatch"] is True
