"""The MCP Events entry layer: an ASGI wrapper placed IN FRONT of the FastMCP app.

Why in front: the MCP SDK validates every request against a closed union and answers ``-32602`` to a method it
does not know, before any handler runs. ``events/*`` therefore cannot be registered inside it (measured
2/12-2026: all three are refused by the SDK). This layer answers them itself and passes everything else through
untouched.

What it does, and what it deliberately does not:

* ``events/list|subscribe|unsubscribe`` (a single JSON-RPC POST) are answered here, from the principal the
  auth layer already verified (``scope["state"]``, never a header or an argument), only for external Nexus
  principals with a live mandate. Every call, allowed or refused, is published with that principal as actor.
* ``initialize`` is passed through, and for a principal that holds ``events.subscribe`` its response gets
  ``capabilities.events = {}`` added (the specification's discovery signal). Other principals see no change.
* ``server/discover`` (MCP 2026-07-28) is NOT implemented: the SDK does not know it, the client falls back to the
  classic ``initialize`` handshake, which is what already happens with the sandbox today.
* Everything else, including non-POST requests and batches, is forwarded unchanged.
"""
from __future__ import annotations

import json
import logging
import re
from functools import partial
from typing import Any, Callable

import anyio

from core.services.nexus_events import callback_guard, rpc
from core.services.nexus_events.subscriptions import RpcError

logger = logging.getLogger(__name__)

MAX_BODY_BYTES = 256 * 1024


def _json_response(status: int, payload: dict[str, Any] | None) -> list[dict[str, Any]]:
    body = b"" if payload is None else json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode()
    headers = [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]
    return [{"type": "http.response.start", "status": status, "headers": headers},
            {"type": "http.response.body", "body": body}]


def _patch_initialize(obj: Any) -> bool:
    """Add ``events`` to an ``initialize`` result in place. Returns True when it was one."""
    result = obj.get("result") if isinstance(obj, dict) else None
    if isinstance(result, dict) and isinstance(result.get("capabilities"), dict) and "protocolVersion" in result:
        result["capabilities"].setdefault("events", {})
        return True
    return False


_SSE_BOUNDARY = re.compile(rb"(\r\n\r\n|\n\n|\r\r)")
_SSE_LINE_END = re.compile(rb"(\r\n|\n|\r)")


def _patch_sse_event(event: bytes) -> bytes:
    """Patch the ``data:`` JSON of one SSE event if it is an ``initialize`` result; everything else is untouched.

    Line-based (LF, CRLF and bare CR are all legal SSE line endings), preserving every separator exactly.
    """
    parts = _SSE_LINE_END.split(event)  # [line, ending, line, ending, ..., line]
    for i in range(0, len(parts), 2):
        line = parts[i]
        if not line.startswith(b"data:"):
            continue
        payload = line[5:].lstrip(b" \t")
        try:
            obj = json.loads(payload)
        except ValueError:  # a data line that is not JSON is forwarded exactly as received
            continue
        if _patch_initialize(obj):
            parts[i] = line[:len(line) - len(payload)] + json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode()
    return b"".join(parts)


class EventsLayer:
    def __init__(self, app: Callable[..., Any], *, post: Callable[..., tuple[int, bytes]] = callback_guard.post_pinned,
                 resolver: Callable[..., Any] | None = None, discover: dict[str, Any] | None = None,
                 log_methods: bool = False) -> None:
        # ``discover`` ({"name", "version", "versions"}) switches on the minimal ``server/discover`` answer (see ``_discover``).
        self.app, self._post, self._resolver, self._discover_info = app, post, resolver, discover
        self._log_methods = log_methods

    def __getattr__(self, name: str) -> Any:  # lifespan and friends belong to the wrapped app
        return getattr(self.app, name)

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _principal(scope: dict[str, Any]) -> tuple[str, str]:
        state = scope.get("state") or {}
        get = state.get if hasattr(state, "get") else (lambda k, d=None: getattr(state, k, d))
        return str(get("jarvis_user_id", "") or ""), str(get("jarvis_role", "") or "")

    @staticmethod
    def _mandate(uid: str) -> dict[str, Any] | None:
        from core.services import nexus_collaboration as nx

        return nx.resolve_external(uid) if uid and nx.er_ekstern_principal(uid) else None

    @staticmethod
    async def _read_body(receive: Callable[..., Any]) -> tuple[bytes, bool]:
        chunks, size = [], 0
        while True:
            message = await receive()
            if message["type"] != "http.request":
                return b"".join(chunks), False
            chunks.append(message.get("body", b""))
            size += len(chunks[-1])
            if size > MAX_BODY_BYTES:
                return b"", True
            if not message.get("more_body"):
                return b"".join(chunks), False

    @staticmethod
    def _replay(body: bytes, original: Callable[..., Any]) -> Callable[..., Any]:
        """Hand the already-read body to the wrapped app once, then defer to the REAL ``receive``.

        The first call returns the body. Every later call is the real client's: it blocks until the client
        actually disconnects. Answering ``http.disconnect`` ourselves right after the body (the first version)
        made Starlette believe the client had gone and cut every SSE response short, including for principals this
        layer does not touch. Found by running the layer in front of a real FastMCP app.
        """
        sent = False

        async def receive() -> dict[str, Any]:
            nonlocal sent
            if not sent:
                sent = True
                return {"type": "http.request", "body": body, "more_body": False}
            return await original()
        return receive

    # ---------------------------------------------------------------------- ASGI
    async def __call__(self, scope: dict[str, Any], receive: Callable[..., Any], send: Callable[..., Any]) -> None:
        if scope.get("type") != "http" or scope.get("method") != "POST":
            return await self.app(scope, receive, send)
        body, too_big = await self._read_body(receive)
        if too_big:  # let the wrapped app produce its own, well-known refusal for an oversized request
            return await self.app(scope, self._replay(b"", receive), send)
        try:
            message = json.loads(body) if body else None
        except ValueError:  # not JSON: not ours to judge, the wrapped app answers with its own parse error
            message = None
        method = message.get("method") if isinstance(message, dict) else None
        if self._log_methods and isinstance(method, str):
            self._log_method(scope, message, method)
        if method == "server/discover":
            self._log_discover(message)
        if method in rpc.METHODS:
            return await self._events(scope, message, send)
        if method == "server/discover" and self._discover_info is not None and message.get("id") is not None:
            return await self._discover(scope, message, send)
        if method == "initialize":
            uid, _ = self._principal(scope)
            if rpc.advertises_events(self._mandate(uid)):
                return await self.app(scope, self._replay(body, receive), self._patching(send))
        return await self.app(scope, self._replay(body, receive), send)

    # ------------------------------------------------------------------- events/*
    async def _events(self, scope: dict[str, Any], message: dict[str, Any], send: Callable[..., Any]) -> None:
        uid, role = self._principal(scope)
        method, params, rpc_id = message["method"], message.get("params"), message.get("id")
        outcome = await anyio.to_thread.run_sync(partial(self._run, uid, role, method, params))
        if rpc_id is None:  # a notification has no answer
            for part in _json_response(202, None):
                await send(part)
            return
        envelope: dict[str, Any] = {"jsonrpc": "2.0", "id": rpc_id}
        envelope.update(outcome)
        for part in _json_response(200, envelope):
            await send(part)

    def _run(self, uid: str, role: str, method: str, params: Any) -> dict[str, Any]:
        from core.eventbus.context import with_actor_context

        mandate = self._mandate(uid)
        actor = {"principal_id": uid, "role": role, "kind": "events", "target": method,
                 "state": "authorized" if mandate else ("denied" if uid else "unauthenticated"), "stage": "capability"}
        with with_actor_context(actor):
            try:
                result = rpc.handle(method, params, mandate, post=self._post, resolver=self._resolver)
            except RpcError as exc:
                self._audit(method, "refused", {"code": exc.code, "reason": exc.data.get("reason", "")})
                return {"error": exc.as_error()}
            except Exception:  # an unexpected failure must not leak internals; it is logged and audited as an error
                logger.exception("nexus events: %s failed for %s", method, uid)
                self._audit(method, "error", {})
                return {"error": {"code": -32603, "message": "internal error"}}
            self._audit(method, "allowed", {"subscription_id": str(result.get("id", ""))} if isinstance(result, dict) else {})
            return {"result": result}

    @staticmethod
    def _audit(method: str, decision: str, extra: dict[str, Any]) -> None:
        try:
            from core.eventbus.bus import event_bus

            event_bus.publish("nexus.events_call", {"method": method, "decision": decision, **extra})
        except Exception:  # the audit event must never break the answer, but its absence is logged, not hidden
            logger.warning("nexus events: could not publish the audit event for %s", method, exc_info=True)

    def _log_method(self, scope: dict[str, Any], message: dict[str, Any], method: str) -> None:
        """One line per JSON-RPC request on the narrow surface: WHICH method, from WHOM. For ``tools/call`` the tool NAME only.

        Measured 3/12-2026: the access log shows only HTTP statuses, so it was impossible to tell what a client did between
        ``initialize`` and the next request. Arguments and results are never logged (they are the principal's content).
        """
        uid, _role = self._principal(scope)
        params = message.get("params") if isinstance(message.get("params"), dict) else {}
        tool = params.get("name") if method == "tools/call" and isinstance(params.get("name"), str) else None
        logger.info("nexus surface: method=%s id=%r principal=%s%s", method, message.get("id"), uid or "-", f" tool={tool}" if tool else "")

    @staticmethod
    def _log_discover(message: dict[str, Any]) -> None:
        """Record what the client asked, so a refused discovery can be diagnosed from evidence and not guessed at.

        Measured 3/12-2026: OpenAI sent ``server/discover`` (id ``openai-mcp-discover``) through the tunnel and called our answer
        "inconsistent". The request's ``_meta`` (requested protocol version, client info, client capabilities) is metadata, not
        content or a secret, so it is logged, bounded.
        """
        params = message.get("params") if isinstance(message.get("params"), dict) else {}
        meta = params.get("_meta") if isinstance(params.get("_meta"), dict) else {}
        logger.info("nexus events: server/discover id=%r meta=%s", message.get("id"), json.dumps(meta, ensure_ascii=False, default=str)[:600])

    # --------------------------------------------------------- server/discover
    async def _discover(self, scope: dict[str, Any], message: dict[str, Any], send: Callable[..., Any]) -> None:
        """Answer MCP 2026-07-28 ``server/discover``, as little as the contract requires and nothing untrue.

        ``supportedVersions`` lists ONLY the protocol versions the underlying SDK really speaks (not 2026-07-28, whose
        self-contained requests it cannot serve), so a client that reads the capabilities here proceeds with the classic
        ``initialize`` handshake, exactly the fallback it already uses. ``events`` is advertised only to a principal that
        holds ``events.subscribe``; every other caller sees the capabilities without it. Cached privately and briefly,
        because the answer depends on the caller's mandate.
        """
        uid, role = self._principal(scope)
        mandate = self._mandate(uid)
        info = self._discover_info or {}
        capabilities: dict[str, Any] = {"tools": {}}
        if rpc.advertises_events(mandate):
            capabilities["events"] = {}
        result = {"resultType": "complete", "supportedVersions": list(info.get("versions", ())), "capabilities": capabilities,
                  "_meta": {"io.modelcontextprotocol/serverInfo": {"name": info.get("name", "jarvis-nexus"),
                                                                  "version": info.get("version", "0")}},
                  "ttlMs": 60_000, "cacheScope": "private"}
        from core.eventbus.context import with_actor_context

        actor = {"principal_id": uid, "role": role, "kind": "events", "target": "server/discover",
                 "state": "authorized" if mandate else ("denied" if uid else "unauthenticated"), "stage": "capability"}
        with with_actor_context(actor):
            self._audit("server/discover", "allowed", {"events_advertised": "events" in capabilities})
        for part in _json_response(200, {"jsonrpc": "2.0", "id": message["id"], "result": result}):
            await send(part)

    # ------------------------------------------------------- initialize patching
    @staticmethod
    def _patching(send: Callable[..., Any]) -> Callable[..., Any]:
        """Wrap ``send`` so an ``initialize`` response (JSON or SSE) carries ``capabilities.events``."""
        state: dict[str, Any] = {"start": None, "json": b"", "sse": b"", "kind": ""}

        async def flush_start() -> None:
            if state["start"] is not None:
                await send(state["start"])
                state["start"] = None

        def sse_events(raw: bytes, final: bool) -> tuple[bytes, bytes]:
            """-> (bytes ready to send, bytes still incomplete). Handles LF, CRLF and CR event boundaries."""
            parts = _SSE_BOUNDARY.split(raw)          # [event, boundary, event, boundary, ..., tail]
            complete, tail = parts[:-1], parts[-1]
            ready = b"".join(_patch_sse_event(chunk) if i % 2 == 0 else chunk for i, chunk in enumerate(complete))
            if final:
                return ready + _patch_sse_event(tail), b""
            return ready, tail

        async def wrapper(message: dict[str, Any]) -> None:
            if message["type"] == "http.response.start":
                headers = {k.lower(): v for k, v in message.get("headers", [])}
                state["kind"] = "sse" if b"text/event-stream" in headers.get(b"content-type", b"") else (
                    "json" if b"application/json" in headers.get(b"content-type", b"") else "other")
                if state["kind"] == "other":
                    return await send(message)
                # the body length changes, so the original length must not be promised
                message = {**message, "headers": [(k, v) for k, v in message.get("headers", []) if k.lower() != b"content-length"]}
                state["start"] = message
                return None
            if message["type"] != "http.response.body" or state["kind"] == "other":
                return await send(message)
            more = bool(message.get("more_body"))
            if state["kind"] == "json":
                state["json"] += message.get("body", b"")
                if more:
                    return None
                body = state["json"]
                try:
                    obj = json.loads(body)
                    _patch_initialize(obj)
                    body = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode()
                except ValueError:  # not JSON after all: forward it unchanged
                    pass
                await flush_start()
                return await send({"type": "http.response.body", "body": body, "more_body": False})
            ready, state["sse"] = sse_events(state["sse"] + message.get("body", b""), final=not more)
            await flush_start()
            return await send({"type": "http.response.body", "body": ready, "more_body": more})
        return wrapper
