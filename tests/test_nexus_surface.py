"""The narrow Nexus surface the private tunnel is pointed at: only external Nexus principals, only Nexus tools, honest discovery.

Everything runs through a REAL FastMCP app over ASGI, with the principal set on the scope exactly where the house's auth layer
sets it. No test here trusts a header or an argument for identity.
"""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

import httpx
import pytest
from mcp.shared.version import SUPPORTED_PROTOCOL_VERSIONS

from apps.api.jarvis_api import nexus_surface
from core.eventbus import bus
from core.eventbus.context import get_actor
from core.services import mcp_capabilities as caps
from core.services import nexus_collaboration as nx

sys.path.insert(0, str(Path(__file__).resolve().parent))  # tests/ is not a package: share the fixtures by path
from nexus_events_support import isolated_state  # noqa: E402,F401

HEADERS = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}
INIT = {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}}


def _with_principal(app, uid, role):
    async def wrapped(scope, receive, send):
        if scope["type"] == "http" and uid:
            scope.setdefault("state", {}).update(jarvis_user_id=uid, jarvis_role=role)
        await app(scope, receive, send)
    wrapped.lifespan = app.lifespan
    return wrapped


def _body(method, params=None, id_=1):
    return json.dumps({"jsonrpc": "2.0", "id": id_, "method": method, **({"params": params} if params is not None else {})})


def _message(response):
    text = response.text
    if "text/event-stream" in response.headers.get("content-type", ""):
        text = next(line[5:].strip() for line in text.splitlines() if line.startswith("data:"))
    return json.loads(text)


def run(steps, uid="external:chatgpt", role="external_peer", discover=None):
    """``steps``: callables ``(client) -> awaitable`` run in order against one live surface. Returns their results."""
    # ``discover=None`` calls the factory EXACTLY as the app does (no argument), so the module default is what is tested.
    app = nexus_surface.create_nexus_app() if discover is None else nexus_surface.create_nexus_app(discover=discover)
    stack = _with_principal(app, uid, role)

    async def go():
        async with app.lifespan(app):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=stack), base_url="http://test") as client:
                return [await step(client) for step in steps]
    return asyncio.run(go())


def post(method, params=None, id_=1, extra=None):
    async def step(client):
        return await client.post("/", content=_body(method, params, id_), headers={**HEADERS, **(extra or {})})
    return step


# ------------------------------------------------------------------------------ what is reachable

def test_the_surface_holds_exactly_the_external_nexus_tools_and_neither_the_owners_approval_nor_any_house_tool():
    nexus = nexus_surface.build_nexus_mcp()

    async def names():
        return sorted(t.name for t in await nexus.list_tools(run_middleware=False))
    listed = asyncio.run(names())
    assert listed == sorted(nexus_surface.NEXUS_TOOLS)
    assert "nexus_hand_over" not in listed and not [n for n in listed if n.startswith("jarvis_")]


def test_central_gateway_tools_are_on_the_narrow_surface_and_use_one_area_per_read(monkeypatch):
    from core.services import nexus_central_gateway as gateway

    monkeypatch.setattr(gateway, "AREAS", {
        "health": gateway.Area("Health", lambda: {"status": "green"}),
        "cost": gateway.Area("Cost", lambda: {"usd": 1.25}),
    })
    (init, discovered, read, unknown), = run([_session_step([
        ("tools/call", {"name": "central_discover", "arguments": {}}),
        ("tools/call", {"name": "central_read", "arguments": {"area": "health"}}),
        ("tools/call", {"name": "central_read", "arguments": {"area": "command"}}),
    ])])
    assert _message(init)["result"]
    assert json.loads(_tool_text(discovered)) == {"status": "ok", "areas": [
        {"name": "cost", "description": "Cost"}, {"name": "health", "description": "Health"}]}
    assert json.loads(_tool_text(read)) == {
        "status": "ok", "area": "health", "projection": {"status": "green"}}
    assert json.loads(_tool_text(unknown))["code"] == "UNKNOWN_AREA"


def test_central_discover_shows_nothing_when_the_verified_principals_mandate_is_narrowed(monkeypatch):
    real = nx.resolve_external
    monkeypatch.setattr(nx, "resolve_external", lambda uid: (
        {**real(uid), "capabilities": ("collaboration.read",)} if real(uid) else None))
    (_init, denied), = run([_session_step([
        ("tools/call", {"name": "central_discover", "arguments": {}}),
    ])])
    answer = _message(denied)
    assert "result" not in answer or answer["result"].get("isError") is True
    assert "ikke autoriseret" in json.dumps(answer, ensure_ascii=False).lower()


def test_every_tool_on_the_surface_has_a_declared_contract_and_none_needs_an_owner_only_capability():
    for name in nexus_surface.NEXUS_TOOLS:
        capability, _mutates = caps.TOOL_CAPABILITIES[name]                  # a tool without a contract would be dead behind the gate
        assert capability != "collaboration.approve" and not capability.startswith(("central", "memory", "chat.", "identity"))


async def _session(client, calls):
    """initialize -> initialized -> every ``(method, params)`` in ``calls``, all in ONE live session. Returns the replies."""
    init = await client.post("/", content=_body("initialize", INIT, 1), headers=HEADERS)
    sid = {"mcp-session-id": init.headers["mcp-session-id"], "mcp-protocol-version": "2025-06-18"}
    await client.post("/", content=json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}), headers={**HEADERS, **sid})
    replies = [init]
    for n, (method, params) in enumerate(calls, start=2):
        replies.append(await client.post("/", content=_body(method, params, n), headers={**HEADERS, **sid}))
    return replies


def _session_step(calls):
    async def step(client):
        return await _session(client, calls)
    return step


def _tool_text(reply):
    return "".join(part.get("text", "") for part in _message(reply)["result"]["content"])


def test_a_full_mcp_session_works_through_the_surface_for_an_external_principal():
    (init, tools, status, hand_over), = run([_session_step([
        ("tools/list", {}),
        ("tools/call", {"name": "nexus_inbox_status", "arguments": {"message_id": "nope"}}),
        ("tools/call", {"name": "nexus_hand_over", "arguments": {"proposal_id": "x", "expected_hash": "y"}})])])
    assert _message(init)["result"]["capabilities"]["events"] == {}                       # discovered through the classic handshake too
    assert {t["name"] for t in _message(tools)["result"]["tools"]} == {
        name for name in nexus_surface.NEXUS_TOOLS
        if caps.authorize_tool("external_peer", name, "external:chatgpt")[0]
    }
    assert json.loads(_tool_text(status)) == {"status": "error", "code": "not_found", "error": "no such message"}
    refused = _message(hand_over)                                                          # not on this surface at all
    assert refused.get("error") or refused["result"].get("isError")


def test_the_capability_gate_still_judges_every_tool_call_on_the_narrow_surface(monkeypatch):
    """The surface narrows what is reachable; it does not replace a check. A mandate without the capability is refused."""
    real = nx.resolve_external
    monkeypatch.setattr(nx, "resolve_external", lambda uid: ({**real(uid), "capabilities": ("events.subscribe",)} if real(uid) else None))
    (init, tools, status), = run([_session_step([
        ("tools/list", {}),
        ("tools/call", {"name": "nexus_inbox_status", "arguments": {"message_id": "x"}}),
    ])])
    assert _message(tools)["result"]["tools"] == []
    answer = _message(status)
    assert "result" not in answer or answer["result"].get("isError") is True
    assert "ikke autoriseret" in json.dumps(answer, ensure_ascii=False).lower()


# ------------------------------------------------------------------------------------ who may reach it

@pytest.mark.parametrize("uid, role", [
    ("", ""), ("bjorn", "owner"), ("partner-1", "partner"), ("member-1", "member"),
    ("guest-1", "guest"), ("external:unregistered", "external_peer"),
])
def test_every_principal_that_is_not_a_registered_external_nexus_principal_is_refused_including_the_owner(uid, role):
    seen = []
    original = bus.event_bus.publish
    bus.event_bus.publish = lambda kind, payload, *a, **k: seen.append((kind, payload, get_actor()))
    try:
        refused, = run([post("tools/list", {})], uid=uid, role=role)
    finally:
        bus.event_bus.publish = original
    assert refused.status_code == 403 and refused.json() == {"error": "forbidden", "detail": "this surface is for external Nexus principals only"}
    denied = [(p, a) for k, p, a in seen if k == "nexus.surface_denied"]
    assert len(denied) == 1 and denied[0][1]["principal_id"] == uid and denied[0][1]["state"] == ("denied" if uid else "unauthenticated")


def test_a_revoked_external_principal_is_refused_at_the_next_request():
    first, = run([post("server/discover", {})], discover=True)
    assert first.status_code == 200
    nx.revoke_principal("external:chatgpt", reason="test")
    after, = run([post("server/discover", {})], discover=True)
    assert after.status_code == 403


def test_the_owner_token_is_never_accepted_here_even_for_a_discovery_call():
    refused, = run([post("server/discover", {})], uid="bjorn", role="owner", discover=True)
    assert refused.status_code == 403


# ------------------------------------------------------------------------------- honest discovery

def test_server_discover_lists_only_protocol_versions_the_sdk_really_speaks_and_advertises_events_to_a_mandated_principal():
    response, = run([post("server/discover", {"_meta": {"io.modelcontextprotocol/protocolVersion": "2026-07-28"}}, "discover-1")], discover=True)
    body = response.json()
    result = body["result"]
    assert body["id"] == "discover-1" and result["resultType"] == "complete"
    assert result["supportedVersions"] == list(SUPPORTED_PROTOCOL_VERSIONS) and "2026-07-28" not in result["supportedVersions"]
    assert result["capabilities"] == {"tools": {}, "events": {}}
    assert result["_meta"]["io.modelcontextprotocol/serverInfo"]["name"] == "jarvis-nexus"
    assert (result["ttlMs"], result["cacheScope"]) == (60_000, "private")           # depends on the caller's mandate: never shared


def test_discovery_does_not_advertise_events_to_a_principal_without_the_events_capability(monkeypatch):
    real = nx.resolve_external
    monkeypatch.setattr(nx, "resolve_external", lambda uid: ({**real(uid), "capabilities": ("collaboration.read",)} if real(uid) else None))
    response, = run([post("server/discover", {})], discover=True)
    assert response.json()["result"]["capabilities"] == {"tools": {}}


def test_discovery_is_audited_with_the_verified_principal_as_actor():
    seen = []
    original = bus.event_bus.publish
    bus.event_bus.publish = lambda kind, payload, *a, **k: seen.append((kind, payload, get_actor()))
    try:
        run([post("server/discover", {})], discover=True)
    finally:
        bus.event_bus.publish = original
    calls = [(p, a) for k, p, a in seen if k == "nexus.events_call"]
    assert [(p["method"], p["decision"], p["events_advertised"], a["principal_id"]) for p, a in calls] == [
        ("server/discover", "allowed", True, "external:chatgpt")]


def test_the_house_surface_still_does_not_answer_discovery():
    """Discovery is enabled ONLY on the narrow surface; ``/mcp`` keeps today's behaviour (the SDK's own rejection)."""
    from fastmcp import FastMCP

    from core.services.nexus_events.asgi import EventsLayer
    mcp = FastMCP("house-like")
    inner = mcp.http_app(path="/")
    layer = EventsLayer(inner)
    stack = _with_principal(layer, "external:chatgpt", "external_peer")

    async def go():
        async with inner.lifespan(inner):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=stack), base_url="http://test") as client:
                return await client.post("/", content=_body("server/discover", {}), headers=HEADERS)
    answer = _message(asyncio.run(go()))
    assert "result" not in answer and answer["error"]["code"] in (-32600, -32602)   # the SDK's own rejection, whichever transport phrasing


def test_events_methods_are_answered_on_the_surface_and_the_callback_guard_still_applies():
    listed, subscribed = run([post("events/list", {}), post("events/subscribe", {
        "name": "nexus.message.created", "arguments": {}, "ttlMs": 60000,
        "delivery": {"mode": "webhook", "url": "http://hooks.example.com/cb", "secret": "whsec_" + "QUJD" * 8}})])  # pragma: allowlist secret
    assert len(listed.json()["result"]["events"]) == 6
    assert subscribed.json()["error"]["data"]["reason"] == "https_required"


def test_discovery_is_off_by_default_because_openais_client_rejected_our_answer_as_inconsistent(caplog):
    """MEASURED 3/12-2026: with our own discover answer, OpenAI called it "inconsistent" and never reached initialize; with the SDK's
    own refusal the client falls back to initialize and works. The default surface therefore leaves discovery to the SDK, and the request
    the client sent is logged so a deliberate retry is based on what it actually asked."""
    import logging

    with caplog.at_level(logging.INFO, logger="core.services.nexus_events.asgi"):
        answer, = run([post("server/discover", {"_meta": {"io.modelcontextprotocol/protocolVersion": "2026-07-28",
                                                         "io.modelcontextprotocol/clientInfo": {"name": "openai-mcp", "version": "1"}}}, "openai-mcp-discover")])
    body = _message(answer)
    assert "result" not in body and body["error"]["code"] in (-32600, -32602)       # the SDK's own refusal, which the client handles
    assert "server/discover id='openai-mcp-discover'" in caplog.text and "2026-07-28" in caplog.text and "openai-mcp" in caplog.text
    init, = run([post("initialize", INIT)])                                         # and the classic path still announces the event capability
    assert _message(init)["result"]["capabilities"]["events"] == {}


def test_every_request_on_the_surface_is_logged_by_method_and_principal_and_never_with_its_content(caplog):
    """The access log only shows HTTP statuses, which made it impossible to see what a client did. Method, id and principal are logged;
    for tools/call the tool NAME; never arguments or results."""
    import logging

    with caplog.at_level(logging.INFO, logger="core.services.nexus_events.asgi"):
        run([_session_step([("tools/list", {}), ("events/list", {}),
                            ("tools/call", {"name": "nexus_inbox_status", "arguments": {"message_id": "SECRET-ARGUMENT-VALUE"}})])])
    lines = [r.getMessage() for r in caplog.records if r.getMessage().startswith("nexus surface:")]
    methods = [line.split("method=")[1].split(" ")[0] for line in lines]
    assert methods == ["initialize", "notifications/initialized", "tools/list", "events/list", "tools/call"]
    assert all("principal=external:chatgpt" in line for line in lines)
    assert "tool=nexus_inbox_status" in lines[-1]
    assert "SECRET-ARGUMENT-VALUE" not in caplog.text
