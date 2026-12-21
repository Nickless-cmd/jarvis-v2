"""Canonical inbox registration: verified source occurrence, exact home, no starts.

Unbound legacy/unknown inputs park for authorized review. Source text and an
address are never wake authority. The existing inbox waker owns admission.
"""
from __future__ import annotations

import logging
import re
from typing import Any

logger = logging.getLogger(__name__)

KILDETYPE = "vaekning"

# Compatibility classification only; a source name never grants authority.
CHAT_FORBUDTE_KILDER = frozenset({'side_tasks', 'living_executive'})


def maa_vaekke_chat(kilde: str) -> bool:
    """Closed policy; actual admission also requires verified exact binding."""
    return str(kilde or '').strip() in {
        'routine', 'self_wakeup', 'wakeup_dispatcher', 'reminder', 'proactive_transfer',
    }


QUEUED = "queued"
DEDUPED = "deduped"
REJECTED = "rejected"

_SAG_RE = re.compile(r"[^0-9A-Za-z_.:-]+")
_MAKS_SAG = 120


def _kvittering(status: str, grund: str, **ekstra: Any) -> dict[str, Any]:
    return {"status": status, "grund": grund, **ekstra}


def vaekning_kilde_id(sag: str) -> str:
    """Stabil post-nøgle for en sag. Tom streng hvis sagen er tom."""
    ren = _SAG_RE.sub("-", str(sag or "").strip()).strip("-")[:_MAKS_SAG]
    return f"vaek-{ren}" if ren else ""


#: Sagen en vækning fra `self_wakeup` melder sig under. Postens id bliver
#: dermed `vaek-wakeup:wake-<hex>`.
_WAKEUP_SAG_PRAEFIKS = "wakeup:"


def wakeup_id_fra_vaekning(kilde_id: str) -> str:
    """Wakeup-id'et bag en `vaekning`-post, eller tom streng.

    Formatet ejes HER, fordi det er `vaekning_kilde_id` der bygger det. Skrev
    den der LÆSER posten sin egen afkodning, skulle to steder blive enige om et
    format ingen af dem ejer — og en ændring i det ene ville tavst gøre den
    anden blind. Målt 12/11-2026: `inbox_state._luk_kilden` kendte kun
    `kildetype='wakeup'` og svarede «ingen kvittering» for en `vaekning`-post,
    så vækningen stod `fired` og uforbrugt efter sit run.
    """
    ren = str(kilde_id or "").strip()
    if not ren.startswith("vaek-"):
        return ""
    sag = ren[len("vaek-"):]
    if not sag.startswith(_WAKEUP_SAG_PRAEFIKS):
        return ""
    return sag[len(_WAKEUP_SAG_PRAEFIKS):]


def _bruger() -> str:
    from core.identity.workspace_context import current_workspace_name
    from core.services.inbox_state import bruger_for_workspace

    return str(bruger_for_workspace(current_workspace_name() or "bjorn") or "")


def anmod_om_vaekning(
    *, kilde: str, sag: str, tekst: str, bruger_id: str = '',
    session_id: str = '', importance: str = 'normal', task_id: str = '',
    permission_session: str = '', origin: str = '', max_tool_calls: int = 0,
    max_seconds: float = 0.0, tool_scope: str = '', source_kind: str = '',
    source_id: str = '', occurrence_id: str = '',
) -> dict[str, Any]:
    """Register a source occurrence. Missing verified authority parks, never guesses.

    Source adapters resolve durable booking/receive evidence; caller-supplied
    labels, targets and importance are not execution authority. No run starts here.
    """
    from core.services.inbox_binding import canonical_owner, evaluate_authority
    from core.runtime.db_inbox_admission import register_occurrence
    try:
        if not str(kilde or '').strip():
            return _kvittering(REJECTED, 'mangler_kilde')
        if not str(sag or '').strip():
            return _kvittering(REJECTED, 'mangler_sag')
        if not str(tekst or '').strip():
            return _kvittering(REJECTED, 'mangler_tekst')
        decision = evaluate_authority(source_kind, source_id, occurrence_id, action='register')
        auth = decision.authority if decision.allowed else None
        owner = canonical_owner(bruger_id) if bruger_id else ''
        if auth:
            if ((bruger_id and owner != auth.scope.owner_id)
                    or (session_id and session_id != auth.scope.session_id)
                    or (permission_session and permission_session != auth.scope.session_id)
                    or (tool_scope and tool_scope != auth.scope.domain)):
                return _kvittering(REJECTED, 'binding_mismatch')
            owner = auth.scope.owner_id
        if not owner:
            return _kvittering(REJECTED, 'ingen_bruger')
        # Preserve unbound facts with explicit reason in the authorized review
        # view. No ambient owner, source-name allowlist, or legacy address upgrade.
        result = register_occurrence(
            owner=owner, kind=source_kind or str(kilde),
            source_id=source_id or str(sag), occurrence=occurrence_id or str(sag),
            authority=auth, reason=decision.reason,
            payload={'tekst': str(tekst), 'origin': str(origin or kilde),
                     'task_id': str(task_id), 'importance': str(importance),
                     'max_tool_calls': int(max_tool_calls), 'max_seconds': float(max_seconds)},
        )
        return {**result, 'grund': result['reason'], 'kilde': kilde}
    except Exception as exc:
        logger.warning('wake_gateway: registration failed (%s)', type(exc).__name__)
        return _kvittering(REJECTED, 'authority_unavailable')
