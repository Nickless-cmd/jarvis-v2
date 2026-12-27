"""Producer attribution for R2 warning records and the deduplicated coverage axis."""
from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)


def _resolve_surface_attribution(
    *,
    actor: str | None = None,
    session_id: str | None = None,
    origin: str | None = None,
    run_id: str | None = None,
) -> dict[str, str]:
    """Udled aktør, session, oprindelse og run_id for en gate-surface.

    Eksplicitte ikke-tomme argumenter har altid forrang. Manglende felter
    udledes fra den levende runtime-kontekst (ContextVars) — aldrig fra
    værktøjs-argumenter — så en dækningsaudit kan skelne Jarvis' egne runs,
    autonome runs, prewarm og subagenter uden reverse-queries mod ``events``.

    Kaster aldrig: enhver utilgængelig kontekst falder ærligt tilbage til
    tom streng (eller ``"unknown"`` for ``actor`` når ingen kontekst er sat).
    """
    agent_id = ""
    agent_session_id = ""
    try:
        from core.services.child_authority import current_agent_identity

        ident = current_agent_identity()
        if ident is not None:
            agent_id = str(getattr(ident, "agent_id", "") or "").strip()
            agent_session_id = str(getattr(ident, "session_id", "") or "").strip()
    except Exception as exc:  # kontekst utilgængelig ved isoleret kald
        logger.debug("r2_telemetry: child_authority utilgængelig: %s", exc)

    bus_actor_label = ""
    bus_actor_kind = ""
    try:
        from core.eventbus.context import get_actor

        bus_actor = get_actor() or {}
        pid = str(bus_actor.get("principal_id") or "").strip()
        if pid:
            bus_actor_kind = str(bus_actor.get("kind") or "external").strip() or "external"
            bus_actor_label = f"{bus_actor_kind}:{pid}"[:120]
    except Exception as exc:  # kontekst utilgængelig ved isoleret kald
        logger.debug("r2_telemetry: eventbus actor utilgængelig: %s", exc)

    ctx_run_id = ""
    ctx_origin = ""
    ctx_autonomous = False
    try:
        from core.services.run_autonomy_context import (
            current_origin,
            current_run_id,
            is_autonomous,
        )

        ctx_run_id = str(current_run_id() or "").strip()
        ctx_origin = str(current_origin() or "").strip()
        ctx_autonomous = bool(is_autonomous())
    except Exception as exc:  # kontekst utilgængelig ved isoleret kald
        logger.debug("r2_telemetry: run_autonomy_context utilgængelig: %s", exc)

    ctx_session_id = ""
    try:
        from core.identity.workspace_context import current_session_id

        ctx_session_id = str(current_session_id() or "").strip()
    except Exception as exc:  # kontekst utilgængelig ved isoleret kald
        logger.debug("r2_telemetry: workspace_context utilgængelig: %s", exc)

    prewarm = False
    try:
        from core.services.assembly_prewarm import is_prewarm_active

        prewarm = bool(is_prewarm_active())
    except Exception as exc:  # kontekst utilgængelig ved isoleret kald
        logger.debug("r2_telemetry: assembly_prewarm utilgængelig: %s", exc)

    resolved_run_id = str(run_id or "").strip() or ctx_run_id
    resolved_session_id = (
        str(session_id or "").strip()
        or ctx_session_id
        or agent_session_id
        or ("__prewarm__" if prewarm else "")
    )
    is_prewarm = prewarm or resolved_session_id == "__prewarm__"

    resolved_origin = str(origin or "").strip() or ctx_origin
    if not resolved_origin:
        if is_prewarm:
            resolved_origin = "prewarm"
        elif agent_id:
            resolved_origin = "agent"
        elif ctx_autonomous or resolved_run_id.startswith("autonomous-"):
            resolved_origin = "autonomous"
        elif bus_actor_kind:
            resolved_origin = bus_actor_kind
        elif resolved_run_id.startswith("visible-"):
            resolved_origin = "visible"

    resolved_actor = str(actor or "").strip()
    if not resolved_actor:
        if agent_id:
            resolved_actor = f"agent:{agent_id}"[:120]
        elif bus_actor_label:
            resolved_actor = bus_actor_label
        elif is_prewarm:
            resolved_actor = "prewarm"
        elif ctx_autonomous or resolved_run_id.startswith("autonomous-"):
            resolved_actor = "autonomous_jarvis"
        elif (
            resolved_run_id.startswith("visible-")
            or resolved_origin in ("interactive", "visible", "mcp")
            or (resolved_session_id and not resolved_origin)
        ):
            resolved_actor = "visible_jarvis"
        else:
            resolved_actor = "unknown"

    return {
        "actor": resolved_actor,
        "session_id": resolved_session_id,
        "origin": resolved_origin,
        "run_id": resolved_run_id,
    }


def surface_producer(surface: dict[str, Any]) -> str:
    """Return a real producer id only. Warming a prompt never displays a warning."""
    if (surface.get("origin") == "prewarm" or surface.get("actor") == "prewarm"
            or surface.get("session_id") == "__prewarm__"):
        return ""
    return str(surface.get("run_id") or "").strip()
