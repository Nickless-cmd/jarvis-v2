"""Rewrite the bare `/mcp` path to `/mcp/` before routing.

WHY THIS EXISTS (3/12-2026, measured on the real app)
claude.ai's connector posts to the configured MCP URL with the trailing slash
stripped. Starlette's ``Mount("/mcp")`` does not match the bare path: the
request fell through to the ``StaticFiles`` mount at ``/`` and came back
``405`` on POST and ``404`` on GET, while ``/mcp/`` answered 200 with the same
token. A redirect would not do, because the connector does not have to follow
one for a POST — so the path is rewritten ahead of the router instead.

Only the exact path is touched. `/mcp/`, `/mcp/messages` and every other route
pass through unchanged.
"""

from __future__ import annotations

from typing import Any, Callable

_MCP_PATH = "/mcp"
_MCP_PATH_SLASH = "/mcp/"


class McpSlashRewrite:
    """ASGI middleware: ``/mcp`` becomes ``/mcp/``; nothing else is touched."""

    def __init__(self, app: Callable[..., Any]) -> None:
        self.app = app

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope["type"] == "http" and scope.get("path") == _MCP_PATH:
            scope = dict(scope, path=_MCP_PATH_SLASH)
        await self.app(scope, receive, send)
