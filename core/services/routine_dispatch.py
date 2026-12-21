"""Deterministic execution-path routing for queued Routine occurrences.

En occurrence skifter aldrig execution context for at komme videre. Kan den
ikke aktiveres, bliver den ``queued`` med en synlig, maskinlæsbar ventegrund
(``routine_run_activations``).
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

from core.runtime import db_routine_activation, db_routines
from core.services.routine_types import AccessScope, RoutineExecutionMode

logger = logging.getLogger(__name__)

_SESSION_LEASE_SECONDS = 900
_SESSION_POLICY = "persisted_exact_home"


@dataclass(frozen=True)
class RouteOutcome:
    path: str
    run_id: str
    reason: str = ""


def _classification(row: dict[str, Any]) -> dict[str, Any]:
    definition = dict(row.get("definition_snapshot") or {})
    delivery = dict(definition.get("delivery_policy") or {})
    return dict(delivery.get("classification") or {})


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


def _activation_state_for_reason(reason: str) -> str:
    if reason == "invalid_scope":
        return "waiting_session"
    if reason in {"inactive_authority", "expired"}:
        return "waiting_mandate"
    return "waiting_configuration"


def _route_system_owner(
    runner: Any, *, run_id: str, metadata: dict[str, Any],
    private: dict[str, Any], owner: str,
) -> Any:
    from core.services.routine_authorization import Action, authorize
    from core.services.routine_identity import resolve_principal

    routine_id = str(metadata.get("routine_id") or "").strip()
    routine_meta = db_routines.get_routine(routine_id) if routine_id else None
    if (
        not routine_meta
        or str(routine_meta.get("status") or "") != "active"
        or str(routine_meta.get("access_scope") or "") != AccessScope.SYSTEM_OWNER.value
        or str(routine_meta.get("owner_user_id") or "").strip() != owner
    ):
        return _wait(
            run_id, "system-routine-unauthorized", state="waiting_mandate",
            reason_code="system_routine_unauthorized",
        )
    try:
        principal = resolve_principal(owner)
    except Exception:
        principal = None
    if (
        principal is None
        or principal.actor_kind != "user"
        or principal.role != "owner"
        or not authorize(principal, Action.RUN, routine_meta).allowed
    ):
        return _wait(
            run_id, "system-owner-revoked", state="waiting_mandate",
            reason_code="system_owner_revoked",
        )
    mode_token = str(_classification(private).get("execution_mode") or "background")
    if mode_token != RoutineExecutionMode.BACKGROUND.value:
        return _wait(
            run_id, "system-mode-unsupported", state="waiting_configuration",
            reason_code="unknown_execution_context",
        )
    db_routine_activation.clear_activation(run_id)
    return runner.run_once(run_id)


def _route_user_background(
    runner: Any, *, run_id: str, metadata: dict[str, Any],
    private: dict[str, Any], owner: str,
) -> Any:
    """Kør en user_private baggrundsrutine isoleret — samme adfærd som før rev3.

    Rev3 parkerede alle background-rutiner i ``waiting_configuration`` med
    ``legacy_background_requires_repair`` og fjernede dermed den eneste vej
    for de migrerede rutiner (86 af 88 i recurring_tasks). Vejen tilbage har
    samme fail-closed kontroller som system-ruten: rutinen skal være aktiv,
    ejet af owner og principalen skal have RUN-tilladelse.
    """
    from core.services.routine_authorization import Action, authorize
    from core.services.routine_identity import resolve_principal

    routine_id = str(metadata.get("routine_id") or "").strip()
    routine_meta = db_routines.get_routine(routine_id) if routine_id else None
    if (
        not routine_meta
        or str(routine_meta.get("status") or "") != "active"
        or str(routine_meta.get("access_scope") or "") != AccessScope.USER_PRIVATE.value
        or str(routine_meta.get("owner_user_id") or "").strip() != owner
    ):
        return _wait(
            run_id, "background-routine-unauthorized", state="waiting_mandate",
            reason_code="background_routine_unauthorized",
        )
    try:
        principal = resolve_principal(owner)
    except Exception:
        principal = None
    if (
        principal is None
        or principal.actor_kind != "user"
        or not authorize(principal, Action.RUN, routine_meta).allowed
    ):
        return _wait(
            run_id, "background-owner-revoked", state="waiting_mandate",
            reason_code="background_owner_revoked",
        )
    db_routine_activation.clear_activation(run_id)
    return runner.run_once(run_id, allow_user_private=True)


def _register_booked_occurrence(
    private: dict[str, Any], *, routine_id: str, auth: Any,
) -> RouteOutcome:
    from core.services.wake_gateway import anmod_om_vaekning

    run_id = str(private["run_id"])
    definition = dict(private["definition_snapshot"])
    permission = dict(definition.get("permission_policy") or {})
    # Persist only an immutable, content-free bounded reference in inbox_items;
    # the fixed routine adapter decrypts and builds the prompt at effect time.
    ref = (
        f"routine-occurrence:{routine_id}:{run_id}"
        f":v{int(private['routine_version'])}:r{int(auth.revision)}"
    )
    kvittering = anmod_om_vaekning(
        kilde="routine",
        sag=run_id,
        tekst=ref,
        bruger_id=auth.scope.owner_id,
        session_id=auth.scope.session_id,
        task_id=run_id,
        permission_session=auth.scope.session_id,
        origin="routine",
        max_tool_calls=int(permission.get("max_tool_calls") or 0),
        max_seconds=float(permission.get("max_seconds") or 600),
        tool_scope=auth.scope.domain,
        source_kind="routine",
        source_id=routine_id,
        occurrence_id=run_id,
    )
    status = str(kvittering.get("status") or "")
    if status == "queued":
        db_routines.append_run_event(
            run_id=run_id,
            kind="inbox_registered",
            payload={
                "session_id": auth.scope.session_id,
                "booking_revision": auth.revision,
                "wake_allowed": auth.wake_allowed,
            },
            event_id=f"{run_id}:inbox-registered",
        )
        if auth.wake_allowed is False:
            _note_activation(run_id, "waiting_mandate", "notify_only", "in_session")
            return RouteOutcome("notify_only", run_id, "notify_only")
        _note_activation(run_id, "waiting_presence", "inbox_registered", "in_session")
        return RouteOutcome("session", run_id, "inbox_registered")
    if status == "deduped":
        reason = "notify_only" if auth.wake_allowed is False else "awaiting_inbox_admission"
        state = "waiting_mandate" if auth.wake_allowed is False else "waiting_presence"
        return _wait(run_id, reason, state=state, reason_code=reason, context="in_session")
    if status == "conflict":
        return _wait(
            run_id, "occurrence_changed", state="waiting_configuration",
            reason_code="occurrence_changed", context="in_session",
        )
    reason = str(kvittering.get("grund") or kvittering.get("reason") or "activation_refused")
    return _wait(
        run_id, reason, state="waiting_session", reason_code=reason, context="in_session",
    )


def route_next(runner: Any, *, exclude: set[str] | None = None) -> Any:
    """Route one occurrence via verified exact home or authorized system runner."""
    from core.services.inbox_binding import evaluate_authority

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
    if str(metadata.get("access_scope") or "") == AccessScope.SYSTEM_OWNER.value:
        return _route_system_owner(
            runner, run_id=run_id, metadata=metadata, private=private, owner=owner,
        )
    mode_token = str(_classification(private).get("execution_mode") or "background")
    if mode_token == RoutineExecutionMode.ADAPTIVE.value:
        return _wait(
            run_id, "adaptive-requires-choice", state="waiting_configuration",
            reason_code="adaptive_requires_choice",
        )
    if mode_token == RoutineExecutionMode.BACKGROUND.value:
        return _route_user_background(
            runner, run_id=run_id, metadata=metadata, private=private, owner=owner,
        )
    if mode_token != RoutineExecutionMode.SESSION.value:
        logger.warning("routine dispatch: unknown execution mode %r", mode_token)
        return _wait(
            run_id, "unknown-execution-mode", state="waiting_configuration",
            reason_code="unknown_execution_context",
        )
    routine_id = str(metadata.get("routine_id") or "").strip()
    decision = evaluate_authority("routine", routine_id, run_id, action="register")
    if not decision.allowed or decision.authority is None:
        return _wait(
            run_id, decision.reason,
            state=_activation_state_for_reason(decision.reason),
            reason_code=decision.reason, context="in_session",
        )
    return _register_booked_occurrence(private, routine_id=routine_id, auth=decision.authority)


__all__ = ["RouteOutcome", "route_next", "runtime_presence"]
