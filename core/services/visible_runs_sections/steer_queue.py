"""Atomic delivery of mid-run steers in the existing per-run control row.

Unconsumed and consumed entries share the lifetime of that row. No separate
receipt table and no second copy of the user's message.
"""
from __future__ import annotations

import json
from datetime import UTC, datetime

from core.runtime import db_core


class SteerConflict(ValueError):
    """The same logical intervention already has a different payload."""


def _read(conn, key: str) -> dict:
    row = conn.execute("SELECT value_json FROM runtime_state_kv WHERE key = ?", (key,)).fetchone()
    if not row:
        return {}
    state = json.loads(row["value_json"])
    if not isinstance(state, dict):
        raise ValueError("Invalid visible run control")
    return state


def session_for(key: str) -> str:
    """Read the actual binding across processes. append rechecks it under lock."""
    with db_core.connect() as conn:
        session = _read(conn, key).get("session_id")
    return session if isinstance(session, str) else ""


def _write(conn, key: str, state: dict) -> None:
    conn.execute(
        """INSERT INTO runtime_state_kv(key, value_json, updated_at) VALUES (?, ?, ?)
           ON CONFLICT(key) DO UPDATE SET value_json=excluded.value_json,
           updated_at=excluded.updated_at""",
        (key, json.dumps(state, ensure_ascii=False), datetime.now(UTC).isoformat()),
    )


def store_control(key: str, payload: dict) -> None:
    """A heartbeat or lifecycle update may have read before append or drain."""
    state = dict(payload)
    with db_core.connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        if state:
            old = _read(conn, key)
            # Registration stamps started_at in UTC. A stale heartbeat or
            # capability snapshot must neither reopen a terminal run nor
            # overwrite a newer registration for the same run_id.
            previous = str(old.get("started_at") or "")
            started = str(state.get("started_at") or "")
            if started < previous:
                return
            if started == previous:
                if old.get("active") is False:
                    state["active"] = False
                if old.get("steers_closed"):
                    state["steers_closed"] = True
                if old.get("cancelled"):
                    state["cancelled"] = True
            # A recovered turn may reuse its queue only in the same session.
            # Do not import stale messages from the caller's snapshot either.
            if old and state.get("session_id") != old.get("session_id"):
                state.pop("steers", None)
            elif "steers" in old:
                state["steers"] = old["steers"]
        _write(conn, key, state)
    db_core._rs_cache_put(key, state)


def append(key: str, content: str, *, owner: str = "", attempt: str = "",
           session: str | None = None) -> bool:
    if attempt and not owner:
        raise ValueError("Missing steer principal")
    content = content.strip()
    with db_core.connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        state = _read(conn, key)
        if not state or (session is not None and str(state.get("session_id") or "") != session):
            return False
        queue = state.setdefault("steers", [])
        if not isinstance(queue, list):
            raise ValueError("Invalid steer queue")
        if attempt:
            for item in queue:
                if (isinstance(item, dict) and item.get("idempotency_key") == attempt
                        and item.get("steer_owner") == owner):
                    if item.get("content") != content:
                        raise SteerConflict()
                    # A lost receipt can arrive after consumption or run end.
                    return True
        if state.get("active") is False or state.get("cancelled") or state.get("steers_closed"):
            return False
        now = datetime.now(UTC).isoformat()
        entry = {"content": content, "at": now, "consumed": False}
        if attempt:
            entry.update(idempotency_key=attempt, steer_owner=owner)
        queue.append(entry)
        state["updated_at"] = now
        _write(conn, key, state)
    db_core._rs_cache_put(key, state)
    return True


def _fresh(state: dict) -> list[dict]:
    return [s for s in state.get("steers") or [] if isinstance(s, dict) and not s.get("consumed")]


def consume(key: str) -> list[dict]:
    _, rows = poll(key)
    return rows


def poll(key: str, *, session: str | None = None, expire: bool = False) -> tuple[str, list[dict]]:
    """Drain or seal a timed-out question under the same lock as append.

    A reply committed before expiry wins. Afterwards a new POST gets 404,
    even if a stale heartbeat lands before the run has fully settled.
    """
    def status(state):
        if session is not None:
            if state.get("cancelled"):
                return "cancelled"
            if (not session or state.get("session_id") != session or state.get("active") is not True
                    or state.get("steers_closed")):
                return "inactive"
        if not expire and not _fresh(state):
            return "waiting"
        return ""

    with db_core.connect() as conn:
        # Keep empty polls read-only. Recheck under lock before every write.
        if outcome := status(_read(conn, key)):
            return outcome, []
        conn.execute("BEGIN IMMEDIATE")
        state = _read(conn, key)
        if outcome := status(state):
            return outcome, []
        fresh = _fresh(state)
        if not fresh:
            state["steers_closed"] = True
        for item in fresh:
            item["consumed"] = True
        state["updated_at"] = datetime.now(UTC).isoformat()
        _write(conn, key, state)
    db_core._rs_cache_put(key, state)
    # Delivery metadata is private to the queue, not model input or SSE.
    rows = [{k: row[k] for k in ("content", "at", "consumed") if k in row} for row in fresh]
    return ("answered" if rows else "expired"), rows
