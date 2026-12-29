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
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from core.services.continuity_ingest import Ingestor, default_registry
from core.services.continuity_projector import Projector
from core.services.continuity_runtime_status import RuntimeStatus
from core.services.continuity_store import ContinuityStore
from core.services.continuity_switches import Switches

logger = logging.getLogger(__name__)

DB_NAME = "continuity.db"
HOLDER = "continuity-runtime"
DEFAULT_INTERVAL_S = 30.0
MAX_BATCHES = 20  # øvre grænse pr. tick; resten tages næste gang


class ContinuityRuntime:
    def __init__(
        self, store: ContinuityStore, bus: Any, *, clock: Callable[[], datetime],
        batch: int = 200, refresh_every: int = 10, interval_s: float = DEFAULT_INTERVAL_S,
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
        self.ingestor = Ingestor(store, default_registry(), clock=clock, switches=self.switches)
        self.projector = Projector(store, clock=clock, partition="shared")

    def tick(self) -> dict[str, Any]:
        """Ét tick, og bagefter ét hjerteslag så Centralen kan se at jobbet lever (uanset udfaldet)."""
        out = self._tick()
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
            for _ in range(MAX_BATCHES):
                added += self.ingestor.catch_up(self.bus, limit=self._batch, since=self._cursor)
                self._cursor = self.ingestor.last_bus_id
                if self.ingestor.last_batch < self._batch:
                    break
            self.ingestor.drain()
            self._ticks += 1
            due = added > 0 or self._ticks % self._refresh_every == 0 or self.store.current_revision("shared") is None
            if due:
                self.projector.refresh(holder=HOLDER)
        except Exception as exc:  # et tick må aldrig vælte jobbet; fejlen bliver en status og en logline
            logger.warning("continuity-runtime tick fejlede: %s", exc, exc_info=True)
            return {"status": "error", "added": added, "refreshed": False, "error": type(exc).__name__}
        return {"status": "ok", "added": added, "refreshed": due, "error": None}


_thread: threading.Thread | None = None
_stop = threading.Event()


def _build() -> ContinuityRuntime:
    from core.eventbus.bus import event_bus
    from core.runtime import state_store

    path = Path(state_store._STATE_DIR) / DB_NAME
    return ContinuityRuntime(ContinuityStore(path, clock=lambda: datetime.now(UTC)), event_bus,
                             clock=lambda: datetime.now(UTC))


def _loop(job: Any, interval_s: float) -> None:
    while not _stop.is_set():
        job.tick()
        _stop.wait(interval_s)


def start_continuity_runtime(*, interval_s: float = DEFAULT_INTERVAL_S) -> bool:
    """Start jobbet. False hvis det allerede kører."""
    global _thread
    if _thread is not None and _thread.is_alive():
        return False
    _stop.clear()
    job = _build()
    job.interval_s = interval_s  # hjerteslaget skal oplyse det interval jobbet FAKTISK kører med
    _thread = threading.Thread(target=_loop, args=(job, interval_s), daemon=True, name="continuity-runtime")
    _thread.start()
    logger.info("continuity-runtime: startet")
    return True


def stop_continuity_runtime() -> None:
    global _thread
    _stop.set()
    if _thread is not None:
        _thread.join(timeout=5)
    _thread = None
    logger.info("continuity-runtime: stoppet")
