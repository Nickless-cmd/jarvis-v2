"""Incident registration for UI guard changes."""
from __future__ import annotations

import logging

logger = logging.getLogger(__name__)


def _registrér(aendringer: list[str], *, run_id: str) -> None:
    try:
        from core.runtime.db_central_incidents import record_central_incident

        record_central_incident(
            cluster="runtime",
            nerve="chat_surface_normalised",
            kind="jarvis_ui_repaired",
            severity="info",
            # Diagnostic details and run IDs may contain user/tool content.
            message=f"jarvis-ui normaliseret ({len(aendringer)} ændringer)",
            dedup=True,
        )
    except Exception:
        logger.debug("jarvis_ui_guard: kunne ikke registrere hændelse")


