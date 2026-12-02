"""The three MCP Events methods as pure functions: ``events/list``, ``events/subscribe``, ``events/unsubscribe``.

Kept free of any transport so they can be tested without HTTP. The ASGI layer (``asgi``) authenticates the
request, resolves the principal's mandate and calls ``handle``. A principal without a mandate gets nothing:
there is no role fallback and no owner shortcut here.
"""
from __future__ import annotations

from typing import Any, Callable

from core.services.nexus_events import callback_guard, catalog, subscriptions
from core.services.nexus_events.subscriptions import NOT_AUTHORIZED, RpcError

METHODS = frozenset({"events/list", "events/subscribe", "events/unsubscribe"})
ADVERTISE_CAPABILITY = subscriptions.SUBSCRIBE_CAPABILITY


def advertises_events(mandate: dict[str, Any] | None) -> bool:
    """Should ``initialize`` tell THIS principal that the server speaks MCP Events?"""
    return bool(mandate) and ADVERTISE_CAPABILITY in set(mandate.get("capabilities") or ())


def handle(method: str, params: dict[str, Any] | None, mandate: dict[str, Any] | None, *,
           post: Callable[..., tuple[int, bytes]] = callback_guard.post_pinned,
           resolver: Callable[..., Any] | None = None) -> dict[str, Any]:
    """Run one events method. Raises ``RpcError`` for every refusal; the caller turns it into a JSON-RPC error."""
    if not mandate:
        raise RpcError(NOT_AUTHORIZED, "not authorized", {"reason": "no_mandate"})
    params = params if isinstance(params, dict) else {}
    if method == "events/list":
        if ADVERTISE_CAPABILITY not in set(mandate.get("capabilities") or ()):
            raise RpcError(NOT_AUTHORIZED, "not authorized", {"reason": "capability_missing", "capability": ADVERTISE_CAPABILITY})
        return {"events": catalog.list_events(mandate)}
    if method == "events/subscribe":
        return subscriptions.subscribe(mandate, params, post=post, resolver=resolver)
    if method == "events/unsubscribe":
        return subscriptions.unsubscribe(mandate, params)
    raise RpcError(-32601, "method not found", {"method": method})
