"""Public tool dispatch entrypoints; registry and permission behavior are unchanged."""
from __future__ import annotations
from typing import Any

def execute_tool(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """Execute a tool call — Tools-cluster (Den Intelligente Central, Phase 1).

    Tynd wrapper: kører den uændrede tool-dispatch (_impl) og observerer ALT-udfaldet ved
    chokepunktet — OGSÅ de tidlige returns (ukendt tool / auth-nægtet / untrusted workspace),
    som er de vigtigste fejl-cases. Tagger native vs operator + chat/code-scope + rolle +
    session + status/error → debugging af "fejl ude af huset": når en bruger melder en fejl
    ser vi PRÆCIST hvilket operator-/chat-tool i hvilken session der fejlede. Self-safe.
    Konsolidering 20→1 = Phase 2 (på forbrugs/overlap-trace-dataen)."""
    # Udskilt efter Boy Scout-reglen: filen er over 2.000 linjer. Gatewayen
    # ejer schema-preflight, lifecycle-hooks og den ydre observation.
    from core.tools import simple_tools as registry

    from core.tools.tool_execution_gateway import execute_tool_call

    return execute_tool_call(
        name,
        arguments,
        execute=lambda: registry._execute_tool_impl(name, arguments),
        internal=registry.er_internt_kald(),
    )

def execute_tool_force(
    name: str, arguments: dict[str, Any], *, owner_approved: bool = False,
) -> dict[str, Any]:
    """Execute tool bypassing approval checks. Only call for user-approved requests.

    ``owner_approved`` betyder «et menneske har set PRAECIS dette kald og sagt
    ja». Kun ``resolve_pending_approval`` saetter det. Autonome runs kalder
    ogsaa herind (``simple_tool_executor``, force=True) men UDEN flaget, og de
    skal blive ved med at ramme den destruktive gate.

    Markoeren baeres i en ContextVar, ikke i ``arguments`` — modellen skriver
    selv argumenterne og kunne ellers sende sin egen godkendelse med. Se
    ``core.tools.owner_approval``.
    """
    from core.tools import simple_tools as registry

    from core.tools.owner_approval import ejer_godkendt_kald
    from core.tools.tool_execution_gateway import execute_force_tool_call

    def _execute() -> dict[str, Any]:
        if owner_approved:
            with ejer_godkendt_kald():
                return registry._execute_tool_force_impl(name, arguments)
        return registry._execute_tool_force_impl(name, arguments)

    return execute_force_tool_call(
        name,
        arguments,
        execute=_execute,
        internal=registry.er_internt_kald(),
    )
