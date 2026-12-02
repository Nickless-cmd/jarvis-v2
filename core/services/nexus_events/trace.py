"""Follow one correlation id across the chain, and say honestly which stages we can and cannot observe.

The chain the owner asked to be told apart (3/12-2026): produced -> queued -> delivered -> accepted -> woken -> processed ->
answered. An HTTP 200 from the callback is NOT proof that a conversation woke, so it is reported as exactly what it is.

    produced   an event with this ``correlation_id`` exists in the outbox                       observed
    queued     it is waiting for (or has been through) delivery                                 observed
    delivered  the callback endpoint answered 2xx to the signed webhook (the subscriber ACCEPTED it)   observed
    woken      a conversation actually resumed because of it                                    NOT observable from our side
    answered   a Nexus message with the SAME correlation id arrived from the principal         observed (the only proof of a wake)

``woken`` is ``None`` (unknown) on purpose, never inferred from ``delivered``: the only evidence that a Work conversation woke
and acted is the correlated reply arriving through Nexus. Latencies are computed from timestamps we recorded ourselves.
"""
from __future__ import annotations

import json
from typing import Any

from core.services.nexus_events import outbox


def _correlation(row: dict[str, Any]) -> str:
    try:
        return str(json.loads(row["body"]).get("data", {}).get("correlation_id", ""))
    except (ValueError, KeyError, AttributeError):  # a row whose body cannot be read has no correlation we can claim
        return ""


def trace(correlation_id: str) -> dict[str, Any]:
    from core.services import nexus_inbox

    cid = str(correlation_id or "").strip()
    rows = [r for r in outbox._load().values() if cid and _correlation(r) == cid]
    replies = [m for m in nexus_inbox._load().values() if cid and m.get("correlation_id") == cid]
    delivered = [r for r in rows if r.get("state") == "delivered"]
    produced_at = min((float(r["created_at"]) for r in rows), default=None)
    delivered_at = min((float(r["finished_at"]) for r in delivered if r.get("finished_at")), default=None)
    answered_at = min((float(m["created_at"]) for m in replies), default=None)

    def lag(later: float | None, earlier: float | None) -> float | None:
        return None if later is None or earlier is None else round(later - earlier, 3)
    return {
        "correlation_id": cid,
        "stages": {
            "produced": {"reached": bool(rows), "at": produced_at},
            "queued": {"reached": bool(rows), "states": sorted({r.get("state", "?") for r in rows})},
            "delivered": {"reached": bool(delivered), "at": delivered_at, "http_status": next((r.get("last_status") for r in delivered), None),
                          "meaning": "the callback endpoint accepted the signed webhook (2xx); this is NOT proof that a conversation woke"},
            "woken": {"reached": None, "meaning": "not observable from our side; the correlated reply is the only evidence"},
            "answered": {"reached": bool(replies), "at": answered_at, "message_ids": [m["message_id"] for m in replies],
                         "senders": sorted({m.get("sender_principal", "") for m in replies})},
        },
        "latency_s": {"produced_to_delivered": lag(delivered_at, produced_at), "delivered_to_answered": lag(answered_at, delivered_at),
                      "produced_to_answered": lag(answered_at, produced_at)},
        "deliveries": [{"event_id": r["event_id"], "subscription_id": r["subscription_id"], "state": r["state"], "attempts": r["attempts"],
                        "last_status": r.get("last_status"), "last_error": r.get("last_error", "")} for r in rows],
    }
