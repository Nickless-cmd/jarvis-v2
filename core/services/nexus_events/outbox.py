"""The durable Nexus event outbox: at-least-once webhook delivery with retry and de-duplication.

One record per (event, subscription), keyed ``<eventId>:<subscriptionId>``. The key is the de-duplication:
enqueueing the same event for the same subscription twice is a no-op, and the ``eventId`` is unchanged across
every retry (it is the ``webhook-id`` the receiver de-duplicates on). The BODY is serialised once at enqueue
time, so every attempt signs identical bytes with a fresh timestamp.

Response handling follows the specification: 2xx delivered; 410 and 413 are permanent (no retry, and 410
also removes the subscription); everything else, including redirects and network errors, is retried with
exponential backoff and a bounded number of attempts before the record is marked ``dead`` and kept for
inspection. Before EVERY attempt the principal's mandate and the callback address are re-validated, so a
revoked principal or a callback that now resolves to an internal address stops delivery rather than being
trusted from subscription time.
"""
from __future__ import annotations

import logging
import os
import time
from typing import Any, Callable

from core.runtime import state_store
from core.services.nexus_events import callback_guard, signing, subscriptions

logger = logging.getLogger(__name__)

STORE = "nexus_event_outbox"
#: Seconds to wait after attempt N (1-based) fails. Six attempts, then ``dead``.
BACKOFF_SECONDS = (10, 30, 120, 600, 3600, 21600)
MAX_ATTEMPTS = len(BACKOFF_SECONDS)
RETAIN_FINISHED_SECONDS = 3 * 24 * 3600
MAX_BODY_BYTES = 256 * 1024 - 1024  # the specification's 256 KiB, with room for headers


def _load() -> dict[str, dict[str, Any]]:
    data = state_store.load_json(STORE, {})
    return data if isinstance(data, dict) else {}


def _save(data: dict[str, dict[str, Any]]) -> None:
    state_store.save_json_strict(STORE, data)
    try:
        os.chmod(state_store._path(STORE), 0o600)
    except OSError:  # hardening only; the durable write has already succeeded
        logger.warning("nexus events: could not restrict the outbox to its owner")


def record_key(event_id: str, sub_id: str) -> str:
    return f"{event_id}:{sub_id}"


def enqueue(*, event_id: str, subscription_id: str, principal_id: str, body: str, now: float | None = None) -> bool:
    """Add a delivery. Returns False when it was already there (de-duplicated) or too large."""
    if len(body.encode()) > MAX_BODY_BYTES:
        return False
    ts = time.time() if now is None else now
    key = record_key(event_id, subscription_id)
    with state_store.med_laas(STORE):
        data = _load()
        if key in data:
            return False
        data = {k: v for k, v in data.items()
                if not (v.get("state") in ("delivered", "dead") and ts - float(v.get("finished_at", ts)) > RETAIN_FINISHED_SECONDS)}
        data[key] = {"key": key, "event_id": event_id, "subscription_id": subscription_id, "principal_id": principal_id,
                     "body": body, "state": "pending", "attempts": 0, "next_attempt_at": ts, "created_at": ts,
                     "last_status": None, "last_error": ""}
        _save(data)
    return True


def due(now: float | None = None, limit: int = 20) -> list[dict[str, Any]]:
    ts = time.time() if now is None else now
    rows = [r for r in _load().values() if r.get("state") == "pending" and float(r.get("next_attempt_at", 0)) <= ts]
    return sorted(rows, key=lambda r: float(r.get("next_attempt_at", 0)))[:limit]


def _finish(key: str, **fields: Any) -> None:
    with state_store.med_laas(STORE):
        data = _load()
        if key in data:
            data[key].update(fields)
            _save(data)


def _record_failure(row: dict[str, Any], ts: float, status: int | None, error: str) -> str:
    attempts = int(row["attempts"]) + 1
    if attempts >= MAX_ATTEMPTS:
        _finish(row["key"], attempts=attempts, state="dead", finished_at=ts, last_status=status, last_error=error)
        return "dead"
    _finish(row["key"], attempts=attempts, next_attempt_at=ts + BACKOFF_SECONDS[attempts - 1],
            last_status=status, last_error=error)
    return "retry"


def deliver_one(row: dict[str, Any], *, post: Callable[..., tuple[int, bytes]] = callback_guard.post_pinned,
                resolver: Callable[..., Any] | None = None, now: float | None = None) -> str:
    """Attempt one delivery. Returns delivered | retry | dead | dropped."""
    ts = time.time() if now is None else now
    sub = subscriptions.get(row["subscription_id"])
    if sub is None or sub.get("status") != "active":
        _finish(row["key"], state="dead", finished_at=ts, last_error="subscription_gone")
        return "dropped"
    from core.services import nexus_collaboration as nx  # imported late: nexus_collaboration is large and imports the house

    if nx.resolve_external(row["principal_id"]) is None:
        # Revoked or unknown principal: stop and revoke the subscription instead of delivering on stale authority.
        subscriptions.remove(row["subscription_id"])
        _finish(row["key"], state="dead", finished_at=ts, last_error="principal_revoked")
        return "dropped"
    if str(sub.get("refresh_before", "")) <= time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ts)):
        _finish(row["key"], state="dead", finished_at=ts, last_error="subscription_expired")
        return "dropped"
    try:
        target = callback_guard.validate_callback(sub["url"], **({"resolver": resolver} if resolver else {}))
    except callback_guard.CallbackRefused as exc:  # recorded on the record and retried, so a changed DNS answer is not lost
        return _record_failure(row, ts, None, f"callback_refused:{exc.reason}")
    body = row["body"].encode()
    headers = signing.headers_for(sub["secret"], row["event_id"], body, subscription_id=sub["id"], now=ts)
    try:
        status, _ = post(target, headers, body)
    except OSError as exc:  # timeouts, refused connections and TLS failures are all retryable
        return _record_failure(row, ts, None, f"network:{type(exc).__name__}")
    if 200 <= status < 300:
        _finish(row["key"], state="delivered", finished_at=ts, attempts=int(row["attempts"]) + 1, last_status=status)
        return "delivered"
    if status == 410:
        subscriptions.remove(sub["id"])
        _finish(row["key"], state="dead", finished_at=ts, attempts=int(row["attempts"]) + 1, last_status=status,
                last_error="subscriber_gone")
        return "dead"
    if status == 413:
        _finish(row["key"], state="dead", finished_at=ts, attempts=int(row["attempts"]) + 1, last_status=status,
                last_error="payload_too_large")
        return "dead"
    return _record_failure(row, ts, status, f"http_{status}")


def dispatch_due(*, post: Callable[..., tuple[int, bytes]] = callback_guard.post_pinned,
                 resolver: Callable[..., Any] | None = None, now: float | None = None, limit: int = 20) -> dict[str, int]:
    """Attempt every due delivery once. Safe to call from any process; each record is attempted under its own state."""
    tally: dict[str, int] = {"delivered": 0, "retry": 0, "dead": 0, "dropped": 0}
    for row in due(now, limit):
        tally[deliver_one(row, post=post, resolver=resolver, now=now)] += 1
    return tally


def snapshot() -> dict[str, Any]:
    """Counts for observability (Central / Central-CLI). Never includes bodies or secrets."""
    rows = list(_load().values())
    by_state: dict[str, int] = {}
    for r in rows:
        by_state[r.get("state", "?")] = by_state.get(r.get("state", "?"), 0) + 1
    oldest = min((float(r["created_at"]) for r in rows if r.get("state") == "pending"), default=None)
    return {"total": len(rows), "by_state": by_state, "oldest_pending_at": oldest}
