"""Chat Mode B+: eksekveringsgrænsen for modellens Chat-scope.

Chat har sand, read-only kapabilitet: ingen shell, ingen mutation af kode eller
system, ingen arbejdsdispatch. Kataloget (``tool_scoping.CHAT_MODE_*``) skjuler
schemas — men for ejeren er ``is_tool_allowed`` en åben port, så et hentet,
huskeligt eller injiceret værktøjsnavn kunne stadig udføres. Denne port lukker
det på selve eksekveringsvejen, og kun når scope er ``chat``.

Ejerens egen autentificerede kontrolkanal (Desk's bash_session, operator-UI) og
Code Mode er uberørte: porten er en ren no-op for ethvert andet scope end
``chat``, og for systemets egne interne kald (``internal=True`` håndteres af
kalderen før porten).
"""
from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)

# MCP i Chat: status/liste er læsning. `call` er kun åben mod servere hvis
# værktøjer er Chat-sikre samtale-/domæneflader (Nexus: læsning + forslag).
# `allow`/`revoke` er ejerens tillidskanal og hører ikke til modellens scope.
CHAT_MCP_CALL_SERVERS: frozenset[str] = frozenset({"jarvis-nexus"})
CHAT_MCP_ACTIONS: frozenset[str] = frozenset({"status", "tools", "call"})


def _scope() -> str:
    try:
        from core.tools.tool_scoping import current_tool_scope

        return str(current_tool_scope() or "").strip().lower()
    except Exception:
        logger.warning("chat_scope_gate: scope kunne ikke læses — ingen afvisning", exc_info=True)
        return ""


def _role() -> str:
    # Ingen fallback til "": allowed_tool_names tæller en tom rolle som OWNER, så
    # en slugt fejl ville UDVIDE kataloget. Lad fejlen gå videre til
    # chat_scope_afvisning's katalog-try, der afviser (fail-closed).
    from core.identity.workspace_context import effective_role

    return str(effective_role() or "").strip().lower()


def _afvist(name: str, grund: str) -> dict[str, Any]:
    return {
        "status": "error",
        "error": "tool_not_in_chat_scope",
        "detail": grund,
        "tool": name,
        "hint": "Chat Mode er read-only research og samtale. Kørsel, ændringer og "
                "arbejdsdispatch hører til code mode.",
    }


def chat_scope_afvisning(name: str, arguments: dict[str, Any] | None) -> dict[str, Any] | None:
    """Returnér et afvisnings-resultat hvis kaldet ligger uden for B+-Chat, ellers None."""
    if _scope() != "chat":
        return None
    from core.tools.tool_scoping import (
        CHAT_SENSE_TOOLS,
        allowed_tool_names,
        is_chat_forbidden_tool,
    )

    if is_chat_forbidden_tool(name):
        return _afvist(name, f"'{name}' er shell, mutation eller arbejdsdispatch og findes ikke i Chat Mode.")
    try:
        role = _role()
        if name in CHAT_SENSE_TOOLS:
            from core.tools.native_tool_gate import is_disabled

            if is_disabled(name):
                return _afvist(name, "Værktøjet er låst af ejeren.")
        tilladt = allowed_tool_names(role=role, scope="chat", all_names={name})
        if name not in tilladt and role == "owner":
            from core.services.routine_visible_fence import chat_routine_read_or_archive_allowed

            if chat_routine_read_or_archive_allowed(name, arguments or {}):
                return None
    except Exception:
        # Fail-closed i Chat: kan kataloget ikke afgøres, udføres et ukendt navn ikke.
        logger.warning("chat_scope_gate: katalog-opslag fejlede for %r — afviser", name, exc_info=True)
        return _afvist(name, "Chat-kataloget kunne ikke afgøres; værktøjet udføres ikke.")
    if name not in tilladt:
        return _afvist(name, f"'{name}' er ikke i Chat Mode's værktøjskatalog.")
    if name == "mcp":
        return _mcp_afvisning(arguments or {})
    return None


def _mcp_afvisning(args: dict[str, Any]) -> dict[str, Any] | None:
    handling = str(args.get("action") or "status").strip().lower()
    if handling not in CHAT_MCP_ACTIONS:
        return _afvist("mcp", f"mcp action '{handling}' (godkend/tilbagekald/ukendt) er ejerens tillidskanal, ikke Chat-scope.")
    if handling == "call":
        server = str(args.get("server") or "").strip().lower()
        if server not in CHAT_MCP_CALL_SERVERS:
            return _afvist("mcp", f"mcp call mod server '{server or '?'}' er ikke åben i Chat; brug det dedikerede værktøj eller code mode.")
    return None


__all__ = ["chat_scope_afvisning", "CHAT_MCP_CALL_SERVERS", "CHAT_MCP_ACTIONS"]
