"""Continuity-v1 inkrement 2, exit-evidens: scenariet fra spec §10, 09.00 til 12.08.

Kører helt i et midlertidigt miljø med syntetiske emner, et falsk ur og isoleret lager. Uret
flyttes direkte mellem hændelserne; der sovnes aldrig. Alle modelindgange og netværket er
bevogtet af tripwires: hele forløbet skal gennemføres med NUL kald til en sprogmodel.

12.10-rækkerne (en fanget request til en model, afbrudt og genoprettet klient, dublerede
leveringskvitteringer) hører til inkrement 4 og er IKKE dækket her.
"""
from __future__ import annotations

import json
import time
from datetime import UTC, datetime

import pytest

from core.services.continuity_ingest import Ingestor, SourceRegistry, SourceSpec
from core.services.continuity_projector import Projector
from core.services.continuity_records import Audience
from core.services.continuity_store import ContinuityStore
from core.services.continuity_views import authorized_view_current


class Clock:
    def __init__(self):
        self.now = datetime(2026, 12, 28, 9, 0, tzinfo=UTC)

    def __call__(self):
        return self.now

    def at(self, hhmm):
        hour, minute = map(int, hhmm.split(":"))
        self.now = self.now.replace(hour=hour, minute=minute)


CHAT = Audience(owner_id="u1", workspace="w", mode="chat", destination="local")
CODE = Audience(owner_id="u1", workspace="w", mode="code", destination="local")
PROVIDER = Audience(owner_id="u1", workspace="w", mode="chat", destination="provider")


@pytest.fixture
def tripwires(monkeypatch):
    calls: list[str] = []

    def trip(name):
        def hit(*a, **k):
            calls.append(name)
            raise AssertionError(f"{name} må ikke kaldes i kontinuitets-scenariet")
        return hit

    from core.services import visible_model
    monkeypatch.setattr(visible_model, "execute_visible_model", trip("execute_visible_model"))
    monkeypatch.setattr(visible_model, "stream_visible_model", trip("stream_visible_model"))
    monkeypatch.setattr("socket.socket.connect", trip("socket.connect"))
    return calls


def _ob(key, hhmm, kind, subject, source="tests", **fields):
    return {"source": source, "dedupe_key": key, "kind": kind, "subject": subject,
            "occurred_at": f"2026-12-28T{hhmm}:00Z", "fields": fields}


def test_scenariet_09_00_til_12_08_uden_et_eneste_modelkald(tmp_path, tripwires):
    started = time.perf_counter()
    clock = Clock()
    path = tmp_path / "continuity.db"
    store = ContinuityStore(path, clock=clock)
    registry = SourceRegistry()
    registry.register(SourceSpec(name="watched_link", scope="shared", expected_interval_s=300))
    registry.register(SourceSpec(name="tests", scope="shared"))
    registry.register(SourceSpec(name="kode-privat", scope="owner:u1@w:code"))
    ing = Ingestor(store, registry, clock=clock)
    worker = Projector(store, clock=clock, partition="shared", expected_intervals={"watched_link": 300})

    # ── 09.00 · aktiv overvågning og åbent testreview; lokal status virker uden model ──
    ing.ingest(_ob("w", "09:00", "obligation.opened", "linket", obligation_id="ob_watch", type="watch",
                   request="Hold øje med forbindelsen", responsible="jarvis"))
    ing.ingest(_ob("r", "09:00", "obligation.opened", "testreview", obligation_id="ob_review", type="review",
                   request="Gennemgå testkørslen", responsible="bjorn"))
    assert worker.refresh(holder="w1").revision == 1
    status = authorized_view_current(store, "shared", CHAT)
    assert status["status"] == "ok" and {o["obligation_id"] for o in status["obligations"]} == {"ob_watch", "ob_review"}
    assert tripwires == []

    # ── 09.12 · linket går ned; samme kilde-id to gange → én episode, opmærksomhed ændres én gang ──
    clock.at("09:12")
    assert ing.ingest(_ob("e12", "09:12", "link.down", "linket", source="watched_link")) == "added"
    assert ing.ingest(_ob("e12", "09:12", "link.down", "linket", source="watched_link")) == "duplicate"
    assert worker.refresh(holder="w1").revision == 2
    assert worker.refresh(holder="w1") is None and worker.last_outcome == "unchanged"
    view = authorized_view_current(store, "shared", CHAT)
    assert [e["count"] for e in view["episodes"]] == [1]
    assert view["attention"][0]["class"] == "alert" and sum(a["class"] == "alert" for a in view["attention"]) == 1

    # ── 09.13 · digest forberedt og kasseret; arbejderen genskabes på samme lager ──
    clock.at("09:13")
    authorized_view_current(store, "shared", CHAT)  # «forberedt og kasseret»: ingen kvittering findes
    store2 = ContinuityStore(path, clock=clock)
    worker2 = Projector(store2, clock=clock, partition="shared", expected_intervals={"watched_link": 300})
    assert worker2.refresh(holder="w2") is None and worker2.last_outcome == "unchanged"
    reopened = authorized_view_current(store2, "shared", CHAT)
    assert reopened["episodes"][0]["closed_at"] is None  # fejlen er stadig til stede og ukvitteret
    assert reopened == authorized_view_current(store, "shared", CHAT)

    # ── 09.18 · linket er tilbage; én episode bærer begge overgange og seks minutter ──
    clock.at("09:18")
    ing.ingest(_ob("e18", "09:18", "link.up", "linket", source="watched_link"))
    assert worker2.refresh(holder="w2").revision == 3
    (episode,) = authorized_view_current(store, "shared", CHAT)["episodes"]
    assert (episode["duration_s"], episode["count"], len(episode["evidence_ids"])) == (360, 1, 2)

    # ── 12.00–12.07 · kilden udtrykkeligt utilgængelig, så en frisk prøve: 7 minutters hul ──
    clock.at("11:55")
    ing.ingest(_ob("s1155", "11:55", "source.sample", "linket", source="watched_link"))
    clock.at("12:00")
    ing.ingest(_ob("u1200", "12:00", "source.unavailable", "linket", source="watched_link"))
    clock.at("12:07")
    ing.ingest(_ob("s1207", "12:07", "source.sample", "linket", source="watched_link"))
    assert worker2.refresh(holder="w2") is not None
    gap = authorized_view_current(store, "shared", CHAT)["unknown_intervals"]
    assert [(g["start"], g["end"], g["reason"]) for g in gap] == [
        ("2026-12-28T12:00:00Z", "2026-12-28T12:07:00Z", "unavailable")]  # ingen opfundet årsag, ingen stilhed
    assert authorized_view_current(store, "shared", CHAT)["last_good"]["watched_link"]["at"] == "2026-12-28T12:07:00Z"

    # ── 12.08 · testkørslen er færdig, review afventer; to valgfrie grupper og en privat Code-post ──
    clock.at("12:08")
    ing.ingest(_ob("t", "12:08", "task.completed", "testreview", obligation_id="ob_review"))
    ing.ingest(_ob("g1", "12:08", "group.optional", "g", group="alfa"))
    ing.ingest(_ob("g2", "12:08", "group.optional", "g", group="beta"))
    ing.ingest(_ob("gp", "12:08", "group.optional", "privat", source="kode-privat", group="kun-kode"))
    assert worker2.refresh(holder="w2") is not None

    chat = authorized_view_current(store, "shared", CHAT)
    review = next(o for o in chat["obligations"] if o["obligation_id"] == "ob_review")
    assert review["state"] == "open" and review["facets"] == {"execution": "completed", "review": "pending"}
    assert chat["omitted_optional_groups"] == 2                              # de to TILLADTE
    assert "kun-kode" not in repr(chat) and "kode-privat" not in repr(chat)  # privat Code-post ude, også af tallene
    assert authorized_view_current(store, "shared", CODE)["omitted_optional_groups"] == 3
    provider_payload = json.dumps(authorized_view_current(store, "shared", PROVIDER), sort_keys=True)
    assert "kun-kode" not in provider_payload and "kode-privat" not in provider_payload

    # ── replay: en ren kørsel på et friskt lager i en ANDEN rækkefølge giver samme tilstand ──
    fresh = ContinuityStore(tmp_path / "fresh.db", clock=clock)
    for _, obs in reversed(store.observations()):
        fresh.add_observation(obs)
    replayed = Projector(fresh, clock=clock, partition="shared",
                         expected_intervals={"watched_link": 300}).replay_values()
    assert replayed == store.current_revision("shared").values

    assert tripwires == []  # nul modelkald, nul netværk
    assert time.perf_counter() - started < 30  # spec §10: under 30 sekunder i CI
