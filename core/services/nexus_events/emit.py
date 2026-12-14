"""Emit a Nexus event: validate it, find the live subscriptions, enqueue deliveries, leave a lineage trace.

``emit`` is the one entry point Jarvis-side code uses to say "wake this principal about X". It does NOT
deliver synchronously: it writes to the durable outbox and returns, so a slow or failing subscriber never
blocks Jarvis. Delivery is ``outbox.dispatch_due`` (called by the dispatcher thread).

Two guards against runaway loops (specification section 18, "no uncontrolled feedback loops"):

* a per-(principal, event) rate limit, derived from the outbox itself so it survives a restart and needs no
  extra state; ``nexus.priority.ping`` has a much tighter limit than the rest;
* an idempotency key: the same ``dedupe_key`` yields the same ``eventId`` and therefore never a second delivery.

The payload must pass the catalogue schema. It carries references and short facts, never instructions.
"""
from __future__ import annotations

import hashlib
import json
import logging
import time
import uuid
from datetime import UTC, datetime
from typing import Any

from core.services.nexus_events import catalog, outbox, subscriptions

logger = logging.getLogger(__name__)

RATE_WINDOW_SECONDS = 60
RATE_LIMIT = 30
PING_WINDOW_SECONDS = 600
PING_LIMIT = 3


def event_id_for(dedupe_key: str, principal_id: str = "") -> str:
    """The event id is PER RECIPIENT: the same logical event addressed to two principals is two events.

    Measured 3/12-2026: the id came from the idempotency key alone, so the second principal receiving one logical event
    was answered ``duplicate`` and never got it. The key is now scoped by the recipient, so a retry for the SAME recipient
    is still the same event while another recipient is unaffected. (``webhook-id`` only has to be unique per receiver.)
    """
    if not dedupe_key:
        return "evt_" + uuid.uuid4().hex[:24]
    return "evt_" + hashlib.sha256(f"{principal_id}\x1f{dedupe_key}".encode()).hexdigest()[:24]


def _publish(kind: str, payload: dict[str, Any]) -> bool:
    try:
        from core.eventbus.bus import event_bus

        event_bus.publish(kind, payload)
        return True
    except Exception:  # the trace must never fail an emission, but a missing trace is logged, not hidden
        logger.warning("nexus events: could not publish %s", kind, exc_info=True)
        return False


def emit(name: str, principal_id: str, data: dict[str, Any], *, dedupe_key: str = "",
         now: float | None = None) -> dict[str, Any]:
    """Queue an event for one principal. Returns what happened; never raises for a delivery-side problem.

    De-duplication, the rate limit and the insert happen in ONE critical section inside the outbox
    (``enqueue_event``), so concurrent emitters in different processes cannot both pass the same limit.
    """
    ts = time.time() if now is None else now
    defn = catalog.definition(name)
    if defn is None:
        return {"status": "rejected", "reason": "unknown_event"}
    try:
        catalog.validate_payload(defn, data)
    except catalog.SchemaError as exc:  # the rejection IS the answer: the caller gets the reason, nothing is queued
        return {"status": "rejected", "reason": "invalid_payload", "detail": str(exc)}
    event_id = event_id_for(dedupe_key, principal_id)
    limit, window = (PING_LIMIT, PING_WINDOW_SECONDS) if name == "nexus.priority.ping" else (RATE_LIMIT, RATE_WINDOW_SECONDS)
    body = json.dumps({"eventId": event_id, "name": name, "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ts)),
                       "data": data, "cursor": None}, ensure_ascii=False, separators=(",", ":"))
    moment = datetime.fromtimestamp(ts, tz=UTC)  # expiry is judged on the same clock the event is stamped with
    matched = [s for s in subscriptions.active_for(principal_id, name, now=moment) if subscriptions.matches(s, data)]
    result = outbox.enqueue_event(event_id=event_id, event_name=name, principal_id=principal_id,
                                  subscription_ids=[s["id"] for s in matched], body=body,
                                  rate_limit=limit, rate_window=window, now=ts)
    if result["status"] == "suppressed":
        _publish("nexus.event_suppressed", {"event_name": name, "principal_id": principal_id, "reason": "rate_limit"})
        return {"status": "suppressed", "reason": "rate_limit", "event_id": event_id}
    traced = _publish("nexus.event_emitted", {"event_id": event_id, "event_name": name, "principal_id": principal_id,
                                              "correlation_id": str(data.get("correlation_id", "")),
                                              "subscriptions_matched": len(matched), "queued": result["queued"]})
    return {"status": result["status"], "event_id": event_id, "matched": len(matched), "queued": result["queued"],
            "traced": traced}
