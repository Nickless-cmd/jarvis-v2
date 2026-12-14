"""Deterministic execution-path routing for queued Routine occurrences.

En occurrence skifter aldrig execution context for at komme videre. Kan den
ikke aktiveres, bliver den ``queued`` med en synlig, maskinlæsbar ventegrund
(``routine_run_activations``).
"""
from __future__ import annotations

import json
import logging
import uuid
from dataclasses import dataclass
from typing import Any

from core.runtime import db_routine_activation, db_routines
from core.services.routine_types import RoutineExecutionMode

logger = logging.getLogger(__name__)

_SESSION_LEASE_SECONDS = 900
#: Den eneste bindingspolicy der findes i dag: definitionen bærer intet
#: session-id, så ejerens seneste verificerede samtale slås op ved dispatch.
_SESSION_POLICY = "latest_verified_owner_session"


@dataclass(frozen=True)
class RouteOutcome:
    path: str
    run_id: str
    reason: str = ""


def _classification(row: dict[str, Any]) -> dict[str, Any]:
    definition = dict(row.get("definition_snapshot") or {})
    delivery = dict(definition.get("delivery_policy") or {})
    return dict(delivery.get("classification") or {})


def resolve_owner_session(owner_user_id: str) -> tuple[str, str]:
    """Return (session, state); only a positive ownership stamp may wake."""
    owner = str(owner_user_id or "").strip()
    if not owner:
        return "", "unknown-owner"
    try:
        from core.identity.session_access import ejerstempel_tilhoerer_bruger
        from core.services.autonomous_sessions import is_system_session
        from core.services.chat_sessions import (
            get_session_owner,
            list_chat_sessions,
            parse_channel_from_session_title,
        )

        for item in list_chat_sessions(user_id=owner):
            session_id = str(item.get("id") or "").strip()
            stamped_owner = str(get_session_owner(session_id) or "").strip()
            if not session_id or not stamped_owner:
                continue
            if not ejerstempel_tilhoerer_bruger(stamped_owner, owner):
                continue
            if is_system_session(session_id):
                continue
            if parse_channel_from_session_title(str(item.get("title") or ""))[0] in {
                "discord", "telegram",
            }:
                continue
            return session_id, "valid"
        return "", "offline"
    except Exception as exc:  # ownership uncertainty must never select a chat
        logger.warning("routine dispatch: session ownership unavailable: %s", type(exc).__name__)
        return "", "unknown-owner"


def runtime_presence(session_id: str) -> tuple[str, str]:
    """Return idle/busy/unknown from shared runtime truth and cooldown state.

    Kørsel tælles pr. SESSION, ikke globalt (målt 29/10-2026). Før spurgte
    denne vagt ``levende_koersler()`` — som svarer sandt for ENHVER kørsel i
    processen — så en helt almindelig samtale mellem Bjørn og Jarvis kl. 05:00
    gjorde Michelles og Mikkels morgenbriefe «busy» og lod dem ligge i kø.
    Tre briefs var tavse i seks dage af den grund. En rutine i én session må
    ikke blokeres af arbejde i en anden; kun et run i SAMME session kolliderer.
    """
    try:
        from core.services.wakeup_dispatcher import _active_turn_blocks

        reason = str(_active_turn_blocks(session_id) or "")
        if reason:
            return "busy", reason
        from core.services.in_flight_runs import levende_koersler

        for koersel in levende_koersler():
            if str(koersel.get("session_id") or "") == session_id:
                return "busy", "active-run"
        return "idle", ""
    except Exception as exc:  # ukendt presence er «ved ikke» — aldrig «ledig»
        logger.warning("routine dispatch: runtime presence unavailable: %s", type(exc).__name__)
        return "unknown", "presence-unavailable"


def _note_activation(
    run_id: str, state: str, reason_code: str, context: str,
) -> None:
    try:
        db_routine_activation.record_activation(
            run_id, state=state, reason_code=reason_code,
            execution_context=context,
            session_policy=_SESSION_POLICY if context == "in_session" else "",
        )
    except Exception:  # noqa: BLE001 — synlighed må ikke vælte køen
        logger.warning("routine dispatch: activation state not stored", exc_info=True)


def _wait(
    run_id: str, reason: str, *, state: str, reason_code: str, context: str = "",
) -> RouteOutcome:
    _note_activation(run_id, state, reason_code, context)
    return RouteOutcome("pending", run_id, reason)


def _context(row: dict[str, Any], generation: int):
    from core.services.routine_runner import RoutineRunner

    return RoutineRunner()._context(row, generation)


def _dispatch_session_claimed(row: dict[str, Any], *, session_id: str) -> RouteOutcome:
    run_id = str(row["run_id"])
    holder = f"routine-session-{uuid.uuid4().hex}"
    claim = db_routines.claim_run(
        run_id, holder=holder, lease_seconds=_SESSION_LEASE_SECONDS,
    )
    if claim is None:
        return RouteOutcome("pending", run_id, "already-claimed")
    generation = int(claim["lease_generation"])
    private = db_routines.get_run(run_id, decrypt_for=str(claim["owner_user_id"]))
    if private is None:
        db_routines.release_run_claim(
            run_id, holder=holder, expected_generation=generation,
        )
        return RouteOutcome("pending", run_id, "run-unavailable")
    context = _context(private, generation)
    definition = dict(private["definition_snapshot"])
    permission = dict(definition.get("permission_policy") or {})
    from core.services.routine_prompt import build_session_routine_prompt
    from core.services.wake_gateway import anmod_om_vaekning

    # VÆKNINGEN GÅR GENNEM INDBakken (11/11-2026). Bjørn: «der skal kun være
    # en vækker (inbox) og de andre der kan vække sender signalet til
    # inbox'en, den vurderer signalet og vækker». Rutinen starter derfor
    # ikke længere runnet selv, og afregningen sker ikke i en closure her:
    # `task_id=run_id` binder vækningen til forpligtelsen, og
    # `reconcile_expired_runs` afregner ud fra `visible_runs.status` når
    # leasen løber ud. En closure kunne ikke bæres gennem indbakken.
    try:
        kvittering = anmod_om_vaekning(
            kilde="routine",
            sag=run_id,
            tekst=build_session_routine_prompt(
                context, instruction=bytes(definition["instruction"]),
            ),
            bruger_id=str(claim["owner_user_id"]),
            session_id=session_id,
            task_id=run_id,
            permission_session=session_id,
            origin="routine",
            max_tool_calls=int(permission.get("max_tool_calls") or 0),
            max_seconds=float(permission.get("max_seconds") or 600),
            tool_scope=str(definition.get("capability_scope") or "chat"),
        )
    except Exception:
        db_routines.release_run_claim(
            run_id, holder=holder, expected_generation=generation,
        )
        raise
    if str(kvittering.get("status") or "") not in {"queued", "deduped"}:
        db_routines.release_run_claim(
            run_id, holder=holder, expected_generation=generation,
        )
        return _wait(
            run_id, "session-start-refused", state="waiting_session",
            reason_code="activation_refused", context="in_session",
        )
    # Sessionen blev kun kendt her. Uden den på rækken kan reconcileren ikke
    # skrive det samme evidence-JSON som den gamle closure skrev.
    db_routines.bind_session(run_id, session_id=session_id)
    db_routines.append_run_event(
        run_id=run_id,
        kind="session_dispatched",
        payload={"session_id": session_id},
        event_id=f"{run_id}:session-dispatched",
        expected_generation=generation,
    )
    _note_activation(run_id, "activation_claimed", "", "in_session")
    return RouteOutcome("session", run_id)


def _dispatch_session(
    row: dict[str, Any], *, session_id: str, owner: str,
) -> RouteOutcome:
    """Serialize the final presence check and synchronous visible-run birth."""
    from core.services.background_start_reservation import reserve_background_start

    run_id = str(row["run_id"])
    with reserve_background_start(session_id) as reservation:
        if not reservation.acquired:
            return _wait(
                run_id, reservation.reason, state="waiting_presence",
                reason_code="busy", context="in_session",
            )
        # Sessionen kan være slettet eller have skiftet ejer siden preflight.
        current, _state = resolve_owner_session(owner)
        if current != session_id:
            return _wait(
                run_id, "session-verification-changed", state="waiting_session",
                reason_code="verification_changed", context="in_session",
            )
        return _dispatch_session_claimed(row, session_id=session_id)


def route_next(runner: Any, *, exclude: set[str] | None = None) -> Any:
    """Route one occurrence. Unknown state leaves it visibly queued.

    ``exclude`` lader kalderen springe koersler over der allerede svarede
    ``pending`` i denne tick, saa en blokeret koersel ikke spaerrer koeen.
    """
    queued = runner.repository.next_queued_run(exclude=exclude)
    if queued is None:
        return None
    run_id = str(queued.run_id)
    metadata = db_routines.get_run(run_id)
    if metadata is None:
        return None
    owner = str(metadata.get("owner_user_id") or "").strip()
    if not owner:
        return _wait(
            run_id, "unknown-owner", state="waiting_owner",
            reason_code="unknown_owner",
        )
    private = db_routines.get_run(run_id, decrypt_for=owner)
    if private is None:
        return RouteOutcome("pending", run_id, "run-unavailable")
    mode_token = str(_classification(private).get("execution_mode") or "background")
    try:
        mode = RoutineExecutionMode(mode_token)
    except ValueError:
        logger.warning("routine dispatch: unknown execution mode %r", mode_token)
        return _wait(
            run_id, "unknown-execution-mode", state="waiting_configuration",
            reason_code="unknown_execution_context",
        )
    if mode is RoutineExecutionMode.ADAPTIVE:
        # Ingen default: ejeren skal vælge workspace eller in_session.
        return _wait(
            run_id, "adaptive-requires-choice", state="waiting_configuration",
            reason_code="adaptive_requires_choice",
        )
    if mode is RoutineExecutionMode.BACKGROUND:
        db_routine_activation.clear_activation(run_id)
        return runner.run_once(run_id)

    session_id, session_state = resolve_owner_session(owner)
    if session_state == "unknown-owner":
        return _wait(
            run_id, session_state, state="waiting_owner",
            reason_code="unknown_owner", context="in_session",
        )
    if not session_id:
        return _wait(
            run_id, "no-valid-session", state="waiting_session",
            reason_code="no_unique_verified_target", context="in_session",
        )

    presence, reason = runtime_presence(session_id)
    if presence != "idle":
        return _wait(
            run_id, reason, state="waiting_presence",
            reason_code="busy" if presence == "busy" else "unknown",
            context="in_session",
        )
    return _dispatch_session(private, session_id=session_id, owner=owner)


__all__ = ["RouteOutcome", "resolve_owner_session", "route_next", "runtime_presence"]
