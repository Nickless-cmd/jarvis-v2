"""The owner's pause switch for Nexus event DELIVERY: reversible, durable, and visible.

While paused, events are still ACCEPTED and QUEUED (the outbox keeps them, nothing is dropped); only the dispatcher stops
sending. Resuming delivers what waited, with the same event ids and bodies, and nothing has to be done on the subscriber's side.
It is the controlled, reversible interruption of the delivery transport, and the delivery-side kill switch the specification's
security section asks for. It does NOT revoke a principal or a credential (that is ``nexus_collaboration.revoke_principal``).
"""
from __future__ import annotations

import time
from typing import Any

from core.runtime import state_store

STORE = "nexus_events_control"


def _load() -> dict[str, Any]:
    data = state_store.load_json(STORE, {})
    return data if isinstance(data, dict) else {}


def is_paused() -> bool:
    return bool(_load().get("paused"))


def state() -> dict[str, Any]:
    data = _load()
    return {"paused": bool(data.get("paused")), "since": data.get("since"), "reason": data.get("reason", ""), "history": data.get("history", [])[-20:]}


def set_paused(paused: bool, reason: str = "", *, now: float | None = None) -> dict[str, Any]:
    ts = time.time() if now is None else now
    with state_store.med_laas(STORE):
        data = _load()
        history = list(data.get("history", []))
        history.append({"at": ts, "paused": bool(paused), "reason": str(reason)[:200]})
        data.update(paused=bool(paused), since=ts, reason=str(reason)[:200] if paused else "", history=history[-100:])
        state_store.save_json_strict(STORE, data)
    return state()
