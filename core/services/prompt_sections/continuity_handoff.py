"""Continuity-v1 inkrement 4: kontinuitets-projektionen som en prompt-sektion (spec §8, §11).

«New behavior starts disabled.» Sektionen er bag flaget ``continuity_handoff_enabled`` (default
FRA), registreret i ``central_governance``. Er flaget slukket, sker der INGEN I/O og prompten er
uændret — byte for byte.

Sektionen LÆSER kun: findes ``continuity.db`` ikke, returneres None, og filen oprettes aldrig af en
læsning. Publikummet er altid destinationen ``provider`` (en prompt forlader maskinen): kun delte
fakta når modellen, uanset ejer og mode. Sektionen står i den dynamiske hale, så den stabile
prompt-præfiks (og dermed cachen) ikke ændres.
"""
from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

FLAG = "continuity_handoff_enabled"
DB_NAME = "continuity.db"

#: Prøve-krog: tests (og en senere kobling) kan levere et lager. None = standardstien.
_store_factory: Callable[[], Any] | None = None
_cached: dict[str, Any] = {}


def is_enabled() -> bool:
    try:
        from core.runtime.db_core import get_runtime_state_value

        value = get_runtime_state_value(FLAG, False)
        return bool(value) if value is not None else False
    except Exception:  # flaget kan ikke læses: slukket er den sikre standard
        return False


def _now() -> datetime:
    return datetime.now(UTC)


def _audience() -> Any:
    """Publikum for en prompt: altid destination ``provider``; ejer/workspace/mode fra konteksten."""
    from core.identity.workspace_context import current_user_id, current_workspace_name
    from core.services.continuity_records import Audience
    from core.tools.tool_scoping import current_tool_scope

    scope = str(current_tool_scope() or "")
    return Audience(
        owner_id=str(current_user_id() or "").strip(), workspace=str(current_workspace_name() or "").strip(),
        mode="code" if scope == "code" else "chat", destination="provider",
    )


def _store() -> Any | None:
    if _store_factory is not None:
        return _store_factory()
    from core.runtime import state_store
    from core.services.continuity_store import ContinuityStore

    path = Path(state_store._STATE_DIR) / DB_NAME
    if not path.exists():
        return None  # en læsning opretter aldrig filen den læser
    if "store" not in _cached or _cached.get("path") != str(path):
        _cached.update(store=ContinuityStore(path, clock=_now), path=str(path))
    return _cached["store"]


def build_continuity_handoff_section(user_message: str, *, partition: str = "shared") -> str | None:
    """Kontinuitets-blokken til modellen, eller None. Self-safe: en fejl her må aldrig vælte en prompt."""
    if not is_enabled():
        return None  # ingen I/O, ingen ændring
    try:
        from core.services.continuity_handoff import build_projection, classify_question, render_block
        from core.services.continuity_views import authorized_view_current

        store = _store()
        if store is None:
            return None
        view = authorized_view_current(store, partition, _audience())
        projection = build_projection(view, kind=classify_question(user_message), now=_now())
        return render_block(projection) if projection is not None else None
    except Exception:  # en prompt-sektion må aldrig kunne vælte selve prompten; udeladt er den sikre afvigelse
        logger.debug("continuity handoff: sektionen udeladt efter en fejl", exc_info=True)
        return None
