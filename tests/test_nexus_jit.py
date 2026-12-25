"""Jarvis' EGEN vej ind i Nexus — serverside, kortlivet, uden Bjoerns maskine.

Tre ting maales her, og de er tre forskellige loefter:

1. Et JIT-token mintes kun for husets INTERNE principaler. `external:chatgpt`
   og `external:claude` har deres egen vej gennem tunnelen og maa ikke kunne
   faa et token her (maalt 3/12-2026: den foerste guard slap dem igennem,
   fordi `resolve_principal` falder tilbage til den eksterne kontrakt).
2. Fladen accepterer JIT-claimet for den principal det blev mintet til — og
   AFVISER ejerens langlivede token, praecis som foer.
3. `mcp_auth` kan miente et friskt token per kald, saa loopback-forbindelsen
   ikke baerer en langlivet hemmelighed.
"""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

import httpx
import pytest

from apps.api.jarvis_api import nexus_surface
from core.services import mcp_auth, nexus_jit

sys.path.insert(0, str(Path(__file__).resolve().parent))
from nexus_events_support import isolated_state  # noqa: E402,F401

HEADERS = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}
# `initialize` er det ene kald der ikke kraever en session paa forhaand — saa
# testen maaler guarden, ikke FastMCP's session-haandtering.
BODY = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                   "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                              "clientInfo": {"name": "t", "version": "0"}}})


def _with_principal(app, uid, role, bearer=""):
    """Sæt principalen paa scopet som auth-laget gør, og baer en bearer hvis givet."""

    async def wrapped(scope, receive, send):
        if scope["type"] == "http":
            scope.setdefault("state", {}).update(jarvis_user_id=uid, jarvis_role=role)
            if bearer:
                scope.setdefault("headers", []).append((b"authorization", f"Bearer {bearer}".encode()))
        await app(scope, receive, send)

    wrapped.lifespan = app.lifespan
    return wrapped


def _message(response):
    """`initialize` svarer som SSE — tag `data:`-linjen, ellers rå JSON."""
    text = response.text
    if "text/event-stream" in response.headers.get("content-type", ""):
        text = next(line[5:].strip() for line in text.splitlines() if line.startswith("data:"))
    return json.loads(text)


def _call(uid, role, bearer=""):
    app = nexus_surface.create_nexus_app()
    stack = _with_principal(app, uid, role, bearer)

    async def go():
        async with app.lifespan(app):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=stack), base_url="http://t") as c:
                return await c.post("/", content=BODY, headers=HEADERS)

    return asyncio.run(go())


# ------------------------------------------------------------------ who may mint

def test_only_the_houses_own_principal_can_mint_a_jit_token(isolated_state):
    assert nexus_jit.mint("jarvis"), "ejeren skal kunne faa et token"
    for ekstern in ("external:chatgpt", "external:claude", "ukendt-uid", ""):
        assert nexus_jit.mint(ekstern) == "", f"{ekstern!r} maa ikke faa et JIT-token"


def test_a_minted_token_carries_the_jit_claim_and_a_short_ttl(isolated_state):
    from core.runtime.jarvisx_auth import verify_token

    claims = verify_token(nexus_jit.mint("jarvis", ttl_seconds=60), allow_service_principal=True)
    assert claims["sub"] == "jarvis"
    assert nexus_jit.is_jit_claims(claims)
    assert claims["exp"] - claims["iat"] == 60


def test_the_jit_cache_reuses_a_live_token(isolated_state):
    first = nexus_jit.mint("jarvis", ttl_seconds=300)
    second = nexus_jit.mint("jarvis", ttl_seconds=300)
    assert first == second, "et levende token skal genbruges, ikke signeres igen per kald"


# --------------------------------------------------------------- who may reach

def test_the_surface_accepts_a_jit_token_for_the_principal_it_was_minted_for(isolated_state):
    token = nexus_jit.mint("jarvis")
    response = _call("jarvis", "owner", bearer=token)
    assert response.status_code == 200, response.text
    assert "result" in _message(response)


def test_the_owners_long_lived_token_is_still_refused(isolated_state):
    """Uden `nexus_jit`-claimet er det ejerens almindelige token — og det hoerer ikke paa fladen."""
    from core.runtime.jarvisx_auth import issue_token

    langlivet = issue_token(user_id="jarvis", role="owner", ttl_days=30)["token"]
    response = _call("jarvis", "owner", bearer=langlivet)
    assert response.status_code == 403
    assert response.json()["error"] == "forbidden"


def test_a_jit_token_for_one_principal_cannot_stand_in_for_another(isolated_state):
    """`sub` skal matche den uid auth-laget resolvet."""
    token = nexus_jit.mint("jarvis")
    response = _call("en-anden", "owner", bearer=token)
    assert response.status_code == 403


# ------------------------------------------------------------- mcp_auth wiring

def test_mcp_auth_mints_a_jit_token_for_a_jit_auth_block(isolated_state):
    headers = mcp_auth.resolve_headers("jarvis-nexus", {"auth": {"type": "jit", "principal": "jarvis"}})
    assert headers["Authorization"].startswith("Bearer ")
    from core.runtime.jarvisx_auth import verify_token

    claims = verify_token(headers["Authorization"], allow_service_principal=True)
    assert nexus_jit.is_jit_claims(claims) and claims["sub"] == "jarvis"


def test_mcp_auth_gives_no_bearer_when_no_internal_principal_can_mint(isolated_state):
    headers = mcp_auth.resolve_headers("x", {"auth": {"type": "jit", "principal": "external:chatgpt"}})
    assert "Authorization" not in headers


# ------------------------------------------- the real client sequence over HTTP

def _client_sequence(uid, role, bearer, *, mcp_session_header=False):
    """Præcis `MCPClient`s kald: initialize, notification, tools/list som SEPARATE
    POSTs uden at bære et `Mcp-Session-Id` videre (`core/services/mcp_client.py`).

    Målt 4/12-2026: det er DEN sekvens, in-process-testen ikke kører, og den giver
    `tools/list` -> tom liste mod en stateful FastMCP-flade.
    """
    app = nexus_surface.create_nexus_app()
    stack = _with_principal(app, uid, role, bearer)

    async def go():
        async with app.lifespan(app):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=stack), base_url="http://t") as c:
                init = await c.post("/", content=BODY, headers=HEADERS)
                headers = dict(HEADERS)
                if mcp_session_header and init.headers.get("mcp-session-id"):
                    headers["mcp-session-id"] = init.headers["mcp-session-id"]
                await c.post("/", content=json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}), headers=headers)
                return init, await c.post("/", content=json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}), headers=headers)

    return asyncio.run(go())


def test_a_sessionless_client_is_refused_by_the_stateful_surface(isolated_state):
    """Pinner ÅRSAGEN til `værktøjer: 0`: uden `Mcp-Session-Id` er `tools/list` en 400."""
    _init, listing = _client_sequence("jarvis", "owner", nexus_jit.mint("jarvis"))
    assert listing.status_code == 400 and "session" in listing.text.lower()


def test_jarvis_jit_lists_all_14_nexus_tools_over_http_with_the_session_carried(isolated_state):
    """JIT-token + HTTP + session bæret videre -> alle 14 værktøjer for `jarvis`."""
    _init, listing = _client_sequence("jarvis", "owner", nexus_jit.mint("jarvis"), mcp_session_header=True)
    assert listing.status_code == 200, listing.text
    body = _message(listing)
    assert "error" not in body, body
    assert sorted(t["name"] for t in body["result"]["tools"]) == sorted(nexus_surface.NEXUS_TOOLS)


def test_the_real_mcpclient_lists_14_tools_from_a_live_http_server_with_a_jit_token(isolated_state, monkeypatch):
    """Ægte socket + ægte `MCPClient` + JIT-auth fra registerets `auth`-blok — ikke ASGITransport.

    Det er chat modes faktiske vej. Principalen sættes af en wrapper (auth-laget
    er ikke under test), men bearer'en er ægte og guarden verificerer den selv.
    """
    import socket
    import threading
    import time

    import uvicorn

    from core.services import mcp_trust
    from core.services.mcp_client import MCPClient

    app = nexus_surface.create_nexus_app()
    stack = _with_principal(app, "jarvis", "owner")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(stack, host="127.0.0.1", port=port, log_level="warning", lifespan="on", log_config=None))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        for _ in range(100):
            if server.started:
                break
            time.sleep(0.05)
        assert server.started, "uvicorn startede ikke"
        monkeypatch.setattr(mcp_trust, "is_allowlisted", lambda name: True)
        monkeypatch.setattr(mcp_trust, "check_pin_http", lambda name, url: (True, ""))
        client = MCPClient("jarvis-nexus", {"url": f"http://127.0.0.1:{port}/", "transport": "http",
                                             "auth": {"type": "jit", "principal": "jarvis", "ttl_seconds": 120}})
        assert client.connect(), client.connect_error
        assert sorted(t["name"] for t in client.tools) == sorted(nexus_surface.NEXUS_TOOLS)
        client.disconnect()
    finally:
        server.should_exit = True
        thread.join(timeout=5)
