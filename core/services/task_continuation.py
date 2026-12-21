"""In-session continuation of an open, authorised multi-step task after a run ended voluntarily.

What it is: a thin decision + staging layer on top of structures that already exist — the side task (state, mandate gate, lifecycle),
the wake intention (`agent_wake_intentions.stage_wake`, written to the in-flight journal) and the single recovery dispatcher
(`visible_run_recovery_dispatcher`: single-flight, lease, API process only, deferral while the conversation is busy, drop when the
user has written since). What it is NOT: a scheduler, a second dispatcher, or a memory engine.

Flow. A run ends and `visible_run_segment_exit.afgoer_segment_udfald` settles the segment -> `consider()` asks the pure policy
(`task_continuation_policy.decide`) -> on CONTINUE it stages ONE wake (`wake_kind="task_continue"`, id `taskcont-<task>-<wave>`, idempotent)
-> the dispatcher claims it when the conversation is idle and calls `preflight()` (mandate and status are re-checked a second time, at
the moment of execution) -> the wave runs as a normal visible run (origin `agent-wake`, labelled as the system, never as the user)
-> its own end calls `consider()` again. Everything stops through the same function with a stored reason.

Authority. Continuation exists only for a task whose owner (or the owner of the workspace the task lives in) switched it on in this
conversation (`enable`), bounded by `max_waves` (hard cap in the policy). It is never a new mandate, a budget increase or an approval
of anything destructive: the wake message says so, and the owner can pause the task, dismiss it, or just type — a new user message
cancels a staged wake (dispatcher rule) and stops the chain (`user-active`).
"""
from __future__ import annotations

import logging
import os
from datetime import UTC, datetime
from typing import Any

from core.services.task_continuation_policy import (
    ACTIVE_TASK_STATUSES, CONTINUE, DEFAULT_MAX_WAVES, HARD_MAX_WAVES, Decision, Inputs, decide, max_waves_for,
)

logger = logging.getLogger(__name__)

WAKE_KIND = "task_continue"
_SWITCH_ENV = "JARVIS_TASK_CONTINUATION"
_TRUTHY = ("1", "true", "yes", "on")
_FALSY = ("0", "false", "no", "off")
_LINEAGE_MAX = 10
_FRAME = "[SYSTEM — opgavefortsættelse, ikke en besked fra brugeren]\n"
#: Statuses on `tool.completed` that mean a decision or approval is outstanding (the run is waiting, not finished).
_PENDING_DECISION = frozenset({"approval_needed", "approval_requested", "asked"})
#: Statuses of a MUTATING tool call whose effect is not known.
_UNKNOWN_EFFECT = frozenset({"timeout", "accepted"})
_TOOL_EVENT_LIMIT = 3000


def enabled() -> bool:
    """Kill switch: env `JARVIS_TASK_CONTINUATION` wins, then settings.extra `task_continuation_enabled` (default on).
    Any failure to read it means OFF — a continuation that cannot check its own switch must not fire."""
    raw = os.environ.get(_SWITCH_ENV)
    if raw is not None:
        value = raw.strip().lower()
        if value in _TRUTHY:
            return True
        if value in _FALSY:
            return False
    try:
        from core.runtime.settings import load_settings
        return bool(load_settings().extra.get("task_continuation_enabled", True))
    except Exception:
        logger.warning("task-continuation: kunne ikke læse kill-switch — fortsættelse er slået fra", exc_info=True)
        return False


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _publish(kind: str, payload: dict[str, Any]) -> None:
    try:
        from core.eventbus.bus import event_bus
        event_bus.publish(f"task_continuation.{kind}", payload)
    except Exception:
        logger.warning("task-continuation: event %s kunne ikke udsendes", kind, exc_info=True)


def wake_task_id(side_task_id: str, wave: int) -> str:
    return f"taskcont-{side_task_id}-{int(wave)}"


def parse_wake_task_id(task_id: str) -> tuple[str, int] | None:
    """`taskcont-<side_task_id>-<wave>` -> (side_task_id, wave); anything else -> None."""
    raw = str(task_id or "")
    if not raw.startswith("taskcont-"):
        return None
    body, _, wave = raw[len("taskcont-"):].rpartition("-")
    if not body or not wave.isdigit():
        return None
    return body, int(wave)


# ── authorisation ────────────────────────────────────────────────────────────

def _wake_task_id_for_run(run_id: str) -> str:
    from core.services import in_flight_runs as ifr
    rid = str(run_id or "").strip()
    if not rid:
        return ""
    direct = str((ifr.get_record(rid) or {}).get("task_id") or "")
    if parse_wake_task_id(direct) is not None:
        return direct
    for rec in ifr._load().values():
        if str(rec.get("admitted_run_id") or "") == rid:
            tid = str(rec.get("task_id") or "")
            if parse_wake_task_id(tid) is not None:
                return tid
    return ""


def _is_wave_run(run_id: str) -> bool:
    """Was this run started by one of OUR wakes?"""
    try:
        return bool(_wake_task_id_for_run(run_id))
    except Exception:
        logger.warning("task-continuation: kunne ikke se om %s er en bølge — antager ja", str(run_id)[:24], exc_info=True)
        return True


def enable(side_task_id: str, *, session_id: str, actor_user_id: str, scope: str = "", max_waves: int | None = None,
           via_run_id: str = "") -> dict[str, Any]:
    """Switch continuation on for a task THIS conversation is working on. Never raises; returns {status: ok|error, ...}.

    Who may: the owner, or the user who owns the task (workspace-scoped). The model cannot authorise on its own: `actor_user_id` and
    `session_id` come from the runtime context, not from tool arguments.

    Only a turn the OWNER started can authorise: an autonomous run or one of our own waves is refused (a wave could otherwise reset its own
    budget, which would make a cap meaningless). An already enabled task is left exactly as it is — waves, no-progress count and cap are
    never reset by a repeated call; to change the grant the owner disables it and authorises again in a turn of their own."""
    from core.services import side_tasks

    actor = str(actor_user_id or "").strip()
    task = side_tasks.get(str(side_task_id or ""))
    if task is None:
        return {"status": "error", "error": f"unknown side_task_id {side_task_id}"}
    if not actor:
        return {"status": "error", "error": "ingen autentificeret bruger i denne samtale — fortsættelse kan ikke autoriseres"}
    if not str(session_id or "").strip():
        return {"status": "error", "error": "ingen aktiv samtale — fortsættelse kan ikke autoriseres"}
    if str(via_run_id or "").startswith("autonomous-") or (via_run_id and _is_wave_run(via_run_id)):
        return {"status": "error", "error": "fortsættelse kan kun godkendes i en tur ejeren selv startede — ikke fra en automatisk bølge eller et autonomt run"}
    owner = _owner_user_id()
    if not (actor == owner or actor == str(task.get("owner_user_id") or "")):
        return {"status": "error", "error": "kun ejeren, eller den bruger der ejer opgaven, kan godkende fortsættelse"}
    if str(task.get("status") or "") not in ACTIVE_TASK_STATUSES:
        return {"status": "error", "error": "opgaven skal være aktiv (activated/running) før fortsættelse kan godkendes"}
    if str(task.get("arbejds_session") or "") != str(session_id or ""):
        return {"status": "error", "error": "opgaven arbejdes ikke i denne samtale"}
    ok, why = side_tasks.dispatch_gate(task)
    if not ok:
        return {"status": "error", "code": "AWAITING_MANDATE", "error": why}
    from dataclasses import asdict
    from core.services.task_continuation_inbox_adapter import capture_task_scope
    bound_scope, booking_role, scope_err = capture_task_scope(
        task=task, session_id=str(session_id or ""), actor_user_id=actor,
    )
    if bound_scope is None:
        code = "SOURCE_POLICY_DENIED" if scope_err == "source-policy-chat-denied" else "INVALID_SCOPE"
        return {"status": "error", "code": code, "error": f"opgavefortsættelse afvist ({scope_err})"}
    if (task.get("continuation") or {}).get("enabled"):
        return {"status": "ok", "side_task_id": side_task_id, "note": "allerede godkendt — uændret", "continuation": describe(task)}
    waves = DEFAULT_MAX_WAVES if max_waves is None else int(max_waves)
    waves = max(0, min(waves, HARD_MAX_WAVES))
    obj = {"enabled": True, "authorised_by": actor, "authorised_role": "owner" if actor == owner else "user",
           "authorised_at": _now(), "authorised_via_run": str(via_run_id or "")[:80], "scope": str(scope or "").strip()[:500],
           "bound_scope": asdict(bound_scope), "booking_role": booking_role,
           "max_waves": waves, "waves": 0, "no_progress": 0, "last_decision": "", "last_reason": "authorised",
           "last_decision_at": _now(), "lineage": []}
    side_tasks.update_continuation(str(side_task_id), lambda _old: obj)
    _publish("authorised", {"side_task_id": side_task_id, "session_id": session_id, "authorised_by": actor, "max_waves": waves})
    return {"status": "ok", "side_task_id": side_task_id, "continuation": describe(side_tasks.get(str(side_task_id)))}


def disable(side_task_id: str, *, reason: str = "") -> dict[str, Any]:
    from core.services import side_tasks

    def off(old: dict[str, Any]) -> dict[str, Any]:
        new = dict(old)
        new.update(enabled=False, last_decision="stop", last_reason=f"disabled: {str(reason)[:120] or 'owner'}", last_decision_at=_now())
        return new

    if side_tasks.get(str(side_task_id)) is None:
        return {"status": "error", "error": f"unknown side_task_id {side_task_id}"}
    side_tasks.update_continuation(str(side_task_id), off)
    return {"status": "ok"}


def _owner_user_id() -> str:
    try:
        from core.identity.owner_resolver import owner_user_id
        return str(owner_user_id() or "").strip()
    except Exception:
        # Fail closed: with no readable owner id nobody but a task's own owner can authorise continuation.
        logger.warning("task-continuation: kunne ikke læse ejerens bruger-id", exc_info=True)
        return ""


# ── evidence ─────────────────────────────────────────────────────────────────

def _mutation_tool_names() -> frozenset[str]:
    """The tools that change the world by NAME (the shell tools carry their own per-command `mutating` flag in the event payload)."""
    try:
        from core.services.tool_world_change import _mutation_tool_names as names
        return frozenset(names())
    except Exception:
        logger.warning("task-continuation: kunne ikke læse listen over muterende værktøjer", exc_info=True)
        return frozenset({"write_file", "edit_file", "publish_file", "stage_edit_file", "commit_attributed", "restart_self"})


def _is_mutating(payload: dict[str, Any], names: frozenset[str]) -> bool:
    """The shell tools carry a per-COMMAND `mutating` flag, and when it is present it wins (a read-only command in a shell tool is not a
    mutation even though the tool name is on the list). Every other tool has no flag and is judged by its name."""
    if "mutating" in payload:
        return bool(payload.get("mutating"))
    return str(payload.get("tool") or "") in names


def run_tool_facts(run_id: str) -> dict[str, Any]:
    """Facts about the tools a run executed, from `tool.completed` events (they carry run_id, status and `mutating`).

    Reads the latest `_TOOL_EVENT_LIMIT` `tool.completed` events only (≈ 17 hours on the production host, 6 ms), NOT the latest events of
    every kind: measured 8/12-2026, the last 600 events of all kinds span just ≈ 12 minutes, so a long run's tool events fall outside such
    a window and a missing event would read as "no unknown outcome". If the evidence cannot be read at all, `unreadable` is set and the
    caller stops (fail-closed)."""
    facts: dict[str, Any] = {"ok": 0, "unknown_mutation": False, "decision_pending": False}
    rid = str(run_id or "")
    if not rid:
        return facts
    try:
        import json
        from core.runtime.db import connect
        with connect() as conn:
            rows = conn.execute("SELECT payload_json FROM events WHERE kind = 'tool.completed' ORDER BY id DESC LIMIT ?",
                                (_TOOL_EVENT_LIMIT,)).fetchall()
    except Exception:
        logger.warning("task-continuation: kunne ikke læse værktøjs-evidens for %s — fortsættelse stoppes", rid[:24], exc_info=True)
        facts["unreadable"] = True
        return facts
    mutation_names = _mutation_tool_names()
    for row in rows:
        try:
            payload = json.loads(row[0])
        except (TypeError, ValueError):  # a malformed payload names no run: it cannot be this run's evidence
            continue
        if not isinstance(payload, dict) or str(payload.get("run_id") or "") != rid:
            continue
        status = str(payload.get("status") or "")
        if status == "ok":
            facts["ok"] += 1
        if status in _PENDING_DECISION:
            facts["decision_pending"] = True
        if _is_mutating(payload, mutation_names) and status in _UNKNOWN_EFFECT:
            facts["unknown_mutation"] = True
    return facts


def _run_started_at(run_id: str) -> str:
    try:
        from core.runtime.db import connect
        with connect() as conn:
            row = conn.execute("SELECT started_at FROM visible_runs WHERE run_id = ? ORDER BY id DESC LIMIT 1", (str(run_id),)).fetchone()
        return str(row[0] or "") if row else ""
    except Exception:
        logger.warning("task-continuation: kunne ikke læse starttid for %s", str(run_id)[:24], exc_info=True)
        return ""


def _user_wrote_after(session_id: str, since: str) -> bool:
    """Conservative: if we cannot tell, assume the user is active (a missed continuation is cheap, a raced one is not)."""
    if not since:
        return True
    try:
        from core.services.visible_run_recovery_dispatcher import _samtalen_gik_videre
        return bool(_samtalen_gik_videre(session_id, since)) or False
    except Exception:
        logger.warning("task-continuation: kunne ikke se om brugeren har skrevet — antager ja", exc_info=True)
        return True


def _wake_pending(session_id: str, own_task_id: str = "") -> bool:
    """Is a wake for this conversation staged or running? One at a time, never two.

    `own_task_id` is the wake the run that just ended was started from: while that run's segment exits, its own wake record is still
    `running` (its lease is held by the detached wrapper until the run is terminal), so it must not count as "another" wake."""
    from core.services import in_flight_runs as ifr

    for key, rec in ifr._load().items():
        if str(rec.get("session_id") or "") != session_id or not rec.get("wake_kind"):
            continue
        if own_task_id and own_task_id in {str(rec.get("task_id") or ""), str(key)}:
            continue
        if str(rec.get("status") or "") in {"recovering", "running", "queued_inbox", "accepted_inbox"}:
            return True
    return False


# ── the decision, with real state ────────────────────────────────────────────

def _build_inputs(*, task: dict[str, Any] | None, run_id: str, session_id: str, exit_reason: str, terminal_state: str,
                  recovery_task_id: str, check_user_activity: bool = True) -> tuple[Inputs, dict[str, Any]]:
    from core.services import side_tasks

    cont = dict((task or {}).get("continuation") or {})
    gate_ok, gate_why = side_tasks.dispatch_gate(task) if task else (True, "")
    facts = run_tool_facts(run_id)
    session_user = ""
    try:
        from core.services.chat_sessions import get_session_owner
        session_user = str(get_session_owner(session_id) or "").strip()
    except Exception:
        logger.warning("task-continuation: kunne ikke læse sessionens ejer", exc_info=True)
    # A wave is a run that was started from one of OUR wakes: its journal record carries that wake's task id.
    progress = ((facts["ok"] > 0) if parse_wake_task_id(recovery_task_id) is not None and not facts.get("unreadable") else None)
    wrote = _user_wrote_after(session_id, _run_started_at(run_id)) if (task and check_user_activity) else False
    inputs = Inputs(
        switch_on=enabled(), autonomous=str(run_id).startswith("autonomous-"), exit_reason=str(exit_reason or ""),
        terminal_state=str(terminal_state or ""), task_status=(str(task.get("status") or "") if task else None),
        task_sleeping=bool(task and side_tasks.sovende(task)), continuation=cont, session_user=session_user,
        gate_ok=bool(gate_ok), gate_why=str(gate_why or ""), user_wrote_after_run_start=bool(wrote),
        # Unreadable evidence is treated as an unknown outcome: continuing on evidence we could not read is the unsafe direction.
        unknown_mutation=bool(facts["unknown_mutation"] or facts["decision_pending"] or facts.get("unreadable")), progress_made=progress,
        wake_pending=bool(task and _wake_pending(session_id, recovery_task_id)),
    )
    return inputs, facts


def build_message(task: dict[str, Any], wave: int) -> str:
    cont = task.get("continuation") or {}
    step = str(task.get("next_step") or "").strip() or "ikke angivet — udled det fra opgaven og samtalens historik"
    scope = str(cont.get("scope") or "").strip() or "opgavens egen beskrivelse"
    return (
        _FRAME
        + f"Du arbejder på opgave {task.get('side_task_id')} «{str(task.get('title') or '')[:120]}», som "
        f"{cont.get('authorised_role') or 'ejeren'} har godkendt til fortsættelse i denne samtale "
        f"(bølge {wave} af højst {max_waves_for(cont)}).\n"
        f"Næste skridt: {step}.\n"
        f"Accepteret scope: {scope}.\n"
        "Fortsæt arbejdet. Er opgaven leveret, så luk den som completed med bevis. Kræver den en beslutning, en godkendelse eller et "
        "mandat du ikke har, så sæt den til blocked med en konkret grund i stedet for at gætte. Dette er hverken nyt mandat, ekstra budget "
        "eller tilladelse til destruktive handlinger ud over det accepterede scope."
    )


def consider(*, run_id: str, session_id: str, exit_reason: str, terminal_state: str, recovery_task_id: str = "") -> dict[str, Any]:
    """Called when a segment has been settled. Stages at most one continuation wake. Never raises, never blocks a run's exit."""
    try:
        return _consider(run_id=run_id, session_id=session_id, exit_reason=exit_reason, terminal_state=terminal_state,
                         recovery_task_id=recovery_task_id)
    except Exception:
        logger.warning("task-continuation: beslutningen fejlede for %s — ingen fortsættelse", str(run_id)[:24], exc_info=True)
        return {"action": "error"}


def consider_text_only_wave(*, run_id: str, session_id: str) -> dict[str, Any]:
    """A wave that answered without any tool call ends outside the segment exit, so it is settled here. Never raises.

    Without this the chain died silently (task left `running`, no stop reason) and the no-progress limit could never be reached.
    Only OUR waves: an owner's own tool-less answer (e.g. to "stop") must never start a continuation."""
    try:
        wake = _wake_task_id_for_run(run_id)
    except Exception:
        logger.warning("task-continuation: kunne ikke læse journalen for %s — ingen fortsættelse", str(run_id)[:24], exc_info=True)
        return {"action": "error"}
    if parse_wake_task_id(wake) is None:
        return {"action": "none", "reason": "not-a-wave"}
    return consider(run_id=run_id, session_id=session_id, exit_reason="completed", terminal_state="completed", recovery_task_id=wake)


def _consider(*, run_id: str, session_id: str, exit_reason: str, terminal_state: str, recovery_task_id: str) -> dict[str, Any]:
    from core.services import side_tasks

    task = side_tasks.arbejds_session_for(session_id) if session_id else None
    if task is None:
        return {"action": "none", "reason": "no-task"}          # the overwhelmingly common case: no store reads beyond the task list
    inputs, facts = _build_inputs(task=task, run_id=run_id, session_id=session_id, exit_reason=exit_reason,
                                  terminal_state=terminal_state, recovery_task_id=recovery_task_id)
    decision = decide(inputs)
    return _apply(task, decision, inputs, run_id=run_id, session_id=session_id, facts=facts)


def _apply(task: dict[str, Any], decision: Decision, inputs: Inputs, *, run_id: str, session_id: str, facts: dict[str, Any]) -> dict[str, Any]:
    from core.services import side_tasks
    from core.services.agent_wake_intentions import stage_wake

    sid = str(task.get("side_task_id") or "")
    cont = inputs.continuation
    if decision.action != CONTINUE:
        if cont.get("enabled") or decision.reason not in {"continuation-not-authorised", "no-task"}:
            _record(sid, decision, wave=int(cont.get("waves") or 0))
        if cont.get("enabled") and decision.reason in {"no-progress", "wave-cap"}:
            side_tasks.resolve(sid, decision="paused", lukket_af="runtime",
                               reason=f"automatisk fortsættelse stoppet: {decision.reason} efter {cont.get('waves', 0)} bølger — ejeren skal beslutte")
        _publish("stopped", {"side_task_id": sid, "session_id": session_id, "run_id": run_id, "reason": decision.reason,
                             "notable": decision.notable})
        return {"action": "stop", "reason": decision.reason, "notable": decision.notable}
    from core.services.inbox_binding import authority_dict
    from core.services.task_continuation_inbox_adapter import build_wave_authority, register_wave_wake

    wave = int(cont.get("waves") or 0) + 1
    tid = wake_task_id(sid, wave)
    auth, booking_role, auth_err = build_wave_authority(task=task, wave=wave, parent_run_id=run_id)
    if auth is None:
        _record(sid, Decision("stop", auth_err), wave=wave - 1)
        _publish("stopped", {"side_task_id": sid, "session_id": session_id, "run_id": run_id, "reason": auth_err, "notable": True})
        return {"action": "stop", "reason": auth_err, "notable": True}
    staged = stage_wake(task_id=tid, session_id=auth.scope.session_id, owner_user_id=auth.scope.owner_id,
                        message=build_message({**task, "continuation": {**cont, "waves": wave}}, wave), parent_run_id=run_id,
                        wake_kind=WAKE_KIND, max_chain=10**6, attempt=0, limit=2,
                        m1_binding=authority_dict(auth), booking_role=booking_role,
                        source_kind=auth.source_kind, source_id=auth.source_id, occurrence_id=auth.occurrence_id,
                        authority_ref=auth.authority_ref, revision=auth.revision, lineage=auth.lineage,
                        signal_dispatcher=False)
    if not staged.get("created"):
        reason = ("wake-conflict" if staged.get("conflict") else
                  "wake-merged" if staged.get("merged") else
                  "wake-suppressed" if staged.get("suppressed") else "wake-duplicate")
        _record(sid, Decision("stop", reason), wave=wave - 1)
        _publish("stopped", {"side_task_id": sid, "session_id": session_id, "run_id": run_id, "reason": reason, "notable": False})
        return {"action": "stop", "reason": reason, "notable": False}

    def advance(old: dict[str, Any]) -> dict[str, Any]:
        new = dict(old)
        lineage = list(new.get("lineage") or [])
        lineage.append({"wave": wave, "from_run": str(run_id)[:80], "wake": tid, "at": _now(),
                        "tools_in_previous_run": int(facts.get("ok") or 0), "lineage": auth.lineage})
        new.update(waves=wave, no_progress=decision.no_progress, last_decision="continue", last_reason=decision.reason,
                   last_decision_at=_now(), lineage=lineage[-_LINEAGE_MAX:])
        return new

    side_tasks.update_continuation(sid, advance)
    reg = register_wave_wake(tid)
    _publish("staged", {"side_task_id": sid, "session_id": auth.scope.session_id, "run_id": run_id, "wave": wave,
                        "of": max_waves_for(cont), "reason": decision.reason, "kilde_id": reg.get("kilde_id", "")})
    return {"action": "continue", "reason": decision.reason, "wave": wave, "wake_task_id": tid,
            "kilde_id": reg.get("kilde_id", ""), "gateway_status": reg.get("status", "")}


def _record(side_task_id: str, decision: Decision, *, wave: int) -> None:
    from core.services import side_tasks

    def stamp(old: dict[str, Any]) -> dict[str, Any]:
        new = dict(old)
        new.update(last_decision="stop", last_reason=decision.reason, last_decision_at=_now(), no_progress=decision.no_progress)
        return new

    try:
        side_tasks.update_continuation(side_task_id, stamp)
    except Exception:
        logger.warning("task-continuation: kunne ikke skrive stopgrund på %s", side_task_id, exc_info=True)


# ── dispatch time ────────────────────────────────────────────────────────────

def preflight(krav: dict[str, Any]) -> str:
    """Re-check authority and state at the moment the dispatcher is about to start the wave. Returns '' to proceed, or the stop reason.

    Staging time and execution time can be minutes apart; the task may have been paused, dismissed or de-authorised, the mandate
    revoked, or the switch turned off. Nothing is assumed from staging."""
    from core.services import side_tasks

    parsed = parse_wake_task_id(str(krav.get("task_id") or ""))
    if parsed is None:
        return "malformed-wake-id"
    sid, wave = parsed
    task = side_tasks.get(sid)
    if task is None:
        return "task-missing"
    cont = dict(task.get("continuation") or {})
    inputs = Inputs(
        switch_on=enabled(), autonomous=False, exit_reason="completed", terminal_state="completed",
        task_status=str(task.get("status") or ""), task_sleeping=bool(side_tasks.sovende(task)), continuation=cont,
        session_user=str(krav.get("force_user_id") or ""), gate_ok=side_tasks.dispatch_gate(task)[0],
        gate_why=side_tasks.dispatch_gate(task)[1], user_wrote_after_run_start=False, unknown_mutation=False,
        progress_made=None, wake_pending=False,
    )
    if str(task.get("arbejds_session") or "") != str(krav.get("session_id") or ""):
        return "session-mismatch"
    from core.services.task_continuation_inbox_adapter import verify_task_binding
    bind_err = verify_task_binding(task=task, krav=krav)
    if bind_err:
        return bind_err
    decision = decide(inputs)
    if decision.action != CONTINUE:
        # `wave-cap` at preflight is "waves >= max", but this wave is already counted: only a real overrun counts.
        if decision.reason == "wave-cap" and wave <= max_waves_for(cont):
            return ""
        return decision.reason
    return ""


def on_wave_started(krav: dict[str, Any], run_id: str) -> None:
    """Re-link the task to the wave's run so tool heartbeats update the task (best effort; never raises)."""
    try:
        from core.services import side_tasks
        parsed = parse_wake_task_id(str(krav.get("task_id") or ""))
        if parsed is None:
            return
        sid, wave = parsed
        side_tasks.resolve(sid, decision="running", arbejds_session=str(krav.get("session_id") or ""), arbejds_run_id=str(run_id),
                           lukket_af="runtime")
        _publish("started", {"side_task_id": sid, "session_id": krav.get("session_id"), "run_id": run_id, "wave": wave})
    except Exception:
        logger.warning("task-continuation: kunne ikke koble opgaven til bølge-runnet %s", str(run_id)[:24], exc_info=True)


def record_preflight_stop(krav: dict[str, Any], reason: str) -> None:
    parsed = parse_wake_task_id(str(krav.get("task_id") or ""))
    if parsed is None:
        return
    _record(parsed[0], Decision("stop", f"preflight:{reason}"), wave=parsed[1])
    _publish("stopped", {"side_task_id": parsed[0], "session_id": krav.get("session_id"), "reason": f"preflight:{reason}", "notable": True})


# ── observability ────────────────────────────────────────────────────────────

def describe(task: dict[str, Any] | None) -> dict[str, Any]:
    """What the owner sees: is continuation on, who authorised it, where it stands, and why it last stopped or went on."""
    cont = dict((task or {}).get("continuation") or {})
    if not cont:
        return {"enabled": False}
    return {"enabled": bool(cont.get("enabled")), "authorised_by": cont.get("authorised_by"), "authorised_role": cont.get("authorised_role"),
            "authorised_at": cont.get("authorised_at"), "scope": cont.get("scope"), "wave": int(cont.get("waves") or 0),
            "max_waves": max_waves_for(cont), "waves_left": max(0, max_waves_for(cont) - int(cont.get("waves") or 0)),
            "no_progress": int(cont.get("no_progress") or 0), "last_decision": cont.get("last_decision"),
            "last_reason": cont.get("last_reason"), "last_decision_at": cont.get("last_decision_at"),
            "next_step": (task or {}).get("next_step") or "", "lineage": list(cont.get("lineage") or [])}


def status_line(task: dict[str, Any]) -> str:
    d = describe(task)
    if not d.get("enabled"):
        return ""
    return (f"fortsættelse: til · bølge {d['wave']}/{d['max_waves']} · sidste: {d.get('last_decision') or '—'} ({d.get('last_reason') or '—'})"
            + (f" · næste skridt: {d['next_step']}" if d.get("next_step") else ""))
