"""Continuity-v1 inkrement 5: Ingestor og Projector koblet på driften.

Et baggrundsjob læser eventbussen, indtager de kendte hændelser i ``continuity.db`` og publicerer en revision.
Jobbet SKRIVER KUN dér: det tænder ingen udtryks- eller leveringssti (handoff, lokalt svar og notifikationer
er egne kontakter, alle FRA), og kontakten ``ingest`` kan slukke selve indtagelsen uden at røre noget andet.

Ét job pr. proces med runtime-services (samme enhedsregel som de andre baggrundsjob), så lageret har én skriver.
En fejl i et tick bliver en status og en logline; jobbet lever videre og prøver igen næste gang.
"""
from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from core.services.continuity_ingest import Ingestor, bus_sources, default_registry
from core.services.continuity_probes import (
    BridgePresenceProbe, heartbeat_expected_interval_s, read_heartbeat_plan,
)
from core.services.continuity_projector import Projector
from core.services.continuity_records import utc_iso
from core.services.continuity_runtime_status import RuntimeStatus
from core.services.continuity_store import ContinuityStore
from core.services.continuity_switches import Switches

logger = logging.getLogger(__name__)

DB_NAME = "continuity.db"
HOLDER = "continuity-runtime"
DEFAULT_INTERVAL_S = 30.0
MAX_BATCHES = 20  # øvre grænse pr. tick; resten tages næste gang
#: Er lagerets bus-position mere end så mange events bag bussens hoved ved opstart, hoppes der frem i stedet for at afspille bagkataloget.
#: Målt 30/12-2026: 3,3 mio. events ved 4.000 pr. tick tog cirka 8 timer, og heartbeat så imens ud som 14 dage tavs.
BACKLOG_LIMIT_EVENTS = 100_000
#: Efter et spring begynder indtagelsen så mange events før hovedet (cirka fire timers trafik på CT105).
BACKLOG_WINDOW_EVENTS = 40_000
DEFAULT_PROBE_EVERY_S = 60.0


class ContinuityRuntime:
    def __init__(
        self, store: ContinuityStore, bus: Any, *, clock: Callable[[], datetime],
        batch: int = 200, refresh_every: int = 10, interval_s: float = DEFAULT_INTERVAL_S,
        probes: list[Any] | None = None, probe_every_s: float = DEFAULT_PROBE_EVERY_S,
        heartbeat_plan: Callable[[], dict[str, Any] | None] = read_heartbeat_plan,
    ) -> None:
        self.store = store
        self.bus = bus
        self._clock = clock
        self._batch = batch
        self._refresh_every = max(1, refresh_every)
        self.interval_s = interval_s
        self._ticks = 0
        self._beats = 0
        self.status = RuntimeStatus(store, clock=clock)
        self._cursor: int | None = None  # None = find positionen i lageret ved første tick
        self.switches = Switches(store, clock=clock)
        registry = default_registry()
        self.ingestor = Ingestor(store, registry, clock=clock, switches=self.switches)
        # De forventede intervaller gør stilhed til et eksplicit hul (no_samples) i stedet for et fravær.
        self.projector = Projector(store, clock=clock, partition="shared",
                                   expected_intervals=registry.expected_intervals())
        self.probes = list(probes) if probes is not None else [BridgePresenceProbe(clock=clock)]
        self.probe_every_s = probe_every_s
        self._last_probe: datetime | None = None
        self._enrolled: set[str] = set()
        self._seen_ingest_max = 0  # lagerets højeste indtagelses-id ved sidste tick (en nedgang = en gendannelse)
        self.heartbeat_plan = heartbeat_plan

    def _apply_heartbeat_plan(self) -> bool:
        """Heartbeats frist er schedulerens EGEN plan, læst på ny hvert tick (så en ændring slår igennem).
        Returnerer om forventningen ændrede sig, så projektionen genberegnes med det samme."""
        try:
            plan = self.heartbeat_plan()
        except Exception as exc:  # planen kan ikke læses: schedulerens standard, aldrig «ingen forventning»
            logger.warning("continuity-runtime: heartbeat-planen kunne ikke læses: %s", exc)
            plan = None
        expected = heartbeat_expected_interval_s(plan)
        before = self.projector.expected_intervals.get("heartbeat")
        if expected is None:
            self.projector.expected_intervals.pop("heartbeat", None)
        else:
            self.projector.expected_intervals["heartbeat"] = expected
        return expected != before

    def _detect_restore(self) -> None:
        """Lageret er gået BAGLÆNS siden sidste tick (højeste indtagelses-id er faldet): et ældre snapshot er gendannet, eller de nyeste
        rækker er slettet. Så er markøren i hukommelsen forkert (den står efter hændelser lageret har mistet), tilmeldingerne kan være
        væk, og projektionen er blanket. Markøren genfindes i lagerets egen position, tilmeldingerne skrives igen (stabile nøgler:
        findes de, er det en dublet), og en ny refresh er forfalden. En sletning er harmløs her: tombstones spærrer genindtagelsen."""
        current = self.store.max_ingest_id()
        if current < self._seen_ingest_max:
            logger.warning("continuity-runtime: lageret er gået baglæns (%s -> %s); markør og tilmeldinger genfindes",
                           self._seen_ingest_max, current)
            self._cursor = None
            self._enrolled.clear()
            self.projector.needs_refresh = True
        self._seen_ingest_max = current

    def _bus_head(self) -> int | None:
        """Bussens nyeste event-id, eller None hvis bussen ikke kan svare (en ældre buss uden ``recent``, eller en fejl)."""
        recent = getattr(self.bus, "recent", None)
        if recent is None:
            return None
        try:
            return max((int(e["id"]) for e in recent(limit=1) if "id" in e), default=None)
        except Exception as exc:  # ukendt hoved: ingen spring, og den normale indhentning virker som før
            logger.warning("continuity-runtime: bussens hoved kunne ikke læses (%s); ingen spring", exc)
            return None

    def _skip_backlog(self) -> None:
        """Ved OPSTART (markøren ukendt) og et lager langt bag bussen: hop frem til hovedet minus et vindue.

        Uden det afspilles hele bagkataloget i skridt på ``_batch`` x ``MAX_BATCHES`` pr. tick. Det oversprungne er ægte uovervåget tid, så det
        bliver et EKSPLICIT hul (``source.coverage_lost`` fra lagerets sidste buss-observation til nu), aldrig stilhed og aldrig en opfundet måling.
        Et lager der aldrig har været overvåget har intet at have mistet: der hoppes, men der opfindes intet hul. Positionen flyttes aldrig bagud."""
        if self._cursor is not None:
            return
        head = self._bus_head()
        if head is None:
            return
        position = self.store.max_bus_seq()
        if head - position <= BACKLOG_LIMIT_EVENTS:
            return
        target = max(position, head - BACKLOG_WINDOW_EVENTS)
        last_seen = self.store.last_bus_time()
        now = utc_iso(self._clock())
        logger.warning("continuity-runtime: bus-bagkataloget springes over (position %s, hoved %s): fortsætter fra %s", position, head, target)
        self._cursor = target
        if last_seen is None:
            return
        for source in bus_sources():
            self.ingestor.ingest({
                "source": source, "source_generation": 1, "dedupe_key": f"backlog_skipped:{position}:{target}", "subject": source,
                "kind": "source.coverage_lost", "occurred_at": now,
                "fields": {"start": last_seen, "end": now, "reason": "backlog_skipped"},
            })

    def _enroll(self) -> int:
        """Skriv ét tilmeldingsfaktum pr. kilde der forventes målt. Det er baselinen for en kilde der aldrig leverer en måling:
        uden den fandtes der intet at regne en frist fra, og en kilde der aldrig målte ville ikke give et hul.

        Nøglen er stabil (ikke pr. proces), så den ÆLDSTE tilmelding bliver ved med at være baselinen over genstarter. Tilmeldingen er
        hverken en måling eller «seneste gode». En afvist eller ubekræftet tilmelding prøves igen næste tick."""
        added = 0
        for source in sorted(self.projector.expected_intervals):
            if source in self._enrolled:
                continue
            result = self.ingestor.ingest({
                "source": source, "source_generation": 1, "dedupe_key": f"monitoring_started:{source}", "subject": source,
                "kind": "source.monitoring_started", "occurred_at": utc_iso(self._clock()), "fields": {},
            })
            if result in ("added", "duplicate", "unconfirmed"):  # ubekræftet ligger allerede i køen
                self._enrolled.add(source)
                added += result == "added"
        return added

    def _run_probes(self) -> int:
        """Kør probene når der er gået et interval siden sidst. En probe der kaster, taber kun sin egen måling."""
        now = self._clock()
        if self._last_probe is not None and (now - self._last_probe).total_seconds() < self.probe_every_s:
            return 0
        self._last_probe = now
        added = 0
        for probe in self.probes:
            try:
                raw = probe.sample()
            except Exception as exc:  # en defekt probe må ikke vælte tikket; dens kilde får bare ingen måling
                logger.warning("continuity-runtime: probe fejlede: %s", exc)
                continue
            if raw is not None and self.ingestor.ingest(raw) == "added":
                added += 1
        return added

    def tick(self) -> dict[str, Any]:
        """Ét tick, og bagefter ét hjerteslag så Centralen kan se at jobbet lever (uanset udfaldet)."""
        try:
            out = self._tick()
        except Exception as exc:  # sidste skanse: _loop kalder tick() uden egen håndtering, så et escapet kast ville dræbe tråden
            logger.warning("continuity-runtime tick slap en fejl ud: %s", exc, exc_info=True)
            out = {"status": "error", "added": 0, "refreshed": False, "error": type(exc).__name__}
        self._beats += 1
        try:
            self.status.write(
                interval_s=self.interval_s, status=out["status"], added=out["added"], error=out["error"],
                ticks=self._beats, pending=self.ingestor.pending_count, lost=self.ingestor.lost_count,
                degraded=self.ingestor.degraded, last_bus_id=self.ingestor.last_bus_id,
            )
        except Exception as exc:  # målingen af et tick må ikke vælte det; manglende hjerteslag ses som «står stille»
            logger.warning("continuity-runtime kunne ikke skrive hjerteslag: %s", exc)
        return out

    def _tick(self) -> dict[str, Any]:
        if not self.switches.is_on("ingest"):
            return {"status": "disabled", "added": 0, "refreshed": False, "error": None}
        added = 0
        try:
            self._detect_restore()
            self._skip_backlog()
            for _ in range(MAX_BATCHES):
                added += self.ingestor.catch_up(self.bus, limit=self._batch, since=self._cursor)
                self._cursor = self.ingestor.last_bus_id
                if self.ingestor.last_batch < self._batch:
                    break
            added += self._run_probes()
            plan_changed = self._apply_heartbeat_plan()
            added += self._enroll()
            self.ingestor.drain()
            self._ticks += 1
            due = (
                added > 0 or plan_changed or self.projector.needs_refresh or self._ticks % self._refresh_every == 0
                or self.store.current_revision("shared") is None
            )
            refreshed = False
            if due:
                self.projector.refresh(holder=HOLDER)
                outcome = self.projector.last_outcome
                if outcome == "storage_error":
                    # Publiceringen mislykkedes: ingen revision, og Centralen må ikke se et sundt hjerteslag (en fejl der
                    # bliver til en værdi man ikke kan skelne fra et lovligt svar).
                    return {"status": "error", "added": added, "refreshed": False, "error": "storage_error"}
                if outcome in ("stale_writer", "superseded_rights"):
                    logger.warning("continuity-runtime: intet udgivet (%s); prøver igen", outcome)
                refreshed = outcome in ("published", "unchanged")
            # INDE i den beskyttede blok: en forbigående lagerfejl (StoreBusy under vedligeholdelse) er et fejl-tick, ikke et dødt job.
            self._seen_ingest_max = self.store.max_ingest_id()
        except Exception as exc:  # et tick må aldrig vælte jobbet; fejlen bliver en status og en logline
            logger.warning("continuity-runtime tick fejlede: %s", exc, exc_info=True)
            return {"status": "error", "added": added, "refreshed": False, "error": type(exc).__name__}
        return {"status": "ok", "added": added, "refreshed": refreshed, "error": None}


@dataclass
class _Run:
    """Ét kørende job: dets tråd OG dets eget stop-event. Hvert job har sit eget, så et gammelt jobs stop aldrig kan ryddes
    af en ny start (Codex' review af b8c24b97a: ét fælles event lod to job køre samtidig efter en stop-timeout)."""

    thread: threading.Thread
    stop: threading.Event


_run: _Run | None = None
_lifecycle = threading.Lock()  # serialiserer start og stop; holdes aldrig under en join


def _build() -> ContinuityRuntime:
    from core.eventbus.bus import event_bus
    from core.runtime import state_store

    path = Path(state_store._STATE_DIR) / DB_NAME
    return ContinuityRuntime(ContinuityStore(path, clock=lambda: datetime.now(UTC)), event_bus,
                             clock=lambda: datetime.now(UTC))


def _loop(job: Any, interval_s: float, stop: threading.Event) -> None:
    while not stop.is_set():
        job.tick()
        stop.wait(interval_s)


def start_continuity_runtime(*, interval_s: float = DEFAULT_INTERVAL_S) -> bool:
    """Start jobbet. False hvis et job allerede kører ELLER et gammelt job stadig er i gang med at stoppe (efter en stop-timeout
    lever tråden videre til dens igangværende tick er færdigt; en ny start afvises så længe, så der aldrig kører to job)."""
    global _run
    with _lifecycle:
        if _run is not None and _run.thread.is_alive():
            return False
        job = _build()  # kan kaste: så er _run urørt og livscyklussen ikke forgiftet
        job.interval_s = interval_s  # hjerteslaget skal oplyse det interval jobbet FAKTISK kører med
        stop = threading.Event()
        thread = threading.Thread(target=_loop, args=(job, interval_s, stop), daemon=True, name="continuity-runtime")
        _run = _Run(thread=thread, stop=stop)
        thread.start()
    logger.info("continuity-runtime: startet")
    return True


def stop_continuity_runtime(timeout_s: float = 5.0) -> bool:
    """Bed jobbet stoppe og vent højst ``timeout_s``. Sand hvis det er konstateret stoppet (eller aldrig kørte).

    Ved timeout BEVARES trådreferencen og falsk returneres: tråden kører stadig sit tick, og en ny start afvises til den er
    færdig. «Stoppet» logges kun når det er konstateret."""
    global _run
    with _lifecycle:
        run = _run
    if run is None:
        return True
    run.stop.set()
    if run.thread is threading.current_thread():
        # Kaldt fra selve jobtråden (fx et tick der beder om stop): en tråd kan ikke vente på sig selv, og join ville kaste
        # RuntimeError og dræbe tråden midt i tikket. Eventet er sat, så loopet slutter af sig selv efter dette tick; at det
        # ER stoppet er endnu ikke konstateret, så svaret er False og referencen bevares til en udefrakommende stop bekræfter.
        return False
    run.thread.join(timeout=timeout_s)  # UDEN for låsen: en langsom stop må ikke blokere en samtidig start-forespørgsel
    if run.thread.is_alive():
        logger.warning(
            "continuity-runtime: stop-timeout efter %.1f s — tråden kører stadig sit tick; en ny start afvises til den er færdig",
            timeout_s)
        return False
    with _lifecycle:
        if _run is run:
            _run = None
    logger.info("continuity-runtime: stoppet")
    return True
