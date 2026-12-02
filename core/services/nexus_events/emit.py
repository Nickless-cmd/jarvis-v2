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

from core.runtime import state_store
from core.services.nexus_events import catalog, outbox, subscriptions

logger = logging.getLogger(__name__)

RATE_WINDOW_SECONDS = 60
RATE_LIMIT = 30
PING_WINDOW_SECONDS = 600
PING_LIMIT = 3


def event_id_for(dedupe_key: str) -> str:
    return "evt_" + (hashlib.sha256(dedupe_key.encode()).hexdigest()[:24] if dedupe_key else uuid.uuid4().hex[:24])


def _recent(principal_id: str, name: str, window: int, now: float) -> int:
    """How many events of this kind were enqueued for this principal inside the window (from the outbox)."""
    seen: set[str] = set()
    for row in state_store.load_json(outbox.STORE, {}).values():
        if row.get("principal_id") != principal_id or now - float(row.get("created_at", 0)) > window:
            continue
        try:
            if json.loads(row["body"]).get("name") == name:
                seen.add(str(row.get("event_id")))
        except (ValueError, KeyError, AttributeError):  # a row whose body is unreadable cannot be counted as this event
            continue
    return len(seen)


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
    """Queue an event for one principal. Returns what happened; never raises for a delivery-side problem."""
    ts = time.time() if now is None else now
    defn = catalog.definition(name)
    if defn is None:
        return {"status": "rejected", "reason": "unknown_event"}
    try:
        catalog.validate_payload(defn, data)
    except catalog.SchemaError as exc:  # the rejection IS the answer: the caller gets the reason, nothing is queued
        return {"status": "rejected", "reason": "invalid_payload", "detail": str(exc)}
    event_id = event_id_for(dedupe_key)
    limit, window = (PING_LIMIT, PING_WINDOW_SECONDS) if name == "nexus.priority.ping" else (RATE_LIMIT, RATE_WINDOW_SECONDS)
    already = any(r.get("event_id") == event_id for r in state_store.load_json(outbox.STORE, {}).values())
    if not already and _recent(principal_id, name, window, ts) >= limit:
        _publish("nexus.event_suppressed", {"event_name": name, "principal_id": principal_id, "reason": "rate_limit"})
        return {"status": "suppressed", "reason": "rate_limit", "event_id": event_id}
    body = json.dumps({"eventId": event_id, "name": name, "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ts)),
                       "data": data, "cursor": None}, ensure_ascii=False, separators=(",", ":"))
    moment = datetime.fromtimestamp(ts, tz=UTC)  # expiry is judged on the same clock the event is stamped with
    matched = [s for s in subscriptions.active_for(principal_id, name, now=moment) if subscriptions.matches(s, data)]
    queued = sum(1 for s in matched if outbox.enqueue(event_id=event_id, subscription_id=s["id"],
                                                      principal_id=principal_id, body=body, now=ts))
    traced = _publish("nexus.event_emitted", {"event_id": event_id, "event_name": name, "principal_id": principal_id,
                                              "correlation_id": str(data.get("correlation_id", "")),
                                              "subscriptions_matched": len(matched), "queued": queued})
    return {"status": "queued" if queued else ("no_subscription" if not matched else "duplicate"),
            "event_id": event_id, "matched": len(matched), "queued": queued, "traced": traced}
