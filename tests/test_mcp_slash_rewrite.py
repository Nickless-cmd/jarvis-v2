"""`/mcp` without a trailing slash must reach the MCP surface.

WHY THIS TEST EXISTS (3/12-2026)
claude.ai's connector stripped the trailing slash and got ``405 Method Not
Allowed`` — Starlette's ``Mount("/mcp")`` does not match the bare path, so the
request fell through to the ``StaticFiles`` mount at ``/``. Measured on the
real app: ``POST /mcp`` → 405, ``POST /mcp/`` → 200 with the same token.
"""

from __future__ import annotations

import pytest

from apps.api.jarvis_api.mcp_slash_rewrite import McpSlashRewrite


class _Optager:
    """Records the path the inner app was handed."""

    def __init__(self) -> None:
        self.stier: list[str] = []

    async def __call__(self, scope, receive, send) -> None:
        self.stier.append(scope["path"])


def _koer(sti: str, metode: str = "POST") -> str:
    indre = _Optager()
    app = McpSlashRewrite(indre)
    scope = {"type": "http", "path": sti, "method": metode, "headers": []}
    import asyncio

    asyncio.run(app(scope, None, None))
    return indre.stier[0]


def test_bare_mcp_rewrites_to_slash() -> None:
    assert _koer("/mcp") == "/mcp/"


def test_mcp_med_slash_er_uaendret() -> None:
    assert _koer("/mcp/") == "/mcp/"


@pytest.mark.parametrize("sti", ["/mcp/messages", "/mcp/events/x", "/mc", "/nexus"])
def test_andre_stier_roeres_ikke(sti: str) -> None:
    assert _koer(sti) == sti


def test_lifespan_gaar_urоert_igennem() -> None:
    """A non-HTTP scope must not be rewritten or crashed."""
    indre = _Optager()
    app = McpSlashRewrite(indre)
    import asyncio

    asyncio.run(app({"type": "lifespan", "path": "/mcp"}, None, None))
    assert indre.stier == ["/mcp"]
