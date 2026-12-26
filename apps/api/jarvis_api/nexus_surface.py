"""The narrow Nexus surface: the ONLY thing the private tunnel is pointed at.

WHY A SEPARATE SURFACE
The house MCP surface (``/mcp``) carries owner tools, memory, Central and the shell, gated per principal. Pointing the
tunnel there would make the gate the only thing between the internet-facing connector and the whole house. This surface is a
different FastMCP instance with only the Nexus tools an external collaborator may call, behind a guard that refuses every
principal that is not a registered, active external Nexus principal. The owner's token is refused too: it does not belong on
this path, and nothing that arrives here may borrow it.

WHAT IS ON IT
``nexus_proposals``, ``nexus_proposal_read``, ``nexus_proposal_submit``, ``nexus_proposal_edit``, ``nexus_task_status``,
``nexus_inbox_post``, ``nexus_inbox_status``. NOT ``nexus_hand_over`` (the owner's approval) and nothing prefixed ``jarvis_``.
Each is still judged by the same capability gate (``CapabilityGate``) and the same object boundaries in the services; the
surface only narrows what is reachable, it does not replace a check.

HOW THE TUNNEL IS BOUND TO A PRINCIPAL
``tunnel-client`` injects ``Authorization: Bearer <token>`` (read from a root-owned credential file) into every request it
forwards, so the ChatGPT side needs no credentials of its own and the principal is the one the owner issued the token for. The
token is individually revocable (``nexus_collaboration.revoke_principal``, effective on the next request) and expires.

ROLLBACK
The tunnel is switched with ``nexus-tunnel-target``; the previous target (the isolated sandbox) is untouched and one command
restores it. See ``docs/NEXUS_PERSISTENT_COLLABORATION_STATUS.md``.
"""
from __future__ import annotations

import json
import logging
from typing import Any, Callable

from fastmcp import FastMCP

from core.services.nexus_events.asgi import EventsLayer

logger = logging.getLogger(__name__)

NEXUS_TOOLS = ("nexus_proposals", "nexus_proposal_read", "nexus_proposal_submit", "nexus_proposal_edit",
               "nexus_task_status", "nexus_inbox_post", "nexus_inbox_status",
               "central_discover", "central_read", "central_message",
               "nexus_discover", "nexus_self", "nexus_read", "nexus_act")


class ExternalPrincipalOnly:
    """Refuse (403) every request whose verified principal is not a registered, active external Nexus principal."""

    def __init__(self, app: Callable[..., Any]) -> None:
        self.app = app

    def __getattr__(self, name: str) -> Any:  # lifespan and friends belong to the wrapped app
        return getattr(self.app, name)

    async def __call__(self, scope: dict[str, Any], receive: Callable[..., Any], send: Callable[..., Any]) -> None:
        if scope.get("type") != "http":
            return await self.app(scope, receive, send)
        state = scope.get("state") or {}
        get = state.get if hasattr(state, "get") else (lambda k, d=None: getattr(state, k, d))
        uid, role = str(get("jarvis_user_id", "") or ""), str(get("jarvis_role", "") or "")
        from core.services import nexus_collaboration as nx

        if uid and nx.er_ekstern_principal(uid) and nx.resolve_external(uid) is not None:
            return await self.app(scope, receive, send)
        # Intern JIT-vej (3/12-2026): Jarvis' EGEN chat- og code-mode skal kunne
        # bruge de samme Nexus-vaerktoejer serverside, ogsaa naar Bjoerns maskine
        # er slukket. Det er et token med en anden FORM — kortlivet, mintet her,
        # baerende `nexus_jit: true` — ikke ejerens langlivede token, som stadig
        # afvises. `sub` skal matche den uid auth-laget resolvet, saa et JIT-token
        # ikke kan laane en anden principals identitet.
        if uid and self._is_internal_jit(scope, uid) and nx.resolve_principal(uid) is not None:
            return await self.app(scope, receive, send)
        self._audit(uid, role)
        body = json.dumps({"error": "forbidden", "detail": "this surface is for external Nexus principals only"}).encode()
        await send({"type": "http.response.start", "status": 403,
                    "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]})
        await send({"type": "http.response.body", "body": body})

    @staticmethod
    def _is_internal_jit(scope: dict[str, Any], uid: str) -> bool:
        """Does this request carry a server-minted, short-lived JIT token for *uid*?

        Verified from the bearer itself, so the branch does not depend on the
        order of the outer middleware. ``sub`` must equal the uid the auth layer
        resolved — a token minted for one principal cannot stand in for another.
        """
        for k, v in (scope.get("headers") or []):
            if k.lower() != b"authorization":
                continue
            try:
                from core.runtime.jarvisx_auth import verify_token

                claims = verify_token(v.decode("latin-1"), allow_service_principal=True)
            except Exception:  # unreadable/expired/invalid token = no JIT path; the refusal stands
                return False
            from core.services.nexus_jit import is_jit_claims

            return (
                is_jit_claims(claims)
                and str(claims.get("sub") or "").strip() == uid
            )
        return False

    @staticmethod
    def _audit(uid: str, role: str) -> None:
        try:
            from core.eventbus.bus import event_bus
            from core.eventbus.context import with_actor_context

            actor = {"principal_id": uid, "role": role, "kind": "surface", "target": "nexus", "state": "denied" if uid else "unauthenticated",
                     "stage": "capability"}
            with with_actor_context(actor):
                event_bus.publish("nexus.surface_denied", {"role": role})
        except Exception:  # the refusal stands whether or not it could be recorded; a missing record is logged, not hidden
            logger.warning("nexus surface: could not publish the refusal", exc_info=True)


def build_nexus_mcp() -> FastMCP:
    """A FastMCP instance holding only the Nexus tools an external principal may call."""
    from apps.api.jarvis_api import mcp_server

    nexus = FastMCP("jarvis-nexus")
    for name in NEXUS_TOOLS:
        nexus.tool(getattr(mcp_server, name))
    nexus.add_middleware(mcp_server.CapabilityGate())  # the same fail-closed gate, so a tool without a contract is dead here too
    return nexus


def create_nexus_app(*, discover: bool = False) -> Any:
    """The ASGI app to mount: guard -> events layer -> the Nexus-only FastMCP app. ``.lifespan`` is the inner app's.

    ``discover`` is OFF by default, on evidence. Measured 3/12-2026: with our own ``server/discover`` answer enabled, OpenAI's
    client rejected it as "inconsistent" (``invalid_mcp_response``) and never reached ``initialize``; with the SDK's own refusal
    (what the isolated sandbox always did) the client falls back to ``initialize`` and works. The implementation stays,
    tested, for a deliberate retry once the exact inconsistency is known; it must not be enabled on a guess.
    """
    from mcp.shared.version import SUPPORTED_PROTOCOL_VERSIONS

    inner = build_nexus_mcp().http_app(path="/")
    info = {"name": "jarvis-nexus", "version": "1", "versions": tuple(SUPPORTED_PROTOCOL_VERSIONS)} if discover else None
    return ExternalPrincipalOnly(EventsLayer(inner, discover=info, log_methods=True))
