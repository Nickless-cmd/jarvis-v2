"""Continuity-v1 inkrement 5: Ingestor og Projector koblet på driften (baggrundsjob over eventbussen).

Jobbet skriver KUN til continuity.db. Det tænder ingen udtryks- eller leveringssti: handoff, lokalt svar og
notifikationer er uberørt, og en egen kontakt (``ingest``) kan slukke selve indtagelsen.
"""
from __future__ import annotations

import threading
import time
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


def _events(job):
    """Indtagne hændelser uden tilmeldingerne (source.monitoring_started), der er baseline og ikke en hændelse."""
    return [(i, o) for i, o in job.store.observations(limit=100_000) if o.kind != "source.monitoring_started"]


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
    # 2 bus-hændelser + 2 tilmeldinger (bridge og heartbeat) første gang
    assert out == {"status": "ok", "added": 4, "refreshed": True, "error": None}
    rev = job.store.current_revision("shared")
    assert rev is not None and {o.source for _, o in _events(job)} == {"heartbeat"}


def test_naeste_tick_laeser_kun_nyt_og_er_idempotent(make):
    job = make([_ev(1), _ev(2)])
    job.tick()
    again = job.tick()
    assert again["added"] == 0 and job.bus.asked[-1] == 2  # fra den sidst sete id, ikke fra en genlæsning
    assert len(_events(job)) == 2


def test_en_stor_bagkatalog_laeses_i_flere_batches(make):
    job = make([_ev(i) for i in range(1, 451)], batch=200)
    assert job.tick()["added"] == 450 + 2  # + tilmeldingerne
    assert len(_events(job)) == 450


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
    assert rt._run is None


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
    down = {"on": True}

    def flaky(obs):
        if down["on"]:  # lageret er nede i hele det første tick (indtagelse, tilmelding og drain)
            raise OSError(28, "No space left on device")
        return real(obs)

    job.store.add_observation = flaky
    first = job.tick()
    # hændelsen OG de to tilmeldinger (bridge, heartbeat) venter i køen, ingen er tabt
    assert first["added"] == 0 and job.ingestor.pending_count == 3 and job.store.observations() == []
    down["on"] = False
    second = job.tick()
    assert job.ingestor.pending_count == 0 and len(_events(job)) == 1  # drain flyttede dem over
    assert len(job.store.observations()) == 3
    assert second["status"] == "ok"


def test_projektionen_genberegnes_kun_naar_der_er_en_grund(make):
    job = make([_ev(1)], refresh_every=10)
    calls = []
    real = job.projector.refresh
    job.projector.refresh = lambda **kw: calls.append(1) or real(**kw)
    job.tick()  # nyt input og ingen revision endnu
    job.tick()  # intet nyt, revision findes, ikke i den periodiske tur
    assert len(calls) == 1


# ── livscyklus: ét job ad gangen, også efter en stop-timeout (Codex' review af b8c24b97a) ──────────────────────────

class _Job:
    """Et jobs tick: det første kan holdes tilbage, så det er «langsomt» (Codex' scenarie)."""

    def __init__(self, hold_first: bool = False):
        self.ticks = 0
        self.interval_s = None
        self.entered = threading.Event()
        self.release = threading.Event()
        self._hold = hold_first
        self.counted = threading.Event()

    def tick(self):
        self.ticks += 1
        self.counted.set()
        if self._hold and self.ticks == 1:
            self.entered.set()
            assert self.release.wait(10), "testen slap aldrig det langsomme tick"
        return {"status": "ok"}


@pytest.fixture
def lifecycle(monkeypatch):
    """Et rent livscyklus-miljø: ingen kørende tråd før eller efter, og _build leverer de jobs testen vælger."""
    monkeypatch.setattr(rt, "_run", None)
    built: list[_Job] = []
    queue: list[_Job] = []

    def build():
        job = queue.pop(0) if queue else _Job()
        built.append(job)
        return job

    monkeypatch.setattr(rt, "_build", build)
    yield queue, built
    for job in built:
        job.release.set()
    rt.stop_continuity_runtime(timeout_s=3)


def test_efter_en_stop_timeout_afvises_en_ny_start_og_det_gamle_job_koerer_ikke_et_tick_mere(lifecycle):
    """Codex' reproduktion: første tick holdes, stop times ud, start igen. Før: start gav True og ryddede det FÆLLES stop-event,
    så det gamle job fortsatte og to job kørte samtidig."""
    queue, built = lifecycle
    slow = _Job(hold_first=True)
    queue.append(slow)
    assert rt.start_continuity_runtime(interval_s=0.01) is True
    assert slow.entered.wait(5)                                   # det første tick er i gang og står stille
    old_run = rt._run
    assert rt.stop_continuity_runtime(timeout_s=0.1) is False     # timeout: tråden lever stadig
    assert rt._run is old_run and old_run.thread.is_alive()       # referencen BEVARES (før: _thread = None)
    assert rt.start_continuity_runtime(interval_s=0.01) is False  # og en ny start afvises mens den gamle tråd lever
    assert len(built) == 1                                        # der blev ikke engang bygget et nyt job
    slow.release.set()                                            # det langsomme tick bliver færdigt
    old_run.thread.join(5)
    assert not old_run.thread.is_alive()
    assert slow.ticks == 1                                        # det gamle job tikkede ALDRIG igen efter stop
    assert old_run.stop.is_set()


def test_naar_det_gamle_job_er_stoppet_kan_et_nyt_starte_med_sit_eget_stop_event(lifecycle):
    queue, built = lifecycle
    slow = _Job(hold_first=True)
    queue.append(slow)
    rt.start_continuity_runtime(interval_s=0.01)
    assert slow.entered.wait(5)
    old_run = rt._run
    rt.stop_continuity_runtime(timeout_s=0.05)
    slow.release.set()
    old_run.thread.join(5)
    fresh = _Job()
    queue.append(fresh)
    assert rt.start_continuity_runtime(interval_s=0.01) is True
    new_run = rt._run
    assert new_run is not old_run and new_run.stop is not old_run.stop
    assert fresh.counted.wait(5) and not new_run.stop.is_set()    # det nye job lever og er ikke stoppet af det gamles event
    assert old_run.stop.is_set() and not old_run.thread.is_alive()
    assert slow.ticks == 1                                        # det gamle job er stadig ikke vågnet
    assert rt.stop_continuity_runtime(timeout_s=3) is True and rt._run is None


def test_mange_samtidige_starter_giver_praecis_et_job(lifecycle):
    _, built = lifecycle
    results: list[bool] = []
    barrier = threading.Barrier(10)

    def go():
        barrier.wait()
        results.append(rt.start_continuity_runtime(interval_s=0.05))

    threads = [threading.Thread(target=go) for _ in range(10)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(10)
    assert results.count(True) == 1 and results.count(False) == 9 and len(built) == 1


def test_stop_uden_et_kørende_job_er_en_ufarlig_nej_og_kan_gentages(lifecycle):
    assert rt.stop_continuity_runtime() is True
    assert rt.stop_continuity_runtime() is True


def test_en_normal_stop_returnerer_sand_rydder_referencen_og_logger_stoppet(lifecycle, caplog):
    import logging

    caplog.set_level(logging.INFO, logger=rt.logger.name)
    assert rt.start_continuity_runtime(interval_s=0.01) is True
    assert rt.stop_continuity_runtime(timeout_s=5) is True
    assert rt._run is None
    assert "continuity-runtime: stoppet" in caplog.text


def test_der_logges_kun_stoppet_naar_stoppet_er_konstateret(lifecycle, caplog):
    import logging

    queue, _ = lifecycle
    slow = _Job(hold_first=True)
    queue.append(slow)
    caplog.set_level(logging.INFO, logger=rt.logger.name)
    rt.start_continuity_runtime(interval_s=0.01)
    assert slow.entered.wait(5)
    assert rt.stop_continuity_runtime(timeout_s=0.05) is False
    assert "continuity-runtime: stoppet" not in caplog.text          # ikke stoppet endnu: ingen løgn i loggen
    assert "stop-timeout" in caplog.text                              # men timeouten SIGES
    slow.release.set()


def test_en_start_der_fejler_i_build_efterlader_ikke_livscyklussen_forgiftet(monkeypatch):
    monkeypatch.setattr(rt, "_run", None)
    calls = {"n": 0}

    def build():
        calls["n"] += 1
        if calls["n"] == 1:
            raise OSError("lageret kan ikke åbnes")
        return _Job()

    monkeypatch.setattr(rt, "_build", build)
    with pytest.raises(OSError):
        rt.start_continuity_runtime(interval_s=0.01)
    assert rt._run is None
    assert rt.start_continuity_runtime(interval_s=0.01) is True
    assert rt.stop_continuity_runtime(timeout_s=3) is True


def test_jobbet_faar_det_interval_det_blev_startet_med(lifecycle):
    queue, built = lifecycle
    rt.start_continuity_runtime(interval_s=7)
    assert built[0].interval_s == 7


def test_en_langsom_stop_blokerer_ikke_en_samtidig_start_forespoergsel(lifecycle):
    """join sker UDEN for livscyklus-låsen: mens stop venter på et langsomt tick, svarer en samtidig start straks (afvist)."""
    queue, built = lifecycle
    slow = _Job(hold_first=True)
    queue.append(slow)
    rt.start_continuity_runtime(interval_s=0.01)
    assert slow.entered.wait(5)
    stopper = threading.Thread(target=lambda: rt.stop_continuity_runtime(timeout_s=2.0))
    stopper.start()
    time.sleep(0.3)                                   # stop står nu og venter i sin join
    started = time.monotonic()
    assert rt.start_continuity_runtime(interval_s=0.01) is False
    assert time.monotonic() - started < 0.5           # svaret kom straks og ventede ikke på stoppets timeout
    slow.release.set()
    stopper.join(5)


def test_stop_kaldt_fra_selve_jobtraaden_venter_ikke_paa_sig_selv(lifecycle):
    """En tråd kan ikke vente på sig selv: join på den aktuelle tråd kaster RuntimeError og ville dræbe tråden midt i tikket.
    Stop fra et tick sætter derfor eventet, melder 'ikke konstateret stoppet' (False) og lader loopet slutte af sig selv."""
    queue, built = lifecycle
    seen: dict = {}

    class SelfStopper(_Job):
        def tick(self):
            self.ticks += 1
            try:
                seen["result"] = rt.stop_continuity_runtime(timeout_s=1)
            except BaseException as exc:  # noqa: BLE001 - testen skal se enhver fejl, ikke kun én type
                seen["error"] = repr(exc)
            self.counted.set()

    job = SelfStopper()
    queue.append(job)
    assert rt.start_continuity_runtime(interval_s=0.01) is True
    assert job.counted.wait(5)
    run = rt._run
    run.thread.join(5)
    assert not run.thread.is_alive()                         # loopet sluttede af sig selv, fordi eventet var sat
    assert seen == {"result": False} and job.ticks == 1      # ingen RuntimeError, og ikke et tick mere
    assert rt.stop_continuity_runtime(timeout_s=1) is True   # udefra bekræftes det, og referencen ryddes
    assert rt._run is None


def _blokeret_mens_laasen_holdes(handling) -> bool:
    """Hold livscyklus-låsen udefra: handlingen må IKKE fuldføre før låsen slippes, og SKAL fuldføre bagefter. (Samme teknik som
    for broregistret: en tilfældig samtidighedstest kan overleve en fjernet lås, en holdt lås kan ikke.)"""
    done = threading.Event()
    rt._lifecycle.acquire()
    try:
        thread = threading.Thread(target=lambda: (handling(), done.set()))
        thread.start()
        blokeret = not done.wait(0.3)
    finally:
        rt._lifecycle.release()
    faerdig = done.wait(5)
    thread.join(5)
    return blokeret and faerdig


def test_start_venter_paa_livscyklus_laasen(lifecycle):
    assert _blokeret_mens_laasen_holdes(lambda: rt.start_continuity_runtime(interval_s=0.05))


def test_stop_laeser_registreringen_under_livscyklus_laasen(lifecycle):
    """Første lås-sektion i stop, målt ALENE: et langsomt tick og kort timeout, så stop aldrig når den anden sektion."""
    queue, _ = lifecycle
    slow = _Job(hold_first=True)
    queue.append(slow)
    rt.start_continuity_runtime(interval_s=0.01)
    assert slow.entered.wait(5)
    assert _blokeret_mens_laasen_holdes(lambda: rt.stop_continuity_runtime(timeout_s=0.05))


def test_stop_rydder_registreringen_under_livscyklus_laasen(lifecycle):
    """Anden lås-sektion, målt ALENE: låsen tages FØRST efter at stop har passeret den første og venter i sin join."""
    queue, _ = lifecycle
    slow = _Job(hold_first=True)
    queue.append(slow)
    rt.start_continuity_runtime(interval_s=0.01)
    assert slow.entered.wait(5)
    done = threading.Event()
    stopper = threading.Thread(target=lambda: (rt.stop_continuity_runtime(timeout_s=5), done.set()))
    stopper.start()
    time.sleep(0.3)                       # stop har passeret sin første lås og står i join
    rt._lifecycle.acquire()
    try:
        slow.release.set()                # tikket slutter, join kommer tilbage...
        assert not done.wait(0.3)         # ...men oprydningen af registreringen venter på låsen
    finally:
        rt._lifecycle.release()
    assert done.wait(5)
    stopper.join(5)
    assert rt._run is None
