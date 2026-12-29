"""Continuity-v1 inkrement 5: Centralens oversigt som data, og tidsmål (spec §9).

«Centralen view. Show last successful update per source, age, coverage gaps, outstanding promises, projection
revision, pending delivery, omitted sections with reasons, local response availability and what consumed the
time. Drill down to permitted evidence. Keep private content out of metrics.»  Hvad der ikke er målt, står
som umålt — aldrig som nul.
"""
from __future__ import annotations

import time
from datetime import UTC, datetime

import pytest

from core.services.continuity_ingest import Ingestor, SourceRegistry, SourceSpec
from core.services.continuity_overview import centralen_overview, percentile, summarize_spans
from core.services.continuity_projector import Projector
from core.services.continuity_records import Audience
from core.services.continuity_store import ContinuityStore
from core.services.continuity_switches import Switches

NOW = datetime(2026, 12, 28, 12, 10, tzinfo=UTC)
OWNER = Audience(owner_id="u1", workspace="w", mode="chat", destination="local")
OTHER = Audience(owner_id="u2", workspace="w", mode="chat", destination="local")


def _clock():
    return NOW


class KV:
    def __init__(self):
        self.d: dict = {}

    def get(self, key, default):
        return self.d.get(key, default)

    def set(self, key, value):
        self.d[key] = value


@pytest.fixture
def world(tmp_path):
    kv = KV()
    store = ContinuityStore(tmp_path / "c.db", clock=_clock)
    switches = Switches(store, clock=_clock, kv_get=kv.get, kv_set=kv.set)
    registry = SourceRegistry()
    registry.register(SourceSpec(name="watched_link", scope="shared", provider_ok=True, expected_interval_s=300))
    registry.register(SourceSpec(name="tests", scope="shared", provider_ok=True))
    registry.register(SourceSpec(name="kode-privat", scope="owner:u1@w:code"))
    ing = Ingestor(store, registry, clock=_clock, switches=switches)

    def raw(key, kind, hhmm, source="watched_link", subject="watched_link", **fields):
        return {"source": source, "dedupe_key": key, "kind": kind, "subject": subject,
                "occurred_at": f"2026-12-28T{hhmm}:00Z", "fields": fields}

    for r in (raw("c", "source.sample", "11:55"), raw("d", "source.unavailable", "12:00"),
              raw("e", "source.sample", "12:07"),
              raw("o", "obligation.opened", "09:00", source="tests", subject="testreview", obligation_id="t7",
                  type="review", request="Gennemgå testkørslen", responsible="bjorn"),
              raw("t", "task.completed", "12:08", source="tests", subject="testreview", obligation_id="t7"),
              raw("g1", "group.optional", "12:08", source="tests", group="a"),
              raw("p", "source.sample", "12:00", source="kode-privat", subject="privat-sensor")):
        ing.ingest(r)
    projector = Projector(store, clock=_clock, partition="shared", expected_intervals={"watched_link": 300})
    projector.refresh(holder="w")
    return store, switches, ing, projector


# ── oversigten ──────────────────────────────────────────────────────────────

def test_oversigten_viser_kilde_alder_huller_loefter_revision_og_udeladt(world):
    store, switches, ing, _ = world
    out = centralen_overview(store, switches, OWNER, ingestor=ing, now=NOW)
    assert out["status"] == "ok" and out["revision"] == store.current_revision("shared").revision
    link = next(s for s in out["sources"] if s["source"] == "watched_link")
    assert link["last_good"] == "2026-12-28T12:07:00Z" and link["age_s"] == 180 and link["enabled"] is True
    assert out["coverage"]["gaps"] == 1 and out["coverage"]["open"] == 0   # ét lukket hul 12.00–12.07
    assert out["obligations"] == [{"ref": "t7", "execution": "completed", "review": "pending"}]
    assert out["omitted"]["optional_groups"] == 1
    assert out["pending_delivery"] == {"pending": 0, "lost": 0, "degraded": False}
    assert out["age_s"] == (NOW - datetime(2026, 12, 28, 12, 10, tzinfo=UTC)).total_seconds()


def test_privat_indhold_kommer_aldrig_i_en_andens_oversigt_og_taelles_ikke(world):
    store, switches, ing, _ = world
    other = centralen_overview(store, switches, OTHER, ingestor=ing, now=NOW)
    owner = centralen_overview(store, switches, OWNER, ingestor=ing, now=NOW)
    assert "kode-privat" not in repr(other) and "privat-sensor" not in repr(other)
    assert "kode-privat" not in repr(owner)  # ejeren ser den heller ikke i CHAT-mode: mode-isolation


def test_en_slukket_kilde_staar_som_slukket_og_er_et_hul(world):
    store, switches, ing, projector = world
    ing.disable_source("watched_link", by="owner")
    projector.refresh(holder="w")
    out = centralen_overview(store, switches, OWNER, ingestor=ing, now=NOW)
    link = next(s for s in out["sources"] if s["source"] == "watched_link")
    assert link["enabled"] is False and out["coverage"]["open"] == 1


def test_en_slukket_kilde_uden_gode_data_staar_stadig_i_listen(world):
    store, switches, ing, projector = world
    ing.disable_source("tests", by="owner")
    projector.refresh(holder="w")
    out = centralen_overview(store, switches, OWNER, ingestor=ing, now=NOW)
    tests = next(s for s in out["sources"] if s["source"] == "tests")
    assert tests == {"source": "tests", "last_good": None, "age_s": None, "enabled": False}
    assert [s["source"] for s in out["sources"]] == sorted(s["source"] for s in out["sources"])  # stabil rækkefølge


def test_omitted_sektioner_har_en_aarsag_og_lokalt_svar_afhaenger_af_kontakten(world):
    store, switches, ing, _ = world
    out = centralen_overview(store, switches, OWNER, ingestor=ing, now=NOW)
    assert out["sections"]["handoff"] == {"on": False, "reason": "flag_off"}
    assert out["local_response"] == {"available": False, "reason": "flag_off"}
    switches.set("local_voice", True, by="owner")
    switches.set("handoff", True, by="owner")
    again = centralen_overview(store, switches, OWNER, ingestor=ing, now=NOW)
    assert again["local_response"] == {"available": True, "reason": ""}
    assert again["sections"]["handoff"] == {"on": True, "reason": ""}


def test_uden_en_aktuel_tilstand_siger_oversigten_det_frem_for_at_vise_gamle_tal(world):
    store, switches, ing, _ = world
    store.bump_privacy_generation("*")
    out = centralen_overview(store, switches, OWNER, ingestor=ing, now=NOW)
    assert out["status"] == "refresh_pending" and out["sources"] == [] and out["obligations"] == []
    assert out["local_response"]["available"] is False and out["local_response"]["reason"] == "no_current_state"


def test_ventende_levering_og_tabt_daekning_er_med(world):
    store, switches, ing, _ = world

    class Full:
        def __init__(self, s):
            self.s, self._real = s, s.add_observation
            s.add_observation = self.add

        def add(self, obs):
            raise OSError(28, "No space left on device")

    Full(store)
    for i in range(3):
        ing.ingest({"source": "watched_link", "dedupe_key": f"x{i}", "kind": "source.sample", "subject": "s",
                    "occurred_at": f"2026-12-28T12:0{i}:00Z", "fields": {}})
    out = centralen_overview(store, switches, OWNER, ingestor=ing, now=NOW)
    assert out["pending_delivery"] == {"pending": 3, "lost": 0, "degraded": True}


def test_tabt_daekning_naar_koeen_er_fuld_staar_som_tabt(world):
    store, switches, _, _ = world
    small = Ingestor(store, SourceRegistry(), clock=_clock, queue_limit=2, switches=switches)
    small.registry.register(SourceSpec(name="watched_link", scope="shared", provider_ok=True))

    def full(obs):
        raise OSError(28, "No space left on device")

    store.add_observation = full
    for i in range(5):
        small.ingest({"source": "watched_link", "dedupe_key": f"y{i}", "kind": "source.sample", "subject": "s",
                      "occurred_at": f"2026-12-28T12:0{i}:00Z", "fields": {}})
    out = centralen_overview(store, switches, OWNER, ingestor=small, now=NOW)
    assert out["pending_delivery"] == {"pending": 2, "lost": 3, "degraded": True}


def test_episoder_vises_ogsaa_for_kilder_der_kun_sender_tilstandsskift(world):
    """Fundet live 29/12: heartbeat og bridge sender kun skift (aldrig målinger), så de står aldrig i last_good.
    Oversigten sagde «ingen kilder» mens en bro-episode var åben. Episoderne skal være med."""
    store, switches, ing, projector = world
    ing.registry.register(SourceSpec(name="heartbeat", scope="shared", provider_ok=True))
    ing.registry.register(SourceSpec(name="bridge", scope="shared", provider_ok=True))

    def ev(key, kind, hhmm, source, subject):
        return {"source": source, "dedupe_key": key, "kind": kind, "subject": subject,
                "occurred_at": f"2026-12-28T{hhmm}:00Z", "fields": {}}

    for r in (ev("h1", "heartbeat.degraded", "11:50", "heartbeat", "heartbeat"),
              ev("h2", "heartbeat.recovered", "11:55", "heartbeat", "heartbeat"),
              ev("h3", "heartbeat.degraded", "12:00", "heartbeat", "heartbeat"),
              ev("h4", "heartbeat.recovered", "12:02", "heartbeat", "heartbeat"),
              ev("b1", "bridge.offline", "12:05", "bridge", "discord")):
        assert ing.ingest(r) == "added"
    projector.refresh(holder="w")
    out = centralen_overview(store, switches, OWNER, ingestor=ing, now=NOW)
    assert out["episodes"]["open"] == 1 and out["episodes"]["closed"] == 2  # asymmetrisk: en ombytning ses
    assert out["episodes"]["recent"] == [
        {"subject": "discord", "opened_at": "2026-12-28T12:05:00Z", "closed_at": None},
        {"subject": "heartbeat", "opened_at": "2026-12-28T12:00:00Z", "closed_at": "2026-12-28T12:02:00Z"},
        {"subject": "heartbeat", "opened_at": "2026-12-28T11:50:00Z", "closed_at": "2026-12-28T11:55:00Z"},
    ]


def test_uden_episoder_er_listen_tom_og_taelles_til_nul_fordi_de_er_kendt(world):
    store, switches, ing, _ = world
    out = centralen_overview(store, switches, OWNER, ingestor=ing, now=NOW)
    assert out["episodes"] == {"open": 0, "closed": 0, "recent": []}


def test_uden_ingestor_er_levering_umaalt_og_ikke_nul(world):
    store, switches, _, _ = world
    out = centralen_overview(store, switches, OWNER, ingestor=None, now=NOW)
    assert out["pending_delivery"] == {"measured": False}


BEAT = {"last_tick_at": "2026-12-28T12:09:30Z", "age_s": 30, "interval_s": 30, "stale": False, "status": "ok",
        "added": 2, "error": None, "ticks": 5, "pending": 3, "lost": 1, "degraded": True, "last_bus_id": 40}


def test_uden_ingestor_men_med_et_hjerteslag_kommer_levering_fra_jobbet(world):
    store, switches, _, _ = world
    out = centralen_overview(store, switches, OWNER, ingestor=None, now=NOW, runtime=BEAT)
    assert out["runtime"] == BEAT
    assert out["pending_delivery"] == {"pending": 3, "lost": 1, "degraded": True, "stale": False}


def test_et_forældet_hjerteslag_goer_levering_forældet_og_ikke_aktuel(world):
    store, switches, _, _ = world
    stale = {**BEAT, "stale": True, "age_s": 900}
    out = centralen_overview(store, switches, OWNER, ingestor=None, now=NOW, runtime=stale)
    assert out["runtime"]["stale"] is True and out["pending_delivery"]["stale"] is True


def test_uden_hjerteslag_er_jobbet_umaalt(world):
    store, switches, _, _ = world
    out = centralen_overview(store, switches, OWNER, ingestor=None, now=NOW)
    assert out["runtime"] == {"measured": False} and out["pending_delivery"] == {"measured": False}


def test_en_ingestor_i_samme_proces_gaar_forud_for_hjerteslaget(world):
    store, switches, ing, _ = world
    out = centralen_overview(store, switches, OWNER, ingestor=ing, now=NOW, runtime=BEAT)
    assert out["pending_delivery"] == {"pending": 0, "lost": 0, "degraded": False}


def test_oversigten_er_skrivebeskyttet(world):
    store, switches, ing, _ = world
    with store.reader() as conn:
        before = [tuple(r) for r in conn.execute("SELECT * FROM observations").fetchall()]
    centralen_overview(store, switches, OWNER, ingestor=ing, now=NOW)
    with store.reader() as conn:
        assert [tuple(r) for r in conn.execute("SELECT * FROM observations").fetchall()] == before


# ── hvad brugte tiden ───────────────────────────────────────────────────────

def _report(total, spans, *, residual=0, outcome="done", missing=("dispatch_split",)):
    return {"total_ms": total, "spans_ms": spans, "residual_ms": residual, "missing": list(missing),
            "outcome": outcome}


def test_percentil_er_en_nearest_rank():
    assert percentile([], 95) is None
    assert percentile([10], 95) == 10
    assert percentile(list(range(1, 101)), 95) == 95 and percentile(list(range(1, 101)), 50) == 50
    assert percentile(list(range(1, 11)), 95) == 10  # nearest-rank RUNDER OP: ceil(9,5)=10, ikke 9


def test_tidsopsummeringen_ser_hvad_der_brugte_tiden_og_hvad_der_ikke_er_maalt():
    reports = [_report(1000 + i, {"build": 100, "build_to_first_event": 800}, residual=100 + i) for i in range(20)]
    out = summarize_spans(reports)
    assert out["n"] == 20 and out["spans"]["build_to_first_event"]["p50"] == 800
    assert out["largest"] == "build_to_first_event" and out["residual_share"] == pytest.approx(0.11, abs=0.01)
    assert out["missing"] == {"dispatch_split": 20}  # umålt tælles, aldrig nul


def test_et_forsoeg_uden_noget_maalt_er_umaalt_og_ikke_en_nul_tid():
    out = summarize_spans([_report(9000, {}, residual=9000, outcome="error",
                                   missing=("dispatch_split", "build", "queue_to_build"))])
    assert out["spans"] == {} and out["largest"] is None and out["residual_share"] == 1.0
    assert out["outcomes"] == {"error": 1} and out["missing"]["build"] == 1


def test_ingen_forsoeg_er_umaalt():
    assert summarize_spans([]) == {"n": 0, "measured": False}


def test_oversigten_markerer_tid_som_umaalt_uden_data_og_bruger_den_ellers(world):
    store, switches, ing, _ = world
    assert centralen_overview(store, switches, OWNER, ingestor=ing, now=NOW)["time"] == {"n": 0, "measured": False}
    out = centralen_overview(store, switches, OWNER, ingestor=ing, now=NOW,
                             turn_reports=[_report(1000, {"build": 100})])
    assert out["time"]["n"] == 1


# ── lokale mål (spec §9.2) ──────────────────────────────────────────────────

def test_lokal_forberedelse_holder_malet_paa_et_varmt_lager(world, monkeypatch):
    """Mål: «Warm local preparation … p95 ≤ 500 ms» og «Unchanged … after tool results … p95 ≤ 300 ms». Måles her
    på syntetiske data og en lille fil: et mikro-mål af den LOKALE del, ikke rigtig trafik og ikke udbyderen."""
    store, switches, ing, _ = world
    from core.services.prompt_sections import continuity_handoff as mod
    monkeypatch.setattr(mod, "_store_factory", lambda: store)
    monkeypatch.setattr(mod, "_now", _clock)
    monkeypatch.setattr(mod, "is_enabled", lambda: True)
    first = mod.build_continuity_handoff_section("Hvad er der sket siden sidst?")
    assert first, "sektionen skal faktisk bygges, ellers måler vi ingenting"
    samples = []
    for _ in range(60):
        started = time.perf_counter()
        again = mod.build_continuity_handoff_section("Hvad er der sket siden sidst?")
        samples.append((time.perf_counter() - started) * 1000)
        assert again == first  # uændret tilstand giver uændret tekst
    assert percentile(samples, 95) <= 300, f"p95 {percentile(samples, 95):.1f} ms"
