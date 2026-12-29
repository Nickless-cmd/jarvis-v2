"""Continuity-v1 inkrement 5: Ingestor og Projector koblet på driften (baggrundsjob over eventbussen).

Jobbet skriver KUN til continuity.db. Det tænder ingen udtryks- eller leveringssti: handoff, lokalt svar og
notifikationer er uberørt, og en egen kontakt (``ingest``) kan slukke selve indtagelsen.
"""
from __future__ import annotations

import threading
from datetime import UTC, datetime

import pytest

from core.services import continuity_runtime as rt
from core.services.continuity_store import ContinuityStore
from core.services.continuity_switches import Switches

NOW = datetime(2026, 12, 29, 12, 0, tzinfo=UTC)


def _clock():
    return NOW


class Bus:
    """Eventbussens læsegrænseflade: kun recent_since_id, ligesom den rigtige."""

    def __init__(self, events):
        self.events = events
        self.asked: list[int] = []

    def recent_since_id(self, after_id, *, limit=100):
        self.asked.append(after_id)
        return [e for e in self.events if e["id"] > after_id][:limit]


def _ev(i, kind="heartbeat.degraded"):
    return {"id": i, "kind": kind, "payload": {"subject": "hb"}, "created_at": "2026-12-29T11:55:00+00:00"}


@pytest.fixture
def make(tmp_path, monkeypatch):
    state: dict = {}  # kontakterne bor i runtime-state; en test må aldrig røre den rigtige
    monkeypatch.setattr("core.runtime.db_core.get_runtime_state_value", lambda key, default=None: state.get(key, default))
    monkeypatch.setattr("core.runtime.db_core.set_runtime_state_value", lambda key, value: state.__setitem__(key, value))

    def _make(events, **kw):
        store = ContinuityStore(tmp_path / "continuity.db", clock=_clock)
        kw.setdefault("probes", [])  # proberne har egne tests; her må intet læse miljøets cache
        return rt.ContinuityRuntime(store, Bus(events), clock=_clock, **kw)
    return _make


def test_et_tick_indtager_publicerer_og_rapporterer(make):
    job = make([_ev(1), _ev(2, "heartbeat.recovered"), _ev(3, "ukendt.kind")])
    out = job.tick()
    assert out == {"status": "ok", "added": 2, "refreshed": True, "error": None}
    rev = job.store.current_revision("shared")
    assert rev is not None and {o.source for _, o in job.store.observations()} == {"heartbeat"}


def test_naeste_tick_laeser_kun_nyt_og_er_idempotent(make):
    job = make([_ev(1), _ev(2)])
    job.tick()
    again = job.tick()
    assert again["added"] == 0 and job.bus.asked[-1] == 2  # fra den sidst sete id, ikke fra en genlæsning
    assert len(job.store.observations()) == 2


def test_en_stor_bagkatalog_laeses_i_flere_batches(make):
    job = make([_ev(i) for i in range(1, 451)], batch=200)
    assert job.tick()["added"] == 450
    assert len(job.store.observations()) == 450


def test_kontakten_ingest_slukker_indtagelsen_uden_at_roere_noget(make):
    job = make([_ev(1)])
    assert job.switches.set("ingest", False, by="guard").status == "set"
    assert job.tick() == {"status": "disabled", "added": 0, "refreshed": False, "error": None}
    assert job.store.observations() == [] and job.bus.asked == []


def test_kontakten_er_tændt_som_standard_og_kun_ejeren_taender_igen(make):
    job = make([])
    assert job.switches.is_on("ingest") is True
    job.switches.set("ingest", False, by="guard")
    assert job.switches.set("ingest", True, by="guard").status == "refused"
    assert job.switches.set("ingest", True, by="owner").status == "set"


def test_en_fejl_bliver_til_en_status_og_jobbet_overlever(make):
    job = make([_ev(1)])
    job.bus.recent_since_id = lambda *a, **k: (_ for _ in ()).throw(OSError("bus nede"))
    out = job.tick()
    assert out["status"] == "error" and out["error"] == "OSError" and out["added"] == 0
    job.bus = Bus([_ev(1)])
    assert job.tick()["status"] == "ok"  # næste tick virker igen


def test_jobbet_taender_ingen_udtryks_eller_leveringssti(make):
    job = make([_ev(1)])
    job.tick()
    assert (job.switches.is_on("handoff"), job.switches.is_on("local_voice")) == (False, False)
    assert job.switches.log() == []  # intet blev slået til eller fra af jobbet


def test_uaendret_tilstand_gentager_ikke_en_revision(make):
    job = make([_ev(1)], refresh_every=1)
    job.tick()
    first = job.store.current_revision("shared").revision
    job.tick()
    assert job.store.current_revision("shared").revision == first


def test_traaden_starter_og_stopper_ved_signal(tmp_path, monkeypatch):
    ticks = threading.Event()
    monkeypatch.setattr(rt, "_build", lambda: type("J", (), {"tick": lambda self: ticks.set() or {"status": "ok"}})())
    assert rt.start_continuity_runtime(interval_s=0.01) is True
    assert rt.start_continuity_runtime(interval_s=0.01) is False  # ikke to tråde
    assert ticks.wait(2)
    rt.stop_continuity_runtime()
    assert rt._thread is None


def _app_tree():
    import ast
    from pathlib import Path
    return ast.parse((Path(rt.__file__).parents[2] / "apps/api/jarvis_api/app.py").read_text())


def test_jobbet_er_koblet_paa_app_en_kun_i_runtime_services_blokken():
    import ast
    imports_in_runtime_block = False
    imports_elsewhere = 0
    for node in ast.walk(_app_tree()):
        if isinstance(node, ast.If) and isinstance(node.test, ast.Name) and node.test.id == "runtime_services_enabled":
            for child in ast.walk(node):
                if isinstance(child, ast.ImportFrom) and child.module == "core.services.continuity_runtime":
                    imports_in_runtime_block = True
    for node in ast.walk(_app_tree()):
        if isinstance(node, ast.ImportFrom) and node.module == "core.services.continuity_runtime":
            imports_elsewhere += 1
    assert imports_in_runtime_block, "start skal ligge i runtime_services_enabled-blokken"
    assert imports_elsewhere == 1  # og ingen andre steder: API-enheden uden runtime-services starter intet


def test_jobbet_stoppes_i_nedlukningen():
    import ast
    names = {c.value for n in ast.walk(_app_tree()) if isinstance(n, ast.Tuple) and n.elts
             and isinstance(n.elts[0], ast.Constant) for c in n.elts[:1]}
    assert "stop_continuity_runtime" in names


def test_markoeren_husker_ogsaa_hvad_der_ikke_kunne_indtages(make):
    """Et ukendt event (id 2) efterlader intet spor i lageret. Jobbet skal alligevel læse videre fra 2 og ikke
    fra 1, ellers genlæses det for evigt (lagerets position er kun det sidste KENDTE event)."""
    job = make([_ev(1), _ev(2, "ukendt.kind")])
    job.tick()
    job.tick()
    assert job.bus.asked[-1] == 2


def test_en_ventende_koe_toemmes_naar_lageret_er_tilbage(make):
    job = make([_ev(1)])
    real = job.store.add_observation
    calls = {"n": 0}

    def flaky(obs):
        calls["n"] += 1
        if calls["n"] <= 2:  # indtagelsen OG drain i samme tick prøver og fejler; først næste tick lykkes det
            raise OSError(28, "No space left on device")
        return real(obs)

    job.store.add_observation = flaky
    first = job.tick()
    assert first["added"] == 0 and job.ingestor.pending_count == 1 and job.store.observations() == []
    second = job.tick()
    assert job.ingestor.pending_count == 0 and len(job.store.observations()) == 1  # drain flyttede den over
    assert second["status"] == "ok"


def test_projektionen_genberegnes_kun_naar_der_er_en_grund(make):
    job = make([_ev(1)], refresh_every=10)
    calls = []
    real = job.projector.refresh
    job.projector.refresh = lambda **kw: calls.append(1) or real(**kw)
    job.tick()  # nyt input og ingen revision endnu
    job.tick()  # intet nyt, revision findes, ikke i den periodiske tur
    assert len(calls) == 1
