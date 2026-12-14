"""The durable Nexus event outbox: at-least-once webhook delivery with retry, de-duplication and leases.

ATOMIC CONTRACT (the reason this file is shaped as it is)
Every state change happens inside ONE cross-process critical section (``state_store.med_laas`` over this
store). In particular, ``enqueue_event`` performs the de-duplication check, the rate-limit check and the insert
under the SAME lock. Measured 3/12-2026 against the earlier shape (check first, enqueue later): 8 processes
emitting 80 events against a limit of 30 queued 37, and 4 concurrent dispatchers made 148 deliveries of 37
events. Both were reproduced before this was changed.

DELIVERY CLAIMS
A dispatcher does not read a due row and then act on it. ``claim_due`` takes rows under the lock and stamps each
with ``lease_until`` and ``claimed_by``; a row with a live lease is invisible to every other dispatcher. The
lease is the crash recovery: a dispatcher that dies mid-delivery leaves a row whose lease simply expires, and the
next claim redelivers it with the SAME ``eventId`` and the SAME body (a fresh timestamp and signature). A
finisher whose lease was taken over is ignored, so a slow dispatcher can never overwrite the outcome of the one
that recovered its row. The attempt is counted at CLAIM time, so a delivery that keeps crashing the dispatcher
reaches ``dead`` instead of looping for ever.

WHAT THIS DOES AND DOES NOT PROMISE
At-least-once, never exactly-once: a crash between the subscriber accepting a delivery and us recording it
causes a redelivery with the same ``eventId``, which is what the receiver de-duplicates on. Concurrent
dispatchers do not deliver the same row twice while a lease is live.

RESPONSES (specification): 2xx delivered; 410 and 413 permanent (410 also removes the subscription); everything
else, redirects and network errors included, is retried with exponential backoff and bounded attempts, then
``dead`` and kept for inspection. Before EVERY attempt the principal's mandate and the callback address are
re-validated.
"""
from __future__ import annotations

import logging
import os
import time
import uuid
from typing import Any, Callable

from core.runtime import state_store
from core.services.nexus_events import callback_guard, signing, subscriptions

logger = logging.getLogger(__name__)

STORE = "nexus_event_outbox"
#: Seconds to wait after attempt N (1-based) fails. Six attempts, then ``dead``.
BACKOFF_SECONDS = (10, 30, 120, 600, 3600, 21600)
MAX_ATTEMPTS = len(BACKOFF_SECONDS)
#: A claim lasts longer than the longest possible delivery (10 s timeout) with generous margin.
LEASE_SECONDS = 120
RETAIN_FINISHED_SECONDS = 3 * 24 * 3600
MAX_BODY_BYTES = 256 * 1024 - 1024  # the specification's 256 KiB, with room for headers


def _load() -> dict[str, dict[str, Any]]:
    data = state_store.load_json_private(STORE, {})
    return data if isinstance(data, dict) else {}


def _save(data: dict[str, dict[str, Any]]) -> None:
    state_store.save_json_private(STORE, data)  # bodies are event data for one principal: private, and fail closed


def record_key(event_id: str, sub_id: str) -> str:
    return f"{event_id}:{sub_id}"


def new_owner() -> str:
    """A claim identity unique to this dispatcher call: process and a random part."""
    return f"{os.getpid()}:{uuid.uuid4().hex[:8]}"


# ----------------------------------------------------------------------------------------------- enqueue
def enqueue_event(*, event_id: str, event_name: str, principal_id: str, subscription_ids: list[str], body: str,
                  rate_limit: int, rate_window: int, now: float | None = None) -> dict[str, Any]:
    """De-duplicate, rate-limit and insert one event for every matching subscription, ATOMICALLY.

    Returns ``{"status": queued | duplicate | suppressed | too_large | no_subscription, "queued": n}``.
    """
    if len(body.encode()) > MAX_BODY_BYTES:
        return {"status": "too_large", "queued": 0}
    ts = time.time() if now is None else now
    with state_store.med_laas(STORE):
        data = _load()
        if any(r.get("event_id") == event_id for r in data.values()):
            return {"status": "duplicate", "queued": 0}
        if not subscription_ids:
            return {"status": "no_subscription", "queued": 0}
        recent = {r["event_id"] for r in data.values()
                  if r.get("principal_id") == principal_id and r.get("event_name") == event_name
                  and ts - float(r.get("created_at", 0)) <= rate_window}
        if len(recent) >= rate_limit:
            return {"status": "suppressed", "queued": 0}
        data = {k: v for k, v in data.items()
                if not (v.get("state") in ("delivered", "dead") and ts - float(v.get("finished_at", ts)) > RETAIN_FINISHED_SECONDS)}
        for sub_id in subscription_ids:
            key = record_key(event_id, sub_id)
            data[key] = {"key": key, "event_id": event_id, "event_name": event_name, "subscription_id": sub_id,
                         "principal_id": principal_id, "body": body, "state": "pending", "attempts": 0,
                         "next_attempt_at": ts, "created_at": ts, "lease_until": 0.0, "claimed_by": "",
                         "last_status": None, "last_error": ""}
        _save(data)
    return {"status": "queued", "queued": len(subscription_ids)}


# ------------------------------------------------------------------------------------------------ claims
def claim_due(*, owner: str, now: float | None = None, limit: int = 20, lease_seconds: int = LEASE_SECONDS) -> list[dict[str, Any]]:
    """Take up to ``limit`` due rows under a lease. A row another dispatcher holds a live lease on is skipped."""
    ts = time.time() if now is None else now
    claimed: list[dict[str, Any]] = []
    with state_store.med_laas(STORE):
        data = _load()
        rows = sorted((r for r in data.values() if r.get("state") == "pending"
                       and float(r.get("next_attempt_at", 0)) <= ts and float(r.get("lease_until", 0)) <= ts),
                      key=lambda r: float(r.get("next_attempt_at", 0)))
        for row in rows[:limit]:
            if int(row["attempts"]) >= MAX_ATTEMPTS:  # kept crashing its dispatchers: stop, do not loop for ever
                row.update(state="dead", finished_at=ts, lease_until=0.0, claimed_by="", last_error="attempts_exhausted")
                continue
            row.update(attempts=int(row["attempts"]) + 1, lease_until=ts + lease_seconds, claimed_by=owner)
            claimed.append(dict(row))
        if rows:
            _save(data)
    return claimed


def _finish(row: dict[str, Any], owner: str, **fields: Any) -> bool:
    """Record an outcome, but only if this dispatcher still holds the row. Returns whether it was applied."""
    with state_store.med_laas(STORE):
        data = _load()
        current = data.get(row["key"])
        if current is None or current.get("claimed_by") != owner:
            logger.warning("nexus outbox: %s was taken over; this dispatcher's outcome is discarded", row["key"])
            return False
        current.update(fields)
        current.update(lease_until=0.0, claimed_by="")
        _append_log(current, fields)
        _save(data)
    return True


MAX_LOG = 40


def _append_log(row: dict[str, Any], fields: dict[str, Any], *, at: float | None = None, note: str = "") -> None:
    """One entry per recorded outcome, so every attempt, delay, error and redelivery stays visible in the row itself."""
    entry = {"at": at if at is not None else fields.get("finished_at") or fields.get("next_attempt_at") or time.time(), "state": row.get("state"),
             "attempt": row.get("attempts"), "http_status": fields.get("last_status"), "error": fields.get("last_error", ""),
             "redelivery": row.get("redeliveries", 0)}
    if note:
        entry["note"] = note
    row["log"] = (list(row.get("log", [])) + [entry])[-MAX_LOG:]


def request_redelivery(event_id: str, *, now: float | None = None) -> dict[str, Any]:
    """Deliver an ALREADY ACCEPTED event again: same ``event_id``, same body, a fresh timestamp and signature.

    The row's history is kept (a ``redelivery_requested`` entry, the earlier attempts stay in ``log``), ``redeliveries`` counts
    it, and nothing about the original delivery is rewritten. Only a ``delivered`` row can be redelivered; the subscription
    must still be live when the dispatcher picks it up (the normal checks apply to a redelivery as to any delivery).
    """
    ts = time.time() if now is None else now
    with state_store.med_laas(STORE):
        data = _load()
        rows = [r for r in data.values() if r.get("event_id") == event_id]
        if not rows:
            return {"status": "unknown_event", "event_id": event_id}
        moved = 0
        for row in rows:
            if row.get("state") != "delivered":
                continue
            row.update(state="pending", next_attempt_at=ts, attempts=0, lease_until=0.0, claimed_by="", redeliveries=int(row.get("redeliveries", 0)) + 1,
                       last_status=None, last_error="")
            _append_log(row, {}, at=ts, note="redelivery_requested")
            moved += 1
        if moved:
            _save(data)
    return {"status": "queued" if moved else "not_delivered", "event_id": event_id, "rows": moved}


def rows_for_event(event_id: str) -> list[dict[str, Any]]:
    """Every row of one event with its full attempt log. Never the body's secrets: the outbox holds payloads, not signing keys."""
    return [dict(r) for r in _load().values() if r.get("event_id") == event_id]


def _outcome(applied: bool, verdict: str) -> str:
    """An outcome this dispatcher no longer owns is ``superseded`` and must never be counted as ``verdict``.

    Measured 3/12-2026: ``deliver_claimed`` returned ``delivered`` even when ``_finish`` had discarded the result
    because another dispatcher had taken the row over, so a tally built from the return values counted a result the
    store never accepted.
    """
    return verdict if applied else "superseded"


def _fail(row: dict[str, Any], owner: str, ts: float, status: int | None, error: str) -> str:
    attempts = int(row["attempts"])  # already counted at claim time
    if attempts >= MAX_ATTEMPTS:
        return _outcome(_finish(row, owner, state="dead", finished_at=ts, last_status=status, last_error=error), "dead")
    return _outcome(_finish(row, owner, next_attempt_at=ts + BACKOFF_SECONDS[attempts - 1], last_status=status,
                            last_error=error), "retry")


def deliver_claimed(row: dict[str, Any], owner: str, *, post: Callable[..., tuple[int, bytes]] = callback_guard.post_pinned,
                    resolver: Callable[..., Any] | None = None, now: float | None = None) -> str:
    """Attempt one delivery of a row this dispatcher has claimed.

    Returns delivered | retry | dead | dropped | superseded. ``superseded`` means the outcome was NOT recorded because the
    lease had been taken over: it is not authoritative and must not be counted as any of the others.
    """
    ts = time.time() if now is None else now
    sub = subscriptions.get(row["subscription_id"])
    if sub is None or sub.get("status") != "active":
        return _outcome(_finish(row, owner, state="dead", finished_at=ts, last_error="subscription_gone"), "dropped")
    from core.services import nexus_collaboration as nx  # imported late: nexus_collaboration is large and imports the house

    if nx.resolve_external(row["principal_id"]) is None:
        # Revoked or unknown principal: stop and revoke the subscription instead of delivering on stale authority.
        subscriptions.remove(row["subscription_id"])
        return _outcome(_finish(row, owner, state="dead", finished_at=ts, last_error="principal_revoked"), "dropped")
    if str(sub.get("refresh_before", "")) <= time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ts)):
        return _outcome(_finish(row, owner, state="dead", finished_at=ts, last_error="subscription_expired"), "dropped")
    try:
        target = callback_guard.validate_callback(sub["url"], **({"resolver": resolver} if resolver else {}))
    except callback_guard.CallbackRefused as exc:  # recorded on the record and retried, so a changed DNS answer is not lost
        return _fail(row, owner, ts, None, f"callback_refused:{exc.reason}")
    body = row["body"].encode()
    headers = signing.headers_for(sub["secret"], row["event_id"], body, subscription_id=sub["id"], now=ts)
    try:
        status, _ = post(target, headers, body)
    except OSError as exc:  # timeouts, refused connections and TLS failures are all retryable
        return _fail(row, owner, ts, None, f"network:{type(exc).__name__}")
    if 200 <= status < 300:
        return _outcome(_finish(row, owner, state="delivered", finished_at=ts, last_status=status), "delivered")
    if status == 410:
        subscriptions.remove(sub["id"])
        return _outcome(_finish(row, owner, state="dead", finished_at=ts, last_status=status,
                                last_error="subscriber_gone"), "dead")
    if status == 413:
        return _outcome(_finish(row, owner, state="dead", finished_at=ts, last_status=status,
                                last_error="payload_too_large"), "dead")
    return _fail(row, owner, ts, status, f"http_{status}")


def dispatch_due(*, post: Callable[..., tuple[int, bytes]] = callback_guard.post_pinned,
                 resolver: Callable[..., Any] | None = None, now: float | None = None, limit: int = 20,
                 owner: str | None = None, clock: Callable[[], float] | None = None) -> dict[str, int]:
    """Attempt up to ``limit`` due deliveries, claiming ONE row at a time, just before it is delivered.

    Measured 3/12-2026: claiming 20 rows under one 120 s lease and delivering them one after another let a second
    dispatcher take 8 of them once slow callbacks (10 s each) had used the lease up, before the first dispatcher reached
    them. A row is now claimed only when this dispatcher is about to deliver it, so its lease starts at the moment the
    delivery does and a slow callback can only ever delay rows nobody has claimed yet. Safe with any number of
    dispatchers at once.
    """
    who = owner or new_owner()
    tally: dict[str, int] = {"delivered": 0, "retry": 0, "dead": 0, "dropped": 0, "superseded": 0}
    for _ in range(limit):
        ts = clock() if clock else (time.time() if now is None else now)
        claimed = claim_due(owner=who, now=ts, limit=1)
        if not claimed:
            break
        tally[deliver_claimed(claimed[0], who, post=post, resolver=resolver, now=ts)] += 1
    return tally


def snapshot() -> dict[str, Any]:
    """Counts for observability (Central / Central-CLI). Never includes bodies or secrets."""
    rows = list(_load().values())
    by_state: dict[str, int] = {}
    for r in rows:
        by_state[r.get("state", "?")] = by_state.get(r.get("state", "?"), 0) + 1
    oldest = min((float(r["created_at"]) for r in rows if r.get("state") == "pending"), default=None)
    leased = sum(1 for r in rows if r.get("state") == "pending" and float(r.get("lease_until", 0)) > time.time())
    by_principal: dict[str, dict[str, int]] = {}
    for r in rows:
        per = by_principal.setdefault(str(r.get("principal_id", "")), {})
        per[r.get("state", "?")] = per.get(r.get("state", "?"), 0) + 1
    dead = [{"event_id": r["event_id"], "subscription_id": r["subscription_id"], "attempts": r["attempts"], "last_status": r.get("last_status"),
             "last_error": r.get("last_error", "")} for r in rows if r.get("state") == "dead"][-20:]
    from core.services.nexus_events import control

    return {"total": len(rows), "by_state": by_state, "oldest_pending_at": oldest, "leased": leased, "by_principal": by_principal,
            "dead_letters": dead, "delivery_paused": control.is_paused()}
