"""A sequential series of event probes through ONE standing subscription, measured and reported without hiding failures.

PURPOSE (owner's acceptance, 3/12-2026): prove automatic response UNDER A STANDING MANDATE: a subscription the owner's Work
conversation holds, a probe Jarvis emits, and a correlated receipt the conversation sends back through ``nexus_inbox_post``
with no help in between. This is deliberately NOT "independent initiative from the Central": here the probe is produced by
an owner tool and the conversation acts under its standing instruction. Initiative from the Central is tested separately.

RULES THE RUNNER ENFORCES
* One probe at a time. The next is emitted only when the previous was ANSWERED or has reached its documented timeout.
* Nothing is reset, retried by hand, hidden or re-labelled: a timeout is reported as a timeout, a duplicate receipt as a duplicate.
* The subscription is never touched; at the end it is checked and the report says whether it survived.
* The runner never talks to the conversation. A ``go`` gate (a file) is how the owner says "Dot has confirmed the subscription".

WHAT IS RECORDED PER PROBE: event id, subscription id, emit time, accepted-webhook time and HTTP status, delivery attempts,
the receipt(s) (message id, received time, reply_to, the idempotency key the sender really used, thread), the number of
receipts, the inbox row's authority (owner, demands-action, importance) and whether its kind can start a run, and the latencies.
"""
from __future__ import annotations

import time
from typing import Any, Callable

DEFAULT_TIMEOUT_S = 300.0
DEFAULT_POLL_S = 5.0


def plan(count: int, *, prefix: str = "probe-serie", stamp: str | None = None) -> list[str]:
    """Unique correlation ids, fixed before anything is sent."""
    tag = stamp or time.strftime("%Y%m%d-%H%M%S")
    return [f"{prefix}-{tag}-{n}" for n in range(1, count + 1)]


def observe(correlation_id: str, *, outbox_rows: Callable[[], dict[str, Any]], messages: Callable[[], dict[str, Any]],
            inbox_lookup: Callable[[str], dict[str, Any] | None], can_dispatch: Callable[[str], bool]) -> dict[str, Any]:
    """Everything known about ONE correlation id right now, from the durable stores only."""
    import json

    rows = [r for r in outbox_rows().values() if _correlation(r, json) == correlation_id]
    replies = sorted((m for m in messages().values() if m.get("correlation_id") == correlation_id), key=lambda m: float(m["created_at"]))
    delivery = rows[0] if rows else None
    first = replies[0] if replies else None
    row = inbox_lookup(first["message_id"]) if first else None
    emitted, accepted = (float(delivery["created_at"]) if delivery else None), (
        float(delivery["finished_at"]) if delivery and delivery.get("state") == "delivered" and delivery.get("finished_at") else None)
    received = float(first["created_at"]) if first else None

    def lag(later: float | None, earlier: float | None) -> float | None:
        return None if later is None or earlier is None else round(later - earlier, 3)
    return {
        "correlation_id": correlation_id,
        "event_id": delivery["event_id"] if delivery else None, "subscription_id": delivery["subscription_id"] if delivery else None,
        "delivery": {"state": delivery["state"] if delivery else None, "attempts": delivery["attempts"] if delivery else 0,
                     "http_status": delivery.get("last_status") if delivery else None, "last_error": delivery.get("last_error", "") if delivery else ""},
        "emitted_at": emitted, "accepted_at": accepted, "received_at": received,
        "receipts": [{"message_id": m["message_id"], "received_at": float(m["created_at"]), "reply_to": m.get("reply_to", ""),
                      "idempotency_key": m.get("idempotency_key"), "thread_id": m.get("thread_id"), "message_type": m.get("message_type"),
                      "sender": m.get("sender_principal"), "processing_status": m.get("processing_status")} for m in replies],
        "receipt_count": len(replies),
        "inbox_row": ({"kildetype": row.get("kildetype"), "verificeret_ejer": row.get("verificeret_ejer"), "kraever_handling": bool(row.get("kraever_handling")),
                       "importance": row.get("importance"), "status": row.get("status"), "can_start_a_run": can_dispatch(str(row.get("kildetype", "")))}
                      if row else None),
        "latency_s": {"emitted_to_accepted": lag(accepted, emitted), "accepted_to_received": lag(received, accepted), "emitted_to_received": lag(received, emitted)},
    }


def _correlation(row: dict[str, Any], json_module: Any) -> str:
    try:
        return str(json_module.loads(row["body"]).get("data", {}).get("correlation_id", ""))
    except (ValueError, KeyError, AttributeError):  # a row whose body cannot be read has no correlation we can claim
        return ""


def run_series(*, correlation_ids: list[str], emit_probe: Callable[[str], dict[str, Any]], observe_probe: Callable[[str], dict[str, Any]],
               active_subscriptions: Callable[[], list[str]], go: Callable[[], bool], timeout_s: float = DEFAULT_TIMEOUT_S,
               poll_s: float = DEFAULT_POLL_S, wait_for_go_s: float = 3600.0, sleep: Callable[[float], None] = time.sleep,
               clock: Callable[[], float] = time.time, log: Callable[[str], None] = lambda line: None) -> dict[str, Any]:
    """Run the series. Never raises for a probe-side failure: every outcome is a row in the report."""
    report: dict[str, Any] = {"kind": "nexus-probe-series", "started_at": clock(), "timeout_s": timeout_s, "correlation_ids": list(correlation_ids),
                              "probes": [], "gate": {}}
    deadline = clock() + wait_for_go_s
    while True:
        subs, opened = active_subscriptions(), go()
        if subs and opened:
            break
        if clock() >= deadline:
            report["gate"] = {"result": "timeout", "active_subscriptions": subs, "go": opened}
            report["finished_at"] = clock()
            return report
        sleep(poll_s)
    report["gate"] = {"result": "open", "subscriptions_at_start": subs, "opened_at": clock()}
    log(f"gate open; subscriptions {subs}")
    for cid in correlation_ids:
        began = clock()
        emitted = _safe(emit_probe, cid)
        log(f"emitted {cid}: {emitted}")
        outcome, view = "timeout", {}
        while True:
            view = observe_probe(cid)
            if view["receipt_count"] >= 1:
                outcome = "answered"
                break
            if view["delivery"]["state"] == "dead":
                outcome = "delivery_failed"
                break
            if clock() - began >= timeout_s:
                break
            sleep(poll_s)
        if outcome == "answered":                       # give a duplicate receipt a moment to show, instead of declaring "exactly one" too early
            sleep(poll_s)
            view = observe_probe(cid)
        report["probes"].append({**view, "emit_result": emitted, "outcome": outcome, "began_at": began, "resolved_at": clock(),
                                 "duplicate_receipts": view["receipt_count"] > 1})
        log(f"{cid}: {outcome}")
    final = active_subscriptions()
    report["subscriptions_at_end"], report["subscription_survived"] = final, bool(set(final) & set(subs))
    report["sequential"] = all(report["probes"][i]["resolved_at"] <= report["probes"][i + 1]["began_at"] for i in range(len(report["probes"]) - 1))
    report["answered"] = sum(1 for p in report["probes"] if p["outcome"] == "answered")
    report["finished_at"] = clock()
    return report


def _safe(fn: Callable[[str], dict[str, Any]], cid: str) -> dict[str, Any]:
    try:
        return fn(cid)
    except Exception as exc:  # the report must show a failed emission as one, never abort the series or pretend it was sent
        return {"status": "emit_failed", "error": f"{type(exc).__name__}: {exc}"[:300]}
