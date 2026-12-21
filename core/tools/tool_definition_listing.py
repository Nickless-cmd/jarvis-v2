"""Tool definition listing, extracted from simple_tools for modular registration."""
from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)

def get_tool_definitions(
    role: str | None = None, scope: str | None = None,
) -> list[dict[str, Any]]:
    """Return Ollama-compatible tool definitions, filtered by role + scope.

    role: owner|member|guest|"" — owner/unbound get everything (non-chat);
    members/guests get OWNER_ONLY_TOOLS stripped. If not passed, reads
    current_role() from the workspace_context ContextVar.

    scope: "chat" → samtale-allowlist (web/data/vision + hukommelse + selv-
    indsigt; owner får ekstra fil-læsning). If not passed, reads
    current_tool_scope() from the tool_scoping ContextVar (sat ved request-
    entry, fx af /chat/stream/v2 for jarvis-desk). Filtreringspolitikken bor
    i core.tools.tool_scoping.
    """
    from core.tools.tool_scoping import (
        filter_tool_definitions, current_tool_scope,
    )

    effective_role = role
    if effective_role is None:
        try:
            # effective_role() eleverer til 'owner' hvis sessionen har en aktiv
            # TOTP-override (§6.0) + fornyer 5-min-vinduet (aktivitet, §9).
            from core.identity.workspace_context import effective_role as _eff_role
            effective_role = _eff_role()
        except Exception:
            # Unknown authority must not expand the advertised catalog to owner.
            logger.warning(
                "simple_tools: rolle-opslag kastede i get_tool_definitions — behandler som guest (fail-closed)",
                exc_info=True,
            )
            effective_role = "guest"

    effective_scope = scope if scope is not None else current_tool_scope()
    if effective_scope in {"chat", "code"} and not effective_role:
        effective_role = "guest"

    from core.tools.simple_tools import TOOL_DEFINITIONS
    from core.tools.routine_readonly_tool import DEFINITION, enabled as routine_pilot_enabled
    definitions = TOOL_DEFINITIONS
    if effective_role == 'owner' and effective_scope == 'chat':
        from core.services.routine_pause_run_scope import enabled as pause_enabled
        from core.tools.routine_pause_producer import DEFINITION as PAUSE_DEFINITION
        if pause_enabled():
            definitions = [*definitions, PAUSE_DEFINITION]
    if effective_role == 'owner' and effective_scope in {'chat', 'code'}:
        from core.tools.routine_rename_tool import DEFINITION as RENAME_DEFINITION
        definitions = [*definitions, RENAME_DEFINITION]
    if effective_role == 'owner' and routine_pilot_enabled():
        from core.services.tool_client_projection import _enabled as projection_enabled
        if effective_scope == 'chat' or (effective_scope == 'code' and projection_enabled()):
            definitions = [*definitions, DEFINITION]
    ud = filter_tool_definitions(
        definitions,
        role=(effective_role or ""),
        scope=(effective_scope or ""),
    )

    # K4: et NYT godkendelses-vaerktoej maa ikke rulles ud foer den
    # invokations-bundne bro er aktiv. De nitten der allerede lever paa den
    # gamle inline-sti staar navngivet i gaten og roeres ikke — at tage `bash`
    # og `write_file` fra ham ville vaere langt vaerre end den gaeld de udgoer.
    # Fail-open: kan gaten ikke afgoere noget, annonceres vaerktoejet.
    try:
        from core.tools.approval_rollout_gate import may_advertise
        beholdt = []
        for d in ud:
            navn = str(d.get("function", {}).get("name") or "")
            ok, grund = may_advertise(navn)
            if ok:
                beholdt.append(d)
            else:
                logger.warning("K4: %s annonceres ikke — %s", navn, grund)
        ud = beholdt
    except Exception:
        logger.warning("K4: udrulnings-gaten kunne ikke koere — alt annonceres",
                       exc_info=True)
    from core.tools.operational_core_tools import validate_operational_definitions
    return validate_operational_definitions(
        ud, role=effective_role or "", scope=effective_scope or "",
    )
