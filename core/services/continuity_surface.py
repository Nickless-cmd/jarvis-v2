"""Continuity-v1 inkrement 5: Centralens flade for kontinuitet (owner-view, skrivebeskyttet).

Tynd limning mellem driftens lager og ``centralen_overview``. Den åbner kun et lager der FINDES (en læsning
opretter aldrig filen den læser) og svarer ellers ``not_started``. Jobbets hjerteslag læses fra samme lager;
uden et hjerteslag står levering og job som umålt.
"""
from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

DB_NAME = "continuity.db"


def build_continuity_surface(*, now: datetime | None = None) -> dict[str, Any]:
    """Kontinuitetsoverblikket PLUS ``ttft`` (TTFT-målingen, jarvis-ttft-20261230): ejerens egne tidslinjer, nyeste først.

    ``ttft`` følger med OGSÅ når kontinuitetslageret ikke findes: målingen er uafhængig af det, og en klient der skal afvise aktivering mod en gammel
    server læser netop nøglen."""
    out = _continuity_overview(now=now)
    try:
        from core.identity.workspace_context import current_user_id, current_workspace_name
        from core.services import turn_timeline
        out["ttft"] = turn_timeline.read_ttft(str(current_user_id() or "").strip(), str(current_workspace_name() or "").strip())
    except Exception as exc:  # målingens fejl må aldrig vælte overblikket; den står som status
        out["ttft"] = {"version": 1, "enabled": False, "lost": 0, "reports": [], "status": "unavailable", "reason": type(exc).__name__}
    return out


def _continuity_overview(*, now: datetime | None = None) -> dict[str, Any]:
    try:
        from core.identity.workspace_context import current_user_id, current_workspace_name
        from core.runtime import state_store
        from core.services.continuity_overview import centralen_overview
        from core.services.continuity_records import Audience
        from core.services.continuity_runtime_status import RuntimeStatus
        from core.services.continuity_store import ContinuityStore
        from core.services.continuity_switches import Switches

        clock = (lambda: now) if now is not None else (lambda: datetime.now(UTC))
        path = Path(state_store._STATE_DIR) / DB_NAME
        if not path.exists():
            return {"status": "not_started", "reason": "no_store"}
        store = ContinuityStore(path, clock=clock)
        audience = Audience(
            owner_id=str(current_user_id() or "").strip(), workspace=str(current_workspace_name() or "").strip(),
            mode="chat", destination="local",
        )
        runtime = RuntimeStatus(store, clock=clock, create=False).read()  # jobbets hjerteslag; None = jobbet har aldrig kørt
        from core.services import turn_timeline
        return centralen_overview(store, Switches(store, clock=clock), audience, ingestor=None, now=clock(),
                                  runtime=runtime, turn_reports=turn_timeline.turn_reports(audience.owner_id, audience.workspace))
    except Exception as exc:  # fladen må aldrig vælte Centralen; fejlen står som status, ikke som tomhed
        return {"status": "unavailable", "reason": type(exc).__name__}
