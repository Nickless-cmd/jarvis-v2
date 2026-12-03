"""Durable MCP Events subscriptions: subscribe, refresh, unsubscribe, and the callback handshake.

The specification's rules, as implemented here:

* the subscription id is DETERMINISTIC from principal + callback URL + event name + canonical arguments,
  so a repeated ``events/subscribe`` is a refresh of the same record and never a duplicate;
* subscriptions survive a restart (``state_store``, cross-process lock) and carry owner, filter, callback,
  secret and expiry;
* ``refreshBefore`` is always set: we never grant an unlimited subscription (``ttlMs: null`` gets the
  default), and an oversized ``ttlMs`` is clamped;
* before the first delivery the callback is verified with the signed challenge handshake, and the result is
  remembered per (principal, URL, secret) so a refresh does not repeat it;
* unsubscribe is idempotent and can only ever touch the caller's own records, because the id embeds the
  principal.

The secret is stored because every delivery must be signed with it. It is never returned, logged or placed in
an error. The state file is restricted to its owner.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any, Callable

from core.runtime import state_store
from core.services.nexus_events import callback_guard, catalog, signing

logger = logging.getLogger(__name__)

STORE = "nexus_event_subscriptions"
LIFECYCLE_STORE = "nexus_event_lifecycle"
MAX_LIFECYCLE = 500
SUBSCRIBE_CAPABILITY = "events.subscribe"
DEFAULT_TTL_MS = 24 * 3600 * 1000
MIN_TTL_MS = 60 * 1000
MAX_TTL_MS = 7 * 24 * 3600 * 1000
MAX_SUBSCRIPTIONS_PER_PRINCIPAL = 50

#: JSON-RPC codes. -32015 is the specification's ``CallbackEndpointError``; the others are ours and documented.
CALLBACK_ENDPOINT_ERROR = -32015
INVALID_PARAMS = -32602
NOT_AUTHORIZED = -32003
LIMIT_EXCEEDED = -32004


class RpcError(Exception):
    """A JSON-RPC error to return to the caller. ``data`` never contains a secret."""

    def __init__(self, code: int, message: str, data: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.code, self.message, self.data = code, message, data or {}

    def as_error(self) -> dict[str, Any]:
        return {"code": self.code, "message": self.message, **({"data": self.data} if self.data else {})}


def _now() -> datetime:
    return datetime.now(UTC)


def _iso(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def subscription_id(principal_id: str, url: str, name: str, arguments: dict[str, Any]) -> str:
    material = "\x1f".join((principal_id, url, name, catalog.canonical(arguments)))
    return "sub_" + hashlib.sha256(material.encode()).hexdigest()[:32]


def _load() -> dict[str, dict[str, Any]]:
    data = state_store.load_json_private(STORE, {})
    return data if isinstance(data, dict) else {}


def _save(data: dict[str, dict[str, Any]]) -> None:
    state_store.save_json_private(STORE, data)  # holds signing secrets: created 0600, fails closed


def _authorize(mandate: dict[str, Any] | None, defn: catalog.EventDef) -> None:
    caps = set((mandate or {}).get("capabilities") or ())
    missing = [c for c in (SUBSCRIBE_CAPABILITY, defn.capability) if c not in caps]
    if not mandate or missing:
        raise RpcError(NOT_AUTHORIZED, "not authorized to subscribe to this event",
                       {"reason": "capability_missing", "capability": missing[0] if missing else "mandate"})


def _ttl(value: Any) -> int:
    if value is None:
        return DEFAULT_TTL_MS
    if isinstance(value, bool) or not isinstance(value, int):
        raise RpcError(INVALID_PARAMS, "ttlMs must be an integer or null", {"field": "ttlMs"})
    return max(MIN_TTL_MS, min(value, MAX_TTL_MS))


def _challenge(target: callback_guard.Target, secret: str, sub_id: str,
               post: Callable[..., tuple[int, bytes]]) -> None:
    challenge = secrets.token_urlsafe(24)
    body = json.dumps({"type": "verification", "challenge": challenge}, separators=(",", ":")).encode()
    headers = signing.headers_for(secret, "msg_verification_" + secrets.token_hex(8), body, subscription_id=sub_id)
    try:
        status, payload = post(target, headers, body)
    except TimeoutError as exc:
        raise RpcError(CALLBACK_ENDPOINT_ERROR, "callback endpoint error", {"reason": "timeout"}) from exc
    except OSError as exc:  # connection refused, TLS failure, reset: the endpoint is not reachable as claimed
        raise RpcError(CALLBACK_ENDPOINT_ERROR, "callback endpoint error",
                       {"reason": "unreachable", "error": type(exc).__name__}) from exc
    if not 200 <= status < 300:
        raise RpcError(CALLBACK_ENDPOINT_ERROR, "callback endpoint error", {"reason": "bad_status", "status": status})
    try:
        answered = str(json.loads(payload).get("challenge", ""))
    except (ValueError, AttributeError):  # not JSON, or JSON that is not an object
        answered = ""
    if not hmac.compare_digest(answered, challenge):
        raise RpcError(CALLBACK_ENDPOINT_ERROR, "callback endpoint error", {"reason": "challenge_failed"})


def _journal(sub_id: str, kind: str, *, principal: str = "", refresh_before: str | None = None, detail: str = "",
             at: datetime | None = None) -> None:
    """Append one lifecycle entry (created, refreshed, unsubscribed, removed, expired). Never holds a secret or a callback path.

    ``refreshed`` records whether the subscription id stayed the same (it always does: the id is deterministic), so the
    observation "did it renew, and did the id change" is answered from the journal and not reconstructed from memory.
    """
    entry = {"at": _iso(at or _now()), "subscription_id": sub_id, "kind": kind, "principal_id": principal,
             "refresh_before": refresh_before, "detail": detail[:200]}
    with state_store.med_laas(LIFECYCLE_STORE):
        data = state_store.load_json(LIFECYCLE_STORE, {})
        entries = (list(data.get("entries", [])) if isinstance(data, dict) else []) + [entry]
        state_store.save_json_strict(LIFECYCLE_STORE, {"entries": entries[-MAX_LIFECYCLE:]})


def lifecycle(sub_id: str | None = None, *, limit: int = 100) -> list[dict[str, Any]]:
    data = state_store.load_json(LIFECYCLE_STORE, {})
    entries = list(data.get("entries", [])) if isinstance(data, dict) else []
    if sub_id:
        entries = [e for e in entries if e.get("subscription_id") == sub_id]
    return entries[-limit:]


def record_expiries(*, now: datetime | None = None) -> int:
    """Journal each subscription that has passed ``refresh_before`` without a refresh, once. The record itself is kept."""
    moment = _iso(now or _now())
    noted = {e["subscription_id"] + "|" + str(e.get("refresh_before")) for e in lifecycle(limit=MAX_LIFECYCLE) if e.get("kind") == "expired"}
    count = 0
    for sub in _load().values():
        key = f"{sub['id']}|{sub.get('refresh_before')}"
        if str(sub.get("refresh_before", "")) <= moment and key not in noted:
            _journal(sub["id"], "expired", principal=str(sub.get("principal_id", "")), refresh_before=sub.get("refresh_before"),
                     detail="refresh_before passed without a refresh", at=now)
            count += 1
    return count


def subscribe(mandate: dict[str, Any] | None, params: dict[str, Any], *,
              post: Callable[..., tuple[int, bytes]] = callback_guard.post_pinned,
              resolver: Callable[..., Any] | None = None) -> dict[str, Any]:
    """``events/subscribe``. Returns ``{id, refreshBefore, cursor, truncated}``."""
    params = params if isinstance(params, dict) else {}
    defn = catalog.definition(params.get("name"))
    if defn is None:
        raise RpcError(INVALID_PARAMS, "unknown event", {"field": "name"})
    _authorize(mandate, defn)
    principal = str(mandate["principal_id"])
    try:
        arguments = catalog.validate_arguments(defn, params.get("arguments"))
    except catalog.SchemaError as exc:
        raise RpcError(INVALID_PARAMS, "invalid arguments", {"field": "arguments", "detail": str(exc)}) from exc
    delivery = params.get("delivery") if isinstance(params.get("delivery"), dict) else {}
    if delivery.get("mode") != "webhook":
        raise RpcError(INVALID_PARAMS, "delivery.mode must be webhook", {"field": "delivery.mode"})
    secret = str(delivery.get("secret") or "")
    try:
        signing.decode_secret(secret)
    except signing.SigningError as exc:
        raise RpcError(INVALID_PARAMS, "invalid delivery.secret", {"field": "delivery.secret", "detail": str(exc)}) from exc
    url = str(delivery.get("url") or "")
    try:
        target = callback_guard.validate_callback(url, **({"resolver": resolver} if resolver else {}))
    except callback_guard.CallbackRefused as exc:
        raise RpcError(CALLBACK_ENDPOINT_ERROR, "callback endpoint error", {"reason": exc.reason}) from exc
    ttl_ms = _ttl(params.get("ttlMs"))
    sub_id = subscription_id(principal, url, defn.name, arguments)

    existing = _load().get(sub_id)
    # A different secret is a different key: the handshake proves the subscriber holds THIS one. An unchanged
    # secret on a verified record is a refresh and does not repeat the handshake.
    already_verified = bool(existing and existing.get("verified_at") and hmac.compare_digest(
        str(existing.get("secret", "")), secret))
    if not already_verified:
        _challenge(target, secret, sub_id, post)

    refresh_before = _now() + timedelta(milliseconds=ttl_ms)
    with state_store.med_laas(STORE):
        data = _load()
        mine = [k for k, v in data.items() if v.get("principal_id") == principal]
        if sub_id not in data and len(mine) >= MAX_SUBSCRIPTIONS_PER_PRINCIPAL:
            raise RpcError(LIMIT_EXCEEDED, "too many subscriptions", {"limit": MAX_SUBSCRIPTIONS_PER_PRINCIPAL})
        previous = data.get(sub_id) or {}
        data[sub_id] = {
            "id": sub_id, "principal_id": principal, "name": defn.name, "arguments": arguments, "url": url,
            "secret": secret, "created_at": previous.get("created_at") or _iso(_now()),
            "refreshed_at": _iso(_now()), "refresh_before": _iso(refresh_before),
            "verified_at": previous.get("verified_at") if already_verified else _iso(_now()),
            "cursor": previous.get("cursor"), "status": "active",
        }
        _save(data)
    _journal(sub_id, "refreshed" if previous else "created", principal=principal, refresh_before=_iso(refresh_before),
             detail="handshake repeated" if (previous and not already_verified) else "")
    return {"id": sub_id, "refreshBefore": _iso(refresh_before), "cursor": None, "truncated": False}


def unsubscribe(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    """``events/unsubscribe``. Idempotent; the id embeds the principal, so only the caller's own record can match."""
    params = params if isinstance(params, dict) else {}
    defn = catalog.definition(params.get("name"))
    if defn is None:
        raise RpcError(INVALID_PARAMS, "unknown event", {"field": "name"})
    if not mandate:
        raise RpcError(NOT_AUTHORIZED, "not authorized", {"reason": "no_mandate"})
    delivery = params.get("delivery") if isinstance(params.get("delivery"), dict) else {}
    try:
        arguments = catalog.validate_arguments(defn, params.get("arguments"))
    except catalog.SchemaError as exc:
        raise RpcError(INVALID_PARAMS, "invalid arguments", {"field": "arguments", "detail": str(exc)}) from exc
    sub_id = subscription_id(str(mandate["principal_id"]), str(delivery.get("url") or ""), defn.name, arguments)
    with state_store.med_laas(STORE):
        data = _load()
        if data.pop(sub_id, None) is not None:
            _save(data)
            _journal(sub_id, "unsubscribed", principal=str(mandate["principal_id"]))
    return {}


def remove(sub_id: str) -> None:
    """Drop a record outright (used by delivery when the subscriber answered 410)."""
    with state_store.med_laas(STORE):
        data = _load()
        if data.pop(sub_id, None) is not None:
            _save(data)
            _journal(sub_id, "removed", detail="subscriber answered 410 or the record was dropped by the owner")


def get(sub_id: str) -> dict[str, Any] | None:
    return _load().get(sub_id)


def active_for(principal_id: str, name: str, *, now: datetime | None = None) -> list[dict[str, Any]]:
    """The live subscriptions of one principal for one event, expired ones excluded."""
    moment = _iso(now or _now())
    return [s for s in _load().values()
            if s.get("principal_id") == principal_id and s.get("name") == name
            and s.get("status") == "active" and str(s.get("refresh_before", "")) > moment]


def matches(subscription: dict[str, Any], data: dict[str, Any]) -> bool:
    """Server-side filtering: every filter argument must equal the corresponding payload field."""
    return all(data.get(k) == v for k, v in (subscription.get("arguments") or {}).items())


def summary(now: datetime | None = None) -> dict[str, Any]:
    """Observability view of the subscriptions. NEVER includes a secret, and shows only the host of a callback (its path is a bearer-like token)."""
    from urllib.parse import urlsplit

    from core.services import nexus_collaboration as nx

    moment = _iso(now or _now())
    items, counts = [], {"active": 0, "expired": 0, "principal_revoked": 0}
    for sub in _load().values():
        if nx.resolve_external(str(sub.get("principal_id", ""))) is None:
            state = "principal_revoked"
        elif str(sub.get("refresh_before", "")) <= moment:
            state = "expired"
        else:
            state = "active"
        counts[state] += 1
        items.append({"id": sub["id"], "principal_id": sub["principal_id"], "event": sub["name"], "filter": sub.get("arguments", {}),
                      "callback_host": urlsplit(str(sub.get("url", ""))).hostname or "", "state": state, "verified_at": sub.get("verified_at"),
                      "refresh_before": sub.get("refresh_before")})
    return {"counts": counts, "subscriptions": items, "lifecycle": lifecycle(limit=20)}
