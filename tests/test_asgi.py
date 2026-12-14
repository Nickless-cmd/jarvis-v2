"""Nexus MCP Events: the ASGI entry layer in front of a REAL FastMCP app.

The principal is set on the ASGI scope exactly where the house's auth layer sets it (``scope["state"]``); the
layer must judge from THAT and never from a header or a JSON argument.
"""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

import httpx
import pytest
from fastmcp import FastMCP

from core.eventbus.context import get_actor
from core.services import nexus_collaboration as nx
from core.services.nexus_events import asgi, rpc, subscriptions

sys.path.insert(0, str(Path(__file__).resolve().parent))  # tests/ is not a package: share the fixtures by path
from nexus_events_support import PUBLIC, URL, Receiver, isolated_state, params  # noqa: E402,F401

HEADERS = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}


def _app(json_response: bool = False):
    mcp = FastMCP("events-layer-test")

    @mcp.tool
    def ping() -> str:
        return "pong"
    return mcp.http_app(path="/", json_response=json_response)


def _stack(inner, uid="external:chatgpt", role="external_peer", post=None):
    layer = asgi.EventsLayer(inner, post=post or Receiver(), resolver=PUBLIC)

    async def with_principal(scope, receive, send):
        if scope["type"] == "http" and uid:
            scope.setdefault("state", {}).update(jarvis_user_id=uid, jarvis_role=role)
        await layer(scope, receive, send)
    return layer, with_principal


async def _exchange(inner, stack, requests):
    async with inner.lifespan(inner):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=stack), base_url="http://test") as client:
            out = []
            for method, kwargs in requests:
                out.append(await getattr(client, method)("/", **kwargs))
            return out


def call(requests, **stack_args):
    inner = _app(stack_args.pop("json_response", False))
    layer, stack = _stack(inner, **stack_args)
    return layer, asyncio.run(_exchange(inner, stack, requests))


def rpc_post(method, params=None, id_=1, extra=None):
    body = {"jsonrpc": "2.0", "method": method, **({} if id_ is None else {"id": id_}), **({"params": params} if params is not None else {})}
    return ("post", {"content": json.dumps(body), "headers": {**HEADERS, **(extra or {})}})


def parsed(response):
    """Both transports: plain JSON, or a text/event-stream whose ``data:`` line carries the JSON-RPC message."""
    text = response.text
    if "text/event-stream" in response.headers.get("content-type", ""):
        text = next(line[5:].strip() for line in text.splitlines() if line.startswith("data:"))
    return json.loads(text)


INIT = {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}}


@pytest.mark.parametrize("json_response", [False, True], ids=["sse", "json"])
def test_initialize_tells_a_principal_with_the_events_capability_that_the_server_speaks_events(json_response):
    _, (response,) = call([rpc_post("initialize", INIT)], json_response=json_response)
    result = parsed(response)["result"]
    assert result["capabilities"]["events"] == {} and result["capabilities"]["tools"]       # added, nothing removed
    assert result["protocolVersion"] and result["serverInfo"]["name"] == "events-layer-test"
    assert "content-length" not in response.headers or int(response.headers["content-length"]) == len(response.content)


@pytest.mark.parametrize("uid, role", [("", ""), ("bjorn", "owner"), ("external:unregistered", "external_peer"), ("member-1", "member")])
def test_every_other_principal_sees_the_initialize_response_unchanged(uid, role):
    _, (response,) = call([rpc_post("initialize", INIT)], uid=uid, role=role)
    assert "events" not in parsed(response)["result"]["capabilities"]


def test_events_list_returns_the_catalogue_for_a_mandated_principal_as_plain_json():
    _, (response,) = call([rpc_post("events/list", {})])
    body = response.json()
    assert response.status_code == 200 and response.headers["content-type"] == "application/json"
    assert body["jsonrpc"] == "2.0" and body["id"] == 1 and len(body["result"]["events"]) == 6


@pytest.mark.parametrize("uid, role", [("", ""), ("bjorn", "owner"), ("external:unregistered", "external_peer")])
def test_a_principal_without_a_mandate_is_refused_and_the_owner_gets_no_shortcut(uid, role):
    _, (response,) = call([rpc_post("events/list", {}), ], uid=uid, role=role)
    error = response.json()["error"]
    assert (error["code"], error["data"]["reason"]) == (-32003, "no_mandate")


def test_the_principal_comes_from_the_verified_scope_never_from_the_request_headers():
    _, (response,) = call([rpc_post("events/list", {}, extra={"x-jarvis-user-id": "external:chatgpt"})], uid="", role="")
    assert response.json()["error"]["data"]["reason"] == "no_mandate"


def test_subscribe_through_the_layer_runs_the_handshake_and_stores_the_subscription_then_unsubscribe_removes_it():
    rx = Receiver()
    _, (sub, again, unsub) = call([
        rpc_post("events/subscribe", params(), 1), rpc_post("events/subscribe", params(), 2),
        rpc_post("events/unsubscribe", {"name": "nexus.message.created", "arguments": {"thread_id": "thr_1"},
                                         "delivery": {"mode": "webhook", "url": URL}}, 3)], post=rx)
    first = sub.json()["result"]
    assert first["id"].startswith("sub_") and again.json()["result"]["id"] == first["id"]
    assert len(rx.calls) == 1 and rx.calls[0]["verified"] is True                  # one handshake, refresh did not repeat it
    assert unsub.json() == {"jsonrpc": "2.0", "id": 3, "result": {}} and subscriptions._load() == {}


def test_a_refused_subscription_is_a_json_rpc_error_and_stores_nothing():
    _, (response,) = call([rpc_post("events/subscribe", params(delivery={"mode": "webhook", "url": "http://insecure.example.com/x",
                                                                          "secret": "whsec_x"}))])  # pragma: allowlist secret  (deliberately invalid)
    assert response.json()["error"]["code"] == -32602 or response.json()["error"]["code"] == -32015
    assert subscriptions._load() == {}


def test_a_notification_without_an_id_is_accepted_without_a_body():
    _, (response,) = call([rpc_post("events/list", {}, id_=None)])
    assert (response.status_code, response.content) == (202, b"")


def test_everything_that_is_not_an_events_method_passes_through_untouched():
    layer, (tools,) = call([rpc_post("tools/list", {}, extra={"mcp-protocol-version": "2025-06-18"})])
    assert tools.status_code in (200, 400) and "events/" not in tools.text
    _, (got,) = call([("get", {"headers": HEADERS})])
    assert got.status_code in (200, 400, 404, 405, 406)       # the wrapped app's own answer, not ours


def test_batches_oversized_and_non_json_bodies_are_forwarded_never_handled_as_events():
    rx = Receiver()
    huge = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "events/subscribe", "params": {"pad": "x" * (asgi.MAX_BODY_BYTES + 10)}})
    _, responses = call([
        ("post", {"content": json.dumps([{"jsonrpc": "2.0", "id": 1, "method": "events/list"}]), "headers": HEADERS}),
        ("post", {"content": huge, "headers": HEADERS}),
        ("post", {"content": "this is not json", "headers": HEADERS})], post=rx)
    for response in responses:
        assert "events" not in response.text or "error" in response.text
        assert not (response.headers.get("content-type", "").startswith("application/json") and "result" in response.text
                    and '"events"' in response.text)
    assert rx.calls == [] and subscriptions._load() == {}


def test_a_revoked_principal_is_refused_at_the_next_request():
    rx = Receiver()
    layer, (first,) = call([rpc_post("events/list", {})], post=rx)
    assert "result" in first.json()
    nx.revoke_principal("external:chatgpt", reason="test")
    _, (after,) = call([rpc_post("events/list", {})], post=rx)
    assert after.json()["error"]["data"]["reason"] == "no_mandate"


def test_every_call_is_audited_with_the_verified_principal_as_actor_whether_allowed_or_refused(monkeypatch):
    seen = []

    def capture(kind, payload, *a, **k):
        seen.append((kind, payload, get_actor()))
    from core.eventbus import bus

    monkeypatch.setattr(bus.event_bus, "publish", capture)
    call([rpc_post("events/list", {}), rpc_post("events/subscribe", {"name": "nope"}, 2)])
    events_calls = [(p["method"], p["decision"], a) for k, p, a in seen if k == "nexus.events_call"]
    assert [(m, d) for m, d, _ in events_calls] == [("events/list", "allowed"), ("events/subscribe", "refused")]
    assert all(a and a["principal_id"] == "external:chatgpt" and a["kind"] == "events" and a["state"] == "authorized" for _, _, a in events_calls)
    call([rpc_post("events/list", {})], uid="bjorn", role="owner")
    refused = [(p["decision"], a["state"]) for k, p, a in seen if k == "nexus.events_call" and a["principal_id"] == "bjorn"]
    assert refused == [("refused", "denied")]


def test_an_unexpected_failure_is_an_internal_error_that_leaks_nothing_and_is_audited(monkeypatch):
    seen = []
    from core.eventbus import bus

    monkeypatch.setattr(bus.event_bus, "publish", lambda kind, payload, *a, **k: seen.append((kind, payload)))
    monkeypatch.setattr(rpc, "handle", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("SECRET-INTERNAL-DETAIL")))
    _, (response,) = call([rpc_post("events/list", {})])
    assert response.json()["error"] == {"code": -32603, "message": "internal error"}
    assert "SECRET-INTERNAL-DETAIL" not in response.text
    assert ("nexus.events_call", {"method": "events/list", "decision": "error"}) in seen


# ---------------------------------------------------------------- the SSE patcher and pass-through fidelity

def test_a_response_for_a_principal_the_layer_does_not_touch_is_byte_identical_to_the_unwrapped_app():
    inner = _app()

    async def both():
        async with inner.lifespan(inner):
            layer = asgi.EventsLayer(inner, post=Receiver(), resolver=PUBLIC)
            out = []
            for app in (inner, layer):
                async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                    out.append(await client.post("/", content=json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                                                                           "params": INIT}), headers=HEADERS))
            return out
    direct, wrapped = asyncio.run(both())
    assert wrapped.content == direct.content and wrapped.status_code == direct.status_code
    assert wrapped.headers["content-type"] == direct.headers["content-type"]


@pytest.mark.parametrize("boundary", [b"\r\n\r\n", b"\n\n", b"\r\r"])
def test_an_sse_initialize_event_is_patched_for_every_line_ending_the_format_allows(boundary):
    nl = boundary[:len(boundary) // 2] if boundary == b"\r\n\r\n" else boundary[:1]
    message = b'{"jsonrpc":"2.0","id":1,"result":{"protocolVersion":"2025-06-18","capabilities":{"tools":{}}}}'
    event = b"event: message" + nl + b"data: " + message
    patched = asgi._patch_sse_event(event)
    assert b'"events":{}' in patched and patched.startswith(b"event: message" + nl + b"data: ")
    assert json.loads(patched.split(b"data: ")[1].rstrip(b"\r"))["result"]["capabilities"] == {"tools": {}, "events": {}}


@pytest.mark.parametrize("event", [
    'event: message\ndata: {"jsonrpc": "2.0", "id": 2, "result": {"tools": [], "note": "æøå"}}'.encode(),  # not initialize; spacing and non-ASCII must survive
    b"event: message\ndata: this is not json",
    b": keep-alive comment",
    b'data: {"jsonrpc":"2.0","method":"notifications/progress"}',
])
def test_any_other_sse_event_is_forwarded_exactly_as_received(event):
    assert asgi._patch_sse_event(event) == event


def test_an_initialize_event_split_across_chunks_is_still_patched_once_and_the_rest_is_untouched():
    message = (b'event: message\r\ndata: {"jsonrpc":"2.0","id":1,"result":{"protocolVersion":"2025-06-18",'
               b'"capabilities":{"tools":{}}}}\r\n\r\n')
    sent: list[dict] = []

    async def fake_send(m):
        sent.append(m)

    async def run():
        wrapper = asgi.EventsLayer._patching(fake_send)
        await wrapper({"type": "http.response.start", "status": 200,
                       "headers": [(b"content-type", b"text/event-stream"), (b"content-length", b"999")]})
        for piece in (message[:40], message[40:97], message[97:]):
            await wrapper({"type": "http.response.body", "body": piece, "more_body": True})
        await wrapper({"type": "http.response.body", "body": b"", "more_body": False})
    asyncio.run(run())
    body = b"".join(m.get("body", b"") for m in sent if m["type"] == "http.response.body")
    assert body.count(b'"events":{}') == 1 and body.endswith(b"\r\n\r\n")
    start = next(m for m in sent if m["type"] == "http.response.start")
    assert b"content-length" not in dict(start["headers"])                        # the length changed: it must not be promised
