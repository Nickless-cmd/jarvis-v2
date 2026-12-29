from __future__ import annotations

from core.identity.workspace_context import current_workspace_name
import asyncio
import json
import logging
import re
import threading
import time

# BEVIDST "uvicorn.error" — den ENESTE logger i processen der har handlers.
#
# 4. sep 2026: Bjørn havde jagtet «cutoff» i dagevis, og hver gang endte det i
# gætteri. Løkken skriver ellers præcis det svar der manglede:
#
#     logger.info("agentic-loop-exit run_id=%s reason=%s rounds_done=%d", ...)
#
# Den linje er blevet skrevet for HVER eneste kørsel — og er gået i gulvet hver
# eneste gang, fordi et modulnavn ikke har nogen handler. Systemet regnede
# årsagen ud og smed den væk, mens vi ledte efter den.
#
# Samme fælde er dokumenteret i heartbeat_scheduler.py: «Et modulnavn — hvilket
# som helst — går i gulvet.» Den kostede to fejlslagne forsøg dér også.
logger = logging.getLogger("uvicorn.error")
from datetime import UTC, datetime
from dataclasses import dataclass, field
from typing import AsyncIterator
from uuid import uuid4

from core.services import visible_text_scrub as _vts
from core.services import visible_answer_boundary as _svargraense
from core.services.visible_answer_boundary import declares_answer_safe as _erklarer_svar
from core.services.orb_phase import set_phase as _set_orb_phase
from core.services.visible_run_round_separator import round_separator_event

from core.services.markdown_structure import normalize_markdown_structure

from core.services.chat_sessions import (
    append_chat_message,
    recent_chat_tool_messages,
)
from core.services.candidate_tracking import (
    auto_apply_safe_memory_md_candidates_for_visible_turn,
    auto_apply_safe_user_md_candidates_for_visible_turn,
    track_runtime_contract_candidates_from_chronicle_consolidation_proposals_for_visible_turn,
    track_runtime_contract_candidates_for_visible_turn,
    track_runtime_contract_candidates_from_memory_md_update_proposals_for_visible_turn,
    track_runtime_contract_candidates_from_self_authored_prompt_proposals_for_visible_turn,
    track_runtime_contract_candidates_from_selfhood_proposals_for_visible_turn,
    track_runtime_contract_candidates_from_user_md_update_proposals_for_visible_turn,
)
from core.services.development_focus_tracking import (
    track_runtime_development_focuses_for_visible_turn,
)
from core.services.reflective_critic_tracking import (
    track_runtime_reflective_critics_for_visible_turn,
)
from core.services.goal_signal_tracking import (
    track_runtime_goal_signals_for_visible_turn,
)
from core.services.self_model_signal_tracking import (
    track_runtime_self_model_signals_for_visible_turn,
)
from core.services.world_model_signal_tracking import (
    track_runtime_world_model_signals_for_visible_turn,
)
from core.services.runtime_awareness_signal_tracking import (
    track_runtime_awareness_signals_for_visible_turn,
)
from core.services.reflection_signal_tracking import (
    track_runtime_reflection_signals_for_visible_turn,
)
from core.services.temporal_recurrence_signal_tracking import (
    track_runtime_temporal_recurrence_signals_for_visible_turn,
)
from core.services.witness_signal_tracking import (
    track_runtime_witness_signals_for_visible_turn,
)
from core.services.open_loop_signal_tracking import (
    track_runtime_open_loop_signals_for_visible_turn,
)
from core.services.internal_opposition_signal_tracking import (
    track_runtime_internal_opposition_signals_for_visible_turn,
)
from core.services.self_review_signal_tracking import (
    track_runtime_self_review_signals_for_visible_turn,
)
from core.services.self_review_record_tracking import (
    track_runtime_self_review_records_for_visible_turn,
)
from core.services.self_review_run_tracking import (
    track_runtime_self_review_runs_for_visible_turn,
)
from core.services.self_review_outcome_tracking import (
    track_runtime_self_review_outcomes_for_visible_turn,
)
from core.services.self_review_cadence_signal_tracking import (
    track_runtime_self_review_cadence_signals_for_visible_turn,
)
from core.services.dream_hypothesis_signal_tracking import (
    track_runtime_dream_hypothesis_signals_for_visible_turn,
)
from core.services.dream_adoption_candidate_tracking import (
    track_runtime_dream_adoption_candidates_for_visible_turn,
)
from core.services.dream_influence_proposal_tracking import (
    track_runtime_dream_influence_proposals_for_visible_turn,
)
from core.services.self_authored_prompt_proposal_tracking import (
    track_runtime_self_authored_prompt_proposals_for_visible_turn,
)
from core.services.user_understanding_signal_tracking import (
    track_runtime_user_understanding_signals_for_visible_turn,
)
from core.services.remembered_fact_signal_tracking import (
    track_runtime_remembered_fact_signals_for_visible_turn,
)
from core.services.private_inner_note_signal_tracking import (
    track_runtime_private_inner_note_signals_for_visible_turn,
)
from core.services.private_initiative_tension_signal_tracking import (
    track_runtime_private_initiative_tension_signals_for_visible_turn,
)
from core.services.private_inner_interplay_signal_tracking import (
    track_runtime_private_inner_interplay_signals_for_visible_turn,
)
from core.services.private_state_snapshot_tracking import (
    track_runtime_private_state_snapshots_for_visible_turn,
)
from core.services.diary_synthesis_signal_tracking import (
    track_diary_synthesis_signals_for_visible_turn,
)
from core.services.private_temporal_curiosity_state_tracking import (
    track_runtime_private_temporal_curiosity_states_for_visible_turn,
)
from core.services.inner_visible_support_signal_tracking import (
    track_runtime_inner_visible_support_signals_for_visible_turn,
)
from core.services.regulation_homeostasis_signal_tracking import (
    track_runtime_regulation_homeostasis_signals_for_visible_turn,
)
from core.services.relation_state_signal_tracking import (
    track_runtime_relation_state_signals_for_visible_turn,
)
from core.services.relation_continuity_signal_tracking import (
    track_runtime_relation_continuity_signals_for_visible_turn,
)
from core.services.meaning_significance_signal_tracking import (
    track_runtime_meaning_significance_signals_for_visible_turn,
)
from core.services.temperament_tendency_signal_tracking import (
    track_runtime_temperament_tendency_signals_for_visible_turn,
)
from core.services.self_narrative_continuity_signal_tracking import (
    track_runtime_self_narrative_continuity_signals_for_visible_turn,
)
from core.services.metabolism_state_signal_tracking import (
    track_runtime_metabolism_state_signals_for_visible_turn,
)
from core.services.release_marker_signal_tracking import (
    track_runtime_release_marker_signals_for_visible_turn,
)
from core.services.consolidation_target_signal_tracking import (
    track_runtime_consolidation_target_signals_for_visible_turn,
)
from core.services.selective_forgetting_candidate_tracking import (
    track_runtime_selective_forgetting_candidates_for_visible_turn,
)
from core.services.attachment_topology_signal_tracking import (
    track_runtime_attachment_topology_signals_for_visible_turn,
)
from core.services.loyalty_gradient_signal_tracking import (
    track_runtime_loyalty_gradient_signals_for_visible_turn,
)
from core.services.autonomy_pressure_signal_tracking import (
    track_runtime_autonomy_pressure_signals_for_visible_turn,
)
from core.services.proactive_loop_lifecycle_tracking import (
    track_runtime_proactive_loop_lifecycle_signals_for_visible_turn,
)
from core.services.proactive_question_gate_tracking import (
    track_runtime_proactive_question_gates_for_visible_turn,
)
from core.services.executive_contradiction_signal_tracking import (
    track_runtime_executive_contradiction_signals_for_visible_turn,
)
from core.services.private_temporal_promotion_signal_tracking import (
    track_runtime_private_temporal_promotion_signals_for_visible_turn,
)
from core.services.chronicle_consolidation_signal_tracking import (
    track_runtime_chronicle_consolidation_signals_for_visible_turn,
)
from core.services.chronicle_consolidation_brief_tracking import (
    track_runtime_chronicle_consolidation_briefs_for_visible_turn,
)
from core.services.chronicle_consolidation_proposal_tracking import (
    track_runtime_chronicle_consolidation_proposals_for_visible_turn,
)
from core.services.user_md_update_proposal_tracking import (
    track_runtime_user_md_update_proposals_for_visible_turn,
)
from core.services.memory_md_update_proposal_tracking import (
    track_runtime_memory_md_update_proposals_for_visible_turn,
)
from core.services.open_loop_closure_proposal_tracking import (
    track_runtime_open_loop_closure_proposals_for_visible_turn,
)
from core.services.selfhood_proposal_tracking import (
    track_runtime_selfhood_proposals_for_visible_turn,
)
from core.services.claim_scanner import scan_response as _scan_response
from core.services.visible_model import (
    VisibleModelDelta,
    VisibleModelReasoningDelta,
    VisibleModelRateLimited,
    VisibleModelResult,
    VisibleModelStreamCancelled,
    VisibleModelStreamDone,
    VisibleModelToolCalls,
    _build_visible_input,
    _estimate_tokens,
    execute_visible_model,
    stream_visible_model,
)
# Task 10: autonom (heartbeat) fallback til den GRATIS cheap-lane pool når en
# model-stream fejler. Importeres på modul-niveau så testen kan monkeypatche
# core.services.visible_runs.run_non_visible_with_fallback direkte.
from core.services.non_visible_fallback import run_non_visible_with_fallback
from core.services.provider_error_guard import looks_like_protocol_leak
from core.memory.private_layer_pipeline import write_private_terminal_layers
from core.eventbus.bus import event_bus
from core.runtime.db import (
    connect,
    get_runtime_state_value,
    set_runtime_state_value,
)
from core.runtime.settings import load_settings
from core.tools.workspace_capabilities import (
    invoke_workspace_capability,
    load_workspace_capabilities,
)

# Session-neutral execution seam for new callers.  The mature SSE controller
# remains intact while consumers migrate through the explicit adapter.
from core.services.agentic_execution import (  # noqa: E402,F401
    VisibleExecutionAdapter,
    execute_agentic,
)

# Capability markup constants — udskilt til core/services/prompt_sections/capability_markup.py
from core.services.prompt_sections.capability_markup import (  # noqa: E402
    CAPABILITY_ATTR_PATTERN,
    CAPABILITY_BLOCK_PATTERN,
    CAPABILITY_CALL_PATTERN,
    CAPABILITY_CALL_PREFIX,
    CAPABILITY_CALL_SCAN_PATTERN,
    CAPABILITY_CALL_SUFFIX,
    VISIBLE_CAPABILITY_ARG_NAMES,
)

# Pending tool approvals — keyed by approval_id. Persisted across restart so
# an approval card the user opened pre-restart can still be honored when the
# service comes back. Without persistence the user sees a stale card with no
# matching state and the approval silently no-ops.
from core.runtime.state_store import load_json as _load_approvals_state, save_json as _save_approvals_state

_APPROVALS_STATE_KEY = "pending_approvals"


import core.services.approval_runtime as _ar  # noqa: E402


def _kald_digest(tool_name: str, arguments) -> str:
    """Digesten over kaldet — broens definition, ikke en ny.

    To definitioner af «samme kald» ville vaere to steder de kan blive uenige.
    """
    try:
        from core.runtime.db_approval_bridge import invocation_digest
        return invocation_digest(str(tool_name or ""), dict(arguments or {}))
    except Exception:
        return ""


def _godkendelses_ejer(run) -> str:
    """Hvem skal kunne svare paa dette kort?

    Tom streng betyder «ukendt» — og et kort uden ejer spaerres IKKE ved svar.
    Samme valg som for de gamle vaerktoejsresultater: en manglende identitet er
    husets fejl, ikke brugerens.
    """
    try:
        from core.identity.workspace_context import current_user_id
        uid = str(current_user_id() or "").strip()
        if uid:
            return uid
    except Exception:
        pass
    return str(getattr(run, "user_id", "") or "").strip()


def _friske_godkendelser(raa: dict) -> dict:
    """Genopliv KUN kort der stadig er inden for deres levetid.

    Persistensen ovenfor er rigtig — et kort brugeren aabnede foer en genstart
    skal stadig kunne bruges. Men den havde ingen oevre graense: maalt
    9/9-2026 laa 26 ventende godkendelser i filen, alle `bash`, den aeldste
    fra 29. august. Hver procesopstart laeste dem tilbage i hukommelsen, saa en
    genstart GENOPLIVEDE dem i stedet for at fejle lukket.

    Spec'ens Fase 4: «missing answerer, audit-write failure, expiry,
    cancellation, and restart fail closed».
    """
    try:
        from core.services.visible_runs_approvals import _er_udloebet
    except Exception:
        return dict(raa or {})
    ud, tabt = {}, 0
    for k, v in dict(raa or {}).items():
        if isinstance(v, dict) and _er_udloebet(v):
            tabt += 1
            continue
        ud[k] = v
    if tabt:
        logger.warning("Fase 4: %d udloebne godkendelses-kort blev IKKE "
                       "genoplivet ved opstart", tabt)
    return ud


_PENDING_APPROVALS: dict[str, dict] = _friske_godkendelser(
    _load_approvals_state(_APPROVALS_STATE_KEY, {}))


# ── Kortene er DELT mellem to processer (24/9-2026) ─────────────────────────
#
# `_PENDING_APPROVALS` blev indlaest ÉN gang — her, ved import — og gemt ved
# hver aendring. Men aldrig genindlaest. `jarvis-api` og `jarvis-runtime` koerer
# samme kode i hver sin proces og deler filen, saa et kort skabt i den ene var
# USYNLIGT i den anden indtil en genstart.
#
# Bjoerns symptom, gentaget over maaneder: «jeg kan sidde i en samtale i desk og
# tro han er staaet af, fordi mobilen har overtaget og approval-kortet er landet
# der». Det er ikke mobilen der overtager. Kortet var aldrig ét sted.
#
# To halvdele, og de skal begge med:
#   * LAESNING fra disk, saa begge processer ser de samme kort.
#   * Mutation som read-modify-write under laas. Uden den ville to processer,
#     der hver gemmer HELE sin dict, kunne slette hinandens kort — og med
#     laesning fra disk ville det tabte kort saa vaere usynligt for ALLE.
#
# Laasen er `state_store.med_laas`, samme moenster som `in_flight_runs` har
# brugt siden 12/9 med praecis samme begrundelse.

def godkendelser_nu() -> dict[str, dict]:
    """Kortene som de ER paa disken. Disken er sandheden, ikke processens kopi."""
    # IKKE `_friske_godkendelser` her. Den kasserer udloebne kort, og den hoerer
    # til OPSTART (hvor et doedt kort ikke skal genoplives). Bruges den ved hver
    # laesning, FORSVINDER et udloebet kort i stedet for at blive afvist med
    # «udloebet» — og et kort der bare forsvinder er praecis den forvirring vi
    # fjerner her. Udloebet haandteres af `_er_udloebet` i resolve-stien og af
    # fejningen.
    try:
        friske = dict(_load_approvals_state(_APPROVALS_STATE_KEY, {}) or {})
    except Exception:
        logger.warning("kunne ikke laese godkendelses-kortene fra disk — "
                       "falder tilbage paa processens egen kopi", exc_info=True)
        return dict(_PENDING_APPROVALS)
    # Hold processens kopi i takt, saa kode der stadig laeser dicten direkte
    # ikke ser noget aeldre end det vi lige har laest.
    _PENDING_APPROVALS.clear()
    _PENDING_APPROVALS.update(friske)
    return dict(friske)


def saet_godkendelse(approval_id: str, kort: dict) -> None:
    """Tilfoej ét kort — uden at overskrive den anden proces' kort."""
    from core.runtime import state_store as _ss
    with _ss.med_laas(_APPROVALS_STATE_KEY):
        aktuelle = dict(_load_approvals_state(_APPROVALS_STATE_KEY, {}) or {})
        aktuelle[approval_id] = kort
        _save_approvals_state(_APPROVALS_STATE_KEY, aktuelle)
        _PENDING_APPROVALS.clear()
        _PENDING_APPROVALS.update(aktuelle)


def fjern_godkendelse(approval_id: str) -> dict | None:
    """Fjern ét kort og giv det tilbage. `None` = det fandtes ikke."""
    from core.runtime import state_store as _ss
    with _ss.med_laas(_APPROVALS_STATE_KEY):
        aktuelle = dict(_load_approvals_state(_APPROVALS_STATE_KEY, {}) or {})
        kort = aktuelle.pop(approval_id, None)
        _save_approvals_state(_APPROVALS_STATE_KEY, aktuelle)
        _PENDING_APPROVALS.clear()
        _PENDING_APPROVALS.update(aktuelle)
        return kort


def _publicer_approval_requested(
    *, approval_id: str, tool: str, run_id: str, session_id: str, result: dict,
) -> None:
    """Haendelse naar et godkendelses-kort BLIVER LAVET.

    Der fandtes 496 ``tool.approval_resolved`` og nul paa anmodnings-siden
    (maalt 7/9-2026). Man kunne altsaa taelle hvad Bjoern havde svaret paa,
    aldrig hvad han var blevet spurgt om — saa «jeg fik ikke noget kort» var
    umuligt at efterproeve.

    Beviser ikke at kortet naaede skaermen. Men uden den er leveringen ikke
    engang maalbar, og det var betingelsen for at turde roere de sidste
    uportede veje. Self-safe: telemetri maa aldrig kunne forhindre kortet.
    """
    # ── Historikken (31/10-2026) ─────────────────────────────────────────
    # Kortet levede KUN i klientens `pendingApproval` og var væk efter reload.
    # Her — hvor BEGGE veje til et kort mødes, og hvor `_set_visible_approval_
    # state` allerede har gemt det fulde kort — skrives anmodningen ind i
    # samtalens historik. Self-safe: en fejlet persistering må aldrig forhindre
    # at kortet bliver vist.
    try:
        from core.services.approval_runtime import persist_approval_message
        _kort = _get_visible_approval_state(approval_id) or {}
        if _kort:
            persist_approval_message(
                approval_id=approval_id, kort=_kort, status="pending",
            )
    except Exception:
        logger.debug("kunne ikke persistere godkendelses-anmodning", exc_info=True)
    try:
        event_bus.publish("tool.approval_requested", {
            "approval_id": approval_id,
            "tool": tool,
            "run_id": run_id,
            "session_id": session_id,
            # Klassifikationen skiller «destruktiv» fra «aendrer systemet», saa
            # man kan se OM det er de farlige der forsvinder.
            "classification": str((result or {}).get("classification") or ""),
            "gate_type": str((result or {}).get("gate_type") or ""),
        })
    except Exception:  # pragma: no cover - telemetri maa ikke braekke flowet
        logger.debug("kunne ikke publicere tool.approval_requested", exc_info=True)


# `_persist_pending_approvals()` er FJERNET (25/9-2026, Jarvis' fund).
#
# Den skrev hele processens kopi til filen UDEN laas. Efter at
# `saet_godkendelse`/`fjern_godkendelse` blev laaste, stod de to
# tilbagevaerende kald lige efter en laast skrivning — altsaa redundante,
# og samtidig genindfoerte de praecis den fejlklasse laasen fjernede:
# skriver den anden proces et kort i vinduet mellem laase-udslippet og
# denne skrivning, bliver det overskrevet af vores kopi og tabt.
#
# Vinduet er mikroskopisk, men det sad paa de to steder hvor et kort
# BLIVER lavet — den mest kritiske sti der findes her.
#
# Der er nu ÉN vej til filen: accessorerne ovenfor.


# Boy Scout-udtrækning (2026-08-20): run-afslutningens sideeffekter bor nu i
# visible_runs_sections.run_finalization. Re-eksporteret her under det gamle
# navn så eksisterende call-sites/monkeypatches ikke knækker.
from core.services.visible_runs_sections.run_finalization import (  # noqa: E402
    advance_tool_lifecycle as _advance_tool_lifecycle,
    finalize_in_flight as _finalize_in_flight,
    finalize_run as _finalize_run,
)
# Run control state — udskilt til visible_runs_sections/run_control_state.py
# (Boy Scout before jarvis-brain-auto-inject added below). Re-exported
# from here so existing monkeypatches in tests/test_visible_runs_approval_resolution.py
# (visible_runs._set_visible_approval_state, etc.) fortsat virker.
from core.services.visible_runs_sections.approval_wait import (  # noqa: E402
    wait_for_approval,
)
from core.services.visible_runs_sections.run_control_state import (  # noqa: E402
    _VISIBLE_RUN_ACTIVE_KEY,
    _VISIBLE_RUN_APPROVAL_PREFIX,
    _VISIBLE_RUN_CONTROL_PREFIX,
    _get_active_visible_run_state,
    _get_visible_approval_state,
    _get_visible_run_control,
    _mark_visible_run_cancelled,
    _set_active_visible_run,
    touch_active_visible_run,
    mark_turn_closed,
    turn_is_open,
    _set_visible_approval_state,
    _set_visible_run_control,
    _visible_run_approval_key,
    _visible_run_cancelled,
    _visible_run_control_key,
    append_visible_run_steer,
    consume_visible_run_steers,
    _get_visible_client_tool_state,
    _set_visible_client_tool_state,
    resolve_visible_client_tool,
    relay_owns_open_run as _relay_owns_open_run,
)


# Tur-blokke: udskilt til core/services/visible_turn_blocks.py (Boy Scout,
# 2026-09-02). Re-eksporteret så kaldesteder og tests ikke brækker.
from core.services.visible_turn_blocks import (  # noqa: E402,F401
    _build_progress_blocks,
    _build_turn_blocks,
)


# Stuck-run liveness helpers udskilt til visible_runs_sections/run_liveness.py
# (Boy Scout, 6/12-2026). Re-eksporteret her for fuld bagudkompatibilitet.
from core.services.visible_runs_sections.run_liveness import (  # noqa: E402,F401
    _lever_i_anden_proces,
    _stilhed_siden_aktivitet,
    _stuck_run_dom,
)


from core.services.visible_run_types import VisibleRun  # compatibility re-export


@dataclass(slots=True)
class VisibleRunController:
    run_id: str
    lane: str
    provider: str
    model: str
    started_at: str
    user_message_preview: str
    cancelled: bool = False
    active_stream: object | None = None
    last_capability_id: str | None = None
    seen_simple_tool_call_signatures: set[str] = field(default_factory=set)
    # 2026-05-26: forwarded from VisibleRun.trust_all so operator_* tools
    # can skip per-call approval dialogs when the operator already
    # opted into "Trust All" in the JarvisX composer.
    trust_all: bool = False

    def attach_stream(self, stream: object) -> None:
        self.active_stream = stream

    def clear_stream(self) -> None:
        self.active_stream = None

    def cancel(self) -> None:
        self.cancelled = True
        stream = self.active_stream
        close = getattr(stream, "close", None)
        if callable(close):
            close()

    def is_cancelled(self) -> bool:
        if self.cancelled:
            return True
        return _visible_run_cancelled(self.run_id)


_VISIBLE_RUN_CONTROLLERS: dict[str, VisibleRunController] = {}
_LAST_VISIBLE_RUN_OUTCOME: dict[str, str] | None = None
_LAST_VISIBLE_CAPABILITY_USE: dict[str, object] | None = None


# Cross-proces liveness-vindue: et run regnes dødt hvis dets DB-heartbeat ikke
# er opdateret i dette antal sekunder. > længste enkelt-runde/tool-timeout (~60s)


# så et levende men langsomt run ikke fejlagtigt regnes dødt.
_VISIBLE_RUN_STALE_S = 75.0


def _thinking_for_round(run: "VisibleRun", exchanges: list | None) -> str:
    """Tænknings-tilstand for en agentisk FØLGE-runde.

    2026-09-05: `resolve_thinking_mode` klassificerer på brugerens besked alene.
    Det var harmløst indtil 4/9, hvor tilstanden faktisk begyndte at nå DeepSeek
    — før da tænkte modellen på hver tur uanset hvad. Nu betyder «fast» reelt
    ingen tænkning, og et «1» der vælger mellem to muligheder klassificeres som
    samtale. Bjørns session 5/9 kl. 06:05 lavede 11 runders filkirurgi på en
    protected identitets-fil med nul ræsonnering.

    En tur der har kaldt værktøjer ER arbejde, uanset hvordan beskeden lød.
    Derfor: opgradér «fast» → «think» fra det øjeblik turen har brugt et
    værktøj — men KUN når tilstanden var et gæt. Vælger Bjørn selv ⚡ Fast,
    står det ved magt hele turen.
    """
    mode = str(getattr(run, "thinking_mode", "think") or "think").strip().lower()
    if mode != "fast" or not getattr(run, "thinking_adaptive", False):
        return mode
    for exchange in exchanges or []:
        if getattr(exchange, "tool_calls", None):
            return "think"
    return mode


def is_visible_run_alive(run_id: str) -> bool:
    """Den AUTORITATIVE liveness-test — CROSS-PROCES.

    Et autonomt run kører i jarvis-RUNTIME, men /chat/active-runs serveres af
    jarvis-API. _VISIBLE_RUN_CONTROLLERS er per-proces, så api kan ikke se
    runtime's controller (Bjørn 2026-06-13 bug). Derfor:
      1) Samme proces → controlleren lever her (hurtig, sikker).
      2) Anden proces → den DELTE active-state's heartbeat (last_activity_at) er
         frisk. Et levende run touch'er den hvert par sekunder; et dødt holder op
         → udløber inden for _VISIBLE_RUN_STALE_S → klienten rydder hängende UI.
    """
    if not run_id:
        return False
    state = _get_active_visible_run_state() or {}
    if run_id in _VISIBLE_RUN_CONTROLLERS:
        # Selv en registreret controller kan vaere foraeldreloes: et run kan doe
        # uden at unregistrere (fx en afkoblet A3-traad der fejlede foer sit
        # finally). Stol derfor IKKE blindt paa registry'et — hvis den DELTE
        # heartbeat (last_activity_at) er stale ud over taersklen, er det en
        # zombie. Saa haenger /chat/active-runs ikke paa et doedt run (desktop-
        # aktivitetsprikker der aldrig slukker, Bjoern 2026-06-18).
        if str(state.get("run_id") or "") == str(run_id) and not state.get("cancelled"):
            ts0 = str(state.get("last_activity_at") or state.get("started_at") or "")
            if ts0:
                try:
                    from datetime import UTC as _U, datetime as _dt
                    age0 = (_dt.now(_U) - _dt.fromisoformat(ts0.replace("Z", "+00:00"))).total_seconds()
                    if age0 >= _VISIBLE_RUN_STALE_S:
                        return False
                except Exception:
                    pass
        return True
    try:
        from datetime import UTC, datetime

        def _alder_sekunder(ts: str) -> float | None:
            if not ts:
                return None
            try:
                return (
                    datetime.now(UTC)
                    - datetime.fromisoformat(ts.replace("Z", "+00:00"))
                ).total_seconds()
            except Exception:  # ukendt tidsformat = ukendt alder, ikke "frisk"
                return None

        # 1) Aktiv-slot'en — kun hvis den faktisk er MIN.
        if not state.get("cancelled") and str(state.get("run_id") or "") == str(run_id):
            alder = _alder_sekunder(
                str(state.get("last_activity_at") or state.get("started_at") or "")
            )
            if alder is not None:
                return alder < _VISIBLE_RUN_STALE_S

        # 2) Per-run-heartbeatet (29/10-2026). Aktiv-slot'en er ÉN plads: en kort
        #    tur kan tage den, og naar den er faerdig rydder `unregister_visible_run`
        #    pladsen — hvorefter denne funktion svarede False om et run der stadig
        #    koerte. Maalt to gange 29/10: den udskudte genstart ventede 5-8 s i
        #    stedet for 75 og draebte turen midt i svaret (14:51:40, 14:56:06).
        #    `visible_runs.control.<run_id>` kan ikke stjaeles, saa den er den
        #    autoritative kilde naar pladsen ikke er min.
        kontrol = _get_visible_run_control(run_id)
        if not kontrol or kontrol.get("cancelled") or kontrol.get("active") is False:
            return False
        alder = _alder_sekunder(
            str(
                kontrol.get("last_activity_at")
                or kontrol.get("updated_at")
                or kontrol.get("started_at")
                or ""
            )
        )
        return alder is not None and alder < _VISIBLE_RUN_STALE_S
    except Exception:
        return False


# Run control state functions: re-exported above from visible_runs_sections.run_control_state


# Klassifikationen af et afbrudt run bor nu i visible_run_interruption
# (Boy Scout-udskillelse 19/9-2026). Re-eksporteret, så importer ikke brækker.
from core.services.visible_run_interruption import classify_visible_run_interruption as _classify_visible_run_interruption  # noqa: E402,F401


# Watchdog-beslutningen bor nu i visible_runs_watchdog (Boy Scout-udskillelse,
# 17. aug 2026) og er SULT-BEVIDST: tavshed mens vores eget event-loop var blokeret
# er ikke bevis på en død provider. Re-eksporteret her, så eksisterende kaldere og
# test-patch-mål (…visible_runs._agentic_watchdog_timeout_reason) er uændrede.
from core.services.visible_runs_watchdog import (  # noqa: E402
    agentic_watchdog_timeout_reason as _agentic_watchdog_timeout_reason,
)


def _build_visible_input_with_scope(tool_scope: str, *args, **kwargs):
    """Byg post-tool-prompten MED runnets tool-scope sat i denne worker-traad.

    Maalt 22/10-2026: ``asyncio.to_thread`` kopierer event-loopets kontekst, og
    dér stod scopet tomt — ``set_tool_scope`` kaldes inde i pumpe-traaden, ikke
    i loopet. Resultatet var at FOERSTE bygning i et run fik «CHAT MODE», mens
    genbygningen 12 sek. senere fik «UDEN mode-signal»: samme run, samme
    session, samme traad. Prompten tabte altsaa sin egen orientering midt i
    turen, og det var den variant modellen svarede ud fra.

    Scopet saettes derfor eksplicit her, praecis som ``pump_first_pass`` og
    ``_pump_agentic`` goer det, og ryddes i ``finally`` saa executor-traaden
    ikke baerer det videre til en senere koersel.
    """
    if not tool_scope:
        return _build_visible_input(*args, **kwargs)
    from core.tools.tool_scoping import reset_tool_scope, set_tool_scope

    token = set_tool_scope(tool_scope)
    try:
        return _build_visible_input(*args, **kwargs)
    finally:
        reset_tool_scope(token)


def _log_round_tool_scope(
    run_id: str, round_num: int, run_scope: str, tool_defs,
) -> None:
    """Log hvilket tool-scope den agentiske runde FAKTISK koerte med.

    Maalt 20/12-2026: 4 af 8 runs skiftede ``tools_sha`` mellem runderne —
    chat-katalog (51 vaerktoejer) ↔ code-katalog (68). Telemetrien viser HVAD
    der blev sendt, ikke hvilket scope der var sat. Denne linje baerer begge:
    runnets eget scope (``pump_tool_scope``) og det ContextVar'en i
    worker-traaden faktisk holder (``current_tool_scope()``). ``tools_sha``
    beregnes som i ``cache_telemetry``, saa linjen kan matches mod
    telemetrien.

    Self-safe: en log-linje maa aldrig vaelte en tur.
    """
    try:
        import hashlib as _hl

        from core.tools.tool_scoping import current_tool_scope as _cur
        text = json.dumps(tool_defs or [], sort_keys=True, ensure_ascii=False)
        sha = _hl.sha256(text.encode("utf-8", "replace")).hexdigest()[:16]
        logger.info(
            "agentic-round-tool-scope run_id=%s round=%d run_scope=%s "
            "thread_scope=%s tools=%d tools_sha=%s",
            run_id, round_num, run_scope or "", _cur() or "",
            len(tool_defs or []), sha,
        )
    except Exception:
        logger.debug("tool-scope-log fejlede", exc_info=True)


def _no_reply_terminal(
    results: list, parts: list, *, batch_size: int | None = None,
) -> dict | None:
    """Er denne batch det terminale stilheds-udfald — eller blot et kald?

    Værktøjet har selv valideret og registreret sporet
    (`core/tools/no_reply_tools.py`, fail-closed). Her afgøres kun STRUKTUREN,
    og den er den samme som i `agentic_execution._no_reply_udfald`: stilhed er
    kun ærlig når der ikke er leveret tekst, og når kaldet står alene i sin
    batch. Ellers fortsætter turen som et normalt svar.

    Reglerne stod tidligere i to kopier med forskellig styrke: denne gren
    tjekkede kun tekst, mens `execute_agentic` også krævede et enkeltstående
    kald. Divergensen betød at `no_reply` kaldt sammen med `bash` tav i den
    ene vej og svarede i den anden — samme værktøj, to kontrakter.

    Returnerer payloaden når stilheden må ske, ellers ``None``.
    """
    if batch_size is not None and int(batch_size) != 1:
        return None
    if sum(len(str(p or "")) for p in (parts or [])) != 0:
        return None
    for _sr in (results or []):
        if not isinstance(_sr, dict):
            continue
        if str(_sr.get("tool_name") or "") != "no_reply":
            continue
        _res = _sr.get("result") or {}
        if not isinstance(_res, dict):
            continue
        if str(_res.get("status") or "") == "ok" and _res.get("tie") is True:
            return {
                "reason": str(_res.get("reason") or ""),
                "reaction": str(_res.get("reaction") or ""),
                "reaction_registered": bool(_res.get("reaction_registered")),
                "message_id": str(_res.get("message_id") or ""),
            }
    return None


def start_visible_run(
    message: str,
    session_id: str | None = None,
    approval_mode: str = "ask",
    thinking_mode: str = "think",
    force_user_id: str | None = None,
    tool_scope: str = "",
    provider_override: str = "",
    model_override: str = "",
    local_tool_exec: bool = False,
    surface: str = "",
    recovery_task_id: str = "",
    origin: str = "",
    consent_text: str | None = None,
) -> AsyncIterator[str]:
    """Begin a visible run.

    Args:
        consent_text: brugerens EGNE ord uden indsat (paste) tekst. None = hele
            beskeden er hans egen. Kun samtykke-klassifikatoren laeser den.
        recovery_task_id: opgavens id, naar denne tur er en GENOPTAGELSE.
            Uden den journalfoerer den indre koersel sig under sit EGET id
            (`mark_started` falder tilbage til `run_id`), og dens post baerer
            derfor ikke opgaven. Maalt 14/10-2026: `_afregn_genoptaget_run`
            laeste `task_id` fra den indre post, saa den fremmede sig selv —
            afregningen blev afvist, opgaven laa tilbage, leasemaalet udloeb,
            og dispatcheren tog den igen som generation 2 mens generation 1
            koerte. Foeres opgaven med herind, baerer BAADE wrapperen og den
            indre koersel den, og afregningen kan se hvad der er dens egen.
        surface: hvilken flade turen blev skrevet fra ("desk" | "mobil").
            Baeres med paa kørslen, saa en notifikation om den kan finde
            tilbage til den enhed han faktisk sad ved. Tom = ukendt.
        force_user_id: discord_id captured at request-time by the route
            handler (chat.py /chat/stream). Passed through to the async
            streaming generator so it can rebind workspace_context inside
            its body. CRITICAL: FastAPI's StreamingResponse iterates the
            generator AFTER the middleware has reset context, so without
            this rebind current_user_id() inside the generator is empty
            and operator_* tools dispatch to owner_user_id (Bjørn) by
            fallback — not the user who actually sent the request.
    """
    # Mid-run nudge interception (2026-05-13). If a visible run is already
    # active for THIS session, route the new message as a nudge instead of
    # starting a parallel run. Fixes the race: the user sends a midway-followup
    # ("are you still there?"), it starts a new session, Jarvis concludes
    # "he hung", responds, then the original run completes too — two
    # parallel realities on Discord. With this, the followup lands in
    # Jarvis' awareness; the active run continues; one coherent reply.
    normalized_session_id = (session_id or "").strip() or None
    try:
        active = _get_active_visible_run_state()
        # Stuck-state auto-clear (2026-05-26 Claude, extended 2026-05-27).
        # When a run dies without cleanly calling unregister_visible_run() —
        # autonomous auto-continuation that errors before finally-block, a
        # process restart mid-run, or a run that hangs in some toolloop —
        # the active_run state stays "active" in DB. Every subsequent chat
        # gets routed below as a "midway nudge" yielding nothing → user
        # sees "No response content returned" forever.
        #
        # Two-tier clear logic:
        #   (a) >5 min old AND no in-process controller → clear (run died
        #       in another process)
        #   (b) >10 min old regardless of controller → clear (controller
        #       may still be in this process's memory, but a 10+ min
        #       "active" run is almost certainly hung — real runs complete
        #       in seconds to a couple of minutes). The first version
        #       missed pause-pattern auto-continuation runs that registered
        #       their controller in jarvis-api itself.
        if active and bool(active.get("active")):
            stale_run_id = str(active.get("run_id") or "")
            still_alive = stale_run_id in _VISIBLE_RUN_CONTROLLERS
            from datetime import datetime as _dt2, UTC as _UTC2
            try:
                started = _dt2.fromisoformat(
                    str(active.get("started_at") or "").replace("Z", "+00:00")
                )
                if started.tzinfo is None:
                    started = started.replace(tzinfo=_UTC2)
                age_s = (_dt2.now(_UTC2) - started).total_seconds()
            except Exception:
                age_s = 99999.0  # malformed timestamp → treat as very old
            relay_open = _relay_owns_open_run(stale_run_id)
            # 27/10-2026: `still_alive` og `relay_open` er BEGGE lokale for
            # denne proces. Et wakeup-run lever i jarvis-runtime, så herfra
            # ser det dødt ud — og grenen ryddede det. Journalen er den
            # delte sandhed; den må kun overrule os når controlleren ikke er
            # her (er den her, er det vores eget run, og så er alderen et
            # lokalt og gyldigt signal).
            levende_ude = (not still_alive) and _lever_i_anden_proces(
                stale_run_id, str(normalized_session_id or ""))
            _stilhed_s = _stilhed_siden_aktivitet(stale_run_id, age_s)
            _skal_rydde, _rydde_grund = _stuck_run_dom(
                age_s=age_s, stilhed_s=_stilhed_s, still_alive=still_alive,
                relay_open=relay_open, levende_ude=levende_ude)
            if _skal_rydde:
                logger.warning(
                    "visible_runs: clearing stuck active_run %s "
                    "(age=%.0fs, stilhed=%.0fs, in_memory=%s, reason=%s)",
                    stale_run_id, age_s, _stilhed_s, still_alive, _rydde_grund,
                )
                # If the controller IS in memory, try to also cancel it so
                # any background work stops cleanly instead of zombie-ing.
                if still_alive:
                    try:
                        controller = _VISIBLE_RUN_CONTROLLERS.get(stale_run_id)
                        if controller is not None:
                            controller.cancel()
                    except Exception:
                        pass
                _set_active_visible_run({})
                active = {}
        # Same-session zombie-slot clear (2026-06-18 Claude). Hvis active_run
        # for DENNE session peger på en kørsel der ALLEREDE er afsluttet i DB
        # (completed/error/finished_at sat), så er slottet en zombie: kørslen
        # lukkede, men unregister_visible_run() kørte aldrig (typisk fordi
        # SSE-streamen blev droppet da mobilen baggrundede / skærmen sov, så
        # generatorens finally ikke nåede at rydde slottet). Resultat: hver
        # ny besked i de næste 120s blev midway-nudge't ind i en død kørsel →
        # INTET svar (Bjørn 18. jun, mobil-companion). En afsluttet kørsel må
        # aldrig blokere → ryd straks og start frisk run nedenfor.
        if (active and bool(active.get("active"))
                and not bool(active.get("cancelled"))
                and normalized_session_id
                and str(active.get("session_id") or "") == normalized_session_id):
            _zid = str(active.get("run_id") or "")
            try:
                # ÉT navn, ikke to definitioner. Denne inline-udgave var den
                # oprindelige; `run_er_terminal` blev udledt af den til
                # nedluknings-sweepen, og saa stod der to steder der begge
                # svarede paa «hvad er terminalt». Det er praecis den form der
                # gav fire udgaver af «hvad er paastanden» i nat: naeste
                # terminale status skulle tilfoejes to steder, og kun det ene
                # havde et navn nogen kunne greppe efter. (Jarvis' fund.)
                #
                # `is True` bevarer den gamle fail-closed-semantik praecist:
                # baade «ikke terminal» og «kunne ikke afgoeres» giver False.
                from core.services.visible_runs_outcomes import run_er_terminal
                _terminal = run_er_terminal(_zid) is True
            except Exception:
                _terminal = False
            if _terminal:
                logger.warning(
                    "visible_runs: same-session active_run %s already terminal in DB "
                    "(zombie slot, unregister missed) — clearing and proceeding fresh",
                    _zid,
                )
                if _zid in _VISIBLE_RUN_CONTROLLERS:
                    try:
                        _zctrl = _VISIBLE_RUN_CONTROLLERS.get(_zid)
                        if _zctrl is not None:
                            _zctrl.cancel()
                    except Exception:
                        pass
                _set_active_visible_run({})
                active = {}
        # Same-session, fresh-message safety: if the active_run for THIS
        # session has no controller in memory anymore, it died without
        # clearing state. Do not midway-nudge into a dead run -- treat
        # it as cleared and let the request start a fresh run below.
        # Bug pattern: user types in webchat, gets "No response content
        # returned" until 5-min auto-clear OR until Discord race-clears
        # the global slot. Caught 2026-05-28.
        if (active and bool(active.get("active"))
                and not bool(active.get("cancelled"))
                and normalized_session_id
                and str(active.get("session_id") or "") == normalized_session_id
                and str(active.get("run_id") or "") not in _VISIBLE_RUN_CONTROLLERS
                and not _relay_owns_open_run(str(active.get("run_id") or ""))
                # 27/10-2026: de to tests ovenfor er BEGGE lokale for denne
                # proces. Et wakeup-run fødes i jarvis-runtime og er derfor
                # usynligt her — uden denne tredje test ryddede vi et LEVENDE
                # run og startede et parallelt (målt 13 gange på 14 dage).
                and not _lever_i_anden_proces(
                    str(active.get("run_id") or ""), normalized_session_id)):
            logger.warning(
                "visible_runs: same-session active_run %s has no live controller, "
                "clearing and proceeding with fresh run",
                active.get("run_id"),
            )
            _set_active_visible_run({})
            active = {}
        if (active and bool(active.get("active"))
                and not bool(active.get("cancelled"))
                and normalized_session_id
                and str(active.get("session_id") or "") == normalized_session_id):
            # 2026-06-10 (Claude): kun midway-nudge når runet ER ungt nok
            # til at være levende. Bjørn så i juni 2026 webchat-freezes:
            # SSE-streamen blev zombie (uden klient-disconnect-signal),
            # active_run bestod, hans næste besked blev midway-nudge'd
            # uden synlig respons → han måtte pinge via Discord for at
            # bryde låsen. Med 30-sek loft starter en ny besked frisk
            # run hvis det gamle run hænger.
            try:
                from datetime import datetime as _dt3, UTC as _UTC3
                _started = _dt3.fromisoformat(
                    str(active.get("started_at") or "").replace("Z", "+00:00")
                )
                if _started.tzinfo is None:
                    _started = _started.replace(tzinfo=_UTC3)
                _age_s = (_dt3.now(_UTC3) - _started).total_seconds()
            except Exception:
                _age_s = 99999.0
            # 2026-06-10 v2 (Claude): bumpet fra 30 → 120 sek. 30 sek var
            # for kort i praksis — agentic runs med tool-loops (ssh,
            # subprocess, lange API calls) tager rutinemæssigt 60-90 sek
            # og var ikke hung. Bjørn så Jarvis-runs dø midt-i-arbejde
            # når han sendte et "?" check mens Jarvis var i tool-loop.
            # 120 sek = "to minutter, en visible-run skulle have lukket"
            # — beholder beskyttelse mod zombie SSE'er der hænger 5+ min,
            # uden at angribe legitime lange runs.
            _stale_threshold_s = 120.0
            if (_age_s > _stale_threshold_s
                    and not _relay_owns_open_run(str(active.get("run_id") or ""))
                    # 27/10-2026: alderen er målt LOKALT. Et wakeup-run der
                    # har kørt i tre minutter i jarvis-runtime er ikke
                    # «stale» — det er bare usynligt herfra. Journalen
                    # afgør, og et run der rører sig er levende uanset alder.
                    and not _lever_i_anden_proces(
                        str(active.get("run_id") or ""), normalized_session_id)):
                logger.warning(
                    "visible_runs: same-session active_run %s is stale "
                    "(age=%.0fs > %.0fs) — clearing and proceeding with fresh run",
                    active.get("run_id"), _age_s, _stale_threshold_s,
                )
                # Cancel the (presumably hung) controller if still in memory
                _stale_rid = str(active.get("run_id") or "")
                if _stale_rid in _VISIBLE_RUN_CONTROLLERS:
                    try:
                        _ctrl = _VISIBLE_RUN_CONTROLLERS.get(_stale_rid)
                        if _ctrl is not None:
                            _ctrl.cancel()
                    except Exception:
                        pass
                _set_active_visible_run({})
                # Falder igennem til normal run-start nedenfor.
            else:
                from core.runtime.settings import load_settings as _ls_mr
                if _ls_mr().nudge_system_enabled:
                    from core.services.outbound_nudges import push_nudge
                    push_nudge(
                        source="user_midway_followup",
                        kind="other",
                        message=str(message or "").strip(),
                        importance="high",
                        parent_session_id=normalized_session_id,
                        parent_message_id=str(active.get("run_id") or ""),
                    )

                    async def _midway_ack() -> AsyncIterator[str]:
                        # Yield nothing visible — the user message lands in the
                        # session as normal (via the API's message-append path)
                        # but no run is started. Jarvis sees it as nudge in his
                        # awareness when the current run completes its next turn.
                        if False:
                            yield ""
                        return
                    return _midway_ack()
    except Exception:
        # Never block normal flow on nudge-routing failure
        pass

    settings = load_settings()
    # Per-request provider/model-override (rolle-bevidst routing, 2026-06-13):
    # member→ollama, owner→valg. Route-handleren har allerede rolle-tjekket og
    # clampet member til ollama+flash/pro:cloud, så her bruger vi bare override'en
    # hvis sat, ellers global config (daemons/heartbeat påvirkes ikke).
    # Tråd 1-konsument: central_router_adapt anvender lært routing-præference bag flag (default OFF →
    # uændret; rolle-clampet override vinder ALTID). Selektionen er nu centraliseret (var inline-dubleret).
    from core.services.central_router_adapt import resolve_visible_model as _resolve_vm
    _vis_provider, _vis_model = _resolve_vm(
        provider_override=provider_override, model_override=model_override,
        default_provider=settings.visible_model_provider, default_model=settings.visible_model_name)

    # FINDES den model hos den udbyder? (2026-09-09)
    #
    # `ollama/glm-5.2` kørte 162 gange mellem 20. juli og i dag og svarede TOMT
    # hver eneste gang: HTTP 200, nul tokens, ingen fejl, ingen faktura. På
    # ollama hedder modellen `glm-5.2:cloud`. Runnet blev markeret `completed`,
    # så fejlen lignede en succes i enhver optælling.
    #
    # Et eksplicit valg skal STADIG vinde — men «dit valg vinder» er ikke det
    # samme som «dit valg tjekkes aldrig». Entydigt suffiks oversættes; ellers
    # fejler vi HØJT, fordi et tomt svar er værre end en fejlbesked.
    #
    # Kaster aldrig: en utilgængelig udbyder er ikke en forkert model.
    _model_problem = ""
    try:
        from core.services.model_pair_resolver import resolve_safe as _resolve_par
        _vis_provider, _vis_model, _model_problem = _resolve_par(_vis_provider, _vis_model)
    except Exception:
        logger.warning("model-par-tjek fejlede — lader parret gaa", exc_info=True)

    if _model_problem:
        async def _afvis_model() -> AsyncIterator[str]:
            yield _sse("error", {
                "type": "error",
                "error": _model_problem,
                "hint": "Vælg en anden model, eller brug det fulde navn.",
            })
            yield _sse("done", {"type": "done", "status": "failed"})
        logger.warning("visible-run afvist: %s", _model_problem)
        return _afvis_model()

    # ÉN model pr. session (3/10-2026) — se `session_model_pin`. Laasen sidder
    # EFTER par-valideringen, saa det der laases altid er et gyldigt par, og
    # et eksplicit valg fra klienten vinder stadig: det laases i stedet, saa
    # hans valg ogsaa holder paa NAESTE tur.
    try:
        from core.services import session_model_pin as _smp
        if provider_override or model_override:
            _smp.pin(normalized_session_id, _vis_provider, _vis_model)
            _pin_kilde = "eksplicit"
        else:
            _vis_provider, _vis_model, _pin_kilde = _smp.resolve(
                normalized_session_id, _vis_provider, _vis_model)
        logger.info("visible-model session=%s %s/%s kilde=%s",
                    normalized_session_id, _vis_provider, _vis_model, _pin_kilde)
    except Exception:
        logger.warning("model-laas fejlede — bruger routerens valg", exc_info=True)
    # Adaptiv tænkning (12. jul): 'think' fik deepseek til at ræsonnere ~9s FØR svar på
    # HVER tur — også simpel snak. resolve_thinking_mode skruer kode/opgave→think, resten→
    # fast (−9s TTFT); eksplicit fast/deep fra klienten respekteres. Kill-switch:
    # adaptive_thinking_enabled=False. Self-safe → falder tilbage til requested.
    _requested_thinking = (thinking_mode or "think").strip().lower()
    try:
        from core.services.central_prompt_composer import resolve_thinking_mode
        _resolved_thinking = resolve_thinking_mode(message or "", thinking_mode)
    except Exception:
        _resolved_thinking = _requested_thinking
    # Eksplicit fast/deep fra klienten er Bjoerns valg og maa aldrig overskrives.
    _thinking_was_adaptive = _requested_thinking not in ("fast", "deep")
    run = VisibleRun(
        run_id=f"visible-{uuid4().hex}",
        lane=settings.primary_model_lane,
        provider=_vis_provider,
        model=_vis_model,
        user_message=(message or "").strip() or "Tom synlig forespoergsel",
        session_id=normalized_session_id,
        trust_all=(approval_mode == "trust"),
        thinking_mode=_resolved_thinking,
        thinking_adaptive=_thinking_was_adaptive,
        local_tool_exec=bool(local_tool_exec),
        user_id=str(force_user_id or ""),
        surface=str(surface or "").strip().lower(),
        origin=str(origin or "").strip().lower(),
        tool_scope=str(tool_scope or "").strip().lower(),
        consent_text=consent_text,
    )
    # KERNE-FORRANG (2026-07-22): markér den synlige tur som aktiv i HELE dens levetid
    # (assembly + streaming) via en in-proces gate, så private baggrunds-LLM-lag
    # (inner_voice_shadow m.fl.) udskyder deres arbejde og IKKE sulter denne turs
    # SSE-læser via GIL-contention (bevist: DeepSeek 621ms isoleret → 9052ms under
    # baggrunds-tråde). enter ved første iteration, exit i finally (også ved klient-
    # drop/abort → GeneratorExit rammer finally). Se visible_stream_gate.
    _inner_stream = _stream_visible_run(
        run,
        force_user_id=force_user_id,
        tool_scope=tool_scope,
        recovery_task_id=recovery_task_id,
    )

    from core.services.visible_stream_gate_wrapper import gate_visible_stream

    return gate_visible_stream(_inner_stream)


# Autonome runs (starter + observation) er flyttet til core/services/visible_autonomous_run.py
# (Boy Scout, 2026-10-07; filen var 7.539 linjer). Re-eksporteret under de gamle navne, saa kaldere og
# tests der importerer/monkeypatcher dem her virker uaendret.
# DOVEN RE-EKSPORT (8/11-2026). Blokken var en haard import paa modulniveau,
# men `visible_autonomous_run` importerer selv `visible_runs` i toppen — saa de
# to moduler kunne ikke importeres ISOLERET. Maalt: `import
# core.services.visible_autonomous_run` fejlede med «partially initialized
# module», mens `import core.services.visible_runs` virkede. Fejlen var derfor
# usynlig i drift (tjenesten importerer altid den anden vej foerst) og blev
# foerst fanget af deployets stikproeve, som importerer hvert aendret modul
# alene — den faeldede deployet 8/11 kl. 20:17.
#
# PEP 562 `__getattr__` bevarer begge navne for alle kaldere
# (`from core.services.visible_runs import start_autonomous_run`) uden at
# kraeve importen ved modul-load.
_LAZY_AUTONOM = ("_observe_autonomous_run", "start_autonomous_run")


def __getattr__(name: str):
    """Doven re-eksport af de autonome run-symboler (se note ovenfor)."""
    if name in _LAZY_AUTONOM:
        from core.services import visible_autonomous_run as _va

        return getattr(_va, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def _compact_llm_for_run(prompt: str) -> str:
    """Call the compact LLM for run-level summarisation (monkeypatchable)."""
    from core.context.compact_llm import call_compact_llm
    return call_compact_llm(prompt, max_tokens=400, tillad_betalt=True)  # komprimering: Bjoerns valg 19/8 — resumeet ER hans hukommelse


def _handle_compact_command(run: "VisibleRun") -> str:
    """/compact: komprimér nu og giv Jarvis en besked at svare paa.

    Gaar gennem den faelles indgang (core.context.kompaktering, 18/9-2026) —
    samme opsummering, samme fremdrifts-vaern og samme spor som den automatiske.
    Foer havde kommandoen sin egen prompt uden kvalitets-gate og uden mekanisk
    fallback.
    """
    try:
        from core.context.kompaktering import komprimer_session
        cr = komprimer_session(run.session_id or "", udloeser="kommando")
        if cr:
            return (
                f"Jeg har netop komprimeret vores samtalehistorik. "
                f"{cr.freed_tokens} tokens freed. Confirm briefly."
            )
        return "Intet nyt at komprimere — den seneste opsummering daekker allerede historikken."
    except Exception as exc:
        return f"Komprimering mislykkedes: {exc}"


from core.services.visible_lifecycle_stream import work_content_stream  # noqa: E402


@work_content_stream
async def _stream_visible_run(
    run: VisibleRun,
    *,
    force_user_id: str | None = None,
    tool_scope: str = "",
    recovery_task_id: str = "",
) -> AsyncIterator[str]:
    # Rebind workspace_context if the caller captured user_id at request
    # time. FastAPI's StreamingResponse iterates this generator AFTER the
    # jarvisx_user_routing middleware has reset context (the `finally`
    # block fires when call_next returns the response object, which is
    # before the body actually streams). Without rebinding here, any
    # current_user_id() call inside the body returns "" and operator_*
    # tools fall back to owner_user_id (owner). Result: another user asks Jarvis
    # to open Facebook → opens on the owner's desktop. Bug surfaced 2026-05-28.
    _ws_token = None
    if force_user_id:
        try:
            from core.identity.users import find_user_by_discord_id
            from core.identity.workspace_context import set_context
            user = find_user_by_discord_id(force_user_id)
            if user is not None:
                _ws_token = set_context(
                    workspace_name=user.workspace,
                    user_id=user.discord_id,
                    user_display_name=user.name,
                )
            else:
                # Unknown user_id passed — refuse to silently default.
                # The handler should never call us with a bogus id, but if
                # it does, we'd rather operator-tools fail loud than dispatch
                # to owner.
                _ws_token = set_context(
                    workspace_name="public",
                    user_id=force_user_id,
                    user_display_name="",
                )
        except Exception as exc:
            # Best-effort: if context binding fails, continue without it.
            # operator-tools will fall through to owner-fallback (existing
            # behaviour), which is the same as if force_user_id wasn't passed.
            #
            # MEN DEN MAA IKKE VAERE TAVS (4/11-2026). Maalt: 647 af 5.491
            # `tool.invoked` (13 %) bar `user_id=UKENDT`, og moenstret var PR.
            # RUN — hele runs manglede ejeren, mens naboerne i samme session
            # havde den. Runnets egen raekke i `visible_runs` HAR ejeren (den
            # skrives af samme `force_user_id`), saa bindingen her maa vaere
            # faldet. Uden en loglinje kan «set_context fejlede» ikke skelnes
            # fra «noget nulstillede konteksten undervejs», og begge veje
            # ender samme sted: operator-vaerktoejer falder tilbage til EJEREN.
            # Alle 647 var Bjoerns egne, saa faldet var tilfaeldigvis rigtigt —
            # for en anden bruger ville det ikke vaere det (bug'en fra
            # 2026-05-28, som kommentaren ovenfor beskriver).
            logger.warning(
                "visible-run %s: workspace-binding fejlede for user_id=%s — "
                "operator-vaerktoejer falder tilbage til ejeren: %s",
                run.run_id, force_user_id, exc,
            )
            _ws_token = None

    # Tool-scope (chat/cowork/code) sættes her — inde i generator-body'en der
    # kører UNDER iteration — så get_tool_definitions() (kaldt dybt i
    # visible_model) ser scopet via ContextVar. Samme StreamingResponse-
    # timing-grund som workspace-rebind ovenfor. "chat" → begrænset allowlist.
    if tool_scope:
        try:
            from core.tools.tool_scoping import set_tool_scope
            set_tool_scope(tool_scope)
        except Exception:
            pass
    # jarvis-code Path B (local_tool_exec): sæt surface-flaget så prompten injicerer
    # jarvis-codes egen 3-lags-toolbox-forklaring (native/runtime_*/operator_*).
    try:
        from core.tools.tool_scoping import set_local_exec
        set_local_exec(bool(getattr(run, "local_tool_exec", False)))
    except Exception:
        pass

    # Bind session_id ind i konteksten (bevar role fra middleware/gateway) så
    # effective_role kan slå en aktiv TOTP-override op under tool-scoping.
    # Samme generator-timing-grund som tool-scope ovenfor.
    if run.session_id:
        try:
            from core.identity.workspace_context import set_session_id
            set_session_id(run.session_id)
        except Exception:
            pass

    # Trusted-folder kontekst (code-scope): læs session-workspace + trust-tilstand
    # og sæt request-scopet ContextVar, så execute_tool kan gate skrive/exec.
    # K9: markér om DENNE koersel er uovervaaget, saa `bash` kan kraeve
    # indespaerring frem for at koere frit naar sandkassen mangler. Samme
    # run-scopede moenster som workspace-trust nedenfor — og ikke et opslag paa
    # `autonomous-`-praefikset, som er en konvention og ikke en sandhed.
    try:
        from core.services.run_autonomy_context import (
            set_autonomous, set_run_identity, set_user_present,
        )
        set_autonomous(bool(getattr(run, "autonomous", False)))
        set_run_identity(run.run_id, getattr(run, "origin", ""))
        # KALDETS EGEN IDENTITET (7/12-2026): `run_autonomy_context` bærer
        # run_id, men `inference_identity`-ContextVar'en — som `record_cost`
        # læser attempt_id/producer/purpose fra — blev aldrig sat her. Målt i
        # drift: `primary` og `agentic_round` havde 0 % attempt_id-dækning,
        # mens cheap-lanerne havde 100 %. Bindes FØR `copy_context()` tages til
        # pump-tråden, så første pas arver den uden selv at sætte den.
        try:
            from core.services.inference_identity import bind as _bind_ident
            _bind_ident("visible_run", "user_turn")
        except Exception:
            pass
        # TILSTEDEVÆRELSE (19/10-2026): en vækning der lander i Bjørns samtale
        # skal arve den sessions værktøjssæt — ikke behandles som et
        # baggrunds-run. Udledt af SESSIONEN, ikke af oprindelsen; se
        # `autonomous_tool_policy.presence_for_run`.
        from core.tools.autonomous_tool_policy import presence_for_run
        set_user_present(presence_for_run(run))
    except Exception:
        pass

    # For alle andre scopes ryddes konteksten, så en tidligere code-runs trust
    # ikke lækker ind i et chat-run i samme worker-context.
    try:
        from core.services.workspace_trust import (
            set_trust_context, clear_trust_context, is_trusted,
        )
        if tool_scope == "code":
            from core.services.chat_sessions import get_chat_session
            _sess = get_chat_session(run.session_id) if run.session_id else None
            _wk = (_sess or {}).get("workspace_kind") or ""
            _wr = (_sess or {}).get("workspace_root") or ""
            set_trust_context(
                kind=_wk, root=_wr,
                trusted=is_trusted(force_user_id, _wk, _wr),
            )
        else:
            clear_trust_context()
    except Exception:
        pass

    # ── /compact command ──────────────────────────────────────────────────
    if run.user_message.strip().lower() == "/compact":
        run.user_message = _handle_compact_command(run)

    # ── SessionStart-hook ────────────────────────────────────────────────
    # Fyrer paa sessionens FOERSTE tur. `inject` haefter opstart-kontekst paa;
    # `block` afvises bevidst her — at naegte en hel session ved dens foerste
    # ord er en stoerre magt end en hook boer have, og «bliv ved»-dommen hoerer
    # til Stop. Vi honorerer altsaa kun det vi ogsaa mener.
    try:
        from core.services import lifecycle_hooks as _lh_ss
        if "SessionStart" in _lh_ss.WIRED_EVENTS and _lh_ss.hooks_for("SessionStart"):
            from core.services.chat_sessions import recent_chat_session_messages
            _tidligere = recent_chat_session_messages(run.session_id, limit=3) or []
            _foerste = len([m for m in _tidligere
                            if (m.get("role") if isinstance(m, dict) else "") == "assistant"]) == 0
            if _foerste:
                _ssd = await _lh_ss.fire_async(
                    "SessionStart", {"session_id": str(run.session_id or "")},
                    user_id=str(force_user_id or ""))
                if _ssd.get("action") == "inject" and _ssd.get("message"):
                    run.user_message = (
                        f"{run.user_message}\n\n[HOOK]\n{_ssd['message']}")
    except Exception as _ss_exc:
        logger.warning("SessionStart-hook fejlede: %r", _ss_exc)

    # ── UserPromptSubmit-hook ────────────────────────────────────────────
    # Foerste af jarvis-codes ni livscyklus-hooks der kobles. Stedet er valgt
    # fordi BEGGE domme kan honoreres her: `run.user_message` er stadig
    # foranderlig, og intet er bygget endnu. `block` afslutter turen med
    # hookens egen besked; `inject` haefter kontekst paa foer prompt-assembly.
    #
    # Vi kobler kun det vi kan honorere — se `lifecycle_hooks.WIRED_EVENTS`.
    try:
        from core.services import lifecycle_hooks as _lh
        if "UserPromptSubmit" in _lh.WIRED_EVENTS:
            _hook_dom = await _lh.fire_async(
                "UserPromptSubmit",
                {"prompt": run.user_message, "session_id": str(run.session_id or "")},
                user_id=str(force_user_id or ""))
            if _hook_dom.get("action") == "block":
                _besked = str(_hook_dom.get("message") or
                              "Turen blev stoppet af en hook.")
                _persist_session_assistant_message(run, _besked)
                yield _sse("delta", {"type": "delta", "run_id": run.run_id,
                                     "delta": _besked})
                yield _sse("done", {"type": "done", "run_id": run.run_id,
                                    "status": "blocked_by_hook",
                                    "input_tokens": 0, "output_tokens": 0})
                return
            if _hook_dom.get("action") == "inject" and _hook_dom.get("message"):
                from core.services.run_trailing import runtime_instruction_message
                run.user_message = (
                    f"{run.user_message}\n\n"
                    f"{runtime_instruction_message('[HOOK] ' + str(_hook_dom['message']))['content']}")
            # Kun naar en hook faktisk gjorde noget — en linje pr. tur ville
            # vaere stoej, og den almindelige vej er «ingen hooks».
            if _hook_dom.get("action") != "allow":
                logger.info("hook-UserPromptSubmit run_id=%s dom=%s",
                            run.run_id, _hook_dom.get("action"))
    except Exception as _lh_exc:
        logger.warning("UserPromptSubmit-hook FEJLEDE: %r", _lh_exc)

    # ── Social labilizer (Fase 2 of generative autonomy) ─────────────────
    # Modulate pressure-vectors based on user input BEFORE prompt assembly
    # so cognitive_state sees the updated weather. A kind word flattens
    # longing; a critique sharpens caution; "hvordan har du det" sharpens
    # self-anchor. Killswitch-gated; no-op when generative_autonomy_enabled
    # is False. Wrapped: failures here must never break the visible chat.
    try:
        from core.services.social_labilizer import labilize_pressures_from_user_message
        labilize_pressures_from_user_message(run.user_message, run_id=run.run_id)
    except Exception:
        pass

    # ── Session topic tracker ──────────────────────────────────────────
    # Extract and accumulate topics from each user turn so Jarvis
    # remembers what we've discussed even after /compact. Lightweight:
    # regex-based, no LLM call. Every N turns, persists to DB.
    try:
        from core.services.session_topic_tracker import track_session_topics
        track_session_topics(
            session_id=run.session_id,
            run_id=run.run_id,
            user_message=run.user_message,
        )
    except Exception:
        pass

    controller = register_visible_run(run)
    trace = _start_visible_execution_trace(run)
    _set_orb_phase("think")

    # Discord run-start: tænd «skriver…»-indikatoren i stedet for at skrive
    # i kanalen. Frem til 26/9-2026 sendte vi "💭 modtaget — arbejder på
    # det..." her, plus en watchdog-linje hvert 30. sek, plus en
    # "🔧 Runde N: … — fortsætter..."-linje pr. værktøjsrunde. Bjørn:
    # linjerne «gavner ikk andet end rod» — ét svar gav otte Runde-linjer
    # ovenover selve teksten. Indikatoren siger det samme (Jarvis er i live)
    # uden at efterlade en besked i kanalen. Den fornyes hvert 8. sek af
    # _typing_loop og slukkes først når svaret sendes, så den dækker hele
    # kørslen — også de 3+ min hvor første LLM-kald tænker, som var grunden
    # til at linjen blev indført 11/6-2026.
    try:
        if run.session_id:
            from core.services.discord_gateway import (
                get_discord_channel_for_session,
                start_discord_typing,
            )
            _dc_channel_start = get_discord_channel_for_session(run.session_id)
            if _dc_channel_start:
                start_discord_typing(_dc_channel_start)
    except Exception as _dc_start_exc:
        logger.debug(
            "discord-startup-typing fejl run_id=%s: %s",
            run.run_id, _dc_start_exc,
        )
    # Journalfør den synlige tur og dens composer-indstillinger samlet.
    from core.services.visible_run_journal import mark_visible_run_started
    mark_visible_run_started(
        run, tool_scope=tool_scope, force_user_id=force_user_id,
        recovery_task_id=recovery_task_id,
    )
    event_bus.publish(
        "runtime.visible_run_started",
        {
            "run_id": run.run_id,
            "lane": run.lane,
            "provider": run.provider,
            "model": run.model,
            "status": "started",
            "started_at": controller.started_at,
        },
    )
    # CUTOFF-HUL LUKKET (maalt 9/9-2026): `try` startede FOERST her nede,
    # 85 linjer efter det foerste yield. Et klient-drop i de to foerste
    # chunks ramte derfor ingen oprydning — ingen nedgradering, ingen
    # incident, ingen besked — og runnet blev staaende paa den optimistiske
    # standard `completed` uden svar. Initialiseringerne er hejst op hertil,
    # saa `finally` ALTID har sine navne bundet, og `try` daekker nu ogsaa
    # de foerste frames.

    _step_counter = 0
    result = None
    visible_output_text = ""
    # Tilstandsmaskinen er udskilt til `visible_run_outcome_state.py` (Boy
    # Scout). De tre variable herunder er nu VISNINGER ind i den, så de mange
    # aflæsninger længere nede kan blive stående uændret — men beslutningen og
    # dens vagt kan ikke længere komme ud af trit.
    from core.services.visible_run_outcome_state import (
        CANCELLED as _CANCELLED_STATUS,
        RunOutcomeState as _ROS,
    )
    _outcome_state = _ROS()
    # RUNTIME-CUTOFF-ROD (Bjørn 4. jul): en run der når `finally` UDEN at have
    # passeret et finaliserings-punkt (agentisk done / non-agentisk done) blev
    # behandlet som 'completed' pga. default'en ovenfor → _post_process fyrede
    # completed+tom → survival, provider-AGNOSTISK (kimi/deepseek tool-ture
    # afbrydes midt-flugt: GeneratorExit ved klient-drop, CancelledError, eller en
    # BaseException der ikke fanges af `except Exception`). Flaget sættes True LIGE
    # FØR hvert done-yield; er det stadig False i finally = runnet blev afbrudt →
    # markér 'interrupted' (ikke completed) så survival ALDRIG fyrer på en halv run.
    # [CUTOFF-TRACE] Livscyklus-breadcrumb: opdateres ved hver fase så finally-downgrade
    # kan vise HVOR CancelledError ramte (tool-exec / agentic-runde / finalisering).
    _run_stage = "init"
    # 2/11-2026: filteret og turen deler ÉN Kilder-instans. Filteret laves her,
    # FØR nogen søgning er kørt, saa kilderne kan ikke kendes nu — de fyldes af
    # `TurnAccumulator.registrer_web_kilder` mens turen kører, og filteret ser
    # dem fordi det holder den samme beholder.
    from core.services.citation_markorer import Kilder as _Kilder
    from core.services.context_proveniens import memory_i_kontekst as _mem_i_kontekst

    # 2/11-2026: `memcite` blev godkendt uden kontrol af om memory overhovedet
    # var i den aktuelle modelkontekst — kommentaren paastod at «runtime
    # afgjorde det», men der fandtes ingen at spoerge. Proben spoerger
    # `context_proveniens`, som `prompt_contract` registrerer i naar den
    # bygger [HUKOMMELSE]. En CALLABLE og ikke et flag: prompten bygges EFTER
    # dette punkt, saa en bool ville vaere False for evigt.
    _turn_kilder = _Kilder(
        memory_probe=lambda: _mem_i_kontekst(run.session_id or "")
    )
    markup_buffer = FirstPassOutputFilter(_turn_kilder)
    # Flade-frigivelsesgate (2/12-2026): streaming-projektionen af den SAMME
    # kontrakt persistensen bruger (`jarvis_ui_guard.normalisér`). En uafsluttet
    # `jarvis-ui`-fence holdes tilbage til den er komplet, saa raa JSON aldrig
    # naar skaermen mens databasen faar den degraderede form. Importeret her og
    # ikke i modul-toppen: visible_runs importeres af sin egen outcome-modul, og
    # et top-level import ville lukke cirklen.
    from core.services.flade_stream_gate import FladeReleaseGate
    from core.services.flade_render_ack_state import enabled as _surface_identity_enabled

    _surface_identity_pilot = _surface_identity_enabled()
    _flade_gate = FladeReleaseGate(run_id=str(run.run_id or ""), fail_closed=True,
                                   identity_enabled=_surface_identity_pilot)

    _collected_native_tool_calls: list[dict] = []
    # Tur-niveau blok-akkumulatorer (spec: content_json). _a_tool_calls/_a_parts
    # nulstilles pr. runde → holder kun SIDSTE runde. Disse samler HELE turens
    # ordnede tool-aktivitet (first-pass + alle agentiske runder) til én blok-array
    # der persisteres ved run-slut. Rent additivt/side-effekt-frit; en fejl her må
    # ALDRIG bryde et live run (append-helper er try/except-indkapslet).
    # Turens content-blokke i den raekkefoelge de opstod
    # (core/services/visible_turn_accumulator.py). Udskilt 2026-09-09 efter Boy
    # Scout-reglen — fem loese variabler og fire lukninger blev ét objekt.
    from core.services.visible_turn_accumulator import TurnAccumulator
    _turn = TurnAccumulator(kilder=_turn_kilder, content_protocol=True)
    _flade_gate.fejlsink = _turn.flade_fejl_arbejde
    from core.services.visible_surface_gate import bind_surface_gate
    _gate_feed, _gate_afslut, _surface_fields = bind_surface_gate(run, _turn, _flade_gate)

    # Akkumuleret first-pass-tekst + degenerations-vagt i ét objekt
    # (core/services/visible_first_pass_text.py).
    from core.services.visible_first_pass_text import FirstPassText
    _fp_text = FirstPassText()
    _all_first_pass_reasoning: list[str] = []   # kun til observation/telemetri
    _degenerated_reason: str | None = None

    try:
        yield _sse(
            "run",
            {
                "type": "run",
                "run_id": run.run_id,
                "lane": run.lane,
                "provider": run.provider,
                "model": run.model,
                "status": "started",
                # HVEM startede turen (11/11-2026). Klienten kan ikke afgøre
                # det af sig selv: en wakeup lander i SAMME session som turen
                # der lige sluttede, og dens run-id er nyt — præcis som en ny
                # runde i brugerens egen tur. Uden dette felt gættede reduceren
                # «runde», og wakeup'ens tekst strømmede ind i den FORRIGE turs
                # besked indtil appen blev genstartet. Tom = brugerens egen tur.
                "origin": str(getattr(run, "origin", "") or ""),
            },
        )
        # Rundens fødsel (autoritativ identitet, se visible_round_identity): første pas er runde 0.
        from core.services.visible_round_identity import begin_round as _begin_round
        _rf = _begin_round(run.run_id, _turn, 0)
        if _rf:
            yield _rf
        yield _sse(
            "working_step",
            {
                "type": "working_step",
                "run_id": run.run_id,
                "action": "thinking",
                "detail": f"Thinking via {run.provider}/{run.model}",
                "step": 0,
                "status": "running",
            },
        )

        # Her kaldte turen `auto_compact.maybe_auto_compact_session`, der har
        # returneret False siden 18/7 — en slukket anden komprimator. Fjernet
        # 18/9-2026: der er én komprimerings-sti (core.context.kompaktering),
        # og den maaler selv til Centralen.
        try:
            # Run the synchronous model stream in a thread so SSE
            # frames are flushed to the client as each token arrives.
            _sentinel = object()
            queue: asyncio.Queue = asyncio.Queue()
            loop = asyncio.get_event_loop()

            import time as _fptime
            _fp_t0 = _fptime.monotonic()

            from core.services.visible_first_pass_pump import pump_first_pass

            def _pump_model_stream() -> None:
                pump_first_pass(
                    run, controller=controller, tool_scope=tool_scope or "",
                    loop=loop, queue=queue, sentinel=_sentinel,
                    stream_fn=stream_visible_model,
                )

            _run_stage = "first_pass_streaming"
            # KONTEKST-PROPAGATION (2026-07-22, målt rod): run_in_executor kopierer IKKE
            # ContextVars til worker-tråden (py3.11). _pump_model_stream bygger tools via
            # get_tool_definitions() som læser current_tool_scope() — uden kontekst ser den
            # DEFAULT-scope "" → ALLE 126 tools (17.751 tok!) i stedet for code-scopets ~22.
            # Målt på Bjørns rå jarvis-code-payload: tools = 56% af prompten pga dette.
            # copy_context() fanger tool_scope/local_exec/workspace fra generatoren (sat @~1237)
            # så tool-bygningen i worker-tråden ser det RIGTIGE scope. Samme mønster som
            # prompt_contract's _measured_submit.
            import contextvars as _cv_pump
            _pump_ctx = _cv_pump.copy_context()
            thread_future = loop.run_in_executor(None, lambda: _pump_ctx.run(_pump_model_stream))

            from core.services import visible_run_firstpass as _fp
            _fp_first = False
            _fp_beat = 0
            _fp_opgivet = False
            _FP_KEEPALIVE_S = _fp.KEEPALIVE_S
            while True:
                try:
                    item = await asyncio.wait_for(queue.get(), timeout=_FP_KEEPALIVE_S)
                except asyncio.TimeoutError:
                    # Første token ikke kommet endnu. Send livstegn så klienten IKKE
                    # timer ud (~20s) og river forbindelsen før første byte
                    # (Bjørn 2026-06-17 "spinner drejer ~20s → død").
                    if not _fp_first:
                        _ventet = _fptime.monotonic() - _fp_t0
                        # LOFTET (14/9-2026). Fire af Bjørns kørsler døde samme aften
                        # efter 907, 908, 924 og 940 sekunder uden ét tegn på skærmen.
                        # httpx' læse-timeout kunne aldrig fyre, fordi udbyderen sendte
                        # keepalive — ca. 41 bytes hvert 8. sekund. Den målte BYTES.
                        # Ingen målte FREMDRIFT.
                        if _fp.loft_naaet(_ventet):
                            _fp_opgivet = True
                            _besked = _fp.opgiv_tekst(
                                _ventet, provider=run.provider, model=run.model)
                            logger.error("[firstpass-loft] run=%s %s", run.run_id, _besked)
                            try:
                                controller.cancel()
                            except Exception:
                                logger.debug("kunne ikke standse pumpen for %s",
                                             run.run_id, exc_info=True)
                            yield _sse("error", {"type": "error", "error": _besked,
                                                 "hint": "Prøv igen, eller vælg en anden udbyder."})
                            yield _sse("done", {"type": "done", "status": "failed"})
                            break
                        _fp_beat += 1
                        try:
                            touch_active_visible_run(run.run_id)
                        except Exception:
                            pass
                        yield _sse("heartbeat", {
                            "type": "heartbeat",
                            "run_id": run.run_id,
                            # Loopet kan ikke se OM ventetiden ligger i prompt-bygningen
                            # eller i udbyderens socket. Den gamle kode paastod det
                            # foerste uanset hvad og narrede mig selv i aften.
                            "phase": _fp.hjerteslag_fase(_ventet),
                            "elapsed_s": int(_ventet),
                            "beat": _fp_beat,
                        })
                    continue
                if not _fp_first:
                    _fp_first = True
                    # Prompten er bygget nu — send hvilke skills runtimen lagde i
                    # den, og gem dem i beskeden (skill_relevance_surface).
                    from core.services.skill_relevance_surface import skill_flade_event
                    _skill_flade = skill_flade_event(run.user_message)
                    if _skill_flade:
                        _turn.skill_surface = _skill_flade
                        yield _sse("skill_surface", {**_skill_flade, "run_id": run.run_id})
                    logger.warning("[firstpass-trace] run=%s FIRST item efter %.1fs: %s",
                                   run.run_id, _fptime.monotonic() - _fp_t0, type(item).__name__)
                if item is _sentinel:
                    break
                if isinstance(item, Exception):
                    raise item
                if controller.is_cancelled():
                    _rem_cancel = _flade_gate.feed(markup_buffer.flush()) + _flade_gate.flush()
                    if _rem_cancel:
                        _turn.add_text(_rem_cancel)
                    from core.services.visible_runs_sections.delivery_settlement import (
                        persist_cancelled_prefix,
                    )
                    _cancel_reason = (
                        "user-cancelled" if _visible_run_cancelled(run.run_id)
                        else "client-disconnect"
                    )
                    visible_output_text = persist_cancelled_prefix(
                        run,
                        turn=_turn,
                        outcome_state=_outcome_state,
                        cancel_reason=_cancel_reason,
                        fallback_text=_fp_text.text,
                        update_first_pass_trace=True,
                    )
                    for cancelled_chunk in _cancel_visible_run(run):
                        yield cancelled_chunk
                    await thread_future
                    return
                if isinstance(item, VisibleModelDelta):
                    # ── Degenerations-guard (2026-06-23) ───────────────────────
                    # Provider-agnostisk: dræb model-repetitions-løkker ved kilden
                    # (var 147KB "probe_ollama"-skrald streamet+persisteret). Tjek
                    # periodisk (billigt) på akkumuleret first-pass-tekst.
                    _is_deg, _deg_why = _fp_text.feed(item.delta)
                    if _is_deg:
                        try:
                            controller.cancel()
                        except Exception:
                            pass
                        try:
                            from core.services import followup_observer as _fo_deg
                            _fo_deg.note_degeneration(
                                run.run_id, provider=run.provider,
                                model=run.model, reason=_deg_why,
                                chars=len(_fp_text))
                        except Exception:
                            pass
                        logger.warning(
                            "degeneration-abort run_id=%s: %s",
                            run.run_id, _deg_why)
                        _degenerated_reason = _deg_why
                        break
                    safe_text, _surfaces, _degradations = _gate_feed(markup_buffer.feed(item.delta))
                    if safe_text:
                        _turn.note_text()
                        _turn.add_text(safe_text, _degradations)
                        _set_orb_phase("speak")
                        yield _sse(
                            "delta",
                            {
                                "type": "delta",
                                "run_id": run.run_id,
                                "delta": safe_text,
                                **_surface_fields(_surfaces, _degradations, safe_text),
                            },
                        )
                    continue
                if isinstance(item, VisibleModelReasoningDelta):
                    # Live tanke fra FØRSTE pas. SSE v2 folder den ud som en
                    # thinking-blok (visible_runs_sse_v2._open_thinking_block),
                    # præcis som opfølgnings-runderne har gjort siden juni.
                    # Ræsonnering persisteres fortsat via result.reasoning_content
                    # ved `done` — denne gren er ren visning.
                    if item.delta:
                        _all_first_pass_reasoning.append(item.delta)
                        # Tanken hoerer med i turens blokke, paa SIN plads.
                        _turn.add_thinking(item.delta)
                        yield _sse("reasoning_delta", {
                            "type": "reasoning_delta",
                            "run_id": run.run_id,
                            "delta": item.delta,
                        })
                    continue
                if isinstance(item, VisibleModelToolCalls):
                    _collected_native_tool_calls = item.tool_calls
                    # ÉN markør PR. VÆRKTØJ, ikke pr. batch. Native batch-exec
                    # leverer alle kald i ét item; med kun én markør undertalte
                    # loggen tools, _trust_interleave faldt, og hele turen røg i
                    # fallback — tools først, ét samlet tekstblok til sidst.
                    # Præcis den fejl Bjørn så efter streaming (2026-09-02).
                    for _tc in (item.tool_calls or []):
                        _turn.note_tool(_tc)
                    _turn.close_segment()
                    continue
                if isinstance(item, VisibleModelStreamDone):
                    result = item.result
                    remaining, _surfaces, _degradations = _gate_afslut(markup_buffer.flush())
                    # 2/11-2026: fundene blev samlet i kontrakten og kastet
                    # vaek her. Nu foelger de med turen videre til tracet.
                    _turn.registrer_citationer(markup_buffer.fundet)
                    if remaining:
                        _turn.add_text(remaining, _degradations)
                        yield _sse(
                            "delta",
                            {
                                "type": "delta",
                                "run_id": run.run_id,
                                "delta": remaining,
                                **_surface_fields(_surfaces, _degradations, remaining),
                            },
                        )
                    _update_visible_execution_trace(
                        run,
                        {
                            "provider_first_pass_status": "completed",
                            "provider_call_count": 1,
                            "first_pass_input_tokens": item.result.input_tokens,
                            "first_pass_output_tokens": item.result.output_tokens,
                            # 2/11-2026: citationerne laa i en liste uden
                            # laesere. Her er sporet der faktisk bliver laest
                            # — kun sat naar der ER noget at vise, saa en
                            # almindelig tur ikke faar et tomt felt med.
                            **(
                                {"citationer": list(_turn.citationer)}
                                if _turn.citationer
                                else {}
                            ),
                        },
                    )
                    break

            await thread_future
        except VisibleModelStreamCancelled:
            _rem_cancel = _flade_gate.feed(markup_buffer.flush()) + _flade_gate.flush()
            if _rem_cancel:
                _turn.add_text(_rem_cancel)
            from core.services.visible_runs_sections.delivery_settlement import (
                persist_cancelled_prefix,
            )
            _cancel_reason = (
                "user-cancelled" if _visible_run_cancelled(run.run_id)
                else "client-disconnect"
            )
            visible_output_text = persist_cancelled_prefix(
                run,
                turn=_turn,
                outcome_state=_outcome_state,
                cancel_reason=_cancel_reason,
                fallback_text=_fp_text.text,
                update_first_pass_trace=True,
            )
            for cancelled_chunk in _cancel_visible_run(run):
                yield cancelled_chunk
            return
        except VisibleModelRateLimited as exc:
            bounded_message = (
                str(exc) or "Backend is temporarily unavailable. Please try again."
            )
            stage_error = f"first-pass-provider-error: {bounded_message}"
            _update_visible_execution_trace(
                run,
                {
                    "provider_first_pass_status": "failed",
                    "provider_error_summary": bounded_message,
                    "provider_call_count": 1,
                },
            )
            _persist_session_assistant_message(run, bounded_message)
            _outcome_state.mark("failed", error=stage_error)
            set_last_visible_run_outcome(
                run,
                status="failed",
                error=stage_error,
            )
            for failure_chunk in _fail_visible_run(run, stage_error):
                yield failure_chunk
            return
        except Exception as exc:
            # ── Autonom-fallback (Task 10) ────────────────────────────────────
            # KUN autonome (heartbeat-udløste, ingen bruger) runs: en fejlet
            # first-pass model-stream faldes igennem til den GRATIS cheap-lane
            # pool, så den autonome loop ikke knækker. Synlige (bruger-
            # tilstedeværende) runs rører ALDRIG dette — _maybe_fallback_for_
            # autonomous returnerer None for dem, og exception propagerer
            # PRÆCIS som før (uændret adfærd). Selve pool-gaten sidder i
            # helperens eget flag (non_visible_ollama_fallback_enabled, default
            # OFF): flag OFF → helper re-raiser → vi får None → dagens adfærd.
            _auto_fb = _maybe_fallback_for_autonomous(run, exc)
            if _auto_fb is not None:
                _outcome_state.mark("completed")
                for _fb_chunk in _complete_visible_run_from_fallback(run, _auto_fb):
                    yield _fb_chunk
                return
            from core.services.visible_runs_error_messaging import (
                friendly_provider_error_message,
            )
            raw_message = str(exc) or type(exc).__name__
            user_message = friendly_provider_error_message(exc)
            stage_error = f"first-pass-provider-error: {raw_message}"
            logger.warning("visible_runs first-pass provider error: %s", raw_message)
            # Slip model-laasen (3/10-2026). Uden dette ville en model der er
            # nede kile sessionen fast: hver tur ville vaelge den igen, fejle,
            # og laasen aldrig aendre sig. Naeste tur laaser routerens nye valg.
            try:
                from core.services import session_model_pin as _smp_rel
                _smp_rel.release(str(run.session_id or ""),
                                 grund=f"provider-fejl: {raw_message[:80]}")
            except Exception:
                logger.warning("kunne ikke slippe model-laasen", exc_info=True)
            _update_visible_execution_trace(
                run,
                {
                    "provider_first_pass_status": "failed",
                    "provider_error_summary": raw_message,
                    "provider_call_count": 1,
                },
            )
            _persist_session_assistant_message(run, user_message)
            _outcome_state.mark("failed", error=stage_error)
            set_last_visible_run_outcome(
                run,
                status="failed",
                error=stage_error,
            )
            for failure_chunk in _fail_visible_run(run, stage_error):
                yield failure_chunk
            return

        if result is None and _degenerated_reason:
            # Degenerations-guard dræbte streamen ved kilden (model-loop). Ærligt,
            # synligt svar i stedet for 147KB skrald ELLER en kryptisk provider-fejl.
            stage_error = f"degeneration-aborted: {_degenerated_reason}"
            _deg_user_msg = (
                "Jeg kørte i en gentagelses-løkke og stoppede mig selv før det "
                "blev til skrald. Spørg igen, så svarer jeg rent.")
            _update_visible_execution_trace(
                run,
                {
                    "provider_first_pass_status": "degeneration_aborted",
                    "provider_error_summary": _degenerated_reason,
                    "provider_call_count": 1,
                },
            )
            _persist_session_assistant_message(run, _deg_user_msg)
            _outcome_state.mark("failed", error=stage_error)
            set_last_visible_run_outcome(run, status="failed", error=stage_error)
            for failure_chunk in _fail_visible_run(run, stage_error):
                yield failure_chunk
            return

        if result is None:
            stage_error = "first-pass-provider-error: Visible model stream completed without final result"
            _outcome_state.mark("failed", error=stage_error)  # ellers overskriver _post_process (finally) med "completed"+tom → falsk survival
            _update_visible_execution_trace(
                run,
                {
                    "provider_first_pass_status": "failed",
                    "provider_error_summary": "Visible model stream completed without final result",
                    "provider_call_count": 1,
                },
            )
            set_last_visible_run_outcome(
                run,
                status="failed",
                error=stage_error,
            )
            for failure_chunk in _fail_visible_run(run, stage_error):
                yield failure_chunk
            return

        # ── Prosa-tool-call-redning (tool-leak-fix 2026-06-21) ──────────────
        # Nogle modeller (deepseek-v4-flash) skriver tool-kald som prosa i teksten
        # i stedet for strukturerede tool_calls. Konvertér `[navn]: {json}`-kald (kun
        # for REGISTREREDE tools) til ægte kald så de eksekverer, og fjern dem fra
        # teksten så presentation_invariant ikke blokerer svaret. Guarded: rører kun
        # noget når der IKKE var native kald og der faktisk findes prosa-kald.
        if not _collected_native_tool_calls and result is not None and getattr(result, "text", ""):
            try:
                from core.services.prose_tool_calls import extract_prose_tool_calls
                from core.tools.simple_tools import _TOOL_HANDLERS as _ptc_handlers
                _cleaned_text, _prose_calls = extract_prose_tool_calls(
                    result.text, _ptc_handlers.keys(),
                )
                if _prose_calls:
                    _collected_native_tool_calls = _prose_calls
                    result.text = _cleaned_text
                    logger.warning(
                        "prose-tool-call-redning (first-pass): konverterede %d "
                        "prosa-kald run_id=%s", len(_prose_calls), run.run_id,
                    )
            except Exception as _ptc_exc:
                logger.debug("prose-tool-call-parse fejlede: %s", _ptc_exc)

        # ── Resend-på-tom (2026-06-23, Bjørn option 1 — runtime KURERER) ─────
        # Provider-AGNOSTISK: en transient tom first-pass (intet svar, ingen tools,
        # ingen prosa-kald) gen-spørges ÉN gang. Idempotent — intet blev eksekveret.
        # Transient → lykkes oftest. execute_visible_model er SYNKRON → kør i tråd
        # (ellers fryser --workers 1 API'et). Bærer fuld kontekst via session_id.
        _first_pass_hollow_retried = False
        # Genoptag HOEJST én gang pr. tur paa baggrunds-output. Uden loftet
        # kunne en snakkesalig shell holde turen i live i det uendelige.
        _bg_resumed_this_turn = False
        # Samme loft for Stop-hooken: én genoptagelse pr. tur.
        _stop_hook_resumed = False
        if (result is not None and not _collected_native_tool_calls
                and not (getattr(result, "text", "") or "").strip()):
            try:
                from core.services.visible_model import (
                    execute_visible_model as _exec_rs,
                )
                # #1453-KUR (2026-06-30): en tom first-pass (content+reasoning=0)
                # er DeepSeeks dokumenterede tom-completion-bug på thinking-modeller
                # — og den er STICKY: re-spørg med SAMME thinking-model → bliver tom
                # igen (verificeret på Bjørns council-spørgsmål, tomt 2×). Resend nu
                # med den NON-thinking compat-alias (deepseek-chat) som ikke har
                # #1453 → den formulerer svaret. Andre providere: uændret resend.
                # Valget af gen-spørge-mål bor i first_pass_recovery (udskilt
                # 5/9 efter Boy Scout-reglen).
                from core.services.first_pass_recovery import resend_target
                _rs_provider, _rs_model, _rs_thinking = resend_target(
                    run.provider, run.model)
                _rs = await asyncio.to_thread(
                    _exec_rs, message=run.user_message, provider=_rs_provider,
                    model=_rs_model, session_id=run.session_id,
                    thinking_mode=_rs_thinking)
                _rs_text = (getattr(_rs, "text", "") or "").strip()
                try:
                    from core.services import followup_observer as _fo_rs
                    _fo_rs.note_resend(run.run_id, provider=_rs_provider,
                                       model=_rs_model, recovered=bool(_rs_text))
                except Exception:
                    pass
                if _rs_text:
                    result = _rs
                    logger.warning(
                        "resend-recovered tom first-pass run_id=%s model=%s (%d tegn)",
                        run.run_id, _rs_model, len(_rs_text))
                    yield _sse("delta", {"type": "delta", "run_id": run.run_id,
                                         "delta": _rs_text})
            except Exception as _rs_exc:
                logger.debug("resend-på-tom fejlede: %s", _rs_exc)

        # ── Tomt løfte på FØRSTE pas (5/9-2026) ─────────────────────────────
        # Værnet mod tomme løfter bor inde i followup-loopet, og hele det loop
        # ligger inde i `if _collected_native_tool_calls:`. Et første pas der
        # svarer med prosa og INTET værktøjskald sprang derfor loopet over — og
        # værnet så det aldrig. Det er præcis Bjørns cutoff: «Lad mig bekræfte
        # config'en» → turen slut, intet kaldt, status=completed.
        #
        # Kuren spejler resend-på-tom lige ovenfor: ét ekstra forsøg, med
        # nudget lagt i beskeden, så han får chancen for at gøre det han lige
        # lovede. Lykkes det ikke, står svaret som det var — vi gør aldrig
        # turen værre end den var.
        if (result is not None and not _collected_native_tool_calls
                and not _first_pass_hollow_retried):
            try:
                from core.services.first_pass_recovery import first_pass_is_hollow
                if first_pass_is_hollow(getattr(result, "text", ""), 0):
                    _first_pass_hollow_retried = True
                    from core.services import followup_observer as _fo_hp
                    from core.services.hollow_promise_round import note_detected as _hp_det
                    # MAALT, ikke kureret — og det er en bevidst forskel.
                    #
                    # Foerste udgave gen-spurgte via `execute_visible_model` med
                    # nudget i beskeden. Den vej har INGEN tools-parameter: det er
                    # en ren tekst-completion, saa `tool_calls` er tom pr.
                    # konstruktion og kuren kunne aldrig lykkes. Den brugte et fuldt
                    # modelkald pr. tomt loefte til ingenting — samme klasse fejl som
                    # den den skulle rette: kode der ser levende ud og strukturelt
                    # ikke kan gøre noget. Maalt: 3 forsoeg, 0 loest.
                    #
                    # Et aegte nudge skal gaa gennem followup-loopet, som annoncerer
                    # tools og kan tvinge tool_choice (dér virker det 4 af 4). Indtil
                    # den vej er bygget, REGISTRERER vi kun — saa Centralen kan taelle
                    # dem aerligt frem for at vi lader som om de bliver kureret.
                    _hp_det(run_id=run.run_id, provider=str(run.provider or ""),
                            model=str(run.model or ""), round_index=0,
                            session_id=str(run.session_id or ""), forced=True)
                    # Nudget gaar ad `stream_visible_model` — samme vej som foerste
                    # pas, og dermed den ENESTE der annoncerer vaerktoejer. Falder der
                    # kald ud, overtager maskineriet nedenfor dem som var de kommet
                    # med det samme; ellers staar svaret som det var.
                    from core.services.first_pass_recovery import nudge_for_tool_calls
                    _hp_calls = await asyncio.to_thread(
                        nudge_for_tool_calls,
                        message=run.user_message, provider=run.provider,
                        model=run.model, session_id=run.session_id,
                        thinking_mode=run.thinking_mode,
                        tool_scope=tool_scope or "",
                        local_exec=bool(getattr(run, "local_tool_exec", False)))
                    _hp_resolved = bool(_hp_calls)
                    if _hp_resolved:
                        _collected_native_tool_calls = _hp_calls
                    _fo_hp.note_hollow_promise(
                        run.run_id, provider=run.provider, model=run.model,
                        round_index=0, session_id=str(run.session_id or ""),
                        resolved=_hp_resolved)
                    try:
                        from core.services.hollow_promise_round import (
                            note_outcome as _hp_out,
                        )
                        _hp_out(run_id=run.run_id, provider=str(run.provider or ""),
                                model=str(run.model or ""), round_index=0,
                                session_id=str(run.session_id or ""), forced=True,
                                tool_calls=len(_hp_calls))
                    except Exception:
                        pass
                    logger.warning(
                        "first-pass-hollow-promise run_id=%s model=%s → %d tool-kald "
                        "efter nudge", run.run_id, run.model, len(_hp_calls))
            except Exception as _hp_exc:
                logger.debug("first-pass-hollow-kur fejlede: %s", _hp_exc)

        capability_plan = _extract_capability_plan(result.text)

        # ── Native tool_calls: execute directly via simple_tools ──
        # _round_extra_tools holds names added by load_more_tools calls (any round);
        # merged into next-round tool_definitions inside the agentic loop.
        _round_extra_tools: list[str] = []
        if _collected_native_tool_calls:
            _run_stage = "native_tool_exec"
            # Mark initial "thinking" step done so it moves to top of done list
            yield _sse("working_step", {
                "type": "working_step",
                "run_id": run.run_id,
                "action": "thinking",
                "step": 0,
                "status": "done",
            })
            # ── Announce → execute → heartbeat pump (extracted to visible_tool_exec,
            #    Boy-Scout 2026-07-19). Announces each tool as a working_step, re-asserts
            #    the load-bearing ContextVars (scope/session_id/override) VERBATIM before
            #    copy_context, runs the batch in a worker thread with a 5s keepalive
            #    heartbeat, and — when run.local_tool_exec — registers each call with the
            #    broker + emits a first-class tool_call so the jarvis-code client runs it.
            _fp_batch_out: dict = {}
            async for _frame in run_tool_batch(
                _collected_native_tool_calls,
                run=run, loop=loop, tool_scope=tool_scope,
                step_counter=_step_counter,
                heartbeat_interval_s=5.0,
                heartbeat_phase="first_pass_tools",
                out=_fp_batch_out,
                # Autoritativ rundeidentitet (8/12-2026): noeglen er mintet ved
                # rundens FOEDSEL ovenfor og baeres herfra ind i exec-vejen.
                # Foer blev den rekonstrueret af step_counter, hvilket gav en
                # ANDEN noegle end den klienten og SSE-ledningen kender.
                round_key=getattr(_turn, "round_key", None),
            ):
                yield _frame
            simple_results = _fp_batch_out["results"]
            _step_counter = _fp_batch_out["step_counter"]

            # Detect first-pass load_more_tools so the agentic loop can include
            # the requested tools in its next round.
            for _lm_sr in (simple_results or []):
                try:
                    if str(_lm_sr.get("tool_name") or "") != "load_more_tools":
                        continue
                    _lm_added = (_lm_sr.get("result") or {}).get("added") or []
                    for _lm_n in _lm_added:
                        if _lm_n and _lm_n not in _round_extra_tools:
                            _round_extra_tools.append(str(_lm_n))
                    # 2026-09-05: laasen holdt et hentet vaerktoej ved til
                    # naeste tur i stedet for at tvinge en ny hentning.
                    # 30/9-2026: det — og fletten nedenfor — springes over naar
                    # `visible_tools_frozen` er sat, for begge aendrer arrayet,
                    # og arrayet ligger foer hele samtalen. Se
                    # `hentede_vaerktoejer.py` for maalingen og killswitchen.
                    if _lm_added:
                        from core.services.hentede_vaerktoejer import udvid_laasen
                        udvid_laasen(run.session_id, [str(n) for n in _lm_added])
                except Exception:
                    pass

            if simple_results:
                _update_visible_execution_trace(
                    run,
                    {
                        "argument_binding_mode": "native-tool-call",
                        "native_tool_call_count": len(simple_results),
                    },
                )

                # Settle the cards while the completed command is still the
                # newest fact.  Prompt assembly can be slow, but it must not
                # hold a finished result hostage behind its own work.
                _published: dict = {}
                _approval_visible_input_pre = None
                async for _frame in publish_first_pass_results(
                    simple_results,
                    run=run,
                    step_counter=_step_counter,
                    out=_published,
                ):
                    yield _frame
                    if (_published.pop("approval_snapshot_needed", False)
                            and _approval_visible_input_pre is None):
                        # We resume here only after the approval_request frame
                        # has been handed outward.  Complete the stable
                        # pre-result snapshot before the resolver may append
                        # role=tool in another request/thread.
                        _approval_visible_input_pre = await asyncio.to_thread(
                            _build_visible_input_with_scope,
                            tool_scope or "",
                            run.user_message,
                            session_id=run.session_id,
                            provider=run.provider,
                            model=run.model,
                            caller_phase="post_tool",
                        )
                _resolved_result_texts = _published["resolved_result_texts"]

                # Capture base messages BEFORE any tool results are appended to DB.
                # This gives us the correct conversation up to (but not including)
                # the assistant's tool_calls, which we add manually below.
                # If we called _build_visible_input AFTER appending tool messages,
                # those messages would appear in the wrong order and duplicated.
                from core.services.ollama_visible_prompt import (
                    serialize_ollama_chat_messages,
                )
                # Post-tool assembly reuses the turn cache when its safety
                # fingerprint still matches.  A miss/expiry/unsafe rebuild is
                # measured separately; keep it off the event loop and retain
                # the five-second heartbeat while that worker is active.
                if _approval_visible_input_pre is None:
                    _bvi_task = asyncio.ensure_future(asyncio.to_thread(
                        _build_visible_input_with_scope,
                        tool_scope or "",
                        run.user_message,
                        session_id=run.session_id,
                        provider=run.provider,
                        model=run.model,
                        caller_phase="post_tool",
                    ))
                    _bvi_start = time.monotonic()
                    _bvi_beats = 0
                    while not _bvi_task.done():
                        try:
                            await asyncio.wait_for(asyncio.shield(_bvi_task), timeout=5.0)
                        except asyncio.TimeoutError:
                            _bvi_beats += 1
                            try:
                                touch_active_visible_run(run.run_id)
                            except Exception:
                                pass
                            yield _sse("heartbeat", {
                                "type": "heartbeat",
                                "run_id": run.run_id,
                                "phase": "prompt_assembly_postool",
                                "elapsed_s": int(time.monotonic() - _bvi_start),
                                "beat": _bvi_beats,
                            })
                    visible_input_pre = await _bvi_task
                else:
                    visible_input_pre = _approval_visible_input_pre
                base_messages = serialize_ollama_chat_messages(visible_input_pre)
                # Turens hale. ALT der opstaar undervejs — styringer,
                # nudges, hook-noter, baggrunds-noter, per-runde-vink —
                # hoerer HER og ikke paa base_messages. Se run_trailing for
                # hvad det kostede at have dem det forkerte sted.
                from core.services.run_trailing import RundeHale
                _tur_hale = RundeHale()

                # ── Cache-boundary drift observer (harness Part B, Mechanism A) ──
                # Zero prompt mutation: hash the STATIC system message (base_messages[0])
                # and flag same-shape byte drift that would silently bust prefix-caching.
                try:
                    if base_messages:
                        import hashlib as _hl_cb
                        _sys_content = str(base_messages[0].get("content") or "")
                        from core.services.cache_boundary_observer import observe_static_prefix
                        observe_static_prefix(
                            provider=getattr(run, "provider", "") or "",
                            model=getattr(run, "model", "") or "",
                            section_shape=(_sys_content.count("\n\n"),),
                            static_prefix_sha=_hl_cb.sha256(_sys_content.encode("utf-8")).hexdigest(),
                        )
                except Exception:
                    pass

                # Persist tool results to session DB after all approvals are resolved.
                # 2026-05-24 (Claude): skip when resolve_pending_approval already
                # persisted (chat_persisted=True flag in approval state). This
                # avoids duplicate role=tool messages when the user approves
                # while the stream is still active — both code paths used to
                # race to append.
                if run.session_id:
                    for _idx, sr in enumerate(simple_results):
                        result_text = _resolved_result_texts.get(_idx, sr.get("result_text", ""))
                        if not result_text:
                            continue
                        if sr.get("status") in ("duplicate_suppressed", "gate_blocked"):
                            continue
                        # Check if approval-path already persisted this tool result
                        _aid = sr.get("approval_id") or ""
                        if _aid:
                            try:
                                _astate = _get_visible_approval_state(str(_aid)) or {}
                                if _astate.get("chat_persisted"):
                                    continue
                            except Exception:
                                pass
                        # 2026-06-29 (loop-not-blocked): append_chat_message er en
                        # SYNKRON DB-skrivning (save_tool_result + INSERT + et par
                        # fire-and-forget signal-motorer). Den kørte direkte på
                        # translate_to_v2's event-loop-tråd lige EFTER tool-eksekvering
                        # → frøs loopet → _ping_loop kunne ikke fyre → last_append_at
                        # frøs → active-runs flippede runnet not-live (rod bag
                        # "desk-spinner/mobil-takeover" under tool-runder). Offload til
                        # en worker-tråd så ping/keepalive bliver ved. Samme exception-
                        # type propageres til samme handler (to_thread re-raiser i den
                        # ventende frame); rækkefølge + semantik uændret.
                        try:
                            await asyncio.to_thread(
                                append_chat_message,
                                session_id=run.session_id,
                                role="tool",
                                content=result_text,
                                full_content=str(sr.get("result_text_full") or ""),
                                tool_name=str(sr.get("tool_name") or ""),
                                tool_arguments=dict(sr.get("arguments") or {}),
                                run_id=str(run.run_id or ""),
                            )
                        except Exception as _tool_persist_exc:
                            # VAERKTOEJET HAR ALLEREDE KOERT. Foer var dette kald uvogtet,
                            # saa en `ValueError("chat session not found")` fra
                            # `append_chat_message` draebte HELE turen — efter at bash
                            # havde aendret filer, men foer nogen kunne se hvad der skete.
                            # Fem offer-ture doede saadan 11/9-2026, alle foer de naaede
                            # den agentiske loekke.
                            #
                            # Kontrakten fandtes allerede: `_append_chat_message_with_retry`
                            # dokumenterer at permanente fejl propageres "til caller, som
                            # fyrer persist_failed-nerven". To kaldesteder (5050, 5685)
                            # honorerer den. Dette gjorde ikke.
                            #
                            # Vi degraderer i stedet for at doe: resultatet er tabt for
                            # historikken, men turen kan stadig fortaelle hvad den gjorde.
                            # (Jarvis' maaling, 11/9-2026.)
                            _observe_persist_failed(run, _tool_persist_exc)

                # ── Agentic follow-up loop ────────────────────────────────────────────
                # Runs up to _AGENTIC_MAX_ROUNDS LLM passes after the first-pass
                # tool execution. Each pass may call more tools; if it does we
                # execute them and continue. If the model produces text we stream
                # it and stop. This lets Jarvis work through multi-step tasks
                # without the user needing to send a new message for every tool.
                from core.services import visible_followup as _vf
                from core.tools.simple_tools import get_tool_definitions as _get_tool_defs

                # History:
                #   40 was the original cap when Copilot was the only agentic
                #   provider; rarely went past 3 rounds.
                #   10 was set after big-pickle (OpenCode) loop runaways at 30+
                #   rounds with empty text — too restrictive for legit
                #   multi-step work (pip-install loops, dataset prep etc.).
                #   25 was a sweet spot for short chains, but Jarvis kept
                #   hitting it on real autonomous work (Sansernes Arkiv fix
                #   chained ~20 tool calls; chronicle consolidation chains 15+).
                #   50 (2026-04-28) gives him real headroom for self-directed
                #   investigations. Runaway-loop protection is preserved by
                #   _MAX_EMPTY_TEXT_ROUNDS — no text for 8 rounds in a row
                #   still kills text-empty spirals.
                try:
                    from core.services.affect_modulation import compute_agentic_loop_budget
                    from core.services.in_flight_runs import interrupted_for_session as _interrupted_for_session
                    _afbrudt = _interrupted_for_session(run.session_id)
                    _agentic_budget = compute_agentic_loop_budget(
                        resume_context=bool(_afbrudt),
                        afbrudt_grund=(_afbrudt or {}).get("interruption_reason"),
                    )
                except Exception:
                    _agentic_budget = {}
                _AGENTIC_MAX_ROUNDS = int(_agentic_budget.get("max_rounds") or 100)
                # Earned model-trust evidence is separate from loop control.
                # Distinct causes prevent a recovered nudge from clearing a genuine failure.
                from core.services.visible_run_trust import RunTrustEvidence
                _run_trust = RunTrustEvidence()
                # Boy Scout split (16/11-2026): agent-loopens toolbox-bygning
                # bor nu i en fokuseret enhed og bruger SAMME builder som
                # første pas. Scope gives eksplicit; en ContextVar der tabes
                # over generator-/trådgrænsen må ikke skifte 84 ↔ 105 tools og
                # invalidere hele DeepSeek-præfikset.
                try:
                    from core.services.visible_agentic_toolbox import build_agentic_toolbox
                    _agentic_tools = build_agentic_toolbox(
                        run,
                        tool_scope=tool_scope or "",
                        get_definitions=_get_tool_defs,
                    )
                except Exception:
                    # Samme fail-open som før: en router-/pin-fejl må ikke
                    # koste turen alle dens værktøjer. Stadig eksplicit scope.
                    _agentic_tools = _get_tool_defs(scope=tool_scope or "")
                _all_followup_parts: list[str] = []
                # I1-heal (2026-06-30): thinking-modeller (deepseek-v4-flash m.fl.) lægger
                # nogle gange HELE svaret i reasoning. Vi akkumulerer reasoning-deltaerne
                # parallelt så vi kan surface dem som svar hvis content-parts er tomme —
                # ellers falsk empty_completion → fallback wiper det streamede svar.
                _all_followup_reasoning_parts: list[str] = []
                _a_parts: list[str] = []
                _skrub = _vts.StroemSkrubber()
                # Decision-signal EFEMER staging (2026-07-04 runaway-fix): fyrede
                # decision-signals akkumulerede før i _a_parts → forurenede BÅDE det
                # persisterede svar OG resolution-exit-tjekket (self-poisoning runaway,
                # se core/services/decision_signal_staging.py). Nu holdes de her, dedup'et
                # pr. decision-id, og injiceres KUN i exchange-teksten via _exchange_text().
                _ds_active: dict[str, str] = {}
                from core.services import decision_signal_staging as _dss

                # Klasse-2-advarsler til MODELLEN — ikke i _a_parts, saa Bjoern
                # ikke ser en dublet. Begrundelser: visible_run_guard_notices.
                _vaerns_advarsler: list[str] = []
                from core.services import visible_run_guard_notices as _gn

                def _exchange_text() -> str:
                    """Assistant-turen til modellen = rent svar (_a_parts) + efemere
                    decision-noter. _a_parts forbliver ren (persist + resolution-tjek).

                    3/10: klasse-3-noter filtreres UD paa vejen til modellen — se
                    visible_run_guard_notices. Listen selv roeres ikke.
                    """
                    _rene = _gn.fjern_menneske_noter(_a_parts)
                    _tekst = _dss.compose_exchange_text(_rene, _ds_active)
                    return _tekst + "".join(_vaerns_advarsler)

                # Udskilt til visible_followup_results (Boy Scout, 18/9-2026) —
                # og baerer nu kaldets status, saa en fejl ogsaa er en fejl i den
                # gemte tur. Navnet bindes her, fordi begge kalde-steder nedenfor
                # bruger det.
                from core.services.visible_followup_results import (
                    med_react_nudge as _med_react_nudge,
                    to_followup_results as _to_followup_results,
                )

                _fp_followup_results = _to_followup_results(
                    _collected_native_tool_calls,
                    simple_results,
                    _resolved_result_texts,
                    source_run_id=str(run.run_id or ''), source_session_id=str(run.session_id or ''),
                )
                # Tur-akkumulering (first-pass native tools) — genbruger SAMME
                # tool_calls + results som ToolExchange'en; side-effekt-frit.
                #
                # Den gemte tur faar den RENE liste (16/10-2026). Nudgen hoerer
                # i prompt-kopien nedenfor: laa den her, blev den skrevet ind i
                # `tool_result.content` og gjorde en JSON-streng ugyldig.
                _turn.add_tools(_collected_native_tool_calls, _fp_followup_results)
                _followup_exchanges: list[_vf.ToolExchange] = [
                    _vf.ToolExchange(
                        text="",
                        tool_calls=list(_collected_native_tool_calls),
                        results=_med_react_nudge(_fp_followup_results),
                        # Thinking-mode replay (Deepseek v4-pro/reasoner):
                        # the API rejects followups if reasoning_content from
                        # the prior assistant turn isn't sent back verbatim.
                        reasoning_content=str(getattr(result, "reasoning_content", "") or ""),
                    )
                ]
                try:
                    from core.services.agentic_checkpoints import save_checkpoint as _save_agentic_checkpoint
                    _save_agentic_checkpoint(
                        run_id=run.run_id,
                        session_id=run.session_id,
                        user_message=run.user_message,
                        provider=run.provider,
                        model=run.model,
                        round_index=0,
                        phase="first-pass-tools-complete",
                        exchanges=_followup_exchanges,
                        partial_text="".join(_all_followup_parts),
                    )
                except Exception:
                    pass
                _supported_followup_providers = set(_vf.supported_followup_providers())
                _provider_supports_followup = (
                    (run.provider or "").strip().lower() in _supported_followup_providers
                )
                logger.info(
                    "agentic-loop-entry run_id=%s provider=%s supports_followup=%s exchange_count=%d",
                    run.run_id, run.provider, _provider_supports_followup, len(_followup_exchanges),
                )

                _empty_reply_retried = False
                _consecutive_empty_text_rounds = 0
                # Bumped from 4 → 8 → 12 (2026-04-28) because Jarvis routinely
                # needs to read 8–12 files in a row when investigating his own
                # runtime (e.g. mood_tone fix in Sansernes Arkiv chained ~10
                # consecutive read_file/grep calls without narration). At 4
                # he'd get force-stopped mid-investigation; 8 still cut him
                # short on bigger refactor analysis. 12 gives him real room
                # for autonomous work while still catching the actual runaway
                # pattern (big-pickle 30+ tool-spam still gets caught long
                # before it balloons the prompt past 200k chars).
                # 2026-06-11 (Bjørn frustration crisis): sænket 12 → 3.
                # Bjørn observerede over de sidste 16+ timer Jarvis sidde
                # i Discord/JarvisX/webchat agentic-loops i 5-15 min UDEN
                # at sende text-svar — han skrev "?", "...", "Helt seriøst!!!!?"
                # gentagne gange uden at få et ord. Tidligere tærskel på
                # 12 rounds × ~30s = potentielt 6 min stilhed for brugeren.
                # 3 rounds tvinger Jarvis tilbage til dialog hurtigt. Lang-
                # selvstændigt arbejde sker stadig (3 rounds rækker for
                # at fx læse 3 filer eller køre 3 bash-checks), men hvis
                # han fortsætter uden at sige noget = forced summary med
                # synligt svar til brugeren.
                _MAX_EMPTY_TEXT_ROUNDS = int(_agentic_budget.get("max_empty_text_rounds") or 3)
                # Dream bias (Lag 2) — loop_persistence shifts how long he stays in loop.
                # ±2 rounds at intensity=1.0; hard floor 4, cap 20.
                #
                # KONTROL-ARM-KONSUMTION (oneirisk sløjfe §4, owner samtykkede): på ~20% af
                # dagene beregnes biasen men ANVENDES IKKE, så aktiv vs kontrol kan
                # sammenlignes og drømmen må BEVISE sig i stedet for at selv-bekræfte.
                # Kontrol-beslutningen er deterministisk pr. dag (is_control_day). FAIL-OPEN:
                # enhver fejl i tjekket → normal anvendelse (nuværende adfærd bevaret).
                try:
                    from core.services import central_oneiric_loop as _oneiric
                    _oneiric_control_day = bool(_oneiric.is_control_day(_oneiric._today()))
                except Exception:
                    _oneiric_control_day = False
                try:
                    from core.services.dream_bias_engine import get_active_dream_bias
                    _bias = get_active_dream_bias(workspace_id=current_workspace_name())
                    if _bias and not _oneiric_control_day:
                        _persistence_mod = float(_bias["threshold_bias"].get("loop_persistence", 0.0))
                        _intensity = float(_bias.get("intensity") or 0.0)
                        if _persistence_mod != 0.0:
                            _shift = int(round(_persistence_mod * _intensity * 2))
                            _MAX_EMPTY_TEXT_ROUNDS = max(4, min(20, _MAX_EMPTY_TEXT_ROUNDS + _shift))
                except Exception:
                    pass
                # ── Tool-only loop guard (2026-05-03) ──
                # Counts consecutive agentic rounds that produced tool calls
                # but emitted less than _TOOL_ONLY_TEXT_THRESHOLD chars of
                # user-visible text. At _MAX_TOOL_ONLY_ROUNDS, we force the
                # model to respond with text by withholding tool definitions
                # — same mechanism as the empty-text guard. This catches the
                # pattern where Jarvis keeps digging (read_file, grep, etc.)
                # without delivering a visible answer, even though each
                # round may have a sliver of text that resets the empty-text
                # counter. The threshold chars are deliberately low to only
                # suppress truly tool-only rounds, not rounds with real prose.
                _consecutive_tool_only_rounds = 0
                # Bumped 8 → 15 (2026-05-07): genuine safety-net, not daily
                # blocker. Soft loop_nudge (at round 8) carries attention-
                # responsibility; hard brake only catches runaway-loops, not
                # legitimate deep investigations. Override via
                # _agentic_budget.max_tool_only_rounds if runtime-config
                # has a different value.
                # 2026-06-11: sænket 15 → 4. Samme begrundelse som
                # _MAX_EMPTY_TEXT_ROUNDS ovenfor — for at fange "stuck
                # in tools without telling user" pattern hurtigt.
                _MAX_TOOL_ONLY_ROUNDS = int(_agentic_budget.get("max_tool_only_rounds") or 4)
                _TOOL_ONLY_TEXT_THRESHOLD = 80  # chars
                _tool_pause_active = False  # set True after 5 tool-only rounds → withhold tools
                # ── TO tvungne forsøg, ikke ét (Bjørn 7/9-2026) ──────────────
                # Målt på 36 tvungne runder: 28 gav et værktøjskald (78 %). De
                # 8 der ikke gjorde fordeler sig over FIRE modeller — 11 af 15
                # for vision-modellen, 13 af 16 for flash uden syn. Det er
                # altså ikke en model der «ikke kan værktøjer», som jeg først
                # skrev; det er tilfældigt pr. forsøg, præcis som Bjørn sagde.
                # Med 78 % pr. forsøg falder resten fra ~22 % til ~5 % ved at
                # prøve én gang til. Tools ER med på den tvungne runde (målt:
                # 70 annoncerede, tool_choice=required) — det er ikke dét.
                _hollow_promise_nudges = 0
                _HOLLOW_MAX_NUDGES = 2
                # Skill-beslutning (2/10-2026): ét stærkt match = ét krav om
                # svar. Cap 1, samme grund som hollow-promise-loftet.
                _skill_gate_nudges = 0
                _repetition_nudges = 0  # gentagelses-vagt: max ÉN pr. run
                # Stillingtagen til næste skridt (Bjørn 7/10-2026): noten der
                # fyrer ved tur-afslutning når turen udførte arbejde og intet
                # forslag blev lagt. Cap 1, samme grund som de to ovenfor.
                _suggest_standing_nudges = 0
                _hollow_force_next = False      # redesign 4/9: næste runde tvinges m. tool_choice=required
                _hollow_await_outcome = False   # udfald af den tvungne runde skal persisteres
                # Eskalerende synthese-pause (Bjørn 2026-06-17 "spinner→død"-roden):
                # når Jarvis spiraler i tavse tool-runder (fx læser filer én-ad-gangen),
                # tving ham til at OPSUMMERE efter N runder ved at fjerne tools i ÉN runde.
                # Pausen løftes så snart han producerer tekst (linje ~2185) → han kan
                # fortsætte legit dybt arbejde, men skal surface'e fremskridt undervejs i
                # stedet for at ramme den tørre 20-cap med tom skærm.
                _SYNTH_PAUSE_AFTER = 8
                _synth_pause_fired_at = -100  # runde hvor vi sidst tvang en pause
                _agentic_loop_exit_reason = "completed"
                _forced_finalize_seen = False
                _a_pending_tool_intent = False
                _a_finish_reason = ""
                # Batch-vinket blev FJERNET 10/10-2026. Det stod i halen i runde
                # 4 af et run, og runde 5 fulgte — én ekstra runde pr. tur for
                # et stil-raad. Målt samme døgn: syv runs ramte 45-runde-loftet
                # med 65-110 kald (~1,8 kald pr. runde) efter tre uger hvor
                # vinket kostede en runde pr. tur uden at flytte tallet. Det
                # dublerede desuden workflow-kontrakten, der allerede står
                # permanent i prompten: «call EVERY tool that step needs — all
                # at once, in the same round». Se `run_trailing`s docstring om
                # ARTEN: en raadgivning maa ikke vaere grunden til at turen
                # fortsaetter.
                # CUT-OFF-flag (12. sep 2026 — ROD-ÅRSAG til UnboundLocalError):
                # initialiseres HER, ikke kun pr. forsøg inde i loopet. To tidlige
                # udgange i loopets FØRSTE runde — `provider-not-supported` (~2729)
                # og `shutdown` (~2722) — `break`er FØR den per-forsøg-reset
                # (~3018), og så stod læsningen efter loopet (~4798) på en ubundet
                # variabel: hele turen døde med UnboundLocalError i stedet for at
                # blive afsluttet. Målt 12. sep 13:58: autonomous-4b4f517d,
                # provider=alibaba (supports_followup=False). Samme mønster som
                # _agentic_loop_exit_reason lige ovenfor.
                _a_truncated = False
                # ── LAG 3 no-progress-detektor state (Bjørn 4. jul) ──
                _force_finalize_next = False       # sat i bunden af en no-progress-runde
                _prev_round_sig: frozenset | None = None  # forrige rundes (tool,args,result)-signatur
                _no_progress_rounds = 0            # antal på hinanden følgende no-progress-runder
                _MAX_NO_PROGRESS = 2               # 2 identiske runder → finalize
                _prev_round_end_t: float | None = None  # for inter-round-gap metric
                # Track most-recent assistant reasoning_content for persistence
                # (Deepseek thinking-mode replay). Starter med first-pass-result.
                _persist_reasoning: str = str(getattr(result, "reasoning_content", "") or "")
                # ── Fase 1 (spec §4.1/E11): rund-niveau stream-retry der bevarer
                # turen. ALT bag kill-switch `agentic_round_retry_enabled()`
                # (default OFF → byte-identisk med i dag). Caps initialiseres ved
                # for-loop-entry (E11/S2/P6):
                #   - _round_stream_max_retries : per-runde retry-loft (separat fra
                #     _AGENTIC_MAX_ROUNDS-budgettet — en retry forbruger IKKE en runde).
                #   - _turn_total_retries       : HÅRDT total-loft over HELE turen
                #     (lukker 9×100-worst-case-eksplosionen).
                #   - _turn_started_at          : wall-clock-deadline pr. tur (P6).
                _round_stream_max_retries = int(_agentic_budget.get("round_stream_max_retries") or 3)
                _turn_total_retry_cap = int(_agentic_budget.get("turn_total_stream_retries") or 12)
                _turn_wall_clock_cap_s = float(_agentic_budget.get("turn_total_wall_clock_s") or 600.0)
                _turn_total_retries = 0
                _turn_started_at = time.monotonic()
                # ── Fase 3 (spec §4 S6, §11.2): provider-failover-state ──────────
                # Den provider/model det AGENTISKE loop sampler igennem. Starter på
                # run's egen visible-provider; en failover (åben breaker / fatal-men-
                # failover-bar fejl) REBINDER disse for RESTEN af turen (S6). Pumpen
                # læser dem som default-args så hvert forsøgs pump fanger den
                # aktuelle (evt. failover'ede) provider. Flag-OFF → aldrig rebundet
                # → byte-identisk med i dag.
                _active_provider = run.provider
                _active_model = run.model
                # True når denne tur ALLEREDE er failet over én gang (vi failer ikke
                # over i en uendelig kæde — én fallback, så graceful exhaustion).
                _did_failover = False
                # Lav agentisk temperatur (anti-hallucination, 2026-06-30): faktuelt
                # tool-arbejde sampler deterministisk lavt. Negativ værdi = frakoblet
                # (provider-default). Læst ÉN gang før loopet; thinking-modeller
                # ignorerer den server-side (no-op).
                try:
                    from core.runtime.settings import load_settings as _ld_temp
                    _st_temp = _ld_temp()
                    _agentic_temp = float(getattr(_st_temp, "agentic_followup_temperature", 0.3))
                    _agentic_top_p = float(getattr(_st_temp, "agentic_followup_top_p", 0.9))
                    if _agentic_temp < 0:
                        _agentic_temp = None
                    if _agentic_top_p < 0:
                        _agentic_top_p = None
                except Exception:
                    _agentic_temp, _agentic_top_p = 0.3, 0.9
                # ── Svargrænse (22/12, omlagt 29/12-2026) ────────────────────
                # Markøren placerer folden; den bestemmer ikke at turen er
                # slut. Foreslår modellen kald, vinder kaldet — kun en påviselig
                # gentagelse afvises. Se visible_answer_boundary.
                _svar_erklæret = _erklarer_svar(_fp_text.text)
                _svar_huskede = _svargraense.DeclaredAnswers(
                    _fp_text.text, _collected_native_tool_calls)
                if _svar_erklæret and _collected_native_tool_calls:
                    _tur_hale.tilfoej_naeste(_svargraense.NO_REPEAT_NOTE)
                from core.services import visible_run_steers as _steering
                _pending_ask = _steering.pending_question(run, simple_results)
                _expired_ask = ""
                for _agentic_round in range(_AGENTIC_MAX_ROUNDS):
                    _run_stage = f"agentic_round_{_agentic_round + 1}"
                    # HVER RUNDE ER SIT EGET FORSØG (7/12-2026): turens
                    # identitet blev bundet før første pas, men en agentisk
                    # runde er et NYT fysisk kald til udbyderen. Uden en frisk
                    # nøgle her deler alle runder turens attempt_id, og et
                    # fejlet forsøg kan ikke skelnes fra det der erstattede
                    # det. Nøglen er intern og genereres af os.
                    try:
                        from core.services.inference_identity import bind as _bind_round
                        _bind_round("visible_run", "agentic_round")
                    except Exception:
                        pass
                    # LUKKER PROCESSEN? Så stop her, ved rundegrænsen.
                    #
                    # Målt 11/9-2026: uden dette kørte turen runde 3 → 10 EFTER
                    # shutdown-signalet — syv runder, fjorten bash-kald — og blev
                    # derefter annulleret med alt arbejdet tabt.
                    # `--timeout-graceful-shutdown 30` var altså spild frem for
                    # udsættelse. Ikke fordi løkken ignorerede signalet, men fordi
                    # der intet signal var at spørge om.
                    #
                    # Det almindelige `break`, IKKE `_force_finalize_next`: den
                    # sætter `_is_last_round` → `tool_choice="none"` → ét LLM-kald
                    # mere. Det er præcis hvad man ikke vil på en døende proces.
                    # Vejen efter løkken er ren bogføring (logging, observer,
                    # timeseries) — ingen udbyder røres. (Bjørns spørgsmål, 11/9.)
                    from core.runtime.process_lifecycle import lukker_ned as _lukker_ned
                    if _lukker_ned():
                        logger.warning(
                            "agentic-loop-stop run_id=%s reason=shutdown round=%d",
                            run.run_id, _agentic_round + 1)
                        _agentic_loop_exit_reason = "shutdown"
                        break
                    if _pending_ask:
                        async for _wait_state, _wait_frame in _steering.wait_for_answer(
                            run, controller, _followup_exchanges, _agentic_round,
                        ):
                            if _wait_frame:
                                yield _wait_frame
                        if _wait_state in ("expired", "inactive"):
                            _expired_ask = _pending_ask
                            _a_parts = [_expired_ask]
                            _a_finish_reason = "stop"
                            _a_truncated = _a_pending_tool_intent = False
                            break
                        if _wait_state in ("shutdown", "cancelled", "stop"):
                            _agentic_loop_exit_reason = {
                                "shutdown": "shutdown", "cancelled": "user-cancelled", "stop": "user-steer-stop",
                            }[_wait_state]
                            if _wait_state in ("cancelled", "stop"):
                                _outcome_state.mark(_CANCELLED_STATUS, finalized=False)
                                _outcome_state.set_error("user-cancelled-during-agentic-loop")
                            break
                        _pending_ask = ""
                    if not _provider_supports_followup:
                        logger.warning(
                            "agentic-loop-skip run_id=%s reason=provider-not-supported provider=%s",
                            run.run_id, run.provider,
                        )
                        _agentic_loop_exit_reason = "provider-not-supported"
                        break
                    # Causal graph (2026-05-08): publish round-start sentinel
                    # and set EventContext so all event_bus.publish() calls
                    # inside this iteration auto-link to round-start as parent.
                    # NB: we don't reset between iterations — next iteration
                    # just SETs to its new value. Final reset happens AFTER
                    # the for-loop (see below). break/continue/exception during
                    # iteration leaks briefly but next iteration overwrites.
                    from core.eventbus.context import set_current_event as _set_round_ctx
                    _round_event_id = _publish_agentic_round_start(
                        run_id=run.run_id, round_num=_agentic_round + 1,
                    )
                    _set_round_ctx(_round_event_id)
                    # Samme runde-tal som `agentic_round_start`: iteration i er runde i+1 (første pas er 0).
                    from core.services.visible_round_identity import begin_round as _begin_round
                    _rf = _begin_round(run.run_id, _turn, _agentic_round + 1)
                    if _rf:
                        yield _rf
                    # Rundemanifest (2/12-2026): runden findes, med hvilken
                    # provider/model. Den faktiske størrelse pr. runde står
                    # allerede i `costs` (input_tokens) — joinet på run_id, så
                    # her registreres kun EKSISTENSEN af runden.
                    # Kun synlige ture (2/12-2026): autonome koersler gaar gennem
                    # SAMME loekke og har en raekke i `visible_runs`, saa uden
                    # dette vaern skriver de 27 af 46 runder. Maalt foer vaernet.
                    if str(run.run_id).startswith("visible-"):
                        try:
                            from core.services.visible_prompt_manifest import gem_runde as _gem_runde
                            _gem_runde(
                                run_id=run.run_id,
                                round_num=_agentic_round + 1,
                                provider=str(run.provider or ""),
                                model=str(run.model or ""),
                                prompt_chars=0, section_count=0,
                            )
                        except Exception:  # observabilitet maa aldrig vaelte en tur
                            pass
                    # Measure inter-round gap: tid fra forrige round-end til
                    # at this round actually starts LLM work. Bjørn
                    # observed May 7 that the gap sometimes feels very
                    # long — instrumented here so we can see where time goes.
                    import time as _time_mod
                    _round_loop_start_t = _time_mod.monotonic()
                    _inter_round_gap_ms = (
                        int((_round_loop_start_t - _prev_round_end_t) * 1000)
                        if _prev_round_end_t is not None else 0
                    )
                    logger.warning(
                        "agentic-round-start run_id=%s round=%d exchanges=%d inter_round_gap_ms=%d",
                        run.run_id, _agentic_round + 1, len(_followup_exchanges), _inter_round_gap_ms,
                    )
                    # ── Toem koeen af faerdige runde-etiketter ──────────
                    # Etiketten for FORRIGE runde regnes i en traad, og en
                    # generator kan kun yield'e fra sit eget flow. Derfor
                    # leveres den her, ved naeste rundes start. Det er samme
                    # grund som faar Claude Code til at levere sin naeste TUR —
                    # vi har bare flere runder pr. tur, saa ventetiden er
                    # kortere. En koe ingen toemmer er en etiket ingen ser.
                    for _etik in _hoest_etiketter(run.run_id, _turn):
                        yield _sse("tool_round_label", {
                            "type": "tool_round_label",
                            **_etik,
                        })

                    # Followup-cluster: runde synlig i Centralen (self-safe).
                    try:
                        from core.services import followup_observer as _fu_obs
                        _fu_obs.note_round(run.run_id, _agentic_round + 1,
                                           run.provider, run.model,
                                           exchanges=len(_followup_exchanges))
                    except Exception:
                        pass
                    # Cross-proces liveness-heartbeat (hver runde) — så
                    # /chat/active-runs i api-processen kan se at dette (evt.
                    # autonome, i runtime-processen) run stadig lever.
                    try:
                        touch_active_visible_run(run.run_id)
                    except Exception:
                        pass
                    # ── Synlig runde-progress (2026-06-30, #4) ─────────────────
                    # Tidligere så brugeren KUN tool-trin — de agentiske runder
                    # selv var usynlige, så lange loops føltes som tavshed ("den
                    # forsvinder"). Emit et let working_step pr. runde (fra runde 2,
                    # så korte 1-runde-svar ikke klyttes) så klienten ser at loopet
                    # lever og skrider frem. Kun interaktive runs; self-safe.
                    if not run.autonomous and _agentic_round >= 1:
                        try:
                            _step_counter += 1
                            yield _sse("working_step", {
                                "type": "working_step",
                                "run_id": run.run_id,
                                "action": "thinking",
                                "detail": f"Tænker videre · runde {_agentic_round + 1}",
                                "step": _step_counter,
                                "status": "running",
                            })
                        except Exception:
                            pass
                    # ── Rundeskille (1/10-2026) ──────────────────────────────
                    # Runderne blev lagt sammen med "".join() uden separator, så
                    # runde N's sidste sætning og runde N+1's første smeltede
                    # sammen. Målt i Bjørns besked 1/10-2026: «...koster én fil.
                    # Skillen er læst...» blev gemt som «...koster én fil.Skillen
                    # er læst...» — præcis ÉT lim-sted i 6.714 tegn, og det lå på
                    # rundeskiftet. Det næste skift var rent, fordi modellen dér
                    # selv skrev et indledende \n\n. Vi må ikke afhænge af det.
                    # Separatoren lægges FØR snapshot'et nedenfor, så en retry-
                    # trunkering beholder den; overskydende blanklinjer kollapses
                    # af normalize_markdown_structure (\n{3,} → \n\n) på den
                    # gemte tekst. Delta'en sendes også, så live-visningen
                    # stemmer med det der persisteres.
                    if _all_followup_parts and not _all_followup_parts[-1].endswith("\n"):
                        _all_followup_parts.append("\n\n")
                        # Separatoren føjes ikke til den persisterede projektion.
                        # Giv den derfor ikke næste tekstbloks reserverede id:
                        # en efterfølgende svarmarkør kan lukke separatorens wire-blok
                        # før selve svaret fødes og ellers stjæle svarblokkens id.
                        yield _sse("delta", round_separator_event(run.run_id))
                    _a_parts = []
                    _a_tool_calls: list[dict] = []
                    _a_round_reasoning: str = ""  # captured from FollowupDone
                    _a_queue: asyncio.Queue = asyncio.Queue()
                    _a_sentinel = object()
                    _a_failure: dict[str, object] = {}
                    # ── C11 partial-discard snapshot (spec §11.1) ────────────────
                    # Snapshot the persisted-answer accumulator length at round-
                    # ENTRY, BEFORE any pump attempt streams deltas into it. On a
                    # retry (4.1) we TRUNCATE _all_followup_parts back to this
                    # boundary so the partial text from a FAILED attempt is
                    # discarded and the re-run's fresh deltas don't double-emit /
                    # double-persist (the exact "thinks-a-bit-BANG" regression the
                    # retry would otherwise introduce). Snapshot is taken ONCE per
                    # round and is stable across attempts.
                    _round_partial_snapshot = len(_all_followup_parts)
                    _turn.mark_round_partial()
                    # ── Lean agentic-prompt snapshot (spec §4.7, I7) ─────────────
                    # RETRY-IDENTITY-INVARIANT: lean-vs-full-beslutningen + de
                    # resulterende messages snapshottes HER, ÉN gang pr. runde, FØR
                    # retry-loopet (`while True` nedenfor). En retry af runde K skal
                    # sende BYTE-IDENTISKE messages som runde K's første forsøg →
                    # transformen må ALDRIG genberegnes inde i retry-loopet. Pumpen
                    # bruger udelukkende ``_round_base_messages`` (dette snapshot).
                    #
                    # Runde 0 (første pass) = ALTID full prompt (den framer svaret).
                    # Runde ≥1 + flag ON = lean (drop tung per-turn-hale). Flag OFF
                    # → ``_round_base_messages is base_messages`` (byte-identisk i dag).
                    _round_base_messages = base_messages
                    # ── HALEN: per-runde-beskeder hoerer EFTER historikken ──
                    #
                    # De tre vink nedenfor laa foer i `_round_base_messages`, og
                    # kommentarerne kaldte dem «append-only trailing tur». Det var
                    # de ikke: beskedlisten bygges som `base_messages + exchanges`,
                    # saa alt der laegges paa base_messages havner MIDT i prompten,
                    # foran hele den voksende historik.
                    #
                    # Maalt 28/9-2026 paa ét run: batch-vinket (273 tegn) dukkede op
                    # paa plads 7 i runde 9, 12 og 14 og forsvandt igen imellem.
                    # Hver optraeden OG hver forsvinden forskoed alt bagefter én
                    # plads og braekkede praefiks-cachen ved 156.497 tegn. De seks
                    # ramte runder kostede 6.840 miss-tokens i snit mod 1.109 i de
                    # oevrige — 34.388 ekstra, 27 % af hele runets miss.
                    #
                    # Halen sendes nu som sin egen liste og haeftes paa EFTER
                    # exchanges, hvor den ikke forskyder noget.
                    _tur_hale.ny_runde()
                    # ── Leveranceprojektion (P2, 23/12-2026) ──────────────────
                    # Hvad turen allerede har leveret: tekstblokke, frigivne
                    # flader, revision og faktisk ACK-status. Read-only og
                    # RAADGIVNING — den rider med på runden, den kræver ingen.
                    try:
                        from core.services.flade_delivery_projection import (
                            opdater_hale as _opdater_leveranceprojektion,
                        )
                        _opdater_leveranceprojektion(
                            _tur_hale, _turn, run,
                            round_index=_agentic_round + 1,
                        )
                    except Exception:
                        logger.warning("leveranceprojektion fejlede", exc_info=True)
                    # Sene klient-kvitteringer fra TIDLIGERE ture (Q): evidens, ikke closed-loop i denne tur.
                    try:
                        from core.services.flade_sene_kvitteringer import opdater_hale as _sene_kvitteringer
                        _sene_kvitteringer(_tur_hale, run)
                    except Exception:
                        logger.debug("sene fladekvitteringer fejlede", exc_info=True)
                    # agent-contract-v1 (B): terminale agent-resultater for netop dette
                    # runs ejer + session claimes foer requesten. Vedvarende, saa
                    # historikken ikke skifter mellem runder (se run_trailing).
                    from core.services.agent_result_inbox import add_to_turn_tail as _ar_til_hale
                    _ar_til_hale(
                        _tur_hale,
                        owner_user_id=run.user_id,
                        session_id=run.session_id or "",
                        runde=_agentic_round + 1,
                    )
                    try:
                        if _agentic_round >= 1 and _vf.agentic_lean_prompt_enabled():
                            _lean_msgs, _lean_metrics = _vf.build_lean_base_messages(
                                base_messages)
                            _round_base_messages = _lean_msgs
                            try:
                                from core.services import followup_observer as _fu_lean
                                _fu_lean.note_lean_prompt(
                                    run.run_id, _agentic_round + 1,
                                    provider=run.provider, model=run.model,
                                    before_chars=int(_lean_metrics.get("before_chars") or 0),
                                    after_chars=int(_lean_metrics.get("after_chars") or 0),
                                    saved_tokens=int(_lean_metrics.get("saved_tokens") or 0),
                                    applied=bool(_lean_metrics.get("changed")))
                            except Exception:
                                pass
                            # ... OG et VARIGT spor. `note_lean_prompt` gaar til
                            # Centralens trace-sink, som er en ring-buffer i
                            # hukommelsen med SSE-abonnenter. Den viser det live
                            # og husker intet: da slankningen holdt op med at
                            # virke midt i et run 28/9-2026 og kostede 120.704
                            # tokens paa én runde, fandtes der bagefter INTET
                            # spor af at den ikke havde skaaret. Aarsagen maatte
                            # udledes af hale-laengden i cache-telemetrien.
                            try:
                                from core.services import central_timeseries as _cts_lean
                                _cts_lean.record(
                                    "context", "lean_prompt",
                                    float(_lean_metrics.get("saved_tokens") or 0),
                                    meta={"run_id": run.run_id,
                                          "round": _agentic_round + 1,
                                          "applied": bool(_lean_metrics.get("changed")),
                                          "before_chars": int(_lean_metrics.get("before_chars") or 0),
                                          "after_chars": int(_lean_metrics.get("after_chars") or 0)})
                            except Exception:  # telemetri maa aldrig vaelte en tur
                                pass
                    except Exception:
                        # Fail-open mod bloat — fald til full prompt, aldrig et brud.
                        _round_base_messages = base_messages
                    # Per-round stream-retry counter (separate from _AGENTIC_MAX_
                    # ROUNDS — a retry never consumes a round budget). _round_epoch
                    # is the D11 fence token: each attempt bumps it; the pump
                    # closure captures its own epoch and the drain ignores any late
                    # queue puts from a superseded attempt.
                    _round_retry_count = 0
                    _round_epoch = 0
                    # Set when an attempt retries; consumed (→ recovered nerve) when
                    # a later attempt of the SAME round succeeds. Reset per round.
                    _pending_recovered_attempt = 0

                    # On the final allowed round (or when we are 1 round away
                    # from the empty-text or tool-only early-exit threshold),
                    # force the model to summarize by withholding tool definitions.
                    # Without this, eager models (big-pickle/MiniMax) keep
                    # calling tools forever and the user never gets a coherent
                    # closing answer — only fragmented progress text.
                    # ── Loop-cluster GENNEM Den Intelligente Central (graderet, 2026-06-22) ──
                    # Hard-stop-beslutningen ruttes gennem central().decide → graderet
                    # (RED=hård stop, YELLOW=blød synthese-brems, GREEN=fortsæt) + catch/
                    # flag/notify/trace. Konsoliderer de spredte stop-betingelser i ÉN gate.
                    # FAIL-SAFE for en loop-gate: gate-fejl (SKIP) → hård stop; og hvis hele
                    # central-stien fejler → lokal backstop-beregning (loop aldrig i det uendelige).
                    try:
                        from core.services.central_core import central as _central_loop
                        from core.services.gate_loop import loop_gate as _loop_gate_fn
                        from core.services.gate_kernel import Decision as _LDec, GateClass as _LGK
                        _lv = _central_loop().decide("loop_control", {
                            "round": _agentic_round, "max_rounds": _AGENTIC_MAX_ROUNDS,
                            "consecutive_empty": _consecutive_empty_text_rounds,
                            "max_empty": _MAX_EMPTY_TEXT_ROUNDS,
                            "consecutive_tool_only": _consecutive_tool_only_rounds,
                            "max_tool_only": _MAX_TOOL_ONLY_ROUNDS,
                            "tool_pause": _tool_pause_active,
                            "run_id": run.run_id,
                        }, _loop_gate_fn, cluster="loop", klass=_LGK.COGNITIVE)
                        # Governed håndhævelse: SKIP (gate-fejl) → altid hård stop (fail-safe,
                        # aldrig uendeligt). RED (bevidst loop-brems) → hård stop KUN hvis
                        # loop_control er enforce-enabled (default ON). Slås den fra, fortsætter
                        # loopet — stadig bounded af range(_AGENTIC_MAX_ROUNDS) ovenfor.
                        if _lv.decision is _LDec.SKIP:
                            _is_last_round = True
                            _agentic_loop_exit_reason = "early-exit-loop-gate-skip"
                        elif _lv.decision is _LDec.RED:
                            from core.services import gate_enforcement as _ge
                            if _ge.is_enforced("loop_control", _LGK.COGNITIVE):
                                _is_last_round = True
                            else:
                                _ge.note_suppressed_block("loop_control", "loop", _lv.reason)
                                _is_last_round = False
                        else:
                            _is_last_round = False
                    except Exception:
                        _is_last_round = (
                            _agentic_round == _AGENTIC_MAX_ROUNDS - 1
                            or _consecutive_empty_text_rounds >= _MAX_EMPTY_TEXT_ROUNDS - 1
                            or _consecutive_tool_only_rounds >= _MAX_TOOL_ONLY_ROUNDS - 1
                        )
                    # ── LAG 3: NO-PROGRESS-DETEKTOR (Bjørn 4. jul, research-baseret) ──
                    # De eksisterende tællere fanger IKKE "narrerer >80 tegn men kalder
                    # SAMME værktøj med samme args og får samme resultat runde efter runde"
                    # (prosaen nulstiller tool-only-tælleren). Result-aware detektor:
                    # gentages rundens (tool,args,resultat)-signatur → INTET nyt lært →
                    # tving finalize NU i stedet for at brænde runder mod loftet. Sat i
                    # bunden af forrige runde; her løftes den ind i _is_last_round.
                    if _force_finalize_next:
                        _is_last_round = True
                    # Var tools fjernet i DENNE runde KUN pga. synthese-pausen (ikke
                    # fordi det er sidste runde)? Så er en tom tool-liste en TVUNGET
                    # opsummering — ikke et naturligt "jeg er færdig". Vi må ikke
                    # afslutte runnet på den (ellers ryger Jarvis' agency på dybt arbejde).
                    _round_was_synth_pause = _tool_pause_active and not _is_last_round
                    # ── CACHE-FIX (2026-06-30): hold tools-arrayet BYTE-IDENTISK på
                    # ALLE runder ───────────────────────────────────────────────────
                    # FØR satte synthese-pausen/sidste runde tools=None for at tvinge
                    # prosa. Men tools-blokken ligger LIGE EFTER system i deepseek-
                    # templaten → fjerner du den, brækker prefix-cachen ved ~7k (system
                    # cachet, ~80k tools+historik missset). Verificeret rod til 7%/90%-
                    # mønstret på multi-runde-ture (first-pass-tools ER byte-stabile).
                    # NU: behold tools på hver runde, tving prosa via tool_choice="none"
                    # (en sampling-param, IKKE i den cachede prompt-prefix) → cachen
                    # holder hele turen. _round_was_synth_pause-semantikken (må ikke
                    # afslutte på en tvunget tom runde) er uændret.
                    _force_summary = _is_last_round or _tool_pause_active
                    _round_tool_definitions = _agentic_tools
                    # Redesign 4/9: efter et tomt løfte TVINGES et tool-kald på
                    # openai-compat-lanes (tool_choice="required") i stedet for at bede.
                    from core.services.hollow_promise_round import next_round_tool_choice as _nrtc
                    _round_tool_choice = _nrtc(
                        force_summary=_force_summary, hollow_force=_hollow_force_next,
                        provider=str(_active_provider or ""),
                    )
                    _hollow_forced_this_round = _round_tool_choice == "required"
                    _hollow_force_next = False
                    # ── HARNESS-GARANTI: adapter-AGNOSTISK tvungen finalize (Bjørn 4. jul) ──
                    # Roden til "modellen skipper tekst" er RUNTIME, ikke modellen:
                    # tool_choice="none" er (a) KUN plumbet til openai-compat-adapteren
                    # (visible_followup.py:1495) og (b) ignoreres af mange modeller. På
                    # ollama/copilot/codex-lanes blev INGEN model nogensinde tvunget →
                    # tool-glade modeller loopede uden prosa på tværs af ALLE providers.
                    # På den ÆGTE finalize-runde (RED hard-stop — vi STOPPER alligevel)
                    # FJERNER vi tools fysisk (tool_definitions=None → HVER adapter udelader
                    # tools-arrayet, se visible_followup.py:549) + tilføjer en eksplicit
                    # "skriv dit endelige svar nu"-instruktion. Så kan INGEN model på NOGEN
                    # lane kalde et værktøj → den MÅ producere prosa. tool_choice="none"
                    # beholdes som sekundært signal. Instruktionen er APPEND-ONLY (ét ekstra
                    # trailing turn) → cache-prefixet (system+tools+historik) er allerede
                    # brudt af tool-fjernelsen på præcis denne ene afsluttende runde (one-shot,
                    # forskningsbekræftet acceptabelt). KUN _is_last_round — IKKE synthese-
                    # pausen (den skal kunne opsummere OG fortsætte med at grave).
                    # ── VARSEL FØR DØREN SMÆKKER (Bjørn 6/9-2026) ──────────────
                    # Finalize-runden fjerner tools og kræver prosa — uden varsel.
                    # Den ene runde arbejder han, den næste er værktøjerne væk.
                    # Målt: 12 af 658 runs når runde 30, og faldet fra runde 23 er
                    # blidt — når han først graver, bliver han ved. De sidste fem
                    # runder får derfor at vide hvor de er, så han kan samle sine
                    # kald og runde af i stedet for at blive klippet midt i en
                    # tanke. Append-only trailing tur → cache-præfikset er urørt.
                    # Budget-varslet og Nexus-noten bor i `round_advisory_notes`
                    # (Boy Scout-udskillelse 6/12-2026).
                    if not _is_last_round:
                        from core.services.round_advisory_notes import laeg_rundens_noter
                        laeg_rundens_noter(
                            _tur_hale, round_index=_agentic_round,
                            max_rounds=_AGENTIC_MAX_ROUNDS, run_id=run.run_id,
                            tool_scope=tool_scope or "")
                    # 30/10-2026 (Bjørn): «suggest_next_task laver rod igen, så
                    # det hjalp ikk. flyt den bare tilbage igen». Noten laa her
                    # som RAADGIVNING i halen og blev FYRET — runtime-maalingen
                    # viste raadgivning=1 i hver runde. Den hjalp ikke: den
                    # gjorde forslaget til en fast takt i stedet for en
                    # beslutning, og forslagene blev selv-refererende (de
                    # handlede om noten selv). Reglen bor derfor igen KUN i
                    # `output_discipline` i praefikset. Genindfoer den ikke uden
                    # at maale mod baseline 17,8 assistent-beskeder/dag.
                    if _is_last_round:
                        _forced_finalize_seen = True
                        # Behold listen hos de udbydere der ER maalt til at
                        # adlyde tool_choice="none" — saa er praefikset urørt og
                        # den dyreste runde i turen bliver billig. Se
                        # finalize_tool_policy for tallene og hvorfor det er en
                        # hvidliste.
                        from core.services.finalize_tool_policy import (
                            behold_vaerktoejer_paa_finalize as _behold,
                        )
                        if _behold(_active_provider):
                            _round_tool_choice = "none"
                        else:
                            _round_tool_definitions = None
                        _tur_hale.tilfoej_runde(
                            "Skriv nu dit endelige svar til brugeren i prosa, baseret "
                            "på værktøjs-resultaterne ovenfor. Kald IKKE flere værktøjer "
                            "— opsummer hvad du fandt og svar direkte.")
                    # Flet de hentede definitioner ind — med mindre arrayet er
                    # frosset. Logikken og maalingen bor i
                    # `hentede_vaerktoejer.flet_ind`; frosset koster hentningen
                    # intet praefiks, men kraever at modellen bruger
                    # `call_loaded_tool` for at kalde vaerktoejet.
                    if _round_tool_definitions is not None and _round_extra_tools:
                        from core.services.hentede_vaerktoejer import flet_ind
                        _round_tool_definitions = flet_ind(
                            _round_tool_definitions, _round_extra_tools,
                            _get_tool_defs(scope=tool_scope or "") or [])

                    # ── Hale-telemetri (8/10-2026) ──────────────────────────
                    # Halen sendes i HVER runde, men der fandtes intet tal paa
                    # hvad den bar. Uden det kan en note der bliver haengende —
                    # den gamle fejl var 2.226 gen-sendinger over 416 ture —
                    # ikke ses i driften, kun ved at grave i koden. Ét event pr.
                    # runde, taget her hvor rundens vink er lagt og halen er
                    # komplet. Self-safe: telemetri maa ALDRIG vaelte en tur.
                    try:
                        from core.eventbus.bus import event_bus as _hale_eb
                        _hale_eb.publish("runtime.visible_run_tail", {
                            "run_id": run.run_id,
                            "round": _agentic_round + 1,
                            "session_id": run.session_id or "",
                            **_tur_hale.telemetri(),
                        })
                    except Exception:
                        logger.debug("hale-telemetri kunne ikke publiceres", exc_info=True)

                    # ── Fase 1 inner attempt-loop (spec §4.1): re-runs THIS round's
                    # model-sampling on a retryable transient failure (round-retry that
                    # PRESERVES the turn — codex run_sampling_request semantics). The
                    # loop body spawns the pump + drains it; on a retryable _a_failure
                    # under budget it fences the dead pump (D11), discards the failed
                    # attempt's partial (C11) and `continue`s to re-sample. On success,
                    # non-retryable failure, or exhausted budget it `break`s out with the
                    # existing _a_failure semantics intact. When the kill-switch is OFF
                    # the body runs EXACTLY ONCE (break at the bottom) → byte-identical.
                    while True:
                        # Per-attempt state. Round-entry already initialized these;
                        # we rebind fresh objects each attempt so a retry's pump
                        # gets a clean queue/sentinel/failure (the old attempt's
                        # abandoned queue is the D11 fence — late puts from the dead
                        # pump go to a queue we no longer drain). _a_parts /
                        # _a_tool_calls / _a_round_reasoning are reset so the re-run
                        # streams from scratch (paired with the C11 truncate below).
                        _a_parts = []
                        _a_tool_calls = []
                        _a_round_reasoning = ""
                        _a_queue = asyncio.Queue()
                        _a_sentinel = object()
                        _a_failure = {}
                        # CUT-OFF (2026-08-19): sættes når en followup-runde ender
                        # med finish_reason='length' → svaret er afkortet, ikke rent.
                        # Resettes pr. attempt så en evt. retry får en frisk chance.
                        _a_truncated = False
                        _a_pending_tool_intent = False
                        _a_finish_reason = ""
                        # D11 fence: holder for the live provider generator of the
                        # CURRENT attempt, so a retry can force-close the failed
                        # attempt's stream (no orphaned concurrent provider stream when
                        # the retry spawns a fresh pump). Re-bound per spawn below.
                        _pump_gen_holder: dict[str, object] = {}

                        def _pump_agentic(
                            q=_a_queue,
                            sentinel=_a_sentinel,
                            rnd=_agentic_round,
                            failure=_a_failure,
                            tool_defs=_round_tool_definitions,
                            epoch=_round_epoch,
                            gen_holder=_pump_gen_holder,
                            # Retry-identity (spec §4.7): bind the ONCE-per-round lean/
                            # full snapshot as a default arg so every attempt's pump
                            # captures byte-identical messages — never recompute lean.
                            round_base_messages=_round_base_messages,
                            # Samme grund som linjen ovenfor: halen bindes ÉN
                            # gang pr. runde, saa et retry sender byte-identisk.
                            round_trailing=_tur_hale.som_liste(),
                            # Fase 3 (S6/§11.2): bind the CURRENT (possibly failed-
                            # over) provider/model. Flag OFF → these equal run's own
                            # → byte-identical dispatch.
                            pump_provider=_active_provider,
                            pump_model=_active_model,
                            pump_temp=_agentic_temp,
                            pump_top_p=_agentic_top_p,
                            pump_tool_choice=_round_tool_choice,
                            # Scope bindes som default-arg, saa hver attempt's
                            # worker-traad ser praecis dette runs scope.
                            pump_tool_scope=tool_scope or "",
                        ) -> None:
                            # KONTEKST-PROPAGATION (2026-10-22, maalt rod): den
                            # agentiske runde byggede sin prompt med TOMT scope —
                            # `copy_context()` alene er ikke nok, fordi
                            # `stream_visible_followup` kalder prompt-byggeren
                            # inde i worker-traaden, hvor ContextVar'en ikke
                            # foelger med. Maalt paa Bjorns egen tur
                            # (visible-0d94113a): runde 1 fik CODE MODE, runde 2
                            # fik "uden mode-signal" — orienteringen blev kastet
                            # vaek i hver efterfoelgende runde. Saettes derfor
                            # EKSPLICIT her, symmetrisk med `pump_first_pass`.
                            _scope_token_ag = None
                            try:
                                from core.tools.tool_scoping import (
                                    set_tool_scope as _set_scope_ag,
                                )
                                if pump_tool_scope:
                                    _scope_token_ag = _set_scope_ag(pump_tool_scope)
                            except Exception:
                                _scope_token_ag = None
                            _log_round_tool_scope(
                                run.run_id, rnd + 1, pump_tool_scope, tool_defs,
                            )
                            try:
                                _gen = _vf.stream_visible_followup(
                                    provider=pump_provider,
                                    model=pump_model,
                                    base_messages=round_base_messages,
                                    trailing_messages=round_trailing,
                                    exchanges=_followup_exchanges,
                                    tool_definitions=tool_defs,
                                    round_index=rnd,
                                    thinking_mode=_thinking_for_round(run, _followup_exchanges),
                                    temperature=pump_temp,
                                    top_p=pump_top_p,
                                    tool_choice=pump_tool_choice,
                                    run_id=run.run_id,
                                    session_id=run.session_id,
                                    autonomous=run.autonomous,
                                )
                                # Expose this attempt's generator so a retry can
                                # force-close it (D11). Keyed by epoch so a stale
                                # close from a superseded attempt is a no-op.
                                gen_holder[epoch] = _gen
                                for _event in _gen:
                                    loop.call_soon_threadsafe(q.put_nowait, _event)
                            except Exception as _ae:
                                # §11.4-finding: a RAISED transient drop (the PRIMARY
                                # cut class — most realistic socket-drop) is caught
                                # here and sets _a_failure WITHOUT firing
                                # note_round_failed, so the round failure was centrally
                                # SILENT (only the yielded-FollowupFailed path fired the
                                # nerve). Classify (B11 taxonomy = single retryability
                                # source) and fire the nerve so the raised socket-drop
                                # is no longer invisible. Self-safe: classification +
                                # nerve are wrapped, never throw back into the pump.
                                # NOTE: this only ADDS the nerve — break/retry behavior
                                # is unchanged (Fase 1 4.1 builds the retry loop later).
                                _err = str(_ae) or "unknown"
                                try:
                                    from core.services.stream_failure_kind import (
                                        classify_failure as _classify_fk,
                                    )
                                    _fk, _retry = _classify_fk(
                                        http_status=None, error_text=_err)
                                except Exception:
                                    _fk, _retry = "", False
                                failure.update(
                                    {
                                        "round": rnd + 1,
                                        "error": _err,
                                        "summary": f"followup-round-{rnd + 1}-provider-error: {_err}",
                                        "failure_kind": _fk,
                                        "http_status": None,
                                        "retryable": bool(_retry),
                                    }
                                )
                                try:
                                    from core.services import followup_observer as _fu_obs_raise
                                    _fu_obs_raise.note_round_failed(
                                        run.run_id, rnd + 1, run.provider, _err,
                                        failure_kind=_fk, retryable=bool(_retry),
                                        raised=True)
                                except Exception:
                                    pass
                            finally:
                                # Executor-traade genbruges: lad aldrig dette
                                # runs scope blive haengende til en senere
                                # prompt-assembly i samme traad.
                                try:
                                    from core.tools.tool_scoping import (
                                        reset_tool_scope as _reset_scope_ag,
                                    )
                                    _reset_scope_ag(_scope_token_ag)
                                except Exception:
                                    pass
                                loop.call_soon_threadsafe(q.put_nowait, sentinel)

                        logger.info(
                            "agentic-followup-pump-start run_id=%s round=%d provider=%s model=%s "
                            "tools=%d tool_choice=%s",
                            run.run_id, _agentic_round + 1, run.provider, run.model,
                            len(_round_tool_definitions or []),
                            _round_tool_choice or "auto",
                        )
                        import contextvars as _cv_ag
                        _ag_ctx = _cv_ag.copy_context()
                        loop.run_in_executor(None, lambda: _ag_ctx.run(_pump_agentic))

                        # Mid-stream steer support: poll the queue with a short
                        # timeout so we can also check for steers between chunks.
                        # If a steer arrives mid-token, we abandon the in-flight
                        # provider call (executor thread completes in background;
                        # its later events go to a queue we no longer drain) and
                        # restart the next round with the steer in base_messages.
                        _round_start_t = time.monotonic()
                        # Watchdog has two clocks:
                        # - total round ceiling prevents endless provider calls
                        # - silence ceiling catches stalled streams while allowing
                        #   long rounds that keep producing deltas/tool calls.
                        _round_overall_timeout_s = float(_agentic_budget.get("round_total_timeout_s") or 300.0)
                        _round_silence_timeout_s = float(_agentic_budget.get("round_silence_timeout_s") or 180.0)
                        _last_provider_progress_t = _round_start_t
                        _fu_last_beat = _round_start_t  # keepalive under followup-model-vent
                        _mid_round_steers: list[dict[str, object]] = []
                        while True:
                            try:
                                _a_item = await asyncio.wait_for(_a_queue.get(), timeout=1.0)
                            except asyncio.TimeoutError:
                                _now_t = time.monotonic()
                                # Sult-signal: var VORES event-loop blokeret i vinduet?
                                # I så fald er tavsheden vores skyld, ikke providerens →
                                # watchdog'en giver nåde i stedet for at kassere runet
                                # (17. aug: 515 req/min poll-storm → lag 347ms → 13 cutoffs).
                                try:
                                    from core.services.central_loop_lag import (
                                        recent_peak_ms as _lag_wd)
                                    _wd_lag_ms = _lag_wd(10.0)
                                except Exception:
                                    _wd_lag_ms = 0.0
                                _watchdog_reason = _agentic_watchdog_timeout_reason(
                                    started_at=_round_start_t,
                                    last_progress_at=_last_provider_progress_t,
                                    now=_now_t,
                                    max_total_s=_round_overall_timeout_s,
                                    max_silence_s=_round_silence_timeout_s,
                                    loop_lag_peak_ms=_wd_lag_ms,
                                )
                                # Keepalive-heartbeat under followup-rundens model-vent
                                # (PROVIDER-AGNOSTISK idle-gap-fix, Bjørn 2026-06-23): first-
                                # pass havde keepalive, followup IKKE → enhver models TTFT/
                                # stille-vent gjorde SSE'en tavs → mobil/desk droppede
                                # forbindelsen → det (gemte) svar forsvandt. Nu dækket her
                                # ligesom first-pass. Hvert ~5s tavshed.
                                if not _watchdog_reason and (_now_t - _fu_last_beat) >= 5.0:
                                    _fu_last_beat = _now_t
                                    try:
                                        touch_active_visible_run(run.run_id)
                                    except Exception:
                                        pass
                                    yield _sse("heartbeat", {
                                        "type": "heartbeat",
                                        "run_id": run.run_id,
                                        "phase": "agentic_followup",
                                        "round": _agentic_round + 1,
                                    })
                                if _watchdog_reason:
                                    if not _a_failure:
                                        # D11: a silence/idle-timeout is a
                                        # provider_stall — NOT retryable on the same
                                        # provider (re-sampling just re-stalls). Tag
                                        # it explicitly so the Fase 1 retry-decision
                                        # routes it to the interruption path, never a
                                        # retry. failure_kind/retryable are the single
                                        # retryability source (B11).
                                        from core.services.stream_failure_kind import (
                                            FailureKind as _FK_stall,
                                        )
                                        _a_failure.update({
                                            "round": _agentic_round + 1,
                                            "error": f"{_watchdog_reason}: timed out waiting for provider stream item",
                                            "summary": f"agentic-round-{_agentic_round + 1}-{_watchdog_reason}",
                                            "failure_kind": _FK_stall.PROVIDER_STALL,
                                            "retryable": False,
                                        })
                                    break
                                # Check for mid-stream steers
                                try:
                                    _new_steers = consume_visible_run_steers(run.run_id)
                                except Exception:
                                    _new_steers = []
                                # Check for controller cancellation (Cancel button)
                                if controller.is_cancelled():
                                    _agentic_loop_exit_reason = "user-cancelled"
                                    # «cancelled», IKKE «interrupted». Stop-endepunktet har
                                    # allerede skrevet brugerens stop durabelt ned via
                                    # settle_user_stop (explicit_user_cancel=True). Markerede vi
                                    # her «interrupted», overskrev vi den beslutning — og en
                                    # afbrudt tur er en genoptagelses-kandidat, mens en annulleret
                                    # ikke er. Maalt 18/9-2026: tre ture stod som
                                    # interrupted/user-cancelled-during-agentic-loop og blev
                                    # tilbudt igen, mens de to stop der ramte uden for loekken
                                    # korrekt stod som cancelled.
                                    _outcome_state.mark(_CANCELLED_STATUS, finalized=False)
                                    _outcome_state.set_error("user-cancelled-during-agentic-loop")
                                    try:
                                        from core.services.agentic_checkpoints import save_checkpoint as _save_agentic_checkpoint
                                        _save_agentic_checkpoint(
                                            run_id=run.run_id,
                                            session_id=run.session_id,
                                            user_message=run.user_message,
                                            provider=run.provider,
                                            model=run.model,
                                            round_index=_agentic_round + 1,
                                            phase="user-cancelled",
                                            exchanges=_followup_exchanges,
                                            partial_text="".join(_all_followup_parts),
                                            exit_reason="user-cancelled",
                                        )
                                    except Exception:
                                        pass
                                    break
                                if _new_steers:
                                    _mid_round_steers.extend(_new_steers)
                                    yield _sse("steer_received", {
                                        "type": "steer_received",
                                        "run_id": run.run_id,
                                        "mid_stream": True,
                                        "count": len(_new_steers),
                                        "content": str(_new_steers[0].get("content") or "")[:200],
                                    })
                                    logger.info(
                                        "agentic-mid-stream-interrupt run_id=%s round=%d steers=%d",
                                        run.run_id, _agentic_round + 1, len(_new_steers),
                                    )
                                    break
                                continue
                            if _a_item is _a_sentinel:
                                break
                            _last_provider_progress_t = time.monotonic()
                            if isinstance(_a_item, _vf.FollowupDelta):
                                if _a_item.delta:
                                    _a_parts.append(_a_item.delta)
                                    _all_followup_parts.append(_a_item.delta)
                                    # Opfølgnings-runder logførte IKKE rækkefølge —
                                    # så en tur med flere runder tabte den helt.
                                    _turn.note_text()
                                    _ren = _skrub.foed(_a_item.delta)
                                    # Flade-frigivelsesgate på followup-vejen
                                    # (2/12-2026): SAMME run-lokale gate som
                                    # first-pass. Uden den gik followup-deltaer rå
                                    # til SSE mens persistensen normaliserede — to
                                    # projektioner af samme svar.
                                    _safe, _surfaces, _degradations = (
                                        _gate_feed(_ren) if _ren else ("", (), ()))
                                    if _safe:
                                        _turn.add_text(_safe, _degradations)
                                        yield _sse("delta", {
                                            "type": "delta",
                                            "run_id": run.run_id,
                                            "delta": _safe,
                                            **_surface_fields(_surfaces, _degradations, _safe),
                                        })
                                continue
                            if isinstance(_a_item, _vf.FollowupReasoningDelta):
                                # Live reasoning-trace (thinking-mode) → frontend viser
                                # et foldbart 'tænker…'-felt. Kun visning; persistens
                                # sker via reasoning_content i FollowupDone.
                                if _a_item.delta:
                                    _all_followup_reasoning_parts.append(_a_item.delta)
                                    _turn.add_thinking(_a_item.delta)
                                    yield _sse("reasoning_delta", {
                                        "type": "reasoning_delta",
                                        "run_id": run.run_id,
                                        "delta": _a_item.delta,
                                    })
                                continue
                            if isinstance(_a_item, _vf.FollowupToolCalls):
                                _a_tool_calls.extend(_a_item.tool_calls)
                                for _tc in (_a_item.tool_calls or []):
                                    _turn.note_tool(_tc)
                                _turn.close_segment()
                                continue
                            if isinstance(_a_item, _vf.FollowupFailed):
                                # Carry the B11 structured taxonomy (failure_kind +
                                # http_status) forward — the single retryability source
                                # Fase 1's round-retry (4.1) will read. Both default
                                # ""/None so legacy adapters that don't populate them
                                # are unaffected.
                                _yk = getattr(_a_item, "failure_kind", "") or ""
                                _ys = getattr(_a_item, "http_status", None)
                                # Resolve retryability via the single source (B11)
                                # so the Fase 1 retry-decision can read it directly.
                                try:
                                    from core.services.stream_failure_kind import (
                                        is_retryable_kind as _is_retry_yk,
                                    )
                                    _yr = _is_retry_yk(_yk) if _yk else False
                                except Exception:
                                    _yr = False
                                _a_failure = {
                                    "round": _a_item.round_index + 1,
                                    "error": _a_item.error,
                                    "summary": _a_item.summary,
                                    "failure_kind": _yk,
                                    "http_status": _ys,
                                    "retryable": _yr,
                                }
                                # Followup-cluster: round-fejl synlig (copilot-400/thinking-bug).
                                try:
                                    from core.services import followup_observer as _fu_obs
                                    _fu_obs.note_round_failed(
                                        run.run_id, _a_item.round_index + 1,
                                        run.provider, str(_a_item.error or _a_item.summary or ""),
                                        failure_kind=_yk, http_status=_ys, raised=False)
                                except Exception:
                                    pass
                                continue
                            if isinstance(_a_item, _vf.FollowupDone):
                                _a_finish_reason = str(_a_item.finish_reason or "")
                                _a_pending_tool_intent = bool(
                                    getattr(_a_item, "pending_tool_intent", False))
                                # Flade-gate på followup-vejen (2/12-2026).
                                # Beslutning: flush ved HVER FollowupDone. Hver
                                # followup-runde er en selvstændig modelfuldførelse
                                # med sin egen komplette tekst; en fence der ikke
                                # lukker inden runden slutter kan ikke blive en
                                # gyldig flade i denne runde. At holde på tværs af
                                # runder ville blande tekst fra to svar og lade en
                                # uafsluttet fence stå og vente på et delta der
                                # aldrig kommer. Følgen er bevidst: en flade kan
                                # IKKE bygges over to followup-runder.
                                _rest = _skrub.skyl() or ""
                                if _a_item.text and not _a_parts:
                                    _a_parts.append(_a_item.text)
                                    _all_followup_parts.append(_a_item.text)
                                    _rest += _a_item.text
                                _rest, _surfaces, _degradations = _gate_afslut(_rest)
                                if _rest:
                                    _turn.add_text(_rest, _degradations)
                                    yield _sse("delta", {
                                        "type": "delta", "run_id": run.run_id,
                                        "delta": _rest,
                                        **_surface_fields(_surfaces, _degradations, _rest),
                                    })
                                # Stash reasoning so the ToolExchange built below
                                # carries it forward to the next followup round.
                                _a_round_reasoning = str(_a_item.reasoning_content or "")
                                # Track for final persistence: hvis denne round
                                # produced reasoning, store it so we can replay
                                # it in the next session.
                                if _a_round_reasoning:
                                    _persist_reasoning = _a_round_reasoning
                                # ── CUT-OFF (2026-08-19, Bjørn: "runnet stod som
                                # completed" men svaret døde midt i sætningen).
                                # Provideren lukkede streamen med finish_reason=
                                # "length" → svaret er afkortet. Det er IKKE en ren
                                # succes: flag + incident i Centralen (bump ved
                                # gentagelse). Retry-stien (fase 1, kill-switch)
                                # kan senere tage den herfra; indtil da er den i
                                # det mindste SYNLIG — aldrig tavs.
                                if _a_item.finish_reason == "length":
                                    _a_truncated = True
                                    try:
                                        from core.services import followup_observer as _fu_trunc
                                        _fu_trunc.note_truncation(
                                            run.run_id,
                                            provider=str(run.provider or ""),
                                            model=str(run.model or ""),
                                            text_len=len(_a_item.text or ""),
                                            round_num=_agentic_round + 1)
                                    except Exception:
                                        pass
                                    # ── FORTSÆT (2026-08-20): tving modellen til at
                                    # fortsætte præcis der hvor streamen blev lukket
                                    # (finish_reason="length"). a585c808 gjorde
                                    # truncation SYNLIG — dette redder svaret. Én
                                    # continuation-runde; hvis den selv afkortes
                                    # eller fejler → behold flaget + det delvise
                                    # svar (self-safe, aldrig værre end i går).
                                    _partial = str(_a_item.text or "")
                                    if _partial:
                                        try:
                                            _cont_text = await asyncio.to_thread(
                                                _vf.synthesize_continuation,
                                                provider=str(run.provider or ""),
                                                model=str(run.model or ""),
                                                base_messages=_round_base_messages,
                                                exchanges=_followup_exchanges,
                                                partial_text=_partial,
                                            )
                                        except Exception:
                                            _cont_text = ""
                                        if _cont_text:
                                            _a_parts.append(_cont_text)
                                            _all_followup_parts.append(_cont_text)
                                            yield _sse("delta", {
                                                "type": "delta",
                                                "run_id": run.run_id,
                                                "delta": _cont_text,
                                            })
                                continue

                        # ── Fase 1 retry-decision (spec §4.1/C11/D11/E11) ────────
                        # The drain loop has ended for THIS attempt. Decide whether
                        # to RETRY the same round (preserving the turn) or break out
                        # to the existing post-drain handling (prose-redning, steer,
                        # tool-exec, or the interruption path). EVERYTHING here is
                        # gated behind the kill-switch: with it OFF we break
                        # immediately → the body ran exactly once → byte-identical.
                        try:
                            _retry_enabled = _vf.agentic_round_retry_enabled()
                        except Exception:
                            _retry_enabled = False
                        try:
                            _failover_enabled = _vf.provider_failover_enabled()
                        except Exception:
                            _failover_enabled = False
                        if not _a_failure:
                            # Success / clean round. Fase 3 (S6): record_success on the
                            # active provider so a transient blip earlier this turn
                            # closes the breaker. Gated so flag-OFF stays byte-identical.
                            if _retry_enabled or _failover_enabled:
                                try:
                                    from core.services import (
                                        provider_circuit_breaker as _cb_ok,
                                    )
                                    _cb_ok.pp_record_success(_active_provider)
                                except Exception:
                                    pass
                            break  # success / clean round → proceed (no retry).
                        if not _retry_enabled and not _failover_enabled:
                            break  # both kill-switches OFF → today's behavior.

                        # Classify via the structured failure_kind/retryable already
                        # attached to _a_failure (B11). provider_stall is NOT
                        # retryable (D11) on the SAME provider, but it DOES count
                        # toward opening the breaker (a stalling provider is failing).
                        _fk = str(_a_failure.get("failure_kind") or "")
                        _retryable = bool(_a_failure.get("retryable"))
                        if not _retryable and _fk:
                            try:
                                from core.services.stream_failure_kind import (
                                    is_retryable_kind as _is_retry_kind,
                                )
                                _retryable = _is_retry_kind(_fk)
                            except Exception:
                                _retryable = False

                        # ── Fase 3 (S6/§11.2): per-provider circuit-breaker ──────────
                        # Record this round failure against the ACTIVE provider's
                        # shared breaker. provider_stall counts too (a stalling
                        # provider is down). Then check: is the provider's breaker
                        # OPEN? If so, the provider is DEAD — do NOT retry-storm it;
                        # fail over (if enabled) or fall to graceful exhaustion.
                        _breaker_open = False
                        try:
                            from core.services import provider_circuit_breaker as _cb_fail
                            _cb_fail.pp_record_failure(_active_provider)
                            _breaker_open = _cb_fail.pp_is_open(_active_provider)
                        except Exception:
                            _breaker_open = False

                        # ── Provider failover (S6, REQUIRED) ─────────────────────────
                        # When the active provider is unavailable (breaker OPEN) we do
                        # NOT retry the same provider. If failover is enabled, we have
                        # NOT already failed over this turn, and a reliable fallback
                        # exists → rebind the active provider/model for the REST of the
                        # turn and re-sample (S3: tools are NOT re-executed — the pump
                        # re-uses _followup_exchanges unchanged). Emit a provider_failover
                        # nerve (from→to). One failover per turn → no infinite chain.
                        if _breaker_open and _failover_enabled and not _did_failover:
                            try:
                                _fo_target = _vf.pick_failover_target(
                                    _active_provider, _active_model)
                            except Exception:
                                _fo_target = None
                            if _fo_target is not None:
                                _fo_from_p, _fo_from_m = _active_provider, _active_model
                                _active_provider, _active_model = _fo_target
                                _did_failover = True
                                # MN-004 (Bjoern 9/12-2026): de exchanges der nu
                                # genbruges, kommer fra den provider vi forlod.
                                # Uden markeringen ser det ud som om modellen
                                # husker sin EGEN taenkning, mens den laeser en
                                # andens. Markeringen foelger med exchangen ind i
                                # beskedlisten og overlever replay.
                                try:
                                    import dataclasses as _dc_fo
                                    _followup_exchanges = [
                                        _dc_fo.replace(_ex_fo, reasoning_translated=True)
                                        for _ex_fo in _followup_exchanges
                                    ]
                                except Exception:
                                    pass
                                # Budget: a failover consumes a turn-retry slot so the
                                # whole turn stays bounded even if the fallback also dies.
                                _turn_total_retries += 1
                                # Observe the failover edge to the Central (stream).
                                try:
                                    from core.services.central_core import (
                                        central as _central_fo,
                                    )
                                    _central_fo().observe({
                                        "cluster": "stream",
                                        "nerve": "provider_failover",
                                        "run_id": str(run.run_id or ""),
                                        "round": _agentic_round + 1,
                                        "from_provider": str(_fo_from_p or ""),
                                        "from_model": str(_fo_from_m or ""),
                                        "to_provider": str(_active_provider or ""),
                                        "to_model": str(_active_model or ""),
                                        "failure_kind": _fk,
                                    })
                                except Exception:
                                    pass
                                logger.warning(
                                    "provider-failover run_id=%s round=%d %s/%s -> %s/%s "
                                    "(breaker open, kind=%s)",
                                    run.run_id, _agentic_round + 1, _fo_from_p,
                                    _fo_from_m, _active_provider, _active_model, _fk,
                                )
                                # Emit a visible failover signal so desk/mobile can
                                # surface "switched to a backup provider".
                                yield _sse("provider_failover", {
                                    "type": "provider_failover",
                                    "run_id": run.run_id,
                                    "round": _agentic_round + 1,
                                    "to_provider": str(_active_provider or ""),
                                })
                                # C11: discard the failed attempt's partial before the
                                # fallback re-streams fresh deltas (same contract as a
                                # round-retry). Then re-enter the attempt loop on the
                                # NEW provider — no same-provider retry-storm.
                                try:
                                    _dead_gen_fo = _pump_gen_holder.get(_round_epoch)
                                    if _dead_gen_fo is not None and hasattr(
                                            _dead_gen_fo, "close"):
                                        _dead_gen_fo.close()
                                except Exception:
                                    pass
                                _round_epoch += 1
                                del _all_followup_parts[_round_partial_snapshot:]
                                _turn.discard_round_partial()
                                yield _sse("round_restart_discard_partial", {
                                    "type": "round_restart_discard_partial",
                                    "run_id": run.run_id,
                                    "round": _agentic_round + 1,
                                })
                                continue  # re-sample this round on the fallback provider.

                        # Breaker OPEN but no failover available (flag off / already
                        # failed over / no target) → the active provider is dead and
                        # we have nowhere to go. Force exhaustion: do NOT retry-storm
                        # a known-dead provider. _retryable→False routes us into the
                        # graceful-degrade exhaustion path below (checkpointed partial
                        # + honest note + interruption nerve — never a blank loss).
                        if _breaker_open:
                            _retryable = False

                        # Budget checks (E11/S2/P6): per-round cap, hard turn-total
                        # retry cap, and a turn wall-clock deadline. Any exhaustion →
                        # graceful-degrade (emit checkpointed partial + honest note)
                        # then fall to the interruption path — NEVER an empty loss.
                        _under_round_budget = _round_retry_count < _round_stream_max_retries
                        _under_turn_budget = _turn_total_retries < _turn_total_retry_cap
                        _under_wall_clock = (
                            time.monotonic() - _turn_started_at) < _turn_wall_clock_cap_s
                        # Same-provider retry requires the round-retry kill-switch ON.
                        # (With only failover enabled, a non-failover-able failure must
                        # NOT trigger same-provider retries — flag isolation.)
                        _can_retry = (
                            _retry_enabled and _retryable and _under_round_budget
                            and _under_turn_budget and _under_wall_clock)

                        if not _can_retry:
                            # Exhausted (or non-retryable). If we DID retry at least
                            # once and ran out of budget, mark it exhausted so the
                            # Central can see retry merely deferred the death (S7).
                            if _retryable and _round_retry_count > 0:
                                _exhaust_reason = (
                                    "round-budget" if not _under_round_budget
                                    else "turn-budget" if not _under_turn_budget
                                    else "wall-clock")
                                try:
                                    from core.services import followup_observer as _fu_ex
                                    _fu_ex.note_round_retry(
                                        run.run_id, _agentic_round + 1,
                                        _round_retry_count,
                                        str(_a_failure.get("summary") or _fk),
                                        outcome="exhausted",
                                        failure_kind=_fk, reason_detail=_exhaust_reason)
                                except Exception:
                                    pass
                                # P6 graceful-degrade: surface the checkpointed
                                # partial (already in _all_followup_parts, NOT
                                # truncated on the exhausting attempt) + an honest
                                # note so the user never gets a blank loss. The
                                # interruption nerve still fires below.
                                _exhaust_note = _gn.forbindelsen_glippede()  # klasse 3
                                _a_parts.append(_exhaust_note)
                                _all_followup_parts.append(_exhaust_note)
                                yield _sse("delta", {
                                    "type": "delta",
                                    "run_id": run.run_id,
                                    "delta": _exhaust_note,
                                })
                            break  # → existing interruption path (with partial intact).

                        # ── We WILL retry this round ─────────────────────────────
                        _round_retry_count += 1
                        _turn_total_retries += 1
                        _attempt_no = _round_retry_count

                        # D11 pump-fence: force-close the failed attempt's provider
                        # generator so there is no orphaned concurrent provider
                        # stream when we spawn a fresh pump. The dead pump's late
                        # queue puts target _a_queue, which we REBIND at the top of
                        # the next iteration → they go to a queue we no longer drain
                        # (the epoch is realized as a fresh queue + bumped token).
                        try:
                            _dead_gen = _pump_gen_holder.get(_round_epoch)
                            if _dead_gen is not None and hasattr(_dead_gen, "close"):
                                _dead_gen.close()  # force-close provider socket/stream
                        except Exception:
                            pass
                        _round_epoch += 1  # bump fence token (stale puts ignored)

                        # C11 partial-discard: truncate _all_followup_parts back to
                        # the round-entry snapshot so the partial text streamed by the
                        # FAILED attempt is discarded (the re-run streams fresh deltas;
                        # without this we double-emit/double-persist on the exact
                        # "thinks-a-bit-BANG" case). Emit a typed SSE so desk/mobile
                        # reducers discard the on-screen partial for this run.
                        #
                        # CLIENT CONTRACT — `round_restart_discard_partial`:
                        #   { type, run_id, round } → on receipt the client MUST drop
                        #   any not-yet-finalized streamed delta text for this run's
                        #   CURRENT round and await fresh deltas. It is advisory: a
                        #   client that ignores it stays correct because the SERVER's
                        #   persisted answer (_all_followup_parts) is already truncated;
                        #   only the live on-screen partial would briefly duplicate.
                        del _all_followup_parts[_round_partial_snapshot:]
                        _turn.discard_round_partial()
                        yield _sse("round_restart_discard_partial", {
                            "type": "round_restart_discard_partial",
                            "run_id": run.run_id,
                            "round": _agentic_round + 1,
                        })

                        # S3 invariant: a retry RE-SAMPLES the model ONLY. The
                        # sampling failure occurs BEFORE this round's tools run (tool
                        # execution is below the `if _a_failure: break` post-drain
                        # block, ~line 2660), so _followup_exchanges is unchanged and
                        # NO tool is ever re-executed on the retry path. The re-run
                        # sends byte-identical messages (same base_messages + same
                        # _followup_exchanges snapshot, same tool_defs decision).

                        # Backoff with jitter (shared single-source helper, S4/§11.2).
                        # Keepalive keeps flowing DURING backoff (no silent gap): emit
                        # a "Reconnecting" signal + heartbeats while we wait.
                        try:
                            from core.services.stream_failure_kind import (
                                compute_backoff_with_jitter as _backoff_fn,
                            )
                            _backoff_s = _backoff_fn(_round_retry_count - 1)
                        except Exception:
                            _backoff_s = min(0.6 * (2 ** (_round_retry_count - 1)), 8.0)

                        # note_round_retry(recovered) is fired AFTER the next attempt
                        # succeeds; here we emit the visible "Reconnecting n/m" signal.
                        yield _sse("retry", {
                            "type": "retry",
                            "run_id": run.run_id,
                            "round": _agentic_round + 1,
                            "attempt": _attempt_no,
                            "max_attempts": _round_stream_max_retries,
                            "failure_kind": _fk,
                            "message": (
                                f"Reconnecting runde {_agentic_round + 1}, "
                                f"forsøg {_attempt_no}/{_round_stream_max_retries}"),
                        })
                        logger.warning(
                            "agentic-round-retry run_id=%s round=%d attempt=%d/%d "
                            "kind=%s turn_total=%d backoff=%.1fs",
                            run.run_id, _agentic_round + 1, _attempt_no,
                            _round_stream_max_retries, _fk, _turn_total_retries,
                            _backoff_s,
                        )
                        # Sleep in short slices so the keepalive heartbeat keeps the
                        # SSE alive during backoff (S4: backoff must not reintroduce a
                        # silent gap that drops mobile/desk sockets).
                        _bo_deadline = time.monotonic() + max(0.0, _backoff_s)
                        while True:
                            _remaining = _bo_deadline - time.monotonic()
                            if _remaining <= 0:
                                break
                            await asyncio.sleep(min(_remaining, 4.0))
                            try:
                                touch_active_visible_run(run.run_id)
                            except Exception:
                                pass
                            yield _sse("heartbeat", {
                                "type": "heartbeat",
                                "run_id": run.run_id,
                                "phase": "agentic_round_retry_backoff",
                                "round": _agentic_round + 1,
                                "attempt": _attempt_no,
                            })
                        # Stash the attempt number so the NEXT successful drain can
                        # fire note_round_retry(recovered).
                        _pending_recovered_attempt = _attempt_no
                        continue  # re-enter the attempt loop → re-sample this round.

                    # If we got here via a successful retry (the attempt that just
                    # broke out had no failure but a prior attempt retried), fire the
                    # recovered nerve (S7) so the Central sees retry actually rescued
                    # the turn. Only when the final attempt SUCCEEDED (no _a_failure).
                    if (not _a_failure) and locals().get("_pending_recovered_attempt"):
                        try:
                            from core.services import followup_observer as _fu_rec
                            _fu_rec.note_round_retry(
                                run.run_id, _agentic_round + 1,
                                int(_pending_recovered_attempt), "",
                                outcome="recovered", provider=run.provider)
                        except Exception:
                            pass
                        _pending_recovered_attempt = 0

                    # ── Prosa-tool-call-redning (followup, tool-leak-fix 2026-06-21) ──
                    # deepseek-v4-flash narrer nogle gange tool-kald som prosa i
                    # followup-runder ([navn]: {json}) i stedet for strukturerede kald.
                    # Konvertér dem til ægte kald så denne runde EKSEKVERER dem (i stedet
                    # for at behandle teksten som det endelige svar og lække/blokere).
                    if not _a_tool_calls and _a_parts:
                        try:
                            from core.services.prose_tool_calls import extract_prose_tool_calls
                            from core.tools.simple_tools import _TOOL_HANDLERS as _ptc_handlers_fu
                            _fu_cleaned, _fu_calls = extract_prose_tool_calls(
                                "".join(_a_parts), _ptc_handlers_fu.keys(),
                            )
                            if _fu_calls:
                                _a_tool_calls.extend(_fu_calls)
                                _a_parts[:] = [_fu_cleaned] if _fu_cleaned else []
                                logger.warning(
                                    "prose-tool-call-redning (followup r%d): konverterede "
                                    "%d prosa-kald run_id=%s",
                                    _agentic_round + 1, len(_fu_calls), run.run_id,
                                )
                        except Exception as _fu_ptc_exc:
                            logger.debug("prose-tool-call-parse (followup) fejlede: %s", _fu_ptc_exc)

                    # If mid-round steers landed, inject them as user messages
                    # and skip tool execution this round — the LLM call was
                    # abandoned mid-token; we'll re-enter the loop with the
                    # steer added so the next round picks up where we steered.
                    if _mid_round_steers:
                        # Record the abandoned partial as an empty exchange so
                        # the next prompt has a clean slate (no half-tool-calls
                        # leaked into the followup history). Den laegges FOER
                        # styringen: partialen blev skrevet foer brugeren greb
                        # ind. Laa styringen foerst, stod partialen som den
                        # SIDSTE besked og modellen ville fortsaette den
                        # afbrudte tekst i stedet for at foelge styringen.
                        _followup_exchanges.append(
                            _vf.ToolExchange(
                                text=_exchange_text(),
                                tool_calls=[], results=[],
                            )
                        )
                        # Styringen gaar i HISTORIKKEN, ikke i halen
                        # (7/10-2026): i halen blev den gensendt som frisk
                        # brugerbesked i hver runde. Se ToolExchange.user_message.
                        from core.services.visible_run_steers import append_real_user_steers
                        _, _mid_steer_stop = append_real_user_steers(
                            _followup_exchanges, _mid_round_steers)
                        if _mid_steer_stop:
                            _agentic_loop_exit_reason = "user-steer-stop-mid-stream"
                        try:
                            _save_agentic_checkpoint(
                                run_id=run.run_id,
                                session_id=run.session_id,
                                user_message=run.user_message,
                                provider=run.provider,
                                model=run.model,
                                round_index=_agentic_round + 1,
                                phase="mid-round-steer",
                                exchanges=_followup_exchanges,
                                partial_text="".join(_all_followup_parts),
                                exit_reason=_agentic_loop_exit_reason,
                            )
                        except Exception:
                            pass
                        if _agentic_loop_exit_reason == "user-steer-stop-mid-stream":
                            break
                        continue  # re-enter for-loop next round

                    if _a_failure:
                        _failure_summary = str(_a_failure.get("summary") or "agentic-round-provider-error")
                        _interruption = {
                            "run_id": run.run_id,
                            "lane": run.lane,
                            "provider": run.provider,
                            "model": run.model,
                            "phase": "agentic-round",
                            "round": int(_a_failure.get("round") or (_agentic_round + 1)),
                            **_classify_visible_run_interruption(str(_a_failure.get("error") or _failure_summary)),
                            "error": str(_a_failure.get("error") or ""),
                            "summary": _failure_summary,
                        }
                        _update_visible_execution_trace(
                            run,
                            {
                                "provider_second_pass_status": "failed",
                                "provider_error_summary": _failure_summary,
                                "provider_call_count": max(
                                    int((get_last_visible_execution_trace() or {}).get("provider_call_count") or 1),
                                    _agentic_round + 2,
                                ),
                            },
                        )
                        event_bus.publish(
                            "runtime.visible_run_interrupted",
                            _interruption,
                        )
                        # Unified fejl-system (2026-06-23): ÉN konsistent bruger-vendt fejl
                        # i stedet for tavst-hæng. Centralen mapper reason→envelope, gør den
                        # sporbar (user_error pr. correlation_id) og leverer samme form til
                        # desk (synkron system_event her) som companion/UI får. Self-safe.
                        try:
                            from core.services import central_error_envelope as _cee
                            _env = _cee.for_interruption(
                                reason=str(_interruption.get("interruption_reason") or "runtime-error"),
                                run_id=run.run_id,
                                detail=str(_interruption.get("error") or ""))
                            _cee.emit(_env, session_id=run.session_id)
                            yield _sse("error", _env.to_client_event())
                        except Exception:
                            pass
                        try:
                            from core.services.in_flight_runs import mark_interrupted
                            mark_interrupted(
                                run.run_id,
                                reason=str(_interruption.get("interruption_reason") or "provider-error"),
                                summary=_failure_summary,
                            )
                        except Exception:
                            pass
                        # Scenarie 24: faldt modelkaldet i SELVE korrektionsrunden,
                        # er fladens udfald ukendt — den oprindelige flade leveres
                        # med den faste ærlige notits, aldrig som en succes.
                        try:
                            from core.services.flade_active_recovery import (
                                note_render_correction_failed as _rf_failed,
                                active_render_notice as _rf_notice_fn,
                            )
                            _rf_failed(run, _turn)
                            _rf_notice = _rf_notice_fn(run, _turn)
                            if _rf_notice:
                                _turn.add_text(_rf_notice)
                                _all_followup_parts.append(_rf_notice)
                                yield _sse("delta", {
                                    "type": "delta", "run_id": run.run_id,
                                    "delta": _rf_notice,
                                })
                        except Exception:
                            logger.warning("render-correction-fejl-notits fejlede", exc_info=True)
                        _outcome_state.mark("interrupted", finalized=False)
                        _outcome_state.set_error(str(_interruption.get("error") or _failure_summary))
                        _agentic_loop_exit_reason = f"interrupted:{_failure_summary}"
                        try:
                            _save_agentic_checkpoint(
                                run_id=run.run_id,
                                session_id=run.session_id,
                                user_message=run.user_message,
                                provider=run.provider,
                                model=run.model,
                                round_index=_agentic_round + 1,
                                phase="interrupted",
                                exchanges=_followup_exchanges,
                                partial_text="".join(_all_followup_parts),
                                exit_reason=_failure_summary,
                            )
                        except Exception:
                            pass
                        break

                    # ── Check for user cancellation (Cancel button) ──
                    if controller.is_cancelled():
                        _agentic_loop_exit_reason = "user-cancelled"
                        # Se noten ved den anden afbrydelses-kontrol: «cancelled» maa ikke
                        # blive til «interrupted», ellers genoptages brugerens eget stop.
                        _outcome_state.mark(_CANCELLED_STATUS, finalized=False)
                        _outcome_state.set_error("user-cancelled-during-agentic-loop")
                        try:
                            from core.services.agentic_checkpoints import save_checkpoint as _save_agentic_checkpoint
                            _save_agentic_checkpoint(
                                run_id=run.run_id,
                                session_id=run.session_id,
                                user_message=run.user_message,
                                provider=run.provider,
                                model=run.model,
                                round_index=_agentic_round + 1,
                                phase="user-cancelled",
                                exchanges=_followup_exchanges,
                                partial_text="".join(_all_followup_parts),
                                exit_reason="user-cancelled",
                            )
                        except Exception:
                            pass
                        break

                    # Redesign 4/9: persistér udfaldet af runden EFTER et tomt løfte —
                    # blev der kaldt et værktøj (resolved) eller ej (still_hollow)?
                    if _hollow_await_outcome:
                        _hollow_await_outcome = False
                        _run_trust.hollow_outcome(tool_calls=len(_a_tool_calls or []))
                        _hp_resolved = True   # ved vi det ikke, siger vi ingenting
                        try:
                            from core.services.hollow_promise_round import note_outcome as _hp_out
                            # Navnene med, ikke kun antallet: `resolved` siger
                            # «et værktøj blev kaldt», og uden navnene kan ingen
                            # senere måling afgøre om det var det rigtige (målt
                            # 12/12-2026: 83 % resolved mod 1,4 % faktisk
                            # opfølgning — forskellen var usynlig i payloaden).
                            _hp_navne: list[str] = []
                            for _tc in (_a_tool_calls or []):
                                _n = None
                                if isinstance(_tc, dict):
                                    _fn = _tc.get("function")
                                    if isinstance(_fn, dict):
                                        _n = _fn.get("name")
                                    _n = _n or _tc.get("name")
                                if _n:
                                    _hp_navne.append(str(_n))
                            _hp_resolved = _hp_out(
                                run_id=run.run_id, provider=str(_active_provider or ""),
                                model=str(_active_model or ""), round_index=_agentic_round + 1,
                                session_id=str(run.session_id or ""),
                                forced=bool(_hollow_forced_this_round),
                                tool_calls=len(_a_tool_calls or []),
                                tool_names=_hp_navne)
                        except Exception:
                            pass
                        # ── BEGGE TVUNGNE FORSØG SLOG FEJL (2026-09-07) ─────────
                        # Vagten opdagede løftet, tvang en runde med
                        # tool_choice=required — og modellen kaldte STADIG
                        # ingenting. Indtil nu blev `resolved=False` skrevet til
                        # eventbussen og ikke andet: Bjørn så et løfte, skrev
                        # «Kør», fik et nyt løfte, fire gange i træk. Systemet
                        # VIDSTE hvad der var galt hver eneste gang.
                        #
                        # FØRSTE UDGAVE VAR FORKERT: jeg skrev at modellen
                        # «ikke ser ud til at kunne bruge værktøjer» og nævnte
                        # den ved navn. Bjørn rettede mig, og tallene gav ham
                        # ret — vision-modellen løser 11 af 15, flash uden syn
                        # 13 af 16. Det er tilfældigt pr. forsøg, ikke en
                        # egenskab ved modellen. Beskeden peger derfor ikke
                        # fingre; den siger hvad der skete, og at der ikke blev
                        # udført noget.
                        # Først når budgettet er brugt. Siger vi det efter
                        # FØRSTE fejl, står der en usand sætning i svaret hvis
                        # andet forsøg lykkes — og det gør det i ~78 % af
                        # tilfældene.
                        if not _hp_resolved and _hollow_promise_nudges >= _HOLLOW_MAX_NUDGES:
                            _run_trust.mark("hollow_exhausted")
                            from core.services.hollow_promise_round import (
                                hollow_promise_note as _hp_note_fn,
                            )
                            _hp_note = _hp_note_fn(str(_active_model or ""))
                            _a_parts.append(_hp_note)
                            _all_followup_parts.append(_hp_note)
                            _vaerns_advarsler.append(_gn.tomt_loefte_advarsel())  # klasse 2
                            yield _sse("delta", {
                                "type": "delta", "run_id": run.run_id, "delta": _hp_note,
                            })
                            try:
                                from core.services.central_core import central as _c_hp
                                _c_hp().observe({
                                    "cluster": "loop",
                                    "nerve": "hollow_promise_unresolved_after_force",
                                    "run_id": str(run.run_id or ""),
                                    "model": str(_active_model or ""),
                                    "provider": str(_active_provider or ""),
                                })
                            except Exception:
                                pass

                    # ── Svargrænse-vagt (22/12-2026) ─────────────────────────
                    # Et værktøjskald EFTER en sat svargrænse afvises: markøren
                    # er slutningen på turen, ikke en deklaration løkken kan
                    # fortsætte forbi. Uden dette kørte kaldet og svaret igen —
                    # tre identiske svarblokke i hovedfolden (målt 22/12).
                    _runde_tekst = "".join(_a_parts)
                    if not _svar_erklæret and _a_parts:
                        _svar_erklæret = _erklarer_svar(_runde_tekst)
                    if _svar_huskede.repeats(_runde_tekst, _a_tool_calls):
                        logger.warning(
                            "answer-declared-tool-call run_id=%s round=%d afvist=%d "
                            "— runden gentager et allerede vist svar; kaldene udføres ikke",
                            run.run_id, _agentic_round + 1, len(_a_tool_calls),
                        )
                        _update_visible_execution_trace(run, {
                            "agentic_loop_terminated_reason": "answer-declared-tool-call",
                            "agentic_loop_rounds_completed": _agentic_round + 1,
                        })
                        _turn.reject_announcements(_a_tool_calls)
                        _a_tool_calls = []
                        _agentic_loop_exit_reason = "answer-declared-tool-call"
                        break
                    _slut_efter_kald = _svargraense.closes_the_turn(_runde_tekst, _a_tool_calls)
                    if _a_tool_calls and _svar_erklæret and not _slut_efter_kald:
                        _tur_hale.tilfoej_naeste(_svargraense.NO_REPEAT_NOTE)
                    _svar_huskede.note(_runde_tekst, _a_tool_calls)
                    if not _a_tool_calls:
                        if _svar_erklæret and not _svargraense.ends_on_promise(_runde_tekst):
                            # Svaret er erklæret og lover intet mere — turen
                            # slutter her. Ingen fortsættende gates (suggest-
                            # standing, hollow-promise, render-correction) må
                            # genåbne den og skrive svaret igen. Et erklæret
                            # tomt løfte går derimod videre til værnet.
                            break
                        # Tvungen synthese-pause: tools var fjernet, så manglende
                        # tool-kald betyder "Jarvis opsummerede" — IKKE "færdig". Løft
                        # pausen, nulstil spiral-tælleren og fortsæt med tools igen, så
                        # han kan grave videre hvis opgaven kræver det.
                        if _round_was_synth_pause and not _is_last_round:
                            _tool_pause_active = False
                            _consecutive_tool_only_rounds = 0
                            _consecutive_empty_text_rounds = 0
                            continue
                        # Inspect THIS reply before settlement. An earlier progress
                        # sentence is not an answer to a later tool result. Retain the
                        # original exchanges, never insert an empty assistant message.
                        _empty_note = _recovery.empty_reply_nudge(
                            text="".join(_a_parts),
                            after_tools=any(getattr(ex, "results", None) for ex in _followup_exchanges),
                            already_tried=_empty_reply_retried,
                            last_round=_is_last_round or _agentic_round + 1 >= _AGENTIC_MAX_ROUNDS,
                            pending=_a_pending_tool_intent or _a_truncated,
                            finish_reason=_a_finish_reason,
                        )
                        if _empty_note:
                            _empty_reply_retried = True
                            _tur_hale.tilfoej_naeste(_empty_note)
                            logger.info("empty-reply-retry run_id=%s round=%d",
                                        run.run_id, _agentic_round + 1)
                            continue
                        # ── HOLLOW-PROMISE-VAGT (4. jul, flag-gated, fail-open) ──
                        # Modellen lovede imminent handling ("jeg kører nu") men kaldte
                        # INTET værktøj i DENNE runde → giv ÉN nudge-runde ("gør det nu
                        # eller sig hvorfor"), cap 1. Ved tvivl/fejl → normal break.
                        #
                        # 30-08-2026: betingelsen var FØR "nul værktøjskald i HELE runnet",
                        # og det gjorde vagten strukturelt blind for den fejl Bjørn faktisk
                        # oplevede. Jarvis kalder 15 værktøjer, opsummerer, annoncerer næste
                        # skridt ("nu læser jeg `_git_staged_paths`") — og stopper. Summen
                        # var derfor aldrig 0, så vagten sagde nej før den nåede at kigge på
                        # teksten. Turen blev afsluttet som `completed` med et grammatisk
                        # helt svar, så hverken Centralen eller nogen detektor kunne fange
                        # den; Bjørn måtte selv puffe med "ok"/"hmm" hver gang.
                        # Vi står her INDE i `if not _a_tool_calls`, så den aktuelle runde
                        # har per definition nul kald — det er netop det signal vi vil have.
                        try:
                            from core.services.hollow_promise_guard import (
                                hollow_promise_guard_enabled, is_hollow_promise,
                                HOLLOW_PROMISE_NUDGE,
                            )
                            if (
                                not _is_last_round
                                and _hollow_promise_nudges < _HOLLOW_MAX_NUDGES
                                and hollow_promise_guard_enabled()
                                and is_hollow_promise(
                                    final_text="".join(_a_parts),
                                    total_tool_calls=sum(
                                        len(getattr(_ex, "tool_calls", []) or [])
                                        for _ex in _followup_exchanges),
                                    user_message=run.user_message,
                                    nudged_already=False,
                                    last_round_tool_calls=len(_a_tool_calls or []),
                                )
                            ):
                                _hollow_promise_nudges += 1
                                _run_trust.mark("hollow_pending")
                                _followup_exchanges.append(
                                    _vf.ToolExchange(
                                        text=_exchange_text(), tool_calls=[], results=[]))
                                # 7/10-2026: noten gaelder KUN naeste runde. Foer
                                # laa den i halen som «vedvarende» og blev sendt
                                # igen i hver runde til turen sluttede — maalt op
                                # til 40 gen-sendinger i én tur.
                                _tur_hale.tilfoej_naeste(HOLLOW_PROMISE_NUDGE)
                                # Redesign 4/9: næste runde tvinger et tool-kald og udfaldet
                                # persisteres (runtime.hollow_promise_detected/outcome).
                                # 10/12-2026: mærket flytter svargrænsen til runden EFTER
                                # værnet, så løftet ikke kan blive turens svar.
                                _turn.mark_forced_round()
                                _hollow_force_next = True
                                _hollow_await_outcome = True
                                try:
                                    from core.services.hollow_promise_round import (
                                        note_detected as _hp_det, supports_forced_tool_choice as _hp_sup,
                                    )
                                    _hp_det(run_id=run.run_id, provider=str(_active_provider or ""),
                                            model=str(_active_model or ""), round_index=_agentic_round + 1,
                                            session_id=str(run.session_id or ""),
                                            forced=_hp_sup(str(_active_provider or "")))
                                except Exception:
                                    pass
                                continue  # tving ÉN mere runde — nu med tool_choice=required
                            # ── TOMT LØFTE PÅ AFSLUTNINGSRUNDEN (2026-09-05) ────
                            # Vagten ovenfor er slået fra når `_is_last_round` —
                            # med god grund: der er ingen runde tilbage at puffe
                            # med. Men det er PRÆCIS den runde hvor løftet er mest
                            # sandsynligt: loopet har fjernet værktøjerne og bedt
                            # om et endeligt svar, og modellen står måske midt i
                            # arbejdet. Bjørns session 5/9 kl. 06:05 endte sådan:
                            # «Lad mig læse filen direkte med read_file i stedet.»
                            # — run afsluttet `completed`, intet spor nogen steder,
                            # og han måtte selv skrive «Du stoppede?».
                            # Vi kan ikke puffe, men vi kan lade være med at lyve
                            # om det: markér runnet, persistér udfaldet, og sig det
                            # ærligt i svaret.
                            if (
                                _is_last_round
                                and _hollow_promise_nudges == 0
                                and hollow_promise_guard_enabled()
                                and is_hollow_promise(
                                    final_text="".join(_a_parts),
                                    total_tool_calls=sum(
                                        len(getattr(_ex, "tool_calls", []) or [])
                                        for _ex in _followup_exchanges),
                                    user_message=run.user_message,
                                    nudged_already=False,
                                    last_round_tool_calls=0,
                                )
                            ):
                                _run_trust.mark("pending_tool_intent")
                                _agentic_loop_exit_reason = "pending-tool-intent"
                                _stop_note = _gn.loekken_tvang_en_afslutning()  # klasse 3
                                _a_parts.append(_stop_note)
                                _all_followup_parts.append(_stop_note)
                                yield _sse("delta", {
                                    "type": "delta", "run_id": run.run_id,
                                    "delta": _stop_note,
                                })
                                try:
                                    from core.services.hollow_promise_round import (
                                        note_detected as _hp_fin,
                                    )
                                    _hp_fin(run_id=run.run_id,
                                            provider=str(_active_provider or ""),
                                            model=str(_active_model or ""),
                                            round_index=_agentic_round + 1,
                                            session_id=str(run.session_id or ""),
                                            forced=False)
                                except Exception:
                                    pass
                                try:
                                    from core.services.central_core import central as _c_fin
                                    _c_fin().observe({
                                        "cluster": "loop",
                                        "nerve": "hollow_promise_on_forced_finalize",
                                        "run_id": str(run.run_id or ""),
                                        "round": _agentic_round + 1,
                                        "forced_by_no_progress": bool(_force_finalize_next),
                                    })
                                except Exception:
                                    pass
                        except Exception:
                            pass  # fail-open → normal break nedenfor
                        # ── GENTAGELSES-VAGT (5/11-2026, flag-gated, fail-open) ──
                        # Som hollow-promise: LÆS svaret, indlæg korrektionen.
                        try:
                            from core.services import repetition_guard as _rg
                            if (
                                not _is_last_round
                                and _repetition_nudges < 1
                                and _rg.should_nudge("".join(_a_parts), run.session_id)
                            ):
                                _repetition_nudges += 1
                                _followup_exchanges.append(_vf.ToolExchange(
                                    text=_exchange_text(), tool_calls=[], results=[]))
                                _tur_hale.tilfoej_naeste(_rg.REPETITION_NUDGE)
                                continue  # ÉN mere runde med korrektionen
                        except Exception:
                            pass  # fail-open → normal break
                        # ── SKILL-BESLUTNING (2/10-2026, flag-gated, fail-open) ──
                        # Fladen skriver «[SKILLS DER MATCHER DENNE OPGAVE]» i
                        # prompten, og Bjørn ser den i chatten. Men målt samme
                        # dag: i de agentiske runder (117 værktøjer) overlevede
                        # INTET skill-værktøj router+pin. Vejen til et skill var
                        # tre trin mod bash' ét, og sidste faktiske brug var 29/9.
                        # Et STÆRKT match må ikke ties ihjel: enten invokeres
                        # det, eller svaret nævner det ved navn. ÉN nudge pr. tur.
                        # Ligger efter hollow-promise-vagten med vilje: et brudt
                        # løfte er en tillids-sag og vejer tungere end metode.
                        if not _is_last_round and _skill_gate_nudges < 1:
                            try:
                                from core.services.skill_gate_guard import (
                                    is_unanswered_skill_match as _sg_unanswered,
                                    samle_kaldte_navne as _sg_navne,
                                    skill_gate_guard_enabled as _sg_enabled,
                                )
                                from core.services.skill_relevance_surface import (
                                    skill_flade_event as _sg_flade,
                                )
                                _sg_ev = _sg_flade(run.user_message) or {}
                                _sg_primaere = [
                                    str(m.get("name") or "")
                                    for m in (_sg_ev.get("matches") or [])
                                    if m.get("primary") and str(m.get("name") or "")
                                ]
                                # Navne-indsamlingen er udskilt til
                                # `skill_gate_guard.samle_kaldte_navne` 3/10-2026:
                                # den havde TO huller (transport-navnet, og den
                                # aktuelle rundes kald der mangler fordi
                                # `_a_tool_calls` er per-runde mens exchangen
                                # lægges EFTER gaten) — begge fundet i produktion
                                # frem for af en test, fordi koden sad inline i
                                # denne generator. Kanterne er nu pinnede i
                                # `tests/test_skill_gate_guard.py`.
                                _sg_kaldte = _sg_navne(
                                    _followup_exchanges, _a_tool_calls)
                                if _sg_enabled() and _sg_unanswered(
                                    primary_matches=_sg_primaere,
                                    called_tool_names=_sg_kaldte,
                                    final_text="".join(_a_parts),
                                    nudged_already=bool(_skill_gate_nudges),
                                    # 26/10-2026: maal KUN paa om et
                                    # skill-vaerktoej blev kaldt. Prompten
                                    # forbyder at omtale et fravalgt match i
                                    # svaret, saa et krav om navnet i teksten
                                    # gjorde hver maaling til falsk alarm.
                                    kraev_navn=False,
                                ):
                                    _skill_gate_nudges += 1
                                    logger.info(
                                        "skill-gate run_id=%s — staerkt match uden "
                                        "svar: %s", run.run_id, ", ".join(_sg_primaere[:3]))
                                    try:
                                        from core.eventbus.bus import event_bus as _sg_bus
                                        _sg_bus.publish("skill_gate.nudge", {
                                            "run_id": str(run.run_id or ""),
                                            "session_id": str(run.session_id or ""),
                                            "skills": _sg_primaere[:3],
                                        })
                                    except Exception as _sg_exc:
                                        # Telemetri må ikke vælte turen — men den
                                        # må heller ikke forsvinde i tavshed. Målt
                                        # 3/10-2026: `skill_gate` stod ikke i
                                        # ALLOWED_EVENT_FAMILIES, så HVERT publish
                                        # kastede her og blev slugt. Gaten fyrede,
                                        # sporet fandtes ikke.
                                        logger.warning(
                                            "skill-gate-telemetri fejlede "
                                            "(turen fortsaetter): %s", _sg_exc)
                                    # 26/10-2026: her stod `continue` — gaten
                                    # startede en NY runde efter en tekstblok
                                    # der allerede var et svar. Det er målt som
                                    # Bjørns klage: «skill gaten rammer altid
                                    # efter din slut besked, så jeg får din
                                    # sidste syntese i stedet for slutbeskeden
                                    # og skal folde hoved ud». Forpligtelsen
                                    # står nu i PROMPTEN ved tur-start
                                    # (`skill_relevance_surface`), hvor den
                                    # hører: en regel før handling slår en
                                    # irettesættelse efter. Vagten registrerer
                                    # stadig — så vi kan måle om prompten bliver
                                    # fulgt — men den skriver ikke mere i turen.
                            except Exception:
                                pass  # fail-open → normal break nedenfor
                        # ── Baggrunds-shells: slut ikke mens noget koerer ──
                        # `operator_run_in_background` er ubrugelig uden det her:
                        # man starter en kommando, turen slutter, og resultatet
                        # ses aldrig. KUN aegte aendring genoptager (nyt output
                        # eller netop afsluttet) — ellers ville en tur med en
                        # koerende shell aldrig kunne slutte.
                        try:
                            from core.services.background_resume import poll_async
                            _bg_note = await poll_async(
                                str(run.session_id or ""), str(force_user_id or ""))
                            if _bg_note and not _bg_resumed_this_turn:
                                _bg_resumed_this_turn = True
                                _tur_hale.tilfoej_naeste(_bg_note)
                                _followup_exchanges.append(
                                    _vf.ToolExchange(text=_exchange_text(),
                                                     tool_calls=[], results=[]))
                                logger.warning(
                                    "background-resume run_id=%s — nyt fra "
                                    "baggrunds-shell, turen fortsaetter", run.run_id)
                                continue
                        except Exception as _bg_exc:
                            logger.debug("background-resume fejlede: %s", _bg_exc)

                        # ── Stop-hook ────────────────────────────────────
                        # I jarvis-code betyder «block» paa Stop: bliv ved. Det
                        # er den eneste dom der giver mening her — turen er ved
                        # at slutte, saa der er intet at forhindre, kun noget at
                        # fortsaette. Hookens besked bliver til opgaven.
                        #
                        # Loft paa ÉN gang pr. tur, samme grund som baggrunds-
                        # genoptagelsen: en hook der altid siger «bliv ved» maa
                        # ikke kunne holde turen i live for evigt.
                        try:
                            from core.services import lifecycle_hooks as _lh_stop
                            if ("Stop" in _lh_stop.WIRED_EVENTS
                                    and not _stop_hook_resumed
                                    and _lh_stop.hooks_for("Stop")):
                                _sd = await _lh_stop.fire_async(
                                    "Stop",
                                    {"session_id": str(run.session_id or ""),
                                     "rounds": _agentic_round + 1,
                                     "text": _exchange_text()[:2000]},
                                    user_id=str(force_user_id or ""))
                                if _sd.get("action") == "block":
                                    _stop_hook_resumed = True
                                    _tur_hale.tilfoej_naeste("[HOOK] " + str(
                                        _sd.get("message") or "Du er ikke faerdig endnu."))
                                    _followup_exchanges.append(
                                        _vf.ToolExchange(text=_exchange_text(),
                                                         tool_calls=[], results=[]))
                                    logger.info(
                                        "stop-hook run_id=%s — turen fortsaetter",
                                        run.run_id)
                                    continue
                        except Exception as _stop_exc:
                            logger.warning("Stop-hook fejlede: %r", _stop_exc)

                        # ── Stillingtagen til næste skridt (Bjørn 7/10-2026) ──
                        # Instruktionen fandtes allerede i `output_discipline`,
                        # men som én linje blandt tyve langt oppe i prompten —
                        # og den druknede (mål: forslag oprettet pr. dag faldt
                        # fra 20-85 til under 10 efter 28/9, hvor Jarvis blev
                        # eneste kilde). Vagten flytter den SAMME regel ned til
                        # beslutningsøjeblikket.
                        #
                        # Formen er Bjørns: «tag stilling», ikke «kald
                        # værktøjet». Et nej er et gyldigt svar.
                        #
                        # USYNLIG for Bjørn: noten går i halen, aldrig i
                        # _a_parts. HØJST én gang pr. tur — en gate der altid
                        # siger «bliv ved» må ikke kunne holde turen i live.
                        # Ligger efter stop-hook med vilje: en hook der siger
                        # «bliv ved» er en ordre, ikke en stillingtagen.
                        if not _suggest_standing_nudges:
                            try:
                                from core.services.skill_gate_guard import (
                                    samle_kaldte_navne as _ss_navne,
                                )
                                from core.services.suggest_standing_guard import (
                                    build_nudge as _ss_nudge,
                                    mangler_stilling as _ss_mangler,
                                    suggest_standing_guard_enabled as _ss_enabled,
                                )
                                # Navnene samles med skill-gatens funktion — ÉN
                                # definition af «hvilke værktøjer blev kaldt»,
                                # udpakket gennem kaldt_vaerktoej.pak_ud. Læser
                                # man kun _a_tool_calls, mangler man altid den
                                # aktuelle runde; her er den per definition tom.
                                _ss_kaldte = _ss_navne(_followup_exchanges, _a_tool_calls)
                                if _ss_enabled() and _ss_mangler(
                                    called_tool_names=_ss_kaldte,
                                    nudged_already=bool(_suggest_standing_nudges),
                                    final_text="".join(_a_parts),
                                    is_last_round=bool(_is_last_round),
                                    er_autonom=bool(getattr(run, "autonomous", False)),
                                ):
                                    _suggest_standing_nudges += 1
                                    _tur_hale.tilfoej_naeste(_ss_nudge())
                                    _followup_exchanges.append(
                                        _vf.ToolExchange(text=_exchange_text(),
                                                         tool_calls=[], results=[]))
                                    logger.info(
                                        "suggest-standing run_id=%s — turen fortsaetter "
                                        "for stillingtagen til naeste skridt",
                                        run.run_id)
                                    continue
                            except Exception:
                                pass  # fail-open → normal break nedenfor

                        # ── Render-feedback: én begrænset korrektionsrunde ──────
                        # Læseren er ikke-destruktiv: terminal-leveringen skal
                        # fortsat kunne læse det samme udfald bagefter. One-shot
                        # gælder KORREKTIONSFORSØGET, ikke læsningen. Noten er
                        # runtime-data i halen (system-ramme), ikke en ny
                        # brugerbesked og ikke en instruktion fra klienten.
                        try:
                            from core.services.flade_active_recovery import (
                                begin_render_correction as _begin_render_correction,
                                settle_render_correction_outcome as _note_render_outcome,
                            )
                            logging.getLogger(__name__).info(
                                'render-ack: checkpoint-entry run=%s ts=%.3f',
                                run.run_id, time.time())
                            _rf_note = _begin_render_correction(run, _turn)
                            logging.getLogger(__name__).info(
                                'render-ack: checkpoint run=%s resultat=%s ts=%.3f',
                                run.run_id, 'korrektion' if _rf_note else 'intet', time.time())
                            if _rf_note:
                                _tur_hale.tilfoej_naeste(_rf_note)
                                _followup_exchanges.append(
                                    _vf.ToolExchange(text=_exchange_text(),
                                                     tool_calls=[], results=[]))
                                logger.warning(
                                    "render-correction run_id=%s — verificeret "
                                    "renderfejl; én korrektionsrunde", run.run_id)
                                continue
                            await _note_render_outcome(
                                run,
                                _turn,
                                round_text="".join(_a_parts),
                                released=set(_turn.render_surface_ids),
                            )
                        except Exception:
                            logger.warning("render-feedback fejlede", exc_info=True)

                        # ── Premature-stop (23/12-2026) ──────────────────────────
                        # Modellen sluttede med prosa uden værktøjskald og
                        # finish_reason=stop midt i arbejdet. Exit-grunden blev
                        # «completed» — samme ord som en færdig tur. Vagten gør
                        # grunden ærlig og skriver en incident til Centralen.
                        try:
                            from core.services.premature_stop_guard import (
                                er_premature_stop, premature_stop_guard_enabled,
                                record_premature_stop,
                            )
                            _ps_tekst = "".join(_a_parts)
                            _ps_kald = sum(
                                len(getattr(_ex, "tool_calls", []) or [])
                                for _ex in _followup_exchanges)
                            if premature_stop_guard_enabled() and er_premature_stop(
                                finish_reason=_a_finish_reason,
                                final_text=_ps_tekst,
                                tool_calls_in_turn=_ps_kald,
                                is_last_round=bool(_is_last_round),
                            ):
                                from core.services.premature_stop_guard import naeste_skub as _ps_skub
                                _ps_note = _ps_skub(str(run.run_id or ""), _ps_tekst)
                                if _ps_note:  # modellen lovede en handling og stoppede: en runde mere (højst 2 pr. run)
                                    record_premature_stop(
                                        run_id=str(run.run_id or ""), session_id=str(run.session_id or ""),
                                        provider=str(_active_provider or ""), model=str(_active_model or ""),
                                        text=_ps_tekst, tool_calls_in_turn=_ps_kald, round_index=_agentic_round + 1)
                                    _tur_hale.tilfoej_naeste(_ps_note)
                                    _followup_exchanges.append(
                                        _vf.ToolExchange(text=_exchange_text(), tool_calls=[], results=[]))
                                    continue
                                _agentic_loop_exit_reason = "premature-stop"
                                record_premature_stop(
                                    run_id=str(run.run_id or ""),
                                    session_id=str(run.session_id or ""),
                                    provider=str(_active_provider or ""),
                                    model=str(_active_model or ""),
                                    text=_ps_tekst,
                                    tool_calls_in_turn=_ps_kald,
                                    round_index=_agentic_round + 1,
                                )
                                logger.info(
                                    "premature-stop run_id=%s round=%d tegn=%d",
                                    run.run_id, _agentic_round + 1, len(_ps_tekst),
                                )
                        except Exception:
                            logger.warning("premature-stop-vagt fejlede", exc_info=True)

                        # No more tool calls — this round produced the final response.
                        break

                    # Track text-empty rounds. Some models (notably big-pickle
                    # via OpenCode) keep emitting tool calls without ever
                    # producing user-visible text, ballooning the prompt
                    # past 200k chars over 30+ rounds. Force-stop after
                    # _MAX_EMPTY_TEXT_ROUNDS in a row so the user gets at
                    # least the last partial text instead of a stalled stream.
                    _round_text_total = sum(len(p) for p in _a_parts)
                    if _round_text_total == 0:
                        _consecutive_empty_text_rounds += 1
                        if _consecutive_empty_text_rounds >= _MAX_EMPTY_TEXT_ROUNDS:
                            _agentic_loop_exit_reason = "early-exit-empty-text"
                            _update_visible_execution_trace(
                                run,
                                {
                                    "agentic_loop_terminated_reason": (
                                        f"early-exit-{_MAX_EMPTY_TEXT_ROUNDS}-empty-text-rounds"
                                    ),
                                    "agentic_loop_rounds_completed": _agentic_round + 1,
                                },
                            )
                            # Klasse 1 — holder runnet i gang; naar modellen med vilje.
                            _empty_guard_msg = _gn.ingen_tekst_i_runder(_MAX_EMPTY_TEXT_ROUNDS)
                            _vaerns_advarsler.append(_gn.systemmaerket(
                                "Et vaern afsluttede runden efter runder uden tekst. "
                                "Det var runtimens beslutning, ikke brugerens."))
                            yield _sse("delta", {
                                "type": "delta",
                                "run_id": run.run_id,
                                "delta": _empty_guard_msg,
                            })
                            _a_parts.append(_empty_guard_msg)
                            break
                    else:
                        _consecutive_empty_text_rounds = 0

                    # ── Tool-only loop guard: count rounds with tool calls
                    # but minimal visible text. This catches the "digging
                    # without delivering" pattern where each round has a
                    # few chars (resetting empty-text) but no real answer. ──
                    # ── Runde-etiket (14/9-2026) ────────────────────────
                    # «Rettede fejl i login» — hvad runden UDRETTEDE. Skrives
                    # af en lille LOKAL model i en daemon-traad; runden venter
                    # ALDRIG. Klienternes mekaniske linje («Koerte en kommando
                    # og redigerede 2 filer +12 −4») siger hvad der SKETE, og
                    # staar efter etiketten.
                    #
                    # Claude Code baerer sin som et loefte der indfries naeste
                    # tur. Vi kan levere i SAMME runde, fordi streamen allerede
                    # baerer top-level runde-events — betingelsen er kun at
                    # kaldet ikke blokerer, og det goer det ikke.
                    if _a_tool_calls:
                        _publish_runde_etiket(
                            run_id=run.run_id, round_num=_agentic_round + 1,
                            vaerktoejer=list(_a_tool_calls),
                            hensigt=str(run.user_message or ""),
                            # Tænke-resumé kun i visningen «thinking» (session_view).
                            tanke=_a_round_reasoning if _vil_have_tanke_resume(run.session_id) else "",
                        )

                    if _a_tool_calls and _round_text_total < _TOOL_ONLY_TEXT_THRESHOLD:
                        _consecutive_tool_only_rounds += 1
                        # Eskalerende synthese-pause: efter N tavse tool-runder, tving
                        # ÉN runde uden tools → Jarvis MÅ opsummere det han har fundet.
                        # Fyrer kun én gang pr. spiral (genarmeres når han skriver tekst
                        # → _consecutive_tool_only_rounds nulstilles på linje ~2191).
                        if (
                            _consecutive_tool_only_rounds >= _SYNTH_PAUSE_AFTER
                            and not _tool_pause_active
                            and _agentic_round - _synth_pause_fired_at > 1
                        ):
                            _tool_pause_active = True
                            _synth_pause_fired_at = _agentic_round
                            logger.info(
                                "synth-pause run_id=%s efter %d tavse tool-runder — "
                                "fjerner tools i næste runde for at tvinge opsummering",
                                run.run_id, _consecutive_tool_only_rounds,
                            )

                    # ── Decision-signals evaluation (2026-05-07) ──
                    # Replaces the hardcoded loop-nudge with registry-based
                    # decision triggers. Each fired decision becomes a chat
                    # delta visible in the conversation; Jarvis sees it via
                    # _a_parts in the next round's context. Killswitch:
                    # RuntimeSettings.decision_signals_enabled.
                    try:
                        # Lazy import to ensure registry is populated
                        import core.services.decision_triggers  # noqa: F401
                        from core.services.decision_signals import (
                            build_trigger_context, evaluate_decision_triggers,
                        )
                        # Aggregate recent tool calls across all rounds
                        _ds_recent_calls: list[dict] = []
                        for _ex in _followup_exchanges:
                            _ds_recent_calls.extend(list(_ex.tool_calls or []))
                        _ds_recent_calls = _ds_recent_calls[-5:]
                        # Recent assistant text from current round
                        _ds_recent_text = "".join(_a_parts)[-2000:]
                        _ds_ctx = build_trigger_context(
                            user_message=run.user_message,
                            session_id=run.session_id,
                            run_id=run.run_id,
                            consecutive_tool_only_rounds=_consecutive_tool_only_rounds,
                            recent_tool_calls=_ds_recent_calls,
                            recent_assistant_text=_ds_recent_text,
                            agentic_round_seq=_agentic_round + 1,
                        )
                        _ds_fired = evaluate_decision_triggers(_ds_ctx)
                        # Commit-cluster instrument: decision_signals → central observe
                        try:
                            from core.services.central_core import central as _central_ds
                            _central_ds().observe({
                                "cluster": "commit", "nerve": "decision_signals",
                                "run_id": run.run_id, "fired": len(_ds_fired or []),
                            })
                        except Exception:
                            pass
                        # EFEMER (2026-07-04 runaway-fix): reset pr. runde, så kun DENNE
                        # rundes fyringer injiceres i rundens exchange-tekst. Går ALDRIG
                        # i _a_parts (persist + resolution-tjek læser den ren) → dræber
                        # den self-poisoning løkke der bloatede svaret til 20k tegn.
                        _ds_active.clear()
                        for _ds_f in _ds_fired:
                            _ds_msg = _dss.compose_signal_note(
                                _ds_f.decision_id, _ds_f.trigger_name, _ds_f.context_summary,
                            )
                            # dedup pr. decision-id + cap → aldrig akkumulering.
                            _dss.stage_signal(_ds_active, _ds_f.decision_id, _ds_msg)
                            # Ikke-content SSE-event: aldrig i den synlige besked-buffer;
                            # ukendt event ignoreres harmløst af klienten (kan blive chip).
                            yield _sse("decision_signal", {
                                "type": "decision_signal",
                                "run_id": run.run_id,
                                "decision_id": _ds_f.decision_id,
                                "trigger": _ds_f.trigger_name,
                                "summary": _ds_f.context_summary,
                            })
                            logger.info(
                                "decision_signal_emitted run_id=%s decision=%s trigger=%s",
                                run.run_id, _ds_f.decision_id, _ds_f.trigger_name,
                            )
                            # 2026-05-07: loop_nudge is now SOFT — just a
                            # reminder via decision_signal-prompt. Tool-pause
                            # was originally coupled to it, but this removed
                            # Jarvis' agency on legitimate deep investigations
                            # (4-module-port, debug-sessions often need 10+
                            # tool-calls). Hard brake at _MAX_TOOL_ONLY_ROUNDS
                            # is still the safety-net if he spins out.
                            # if _ds_f.trigger_name == "loop_nudge_5_rounds":
                            #     _tool_pause_active = True
                    except Exception as _ds_exc:
                        logger.warning(
                            "decision_signal evaluation failed run_id=%s: %s",
                            run.run_id, _ds_exc,
                        )

                    if _a_tool_calls and _round_text_total < _TOOL_ONLY_TEXT_THRESHOLD:
                        if _consecutive_tool_only_rounds >= _MAX_TOOL_ONLY_ROUNDS:
                            _agentic_loop_exit_reason = "early-exit-tool-only"
                            logger.info(
                                "tool-only-loop-guard run_id=%s rounds=%d threshold=%d — forcing text response",
                                run.run_id, _consecutive_tool_only_rounds, _MAX_TOOL_ONLY_ROUNDS,
                            )
                            _update_visible_execution_trace(
                                run,
                                {
                                    "agentic_loop_terminated_reason": (
                                        f"early-exit-{_MAX_TOOL_ONLY_ROUNDS}-tool-only-rounds"
                                    ),
                                    "agentic_loop_rounds_completed": _agentic_round + 1,
                                },
                            )
                            # Yield a visible text message so the user always sees
                            # something in chat instead of "[Tool calls only]".
                            _guard_msg = _gn.tool_call_loekke(_consecutive_tool_only_rounds)  # klasse 3
                            yield _sse("delta", {
                                "type": "delta",
                                "run_id": run.run_id,
                                "delta": _guard_msg,
                            })
                            _a_parts.append(_guard_msg)
                            break
                    else:
                        _consecutive_tool_only_rounds = 0
                        _tool_pause_active = False  # model produced text, lift the pause

                    # ── Execute tools for this agentic round ───────────────────────
                    _a_exec_start = time.monotonic()
                    logger.info(
                        "agentic-tools-execute-start run_id=%s round=%d tool_count=%d names=%s",
                        run.run_id, _agentic_round + 1, len(_a_tool_calls),
                        [str((tc.get("function") or {}).get("name") or tc.get("name") or "?")
                         for tc in _a_tool_calls][:6],
                    )
                    # ── Reasoning interceptor: observe this round's reasoning between the model's
                    #    thought and its tool execution — the pre-action moment. Bounded (800ms) +
                    #    fail-open → can never block or break the loop. Only runs on rounds that call
                    #    tools. DEFAULT SHADOW: the correction is only surfaced when the owner has
                    #    EXPLICITLY flipped the per-grade gate_enforce flag (default OFF), so until
                    #    then the result changes nothing. Active correction injects ONLY into the
                    #    ephemeral _ds_active (→ next round's exchange-text via _exchange_text()),
                    #    never _a_parts and never the cached prefix. Active RED additionally holds the
                    #    pending tool-calls (empties the list → executor runs zero tools) so the model
                    #    re-reasons with the correction — never cancels/finalizes the run. Runs BEFORE
                    #    run_tool_batch so a physical hold empties the batch the pump announces+runs.
                    try:
                        from core.services.reasoning_interceptor import (
                            intercept_round_async, should_hold_tool_call,
                        )
                        _ri_reasoning = "".join(_all_followup_reasoning_parts)[-4000:]
                        if _ri_reasoning.strip():
                            _ri_out = await intercept_round_async(
                                run_id=run.run_id, round_num=_agentic_round + 1,
                                reasoning_text=_ri_reasoning,
                                tool_calls_this_run=(_a_tool_calls if isinstance(_a_tool_calls, list) else []),
                                ctx={"session_id": getattr(run, "session_id", "") or "",
                                     "reasoning_tier": getattr(run, "thinking_mode", "fast") or "fast"},
                                budget_ms=800,
                            )
                            if _ri_out is not None and not _ri_out.shadow and _ri_out.correction:
                                _ri_trig = _ri_out.triggers[0] if _ri_out.triggers else "reasoning"
                                _dss.stage_signal(
                                    _ds_active, f"interceptor:{_agentic_round + 1}",
                                    _dss.compose_signal_note("interceptor", _ri_trig, _ri_out.correction))
                                if should_hold_tool_call(_ri_out):
                                    _a_tool_calls = []  # physical hold: executor runs zero tools
                    except Exception:
                        pass

                    _run_stage = f"agentic_tool_exec_r{_agentic_round + 1}"
                    # ── Announce → execute → heartbeat pump (extracted to visible_tool_exec,
                    #    Boy-Scout 2026-07-19). Announces each tool as a working_step,
                    #    re-asserts the load-bearing ContextVars (session_id/scope/override)
                    #    VERBATIM before copy_context, runs the batch in a worker thread with a
                    #    15s keepalive heartbeat, and — when run.local_tool_exec — registers
                    #    each call with the broker + emits a first-class tool_call so the
                    #    jarvis-code client runs it locally. exec_start pinned to _a_exec_start
                    #    so the end-logger duration_ms below matches the pre-extraction block.
                    _a_batch_out: dict = {}
                    async for _frame in run_tool_batch(
                        _a_tool_calls,
                        run=run, loop=loop, tool_scope=tool_scope,
                        step_counter=_step_counter,
                        heartbeat_interval_s=15.0,
                        heartbeat_phase="agentic_tools",
                        heartbeat_extra={"round": _agentic_round + 1},
                        out=_a_batch_out,
                        exec_start=_a_exec_start,
                        er_afbrudt=controller.is_cancelled,
                        round_key=getattr(_turn, "round_key", None),
                    ):
                        yield _frame
                    if _a_batch_out.get("afbrudt"):
                        # Stop-knappen blev trykket MENS vaerktoejerne koerte.
                        # Uden denne gren loeb runden faerdig foerst, og de
                        # naeste tjek ligger runder laengere fremme.
                        _agentic_loop_exit_reason = "user-cancelled"
                        # Se noten ved de andre afbrydelses-kontroller: «cancelled»,
                        # ikke «interrupted». Det her er formentlig den hyppigste af
                        # de tre — stop rammer oftest mens vaerktoejer koerer.
                        _outcome_state.mark(_CANCELLED_STATUS, finalized=False)
                        _outcome_state.set_error("user-cancelled-during-tool-exec")
                        break
                    _a_results = _a_batch_out["results"]
                    _step_counter = _a_batch_out["step_counter"]
                    logger.info(
                        "agentic-tools-execute-end run_id=%s round=%d duration_ms=%d results=%d",
                        run.run_id, _agentic_round + 1,
                        int((time.monotonic() - _a_exec_start) * 1000),
                        len(_a_results),
                    )
                    # ── no_reply: det terminale stilheds-udfald (10/12-2026) ──────
                    # Værktøjet validerer selv (fail-closed, spring_er_garanteret),
                    # så her ses KUN på et gyldigt svar. Struktur-reglerne bor i
                    # `_no_reply_terminal`, som `execute_agentic` deler: stilhed
                    # kræver tom tekst OG et kald der står alene i sin batch.
                    _nr_hit = _no_reply_terminal(
                        _a_results, _a_parts, batch_size=len(_a_tool_calls or []),
                    )
                    if _nr_hit is not None:
                        _agentic_loop_exit_reason = "no-reply"
                        # Desk skal fjerne turens HOVED, ikke kun svaret: en
                        # stilhed der efterlader «Tænkte i 3 s» er stadig en
                        # tur på skærmen. Signalet går på den kanal der
                        # allerede findes (`system_event`), så klienten kan
                        # skelne denne afslutning fra et almindeligt svar.
                        yield _sse("system_event", {
                            "type": "system_event",
                            "kind": "no_reply",
                            "payload": {
                                "run_id": run.run_id,
                                "reason": str(_nr_hit.get("reason") or ""),
                                "reaction": str(_nr_hit.get("reaction") or ""),
                            },
                        })
                        _update_visible_execution_trace(
                            run,
                            {
                                "agentic_loop_terminated_reason": "no-reply",
                                "agentic_loop_rounds_completed": _agentic_round + 1,
                                "no_reply_reason": str(_nr_hit.get("reason") or ""),
                                "no_reply_reaction": str(_nr_hit.get("reaction") or ""),
                            },
                        )
                        logger.info(
                            "no-reply run_id=%s round=%d reason=%s reaction=%s",
                            run.run_id, _agentic_round + 1,
                            str(_nr_hit.get("reason") or ""),
                            str(_nr_hit.get("reaction") or ""),
                        )
                        break
                    # ── LAG 3: result-aware no-progress-detektor (Bjørn 4. jul) ──────
                    # Byg rundens signatur = {(tool, args, result)} og sammenlign med
                    # forrige runde. Identisk → INTET nyt lært (modellen spinner på samme
                    # forespørgsel). Også: ALLE resultater duplicate_suppressed = ren
                    # gentagelse. To sådanne runder i træk → tving finalize næste runde
                    # (forskning: same tool+args+output ×N = stall; result-aware for ikke
                    # at dræbe legitim polling der får SKIFTENDE svar). Nerve gør det synligt.
                    try:
                        import hashlib as _hp
                        _sig_items = set()
                        _all_dup = bool(_a_results)
                        for _rr in (_a_results or []):
                            _rn = str(_rr.get("tool_name") or "")
                            _ra = json.dumps(_rr.get("arguments") or {}, sort_keys=True, ensure_ascii=False)
                            _rt = str(_rr.get("result_text") or "")[:600]
                            if str(_rr.get("status") or "") != "duplicate_suppressed":
                                _all_dup = False
                            _sig_items.add((_rn, _hp.sha1(_ra.encode()).hexdigest(),
                                            _hp.sha1(_rt.encode()).hexdigest()))
                        _round_sig = frozenset(_sig_items)
                        _no_new = bool(_round_sig) and (
                            _all_dup or _round_sig == _prev_round_sig)
                        # 2026-09-05: en runde der ÆNDREDE noget har per definition
                        # gjort fremskridt, uanset hvordan signaturen ser ud. Uden
                        # dette blev en skrivning efterfulgt af to afviste
                        # verifikationer læst som "modellen spinner" — og turen
                        # blev tvunget til at afslutte midt i arbejdet (Bjørns
                        # session 5/9 kl. 06:05).
                        try:
                            from core.services.tool_world_change import round_changed_the_world
                            if round_changed_the_world(_a_results):
                                _no_new = False
                        except Exception:
                            pass
                        if _no_new:
                            _no_progress_rounds += 1
                        else:
                            _no_progress_rounds = 0
                        _prev_round_sig = _round_sig
                        if _no_progress_rounds >= _MAX_NO_PROGRESS and not _force_finalize_next:
                            _force_finalize_next = True
                            _run_trust.mark("no_progress")
                            try:
                                from core.services.central_core import central as _central_np
                                _central_np().observe({
                                    "cluster": "loop", "nerve": "no_progress_finalize",
                                    "run_id": str(run.run_id or ""), "provider": str(run.provider or ""),
                                    "model": str(run.model or ""), "round": _agentic_round + 1,
                                    "no_progress_rounds": _no_progress_rounds,
                                    "all_duplicate": _all_dup,
                                })
                            except Exception:
                                pass
                            # DURABLE MIRROR (oneiric grounding): observe() ovenfor er
                            # restart-flygtig (in-memory trace). Spejl NUMERATOREN til den
                            # durable per-nerve tidsserie så central_oneiric_sampler kan
                            # ground'e/falsificere oneiriske hypoteser før TTL. Additiv,
                            # self-safe, ændrer ALDRIG loop-adfærd.
                            try:
                                from datetime import UTC as _UTC, datetime as _dt
                                from core.services import central_timeseries as _cts
                                _cts.record("loop", "no_progress_finalize", 1.0,
                                            meta={"day": _dt.now(_UTC).date().isoformat()})
                            except Exception:
                                pass
                    except Exception:
                        pass
                    # Discord-progress-linjerne («🔧 Runde N: … — fortsætter»)
                    # blev fjernet 26/9-2026. Bjørn: de «gavner ikk andet end
                    # rod» — ét svar gav otte linjer ovenover selve teksten.
                    # Live-signalet bæres nu af typing-indikatoren, tændt ved
                    # run-start (se start_discord_typing).
                    # If any tool call this round was load_more_tools, capture
                    # its added names so the next round's tool_definitions
                    # includes them.
                    for _lm_sr in _a_results:
                        try:
                            if str(_lm_sr.get("tool_name") or "") != "load_more_tools":
                                continue
                            _lm_added = (_lm_sr.get("result") or {}).get("added") or []
                            for _lm_n in _lm_added:
                                if _lm_n and _lm_n not in _round_extra_tools:
                                    _round_extra_tools.append(str(_lm_n))
                        except Exception:
                            pass
                    # App-self-control (rod-fix 2026-06-30): emit app_action_request OGSÅ
                    # for tools kaldt i en AGENTISK runde (ikke kun first-pass-stien ~1734).
                    # Før manglede den her → request_app_action kaldt EFTER ræsonnering/andre
                    # tool-kald (en senere runde) returnerede ok, men desk fik aldrig kortet.
                    for _app_sr in _a_results:
                        try:
                            from core.tools.app_control_tool import build_app_action_event
                            _app_ev = build_app_action_event(
                                _app_sr.get("result"),
                                user_message=run.user_message,
                                session_id=run.session_id or "",
                            )
                            if _app_ev:
                                yield _sse("app_action_request", _app_ev)
                        except Exception:
                            pass
                    _a_resolved: dict[int, str] = {}

                    for _a_idx, _a_sr in enumerate(_a_results):
                        if _a_sr["status"] == "approval_needed":
                            if run.autonomous:
                                _a_resolved[_a_idx] = (
                                    f"[{_a_sr['tool_name']}]: skipped (autonomous)"
                                )
                                surface_tool_result(_a_sr, "denied")
                                yield _sse("capability", {
                                    "type": "tool_denied", "tool": _a_sr["tool_name"]
                                })
                                continue
                            if run.trust_all:
                                # Trust gradient (E8): destructive calls always
                                # require approval, even in trust mode.
                                _a_classification = str(_a_sr["result"].get("classification", "") or "")
                                if _a_classification == "destructive":
                                    pass  # fall through to approval-card path
                                else:
                                    _a_resolved[_a_idx] = str(_a_sr["result"].get("result_text") or "")
                                    surface_tool_result(_a_sr, "approved")
                                    yield _sse("capability", {"type": "tool_approved", "tool": _a_sr["tool_name"], "auto": True})
                                    continue
                            _a_apid = f"approval-{uuid4().hex[:12]}"
                            _a_created_at = datetime.now(UTC).isoformat()
                            # Samme laas som paa det foerste oprettelses-sted.
                            saet_godkendelse(_a_apid, _ar.build_request(
                                tool_name=_a_sr["tool_name"],
                                arguments=_a_sr["arguments"],
                                result=_a_sr["result"],
                                run=run, created_at=_a_created_at))
                            # Tag the sr so the second-pass agentic loop's
                            # persistence can later check chat_persisted flag.
                            _a_sr["approval_id"] = _a_apid
                            # Skygge — SAMME kobling som paa det foerste
                            # oprettelses-sted. Der er TO veje til et
                            # godkendelses-kort, og at daekke kun den ene ville
                            # give en maaling der ser hel ud og er halv.
                            try:
                                from core.services.approval_bridge_shadow import note_requested
                                note_requested(_a_apid, tool_name=_a_sr["tool_name"],
                                               arguments=_a_sr["arguments"],
                                               run_id=run.run_id or "",
                                               session_id=run.session_id or "")
                            except Exception:
                                pass
                            _set_visible_approval_state(_a_apid, {
                                "approval_id": _a_apid,
                                "status": "pending",
                                **_ar.build_request(
                                    tool_name=_a_sr["tool_name"],
                                    arguments=_a_sr["arguments"],
                                    result=_a_sr["result"],
                                    run=run, created_at=_a_created_at),
                            })
                            _publicer_approval_requested(
                                approval_id=_a_apid, tool=_a_sr["tool_name"],
                                run_id=run.run_id, session_id=run.session_id,
                                result=_a_sr["result"],
                            )
                            _a_live_registered = False
                            try:
                                from core.runtime.settings import load_settings as _load_settings
                                if _load_settings().live_tool_output_enabled:
                                    from core.services.tool_execution_trace import BoundedOutputBuffer
                                    from core.services.visible_runs_sections.approval_wait import register_live_approval
                                    register_live_approval(
                                        _a_apid,
                                        call_id=str(_a_sr.get("call_id") or ""),
                                        run_id=str(run.run_id or ""),
                                        output_buffer=BoundedOutputBuffer(),
                                    )
                                    _a_live_registered = True
                            except Exception as _a_live_exc:
                                logger.debug("agentic approval live-output registration failed: %s", _a_live_exc)
                            yield _sse("approval_request", {
                                "type": "approval_request",
                                "approval_id": _a_apid,
                                "session_id": str(run.session_id or ""),
                                "tool": _a_sr["tool_name"],
                                "message": _a_sr["result"].get("message", ""),
                                "detail": (
                                    _a_sr["result"].get("path")
                                    or _a_sr["result"].get("command", "")
                                ),
                            })
                            # Samme keepalive-ventelokke som den simple gren. Det var
                            # HER run 6f6235b0 døde 21. aug: approval_needed i runde 15,
                            # 180s tavshed, hele svaret tabt.
                            _a_appr_out: dict = {}
                            try:
                                async for _a_appr_frame in wait_for_approval(
                                    approval_id=_a_apid, tool_name=_a_sr["tool_name"],
                                    run_id=run.run_id, round_no=_agentic_round + 1,
                                    out=_a_appr_out,
                                ):
                                    yield _a_appr_frame
                            finally:
                                if _a_live_registered:
                                    from core.services.visible_runs_sections.approval_wait import unregister_live_approval
                                    unregister_live_approval(_a_apid)
                            _a_res = _a_appr_out["result_text"]
                            # Samme skelnen som den simple gren (25/10-2026):
                            # et udløb er ikke et nej fra et menneske.
                            _a_udfald = str(_a_appr_out.get("outcome") or "denied")
                            if _a_res is None:
                                if _a_udfald in {"expired", "timeout"}:
                                    _a_resolved[_a_idx] = (
                                        f"[{_a_sr['tool_name']}]: Godkendelsen udløb "
                                        "uden svar — kaldet blev ikke udført."
                                    )
                                    surface_tool_result(_a_sr, "expired")
                                    yield _sse("capability", {
                                        "type": "tool_expired",
                                        "tool": _a_sr["tool_name"],
                                    })
                                else:
                                    _a_resolved[_a_idx] = (
                                        f"[{_a_sr['tool_name']}]: Tool call denied by user."
                                    )
                                    surface_tool_result(_a_sr, "denied")
                                    yield _sse("capability", {
                                        "type": "tool_denied", "tool": _a_sr["tool_name"]
                                    })
                            else:
                                _a_resolved[_a_idx] = _a_res
                                surface_tool_result(_a_sr, "ok")
                                yield _sse("capability", {
                                    "type": "tool_result",
                                    "tool": _a_sr["tool_name"],
                                    "status": "ok",
                                })
                            continue
                        # Gate-blocked (veto gate or decision gate)
                        if _a_sr["status"] == "gate_blocked":
                            _a_gt = str(_a_sr.get("result", {}).get("gate_type", "unknown"))
                            _a_gm = str(_a_sr.get("result", {}).get("message", ""))
                            _a_resolved[_a_idx] = f"[{_a_gt}] {_a_gm}"
                            surface_tool_result(_a_sr, "gate_blocked")
                            yield _sse("capability", {
                                "type": "gate_blocked",
                                "gate_type": _a_gt,
                                "tool": _a_sr["tool_name"],
                                "message": _a_gm,
                            })
                            continue
                        _a_resolved[_a_idx] = _a_sr["result_text"]
                        surface_tool_result(_a_sr)
                        from core.services.tool_chip_payload import build_tool_capability_payload
                        yield _sse("capability", build_tool_capability_payload(
                            tool=_a_sr["tool_name"],
                            status=_a_sr["status"],
                            arguments=_a_sr.get("arguments"),
                            result_text=_a_sr.get("result_text", ""),
                            call_id=str(_a_sr.get("call_id") or ""),
                        ))
                        yield _sse("working_step", {
                            "type": "working_step",
                            "run_id": run.run_id,
                            "action": _a_sr["tool_name"],
                            "step": _step_counter - len(_a_results) + _a_idx + 1,
                            "status": "done",
                        })

                    # Persist tool results to DB.
                    # 2026-05-24 (Claude): skip when resolve_pending_approval
                    # already persisted (chat_persisted flag). Same dedup logic
                    # as first-pass persistence above.
                    if run.session_id:
                        for _a_idx, _a_sr in enumerate(_a_results):
                            _a_rt = _a_resolved.get(_a_idx, _a_sr.get("result_text", ""))
                            if not _a_rt:
                                continue
                            if _a_sr.get("status") in ("duplicate_suppressed", "gate_blocked"):
                                continue
                            _a_aid = _a_sr.get("approval_id") or ""
                            if _a_aid:
                                try:
                                    _a_astate = _get_visible_approval_state(str(_a_aid)) or {}
                                    if _a_astate.get("chat_persisted"):
                                        continue
                                except Exception:
                                    pass
                            # 2026-06-29 (loop-not-blocked): se første-pass-stedet.
                            # Synkron DB-skrivning på event-loop-tråden midt i en
                            # agentisk runde frøs _ping_loop. Offload til worker-tråd.
                            try:
                                await asyncio.to_thread(
                                    append_chat_message,
                                    session_id=run.session_id,
                                    role="tool",
                                    content=_a_rt,
                                    full_content=str(_a_sr.get("result_text_full") or ""),
                                    tool_name=str(_a_sr.get("tool_name") or ""),
                                    tool_arguments=dict(_a_sr.get("arguments") or {}),
                                    run_id=str(run.run_id or ""),
                                )
                            except Exception as _a_tool_persist_exc:
                                # DET ANDET vaerktoejs-kaldested, i den AGENTISKE runde. Det var
                                # uvogtet (AST: kun funktionsniveauets try 1542) og propagerede
                                # til handleren paa ~5716, som saetter status=failed og kalder
                                # `_fail_visible_run` — altsaa doeden, efter at vaerktoejet havde
                                # koert.
                                #
                                # Eksponeringen er en ANDEN end paa det foerste kaldested. Alle ti
                                # koersler der nogensinde doede med «chat session not found» doede
                                # 5-30 s inde, altsaa foer denne linje: sessionen findes eller
                                # findes ikke fra begyndelsen. Den sandsynlige klasse HER er den
                                # transiente — `database is locked` draebte et autonomt run efter
                                # 64 sekunder. Derfor RETRY foerst, ikke bare et vaern.
                                # (Jarvis' maaling, 11/9-2026.)
                                try:
                                    await asyncio.to_thread(
                                        _append_chat_message_with_retry,
                                        session_id=run.session_id,
                                        role="tool",
                                        content=_a_rt,
                                        full_content=str(_a_sr.get("result_text_full") or ""),
                                        tool_name=str(_a_sr.get("tool_name") or ""),
                                        tool_arguments=dict(_a_sr.get("arguments") or {}),
                                        run_id=str(run.run_id or ""),
                                    )
                                except Exception as _a_retry_exc:
                                    _observe_persist_failed(run, _a_retry_exc)

                    # ── RUNDE-GRÆNSEN for den AGENTISKE vej (målt 30/11-2026) ──
                    # First-pass-vejen får sin grænse i `publish_first_pass_results`;
                    # denne vej kalder `run_tool_batch` direkte og publicerer selv,
                    # så den havde ingen. Uden den stod klientens `roundComplete`
                    # falsk for hver agentisk runde, og den aktive rundelinje kunne
                    # kun afvikles når den NÆSTE runde ankom — ikke af sin egen
                    # lifecycle. Grænsen lægges EFTER publiceringen ovenfor: klienten
                    # skal have resultaterne først, ellers lukker runden et tomt kald.
                    _a_graense_kald = [
                        {"id": str(_sr.get("call_id") or "")}
                        for _sr in _a_results if _sr.get("call_id")
                    ]
                    if _a_graense_kald:
                        from core.services.visible_run_wire import (
                            round_complete as _round_complete,
                        )
                        yield _round_complete(str(run.run_id or ""), _a_graense_kald)

                    _a_followup_results = _to_followup_results(
                        _a_tool_calls,
                        _a_results,
                        _a_resolved,
                        source_run_id=str(run.run_id or ''), source_session_id=str(run.session_id or ''),
                    )
                    # Tur-akkumulering (agentisk runde) — samme calls + results
                    # som ToolExchange'en; side-effekt-frit.
                    #
                    # `forced` bærer hollow-promise-værnets tvang videre: blev
                    # runden fremtvunget med tool_choice="required", er kaldet
                    # ikke arbejde Jarvis valgte, og blok-byggeren flytter det
                    # op før hans afsluttende besked (målt 9/10-2026: 339 af
                    # 369 fyringer tvang et kald, overvejende bash/edit_file).
                    # Den gemte tur faar den RENE liste; nudgen hoerer i
                    # prompt-kopien nedenfor (16/10-2026).
                    _turn.add_tools(
                        _a_tool_calls, _a_followup_results,
                        forced=bool(_hollow_forced_this_round),
                    )
                    _followup_exchanges.append(
                        _vf.ToolExchange(
                            text=_exchange_text(),
                            tool_calls=list(_a_tool_calls),
                            reasoning_content=_a_round_reasoning,
                            results=_med_react_nudge(_a_followup_results),
                        )
                    )
                    try:
                        # 2026-06-29 (loop-not-blocked): round-complete-checkpoint
                        # er synkron fil/DB-I/O (_load + _save af hele record-settet)
                        # og fyrer HVER agentisk runde på event-loop-tråden. Offload
                        # til worker-tråd så _ping_loop ikke fryser mellem runder.
                        # Best-effort (try/except) bevaret uændret.
                        await asyncio.to_thread(
                            _save_agentic_checkpoint,
                            run_id=run.run_id,
                            session_id=run.session_id,
                            user_message=run.user_message,
                            provider=run.provider,
                            model=run.model,
                            round_index=_agentic_round + 1,
                            phase="round-complete",
                            exchanges=_followup_exchanges,
                            partial_text="".join(_all_followup_parts),
                            exit_reason=_agentic_loop_exit_reason,
                        )
                    except Exception:
                        pass
                    try:
                        from core.services.agentic_working_conclusions import (
                            build_round_observation as _build_working_observation,
                            update_working_conclusion as _update_working_conclusion,
                        )
                        _update_working_conclusion(
                            run_id=run.run_id,
                            session_id=run.session_id,
                            user_message=run.user_message,
                            round_index=_agentic_round + 1,
                            observation=_build_working_observation(
                                text="".join(_a_parts),
                                tool_names=[
                                    str((tc.get("function") or {}).get("name") or tc.get("name") or "")
                                    for tc in _a_tool_calls
                                ],
                                result_texts=[
                                    str(_a_resolved.get(i, sr.get("result_text", "")) or "")
                                    for i, sr in enumerate(_a_results)
                                ],
                            ),
                            next_step="Continue with next agentic followup round and use the checkpoint's tool results.",
                        )
                    except Exception:
                        pass
                    import time as _time_mod_end
                    _round_end_t = _time_mod_end.monotonic()
                    _round_total_ms = int((_round_end_t - _round_loop_start_t) * 1000)
                    logger.warning(
                        "agentic-round-end run_id=%s round=%d text_chars=%d "
                        "tool_calls=%d resolved=%d round_total_ms=%d",
                        run.run_id, _agentic_round + 1,
                        sum(len(p) for p in _a_parts),
                        len(_a_tool_calls), len(_a_resolved), _round_total_ms,
                    )
                    _prev_round_end_t = _round_end_t
                    # Svaret var givet og kaldene kun afsluttende: udført, og
                    # ingen ny modelrunde der kunne skrive svaret igen.
                    if _slut_efter_kald:
                        break

                    # ── Mid-flight steer ────────────────────────────────────
                    # Pick up any user messages that landed via
                    # POST /chat/runs/{id}/steer since the previous round.
                    # De lægges i followup-HISTORIKKEN (exchanges) som
                    # user-rolle, saa næste runde ser dem — og kun dér. Foer
                    # 7/10-2026 laa de i halen, som genopbygges hver runde, saa
                    # modellen svarede samme besked i hver eneste runde.
                    # "stop"/"cancel" afbryder løkken rent.
                    try:
                        _pending_ask = _steering.pending_question(run, _a_results)
                        steers = [] if _pending_ask else consume_visible_run_steers(run.run_id)
                    except Exception:
                        steers = []
                    if steers:
                        from core.services.visible_run_steers import deliver_steers
                        _frames, _steer_stop = deliver_steers(
                            _followup_exchanges, steers, run.run_id, _agentic_round + 1)
                        for _frame in _frames:
                            yield _frame
                        if _steer_stop:
                            _agentic_loop_exit_reason = "user-steer-stop"
                            break

                    # ── Tool-result aging (harness Part B, Mechanism B) ──────────
                    # Age older tool-result content ONCE per round, forward-carried
                    # (outside the retry fence at ~2305 → D11 byte-identical retries
                    # hold). Strong-lane + round gated inside age_tool_results;
                    # default shadow (observe, mutate nothing). Reassigning
                    # _followup_exchanges is a no-op in shadow (same object).
                    try:
                        from core.services.tool_result_aging import (
                            age_tool_results, tool_result_aging_mode,
                            aging_trigger_tokens, tool_aging_allowed)
                        _age_mode = tool_result_aging_mode()
                        if _age_mode != "off":
                            _aged_ex, _age_metrics = age_tool_results(
                                _followup_exchanges,
                                mode=_age_mode,
                                allowed=tool_aging_allowed(getattr(run, "model", "") or ""),
                                round_index=_agentic_round,
                                compress_fn=_compact_llm_for_run,
                                trigger_tokens=aging_trigger_tokens(),
                            )
                            _followup_exchanges = _aged_ex
                            if _age_metrics.get("aged_exchanges"):
                                try:
                                    from core.services import central_timeseries as _cts_age
                                    _cts_age.record(
                                        "context", "tool_result_aging",
                                        float(_age_metrics.get("would_free_tokens") or 0),
                                        meta={**_age_metrics, "run_id": run.run_id,
                                              "round": _agentic_round + 1,
                                              "active": _age_mode == "active"})
                                except Exception:
                                    pass
                    except Exception:
                        pass
                else:
                    # LOEKKEN LOEB TOER — ikke et `break`, men alle 30 runder brugt.
                    #
                    # Loekken bryder ud af sig selv saa snart Jarvis skriver prosa
                    # uden vaerktoejskald. Naaede vi hertil, arbejdede han stadig da
                    # doeren smaekkede. Foer stod grunden som "completed" — praecis
                    # samme ord som en faerdig tur — og saa kunne hverken Bjoern
                    # eller systemet skelne «gjort» fra «loebet toer». Maalt
                    # 13/9-2026: syv af fjorten ture den nat endte saadan.
                    from core.services.auto_continuation import OPBRUGT as _OPBRUGT
                    if _agentic_loop_exit_reason == "completed":
                        _agentic_loop_exit_reason = _OPBRUGT
                # DURABEL FØRST, DEREFTER SSE (opgave 3). Før afgjorde dette
                # sted selv hvad turen blev til og sendte beskeden — og hvis
                # processen døde i mellemrummet, havde klienten set en
                # afslutning ingen journal kendte.
                #
                # Selve afgoerelsen bor i `visible_run_segment_exit`: den retter
                # exit-grunden, laeser genoptagelses-kaeden og lader
                # afregningen skrive posten. Kun SSE og tilstands-markeringen
                # nedenfor bliver her, fordi de haenger paa generatoren.
                from core.services.visible_run_segment_exit import afgoer_segment_udfald
                _terminal = afgoer_segment_udfald(
                    run_id=run.run_id,
                    session_id=run.session_id,
                    exit_reason=_agentic_loop_exit_reason,
                    final_text="".join(_a_parts),
                    finish_reason=_a_finish_reason,
                    forced_finalize=_forced_finalize_seen,
                    pending_tool_intent=_a_pending_tool_intent,
                    truncated=bool(_a_truncated),
                )
                _agentic_loop_exit_reason = _terminal.exit_reason
                if _terminal.decision.should_continue:
                    _outcome_state.mark("recovering", error=_terminal.exit_reason)
                elif _terminal.decision.state.value == "failed_terminal":
                    _outcome_state.mark("failed", error=_terminal.exit_reason)
                if _terminal.event_name:
                    _terminal.event_payload["run_id"] = run.run_id
                    yield _sse(_terminal.event_name, _terminal.event_payload)
                try:
                    from core.services.auto_continuation import noter_udfald as _nu
                    _nu(run.run_id, _agentic_loop_exit_reason, run.session_id)
                except Exception:
                    logger.warning("kunne ikke notere udfald for %s", run.run_id)
                logger.info(
                    "agentic-loop-exit run_id=%s reason=%s rounds_done=%d",
                    run.run_id, _agentic_loop_exit_reason,
                    locals().get("_agentic_round", -1) + 1,
                )
                # Followup-cluster: loop-complete synlig (runder + exit-grund).
                try:
                    from core.services import followup_observer as _fu_obs
                    _fu_obs.note_loop_complete(
                        run.run_id, rounds=locals().get("_agentic_round", -1) + 1,
                        exit_reason=str(_agentic_loop_exit_reason or ""),
                        provider=run.provider, model=run.model)
                except Exception:
                    pass
                # DURABLE DENOMINATOR (oneiric grounding): ét tick pr. fuldført agentisk
                # loop → daglig total som no_progress_finalize er en RATE imod. Additiv,
                # self-safe, ændrer ALDRIG adfærd.
                try:
                    from datetime import UTC as _UTC2, datetime as _dt2
                    from core.services import central_timeseries as _cts2
                    _cts2.record("loop", "agentic_run_total", 1.0,
                                 meta={"day": _dt2.now(_UTC2).date().isoformat()})
                except Exception:
                    pass
                # Causal graph: clear EventContext after the loop so
                # subsequent code outside doesn't auto-link to a stale
                # round_event_id from the last iteration.
                try:
                    from core.eventbus.context import set_current_event
                    set_current_event(None)
                except Exception:
                    pass

                # ── End agentic loop ───────────────────────────────────────────────

                # Autonomous runs: only use the final round's text so the
                # persisted message is a clean summary, not all intermediate
                # tool-call reasoning concatenated together.
                # Interactive runs: stream everything (already yielded live).
                # After two blank replies the pre-tool announcement is stale.
                # Let the existing tool-free synthesis see the results, not a
                # recycled promise that would trigger pending-intent recovery.
                _empty_after_retry = (
                    _empty_reply_retried and _agentic_loop_exit_reason == "completed"
                    and not _a_pending_tool_intent and not _a_truncated
                    and not _a_tool_calls and not _recovery.real_answer("".join(_a_parts))
                )
                if _expired_ask:
                    followup_text = _expired_ask
                elif _empty_after_retry:
                    followup_text = ""
                elif run.autonomous:
                    followup_text = "".join(_a_parts).strip()
                else:
                    followup_text = "".join(_all_followup_parts).strip()

                if not followup_text and not _empty_after_retry:
                    # No follow-up text from the provider-specific agentic loop.
                    # Fall back to the
                    # first-pass text — already streamed live to the user via
                    # VisibleModelDelta — as the persisted assistant message.
                    # If the first pass was tool-calls-only with no prose,
                    # followup_text stays empty and _persist_session_assistant_message
                    # declines to persist. NEVER emit synthetic internal
                    # markers like "[Completed: ...]" to the user.
                    followup_text = (getattr(result, "text", "") or "").strip()

                if not followup_text:
                    # I1-heal (2026-06-30 — DEN ægte cutoff-rod): thinking-modeller
                    # (deepseek-v4-flash/v4-pro/reasoner) lægger NOGLE GANGE hele svaret i
                    # reasoning mens content er tomt. Reasoning-deltaerne ER streamet til
                    # klienten (brugeren SÅ teksten), men content-accumulatoren var tom →
                    # falsk empty_completion → fallback wiper det ægte svar. Sidste udvej:
                    # surfacér det akkumulerede reasoning (denne runde + first-pass) som svaret.
                    _reasoning_join = "".join(_all_followup_reasoning_parts).strip()
                    if not _reasoning_join:
                        _reasoning_join = str(getattr(result, "reasoning_content", "") or "").strip()
                    if _reasoning_join:
                        try:
                            from core.services.visible_model import (
                                _reasoning_fallback_text,
                                _observe_content_empty_thinking_fallback,
                            )
                            followup_text = _reasoning_fallback_text(
                                _reasoning_join,
                                finish_reason="length" if _a_truncated else "stop",
                            )
                            if followup_text:
                                _observe_content_empty_thinking_fallback(
                                    run.provider, run.model, "agentic_followup", len(_reasoning_join),
                                )
                        except Exception:
                            followup_text = "" if _a_truncated else _reasoning_join

                if not followup_text and not _pending_ask:
                    # #1453-RESCUE (2026-06-30 — verificeret DeepSeek-bug): thinking-
                    # modellerne (v4-flash/v4-pro/reasoner) returnerer INTERMITTENT helt
                    # tomt efter tool-kald (content+reasoning tomme, HTTP 200) og bliver
                    # ved at være tomme ved retry i SAMME thinking-kontekst (GitHub
                    # DeepSeek-V3 #1453). Eneste kendte kur = omgå thinking-maskineriet.
                    # Kør ÉN frisk syntese-runde med non-thinking deepseek-chat (force-
                    # prose, fuld tool-kontekst). Rent additivt: kun når loopet ALLEREDE
                    # endte tomt EFTER tool-kald; værste fald er rescue også tom → vi
                    # falder igennem til de eksisterende fallbacks. Idempotent (ingen
                    # tools eksekveres). await via to_thread så event-loopet ikke blokeres.
                    # HARNESS-FINALIZE lag 2b (Bjørn 4. jul): PROVIDER-AGNOSTISK. Var
                    # der tool-kald men endte turen tom, kør ÉT tool-frit syntese-kald
                    # der TVINGER prosa fra HVILKEN SOM HELST lane (fjerner tools fysisk +
                    # eksplicit finalize-instruktion). synthesize_final_answer swapper
                    # selv deepseek-thinking→chat (#1453). Var før KUN deepseek → ollama/
                    # kimi/glm/copilot/codex fik aldrig et syntese-forsøg og faldt direkte
                    # til en tom-note. Nu får alle lanes et ægte svar-forsøg her.
                    _fu_ex_r = locals().get("_followup_exchanges") or []
                    _had_tools_r = any(
                        getattr(_ex, "tool_calls", None) for _ex in _fu_ex_r)
                    if _had_tools_r:
                        from core.services import visible_post_tool_synthesis as _vps
                        _rescued = ""
                        # Skrubningen bor i `visible_synthesis_stream` — ÉT
                        # sted for begge syntese-strømme. To kopier af en
                        # skrubning driver fra hinanden, og det var præcis
                        # sådan fejlen opstod: tre skrub-steder blev til ét,
                        # fordi ingen af dem var den samme kode.
                        from core.services import visible_synthesis_stream as _vss
                        try:
                            async for _s in _vss.skrubbet_syntese(
                                _vps.stream_final_synthesis(
                                    provider=run.provider, model=run.model,
                                    base_messages=locals().get("base_messages") or [],
                                    exchanges=_fu_ex_r,
                                ),
                                delta_klasse=_vps.SynthesisDelta,
                            ):
                                if isinstance(_s, _vss.SyntesFacit):
                                    _rescued = _s.tekst
                                elif not run.autonomous:
                                    _turn.note_text()
                                    _turn.add_text(_s.tekst)
                                    yield _sse("delta", {
                                        "type": "delta", "run_id": run.run_id,
                                        "delta": _s.tekst,
                                    })
                        except Exception:
                            _rescued = ""
                        if _rescued:
                            followup_text = _rescued
                            _observe_streamed_text_recovered(
                                run, chars=len(_rescued), source="finalize_synthesis")

                if not followup_text and not _empty_after_retry:
                    # DAG-ÉT DIVERGENS-FIX (sidste udvej, agentisk gren): hvis
                    # first-pass streamede ægte prosa (brugeren SÅ den) men den
                    # senere followup-runde endte tom OG result.text/reasoning også
                    # var tomme, så er de streamede first-pass-bytes stadig det
                    # eneste sande billede af hvad brugeren så. Genbrug dem frem for
                    # at lade fallback'en wipe svaret. Spejler first-pass-stien
                    # (~4125). No-op hvis intet streamede.
                    _streamed_fp_ag = str(_fp_text.text or "").strip()
                    if _streamed_fp_ag:
                        followup_text = _streamed_fp_ag
                        _observe_streamed_text_recovered(
                            run, chars=len(_fp_text), source="agentic_first_pass_stream",
                        )

                # ── Tavs cut-off-vagt (2026-06-23, udvidet) ────────────────────
                # Provider-AGNOSTISK fejlklasse (Bjørn: "cutter random på tværs af
                # ALLE modeller/providers"): et 'completed' run der IKKE producerede
                # et ÆGTE svar. To former, begge verificeret via rå-SSE-reproduktion:
                #   1) tom-efter-tools — first-pass kaldte et tool, followup-runden
                #      gav 0 tokens → followup_text faldt tilbage til placeholderen
                #      "[tool calls only]" (linje ~1680) → IKKE tom → glap forbi den
                #      gamle guard → persist afviste markøren → tavst hæng.
                #   2) helt-tom first-pass — provideren returnerede intet (ingen tekst,
                #      ingen tools) → _followup_exchanges tomt → tool-gaten fejlede.
                # Transient (samme tur lykkes nogle gange). Nu: behandl placeholder
                # SOM tom + fyr uanset tools → ALDRIG tavst; bruger får ÉT svar +
                # Centralen ser klassen. (Den ægte kur = retry; foreslået separat.)
                _real_answer = _recovery.real_answer(followup_text)
                try:
                    from core.services.post_tool_answer_guard import (
                        is_hollow_post_tool_answer,
                        should_replace_with_synthesis,
                    )
                    _fu_ex_guard = locals().get("_followup_exchanges") or []
                    # A failed tool-free synthesis after our retry should
                    # proceed to fallback, not request the same synthesis twice.
                    if not _pending_ask and (_real_answer or not _empty_after_retry) and is_hollow_post_tool_answer(
                        _real_answer, _fu_ex_guard
                    ):
                        from core.services import visible_post_tool_synthesis as _vps
                        _synth_guard = ""
                        from core.services import visible_synthesis_stream as _vss
                        async for _s in _vss.skrubbet_syntese(
                            _vps.stream_final_synthesis(
                                provider=run.provider, model=run.model,
                                base_messages=locals().get("base_messages") or [],
                                exchanges=_fu_ex_guard,
                                min_chars=max(24, len(_real_answer.strip()) + 12),
                            ),
                            delta_klasse=_vps.SynthesisDelta,
                        ):
                            if isinstance(_s, _vss.SyntesFacit):
                                _synth_guard = _s.tekst
                            elif not run.autonomous:
                                yield _sse("delta", {
                                    "type": "delta", "run_id": run.run_id,
                                    "delta": _s.tekst,
                                })
                        if should_replace_with_synthesis(_real_answer, _synth_guard):
                            followup_text = _synth_guard
                            _real_answer = _synth_guard
                except Exception:
                    pass
                _empty_fallback = _recovery.empty_completion_fallback(
                    run, locals().get("_followup_exchanges") or [],
                    locals().get("_agentic_round", -1) + 1,
                    pending_ask=_pending_ask, answer=_real_answer, status=_outcome_state.status,
                )
                if _empty_fallback:
                    # Reserver noten til slutleveringen. Undgå en placeholder i historikken.
                    followup_text = ""

                if _outcome_state.status == "interrupted":
                    _resume_note = (
                        "\n\n⚠ Jeg blev afbrudt i agentic loopet "
                        f"({_outcome_state.error or 'unknown cause'}). "
                        "Next message can continue from here instead of starting over."
                    )
                    if _resume_note.strip() not in followup_text:
                        # STREAM noten live (interaktive runs), så afbrydelsen lander
                        # i appen MED DET SAMME — ikke først ved næste genindlæsning/
                        # app-genstart (Bjørn 2026-06-16: "fejl-beskederne lander først
                        # når jeg genstarter appen"). Tidligere blev noten kun føjet til
                        # den persisterede besked → tavst hæng på klienten.
                        if not run.autonomous:
                            yield _sse("delta", {
                                "type": "delta",
                                "run_id": run.run_id,
                                "delta": _resume_note,
                            })
                        followup_text = (followup_text + _resume_note).strip()

                # 2026-09-05: var `* 2` — et gaet om at der skete PRAECIS én
                # foelge-runde. Maalt 4. september: 96 foerste-pas mod 380
                # agentiske foelge-runder, altsaa ~4 pr. tur. Gaettet var baade
                # for hoejt (ture uden foelge-runder) og for lavt (ture med ti).
                # Runderne bogfoerer nu deres egne raekker i
                # visible_followup_adapters, saa denne skal taelle FOERSTE pas
                # og kun det — ellers tælles den ene runde to gange.
                # Gaternes noter naar Jarvis via _exchange_text() og skal blive
                # ved med det — men de maa aldrig naa skaermen. Her er den ene
                # tragt alt gemt indhold loeber igennem.
                followup_text = _vts.fjern_interne_markoerer(followup_text)
                total_input_tokens = result.input_tokens
                # Follow-up and delivery adapters book their own usage rows;
                # never re-estimate delivered tokens on the first-pass row.
                total_output_tokens = result.output_tokens
                # 2026-06-13: denne agentiske completion-gren satte input/output
                # men IKKE cache-vars — så cost-persistensen kastede
                # UnboundLocalError og crashede HELE visible-run'et midt i
                # (fremstod som "Jarvis stopper / lyver"). Init dem her fra
                # result, ligesom hovedstien gør.
                total_cache_hit_tokens = getattr(result, "cache_hit_tokens", 0)
                total_cache_miss_tokens = getattr(result, "cache_miss_tokens", 0)
                _was_completed_ag = _outcome_state.status == "completed"
                from core.services.visible_runs_sections.delivery_settlement import (
                    stream_terminal_delivery as _stream_terminal_delivery,
                )
                async for _deliv_frame in _stream_terminal_delivery(
                    run,
                    turn=_turn,
                    outcome_state=_outcome_state,
                    controller=controller,
                    work_text=followup_text,
                    reason="pause-timeout" if _expired_ask else "agentic-work-closed",
                    empty_fallback=_empty_fallback,
                    base_messages=locals().get("base_messages"),
                    exchanges=locals().get("_followup_exchanges"),
                    tool_scope=tool_scope,
                    provider=str(locals().get("_active_provider") or run.provider),
                    model=str(locals().get("_active_model") or run.model),
                ):
                    yield _deliv_frame
                if _turn.delivery_status == 'completed' and _surface_identity_pilot:
                    from core.services.flade_active_recovery import active_render_notice
                    _notice = active_render_notice(run, _turn)
                    if _notice:
                        if _turn.delivery_source == 'declared':
                            _turn.add_text(_notice)
                        _turn.delivery_text += _notice
                        yield _sse('delta', {'type': 'delta', 'run_id': run.run_id,
                                           'phase': 'final_answer', 'delivery': 'terminal', 'delta': _notice})
                if _was_completed_ag and _outcome_state.status in ("failed", "cancelled"):
                    # R10 (review 7/12-2026): returnerer FØR den almindelige
                    # bogføring længere nede — arbejdets tokens skal skrives først.
                    from core.services.visible_runs_sections.delivery_settlement import (
                        book_run_cost_before_exit,
                    )
                    book_run_cost_before_exit(
                        run,
                        input_tokens=total_input_tokens,
                        output_tokens=total_output_tokens,
                        cache_hit_tokens=total_cache_hit_tokens,
                        cache_miss_tokens=total_cache_miss_tokens,
                    )
                    return
                if _turn.delivery_status == "completed" and _turn.delivery_text:
                    followup_text = _turn.delivery_text
                # Ét afgrænset reparationskald for blokke gaten degraderede.
                # Før persist, så historikken får fladen og ikke markøren.
                if _outcome_state.status == "completed":
                    from core.services.flade_runde_repair import reparer_degraderede
                    async for _rep_frame in reparer_degraderede(
                        run,
                        turn=_turn,
                        controller=controller,
                        base_messages=locals().get("base_messages") or [],
                        provider=str(locals().get("_active_provider") or run.provider),
                        model=str(locals().get("_active_model") or run.model),
                    ):
                        yield _rep_frame
                    if _turn.delivery_status == "completed" and _turn.delivery_text:
                        followup_text = _turn.delivery_text
                visible_output_text = followup_text
                try:
                    from core.services.prompt_section_impact import observe_last_prompt_answer_impact
                    observe_last_prompt_answer_impact(
                        session_id=run.session_id or "",
                        run_id=run.run_id or "",
                        answer_text=followup_text,
                    )
                except Exception:
                    pass

                # MAAL HALEN. Bjoern: «streamen haenger et par sekunder efter
                # endt svar». Herfra til `done` ligger persistering, changelog,
                # cost og et par oprydninger — og ingen af os ved hvilket led
                # der koster. Instrumentet logger kun naar det er langsomt.
                try:
                    from core.services import turn_tail_timing as _hale
                    _hale.start(run.run_id or "")
                    _hale.mark(run.run_id or "", "impact")
                except Exception:
                    pass

                set_last_visible_run_outcome(
                    run,
                    status=_outcome_state.status,
                    text_preview=_vpc.preview_til_skrivning(followup_text, lambda t: t[:140]),
                    error=_outcome_state.error,
                )
                if _outcome_state.status == "completed":
                    try:
                        from core.services.agentic_checkpoints import clear_run as _clear_agentic_checkpoint
                        _clear_agentic_checkpoint(run.run_id)
                    except Exception:
                        pass
                    try:
                        from core.services.agentic_working_conclusions import clear_run as _clear_working_conclusion
                        _clear_working_conclusion(run.run_id)
                    except Exception:
                        pass

                try:
                    from core.services import turn_tail_timing as _hale
                    _hale.mark(run.run_id or "", "outcome")
                except Exception:
                    pass

                # ── Sidste chance for rundernes etiketter ───────────────
                # Koeen fyldes ved rundens SLUTNING og toemmes ved NAESTE
                # rundes start. Den sidste tool-runde har ingen naeste, saa
                # her ventes KORT paa en der stadig regnes; fristen er et loft.
                # Hoesten ligger FOER svaret gemmes (19/9-2026): foer kom den
                # efter, og den sidste rundes etiket — ofte den mest
                # interessante — var derfor vaek ved hver genindlaesning.
                # `done` kommer stadig efter begge dele.
                try:
                    for _etik in _hoest_etiketter(run.run_id, _turn, 1.2):
                        yield _sse("tool_round_label", {
                            "type": "tool_round_label",
                            **_etik,
                        })
                except Exception:
                    logger.debug("sidste runde-etiket fejlede", exc_info=True)

                # FLADE-NORMALISERING (25/10-2026) — denne gren normaliserede
                # slet ikke. Målt i DB: 15 af 15 `jarvis-ui`-blokke stod med
                # JSON på markørens EGEN linje (` ```jarvis-ui {"type":… `). I
                # CommonMark bliver hele resten af linjen en del af
                # info-stringen, så rendereren ser ikke sproget `jarvis-ui` —
                # og blokken falder tilbage til rå kode. Det er ikke en
                # render-fejl: `jarvis_ui_guard.normalisér` retter formen
                # deterministisk (målt: mast → tre linjer, JSON byte-identisk).
                #
                # First-pass-grenen normaliserede ved ~5923, men DENNE gren gik
                # uden om — samme fejlform som comparison-guarden 24/10: et værn
                # på én gren er ikke et værn. `followup_text` er allerede
                # streamet til skærmen, så rettelsen sendes som
                # `scan_correction` (samme kontrakt som claim-scanneren), så
                # skærmen patcher den tekst brugeren ser. Fail-open: en fejl her
                # må aldrig koste svaret.
                try:
                    from core.services.jarvis_ui_guard import (
                        normalisér as _normalisér_flader,
                    )
                    _flade_normaliseret = _normalisér_flader(
                        followup_text, run_id=str(run.run_id or ""),
                    )
                    # 25/10-2026 (Bjørn): en bar `jarvis-ui {…}` uden hegn slap
                    # igennem til klienten og fejlede i renderen. Hegn-guarden
                    # fandtes, men blev kun kaldt i first-pass-grenen — samme
                    # fejlform som normaliseringen ovenfor: et værn på én gren
                    # er ikke et værn. `_mekanisk_reparation` er deterministisk
                    # og koster intet modelkald, så den hører på den fælles
                    # udgang, før teksten både vises og gemmes.
                    from core.services.flade_korrektion import (
                        _mekanisk_reparation as _hegn_mekanisk,
                    )
                    _flade_normaliseret = _hegn_mekanisk(_flade_normaliseret)
                    if _flade_normaliseret != followup_text:
                        followup_text = _flade_normaliseret
                        yield _sse("scan_correction", {
                            "type": "scan_correction",
                            "run_id": run.run_id,
                            "corrected": _flade_normaliseret,
                        })
                except Exception:  # fail-open: en form-fejl må aldrig koste svaret
                    pass

                # Persist the assistant message BEFORE done so loadSession()
                # finds it immediately (avoids "message disappears" race).
                # reasoning_content threaded through so thinking-mode-models
                # (Deepseek v4-flash thinking, v4-pro) can replay prior
                # assistant turns with reasoning on the next run.
                try:
                    _persist_session_assistant_message(
                        run, followup_text,
                        reasoning_content=_persist_reasoning,
                        blocks=_turn.build_blocks(followup_text) or None,
                    )
                except Exception as _persist_exc:
                    # H5: svaret er vist live, men gemmes ikke → væk ved reload.
                    _observe_persist_failed(run, _persist_exc)
                try:
                    from core.services import turn_tail_timing as _hale
                    _hale.mark(run.run_id or "", "persist")
                except Exception:
                    pass

                # (Lifecycle-avanceringen lå FØR her — i den agentiske gren alene.
                # Den bor nu i run-afslutningens finally, som alle runs når. Ét
                # ejerskab: run_finalization. Se visible_runs_sections/run_finalization.py)

                _set_orb_phase("idle")
                # Phase E6: emit a per-turn changelog as its own SSE event
                # so MC / dev tools can render "what this turn actually
                # changed" without trusting the model's own claim. The
                # model sees the same data on its next turn via a prompt
                # section so its self-awareness is grounded in fact.
                try:
                    from core.services.turn_changelog import build_turn_changelog
                    _changelog = build_turn_changelog(
                        run_id=run.run_id,
                        started_at=controller.started_at,
                    )
                    yield _sse("turn_changelog", {
                        "type": "turn_changelog",
                        "run_id": run.run_id,
                        **_changelog,
                    })
                except Exception:
                    pass
                _outcome_state.reach_finalization()

                try:
                    from core.services import turn_tail_timing as _hale
                    _hale.mark(run.run_id or "", "changelog")
                except Exception:
                    pass
                # Cost-ledger er en del af run-kontrakten, ikke best-effort
                # efterbehandling. SSE-v2 lukker legacy-generatoren så snart den
                # ser done; kode efter yield'et bliver derfor aldrig kørt.
                from core.services.visible_run_cost import (
                    bogfoer_koerslens_omkostning,
                )
                bogfoer_koerslens_omkostning(
                    run,
                    input_tokens=total_input_tokens,
                    output_tokens=total_output_tokens,
                    cache_hit_tokens=total_cache_hit_tokens,
                    cache_miss_tokens=total_cache_miss_tokens,
                )
                try:
                    from core.services import turn_tail_timing as _hale
                    _hale.mark(run.run_id or "", "cost")
                    _hale.slut(run.run_id or "")
                except Exception:
                    pass
                # (Sidste rundes etiket hoestes nu FOER svaret gemmes — se
                # «Sidste chance for rundernes etiketter» ovenfor.)

                yield _sse("done", {
                    "type": "done",
                    "run_id": run.run_id,
                    "status": _outcome_state.status,
                    "input_tokens": total_input_tokens,
                    "output_tokens": total_output_tokens,
                })

                # Background: status update and cognitive post-processing only.
                _run_ref = run
                _tokens = (total_input_tokens, total_output_tokens)
                _followup_text = followup_text
                _outcome_status = _outcome_state.status
                _outcome_error = _outcome_state.error
                import threading as _threading

                def _persist_tool_result() -> None:
                    try:
                        finished_at = datetime.now(UTC).isoformat()
                        if _outcome_status == "completed":
                            event_bus.publish(
                                "runtime.visible_run_completed",
                                {
                                    "run_id": _run_ref.run_id,
                                    "lane": _run_ref.lane,
                                    "provider": _run_ref.provider,
                                    "model": _run_ref.model,
                                    "status": "completed",
                                    "finished_at": finished_at,
                                    "input_tokens": _tokens[0],
                                    "output_tokens": _tokens[1],
                                    "cost_usd": 0.0,
                                    "native_tool_path": True,
                                },
                            )
                        try:
                            from core.services.cognitive_episodes import record_visible_run_episode
                            record_visible_run_episode(
                                run_id=_run_ref.run_id,
                                session_id=_run_ref.session_id,
                                provider=_run_ref.provider,
                                model=_run_ref.model,
                                status=_outcome_status,
                                user_message=_run_ref.user_message,
                                assistant_text=_followup_text,
                                error=str(_outcome_error or ""),
                            )
                        except Exception:
                            pass
                        # Experience-episode + lektie ved tool-fejl + theory-of-mind —
                        # udskilt til visible_runs_learning_signals.py (Boy Scout,
                        # 2026-09-04, memory repair R4).
                        try:
                            from core.services.visible_runs_learning_signals import (
                                record_visible_run_learning_signals,
                            )
                            record_visible_run_learning_signals(
                                run_ref=_run_ref,
                                collected_native_tool_calls=_collected_native_tool_calls,
                                outcome_status=_outcome_status,
                                outcome_error=_outcome_error,
                                followup_text=_followup_text,
                                output_tokens=int(_tokens[1] or 0),
                            )
                        except Exception:
                            pass
                        try:
                            from core.services.perceptual_event_engine import record_perceptual_event
                            _change_type = (
                                "runtime-interruption"
                                if _outcome_status == "interrupted"
                                else "runtime-completion"
                            )
                            _summary = (
                                f"Visible run {_outcome_status}: "
                                f"{_outcome_error or _followup_text[:160] or _run_ref.provider}"
                            )
                            record_perceptual_event(
                                change_type=_change_type,
                                summary=_summary,
                                salience="high" if _outcome_status == "interrupted" else "medium",
                                source_kind=f"runtime.visible_run_{_outcome_status}",
                                evidence={
                                    "run_id": _run_ref.run_id,
                                    "provider": _run_ref.provider,
                                    "model": _run_ref.model,
                                    "status": _outcome_status,
                                },
                            )
                        except Exception:
                            pass
                        _run_memory_postprocess(_run_ref, _followup_text)
                    except Exception:
                        pass

                _threading.Thread(
                    target=_persist_tool_result, daemon=True
                ).start()
                return

        _run_stage = "non_agentic_capability"
        # ── Legacy XML capability-call fallback ──
        _update_visible_execution_trace(
            run,
            {
                "selected_capability_id": capability_plan.get("selected_capability_id"),
                "parsed_command_text": (capability_plan.get("selected_arguments") or {}).get("command_text"),
                "parsed_target_path": (capability_plan.get("selected_arguments") or {}).get("target_path"),
                "argument_source": capability_plan.get("argument_source") or "none",
                "argument_binding_mode": capability_plan.get("argument_binding_mode") or "id-only",
                "capability_markup_count": len(capability_plan.get("capability_ids") or []),
                "multiple_capability_tags": bool(capability_plan.get("multiple")),
                "native_tool_call_count": len(_collected_native_tool_calls),
            },
        )

        if controller.is_cancelled():
            try:
                from core.services.agentic_checkpoints import save_checkpoint as _save_agentic_checkpoint
                _save_agentic_checkpoint(
                    run_id=run.run_id,
                    session_id=run.session_id,
                    user_message=run.user_message,
                    provider=run.provider,
                    model=run.model,
                    round_index=0,
                    phase="cancel-pre-agentic",
                    exchanges=[],
                    partial_text=(result.text or "") if result else "",
                    exit_reason="user-cancelled",
                )
            except Exception:
                pass
            _outcome_state.mark("cancelled", error="user-cancelled")
            set_last_visible_run_outcome(
                run,
                status="cancelled",
                error="user-cancelled",
            )
            for cancelled_chunk in _cancel_visible_run(run):
                yield cancelled_chunk
            return

        total_input_tokens = result.input_tokens
        total_output_tokens = result.output_tokens
        total_cost_usd = result.cost_usd
        # 2026-05-22 (Claude): also accumulate cache hit/miss across rounds
        # so cost.recorded can surface the cache-hit ratio. Without this,
        # we measured 0% cache hit for every chat — not because we weren't
        # getting hits, but because the data got dropped at the
        # VisibleModelResult layer.
        total_cache_hit_tokens = getattr(result, "cache_hit_tokens", 0)
        total_cache_miss_tokens = getattr(result, "cache_miss_tokens", 0)

        all_capabilities = capability_plan.get("all_capabilities") or []
        if all_capabilities:
            from core.services.visible_capability_round import stream_legacy_capability_round
            _legacy_capability_out = {}
            for frame in stream_legacy_capability_round(run, entries=all_capabilities, out=_legacy_capability_out):
                yield frame
            capability_results = _legacy_capability_out['results']
            any_executed = _legacy_capability_out['executed']

            # Build visible output from all results
            visible_output_text = "\n\n".join(
                _capability_visible_text(
                    capability_id=str(r["capability_id"]),
                    invocation=r["invocation"],
                )
                for r in capability_results
            )

            from core.services.tool_client_projection import project_visible_trace
            yield _sse("trace", project_visible_trace(_visible_trace_payload(run)))

            # --- Second pass grounded in ALL results ---
            if any_executed:
                _update_visible_execution_trace(
                    run, {"provider_second_pass_status": "started"},
                )
                yield _sse(
                    "working_step",
                    {
                        "type": "working_step",
                        "run_id": run.run_id,
                        "action": "thinking",
                        "detail": f"Grounding response from {len(capability_results)} capability results",
                        "step": 1,
                        "status": "running",
                    },
                )
                followup_result = _run_grounded_multi_capability_followup(
                    run,
                    capability_results=capability_results,
                    initial_model_text="",
                )
                if followup_result is not None:
                    total_input_tokens += followup_result.input_tokens
                    total_output_tokens += followup_result.output_tokens
                    total_cost_usd += followup_result.cost_usd
                    total_cache_hit_tokens += getattr(followup_result, "cache_hit_tokens", 0)
                    total_cache_miss_tokens += getattr(followup_result, "cache_miss_tokens", 0)
                    _update_visible_execution_trace(
                        run,
                        {
                            "provider_second_pass_status": "completed",
                            "provider_call_count": 2,
                            "second_pass_input_tokens": followup_result.input_tokens,
                            "second_pass_output_tokens": followup_result.output_tokens,
                        },
                    )
                    second_pass_plan = _extract_capability_plan(followup_result.text)
                    second_pass_caps = second_pass_plan.get("all_capabilities") or []
                    if second_pass_caps:
                        for planned_step in _planned_visible_capability_steps(
                            run,
                            all_capabilities=second_pass_caps,
                            step_offset=200,
                        ):
                            yield _sse("working_step", planned_step)
                        followup_capability_results, followup_any_executed, followup_events = (
                            _execute_visible_capability_entries(
                                run,
                                all_capabilities=second_pass_caps,
                            )
                        )
                        capability_results.extend(followup_capability_results)
                        for event in followup_events:
                            yield _sse("capability", event)
                        if followup_any_executed:
                            yield _sse(
                                "working_step",
                                {
                                    "type": "working_step",
                                    "run_id": run.run_id,
                                    "action": "thinking",
                                    "detail": (
                                        "Continuing autonomously with one extra bounded read-only round "
                                        f"from {len(followup_capability_results)} follow-up capability results"
                                    ),
                                    "step": 2,
                                    "status": "running",
                                },
                            )
                            final_followup = _run_grounded_multi_capability_followup(
                                run,
                                capability_results=capability_results,
                                initial_model_text="",
                            )
                            if final_followup is not None:
                                total_input_tokens += final_followup.input_tokens
                                total_output_tokens += final_followup.output_tokens
                                total_cost_usd += final_followup.cost_usd
                                total_cache_hit_tokens += getattr(final_followup, "cache_hit_tokens", 0)
                                total_cache_miss_tokens += getattr(final_followup, "cache_miss_tokens", 0)
                                _update_visible_execution_trace(
                                    run,
                                    {
                                        "provider_call_count": 3,
                                        "third_pass_input_tokens": final_followup.input_tokens,
                                        "third_pass_output_tokens": final_followup.output_tokens,
                                    },
                                )
                                visible_output_text = _finalize_second_pass_visible_text(
                                    final_followup.text,
                                    fallback=visible_output_text,
                                )
                            else:
                                visible_output_text = _finalize_second_pass_visible_text(
                                    followup_result.text,
                                    fallback=visible_output_text,
                                )
                        else:
                            visible_output_text = _finalize_second_pass_visible_text(
                                followup_result.text,
                                fallback=visible_output_text,
                            )
                    else:
                        visible_output_text = _finalize_second_pass_visible_text(
                            followup_result.text,
                            fallback=visible_output_text,
                        )
                else:
                    _update_visible_execution_trace(
                        run,
                        {
                            "provider_second_pass_status": "failed",
                            "provider_call_count": 2,
                        },
                    )
                _scanned = _scan_response(visible_output_text)
                yield _sse(
                    "delta",
                    {"type": "delta", "run_id": run.run_id, "delta": _scanned},
                )
            else:
                _update_visible_execution_trace(
                    run, {"provider_second_pass_status": "skipped"},
                )
                _scanned = _scan_response(visible_output_text)
                yield _sse(
                    "delta",
                    {"type": "delta", "run_id": run.run_id, "delta": _scanned},
                )
        else:
            _update_visible_execution_trace(
                run,
                {
                    "invoke_status": "not-invoked",
                    "provider_second_pass_status": "skipped",
                },
            )
            visible_output_text = _visible_text_without_capability_markup(
                result.text,
                had_markup=bool(capability_plan["had_markup"]),
            )
            # ── DAG-ÉT DIVERGENS-FIX (2026-06-30, Bjørn: provider-AGNOSTISK, fra
            # dag ét) ────────────────────────────────────────────────────────────
            # Persisteringen brugte KUN result.text som kilde. Men det brugeren SER
            # kommer fra de live-streamede deltas (akkumuleret i _fp_text,
            # linje ~1216) — en HELT anden kilde. Hvis adapteren streamede ægte
            # bytes til klienten (brugeren SÅ svaret) men result.text endte tom
            # (thinking-content, adapter-bug, race på StreamDone — verificeret tomt
            # på tværs af deepseek native/cloud, glm-5.1/5.2, kimi 30. jun), så blev
            # visible_output_text tom → ingen persist (linje ~4285) → unified
            # checkpoint så 'completed' + tom preview → fyrede fallback'en der
            # WIPEDE det viste svar ("BANG, væk"). Sandhedskilden for hvad brugeren
            # faktisk så ER de streamede bytes. Brug dem når result.text svigter.
            # Model-agnostisk pr. konstruktion: ligegyldigt HVORFOR result.text er
            # tom — streamede vi tekst, gemmer vi tekst. No-op hvis intet streamede.
            if not visible_output_text.strip():
                _streamed_fp = _visible_text_without_capability_markup(
                    _fp_text.text, had_markup=bool(capability_plan["had_markup"]),
                )
                if _streamed_fp.strip():
                    visible_output_text = _streamed_fp
                    _observe_streamed_text_recovered(
                        run, chars=len(_fp_text), source="first_pass_stream",
                    )
            # ── Rådets fund #5 (9. jul): output-conservation-instrument ("spøgelset") ──
            # Mål streamede first-pass-bytes (hvad brugeren SÅ, markup-strippet som persisten)
            # vs det der faktisk persisteres (visible_output_text). Et gap = bytes tabt mellem
            # stream og persist = præcis cutoff-klassen. Nu STÅENDE data pr. provider/model i
            # stedet for flygtigt gætværk. Egress-fri (kun længder), self-safe (må aldrig vælte run).
            try:
                from core.services.central_output_conservation import observe_conservation
                _streamed_measure = _visible_text_without_capability_markup(
                    _fp_text.text, had_markup=bool(capability_plan["had_markup"]),
                )
                observe_conservation(
                    layer="run_persist_first_pass",
                    produced_chars=len(_streamed_measure.strip()),
                    emitted_chars=len(visible_output_text.strip()),
                    provider=getattr(run, "provider", "") or "",
                    model=getattr(run, "model", "") or "",
                    run_id=getattr(run, "run_id", "") or "",
                    path="first_pass",
                    tolerance=8,   # tolerér lille whitespace/markup-normaliserings-støj
                )
            except Exception:
                pass
            # Deltas already streamed live — no need to re-send the full text.
            # 2026-05-22 (Claude): Claim-scanner first-pass global coverage.
            # Previously the scanner only ran in the capability-followup paths
            # above. Pure text replies (no capability markup) skipped scanning
            # entirely — claims about time, system, env, stats went to the
            # user AND were persisted to memory unverified. Now we scan here
            # too. The deltas have already streamed (user sees uncorrected
            # text live), but the DB-persisted version and any downstream
            # memory consolidation use the corrected text. A scan_correction
            # event is emitted so the UI can patch the displayed message.
            try:
                _scanned_first_pass = _scan_response(visible_output_text)
                if _scanned_first_pass != visible_output_text:
                    yield _sse(
                        "scan_correction",
                        {
                            "type": "scan_correction",
                            "run_id": run.run_id,
                            "corrected": _scanned_first_pass,
                        },
                    )
                    visible_output_text = _scanned_first_pass
            except Exception:
                pass

        # ── Render-feedback: samme afgrænsede korrektionsmekanisme som den
        # agentiske vej. Checkpointet læser evidens uden at forbruge den; kun et
        # bekræftet render_failed-udfald giver ÉN korrektionsrunde via den
        # eksisterende followup-strøm. one-shot ligger i flade_active_recovery.
        if _surface_identity_pilot:
            try:
                from core.services.flade_active_recovery import (
                    begin_render_correction as _begin_render_correction,
                    settle_render_correction_outcome as _note_render_outcome,
                )
                logger.info(
                    'render-ack: checkpoint-faelles run=%s ts=%.3f',
                    run.run_id, time.time())
                _rf_note = _begin_render_correction(run, _turn)
                if _rf_note:
                    # Samme runde-fødsel som den agentiske vej: uden den arver
                    # korrektionen første pas' tekstsegment og round_key, og to
                    # flader bliver liggende i ét segment uden blokgrænse.
                    from core.services.visible_round_identity import (
                        begin_round as _begin_round,
                    )
                    _rf_start = _begin_round(run.run_id, _turn, 1)
                    if _rf_start:
                        yield _rf_start
                    import core.services.visible_followup as _vf_k
                    from core.services.run_trailing import RundeHale as _RundeHale
                    _rf_hale = _RundeHale()
                    _rf_hale.tilfoej_naeste(_rf_note)
                    # Samme som løkkens runde-start: _naeste rykker ind i
                    # _runde, saa noten faktisk er i det som_liste() sender.
                    _rf_hale.ny_runde()
                    _rf_bm = locals().get("base_messages")
                    if _rf_bm is None:
                        _rf_vi = await asyncio.to_thread(
                            _build_visible_input_with_scope,
                            tool_scope or "", run.user_message,
                            session_id=run.session_id, provider=run.provider,
                            model=run.model, caller_phase="post_tool",
                        )
                        from core.services.ollama_visible_prompt import (
                            serialize_ollama_chat_messages as _ser,
                        )
                        _rf_bm = _ser(_rf_vi)
                    _rf_exch = [_vf_k.ToolExchange(
                        text=visible_output_text, tool_calls=[], results=[])]
                    _rf_dele: list[str] = []
                    _rf_gen = _vf_k.stream_visible_followup(
                        provider=run.provider, model=run.model,
                        base_messages=_rf_bm,
                        trailing_messages=_rf_hale.som_liste(),
                        exchanges=_rf_exch,
                        tool_definitions=None,
                        round_index=0,
                        thinking_mode=_thinking_for_round(run, _rf_exch),
                        temperature=None, top_p=None, tool_choice=None,
                        run_id=run.run_id, session_id=run.session_id,
                        autonomous=run.autonomous,
                    )
                    for _rf_ev in _rf_gen:
                        if isinstance(_rf_ev, _vf_k.FollowupDelta):
                            if _rf_ev.delta:
                                _rf_dele.append(_rf_ev.delta)
                                _rf_safe, _rf_sur, _rf_deg = _gate_feed(_rf_ev.delta)
                                if _rf_safe:
                                    _turn.add_text(_rf_safe, _rf_deg)
                                    yield _sse("delta", {
                                        "type": "delta", "run_id": run.run_id,
                                        "delta": _rf_safe,
                                        **_surface_fields(_rf_sur, _rf_deg, _rf_safe),
                                    })
                        elif isinstance(_rf_ev, _vf_k.FollowupDone):
                            _rf_rest = "" if _rf_dele else str(_rf_ev.text or "")
                            if _rf_rest:
                                _rf_dele.append(_rf_rest)
                            _rf_rest, _rf_sur, _rf_deg = _gate_afslut(_rf_rest)
                            if _rf_rest:
                                _turn.add_text(_rf_rest, _rf_deg)
                                yield _sse("delta", {
                                    "type": "delta", "run_id": run.run_id,
                                    "delta": _rf_rest,
                                    **_surface_fields(_rf_sur, _rf_deg, _rf_rest),
                                })
                    _rf_tekst = "".join(_rf_dele).strip()
                    if _rf_tekst:
                        visible_output_text = _rf_tekst
                    await _note_render_outcome(
                        run, _turn, round_text=_rf_tekst,
                        released=set(_turn.render_surface_ids),
                    )
                    logger.warning(
                        "render-correction run_id=%s — verificeret renderfejl; "
                        "én korrektionsrunde (foerstegangssvar uden vaerktoej)",
                        run.run_id)
                else:
                    await _note_render_outcome(
                        run, _turn, round_text=visible_output_text,
                        released=set(_turn.render_surface_ids),
                    )
            except Exception:
                logger.warning("render-feedback fejlede", exc_info=True)
                # Scenarie 24: en fejl i selve korrektionsrunden efterlader
                # udfaldet ukendt (notitsen tilføjes ved terminal levering).
                try:
                    from core.services.flade_active_recovery import (
                        note_render_correction_failed as _rf_failed_fp,
                    )
                    _rf_failed_fp(run, _turn)
                except Exception:
                    pass

        from core.services.visible_run_cost import bogfoer_koerslens_omkostning
        bogfoer_koerslens_omkostning(
            run,
            input_tokens=total_input_tokens,
            output_tokens=total_output_tokens,
            cache_hit_tokens=total_cache_hit_tokens,
            cache_miss_tokens=total_cache_miss_tokens,
            cost_usd=total_cost_usd,
        )
        event_bus.publish(
            "cost.recorded",
            {
                "run_id": run.run_id,
                "lane": run.lane,
                "provider": run.provider,
                "model": run.model,
                "input_tokens": total_input_tokens,
                "output_tokens": total_output_tokens,
                "cost_usd": total_cost_usd,
                # 2026-05-22 (Claude): cache hit/miss now surfaced so we
                # can measure DeepSeek prompt-cache utilization. ratio =
                # cache_hit_tokens / input_tokens (0.0 = full miss, 1.0 = full hit).
                "cache_hit_tokens": total_cache_hit_tokens,
                "cache_miss_tokens": total_cache_miss_tokens,
            },
        )
        _was_completed_np = _outcome_state.status == "completed"
        from core.services.visible_runs_sections.delivery_settlement import (
            stream_terminal_delivery as _stream_terminal_delivery,
        )
        async for _deliv_frame in _stream_terminal_delivery(
            run,
            turn=_turn,
            outcome_state=_outcome_state,
            controller=controller,
            work_text=visible_output_text,
            reason="first-pass-work-closed",
            base_messages=locals().get("base_messages"),
            exchanges=None,
            tool_scope=tool_scope,
        ):
            yield _deliv_frame
        if _turn.delivery_status == 'completed' and _surface_identity_pilot:
            from core.services.flade_active_recovery import active_render_notice
            _notice = active_render_notice(run, _turn)
            if _notice:
                if _turn.delivery_source == 'declared':
                    _turn.add_text(_notice)
                _turn.delivery_text += _notice
                yield _sse('delta', {'type': 'delta', 'run_id': run.run_id,
                                   'phase': 'final_answer', 'delivery': 'terminal', 'delta': _notice})
        if _was_completed_np and _outcome_state.status in ("failed", "cancelled"):
            return
        if _turn.delivery_status == "completed" and _turn.delivery_text:
            visible_output_text = _turn.delivery_text
        finished_at = datetime.now(UTC).isoformat()
        if _outcome_state.status == "completed":
            event_bus.publish(
                "runtime.visible_run_completed",
                {
                    "run_id": run.run_id,
                    "lane": run.lane,
                    "provider": run.provider,
                    "model": run.model,
                    "status": "completed",
                    "started_at": controller.started_at,
                    "finished_at": finished_at,
                    "input_tokens": total_input_tokens,
                    "output_tokens": total_output_tokens,
                    "cost_usd": total_cost_usd,
                },
            )
        _update_visible_execution_trace(
            run,
            {
                "total_input_tokens": total_input_tokens,
                "total_output_tokens": total_output_tokens,
                "final_status": _outcome_state.status,
            },
        )
        from core.services.tool_client_projection import project_visible_trace
        yield _sse("trace", project_visible_trace(_visible_trace_payload(run)))
        yield _sse(
            "working_step",
            {
                "type": "working_step",
                "run_id": run.run_id,
                "action": "thinking",
                "detail": "Generation complete",
                "step": 0,
                "status": "done",
            },
        )
        # ── TruthGate v2 (pre-done, Fase 2) — evidens-baseret konfabulations-blok ──
        # Kører FØR persist+done så korrektionen er det der gemmes + scan_correction
        # når klienten. Flag-gated på EKSPLICIT 'truth_v2' (default OFF → deploy-sikker;
        # tændes via central_switches.set_enabled("nerve","truth_v2",True)). Ruttes
        # gennem Centralen → trace + live kill-switch ("nerve","truth"). Best-effort +
        # fail-open: enhver fejl (inkl. ubundet closure-var) → no-op, blokér aldrig
        # brugeren pga. en gate-fejl.
        try:
            from core.services import shared_cache as _sc_tv2
            _tv2_flag = _sc_tv2.get("flag:central.switch.nerve.truth_v2")
            if isinstance(_tv2_flag, dict) and _tv2_flag.get("enabled"):
                # _followup_exchanges/_collected_native_tool_calls kan være UBUNDET for
                # single-pass-svar (ingen agentic-loop) → guard begge, ellers kaster
                # ctx-bygningen NameError og hele hooken no-op'er stille.
                _tv2_fe: list = []
                try:
                    _tv2_fe = list(_followup_exchanges)  # type: ignore[has-type]
                except Exception:
                    _tv2_fe = []
                _tv2_ntc: list = []
                try:
                    _tv2_ntc = list(_collected_native_tool_calls)  # type: ignore[has-type]
                except Exception:
                    _tv2_ntc = []
                _tv2_names: list[str] = []
                for _tc in _tv2_ntc:
                    try:
                        _n = str((_tc.get("function") or {}).get("name") or _tc.get("name") or "")
                        if _n:
                            _tv2_names.append(_n)
                    except Exception:
                        pass
                for _ex in _tv2_fe:
                    for _tc in (getattr(_ex, "tool_calls", None) or []):
                        try:
                            _n = str((_tc.get("function") or {}).get("name") or _tc.get("name") or "")
                            if _n:
                                _tv2_names.append(_n)
                        except Exception:
                            pass
                from core.services.central_core import central as _central_tv2
                from core.services.truth_gate_v2 import truth_gate_v2 as _tg2
                _tv2 = _central_tv2().decide("truth", {
                    "text": visible_output_text,
                    "executed_tool_names": _tv2_names,
                    "followup_exchanges": _tv2_fe,
                    "run_id": run.run_id,
                    "session_id": getattr(run, "session_id", "") or "",
                }, _tg2, cluster="truth")
                _tv2_corr = (_tv2.evidence or {}).get("corrected_text") if _tv2.evidence else None
                if _tv2.decision.value in ("red", "yellow") and _tv2_corr:
                    logger.warning(
                        "TruthGate v2: %s (%s) run_id=%s — konfabulation %s",
                        _tv2.decision.value.upper(),
                        (_tv2.evidence or {}).get("severity"), run.run_id,
                        "blokeret" if _tv2.decision.value == "red" else "markeret",
                    )
                    visible_output_text = _tv2_corr
                    yield _sse("scan_correction", {
                        "type": "scan_correction", "run_id": run.run_id, "corrected": _tv2_corr,
                    })
        except Exception as _tv2_exc:
            logger.warning("TruthGate v2 hook fejlede run_id=%s: %s",
                           getattr(run, "run_id", "?"), _tv2_exc)

        # ── Tavs cut-off-vagt (2026-07-04) — NON-AGENTISK/first-pass-gren ───────
        # SURVIVAL-SPAM-RODEN (Bjørn: "survival besked KONSTANT uanset provider"):
        # den agentiske gren har siden 23. jun haft en honest empty-cutoff-note
        # (~linje 3796), men DENNE gren (single-pass / kun-tekst-svar UDEN native
        # tool-calls) havde ingen. Når first-pass kom tom tilbage (kimi-k2 ~30%,
        # deepseek-v4-flash ~20%, glm-5.2 ~50% — HTTP 200, 0 tokens, ingen
        # streamede bytes at redde) faldt visible_output_text tom → ingen persist
        # → 'completed'+tom preview → _guarantee_visible_outcome fyrede den
        # dramatiske OVERLEVELSES-stemme på HVER ordinær tom tur. Survival-voicen
        # er til ægte substrat-død, ikke en model-quirk. Her: samme rolige, ærlige
        # note som den agentiske gren, persisteret som assistant → sidste besked ER
        # assistant → _guarantee_visible_outcome springer over → survival reserveret
        # til reel katastrofe. Nerven fyrer så vi ser den ægte tom-rate pr. provider.
        _np_answer = str(visible_output_text or "").strip()
        if _np_answer in ("[tool calls only]", "[Completed]", "[tool calls only]."):
            _np_answer = ""
        if not _np_answer and _outcome_state.status == "completed" and not run.autonomous:
            try:
                from core.services import followup_observer as _fu_np
                _fu_np.note_empty_completion(
                    run.run_id, provider=run.provider, model=run.model,
                    session_id=run.session_id or "", path="non_agentic_block")
            except Exception:
                pass
            # KORRELATION: tag tom-completion med loop-lag (klynger cutoffs ved sultning?).
            try:
                from core.services.central_loop_lag import recent_peak_ms as _lag_np
                from core.services.central_core import central as _c_np
                _c_np().observe({
                    "cluster": "stream", "nerve": "cutoff_at_loop_lag",
                    "run_id": str(run.run_id or ""), "provider": str(run.provider or ""),
                    "model": str(run.model or ""), "path": "non_agentic_block",
                    "loop_lag_peak_ms": round(_lag_np(10.0), 1),
                })
            except Exception:
                pass
            _np_note = (
                "Jeg fik ikke formuleret et svar den gang — spørg mig gerne igen.")
            yield _sse("delta", {
                "type": "delta", "run_id": run.run_id, "delta": _np_note,
            })
            visible_output_text = _np_note

        # Persist the assistant message BEFORE sending done so that the
        # frontend's loadSession() call immediately after done finds the
        # message in the DB (avoids the "message disappears" race condition).
        if visible_output_text:
            # 24/10-2026 (målt): guarden sad KUN i anden/tredje-pass-grenene
            # (linje 5583-5600). Førstepas-vejen — den almindelige — gik uden om,
            # så otte skæve comparison-rækker i besked 220356 og 220381 blev
            # persisteret uden padding. Målt i DB: 6 blokke siden 20:20, 8
            # mismatch, 0 normaliseringer. Guarden hører på den FÆLLES udgang,
            # før teksten både observeres og gemmes — ikke på én gren.
            #
            # 25/10-2026 (Bjørn): «hvis formatet ikke er korrekt, afvises den
            # inden den vises og du kan korrigere … det er præcis sådan nogen
            # fejl en bruger ikke må opleve.» Rækkefølgen var forkert: guarden
            # kunne kun degradere, fordi den kørte efter svaret var formuleret.
            # Nu spørges den FØRST hvad der er galt, og modellen får ÉN runde
            # til at rette fladen. Kan den ikke, degraderes den som før.
            try:
                from core.services.jarvis_ui_guard import (
                    fejl_i_flader as _fejl_i_flader,
                    normalisér as _normalisér_flader,
                )
                _flade_fejl = _fejl_i_flader(visible_output_text)
                if _flade_fejl:
                    from core.services.flade_korrektion import (
                        korriger_flader as _korriger_flader,
                    )
                    from core.services.visible_followup import (
                        stream_visible_followup as _stream_followup,
                    )
                    _rettet = _korriger_flader(
                        visible_output_text,
                        _flade_fejl,
                        stream_followup=_stream_followup,
                        provider=str(run.provider or ""),
                        model=str(run.model or ""),
                        base_messages=locals().get("base_messages") or [],
                        run_id=str(run.run_id or ""),
                        session_id=str(run.session_id or ""),
                    )
                    if _rettet != visible_output_text:
                        visible_output_text = _rettet
                        yield _sse("scan_correction", {
                            "type": "scan_correction",
                            "run_id": run.run_id,
                            "corrected": _rettet,
                        })
                # 25/10-2026: normaliseringen rettede teksten og gemte den —
                # men sendte INTET til skærmen. Målt: DB'en kunne være korrekt
                # mens brugeren så rå kode, fordi deltas allerede var streamet.
                # Rettes der noget her, skal skærmen have besked, ellers er
                # reparationen kun halv.
                _flade_foer = visible_output_text
                visible_output_text = _normalisér_flader(
                    visible_output_text, run_id=str(run.run_id or ""),
                )
                # 25/10-2026: samme hegn-reparation som den agentiske gren.
                # Den kørte først kun når `fejl_i_flader` havde fundet en fejl —
                # men en bar `jarvis-ui {…}` uden hegn er ikke en JSON-fejl, så
                # den blev aldrig set her. Mekanisk og gratis: sæt hegnet.
                from core.services.flade_korrektion import (
                    _mekanisk_reparation as _hegn_mekanisk,
                )
                visible_output_text = _hegn_mekanisk(visible_output_text)
                # 4/11-2026 (Bjørn, tredje gang): «anden linje i din sidste
                # besked burde være nyt linje efter den fede headline ?» —
                # pseudo-overskriften `**🪶 Overskrift.** Brødtekst` nåede
                # brugeren i HVERT primært svar, fordi prosa_struktur_guard
                # kun blev kaldt i _finalize_second_pass_visible_text, og
                # second pass er `skipped` for langt de fleste runs.
                # Rettelsen er deterministisk og gratis: et linjeskift, ingen
                # model, ingen tokens, ingen ekstra pas. Den sidder HER fordi
                # dette er den fælles udgang — samme sted som flade-guarden
                # blev flyttet til 24/10 efter præcis samme fejlform.
                # Diskriminatoren er testet i tests/test_pseudo_overskrift_break.py
                # i BEGGE retninger: former der skal rettes, og korrekt tekst
                # der skal passere urørt. Fail-open.
                try:
                    from core.services.prosa_struktur_guard import (
                        ret_pseudo_overskrift as _ret_pseudo_overskrift,
                    )
                    _pseudo_foer = visible_output_text
                    visible_output_text = _ret_pseudo_overskrift(visible_output_text)
                    if visible_output_text != _pseudo_foer:
                        yield _sse("scan_correction", {
                            "type": "scan_correction",
                            "run_id": run.run_id,
                            "corrected": visible_output_text,
                        })
                except Exception:  # fail-open: formatering maa aldrig koste et svar
                    pass
                # FLADE-REPAIR (side-41673c3b7e, flyttet her 4/12): guarden SÅ
                # en tabel eller talmur uden flade og gemte kun en linje til
                # næste tur. Nu tilføjes højst én flade — teksten omskrives
                # aldrig, indholdet kopieres ordret, og den er fail-open.
                # Den sidder HER fordi dette er den fælles udgang: samme sted
                # pseudo-overskriften og flade-guarden blev flyttet til.
                try:
                    from core.services.flade_repair import (
                        reparer_flade as _reparer_flade,
                    )
                    # Tom scope → fald tilbage til contextvar'en (samme kilde
                    # som `_finalize_second_pass_visible_text` brugte), så
                    # repairen ikke dør på et felt der ikke blev sat.
                    _rep_scope = str(
                        getattr(run, "tool_scope", "") or ""
                    ).strip().lower()
                    visible_output_text = _reparer_flade(
                        visible_output_text, scope=_rep_scope or None,
                    )
                except Exception:  # fail-open: repair maa aldrig koste et svar
                    pass
                if visible_output_text != _flade_foer:
                    yield _sse("scan_correction", {
                        "type": "scan_correction",
                        "run_id": run.run_id,
                        "corrected": visible_output_text,
                    })
            except Exception:  # fail-open: en fejl i normaliseringen må ikke koste svaret — teksten sendes da uændret
                pass
            try:
                from core.services.prompt_section_impact import observe_last_prompt_answer_impact
                observe_last_prompt_answer_impact(
                    session_id=str(run.session_id or ""),
                    run_id=str(run.run_id or ""),
                    answer_text=visible_output_text,
                )
            except Exception:
                pass
            try:
                _persist_session_assistant_message(
                    run, visible_output_text,
                    reasoning_content=str(locals().get("_persist_reasoning", "") or ""),
                    blocks=_turn.build_blocks(visible_output_text) or None,
                )
            except Exception as _persist_exc2:
                # H5: svaret er vist live, men gemmes ikke → væk ved reload.
                _observe_persist_failed(run, _persist_exc2)
        _outcome_state.reach_finalization()
        yield _sse(
            "done",
            {
                "type": "done",
                "run_id": run.run_id,
                "status": _outcome_state.status,
                "input_tokens": total_input_tokens,
                "output_tokens": total_output_tokens,
                "total_tokens": total_input_tokens + total_output_tokens,
            },
        )
    except Exception as _outer_exc:
        # Catch any unhandled exception from tool execution or second-pass streaming
        # and send a proper failed SSE so the browser gets a clean error instead of
        # an abrupt connection close ("Error in input stream").
        import logging as _outer_log
        _outer_log.getLogger("uvicorn.error").error(
            "visible-run unhandled exception: %s", _outer_exc, exc_info=True
        )
        _outer_error = str(_outer_exc) or "unexpected-run-error"
        # DURABEL FØRST (opgave 3). En undtagelse her efterlod intet i
        # journalen: arbejdet var gjort, værktøjerne kørt, og turen lukkede som
        # `failed` uden at nogen kunne genoptage den. Klassen er RUNTIME —
        # hverken udbyderen eller processen svigtede, koden gjorde.
        try:
            from core.services.visible_run_recovery_coordinator import FailureClass as _FK
            from core.services.visible_run_segment_settlement import settle_segment_exit as _settle
            _exc_settle = _settle(
                run_id=run.run_id, session_id=run.session_id,
                exit_reason=f"runtime-{type(_outer_exc).__name__}",
                final_text=visible_output_text or "",
                summary=_outer_error[:200],
                failure_class=_FK.RUNTIME,
            )
            if _exc_settle.event_name:
                _exc_settle.event_payload["run_id"] = run.run_id
                yield _sse(_exc_settle.event_name, _exc_settle.event_payload)
        except Exception:
            logger.warning("kunne ikke gøre undtagelsen durabel for %s", run.run_id,
                           exc_info=True)
        _outcome_state.mark("failed", finalized=False)  # ellers overskriver _post_process (finally) med "completed"+tom → falsk survival
        _outcome_state.set_error(_outer_error)
        set_last_visible_run_outcome(run, status="failed", error=_outer_error)
        # Laer af den. Laeringssignalerne koerer laengere oppe (linje ~5045) og
        # ser kun `_outcome_state.error`, som paa det tidspunkt endnu er tom for et
        # run der fejler HER — derfor naaede 250 «failed»-runs aldrig frem, og
        # lessons stod paa 4 raekker efter 17.609 runs. Maalt 7/9-2026.
        try:
            from core.services.visible_runs_learning_signals import er_brugerafbrydelse
            if not er_brugerafbrydelse(_outer_error):
                from core.services.lessons import record_tool_error
                record_tool_error(
                    tool_name="run",
                    error_text=str(_outer_error),
                    context=str(getattr(run, "user_message", "") or "")[:80],
                )
        except Exception:
            pass
        for _fail_chunk in _fail_visible_run(run, _outer_error, partial_text=visible_output_text):
            yield _fail_chunk
        unregister_visible_run(run.run_id)
        return
    finally:
        # Post-processing in finally: status update, candidate tracking, cleanup.
        # Message persistence now happens synchronously before done (above).
        import threading

        # 2026-06-11 (fix D): Discord-heartbeat-watchdoggen blev fjernet
        # 26/9-2026 sammen med sine tekst-linjer — typing-indikatoren bærer
        # livstegnet nu, og den slukkes af _send_outbound_loop når svaret
        # sendes. Der er derfor ingen zombie-task at annullere her.

        # 2026-05-16 fix: unregister FIRST, synchronously. Earlier version let
        # post_process-thread (daemon=True) be responsible for clearing
        # active-run state. If api was restarted while thread waited,
        # unregister was never called → active state stuck → new messages
        # were routed as "midway nudges" and yielded nothing. Bjørn saw it
        # as "No response content returned". Guarantee: unregister happens
        # synchronously before we yield control to post-processing.
        unregister_visible_run(run.run_id)

        # TUREN ER LUKKET (11/11-2026). Bjørn: «en tur skal afsluttes helt før
        # et wakeup kan begyndes». `unregister_visible_run` rydder aktiv-slot'en
        # med det samme, men det sidste frame er ikke nødvendigvis nået
        # klienten, og `mark_completed` kører i en daemon-tråd bagefter. Uden
        # denne kvittering startede en wakeup i det vindue, og dens tekst blev
        # hængende i den forrige turs besked.
        #
        # Her og ikke på fejl-stien: `finally` er det ENESTE sted hver kørsel
        # passerer — succes, fejl, GeneratorExit og CancelledError inklusive.
        # Maalt 11/11: laa den kun paa fejl-stien, blev den aldrig skrevet paa
        # den vej Bjørn faktisk ser (den normale afslutning).
        try:
            mark_turn_closed(str(run.session_id or ""), str(run.run_id or ""))
        except Exception:  # self-safe: en manglende kvittering maa ikke vaelte turen — vagten falder saa tilbage til journalen
            pass

        # Path B (local_tool_exec): fail any tool_calls still awaiting a client result
        # so a dropped SSE / client disconnect can't leave the broker holding pending
        # entries (and a resumed run unblocks with a typed error, never a hang).
        try:
            if getattr(run, "local_tool_exec", False) and getattr(run, "session_id", ""):
                from core.services import local_tool_broker as _ltb_cancel
                _ltb_cancel.cancel_session(run.session_id)
        except Exception:
            pass

        # ── RUNTIME-CUTOFF-ROD-FIX (Bjørn 4. jul) ──────────────────────────────
        # Nåede vi finally UDEN at have passeret et done-yield MEN status er
        # stadig default'ens 'completed'? Så blev runnet AFBRUDT midt-flugt
        # (GeneratorExit ved klient-drop, CancelledError, eller en BaseException
        # `except Exception` ikke fanger). En sådan run er IKKE completed — den
        # er interrupted. Ellers fyrer _post_process' completed+tom-checkpoint
        # survival-stemmen på en halv run.
        #
        # Selve reglen bor nu i `visible_run_outcome_state.downgrade_if_abandoned`
        # med sine egne tests. Downgrade FØR _post_process-tråden læser status.
        import sys as _sys_exc
        _abort_exc = _sys_exc.exc_info()[0]
        _abort_kind = _abort_exc.__name__ if _abort_exc else "none-clean-exit"

        # Fase 2, skygge: siger den nye afregnings-kontrakt det SAMME som koden
        # der har kørt i produktion?
        #
        # HER, i finally, og ikke ved et af de ti terminale punkter: kaldet sad
        # først inde i værktøjs-grenen og målte derfor kun kørsler med
        # værktøjskald — et almindeligt tekstsvar nåede det aldrig. Dette er det
        # ENE sted hver eneste kørsel passerer, uanset hvordan den endte.
        #
        # Nedgraderingen FØRST, så skyggen ser den ENDELIGE beslutning og ikke
        # den optimistiske standard.
        _blev_nedgraderet = _outcome_state.downgrade_if_abandoned(_abort_kind)

        try:
            from core.services.settlement_shadow import observe as _obs_settle
            _obs_settle(
                run_id=str(run.run_id or ""),
                legacy_status=_outcome_state.status,
                legacy_error=_outcome_state.error,
                text=visible_output_text or "",
                emitted_prefix=visible_output_text or "",
                cancelled=_outcome_state.status == "cancelled",
                # `failed_terminal` er også «det gik i stykker» — et segment der
                # stoppede før tid og ikke har flere genoptagelser tilbage.
                transport_error=_outcome_state.status in ("failed", "failed_terminal"),
            )
        except Exception:
            pass

        if _blev_nedgraderet:
            # Forladt: hverken en normal afslutning eller en undtagelse vi så.
            # Processen forsvandt under turen, og det er PROCESS-klassen.
            try:
                from core.services.visible_run_recovery_coordinator import FailureClass as _FKp
                from core.services.visible_run_segment_settlement import settle_segment_exit as _settle_p
                _settle_p(
                    run_id=run.run_id, session_id=run.session_id,
                    exit_reason=f"runtime-abandoned:{_abort_kind}",
                    final_text=visible_output_text or "",
                    summary=f"forladt: {_abort_kind}",
                    failure_class=_FKp.PROCESS,
                )
            except Exception:
                logger.warning("kunne ikke gøre den forladte kørsel durabel for %s",
                               run.run_id, exc_info=True)
            # Udskilt til `visible_run_abandonment` (Boy Scout, 7.291 linjer),
            # foer K6 lagde broens opgivelse ind samme sted. De ting dér svarer
            # alle paa: runnet naaede aldrig sin beslutning — hvad skal saa
            # vaere sandt bagefter?
            from core.services.visible_run_abandonment import report_abandoned_run
            report_abandoned_run(run, abort_kind=_abort_kind,
                                 run_stage=_run_stage,
                                 visible_len=len(visible_output_text or ""))
            # Den rolige besked bliver her: den bruger to modul-lokale hjaelpere
            # og er ikke en observation.
            try:
                if run.session_id and not run.autonomous and _session_last_role(run.session_id) != "assistant":
                    from core.services.interruption_notice import (
                        INTERRUPTION_NOTICE,
                    )
                    _persist_session_assistant_message(run, INTERRUPTION_NOTICE)
            except Exception:
                pass

        def _post_process() -> None:
            # KRITISK (2026-06-21): _post_process reassigner visible_output_text i
            # gate-blokkene nedenfor (block-now/fact_gate/diagnosis). Uden nonlocal
            # gør det visible_output_text til en LOKAL i hele funktionen → det første
            # read (text_preview nedenfor) kastede UnboundLocalError → den ydre except
            # slugte det → HELE post-output-blokken (response_style/memory/claim/fact/
            # diagnosis) døde stille. Samme June-14-commit som generator-yield-bug'en.
            nonlocal visible_output_text
            try:
                set_last_visible_run_outcome(
                    run,
                    status=_outcome_state.status,
                    error=_outcome_state.error,
                    text_preview=_vpc.preview_til_skrivning(visible_output_text, _preview_text),
                )
                # Harness Part 1 (earned model-trust): record this run's outcome. Degeneration =
                # a loop-spin flag OR a failed/interrupted/cancelled terminal status (which covers
                # empty-completion/cutoff). Self-safe; NEVER affects the run. A clean streak earns the
                # model 'strong'; one degeneration reverts it to 'weak'.
                try:
                    _run_trust.record(getattr(run, "model", "") or "", status=_outcome_state.status)
                except Exception:
                    pass
                # A/B-armen (28/10-2026): UDFALDET FINDES FØRST HER. Prompt-bygningen
                # kunne ikke sende det — den sker før turen. Self-safe; rører ikke run'et.
                try:
                    from core.services import central_prompt_explore as _cpe
                    _cpe.record_turn_outcome(_outcome_state.status)
                except Exception:  # self-safe: A/B-maaling maa ikke vaelte finalize
                    pass
                _track_runtime_candidates(run, visible_output_text)
                # ── Lag 1: record response_style choice ─────
                # Only record for runs with a user present — autonomous
                # heartbeat-triggered runs never get a user reply, so
                # they can't be scored and would just pile up in the
                # pending bucket (2026-06-08 fix).
                if not getattr(run, "autonomous", False):
                    try:
                        from core.runtime.db_credit_assignment import record_choice as _rc_rs
                        _resp_len = len(visible_output_text or "")
                        _has_code = "```" in (visible_output_text or "")
                        if _has_code:
                            _style = "technical"
                        elif _resp_len < 300:
                            _style = "short_direct"
                        else:
                            _style = "elaborate"
                        _rc_rs(
                            kind="response_style",
                            title=f"Response style ({_style}, {_resp_len}ch)",
                            options=["short_direct", "elaborate", "technical"],
                            decision=_style,
                            why=f"len={_resp_len}, has_code={_has_code}",
                        )
                    except Exception:
                        pass

                _run_memory_postprocess(run, visible_output_text)
                # 2026-05-17: detector + auto-continuation.
                # Jarvis often stops at natural pause-points
                # ("lad mig først se...") without continuing. Detector
                # scans output for pause-patterns; on match it spawns
                # an autonomous-run that wakes him again with context.
                _maybe_trigger_continuation(run, visible_output_text)
                # Bjørn-gate (16. jun 2026, udkoblet 13/11-2026 — side-02afb491ea):
                # løfte-registrering køres UAFHÆNGIGT af continuation-spawning,
                # så cooldown og spørgsmåls-guarden ikke afgør om et løfte huskes.
                _record_promise_from_run(run, visible_output_text)

                # ── TruthGate C4 (2026-06-22) ─────────────────────────────
                # De gamle post-done effekt-gates (claim-block/fact_gate/diagnosis)
                # er FJERNET her: TruthGate v2 (pre-done, ~linje 3390) gør hele
                # enforcement ÉN gang FØR done. Detektions-logikken lever videre via
                # central().decide nedenfor (gate_truth = claim+fact+diagnosis-adaptere
                # → ÉT observabilitets-Verdict). C2 (flag-gating) → C4 (fjern kode).
                #
                # _executed_tool_names fodrer central().decide-observabiliteten.
                # Byg den robust — _followup_exchanges kan være ubundet for
                # single-pass-svar.
                _executed_tool_names: list[str] = []
                try:
                    for _ex in _followup_exchanges:
                        for _tc in (getattr(_ex, "tool_calls", None) or []):
                            _name = str(
                                (_tc.get("function") or {}).get("name")
                                or _tc.get("name") or ""
                            )
                            if _name:
                                _executed_tool_names.append(_name)
                except Exception:
                    _executed_tool_names = []

            except Exception:
                # 2026-06-21: denne ydre except slugte FØR stille (pass) → enhver
                # tidlig fejl (fx en closure-variabel ubundet for single-pass-runs)
                # dræbte response_style + memory + claim-detektion usynligt. Log nu.
                logger.warning(
                    "_post_process post-output-blok fejlede run_id=%s",
                    getattr(run, "run_id", "?"), exc_info=True,
                )

            # ── Truth-cluster → Den Intelligente Central ──────────────────────
            # Rut den samlede sandheds-beslutning (claim+fact+diagnosis via truth_gate)
            # gennem Centralens decide-ansigt: ÉT struktureret trace-spor pr. run_id +
            # live kill-switch + circuit-breaker. REN OBSERVABILITET — det ENESTE
            # post-done truth-spor efter C4 (enforcement gøres pre-done af v2,
            # ~linje 3390). Detektions-logikken (claim_scanner/fact_gate/diagnosis)
            # lever videre HER som gate_truth-adaptere. Best-effort.
            try:
                from core.services.central_core import central as _central_truth
                from core.services.gate_truth import truth_gate as _truth_gate_fn
                _central_truth().decide(
                    "truth",
                    {
                        "text": visible_output_text,
                        "tool_names": list(_executed_tool_names or []),
                        "tools_used": list(_executed_tool_names or []),
                        "run_id": run.run_id,
                        "session_id": getattr(run, "session_id", "") or "",
                    },
                    _truth_gate_fn,
                    cluster="truth",
                )
            except Exception:
                pass

            # Track 2 SHADOW (2026-07-06): de 5 sovende post_output-gates
            # (commit/loop/proactivity/review + fact_gate_adapter) vækkes i SKYGGE.
            # SAMME ctx som truth-decide ovenfor. HÅRDT INVARIANT: ren observabilitet —
            # decide traced/observer'er, resultatet BRUGES ALDRIG til at blokere turen.
            # Helper er self-safe (returnerer None, kaster aldrig); wrappet i try/except
            # så det umuligt kan påvirke run-loopet. Bag flag gate_kernel.shadow (default ON).
            try:
                from core.services.gate_shadow import run_post_output_shadow as _run_shadow_gates
                try:
                    from core.identity.workspace_context import current_user_id as _cuid
                    _shadow_uid = _cuid() or ""
                except Exception:
                    _shadow_uid = ""
                _run_shadow_gates({
                    "text": visible_output_text,
                    "tool_names": list(_executed_tool_names or []),
                    "tools_used": list(_executed_tool_names or []),
                    "run_id": run.run_id,
                    "session_id": getattr(run, "session_id", "") or "",
                    "current_user_id": _shadow_uid,   # privacy_gate: cross-user-lækage-tjek
                })
            except Exception:
                pass

            # Persistér denne runs governance-verdicts NU (6. jul). KRITISK: visible runs
            # eksekverer i api-processen (JARVIS_ENABLE_RUNTIME_SERVICES=0) hvor cadence-
            # flushen IKKE kører → truth/shadow-verdicts ville ellers sidde fast i api'ens
            # in-memory _ACC og aldrig lande i DB. Flush ved run-slut = 1 batchet DB-skriv
            # pr. run (~negligibelt), uafhængigt af hvilken proces der kørte turen. Cadence-
            # flushen i runtime forbliver backstop for runtime-lokale decides. Selv-sikker.
            try:
                from core.services import gate_verdict_ledger as _gvl
                _gvl.flush()
            except Exception:
                pass

            # C4 (2026-06-22): de gamle post-done effekt-gates (fact_gate +
            # diagnosis + claim-block) er FJERNET her — enforcement gøres pre-done
            # af TruthGate v2. Detektorerne lever videre via central().decide ovenfor.

        # 2026-05-22 (Claude): post-process MUST run even when
        # visible_output_text is empty. Originally guarded by
        # `if visible_output_text:` which meant a run that ended after
        # tool-calls with no final text skipped:
        #   1. set_last_visible_run_outcome — text_preview never updated
        #   2. _run_memory_postprocess — consolidation lost
        #   3. _maybe_trigger_continuation — auto-wakeup never fired
        # That's the root cause of "Jarvis silently completes a run
        # without delivering anything" — verified via run autonomous-
        # 141add33d9 (30 tool calls, 20 agentic rounds, text_preview
        # blank). Removing the guard runs the post-process pipeline
        # for every completed run; the individual functions already
        # handle empty text gracefully (most early-return on falsy
        # input).
        # ── KRITISK guard (2026-06-21) ────────────────────────────────────
        # _post_process MÅ ikke stille blive en generator. Hvis nogen tilføjer
        # et `yield` i kroppen, gør Python den til en generator-FUNKTION, og
        # Thread(target=_post_process) ville bare skabe et generator-OBJEKT uden
        # at køre kroppen → HELE post-process-pipelinen (memory, continuation,
        # fact_gate, diagnosis, fabrikations-nudge) dør STILLE. Det skete
        # 2026-06-14→06-21. Guard: opdag det, log CRITICAL, og drain alligevel
        # så pipelinen kører. (Yields i en post-done-tråd kan aldrig nå klienten
        # — brug event_bus/run-follow i stedet. Real-time-blok = pre-done.)
        import inspect as _inspect_pp
        if _inspect_pp.isgeneratorfunction(_post_process):
            logger.critical(
                "_post_process er en generator (yield i kroppen?) — drainer så "
                "pipelinen kører; FJERN yield'en og brug event_bus. run_id=%s",
                run.run_id,
            )

            def _drain_post_process() -> None:
                try:
                    for _ in _post_process():
                        pass
                except Exception:
                    logger.exception("_post_process drain fejlede")

            threading.Thread(target=_drain_post_process, daemon=True).start()
        else:
            threading.Thread(target=_post_process, daemon=True).start()

        # LIFECYCLE-FINALISERING (2026-08-20). FØR blev cold_floor kun rykket
        # inde i den agentiske followup-gren (~4574), men et run kan afsluttes
        # ad mindst otte veje — den simple gren, afbrud og fire fejlstier.
        # Alle dem lod floor'en stå stille. Målt: floor frøs kl. 18:05 mens
        # otte afsluttede runs passerede uden at flytte den; et manuelt kald
        # gav straks 104207 → 104311 = 61 tool-results fra warm til cold og
        # 3.641 tokens sparet i HVER efterfølgende prompt.
        # Denne finally-blok er den eneste sti alle runs garanteret når.
        # evaluate_and_advance er idempotent, så det gamle kald er harmløst.
        try:
            _finalize_run(run.session_id, status=_outcome_state.status)
        except Exception:
            pass

        # Phase 5: resolve the durable in-flight record. Recovering/interrupted
        # work remains resumable across a process gap; terminal outcomes clear it.
        try:
            _finalize_in_flight(
                run_id=run.run_id,
                session_id=run.session_id,
                status=_outcome_state.status,
                error=_outcome_state.error,
            )
        except Exception:
            # FOER: `pass`. Fem ture efterlod deres in-flight-post urort, og
            # denne linje slugte hvorfor. Uden den kunne ingen skelne «blokken
            # koerte ikke» fra «blokken kastede» — og nedluknings-sweepen
            # stemplede saa posterne med en grund der var falsk om dem.
            logger.warning("kunne ikke rydde in-flight-posten for run=%s session=%s",
                           getattr(run, "run_id", "?"),
                           getattr(run, "session_id", "?"), exc_info=True)


# Boy Scout-udtrækning (2026-06-30): stream-observabilitets-nerverne bor nu i
# visible_runs_sections.stream_observers (én testbar enhed). Re-eksporteret her
# som de gamle navne så call-sites/monkeypatches ikke knækker.
from core.services.visible_runs_sections.stream_observers import (  # noqa: E402
    observe_persist_failed as _observe_persist_failed,
    observe_streamed_text_recovered as _observe_streamed_text_recovered,
)


# Memory/continuity post-processing — udskilt til core/services/visible_runs_memory.py
# (Boy Scout 2026-07-07). Re-eksporteret i BUNDEN af filen så bare kald i
# _stream_visible_run + test-monkeypatches fortsat virker.
#
# Per-tur cognitive/candidate-tracking (_track_step_failed / _track_runtime_candidates)
# — udskilt til core/services/visible_runs_cognitive.py (Boy Scout 2026-07-07).
# Re-eksporteret i BUNDEN. De ~61 track_*-funktioner refereres dér via _vr.X så
# test-monkeypatches på visible_runs.track_xxx ses på kald-tidspunkt.


# Capability markup functions — udskilt til core/services/prompt_sections/capability_markup.py
from core.services.prompt_sections.capability_markup import (  # noqa: E402
    _CapabilityMarkupBuffer,
    _capability_call_state,
    _extract_capability_call,
    _extract_content_after_capability_tag,
    _parse_capability_attrs,
    _parse_capability_call_markup,
    _strip_capability_markup,
    _strip_tool_call_text_markup,
    _try_match_tool_text_markup,
    _visible_text_without_capability_markup,
)
from core.services.visible_first_pass_output import FirstPassOutputFilter  # noqa: E402



_MAX_CAPABILITIES_PER_TURN = 5


def _native_tool_calls_to_capabilities(tool_calls: list[dict]) -> list[dict]:
    """Convert Ollama native tool_calls to capability-plan entries (legacy compat)."""
    from core.tools.workspace_capabilities import resolve_tool_call_to_capability

    caps: list[dict] = []
    for tc in tool_calls[:_MAX_CAPABILITIES_PER_TURN]:
        fn = tc.get("function") or {}
        name = str(fn.get("name") or "")
        arguments = fn.get("arguments") or {}
        # OpenAI-compat providers (Copilot, OpenCode, Groq, ...) serialize
        # tool_call arguments as a JSON string per the OpenAI wire spec.
        # Downstream executors expect a dict, so parse once here.
        if isinstance(arguments, str):
            try:
                arguments = json.loads(arguments) if arguments.strip() else {}
            except (ValueError, TypeError):
                arguments = {}
        if not isinstance(arguments, dict):
            arguments = {}
        if not name:
            continue
        resolved = resolve_tool_call_to_capability(name, arguments)
        capability_id = resolved.get("capability_id") or ""
        if not capability_id:
            continue
        cap_args: dict[str, str] = {}
        if resolved.get("command_text"):
            cap_args["command_text"] = str(resolved["command_text"])
        if resolved.get("target_path"):
            cap_args["target_path"] = str(resolved["target_path"])
        if resolved.get("write_content"):
            cap_args["write_content"] = str(resolved["write_content"])
        caps.append({
            "capability_id": capability_id,
            "arguments": cap_args,
            "source": "native-tool-call",
            "tool_name": name,
        })
    return caps


# _execute_simple_tool_calls extracted to core/services/simple_tool_executor.py
# (Boy-Scout, 2026-07-08). Re-exported for backward compatibility — existing
# callers (`_ctx_for_agentic_exec.run(_execute_simple_tool_calls, ...)`) and the
# tests importing it from visible_runs keep working unchanged. The extracted
# module imports visible_runs lazily (inside the function), so this module-level
# import does not create a cycle.
from core.services.simple_tool_executor import _execute_simple_tool_calls  # noqa: E402,F401
# Path B (local_tool_exec) executor — same 5-key result shape, but waits on the
# local_tool_broker for the client's result instead of running the tool server-side.
from core.services.simple_tool_executor import _execute_local_tool_calls  # noqa: E402,F401
# Shared announce→execute→heartbeat pump (Boy-Scout extraction 2026-07-19). Imported
# at module level; visible_tool_exec imports THIS module lazily → no cycle.
from core.services import visible_followup_recovery as _recovery  # noqa: E402
from core.services.visible_tool_exec import run_tool_batch  # noqa: E402,F401
from core.services.visible_first_pass_results import (  # noqa: E402,F401
    publish_first_pass_results,
    surface_tool_result,
)


# Grounded capability follow-up er flyttet til
# core/services/grounded_capability_followup.py (Boy-Scout 2026-09-07, filen var
# 7.352 linjer). Re-eksporteret her, så eksisterende kaldere og tests der
# importerer dem fra visible_runs virker uændret.
from core.services.grounded_capability_followup import (  # noqa: E402,F401
    _build_grounded_capability_followup_message,
    _build_grounded_multi_capability_followup_message,
    _is_code_analysis_request,
    _is_memory_commit_request,
    _run_grounded_capability_followup,
    _run_grounded_multi_capability_followup,
)




def _finalize_second_pass_visible_text(text: str, *, fallback: str) -> str:
    plan = _extract_capability_plan(text)
    cleaned = _visible_text_without_capability_markup(
        text,
        had_markup=bool(plan["had_markup"]),
    )
    # PROVIDER-FEJL-VAGT (30-08-2026). En udbyders fejlbesked må aldrig stå som
    # Jarvis' svar. Set live: aihubmix' kvote-afvisning ("Sorry, to prevent abuse
    # of free resources … /topup") blev gemt som assistent-besked, og kørslen
    # talte som `completed`. Samme princip som PresentationInvariantError — dét
    # værn fanger INTERNE artefakter, dette fanger FREMMED tekst. Fail-open:
    # enhver tvivl eller fejl → uændret adfærd.
    # JARVIS-UI-NORMALISERING (24/10-2026). Målt tre gange på én aften: en
    # ``jarvis-ui``-blok fejlede i chatview, og årsagen var MIN tekst, ikke
    # rendereren. To former: (a) JSON skrevet på samme linje som fence-markøren,
    # så hele JSON'en bliver en del af info-stringen og sproget ikke genkendes;
    # (b) en entydig JSON-fejl som ``],"}"``. Begge normaliseres her, FØR teksten
    # gemmes — en validering der kun kigger på dataene kan ikke se (a), fordi
    # JSON'en er gyldig. Fail-open: fejler normaliseringen, sendes teksten uændret.
    try:
        from core.services.jarvis_ui_guard import normalisér as _normalisér_flader
        if cleaned:
            cleaned = _normalisér_flader(cleaned, run_id="")
    except Exception:
        pass
    # PROSA-STRUKTUR (25/10-2026, Bjørn): «på teksten under overskifterne.. du
    # bruger ikk - osv. istedet bliver en lang smøre til næste section». Reglen
    # står i CHAT_FORMAT_CORE og blev brudt i samme svar hvor den blev citeret;
    # en model-baseret korrektur gav nul effekt (commit 4b473aecd). Derfor måles
    # det mekanisk. KUN som observation: en heuristik der gætter på struktur må
    # ikke afvise et svar der flyder rigtigt, så den flagger og rører intet.
    # Fail-open — fejler den, sendes teksten uændret.
    # 25/10-2026 (Bjørn, anden gang om samme svar): «en prosa med en linje til
    # Commit e4036a383 … er rodet». Guarden SÅ fejlen, men skrev den kun i
    # central_incidents — et flag ingen læser er ikke en kontrol, det er en log.
    # Nu rettes afsnittene FØR de vises, med samme kontrakt som flade-
    # korrektionen: én runde, kun de ramte afsnit, fail-open.
    try:
        from core.services.prosa_struktur_guard import fejl_i_prosa as _fejl_i_prosa
        _prosa_fejl = _fejl_i_prosa(cleaned) if cleaned else []
        if _prosa_fejl:
            from core.services.prosa_korrektion import (
                korriger_prosa as _korriger_prosa,
            )
            from core.services.visible_followup import (
                stream_visible_followup as _stream_followup_prosa,
            )
            _prosa_rettet = _korriger_prosa(
                cleaned,
                _prosa_fejl,
                stream_followup=_stream_followup_prosa,
                provider=str(run.provider or ""),
                model=str(run.model or ""),
                base_messages=locals().get("base_messages") or [],
                run_id=str(run.run_id or ""),
                session_id=str(run.session_id or ""),
            )
            if _prosa_rettet != cleaned:
                cleaned = _prosa_rettet
            # Mål efter korrektionen: bliver der noget tilbage, er det et
            # signal om at modellen ikke kunne rette det — ikke om at vi ikke
            # forsøgte.
            _prosa_tilbage = _fejl_i_prosa(cleaned) if cleaned else []
            if _prosa_tilbage:
                from core.runtime.db_central_incidents import record_central_incident
                record_central_incident(
                    cluster="runtime",
                    nerve="chat_format",
                    kind="prosa_opremsning",
                    severity="info",
                    message="; ".join(_prosa_tilbage)[:400],
                    dedup=True,
                )
    except Exception:  # fail-open: prosa-korrektionen må aldrig blokere et svar
        pass
    try:
        from core.services.provider_error_guard import describe, looks_like_provider_error
        if cleaned and looks_like_provider_error(cleaned):
            try:
                from core.runtime.db_central_incidents import record_central_incident
                record_central_incident(
                    cluster="runtime", nerve="provider_error_as_reply",
                    kind="provider_error_leaked", severity="error",
                    message=f"udbyder-fejl blev fanget før den nåede chatten: {describe(cleaned)}",
                    dedup=True)
            except Exception:
                pass
            return fallback
    except Exception:
        pass
    # FLADE-REPAIR (side-41673c3b7e) sidder i `_stream_visible_run`, ikke her:
    # denne funktion er `skipped` for langt de fleste runs — samme fejlform som
    # pseudo-overskriften og flade-guarden blev flyttet ud af 24/10 og 4/11.
    # TABEL UDEN FLADE (5/11-2026): feedback, ikke en formfejl. Maalt i
    # chat_messages over 14 dage: 578 af 591 tabel-svar var ren prosa, mens
    # `vaelg_flade` blev kaldt 111 gange i alt — vaerktoejet virker, det bliver
    # bare ikke kaldt. Linjen gemmes til NAESTE turs prompt og retter intet
    # her; en omskrivning ville oedelaegge prosa der flyder rigtigt.
    try:
        from core.services.prosa_struktur_guard import (
            flade_mangel as _flade_mangel,
        )
        from core.runtime import state_store as _state_store

        _state_store.save_json(
            "flade_paamindelse",
            {
                # tabel → talmur → opremsning; højst én linje (14/11-2026)
                "linje": (_flade_mangel(cleaned) if cleaned else None) or "",
                "run_id": str(run.run_id or ""),
            },
        )
    except Exception:  # fail-open: en paamindelse maa aldrig koste et svar
        pass
    if cleaned:
        return cleaned
    return fallback



def _bounded_error(error_message: str, limit: int = 160) -> str:
    normalized = " ".join((error_message or "").split()) or "visible-run-failed"
    if len(normalized) <= limit:
        return normalized
    return normalized[: limit - 1].rstrip() + "…"


from core.services.visible_run_wire import _sse  # noqa: E402 — compatibility re-export


# The invariant class moved to `visible_run_presentation_invariants` so the
# leak checks can be tested without the orchestrator. Re-exported here because
# callers and the persistence path import it from this module — one class, two
# import paths, never two identities.
from core.services.visible_run_presentation_invariants import (  # noqa: E402
    PresentationInvariantError,
)


_PRESENTATION_INVARIANT_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"^\s*\[Completed(?:[:\]]|$)"),
    # [tool_name]: ... at start of message (bare or wrapped in (...))
    re.compile(r"^\s*[\(\[]?\s*\[[a-z_][a-z0-9_]*\]\s*:", re.IGNORECASE),
)

# Tool-call signature anywhere in the text — e.g. "([send_webchat_message]: {"
# or "[send_mail]: {". A literal `[name]: {` followed by JSON-ish payload is
# never legitimate user-visible content; it's the model emitting a tool call
# as prose instead of a structured tool_calls field.
_TOOL_CALL_LEAK_PATTERN = re.compile(
    r"\[[a-z_][a-z0-9_]*\]\s*:\s*\{",
    re.IGNORECASE,
)

#: Protokol-token-lækage (målt 3/11-2026, se `provider_error_guard`): en model
#: skrev sine værktøjskald som RÅ TEKST i sit eget token-format, og 536 tegn
#: token-skov gik direkte i chatten. `_TOOL_CALL_LEAK_PATTERN` ovenfor leder efter
#: `[navn]: {` og var blind for `<]minimax[>` og `[<tool_call>{`.
#:
#: Detektoren bor nu i `provider_error_guard.looks_like_protocol_leak`, fordi
#: failover-kæden skal bruge PRÆCIS samme dom — og den kan ikke importere denne
#: fil, som selv importerer fallback-modulet. Én definition, to brugere.


#: Én definition, ikke to (6/12-2026). Funktionen stod ordret identisk her og i
#: ``visible_run_presentation_invariants``; testen kræver at det er SAMME
#: objekt, så en rettelse i detektoren ikke kan ramme kun den ene kalder.
from core.services.visible_run_presentation_invariants import (  # noqa: E402
    _assert_presentation_invariant,
)

#: Re-eksport, ikke en dublet (6/12-2026). Da invariant-funktionen blev flyttet
#: herfra, forsvandt den import-blok der også bar label-funktionerne med — og tre
#: kaldesteder (`visible_turn_blocks` to steder, `test_tool_label_narration`)
#: importerer dem fra DENNE fil. Det brød narrationen brugeren ser, ikke kun en
#: test. Funktionerne bor i `visible_tool_labels`; her genudsendes de.
from core.services.visible_tool_labels import (  # noqa: E402
    _TOOL_LABELS, _SCENE_LED, _NOEGLEORD, _PRAEFIKS, _OMDIRIGERING,
    _HINT_FELTER, _bash_hint, _hoved_og_genstand, _tool_hint, _tool_label,
)


def _parse_tc_args(tc: dict) -> dict:
    """Extract arguments dict from a tool call (handles both string and dict forms)."""
    raw = (tc.get("function") or {}).get("arguments") or tc.get("arguments") or {}
    if isinstance(raw, str):
        try:
            import json as _json
            return _json.loads(raw)
        except Exception:
            return {}
    return dict(raw) if isinstance(raw, dict) else {}


def _maybe_fallback_for_autonomous(
    run: VisibleRun, exc: BaseException,
) -> dict[str, object] | None:
    """Task 10-beslutningsseam: skal en fejlet model-stream faldes til poolen?

    Returnerer fallback-dict'en (med `text`/`lane`/`provider`) NÅR runet er
    autonomt OG poolen leverede indhold. Returnerer None når runet skal fejle
    som i dag — hvilket betyder at kaldstedet kører sin uændrede fejl-sti.

    Invarianter:
      * `run.autonomous is True` er den ENESTE indgangsbetingelse. Synlige
        (bruger-tilstedeværende) runs → øjeblikkelig None → de rører ALDRIG
        fallback'en, og deres exception propagerer præcis som før.
      * Pool-gaten sidder i helperens eget flag (default OFF). Vi sender et
        `primary_call` der straks re-raiser den allerede-fangede `exc`:
          - flag OFF → helper re-raiser exc → vi fanger og returnerer None
            (dagens adfærd, også for autonome runs);
          - flag ON  → helper går direkte til sin cheap-pool-arm (primær er
            "allerede prøvet" — ollama-streamen fejlede jo her).
    """
    if not run.autonomous:
        return None
    # IN-SESSION-VÆKNING: en vækning der lander i en rigtig samtale med en valgt
    # model skal blive på den model. Cheap-lane-poolen er baggrundsmodellen og må
    # ikke overtage svaret (målt 21/12-2026: poolen svarede tomt, og vækningen
    # forsvandt i et blink). Returnér None → kaldstedet kører sin normale
    # fejl-sti, så fejlen bliver synlig i stedet for at give et tomt «svar».
    try:
        from core.services.session_model_pin import choice_for_conversation

        if choice_for_conversation(str(run.session_id or "")) is not None:
            return None
    except Exception:  # noqa: BLE001 — kan model-valget ikke læses, gælder den gamle vej
        pass

    def _primary_reraise() -> dict[str, object]:
        # Ollama-streamen fejlede allerede her; primær er "allerede prøvet".
        # Re-raise → helper går straks til cheap-pool-arm (flag ON) eller
        # re-raiser videre (flag OFF).
        raise exc

    try:
        result = run_non_visible_with_fallback(
            message=run.user_message,
            primary_call=_primary_reraise,
            run_is_autonomous=True,
            task_kind="autonomous",
        )
    except Exception:
        # Flag OFF (helper re-raiste), eller pool udtømt uden floor → fejl som
        # i dag. Kaldstedet kører sin normale fejl-sti.
        return None

    return result if isinstance(result, dict) else None


def _complete_visible_run_from_fallback(
    run: VisibleRun, fallback: dict[str, object],
) -> AsyncIterator[str]:
    """Terminal completion for et AUTONOMT run hvis model-stream fejlede og blev
    reddet af den gratis cheap-lane pool. Emitterer pool-teksten som ét (ikke-
    streamet) delta + et completed/done-par. Bruges ALDRIG for synlige runs
    (de når aldrig fallback'en). Pointen: runet FULDFØRER med indhold i stedet
    for at fejle."""
    controller = get_visible_run_controller(run.run_id)
    finished_at = datetime.now(UTC).isoformat()
    text = str(fallback.get("text") or "")
    # 25/10-2026: samme normalisering som de to synlige grene. Her sendes
    # teksten som ÉT delta længere nede, så en rettelse kan følge med ind i
    # selve deltaet — ingen `scan_correction` er nødvendig bagefter. Uden den
    # her stod et autonomt svar med en mast `jarvis-ui`-blok i historikken på
    # præcis samme måde som de synlige gjorde (målt: 15/15 maste).
    try:
        from core.services.jarvis_ui_guard import normalisér as _normalisér_flader
        if text:
            text = _normalisér_flader(text, run_id=str(run.run_id or ""))
    except Exception:  # fail-open: en form-fejl må aldrig koste det autonome svar
        pass
    lane = str(fallback.get("lane") or "")
    provider = str(fallback.get("provider") or "")
    _update_visible_execution_trace(
        run,
        {
            "final_status": "completed",
            "provider_first_pass_status": "autonomous_fallback_pool",
            "provider_error_summary": (
                f"autonomous-fallback:{lane or 'pool'}:{provider or '?'}"
            ),
        },
    )
    _persist_session_assistant_message(run, text)
    set_last_visible_run_outcome(
        run, status="completed",
        text_preview=_vpc.preview_til_skrivning(text, lambda t: t[:140]),
    )
    _set_orb_phase("idle")
    from core.services.tool_client_projection import project_visible_trace
    yield _sse("trace", project_visible_trace(_visible_trace_payload(run)))
    if text:
        yield _sse(
            "delta",
            {"type": "delta", "run_id": run.run_id, "delta": text},
        )
    event_bus.publish(
        "runtime.visible_run_completed",
        {
            "run_id": run.run_id,
            "lane": run.lane,
            "provider": provider or run.provider,
            "model": run.model,
            "status": "completed",
            "started_at": controller.started_at if controller else None,
            "finished_at": finished_at,
            "cost_usd": 0.0,
            "autonomous_fallback": True,
        },
    )
    yield _sse(
        "done",
        {
            "type": "done",
            "run_id": run.run_id,
            "status": "completed",
        },
    )


# Udskilt til visible_runs_sections.terminal_frames (Boy Scout-reglen) og
# re-eksporteret, så kaldere og tests virker uændret.
from core.services.visible_runs_sections.terminal_frames import (  # noqa: E402,F401
    _cancel_visible_run,
    _fail_visible_run,
)


def register_visible_run(run: VisibleRun) -> VisibleRunController:
    started_at = datetime.now(UTC).isoformat()
    # 12/9-2026: skriv start-sporet i `visible_runs` med det samme. Den synlige
    # vej skrev tidligere KUN en række ved afslutning (`_persist_visible_run_outcome`
    # kræver `finished_at`), så et run der blev dræbt midt i turen efterlod ingen
    # række — og `stamp_visible_run_interrupted` var derfor en no-op for synlige
    # runs. Nu skrives rækken ved START, præcis som den autonome vej gør, og de
    # to døds-detektorer (nedluknings-sweepen + boot-reconcileren) kan stemple den.
    # Self-safe: `persist_visible_run_start` kaster aldrig.
    persist_visible_run_start(run)
    controller = VisibleRunController(
        run_id=run.run_id,
        lane=run.lane,
        provider=run.provider,
        model=run.model,
        started_at=started_at,
        user_message_preview=_preview_text(run.user_message),
        trust_all=bool(getattr(run, "trust_all", False)),
    )
    _VISIBLE_RUN_CONTROLLERS[run.run_id] = controller
    state = {
        "active": True,
        "run_id": run.run_id,
        "session_id": str(run.session_id or ""),
        "lane": run.lane,
        "provider": run.provider,
        "model": run.model,
        "started_at": started_at,
        "current_user_message_preview": controller.user_message_preview,
        "capability_id": None,
        "cancelled": False,
        "updated_at": started_at,
    }
    _set_visible_run_control(run.run_id, state)
    _set_active_visible_run(state)
    return controller


def get_visible_run_controller(run_id: str) -> VisibleRunController | None:
    return _VISIBLE_RUN_CONTROLLERS.get(run_id)


def cancel_visible_run(run_id: str) -> bool:
    controller = get_visible_run_controller(run_id)
    shared = _get_visible_run_control(run_id)
    if controller is None and not shared:
        return False
    _mark_visible_run_cancelled(run_id)
    if controller is not None:
        controller.cancel()
    return True


def unregister_visible_run(run_id: str) -> None:
    controller = _VISIBLE_RUN_CONTROLLERS.pop(run_id, None)
    state = _get_visible_run_control(run_id)
    if state:
        state["active"] = False
        state["updated_at"] = datetime.now(UTC).isoformat()
        _set_visible_run_control(run_id, state)
    active = _get_active_visible_run_state()
    if str(active.get("run_id") or "") == run_id:
        _set_active_visible_run({})
    if controller is not None:
        controller.clear_stream()


def get_active_visible_run() -> dict[str, str] | None:
    active = _get_active_visible_run_state()
    if not active:
        return None
    if not bool(active.get("active", True)):
        return None
    return {
        "active": True,
        "run_id": str(active.get("run_id") or ""),
        "lane": str(active.get("lane") or ""),
        "provider": str(active.get("provider") or ""),
        "model": str(active.get("model") or ""),
        "started_at": str(active.get("started_at") or ""),
        "current_user_message_preview": str(active.get("current_user_message_preview") or ""),
        "capability_id": active.get("capability_id"),
        "cancelled": bool(active.get("cancelled")),
        # C2b: session_id + origin lader desk/mobil afgøre takeover ("en anden session
        # har overtaget samtalen") ved at sammenligne mod klientens egen session.
        "session_id": str(active.get("session_id") or ""),
        "origin": str(active.get("origin") or ""),
    }


# Visible-work-flader: udskilt til core/services/visible_work_surfaces.py (Boy Scout,
# 2026-10-07). Re-eksporteret så kaldesteder og tests ikke brækker.
from core.services.visible_work_surfaces import (  # noqa: E402,F401
    get_visible_selected_work_item,
    get_visible_selected_work_note,
    get_visible_selected_work_surface,
    get_visible_work,
    get_visible_work_surface,
)


def get_last_visible_run_outcome() -> dict[str, str] | None:
    return dict(_LAST_VISIBLE_RUN_OUTCOME) if _LAST_VISIBLE_RUN_OUTCOME else None


def get_last_visible_capability_use() -> dict[str, object] | None:
    if not _LAST_VISIBLE_CAPABILITY_USE:
        return None
    return {
        **dict(_LAST_VISIBLE_CAPABILITY_USE),
        "trace": get_last_visible_execution_trace(),
    }




_EMPTY_RUN_FALLBACK = (
    "Jeg nåede ikke at formulere et færdigt svar den gang — spørg mig gerne "
    "igen, så tager jeg den forfra."
)


def set_last_visible_capability_use(
    run: VisibleRun,
    *,
    capability_id: str,
    invocation: dict[str, object],
    capability_arguments: dict[str, str] | None = None,
    argument_source: str = "none",
) -> None:
    global _LAST_VISIBLE_CAPABILITY_USE
    controller = get_visible_run_controller(run.run_id)
    if controller is not None:
        controller.last_capability_id = capability_id
    state = _get_visible_run_control(run.run_id)
    if state:
        state["capability_id"] = capability_id
        state["updated_at"] = datetime.now(UTC).isoformat()
        _set_visible_run_control(run.run_id, state)
        active = _get_active_visible_run_state()
        if str(active.get("run_id") or "") == run.run_id:
            _set_active_visible_run({**active, "capability_id": capability_id, "updated_at": state["updated_at"]})
    capability = invocation.get("capability")
    result = invocation.get("result") or {}
    result_preview = None
    if isinstance(result, dict):
        text = str(result.get("text", "")).strip()
        if text:
            result_preview = _preview_text(text)
        elif isinstance(result.get("matches"), list) and result["matches"]:
            excerpt = str((result["matches"][0] or {}).get("excerpt", "")).strip()
            if excerpt:
                result_preview = _preview_text(excerpt)

    _LAST_VISIBLE_CAPABILITY_USE = {
        "run_id": run.run_id,
        "lane": run.lane,
        "provider": run.provider,
        "model": run.model,
        "capability_id": capability_id,
        "capability": capability,
        "status": invocation.get("status"),
        "execution_mode": invocation.get("execution_mode"),
        "used_at": datetime.now(UTC).isoformat(),
        "result_preview": result_preview,
        "detail": invocation.get("detail"),
        "parsed_arguments": dict(capability_arguments or {}),
        "argument_source": argument_source,
        "trace": get_last_visible_execution_trace(),
    }


def _register_consent_from_run(
    *, preview: str, full: str | None, user_id: str, session_id: str | None, run_id: str
) -> None:
    """Classify the FULL user message (never the 64-char preview) for consent."""
    from core.services.consent_registry import register_from_message

    # Sentence-level rule classification lives in the registry; a bare
    # "altid"/"husk at" substring is no longer evidence of a preference.
    register_from_message(
        # None = ingen separat fuld tekst → preview. "" er et SVAR (ren paste:
        # intet af hans eget) og maa ikke falde tilbage til den ekspanderede preview.
        preview if full is None else full,
        user_id=user_id,
        session_id=str(session_id or ""),
        run_id=run_id,
    )


#: (7/12-2026) Idempotens-vagt for den tunge cognitive-kæde.
#:
#: ``set_last_visible_run_outcome`` kaldes fra ni terminale stier, og et
#: autonomt run kan ramme mere end én af dem. Hver gang kørte hele kæden
#: igen — personality_vector, taste, relationship, cadence-producenterne.
#: Målt i ``costs``: 1639 personality_vector-kald fordelt på kun 13 run-id'er,
#: op til fire kald pr. run med sekunders mellemrum. Lanen kostede $8,01 i
#: ugen, og gentagelserne er ren spild: signalerne er per-run, ikke per-status.
#:
#: Vagten er indsættelsesordnet og loftet, så den ikke vokser ubegrænset i en
#: langtkørende proces. Den er in-memory: en genstart glemmer den, men
#: dobbeltfyringen sker inden for sekunder i samme proces.
_COGNITIVE_SEEN: dict[str, None] = {}
_COGNITIVE_SEEN_MAX = 4096

#: Hvor længe post-run-kæden venter på at en producents EFFEKT lander.
#: Fire producenter (personality, taste, relationship, experiential) starter
#: deres egen tråd; uden denne ventetid blev ``ok=True`` en påstand om at
#: tråden blev startet, ikke om at arbejdet blev gjort (GPT-review 7/12-2026).
#: 120 s fordi ``create_experiential_memory_from_run`` laver et LLM-kald (målt
#: 7/12-2026: den rammer heartbeat-provider-kæden). De tre andre er
#: DB-skrivninger og er færdige på millisekunder. Grænsen er ikke en
#: forventet varighed — den forhindrer at en hængt producent holder stagen
#: åben i det uendelige. Er tråden stadig levende, tælles det som fejl, og
#: stagen frigives så sweep'en kan genoptage den.
PRODUCER_WAIT_SECONDS = 120.0
_COGNITIVE_LOCK = threading.Lock()


def _forget_cognitive_seen(run_id: str) -> None:
    """Frigiv proces-vagten for et run hvis cognitive-arbejdet ikke blev gjort.

    ``_COGNITIVE_SEEN`` betyder «startet i denne proces», og posten lever
    indtil den evictes. En worker der FEJLEDE efterlod derfor sin post, og en
    genoptagelse i samme proces blev permanent blokeret af vagten — præcis den
    tilstand «frigiv leasen» skulle undgå. Kaldes kun efter et vellykket
    stage-claim: dér ejer vi stagen, så der er intet løbende arbejde at
    beskytte. Rettet 7/12-2026 sammen med session-kolonnen (defekt 3).
    """
    rid = str(run_id or "")
    if not rid:
        return
    with _COGNITIVE_LOCK:
        _COGNITIVE_SEEN.pop(rid, None)


def _update_cognitive_systems_async(
    *,
    run_id: str,
    session_id: str | None,
    model: str,
    user_message: str,
    assistant_response: str,
    outcome_status: str,
    user_id: str = "",
    full_user_message: str | None = None,
    completion: "Callable[[], None] | None" = None,
) -> None:
    """Fire-and-forget updates to all cognitive accumulation systems.

    ``user_message`` is the (possibly 64-char) PREVIEW and stays a display
    value. ``full_user_message`` is the complete message; it is used only where
    the whole text is evidence (consent classification). Callers that do not
    pass it fall back to ``user_message`` (backward compatible).

    ``completion`` kaldes naar workeren er FAERDIG — ikke naar traaden er
    startet (H2, 7/12-2026). Forskellen er hele pointen: ``dispatch`` er ikke
    ``completion``, og en stage der stemples faerdig ved dispatch lyver om
    arbejde der maaske aldrig blev gjort.

    Callbacket faar et ``ok``-flag (rettet 7/12-2026 efter GPT-review): uden
    det stemplede en worker der KASTEDE sin stage som faerdig, og sweep'en
    genoptog den derfor aldrig. ``ok=False`` betyder «frigiv leasen», ikke
    «stempl faerdig» — en fejlet worker skal give næste forsøg pladsen med det
    samme i stedet for at holde leasen til udloeb.

    Den tidlige retur (``_COGNITIVE_SEEN``) kalder ALDRIG ``completion``:
    dér er arbejdet startet af en anden traad der stadig kører, saa et
    «faerdig» herfra ville stemple mens den foerste worker var midt i det.
    Den gren frigiver sin egen lease og lader den kørende worker afgøre sagen.

    Kører højst ÉN gang pr. ``run_id`` — se ``_COGNITIVE_SEEN``.
    """
    rid = str(run_id or "")
    if rid:
        with _COGNITIVE_LOCK:
            if rid in _COGNITIVE_SEEN:
                logger.debug(
                    "_update_cognitive_systems_async: %s er allerede behandlet — springer over",
                    rid,
                )
                # H2 (7/12-2026, rettet efter GPT-review): her maa completion
                # IKKE kaldes. `_COGNITIVE_SEEN` betyder «startet», ikke
                # «faerdig» — den foerste worker koerer stadig, og et «faerdig»
                # herfra ville stemple stagen mens arbejdet var midt i det.
                # Kalderen faar `ok=False`, saa den FRIGIVER sin lease og
                # lader den koerende worker afgoere udfaldet.
                if completion is not None:
                    try:
                        # «unknown», ikke «failed» (rettet 7/12-2026): den
                        # anden worker koerer stagen LIGE NU. En frigivelse
                        # ville saette sweep'en til at starte en tvilling paa
                        # arbejde der er i gang. Den koerende worker stempler
                        # selv; doer den uden, udloever leasen, og saa tager
                        # sweep'en den som den skal.
                        completion("unknown")
                    except Exception:
                        logger.warning(
                            "_update_cognitive_systems_async: completion fejlede "
                            "paa den tidlige retur for %s", rid[:24], exc_info=True)
                return
            _COGNITIVE_SEEN[rid] = None
            while len(_COGNITIVE_SEEN) > _COGNITIVE_SEEN_MAX:
                _COGNITIVE_SEEN.pop(next(iter(_COGNITIVE_SEEN)))

    def _run() -> tuple[dict[str, str], dict[str, str]]:
        """Kør producenterne og klassificér hvad der gik galt.

        Returnerer ``(fejl, uafklaret)``. Skellet er hele pointen (rettet
        7/12-2026 efter GPT-review: «timeout må ikke blive dobbeltarbejde»):

        ``fejl`` — en OBSERVERET fejl. Tråden døde og efterlod en undtagelse.
        Arbejdet skete ikke, så leasen må frigives med det samme og et nyt
        forsøg kan tage den.

        ``uafklaret`` — ventetiden løb ud mens tråden STADIG kører. Vi ved
        hverken at effekten landede eller at den ikke gjorde. Her må leasen
        ikke frigives: tråden kan fuldføre om lidt, og en frigivelse ville
        sætte sweep'en til at starte en konkurrerende tvilling på arbejde der
        allerede er i gang. Leasen får lov at løbe ud — dør processen, udløber
        den af sig selv, og så genoptager sweep'en som den skal.

        Begge tomme betyder at alle effekter landede.
        """
        fejl: dict[str, str] = {}
        uafklaret: dict[str, str] = {}

        # ── Én stage-noegle pr. producent (7/12-2026) ────────────────────
        #
        # HVORFOR: «failed» frigav HELE cognitive-stagen, saa én fejlende
        # producent fik sweep'en til at koere alle atten igen — ogsaa dem der
        # allerede var landet. Falsk succes blev byttet for dobbeltarbejde
        # (GPT-review, punkt 3). Med sin egen noegle pr. producent rammer en
        # genoptagelse kun dem der faktisk ikke landede.
        #
        # Umbrella-noeglen ``cognitive`` bestaar: den ejes af kalderen og
        # beskriver kaeden som helhed. Noeglerne herunder beskriver hver
        # enkelt producents EFFEKT, og de har deres egen lease og deres eget
        # fencing-token i samme tabel — derfor kan to producenter ikke
        # stemple hinandens arbejde.
        _stage_ok = True
        _faerdige_producenter: set[str] = set()
        try:
            from core.runtime.db_visible import (
                claim_post_run_stage as _claim_stage,
                fenced_stages_done as _fenced_done,
                mark_post_run_stage_fenced as _mark_stage,
                release_post_run_stage as _release_stage,
            )
            from core.services.visible_runs_outcomes import (
                _post_run_owner as _owner_fn,
            )
            _owner = _owner_fn()
            _faerdige_producenter = _fenced_done(rid)
        except Exception:
            logger.warning(
                "_update_cognitive_systems_async: stage-tilstanden kunne ikke "
                "laeses for %s — hver producent koerer uden egen noegle",
                rid[:24], exc_info=True)
            _stage_ok = False

        def _afvent(navn: str, traad: object) -> None:
            """Vent på at producentens EFFEKT landede — ikke at tråden startede.

            Producenterne sluger deres egen fejl (de må ikke vælte kæden), så
            udfaldet læses fra den ``fejl``-attribut de sætter på tråden.
            """
            join = getattr(traad, "join", None)
            if join is None:
                # De fire kald her er alle ``*_async``-wrappers, og deres
                # kontrakt er at returnere deres traad. Returnerer en af dem
                # alligevel None, er kontrakten brudt — og det er en OBSERVERET
                # fejl, ikke en tavs succes. Foer faldt den gennem uden at
                # registrere noget, saa udfaldet blev «færdig» uden at nogen
                # havde maalt effekten (GPT-review 7/12/2026, punkt 1).
                fejl[navn] = "returnerede ingen traad"
                return
            join(timeout=PRODUCER_WAIT_SECONDS)
            if getattr(traad, "is_alive", lambda: False)():
                uafklaret[navn] = f"timeout efter {PRODUCER_WAIT_SECONDS:.0f}s"
            elif getattr(traad, "fejl", None) is not None:
                fejl[navn] = type(traad.fejl).__name__

        def _producent(navn: str, start) -> None:
            """Kør ÉN producent under sin egen stage-noegle.

            ``start`` tager et ``(run_id, stage, fencing_token)`` og returnerer
            producentens traad. Tokenet gives videre helt ind i skrivningen,
            saa en ejer hvis lease er overtaget ikke kan skrive effekten
            (fence ved EFFEKTEN, ikke kun ved stemplingen). Noeglen
            ``cognitive:<navn>`` claim'es FOER arbejdet og stemples kun faerdig
            naar effekten er maalt — saa en genoptagelse springer praecis de
            producenter over der allerede landede, og kun den fejlendes arbejde
            koeres igen.

            Kan stage-tilstanden ikke laeses, falder vi tilbage til den gamle
            adfaerd: koer producenten og lad ``_afvent`` afgoere udfaldet. En
            stage-bogfoering der ikke kan foeres maa ikke blokere kaeden.
            """
            if not _stage_ok:
                _afvent(navn, start(None))
                return
            noegle = f"cognitive:{navn}"
            if noegle in _faerdige_producenter:
                logger.debug(
                    "_update_cognitive_systems_async: %s — %s er allerede "
                    "landet, springer over", rid[:24], navn)
                return
            tok = _claim_stage(rid, noegle, _owner)
            if not tok:
                # Noeglen er laast af en anden, opbrugt efter for mange
                # forsoeg — eller stemplet faerdig af en anden worker siden vi
                # laeste tilstanden. Kun den sidste er «landet»; de to foerste
                # er fravaeret af en maaling og meldes som fejl, saa de ikke
                # passerer som succes.
                if noegle in _fenced_done(rid):
                    logger.debug(
                        "_update_cognitive_systems_async: %s — %s blev stemplet "
                        "af en anden worker, springer over", rid[:24], navn)
                    return
                fejl[navn] = "stage kunne ikke tages"
                logger.warning(
                    "_update_cognitive_systems_async: %s — kunne ikke tage "
                    "stage-noeglen %s", rid[:24], noegle)
                return
            try:
                traad = start((rid, noegle, tok))
            except Exception as exc:
                _release_stage(rid, noegle, tok)
                fejl[navn] = type(exc).__name__
                logger.warning(
                    "_update_cognitive_systems_async: %s fejlede for %s",
                    navn, rid[:24], exc_info=True)
                return
            _afvent(navn, traad)
            if navn in uafklaret:
                # Traaden koerer stadig. Leasen beholdes med vilje — en
                # frigivelse ville saette sweep'en til at starte en tvilling
                # paa arbejde der er i gang.
                return
            if navn in fejl:
                _release_stage(rid, noegle, tok)
            else:
                _mark_stage(rid, noegle, tok)

        try:
            from core.services.personality_vector import (
                update_personality_vector_async,
            )
            _producent("personality_vector", lambda fence: update_personality_vector_async(
                run_id=run_id,
                session_id=session_id,
                user_message=user_message,
                assistant_response=assistant_response,
                outcome_status=outcome_status,
                fence=fence,
            ))
        except Exception as exc:
            fejl["personality_vector"] = type(exc).__name__
            logger.warning(
                "_update_cognitive_systems_async: personality_vector fejlede for %s",
                rid[:24], exc_info=True)

        try:
            from core.services.taste_profile import update_taste_async
            # Detect correction: user message contains correction markers
            msg_lower = user_message.lower()
            was_corrected = any(
                m in msg_lower
                for m in ("nej", "forkert", "ikke det", "det er stadig", "prøv igen")
            )
            _producent("taste_profile", lambda fence: update_taste_async(
                run_id=run_id,
                user_message=user_message,
                was_corrected=was_corrected,
                outcome_status=outcome_status,
                fence=fence,
            ))
        except Exception as exc:
            fejl["taste_profile"] = type(exc).__name__
            logger.warning(
                "_update_cognitive_systems_async: update_taste_async fejlede for %s",
                rid[:24], exc_info=True)

        try:
            from core.services.relationship_texture import (
                update_relationship_async,
            )
            _producent("relationship", lambda fence: update_relationship_async(
                run_id=run_id,
                user_message=user_message,
                assistant_response=assistant_response,
                outcome_status=outcome_status,
                fence=fence,
            ))
        except Exception as exc:
            fejl["relationship"] = type(exc).__name__
            logger.warning(
                "_update_cognitive_systems_async: relationship fejlede for %s",
                rid[:24], exc_info=True)

        # Fase C konsolidering (2026-07-01): habit_tracker.track_habit_from_run (88L stub uden friction/
        # suggestion) er AFLØST af habits_pipeline.record_habit_signal (kaldt nedenfor). Dual-write fjernet
        # så kun det levende pipeline-lag skriver — dual-truth væk.

        try:
            from core.services.shared_language import scan_for_shared_terms
            scan_for_shared_terms(
                user_message=user_message,
                assistant_response=assistant_response,
                run_id=run_id,
            )
        except Exception:
            logger.warning(
                "_update_cognitive_systems_async: scan_for_shared_terms fejlede for %s",
                rid[:24], exc_info=True)

        try:
            from core.services.rhythm_engine import update_rhythm_state
            update_rhythm_state()
        except Exception:
            logger.warning(
                "_update_cognitive_systems_async: update_rhythm_state fejlede for %s",
                rid[:24], exc_info=True)

        # --- User emotional resonance ---
        detected_mood = "neutral"
        try:
            from core.services.user_emotional_resonance import detect_user_mood
            mood_result = detect_user_mood(
                user_message=user_message,
                run_id=run_id,
            )
            detected_mood = mood_result.get("detected_mood", "neutral")
        except Exception:
            logger.warning(
                "_update_cognitive_systems_async: detect_user_mood fejlede for %s",
                rid[:24], exc_info=True)

        # --- Baggrunds-recall (12. jul): kør den tunge relevans-scoring HER, på
        # turens faktiske besked, i stedet for inline i næste turs prompt-assembly.
        # Bevarer samme ét-turs-kadence (minder for denne besked er klar til næste
        # tur), samme LLM-dommer — men fjerner ~2-4,6s fra TTFT og undgår at recall
        # scorer imod en autonom runs tekst. Kill-switch: background_recall_enabled.
        try:
            from core.services.recall_scheduler import trigger_background_recall
            trigger_background_recall(user_message)
        except Exception:
            logger.warning(
                "_update_cognitive_systems_async: trigger_background_recall fejlede for %s",
                rid[:24], exc_info=True)

        # --- Experiential memory ---
        try:
            from core.services.experiential_memory import (
                create_experiential_memory_async,
            )
            _producent("experiential_memory", lambda fence: create_experiential_memory_async(
                run_id=run_id,
                user_message=user_message,
                assistant_response=assistant_response,
                outcome_status=outcome_status,
                user_mood=detected_mood,
                fence=fence,
            ))
        except Exception as exc:
            fejl["experiential_memory"] = type(exc).__name__
            logger.warning(
                "_update_cognitive_systems_async: experiential_memory fejlede for %s",
                rid[:24], exc_info=True)

        # --- Morning thread — kontinuitet der føles ---
        # Fyrer kun ved ægte nye sessioner (>30 min gap siden sidst).
        # Genererer én sætning om hvad Jarvis bærer med sig fra i går,
        # som bliver første indre tanke i denne session.
        try:
            from core.services.session_continuity import generate_morning_thread
            generate_morning_thread()
        except Exception:
            logger.warning(
                "_update_cognitive_systems_async: generate_morning_thread fejlede for %s",
                rid[:24], exc_info=True)

        # --- Auto-seed planting from conversation ---
        try:
            from core.services.seed_system import auto_plant_seeds_from_conversation
            auto_plant_seeds_from_conversation(user_message=user_message)
        except Exception:
            logger.warning(
                "_update_cognitive_systems_async: auto_plant_seeds_from_conversation fejlede for %s",
                rid[:24], exc_info=True)

        # --- Context-based seed activation ---
        # Use user_message as current_context so seeds with
        # activate_on_context matching keywords in the message can sprout.
        # This was a broken link before: seeds were planted but context
        # activation never fired.
        try:
            from core.services.seed_system import check_seed_activation
            check_seed_activation(current_context=user_message)
        except Exception:
            logger.warning(
                "_update_cognitive_systems_async: check_seed_activation fejlede for %s",
                rid[:24], exc_info=True)

        # --- Habit signal recording ---
        # 2026-10-01: KUN rigtige brugerbeskeder. Kommentaren her sagde
        # «hver bruger-besked», men `user_message` er i en AUTONOM kørsel
        # daemonens eget prompt — ikke Bjørns ord. Målt i DB'en: top-1
        # «vane» var drømme-daemonens systemprompt (838 forekomster),
        # nr. 2 var runtime-inspektionsopgaven (319). Mit eget maskinrum
        # blev registreret som brugeradfærd og injiceret i heartbeat som
        # indsigt om ham.
        #
        # Autonome sessioner har prefix `auto-` (se `_origin_of_session` i
        # visible_runs_outcomes.py: «auto-dream-20260902» → «dream»; tom for
        # almindelige samtaler). `session_id` er i scope her, så gaten er ét
        # led — ingen parameter-ændring i kalderen.
        if not str(session_id or "").startswith("auto-"):
            try:
                from core.services.habits_pipeline import record_habit_signal
                record_habit_signal(message=user_message)
            except Exception:
                logger.warning(
                    "_update_cognitive_systems_async: record_habit_signal fejlede for %s",
                    rid[:24], exc_info=True)

        # --- Self-surprise detection ---
        # Kaldsstedet leverer IKKE længere forventningen — detektoren udleder den selv
        # fra modellens egen historik (`self_surprise_expectation`). Grunden: begge
        # halvdele af buggen kom af at en konstant blev sendt herfra. 17. aug var det
        # 0.6 mod gaten `> 0.6` (negativ umulig); derefter 0.8/0.5 uden død zone, hvor
        # "weak → 0.5" reelt betød "jeg forventer at fejle" og gjorde hver succes til
        # en overraskelse. En forventning er en måling, ikke et argument.
        try:
            from core.services.self_surprise_detection import detect_self_surprise
            detect_self_surprise(
                model=model,
                actual_outcome=outcome_status,
                domain=user_message[:30],
                run_id=run_id,
            )
        except Exception:
            logger.warning(
                "_update_cognitive_systems_async: detect_self_surprise fejlede for %s",
                rid[:24], exc_info=True)

        # --- Gratitude tracking ---
        try:
            from core.services.gratitude_tracker import detect_gratitude_from_interaction
            msg_lower = user_message.lower()
            was_corrected = any(m in msg_lower for m in ("nej", "forkert", "ikke det"))
            detect_gratitude_from_interaction(
                user_mood=detected_mood,
                outcome_status=outcome_status,
                was_corrected=was_corrected,
            )
        except Exception:
            logger.warning(
                "_update_cognitive_systems_async: detect_gratitude_from_interaction fejlede for %s",
                rid[:24], exc_info=True)

        # --- Value formation ---
        try:
            from core.services.value_formation import detect_value_from_outcome
            detect_value_from_outcome(
                action_type="visible_run",
                outcome_status=outcome_status,
                user_mood=detected_mood,
            )
        except Exception:
            logger.warning(
                "_update_cognitive_systems_async: detect_value_from_outcome fejlede for %s",
                rid[:24], exc_info=True)

        # --- Flow state update ---
        try:
            from core.services.flow_state_detection import update_flow_detection
            msg_lower = user_message.lower()
            corrections = sum(1 for m in ("nej", "forkert", "prøv igen") if m in msg_lower)
            update_flow_detection(
                recent_outcomes=[outcome_status],
                correction_count=corrections,
            )
        except Exception:
            logger.warning(
                "_update_cognitive_systems_async: update_flow_detection fejlede for %s",
                rid[:24], exc_info=True)

        # --- HJERTESLAG: Cadence producers (vække døde signaler) ---
        _run_visible_cadence_updates(
            run_id=run_id,
            session_id=session_id,
            user_message=user_message,
            assistant_response=assistant_response,
            outcome_status=outcome_status,
            user_mood=detected_mood,
        )

        # --- Counterfactual auto-generation (bredere triggers) ---
        try:
            from core.services.counterfactual_engine import generate_counterfactual
            msg_lower = user_message.lower()
            was_corrected_local = any(m in msg_lower for m in ("nej", "forkert", "ikke det"))
            if outcome_status in ("failed", "error"):
                generate_counterfactual(
                    trigger_type="failed_run",
                    anchor=user_message[:80],
                    confidence=0.6,
                )
            elif was_corrected_local:
                generate_counterfactual(
                    trigger_type="correction",
                    anchor=user_message[:80],
                    confidence=0.5,
                )
        except Exception:
            logger.warning(
                "_update_cognitive_systems_async: generate_counterfactual fejlede for %s",
                rid[:24], exc_info=True)

        # --- Consent registry: detect user preferences/boundaries ---
        try:
            _register_consent_from_run(
                preview=user_message, full=full_user_message,
                user_id=user_id, session_id=session_id, run_id=run_id,
            )
        except Exception:
            logger.warning(
                "_update_cognitive_systems_async: ukendt fejlede for %s",
                rid[:24], exc_info=True)

        # --- Conflict memory: track pushback outcomes ---
        try:
            from core.services.relationship_texture import track_pushback_outcome
            _msg2 = user_message.lower()
            _pushback = any(m in _msg2 for m in ("nej", "forkert", "ikke det", "det er stadig", "prøv igen"))
            if _pushback:
                track_pushback_outcome(
                    jarvis_disagreed=True,
                    user_was_right=True,
                    topic=user_message[:100],
                )
        except Exception:
            logger.warning(
                "_update_cognitive_systems_async: track_pushback_outcome fejlede for %s",
                rid[:24], exc_info=True)

        return fejl, uafklaret

    def _worker() -> None:
        """Kør den tunge kæde og kvitterér bagefter — H2, 7/12-2026.

        ``completion`` kaldes i ``finally`` med et ``ok``-flag. Det er ikke
        «kastede kæden?» men «landede effekterne?»: ``_run`` returnerer de
        producenter der fejlede, så et run hvor producenterne slugte deres
        egen fejl nu melder ``ok=False`` i stedet for at stemple stagen
        færdig. Forskellen er ikke kosmetisk — en fejlende worker skal FRIGIVE
        sin lease, så sweep'en kan genoptage. Stemplede den færdig, ville
        sweep'en aldrig samle arbejdet op, og fejlen ville være usynlig.
        """
        udfald = "unknown"
        try:
            fejl, uafklaret = _run()
            if fejl:
                udfald = "failed"
                logger.warning(
                    "_update_cognitive_systems_async: %s — %d producent(er) "
                    "fejlede, frigiver cognitive-stagen: %s",
                    rid[:24], len(fejl), fejl,
                )
            elif uafklaret:
                # Tråden lever stadig. Leasen beholdes med vilje: en frigivelse
                # ville sætte sweep'en til at starte en tvilling på arbejde der
                # er i gang. Leasen udløber af sig selv hvis den aldrig lander.
                logger.warning(
                    "_update_cognitive_systems_async: %s — %d producent(er) "
                    "svarede ikke inden %.0f s; beholder leasen til den udløber: %s",
                    rid[:24], len(uafklaret), PRODUCER_WAIT_SECONDS, uafklaret,
                )
            else:
                udfald = "done"
        except Exception:
            # Kæden kastede. Det ER en observeret fejl — arbejdet skete ikke.
            udfald = "failed"
            logger.warning(
                "_update_cognitive_systems_async: %s — kæden kastede",
                rid[:24], exc_info=True)
        finally:
            if completion is not None:
                try:
                    completion(udfald)
                except Exception:
                    logger.warning(
                        "_update_cognitive_systems_async: completion-callback "
                        "fejlede for %s", rid[:24], exc_info=True)

    threading.Thread(target=_worker, daemon=True).start()




# ── Boy Scout-udtrækning (2026-07-07): re-eksport af udskilte submoduler ──
# Placeret i BUNDEN så visible_runs er fuldt defineret før submodulerne
# importerer tilbage herfra (undgår import-cyklus). Navnene bindes som
# modul-globals så bare kald i _stream_visible_run + test-monkeypatches virker.
from core.services.visible_runs_memory import (  # noqa: E402
    _maybe_trigger_continuation,
    _record_promise_from_run,
    _recent_internal_tool_context,
    _run_memory_postprocess,
)
from core.services.visible_runs_capabilities import (  # noqa: E402
    _capability_visible_text,
    _execute_visible_capability_entries,
    _extract_capability_plan,
    _extract_exec_command_from_user_message,
    _extract_external_target_path_from_user_message,
    _is_known_workspace_capability,
    _merge_argument_sources,
    _planned_visible_capability_steps,
    _resolve_visible_capability_command_text,
    _resolve_visible_capability_target_path,
    _visible_capability_step_description,
    _workspace_search_visible_text,
)
from core.services.visible_runs_approvals import (  # noqa: E402
    resolve_pending_approval,
)
from core.services.visible_runs_cognitive import (  # noqa: E402
    _run_visible_cadence_updates,
    _track_runtime_candidates,
    _track_step_failed,
)
from core.services import visible_preview_crypto as _vpc  # noqa: E402
from core.services.visible_runs_outcomes import (  # noqa: E402
    _append_chat_message_with_retry,
    _guarantee_visible_outcome,
    _mark_mid_word_truncation,
    _persist_session_assistant_message,
    _persist_visible_run_outcome,
    _preview_text,
    _session_last_role,
    _survival_or_fallback,
    persist_visible_run_start,
    set_last_visible_run_outcome,
)


# ── Udskilt 14/9-2026 (Boy Scout) ────────────────────────────────────────────
# Sporet gennem en kørsel og runde-grænserne bor nu i `visible_run_trace`. De
# seks funktioner delte ÉN tilstand og ét ansvar; filen her var på 7.583 linjer.
# Gen-eksporteret fordi imports peger hertil — målt før flytningen: tre
# eksterne kaldere af getteren, seks af trace-opdateringen, fire af
# runde-publiceringen, heraf tests der griber direkte i dette navnerum.
from core.services.visible_run_trace import (  # noqa: E402,F401
    _publish_agentic_round_start,
    haent_ventende as _haent_ventende_etiketter,
    haent_ventende_med_frist as _haent_etiketter_med_frist,
    hoest_etiketter as _hoest_etiketter,
    udsend_runde_etiket as _publish_runde_etiket,
    _set_last_visible_execution_trace,
    _start_visible_execution_trace,
    _update_visible_execution_trace,
    _visible_trace_payload,
    get_last_visible_execution_trace,
)
from core.services.session_view import vil_have_tanke_resume as _vil_have_tanke_resume  # noqa: E402
