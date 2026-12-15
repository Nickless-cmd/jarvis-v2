"""One bounded, client-reported degradation at an active run checkpoint.

This process-local contact never waits for a client. A missing, late, foreign,
or cross-process report is unknown, not evidence of failure.
"""

NOTICE = '\n\nFladen kunne ikke tegnes i den tilsluttede klient.'
ACTIVE_UNKNOWN = '\n\nFladens visning kan ikke bekræftes.'


def active_render_notice(run, turn) -> str:
    from core.services.flade_render_ack_state import RunScope, enabled
    if not enabled() or not getattr(turn, 'render_surface_ids', None):
        return ''
    try:
        from core.identity.workspace_context import current_workspace_name
        from core.services.flade_ack_connections import connections
        scope = RunScope(str(run.user_id or ''), str(current_workspace_name() or ''),
                         str(run.session_id or ''), str(run.run_id or ''))
        surface_id = connections.consume_failure(scope, turn.render_surface_ids, final=True)
        if surface_id:
            # The ACK's authority may change before stream delivery or the
            # later generic append. Until both paths are generation-fenced,
            # no surface-derived facts may be copied into this run.
            return ACTIVE_UNKNOWN
    except Exception:
        # Absence of scoped evidence never becomes a failure claim.
        pass
    return ''


def note_released_surfaces(run_id: str, turn, text: str, surfaces) -> None:
    """Keep only bounded, deterministic fallback derived from the exact gate span."""
    if not surfaces:
        return
    try:
        ids = getattr(turn, 'render_surface_ids', None)
        fallbacks = getattr(turn, 'render_surface_fallbacks', None)
        if not isinstance(ids, set) or not isinstance(fallbacks, dict):
            return
        from core.services.flade_semantic_fallback import semantic_fallback
        from core.services.flade_surface_provenance import provenance
        for surface in surfaces:
            ids.add(surface.surface_id)
            source = text[surface.start:surface.end]
            provenance.remember(run_id, surface.surface_id, source)
            facts = semantic_fallback(source)
            if facts:
                fallbacks[surface.surface_id] = facts
    except Exception:
        # Optional evidence must never alter or interrupt the delivery stream.
        return
