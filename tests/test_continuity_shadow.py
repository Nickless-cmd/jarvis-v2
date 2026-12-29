"""Continuity-v1 inkrement 4, task 4: skygge-sammenligning af det gamle og det nye udvalg.

Spec §11: «Compare the old and new selection on the same fixtures, then enable one reviewed source at
a time.» «Keep shadow comparisons free of notifications, cursor changes, task writes and model calls.»
Sammenligningen er rapporten et menneske læser: forskelle i fakta, udeladelser, tokens og tid.
Den afgør intet selv og rykker ingenting.
"""
from __future__ import annotations

from datetime import UTC, datetime

import pytest

from core.services import session_wakeup as sw
from core.services.continuity_projector import Projector
from core.services.continuity_records import Audience, Observation
from core.services.continuity_shadow import shadow_compare
from core.services.continuity_store import ContinuityStore

NOW = datetime(2026, 12, 28, 12, 10, tzinfo=UTC)
PROVIDER = Audience(owner_id="u1", workspace="w", mode="chat", destination="provider")


def O(kind, hhmm, key, *, subject="watched_link", source="watched_link", scope="shared:provider", fields=None):
    ts = f"2026-12-28T{hhmm}:00Z"
    return Observation(source=source, source_generation=1, seq=None, dedupe_key=key, subject=subject,
                       scope=scope, kind=kind, occurred_at=ts, ingested_at=ts, fields=fields or {})


def _bus_event(i, kind, hhmm="12:00", **payload):
    return {"id": i, "kind": kind, "created_at": f"2026-12-28T{hhmm}:00+00:00", "payload": payload or {"error": "fejl"}}


@pytest.fixture
def world(tmp_path, monkeypatch):
    store = ContinuityStore(tmp_path / "c.db", clock=lambda: NOW)
    for o in (O("link.down", "08:12", "d"), O("link.up", "08:18", "u"),
              O("source.sample", "11:55", "s0"), O("source.unavailable", "12:00", "un"),
              O("source.sample", "12:07", "s1"),
              O("obligation.opened", "09:00", "r", subject="testreview", source="tests",
                fields={"obligation_id": "t7", "type": "review", "request": "R", "responsible": "b"}),
              O("task.completed", "12:08", "t", subject="testreview", source="tests", fields={"obligation_id": "t7"}),
              O("group.optional", "12:08", "g1", fields={"group": "a"}),
              O("group.optional", "12:08", "g2", fields={"group": "b"})):
        store.add_observation(o)
    Projector(store, clock=lambda: NOW, partition="shared").refresh(holder="w")

    state: dict = {"marks_written": 0}
    events = [_bus_event(1, "runtime.error"), _bus_event(2, "heartbeat.degraded", hhmm="12:02"),
              _bus_event(3, "tool.invoked")]
    monkeypatch.setattr(sw, "_fetch_since", lambda last_id: [e for e in events if e["id"] > last_id])
    monkeypatch.setattr(sw, "load_json", lambda key, default: state.get(key, default))

    def no_writes(*a, **k):
        state["marks_written"] += 1
        raise AssertionError("en skygge-sammenligning må ikke skrive state")

    monkeypatch.setattr(sw, "save_json_strict", no_writes)
    monkeypatch.setattr(sw, "confirm_delivery", lambda *a, **k: (_ for _ in ()).throw(
        AssertionError("en skygge-sammenligning må ikke kvittere")))
    return store, state


@pytest.fixture
def tripwires(monkeypatch):
    calls: list[str] = []

    def trip(name):
        def hit(*a, **k):
            calls.append(name)
            raise AssertionError(f"{name} må ikke kaldes")
        return hit

    from core.services import visible_model
    monkeypatch.setattr(visible_model, "execute_visible_model", trip("execute_visible_model"))
    monkeypatch.setattr(visible_model, "stream_visible_model", trip("stream_visible_model"))
    monkeypatch.setattr("socket.socket.connect", trip("socket.connect"))
    return calls


def _run(store, message="Hvad er der sket siden sidst?"):
    return shadow_compare(store, "shared", PROVIDER, session_id="s-shadow", message=message, now=NOW)


# ── rapportens indhold ──────────────────────────────────────────────────────

def test_rapporten_viser_hvad_det_nye_udvalg_kan_som_det_gamle_ikke_kan(world):
    store, _ = world
    report = _run(store)
    gaps = next(d for d in report["differences"] if d["area"] == "coverage_gaps")
    obligations = next(d for d in report["differences"] if d["area"] == "obligations")
    assert (gaps["old"], gaps["new"]) == (0, 1)          # det gamle digest kender ikke et dækningshul
    assert (obligations["old"], obligations["new"]) == (0, 1)
    assert report["new"]["complete"] is True and report["question_kind"] == "retrospective"


def test_rapporten_bærer_begge_sider_tokens_og_tid(world):
    store, _ = world
    report = _run(store)
    assert report["old"]["tokens"] > 0 and report["new"]["tokens"] > 0
    assert report["old"]["ms"] >= 0 and report["new"]["ms"] >= 0
    assert {"runtime.error", "heartbeat.degraded"} <= set(report["old"]["kinds"])
    assert report["new"]["revision"] == store.current_revision("shared").revision


def test_udeladelser_rapporteres_for_begge_sider(world, monkeypatch):
    store, _ = world
    kinds = [f"runtime.k{i}_failed" for i in range(8)]  # flere end digestens fem linjer
    monkeypatch.setattr(sw, "_fetch_since", lambda last_id: [
        _bus_event(10 + i, k) for i, k in enumerate(kinds)])
    report = _run(store)
    omitted = next(d for d in report["differences"] if d["area"] == "omitted")
    assert omitted["old"] == 3 and omitted["new"] == 0


def test_uden_en_aktuel_tilstand_rapporteres_det_frem_for_at_gaette(world):
    store, _ = world
    store.bump_privacy_generation("*")
    report = _run(store)
    assert report["new"] is None and report["note"] == "ingen aktuel kontinuitetstilstand"
    assert report["old"]["tokens"] > 0  # det gamle udvalg er stadig sammenligneligt


# ── ingen sideeffekter ──────────────────────────────────────────────────────

def test_sammenligningen_roerer_hverken_markoer_kvittering_lager_eller_model(world, tripwires):
    store, state = world
    with store.reader() as conn:
        before = [tuple(r) for r in conn.execute("SELECT * FROM observations ORDER BY ingest_id").fetchall()]
        revisions_before = [tuple(r) for r in conn.execute("SELECT * FROM revisions").fetchall()]
    for kind in ("status?", "Hvad er der sket siden sidst?"):
        _run(store, kind)
    with store.reader() as conn:
        assert [tuple(r) for r in conn.execute("SELECT * FROM observations ORDER BY ingest_id").fetchall()] == before
        assert [tuple(r) for r in conn.execute("SELECT * FROM revisions").fetchall()] == revisions_before
    assert state["marks_written"] == 0 and tripwires == []
    assert sw.last_seen_event_id("s-shadow") == 0  # markøren står, hvor den stod


def test_rapporten_indeholder_aldrig_private_poster(world):
    store, _ = world
    store.add_observation(O("incident.opened", "12:09", "p", subject="privat-sag", scope="owner:u1@w:code"))
    Projector(store, clock=lambda: NOW, partition="shared").refresh(holder="w")
    assert "privat-sag" not in repr(_run(store))
