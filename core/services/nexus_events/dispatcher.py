"""The Nexus events dispatcher thread: turns queued events into signed webhook deliveries.

Runs in the RUNTIME process only (started inside the ``runtime_services_enabled`` block of the app lifespan, like
the approval outbox dispatcher). Running it elsewhere as well is SAFE rather than forbidden: every delivery is
claimed under a lease (see ``outbox``), so two dispatchers cannot deliver the same row at once. The single start
is for tidiness and for a predictable poll load, not for correctness.

The poll is cheap by construction: a lock-free look at the file decides whether anything is due before the
locked claim is attempted, so an empty outbox costs one small read per interval and never contends for the lock.
"""
from __future__ import annotations

import logging
import threading
import time

from core.services.nexus_events import outbox

logger = logging.getLogger(__name__)

POLL_SECONDS = 5.0
_lock = threading.Lock()
_started = False


def _anything_due(now: float) -> bool:
    """A lock-free, possibly stale look. A false positive costs one locked claim; a false negative waits one poll."""
    return any(r.get("state") == "pending" and float(r.get("next_attempt_at", 0)) <= now
               and float(r.get("lease_until", 0)) <= now for r in outbox._load().values())


def tick(now: float | None = None) -> dict[str, int]:
    ts = time.time() if now is None else now
    from core.services.nexus_events import control, subscriptions

    subscriptions.record_expiries()                      # the lifecycle journal notes an expiry once, whether or not anything is due
    if control.is_paused():                              # the owner's pause: events stay queued in the durable outbox, nothing is sent
        return {"delivered": 0, "retry": 0, "dead": 0, "dropped": 0, "superseded": 0}
    if not _anything_due(ts):
        return {"delivered": 0, "retry": 0, "dead": 0, "dropped": 0, "superseded": 0}
    return outbox.dispatch_due(now=ts)


def _worker() -> None:
    while True:
        try:
            result = tick()
            if any(result.values()):
                logger.info("nexus events dispatched: %s", result)
        except Exception as exc:  # the loop must survive anything; the failure is logged with its type each time
            logger.warning("nexus events dispatch failed: %s: %s", type(exc).__name__, exc)
        threading.Event().wait(POLL_SECONDS)


def start_dispatcher() -> bool:
    """Start the thread once per process. Returns False when it was already running."""
    global _started
    with _lock:
        if _started:
            return False
        _started = True
        threading.Thread(target=_worker, name="nexus-events-dispatcher", daemon=True).start()
    return True
