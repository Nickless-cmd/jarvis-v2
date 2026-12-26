"""One bounded, client-reported degradation at an active run checkpoint.

This process-local contact gives a corrected surface a bounded opportunity to
be acknowledged. A missing, late, foreign, or cross-process report is unknown,
not evidence of failure.

Tre adskilte tilstande for ét aktivt run (17/12-2026):

* **observeret** — eksplicit ``render_failed``-evidens blev læst for en frigivet
  flade. Læsningen er ikke-destruktiv: terminal-leveringen kan læse det samme
  udfald bagefter.
* **meddelt** — modellen fik struktureret runtime-feedback bundet til fladens
  identitet og revision. Kun dette forbruger one-shot: højst én begrænset
  korrektionsrunde pr. run.
* **håndteret / fortsat uafklaret** — efter korrektionsrunden er turen enten
  håndteret (ny frigivelse eller et tekstalternativ) eller fortsat uafklaret.
  Terminal-leveringen læser udfaldet: en vellykket korrektion må aldrig
  efterfølges af en forældet fejlmeddelelse.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from dataclasses import dataclass, field

#: En fladeblok er ikke et tekstalternativ: gaten forvandler den til en flade,
#: så det modellen skrev UDEN OM blokkene er det eneste der bærer teksten.
_FENCE_BLOK = re.compile(r"```jarvis-ui[ \t]*(.*?)```", re.S)

logger = logging.getLogger('uvicorn.error')

NOTICE = '\n\nFladen kunne ikke tegnes i den tilsluttede klient.'
ACTIVE_UNKNOWN = '\n\nFladens visning kan ikke bekræftes.'


@dataclass
class RenderFeedback:
    """De tre tilstande, holdt adskilt for ét aktivt run."""

    observed: dict[str, int] = field(default_factory=dict)
    reported: dict[str, int] = field(default_factory=dict)
    attempted: bool = False
    handled: bool = False
    unresolved: bool = False
    seen_at_attempt: set[str] = field(default_factory=set)


def _feedback(turn) -> RenderFeedback | None:
    state = getattr(turn, 'render_feedback', None)
    if isinstance(state, RenderFeedback):
        return state
    try:
        state = RenderFeedback()
        setattr(turn, 'render_feedback', state)
        return state
    except Exception:  # turen kan ikke bære tilstand (t.ex. __slots__) — så findes der ingen feedback at læse
        return None


def _scope(run):
    from core.identity.workspace_context import current_workspace_name
    from core.services.flade_render_ack_state import RunScope, canonical_principal
    raa = str(run.user_id or '')
    principal = canonical_principal(raa) or raa
    return RunScope(principal, str(current_workspace_name() or ''),
                    str(run.session_id or ''), str(run.run_id or ''))


def observed_render_failure(run, turn) -> tuple[str, int] | None:
    """Læs eksplicit fejlevidens UDEN at forbruge den ene genopretning."""
    from core.services.flade_render_ack_state import enabled
    if not enabled() or not getattr(turn, 'render_surface_ids', None):
        return None
    state = _feedback(turn)
    if state is None:
        return None
    try:
        from core.services.flade_ack_connections import connections
        found = connections.observed_failure(_scope(run), turn.render_surface_ids)
    except Exception:
        # Fravær af scopet evidens bliver aldrig til en fejlpåstand.
        return None
    logging.getLogger(__name__).info('render-ack: observed_failure run=%s fundet=%s ts=%.3f',
                getattr(run, 'run_id', ''), bool(found), time.time())
    if found:
        state.observed[found[0]] = found[1]
    return found


def _feedback_text(surface_id: str, revision: int) -> str:
    payload = json.dumps({
        'type': 'render_feedback',
        'surface_id': surface_id,
        'revision': revision,
        'outcome': 'render_failed',
    }, ensure_ascii=False, separators=(',', ':'))
    return (
        'Fladen kunne ikke tegnes i den tilsluttede klient (render_failed).\n'
        f'{payload}\n'
        'Ret fladen eller lever et forståeligt tekstalternativ med de samme fakta. '
        'Gentag ikke den samme flade uændret.'
    )


def begin_render_correction(run, turn) -> str | None:
    """Læs evidensen og byg den ENE begrænsede korrektionsrundes feedback.

    Læseren er ikke-destruktiv; one-shot gælder forsøget. Returnerer den
    strukturerede runtime-note, eller None når der intet er at rette eller
    forsøget allerede er brugt.
    """
    state = _feedback(turn)
    if state is None or state.attempted:
        return None
    found = observed_render_failure(run, turn)
    if found is None:
        return None
    surface_id, revision = found
    state.attempted = True
    state.reported[surface_id] = revision
    state.seen_at_attempt = set(getattr(turn, 'render_surface_ids', None) or ())
    return _feedback_text(surface_id, revision)


def observed_render_confirmation(run, turn, *, surface_ids=None) -> tuple[str, int] | None:
    """Læs positiv renderkvittering (rendered/interactive_ready), ikke-destruktivt."""
    from core.services.flade_render_ack_state import enabled
    ids = getattr(turn, 'render_surface_ids', None)
    if surface_ids is not None:
        ids = set(ids or ()) & surface_ids
    if not enabled() or not ids:
        return None
    try:
        from core.services.flade_ack_connections import connections
        return connections.confirmed_render(_scope(run), ids)
    except Exception:
        # Fravær af scopet evidens bliver aldrig til en succespåstand.
        return None


def observed_render_outcomes(run, turn) -> dict[str, tuple[str, int]]:
    """Læs per-flade udfald (positiv/fejl) uden at forbruge noget.

    Samme evidensregler som de enkelte læsere: kun en levende, autentificeret
    forbindelse i denne proces tæller. Manglende eller cross-process evidens
    er fravær (ukendt), aldrig succes.
    """
    from core.services.flade_render_ack_state import enabled
    ids = getattr(turn, 'render_surface_ids', None)
    if not enabled() or not isinstance(ids, set) or not ids:
        return {}
    try:
        from core.services.flade_ack_connections import connections
        return connections.observed_outcomes(_scope(run), ids)
    except Exception:
        # Fravær af scopet evidens bliver aldrig til en påstand.
        return {}


def _tekst_uden_flader(round_text: str) -> str:
    """Det modellen skrev uden om fladeblokke — kun dét er et tekstalternativ."""
    from core.services.flade_stream_gate import _DEGRADERET
    tekst = _FENCE_BLOK.sub(" ", str(round_text or ""))
    return tekst.replace(_DEGRADERET, " ").strip()


def note_render_correction_outcome(run, turn, *, round_text: str, released) -> None:
    """Afgør håndteret vs fortsat uafklaret efter korrektionsrunden; én gang.

    En ny frigivelse er IKKE i sig selv en vellykket korrektion: uden en faktisk
    renderkvittering for den nye flade forbliver udfaldet ukendt.
    """
    state = getattr(turn, 'render_feedback', None)
    if not isinstance(state, RenderFeedback) or not state.attempted:
        return
    if state.handled or state.unresolved:
        return
    ny_frigivelse = set(released or ()) - set(state.seen_at_attempt)
    confirmed = observed_render_confirmation(run, turn, surface_ids=ny_frigivelse)
    if confirmed:
        state.handled = True
    elif ny_frigivelse:
        # En ny flade uden bekræftet tegning kan ikke reddes af en tekst, der
        # blot påstår at den blev rettet.
        state.unresolved = True
    elif _tekst_uden_flader(round_text):
        state.handled = True
    else:
        state.unresolved = True


async def settle_render_correction_outcome(run, turn, *, round_text: str, released) -> None:
    """Keep the active run alive for the corrected surface's short ACK window.

    The producer can reach this checkpoint immediately after yielding a delta,
    while the subscriber is still issuing the offer and the client is rendering.
    Yield to that transport without extending the ticket's own deadline.
    Only an attempted correction with a new surface incurs a wait.
    """
    state = getattr(turn, 'render_feedback', None)
    if isinstance(state, RenderFeedback) and state.attempted and not (state.handled or state.unresolved):
        new_surfaces = set(released or ()) - state.seen_at_attempt
        if new_surfaces:
            from core.services.flade_render_ack_state import _MAX_DEADLINE_SECONDS

            deadline = time.monotonic() + _MAX_DEADLINE_SECONDS
            while not observed_render_confirmation(run, turn, surface_ids=new_surfaces):
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                await asyncio.sleep(min(0.05, remaining))
    note_render_correction_outcome(run, turn, round_text=round_text, released=released)


def note_render_correction_failed(run, turn) -> None:
    """Korrektionsrundens modelkald faldt (kastede/afbrød) → udfaldet er ukendt.

    Aldrig en succespåstand: en korrektion der aldrig leverede noget kan ikke
    have rettet fladen. Idempotent og rører kun et forsøg der faktisk blev
    påbegyndt og endnu ikke er afgjort.
    """
    state = getattr(turn, 'render_feedback', None)
    if not isinstance(state, RenderFeedback) or not state.attempted:
        return
    if state.handled or state.unresolved:
        return
    state.unresolved = True


def _marker_aktiv_fejl(run, turn, surface_ids) -> None:
    """Uafklaret fejl i den AKTIVE tur → samme ticket-evidens som en sen fejl (`failure_context`), så den også kan nå næste turs første request.
    Kun metadata; én række pr. flade (ingen dobbelt-injektion); fejl her ændrer aldrig leveringen."""
    try:
        from core.services.flade_late_tickets import mark_active_failure
        metas = getattr(turn, 'render_surface_meta', None)
        mark_active_failure(_scope(run), [(sid, (metas or {}).get(sid) or {}) for sid in surface_ids])
    except Exception:  # noqa: BLE001 — evidens-skrivningen er sekundær; terminal levering må aldrig vaelte
        logger.debug('flade_active_recovery: kunne ikke markere aktiv fejl', exc_info=True)


def active_render_notice(run, turn) -> str:
    from core.services.flade_render_ack_state import enabled
    if not enabled() or not getattr(turn, 'render_surface_ids', None):
        return ''
    state = getattr(turn, 'render_feedback', None)
    try:
        from core.services.flade_ack_connections import connections
        surface_id = connections.consume_failure(_scope(run), turn.render_surface_ids, final=True)
        if isinstance(state, RenderFeedback) and state.reported:
            # Fejlen nåede modellen ved rundeslut. En håndteret korrektion må
            # ikke efterfølges af en forældet fejlmeddelelse; en uafklaret
            # forbliver ukendt.
            if state.handled:
                return ''
            _marker_aktiv_fejl(run, turn, list(state.reported))
            return ACTIVE_UNKNOWN
        if surface_id:
            # The ACK's authority may change before stream delivery or the
            # later generic append. Until both paths are generation-fenced,
            # no surface-derived facts may be copied into this run.
            _marker_aktiv_fejl(run, turn, [surface_id])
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
        from core.services.flade_semantic_fallback import fence_meta, semantic_fallback
        from core.services.flade_surface_provenance import provenance
        metas = getattr(turn, 'render_surface_meta', None)
        for surface in surfaces:
            ids.add(surface.surface_id)
            source = text[surface.start:surface.end]
            if isinstance(metas, dict):
                metas[surface.surface_id] = fence_meta(source)
            provenance.remember(run_id, surface.surface_id, source)
            facts = semantic_fallback(source)
            if facts:
                fallbacks[surface.surface_id] = facts
    except Exception:
        # Optional evidence must never alter or interrupt the delivery stream.
        return
