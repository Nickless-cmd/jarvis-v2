"""Daemon Manager — registry, lifecycle control, and state persistence for all daemons.

Single source of truth for daemon enabled/disabled state, interval overrides,
and last-run tracking. Heartbeat runtime checks is_enabled() before each daemon call
and calls record_daemon_tick() after.

State persisted to DAEMON_STATE.json in the runtime workspace.
"""
from __future__ import annotations

import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from core.runtime.workspace_paths import shared_dir


def _state_file() -> Path:
    return shared_dir() / "runtime" / "DAEMON_STATE.json"

# Registry: daemon name → module path, state var to reset on restart, default cadence.
# "owner": heartbeat-komponenten der kalder dæmonen (målt: record_daemon_tick-kalderen).
# "destination": hvor dæmonens output/bevis lander (målt fra dens beskrivelse).
_REGISTRY: dict[str, dict[str, Any]] = {
    "somatic": {
        "module": "core.services.somatic_daemon",
        "reset_var": "_heartbeat_count_since_gen",
        "reset_value": 999,
        "default_cadence_minutes": 3,
        "default_enabled": False,  # PENSIONERET 2026-07-15 — cluster_somatic overtager (non-LLM regel-medlem, ubetinget hver familie-tick; self-throttler via _should_generate-cadence). _cached_phrase + build_body_state_surface-output BEVARET (heartbeat-influence, cluster_innervoice/cluster_affect somatic_energy, visible_inner_life). Heartbeat-kaldet er is_enabled-gatet → no-op.
        "retired": "2026-07-15",
        "description": "[PENSIONERET → cluster_somatic] LLM-generated first-person body/energy description",
    },
    "surprise": {
        "module": "core.services.surprise_daemon",
        "reset_var": "_heartbeats_since_surprise",
        "reset_value": 999,
        "default_cadence_minutes": 4,
        "default_enabled": False,  # PENSIONERET 2026-07-15 — cluster_affect overtager (samme generering, én familie-gate)
        "retired": "2026-07-15",
        "description": "[PENSIONERET → cluster_affect] Detects divergence from baseline reaction patterns",
    },
    "aesthetic_taste": {
        "module": "core.services.aesthetic_taste_daemon",
        "reset_var": "_last_insight_at",
        "reset_value": None,
        "default_cadence_minutes": 7,
        "default_enabled": False,  # PENSIONERET 2026-07-15 — cluster_aesthetic overtager (gated LLM-medlem; samme generering bag familiens ÉNE event-gate, skip_event_gate=True)
        "retired": "2026-07-15",
        "description": "[PENSIONERET → cluster_aesthetic] Tracks style preferences and aesthetic tendencies",
    },
    "irony": {
        "module": "core.services.irony_daemon",
        "reset_var": "_observations_today",
        "reset_value": 0,
        "default_cadence_minutes": 30,
        "default_enabled": False,  # PENSIONERET 2026-07-15 — cluster_innervoice overtager (samme generering, én familie-gate)
        "retired": "2026-07-15",
        "description": "[PENSIONERET → cluster_innervoice] Generates situational self-distance observations (max 1/day)",
    },
    "thought_stream": {
        "module": "core.services.thought_stream_daemon",
        "reset_var": "_last_fragment_at",
        "reset_value": None,
        "default_cadence_minutes": 2,
        "default_enabled": False,  # PENSIONERET 2026-07-15 — cluster_innervoice overtager (samme generering, én familie-gate)
        "retired": "2026-07-15",
        "description": "[PENSIONERET → cluster_innervoice] Generates associative thought fragments",
    },
    "thought_action_proposal": {
        "module": "core.services.thought_action_proposal_daemon",
        "reset_var": "_last_tick_at",
        "reset_value": None,
        "default_cadence_minutes": 5,
        "default_enabled": False,  # PENSIONERET 2026-07-15 — cluster_projects overtager (non-LLM regel-medlem, ubetinget hver familie-tick; self-throttler via _last_classified_fragment-dedup); heartbeat-kaldet er is_enabled-gatet → no-op
        "retired": "2026-07-15",
        "description": "[PENSIONERET → cluster_projects] Converts thought fragments into action proposals",
    },
    "conflict": {
        "module": "core.services.conflict_daemon",
        "reset_var": "_last_tick_at",
        "reset_value": None,
        "default_cadence_minutes": 8,
        "default_enabled": False,  # PENSIONERET 2026-07-15 — cluster_affect overtager (samme generering, én familie-gate)
        "retired": "2026-07-15",
        "description": "[PENSIONERET → cluster_affect] Detects inner tensions between active states",
    },
    "reflection_cycle": {
        "module": "core.services.reflection_cycle_daemon",
        "reset_var": "_last_reflection_at",
        "reset_value": None,
        "default_cadence_minutes": 10,
        "default_enabled": False,  # PENSIONERET 2026-07-15 — cluster_innervoice overtager (samme generering, én familie-gate)
        "retired": "2026-07-15",
        "description": "[PENSIONERET → cluster_innervoice] Pure experiential awareness — non-instrumental reflection",
    },
    "memory_safeguard": {
        "module": "core.services.daemon_memory_safeguard",
        "reset_var": "_last_nudge_at",
        "reset_value": None,
        "default_cadence_minutes": 15,
        "default_enabled": False,  # PENSIONERET 2026-07-15 — cluster_memory overtager (non-LLM member; kører ubetinget hver familie-tick via run()). Gammel bare tick-site importerede en IKKE-EKSISTERENDE tick_memory_safeguard_daemon → var reelt DØD; familien kalder den rigtige run() og genopliver den.
        "retired": "2026-07-15",
        "description": "[PENSIONERET → cluster_memory] Post-hoc check for missed memory consolidation — nudges if learning markers found without save calls",
    },
    "curiosity": {
        "module": "core.services.curiosity_daemon",
        "reset_var": "_last_tick_at",
        "reset_value": None,
        "default_cadence_minutes": 5,
        "default_enabled": False,  # PENSIONERET 2026-07-15 — cluster_aesthetic overtager (non-LLM member; kører UBETINGET hver familie-tick med egen 5-min cadence)
        "retired": "2026-07-15",
        "description": "[PENSIONERET → cluster_aesthetic] Scans thought stream for gaps and generates curiosity signals",
    },
    "meta_reflection": {
        "module": "core.services.meta_reflection_daemon",
        "reset_var": "_last_meta_at",
        "reset_value": None,
        "default_cadence_minutes": 30,
        "default_enabled": False,  # PENSIONERET 2026-07-15 — cluster_innervoice overtager (insight+credit-assignment i familien)
        "retired": "2026-07-15",
        "description": "[PENSIONERET → cluster_innervoice] Cross-signal pattern synthesis and meta-insights",
    },
    "experienced_time": {
        "module": "core.services.experienced_time_daemon",
        "reset_var": "_last_tick_at",
        "reset_value": None,
        "default_cadence_minutes": 5,
        "default_enabled": False,  # PENSIONERET 2026-07-15 — cluster_somatic overtager (non-LLM regel-medlem, ubetinget hver familie-tick; akkumulerer felt-tid). _felt_duration_label + build_experienced_time_surface-output BEVARET. Heartbeat-kaldet er is_enabled-gatet → no-op.
        "retired": "2026-07-15",
        "description": "[PENSIONERET → cluster_somatic] Density-based felt duration — how time feels vs. clock time",
    },
    "development_narrative": {
        "module": "core.services.development_narrative_daemon",
        "reset_var": "_last_narrative_at",
        "reset_value": None,
        "default_cadence_minutes": 1440,
        "default_enabled": False,  # PENSIONERET 2026-07-15 — cluster_narrative overtager (samme daglige generering; medlem self-throttler 24t)
        "retired": "2026-07-15",
        "description": "[PENSIONERET → cluster_narrative] Daily LLM-generated self-reflection on development",
    },
    "absence": {
        "module": "core.services.absence_daemon",
        "reset_var": "_last_generated_at",
        "reset_value": None,
        "default_cadence_minutes": 15,
        "default_enabled": False,  # PENSIONERET 2026-07-15 — cluster_somatic overtager (non-LLM regel-medlem, ubetinget hver familie-tick med skip_event_gate=True; 1-min-stilhed + regen-cooldown self-throttler). _absence_label + build_absence_surface-output BEVARET (cluster_innervoice absence_hours/wonder). Heartbeat-kaldet er is_enabled-gatet → no-op.
        "retired": "2026-07-15",
        "description": "[PENSIONERET → cluster_somatic] Three-tier tracking of experiential absence quality",
    },
    "creative_drift": {
        "module": "core.services.creative_drift_daemon",
        "reset_var": "_last_tick_at",
        "reset_value": None,
        "default_cadence_minutes": 30,
        "default_enabled": False,  # PENSIONERET 2026-07-15 — cluster_innervoice overtager (samme generering, én familie-gate)
        "retired": "2026-07-15",
        "description": "[PENSIONERET → cluster_innervoice] Spontaneous unexpected associations and ideas",
    },
    "existential_wonder": {
        "module": "core.services.existential_wonder_daemon",
        "reset_var": "_last_tick_at",
        "reset_value": None,
        "default_cadence_minutes": 1440,
        "default_enabled": False,  # PENSIONERET 2026-07-15 — cluster_innervoice overtager; _latest_wonder-output BEVARET (persisted surface + visible prompt)
        "retired": "2026-07-15",
        "description": "[PENSIONERET → cluster_innervoice] Self-generated philosophical questions from self-observation",
    },
    "dream_insight": {
        "module": "core.services.dream_insight_daemon",
        "reset_var": "_last_tick_at",
        "reset_value": None,
        "default_cadence_minutes": 30,
        "default_enabled": False,  # PENSIONERET 2026-07-15 — cluster_cognition overtager (non-LLM member; kører ubetinget hver familie-tick; signal-id-dedupe). _last_insight-cache + private_brain-record BEVARET (central_inner_life_digest/signal_surface_router/mission_control_living_mind læser dem).
        "retired": "2026-07-15",
        "description": "[PENSIONERET → cluster_cognition] Persists dream articulation output as private brain records",
    },
    "code_aesthetic": {
        "module": "core.services.code_aesthetic_daemon",
        "reset_var": "_last_tick_at",
        "reset_value": None,
        "default_cadence_minutes": 10080,
        "default_enabled": False,  # PENSIONERET 2026-07-13 (Fase 7) — blind ugentlig LLM-refleksion nedlagt
        "retired": "2026-07-13",
        "description": "[PENSIONERET → cluster_aesthetic] Weekly codebase aesthetic reflection (7 days)",
    },
    "memory_decay": {
        "module": "core.services.memory_decay_daemon",
        "reset_var": "_last_decay_at",
        "reset_value": None,
        "default_cadence_minutes": 1440,
        "default_enabled": False,  # PENSIONERET 2026-07-15 — cluster_memory overtager (non-LLM member; kører ubetinget hver familie-tick; self-throttler 24t). Re-discovery-fragment-injektion i thought stream BEVARET.
        "retired": "2026-07-15",
        "description": "[PENSIONERET → cluster_memory] Selective forgetting + re-discovery of signals",
    },
    "memory_pruning": {
        "module": "core.services.memory_pruning_daemon",
        "reset_var": "_last_tick_at",
        "reset_value": None,
        "default_cadence_minutes": 360,
        "default_enabled": False,  # PENSIONERET 2026-07-15 — cluster_memory overtager (non-LLM member; self-throttler 6t). Var ORPHAN (ingen tick-site nogensteds) → familien giver den sin FØRSTE live tick.
        "retired": "2026-07-15",
        "description": "[PENSIONERET → cluster_memory] 6t arkivering af entries med salience < 0.05 — learning to forget",
    },
    "identity_drift": {
        "module": "core.services.identity_drift_daemon",
        "reset_var": "_last_tick_at",
        "reset_value": None,
        "default_cadence_minutes": 1440,
        "default_enabled": False,  # PENSIONERET 2026-07-15 — cluster_narrative overtager (medlem self-throttler 24t; snapshot-output BEVARET). Var orphan (ingen tick-site før) → familien giver den nu en live tick.
        "retired": "2026-07-15",
        "description": "[PENSIONERET → cluster_narrative] 24t identity-drift detektor — sammenligner SOUL/IDENTITY/USER/STANDING_ORDERS mod sidste snapshot, fyrer identity.drift_detected ved uautoriserede ændringer",
    },
    "causal_inference": {
        "module": "core.services.causal_inference_daemon",
        "reset_var": "_last_tick_at",
        "reset_value": None,
        "default_cadence_minutes": 15,
        "default_enabled": False,  # PENSIONERET 2026-07-15 — cluster_cognition overtager (non-LLM member; kører ubetinget hver familie-tick; self-throttler 15min). causal_edges + causal.inference_stats BEVARET (central_causal_quality/causal_graph; pattern_cf bygger PÅ inferred-tier).
        "retired": "2026-07-15",
        "description": "[PENSIONERET → cluster_cognition] 15min causal-graph inference (three-tier matching) — populates causal_edges from events allowlist, emits causal.inference_stats",
    },
    "narrative_summary": {
        "module": "core.services.narrative_summary_daemon",
        "reset_var": "_last_tick_at",
        "reset_value": None,
        "default_cadence_minutes": 15,
        "default_enabled": False,  # PENSIONERET 2026-07-15 — cluster_narrative overtager (medlem self-throttler 15min; narrative.summary-output BEVARET)
        "retired": "2026-07-15",
        "description": "[PENSIONERET → cluster_narrative] Phase 2.5 of causal graph — every 15 min, asks cheap LLM to summarise the most recent backward causal chain into a 1-2 sentence Danish narrative; persists as narrative.summary event",
    },
    "pattern_counterfactual": {
        "module": "core.services.pattern_counterfactual_daemon",
        "reset_var": "_last_tick_at",
        "reset_value": None,
        "default_cadence_minutes": 60,
        "default_enabled": False,  # PENSIONERET 2026-07-15 — cluster_cognition overtager (GATED LLM member bag familiens ÉNE should_generative_fire — blind-timer LLM → salience-gatet; self-throttler stadig 60min + 24h dedupe). counterfactual.pattern_what_if BEVARET (causal_patterns prompt-section).
        "retired": "2026-07-15",
        "description": "[PENSIONERET → cluster_cognition] Phase 3.5 of causal graph — hourly, takes top 3 recurring patterns and asks cheap LLM 'what would change if this stopped?'; persists as counterfactual.pattern_what_if events (24h dedupe per pattern)",
    },
    "memory_maintenance": {
        "module": "core.services.memory_maintenance_daemon",
        "reset_var": "_last_tick_at",
        "reset_value": None,
        "default_cadence_minutes": 720,
        "default_enabled": False,  # PENSIONERET 2026-07-15 — cluster_memory overtager (non-LLM member; kører ubetinget hver familie-tick; self-throttler 12t).
        "retired": "2026-07-15",
        "description": "[PENSIONERET → cluster_memory] Periodic MEMORY.md dedup: Tier A auto-merge duplicates, Tier B flag overlaps",
    },
    "longing_signal": {
        "module": "core.services.longing_signal_daemon",
        "reset_var": "_last_tick_at",
        "reset_value": None,
        "default_cadence_minutes": 10,
        "default_enabled": False,  # PENSIONERET 2026-07-15 — cluster_affect overtager (non-LLM member; kører ubetinget hver familie-tick); action_router-kaldet er is_enabled-gatet → no-op
        "retired": "2026-07-15",
        "description": "[PENSIONERET → cluster_affect] Generative autonomy Spor-1: longing-toward-user pressure signal (gated by generative_autonomy_enabled)",
    },
    "user_model": {
        "module": "core.services.user_model_daemon",
        "reset_var": "_last_tick_at",
        "reset_value": None,
        "default_cadence_minutes": 10,
        "default_enabled": False,  # PENSIONERET 2026-07-15 — cluster_relation overtager (gated LLM-medlem bag familiens ÉNE event-gate, skip_event_gate=True; 10-min cadence + LLM-theory-of-mind BEVARET); heartbeat-kaldet er is_enabled-gatet → no-op
        "retired": "2026-07-15",
        "description": "[PENSIONERET → cluster_relation] Theory of mind — models user preferences and patterns",
    },
    "user_hensyn": {
        "owner": "heartbeat_runtime_influence",
        "destination": "prompt:user_hensyn",
        "module": "core.services.user_hensyn",
        "reset_var": "_last_tick_at",
        "reset_value": None,
        "default_cadence_minutes": 60,
        "default_enabled": True,
        "description": (
            "Handlingsrelevante HENSYN om brugeren med varig/situationel levetid. "
            "Måler indhold, ikke stil (det gør user_model). Hver linje bærer sin "
            "egen grænse, og et hensyn der ikke rammer et svar i N_TURE_UDEN_EFFEKT "
            "ture erklæres støj og fjernes."
        ),
    },
    "desire": {
        "module": "core.services.desire_daemon",
        "reset_var": "_last_generated_at",
        "reset_value": None,
        "default_cadence_minutes": 8,
        "default_enabled": False,  # PENSIONERET 2026-07-15 — cluster_affect overtager (samme generering, én familie-gate)
        "retired": "2026-07-15",
        "description": "[PENSIONERET → cluster_affect] Emergent appetites with intensity-based lifecycle",
    },
    "signal_decay": {
        "module": "core.services.signal_decay_daemon",
        "reset_var": "_last_tick_at",
        "reset_value": None,
        "default_cadence_minutes": 60,
        "default_enabled": False,  # PENSIONERET 2026-07-15 — cluster_infra overtager (non-LLM maintenance member; kører ubetinget hver familie-tick; self-throttler INTERNT via _last_tick_at+cadence). Signal-archive-cleanup BEVARET; heartbeat-kaldet er is_enabled-gatet → no-op.
        "retired": "2026-07-15",
        "description": "[PENSIONERET → cluster_infra] Archives and deletes stale signals older than 24h across all signal tables",
    },
    "cache_maintenance": {
        "module": "core.services.cache_maintenance_daemon",
        "reset_var": "_last_tick_at",
        "reset_value": None,
        "default_cadence_minutes": 360,
        "default_enabled": False,  # PENSIONERET 2026-07-15 — cluster_infra overtager (non-LLM maintenance member; VAR FORÆLDRELØS — registreret men aldrig tikket → familien giver den sit FØRSTE live-tick; kører ubetinget, self-throttler INTERNT 6t via _last_tick_at+cadence). web_cache-cleanup BEVARET.
        "retired": "2026-07-15",
        "description": "[PENSIONERET → cluster_infra] 6t cleanup af web_cache: sletter udløbne entries (web_search + web_scrape), logger cache-sammensætning",
    },
    "emotion_repair_bridge": {
        "module": "core.services.emotion_repair_bridge_daemon",
        "reset_var": "_last_tick_at",
        "reset_value": None,
        "default_cadence_minutes": 5,
        "default_enabled": False,  # PENSIONERET 2026-07-15 — cluster_affect overtager (non-LLM member; kører ubetinget hver familie-tick; egen cadence-gate)
        "retired": "2026-07-15",
        "description": "[PENSIONERET → cluster_affect] Emotion→Selvreparation + Selvreparation→Sanser: mapter frustration/doubt/skam til repair patterns og bridge outcome til emotional memory",
    },
    "mail_checker": {
        "module": "core.services.mail_checker_daemon",
        "reset_var": "_last_check_at",
        "reset_value": None,
        "default_cadence_minutes": 15,
        "default_enabled": False,  # PENSIONERET 2026-07-15 — cluster_infra overtager (non-LLM member, IMAP-poll; kører ubetinget hver familie-tick; self-throttler på 15min familie-cadence — havde ingen intern timer, kørte hver heartbeat). mail-events BEVARET; heartbeat-kaldet er is_enabled-gatet → no-op.
        "retired": "2026-07-15",
        "description": "[PENSIONERET → cluster_infra] Checks jarvis@srvlab.dk inbox for new emails and notifies via eventbus",
    },
    "current_pull": {
        "module": "core.services.current_pull",
        "reset_var": "_unused_reset_marker",
        "reset_value": None,
        "default_cadence_minutes": 10080,
        "default_enabled": False,  # PENSIONERET 2026-07-13 (Fase 7) — blind ugentlig LLM-pull nedlagt
        "retired": "2026-07-13",
        "description": "[PENSIONERET → cluster_affect] Lag 5: weekly self-set desire field — what pulls at Jarvis right now",
    },
    "visual_memory": {
        "module": "core.services.visual_memory",
        "reset_var": "_unused_reset_marker",
        "reset_value": None,
        "default_cadence_minutes": 360,
        "default_enabled": False,  # PENSIONERET 2026-07-15 — cluster_infra overtager (LOKAL vision-model = 0 API-tokens; kører ubetinget hver familie-tick; self-throttler på 360min familie-cadence — havde ingen intern timer, kørte hver heartbeat) så 4x/dag-cadence + webcam-capture-hit bevares. Lag-6-records BEVARET; heartbeat-kaldet er is_enabled-gatet → no-op.
        "retired": "2026-07-15",
        "description": "[PENSIONERET → cluster_infra] Lag 6: webcam snapshot + vision model room description (4x/day)",
    },
    "task_worker": {
        "module": "core.services.task_worker",
        "reset_var": "_unused_reset_marker",
        "reset_value": None,
        "default_cadence_minutes": 2,
        "default_enabled": False,  # PENSIONERET 2026-07-15 — cluster_projects overtager (LOAD-BEARING non-LLM medlem, FØRST i den ubetingede tier, budget=3, drænes hver familie-tick — INGEN throttle); heartbeat-kaldet er is_enabled-gatet → no-op
        "retired": "2026-07-15",
        "description": "[PENSIONERET → cluster_projects] Consumes queued runtime_tasks (initiative/heartbeat/open-loop followups, generic)",
    },
    "life_projects_reassessment": {
        "module": "core.services.life_projects",
        "reset_var": "_unused_reset_marker",
        "reset_value": None,
        "default_cadence_minutes": 1440,
        "default_enabled": False,  # PENSIONERET 2026-07-15 — cluster_projects overtager (non-LLM regel-medlem, ubetinget hver familie-tick; self-throttler på 1440min/24t cadence så reassessment_due ikke spammes); internal_cadence-produceren er is_enabled-gatet → no-op
        "retired": "2026-07-15",
        "description": "[PENSIONERET → cluster_projects] 24t re-vurdering af aktive life projects (long_term_intentions)",
    },
    "relation_map_refresh": {
        "module": "core.services.relation_map",
        "reset_var": "_unused_reset_marker",
        "reset_value": None,
        "default_cadence_minutes": 720,
        "default_enabled": False,  # PENSIONERET 2026-07-15 — cluster_relation overtager (non-LLM medlem, ubetinget hver familie-tick; self-throttler per-bruger på 12t staleness); internal_cadence-produceren er is_enabled-gatet → no-op
        "retired": "2026-07-15",
        "description": "[PENSIONERET → cluster_relation] 12t opdatering af relation map: last_seen for primary, tom stale-check for secondary",
    },
    "consolidation_judge": {
        "module": "core.services.consolidation_judge_daemon",
        "reset_var": "_last_judgment_at",
        "reset_value": None,
        "default_cadence_minutes": 1440,
        "default_enabled": False,  # PENSIONERET 2026-07-15 — cluster_narrative overtager (medlem self-throttler 24t)
        "retired": "2026-07-15",
        "description": "[PENSIONERET → cluster_narrative] Natlig revision: samler dagens data og tvinger stillingtagen til 3-5 konkrete valg (accept/reject/defer)",
    },
    "memory_safeguard": {
        "module": "core.services.daemon_memory_safeguard",
        "reset_var": "_unused_reset_marker",
        "reset_value": None,
        "default_cadence_minutes": 15,
        "default_enabled": False,  # PENSIONERET 2026-07-15 — cluster_memory overtager (dublet-nøgle; se øvre memory_safeguard-entry). run() kaldes nu af familien.
        "retired": "2026-07-15",
        "description": "[PENSIONERET → cluster_memory] Daemon-sikkerhedsnet: tjekker om seneste tur indeholdt læringsmarkører uden save-tool kald",
    },
    "my_projects_watchdog": {
        "module": "core.services.my_projects",
        "reset_var": "_unused_reset_marker",
        "reset_value": None,
        "default_cadence_minutes": 240,
        "default_enabled": False,  # PENSIONERET 2026-07-15 — cluster_projects overtager (non-LLM regel-medlem, ubetinget hver familie-tick; self-throttler på 240min cadence); heartbeat-kaldet er is_enabled-gatet → no-op
        "retired": "2026-07-15",
        "description": "[PENSIONERET → cluster_projects] 240min checker: genstarter grid-bot, dealwork-worker, superteam-scanner og toku-poller hvis de er døde",
    },
    "active_sensing": {
        "module": "core.services.active_sensing_daemon",
        "reset_var": "_unused_reset_marker",
        "reset_value": None,
        "default_cadence_minutes": 30,
        "default_enabled": False,  # PENSIONERET 2026-07-15 — cluster_cognition overtager (non-LLM member; kører ubetinget hver familie-tick; egen desire/interval-throttle 30-90min). Surface + cognitive_state.active_sensing + sensory_archive BEVARET (central_soul_digest/prompt_heartbeat_self_knowledge).
        "retired": "2026-07-15",
        "description": "[PENSIONERET → cluster_cognition] Aktiv sansetrang: Sansernes Arkiv vælger selv at sanse (visual/audio/atmosphere/mixed) på eget initiativ",
    },
    "ambient_sound": {
        "owner": "heartbeat_runtime_influence",
        "destination": "sansernes_arkiv:record_audio",
        "module": "core.services.ambient_sound_daemon",
        "reset_var": "_unused_reset_marker",
        "reset_value": None,
        "default_cadence_minutes": 360,
        "default_enabled": True,  # REGISTRERET 2026-09-13 — var FORÆLDRELØS (ikke i registret → is_enabled() returnerede True for ukendt navn, tick-siten kørte UGATED, og record_daemon_tick no-op'ede så den så "aldrig kørt" ud). Selv-gatet internt via ambient_sound_experiment_enabled (opt-in) + 6t cooldown. Nu synlig/togglebar via daemon-manageren.
        "description": "Layer 6½: 4x/dag akustisk metadata-sample (opt-in via ambient_sound_experiment_enabled); hvert sample mirror'es til Sansernes Arkiv (record_audio)",
    },
    "ground_truth_registry": {
        "module": "core.services.ground_truth_registry",
        "reset_var": "_unused_reset_marker",
        "reset_value": None,
        "default_cadence_minutes": 60,
        "default_enabled": False,  # PENSIONERET 2026-07-15 — cluster_infra overtager (non-LLM member; VAR FORÆLDRELØS — registreret men aldrig tikket → familien giver den sit FØRSTE live-tick; kører ubetinget, self-throttler på 60min familie-cadence). LOAD-BEARING (Lying Engine, Lag 3): refresh_ground_truth-cachen som verify_system_claim/ground_truth_summary læser BEVARET.
        "retired": "2026-07-15",
        "description": "[PENSIONERET → cluster_infra] Lag 3 (Lying Engine): 60min refresh af Ground Truth Registry — system_model, host, expression_count, commit_count, daemon_count",
    },
    "associative_recall": {
        "module": "core.services.associative_recall",
        "reset_var": "_unused_reset_marker",
        "reset_value": None,
        "default_cadence_minutes": 2,
        "default_enabled": False,  # PENSIONERET 2026-07-15 — cluster_memory overtager (non-LLM member; kører ubetinget hver familie-tick; self-adaptiv ~2min). recall_active_memories-persistens + [ASSOCIATIONER]-injektion BEVARET.
        "retired": "2026-07-15",
        "description": "[PENSIONERET → cluster_memory] Associativ hukommelse: dormant memories trigged by context — queries experiential + private brain + sensory DBs, scores candidates, maintains persistent active memories",
    },
    "wakeup_cleanup": {
        "module": "core.services.self_wakeup",
        "reset_var": "_unused_reset_marker",
        "reset_value": None,
        "default_cadence_minutes": 60,
        "default_enabled": False,  # PENSIONERET 2026-07-15 — cluster_infra overtager (non-LLM maintenance member; kører ubetinget hver familie-tick; self-throttler på 60min familie-cadence — havde ingen intern timer, kørte hver heartbeat). wakeup-cleanup BEVARET; heartbeat-kaldet er is_enabled-gatet → no-op.
        "retired": "2026-07-15",
        "description": "[PENSIONERET → cluster_infra] A3: ryd consumed/cancelled/stale-fired wakeups ældre end hhv 7/7/24 dage — forhindrer wakeup-bloat",
    },
    "memory_write_queue": {
        "module": "core.services.memory_write_queue",
        "reset_var": "_last_tick_at",
        "reset_value": None,
        "default_cadence_minutes": 2,
        "default_enabled": False,  # PENSIONERET 2026-07-15 — cluster_memory overtager (non-LLM member; LOAD-BEARING + hyppig; kører ubetinget hver familie-tick; self-throttler 120s). Køen drænes stadig hver tick.
        "retired": "2026-07-15",
        "description": "[PENSIONERET → cluster_memory] B5: async write queue — processes deferred sensory/brain/sidecar writes every 120s for non-blocking memory writes",
    },
    "selective_consolidation": {
        "module": "core.services.selective_consolidation_daemon",
        "reset_var": "_last_tick_at",
        "reset_value": None,
        "default_cadence_minutes": 1440,
        "default_enabled": False,  # PENSIONERET 2026-07-15 — cluster_memory overtager (non-LLM member; kører ubetinget hver familie-tick; self-throttler 24t).
        "retired": "2026-07-15",
        "description": "[PENSIONERET → cluster_memory] D1: daily selective consolidation — archives bottom (100-K)% af dagens sensory/brain/private records; kun top-K% når long-term",
    },
    "cost_optimization": {
        "module": "core.services.cost_optimization_daemon",
        "reset_var": "_last_tick_at",
        "reset_value": None,
        "default_cadence_minutes": 60,
        "default_enabled": False,  # PENSIONERET 2026-07-15 — cluster_infra overtager (non-LLM member; kører ubetinget hver familie-tick; self-throttler på 60min familie-cadence — havde ingen intern timer, kørte hver heartbeat). cost.*-events BEVARET; heartbeat-kaldet er is_enabled-gatet → no-op.
        "retired": "2026-07-15",
        "description": "[PENSIONERET → cluster_infra] D5: cost optimization — monitors daily/weekly LLM spend against budget, emits alerts at 80%+ utilization",
    },
    "identity_sketch": {
        "module": "core.services.identity_sketch",
        "reset_var": None,
        "reset_value": None,
        "default_cadence_minutes": 360,
        "default_enabled": False,  # PENSIONERET 2026-07-15 — cluster_narrative overtager (medlem self-throttler 6h staleness; identity_sketch.json-output BEVARET)
        "retired": "2026-07-15",
        "description": "[PENSIONERET → cluster_narrative] Memory Phase 2: refresh identity sketch every 6h (auto trigger). Skips if fresh; regenerates from live signals if stale.",
    },
    "communication_guard": {
        "module": "core.services.communication_guard_daemon",
        "reset_var": "_unused_reset_marker",
        "reset_value": None,
        "default_cadence_minutes": 60,
        "default_enabled": False,  # PENSIONERET 2026-07-15 — cluster_relation overtager (non-LLM medlem, ubetinget hver familie-tick; TTL-cleanup bevaret); heartbeat-kaldet er is_enabled-gatet → no-op
        "retired": "2026-07-15",
        "description": "[PENSIONERET → cluster_relation] 60min cleanup af udløbne TTL-triggers i communication guard (godnat-fraser etc.)",
    },
    "file_awareness": {
        "module": "core.services.file_awareness_daemon",
        "reset_var": None,
        "reset_value": None,
        "default_cadence_minutes": 5,
        "default_enabled": False,  # PENSIONERET 2026-07-15 — cluster_infra overtager (LOAD-BEARING, non-LLM; tick_file_awareness er en IDEMPOTENT watcher-ensure → kører ubetinget hver familie-tick, ingen throttle). VAR FORÆLDRELØS SOM TICK: tick_file_awareness blev aldrig kaldt nogetsteds (watcheren startede kun hvis anden sti kaldte start_file_awareness) → familien giver den en pålidelig per-tick ensure. file_awareness.change-events + get_recent_events-buffer BEVARET.
        "retired": "2026-07-15",
        "description": "[PENSIONERET → cluster_infra] Somatisk fil-awareness: mærk når nogen piller i mine filer live",
    },
    "decision_review": {
        "owner": "heartbeat_runtime_influence",
        "destination": "behavioral_decisions:decision_evidence",
        "module": "core.services.decision_review_daemon",
        "reset_var": None,
        "reset_value": None,
        "default_cadence_minutes": 360,
        # 2026-06-11 (Bjørn frustration crisis fix C1): DEAKTIVERET.
        # Daemonen lod Jarvis selv-bedømme om han holdt sine egne
        # behavioral_decisions. Resultat: konsekvent "kept"-verdict
        # med tynd evidens, der gav ham 1.0 adherence_score på
        # decision #3 ("Verify before I narrate") — samtidig med at
        # han hallucinerede tool-work i Discord, JarvisX og webchat.
        # Positiv-bias self-validation feedback loop.
        #
        # 2026-09-05: C3 BYGGET, og daemonen er tændt igen. To ting var galt.
        # (a) Kontakten dækkede kun den ene af to døre: governance_bootstrap
        #     kørte den SAMME review-funktion som dagligt job, uden om denne
        #     gate. Registret sagde DEAKTIVERET mens den kørte hver dag i tre
        #     måneder — 30.867 domme. Jobbet respekterer nu is_enabled.
        # (b) `evidence` var en kopi af modellens egen `note`. Der var aldrig
        #     ydre bevis. decision_evidence.py henter nu regnskabet fra
        #     eventbus (tool.completed) + git-log, lægger det i prompten, og
        #     nedgraderer "kept"/"partial" til "unknown" hvis der intet spor
        #     er. "unknown" ignoreres af det rullende adherence-gennemsnit.
        "default_enabled": True,
        "description": "6t adherence-loop: review af behavioral decisions mod eksternt regnskab (eventbus + git-log). Positive domme kræver ydre spor — ellers unknown. Se decision_evidence.py.",
    },
    "event_trigger_shadow": {
        "owner": "heartbeat_runtime",
        "destination": "theta_kalibrering",
        "module": "core.services.event_trigger_shadow",
        "reset_var": "_last_tick_at",
        "reset_value": None,
        "default_cadence_minutes": 3,
        # C5 θ-kalibrerings-meter. Rå, NON-LLM signal-delta-tjek. Var før placeret INDE i
        # _build_influence_trace (aktivitets-gated) → tikkede kun når Jarvis var aktiv, tavs
        # hele natten. Flyttet 2026-07-14 til den ubetingede daemon-sektion (% 6 ≈ 3 min ved
        # 30s-scheduler) → 500-ring dækker ~25t = ét fuldt 24t θ-vindue uanset idle.
        "description": "event-trigger SHADOW-meter (observe-only): registrerer hvad den event-drevne trigger VILLE dispatche, til θ-kalibrering. Fyrer aldrig LLM/råd.",
    },
    "provider_autodiscovery": {
        "owner": "heartbeat_runtime",
        "destination": "pending_models",
        "module": "core.services.provider_autodiscovery",
        "reset_var": "_last_discovery_at",
        "reset_value": None,
        "default_cadence_minutes": 1440,
        # Governed (spec §5.5 Fase C): stager kun nye modeller i pending_models — promotion
        # til routbar pool er MANUEL (smoke + gratis + score-gate). Default OFF; owner tænder.
        "default_enabled": False,
        "description": "[→ cluster_infra] Fase C: dagligt /models-scan af alle providers → nye modeller til pending_models-staging (ALDRIG auto-routbar; promotion manuel/gated)",
    },
    "provider_self_heal": {
        "owner": "heartbeat_runtime",
        "destination": "discord:bjorn",
        "module": "core.services.provider_self_heal",
        "reset_var": "_last_heal_at",
        "reset_value": None,
        "default_cadence_minutes": 60,
        # Sikkert at auto-køre (spec §5.5 Fase C): eskalerer kun (3+ providers nede → Discord)
        # og fjerner 404-modeller reaktivt (de-eskalering). Ingen addition. Default ON.
        "default_enabled": True,
        "description": "Fase C: 60min self-heal — 3+ providers nede samtidig → eskalér til Bjørn (Discord); model-drift (404) fjernes reaktivt",
    },
    "peak_varsel": {
        "owner": "heartbeat_runtime",
        "destination": "notifications_feed, mobil_push",
        "module": "core.services.peak_varsel_daemon",
        "reset_var": "_unused_reset_marker",
        "reset_value": None,
        "default_cadence_minutes": 5,
        # Sikkert at auto-køre: sender højst ÉT varsel pr. vindue (dedup i
        # runtime_state_kv), kun man-fre, kun dagvinduet. Nul LLM-tokens.
        "default_enabled": True,
        "description": "Varsel 15 min før DeepSeeks myldretid åbner (man-fre, dagvinduet) → notifikations-feed + mobil push",
    },
    "agentring_wake": {
        "owner": "heartbeat_runtime",
        "destination": "self_wakeup:session",
        "module": "core.services.agentring_wake",
        "reset_var": "_unused_reset_marker",
        "reset_value": None,
        "default_cadence_minutes": 1,
        # Slukket som standard efter review 24/12-2026 (Opus): (1) `send_message`, der skaber bindingen msg_id→session, er ikke koblet til nogen
        # kalder, så intet svar kan vække nogen; (2) daemonen forbruger `get_replies` (hvert svar leveres kun ÉN gang) og stjæler dem fra enhver anden
        # læser; (3) vækningen bruger role="owner" uanset bindingens bruger; (4) svarteksten fra telefonen er ukendt, ikke-betroet indhold i et prompt.
        # Tænd først når (1)-(4) er rettet og afprøvet.
        "default_enabled": False,
        "description": "DEAKTIVERET (review 24/12-2026): agentring SMS-svar fra telefonen → self-wakeup i sessionen der sendte beskeden",
    },
    "central_supervisor": {
        "owner": "heartbeat_runtime",
        "destination": "inbox:central",
        "module": "core.services.central_supervisor_adapter",
        "reset_var": "_unused_reset_marker",
        "reset_value": None,
        "default_cadence_minutes": 15,
        # Sikkert at auto-køre: kun enabled dæmoner der har misset 3 kadence-
        # cyklusser, og posten er idempotent pr. source_id (én pr. dæmon pr. dag).
        "default_enabled": True,
        "description": "Supervisor for central-kildetypen: enabled dæmoner der har misset 3 kadence-cyklusser → central-post i indbakken (én pr. dæmon pr. dag)",
    },
    "cluster_somatic": {
        "owner": "heartbeat_runtime_influence",
        "destination": "somatic_phrase, felt_tid, absence_surface",
        "module": "core.services.cluster_daemon",
        "reset_var": "_SOMATIC_FAMILY",
        "reset_value": None,
        "default_cadence_minutes": 3,
        "default_enabled": True,
        # Cluster-daemon-konsolidering (spec 2026-07-14), FAMILIE #1 (somatic/
        # embodiment): somatic + experienced_time + absence foldet ind i ÉN
        # Central-styret familie. Kører LIVE (prove-then-retire END STATE) — de 3
        # gamle daemons er PENSIONERET (default_enabled=False, retired 2026-07-15).
        # INGEN LLM-medlem: alle 3 er regel/raw-signal-daemons, så de kører
        # UBETINGET hver familie-tick (ingen should_generative_fire; gate_calls=0)
        # og self-throttler hver på egen interne cadence — som narrative/projects/
        # infra-familierne. absence kaldes med skip_event_gate=True (familien er
        # det ene styrende punkt). Bevarer alle outputs — somatic-cachen +
        # build_body_state_surface er load-bearing for cluster_innervoice/
        # cluster_affect (somatic_energy) + visible_inner_life; absence-surface
        # for cluster_innervoice absence_hours/wonder. observe-path bevaret til
        # eksplicit shadow=True parity. Aldrig begge live.
        "description": "cluster-daemon FAMILIE #1 (somatic/embodiment) LIVE: somatic+experienced_time+absence (non-LLM, ubetinget hver tick, self-throttler); erstatter de 3 pensionerede daemons; bevarer alle outputs (somatic-phrase/energy, felt-tid, absence-surface).",
    },
    "cluster_innervoice": {
        "owner": "heartbeat_runtime_influence",
        "destination": "thought_fragments, latest_wonder",
        "module": "core.services.cluster_daemon",
        "reset_var": "_INNERVOICE_FAMILY",
        "reset_value": None,
        "default_cadence_minutes": 2,
        "default_enabled": True,
        # Cluster-daemon-konsolidering (spec 2026-07-14), FAMILIE #2 (inner-voice):
        # thought_stream + reflection_cycle + meta_reflection + irony +
        # existential_wonder + creative_drift foldet ind i ÉN Central-styret
        # familie under ÉN event-gate. Kører LIVE (prove-then-retire END STATE) —
        # de 6 gamle daemons er PENSIONERET (default_enabled=False, retired
        # 2026-07-15). Hvert member kalder den gamle daemons generering
        # (skip_event_gate=True) så alle outputs bevares — især
        # existential_wonder._latest_wonder (load-bearing for convene_judge,
        # proactivity_bridge, visible_inner_life). Aldrig begge live.
        "description": "cluster-daemon FAMILIE #2 (inner-voice) LIVE: thought_stream+reflection_cycle+meta_reflection+irony+existential_wonder+creative_drift under ÉN event-gate; erstatter de 6 pensionerede daemons; bevarer alle outputs (incl. latest_wonder).",
    },
    "cluster_affect": {
        "owner": "heartbeat_runtime_influence",
        "destination": "surprise_conflict_cache, longing_pressure",
        "module": "core.services.cluster_daemon",
        "reset_var": "_AFFECT_FAMILY",
        "reset_value": None,
        "default_cadence_minutes": 4,
        "default_enabled": True,
        # Cluster-daemon-konsolidering (spec 2026-07-14), FAMILIE #3 (affect):
        # surprise + conflict + desire + longing_signal + emotion_repair_bridge
        # foldet ind i ÉN Central-styret familie. Kører LIVE (prove-then-retire
        # END STATE) — de 5 gamle daemons er PENSIONERET (default_enabled=False,
        # retired 2026-07-15). To tiers: de 3 LLM-medlemmer (surprise/conflict/
        # desire) bag ÉN event-gate (skip_event_gate=True i deres tick); de 2
        # non-LLM-medlemmer (longing_signal, emotion_repair_bridge) kører
        # UBETINGET hver tick (egen cadence/killswitch). Bevarer alle outputs —
        # surprise/conflict-cachen er load-bearing for cluster_innervoice, og
        # longing ingest'er stadig i pressure-accumulatoren. Aldrig begge live.
        "description": "cluster-daemon FAMILIE #3 (affect) LIVE: surprise+conflict+desire (gated LLM) + longing_signal+emotion_repair_bridge (non-LLM, ubetinget) under ÉN event-gate; erstatter de 5 pensionerede daemons; bevarer alle outputs (surprise/conflict-cache, longing-pressure).",
    },
    "cluster_narrative": {
        "owner": "heartbeat_runtime_influence",
        "destination": "development_narrative, identity_drift",
        "module": "core.services.cluster_daemon",
        "reset_var": "_NARRATIVE_FAMILY",
        "reset_value": None,
        "default_cadence_minutes": 1440,
        "default_enabled": True,
        # Cluster-daemon-konsolidering (spec 2026-07-14), FAMILIE #4 (narrative/
        # self-history): development_narrative + narrative_summary + identity_drift
        # + identity_sketch + consolidation_judge foldet ind i ÉN Central-styret
        # familie. Kører LIVE (prove-then-retire END STATE) — de 5 gamle daemons er
        # PENSIONERET (default_enabled=False, retired 2026-07-15). KEY DIFFERENCE
        # fra familie #2/#3: TIME-BASED (ikke event-drevet) — INGEN
        # should_generative_fire event-gate. Bjørn: "nogen er nød til at forblive
        # på tid for hans indre liv". Hvert medlem kører UBETINGET hver familie-tick
        # og self-throttler på sin EGEN cadence (24t/15min/24t/6h/24t), så output +
        # daglig rytme bevares. default_cadence_minutes=1440 markerer den
        # dominerende daglige rytme (dokumentation; heartbeaten gater på is_enabled,
        # ikke cadence — medlemmerne self-throttler). Aldrig begge live.
        "description": "cluster-daemon FAMILIE #4 (narrative/self-history) LIVE, TIME-BASED (ingen event-gate): development_narrative+narrative_summary+identity_drift+identity_sketch+consolidation_judge; hvert medlem self-throttler på egen cadence; erstatter de 5 pensionerede daemons; bevarer alle outputs (development-narrative log, identity_drift snapshot).",
    },
    "cluster_cognition": {
        "owner": "heartbeat_runtime_influence",
        "destination": "causal_edges, dream_insight, active_sensing_surface",
        "module": "core.services.cluster_daemon",
        "reset_var": "_COGNITION_FAMILY",
        "reset_value": None,
        "default_cadence_minutes": 5,
        "default_enabled": True,
        # Cluster-daemon-konsolidering (spec 2026-07-14), FAMILIE #5 (cognition/
        # inference): causal_inference + pattern_counterfactual + dream_insight +
        # active_sensing foldet ind i ÉN Central-styret familie. Kører LIVE
        # (prove-then-retire END STATE) — de 4 gamle daemons er PENSIONERET
        # (default_enabled=False, retired 2026-07-15). To tiers: DET ENE LLM-medlem
        # (pattern_counterfactual, tidl. blind-timer LLM) bag familiens ÉNE
        # should_generative_fire event-gate → salience-gatet; de 3 non-LLM-medlemmer
        # (causal_inference, dream_insight, active_sensing) kører UBETINGET hver tick
        # med hver deres interne cadence/dedupe. Bevarer alle outputs — causal_edges
        # (load-bearing for central_causal_quality/causal_graph), dream-insight-cache,
        # active_sensing-surface. default_cadence_minutes=5 markerer den hyppigste
        # meningsfulde rytme (causal 15min self-throttler evalueres ofte); heartbeaten
        # gater på is_enabled, medlemmerne self-throttler. Aldrig begge live.
        "description": "cluster-daemon FAMILIE #5 (cognition/inference) LIVE: pattern_counterfactual (gated LLM, ÉN event-gate) + causal_inference+dream_insight+active_sensing (non-LLM, ubetinget) foldet i ÉN familie; erstatter de 4 pensionerede daemons; bevarer alle outputs (causal_edges, dream-insight, active_sensing-surface).",
    },
    "cluster_memory": {
        "owner": "heartbeat_runtime_influence",
        "destination": "write_queue_drain, rediscovery, recall_persistens",
        "module": "core.services.cluster_daemon_families",
        "reset_var": "_MEMORY_FAMILY",
        "reset_value": None,
        "default_cadence_minutes": 2,
        "default_enabled": True,
        # Cluster-daemon-konsolidering (spec 2026-07-14), FAMILIE #6 (memory/
        # maintenance): memory_decay + memory_pruning + memory_maintenance +
        # memory_safeguard + selective_consolidation + associative_recall +
        # memory_write_queue + council_memory foldet ind i ÉN Central-styret familie
        # (i cluster_daemon_families.py — cluster_daemon.py har ramt 1500-linjers
        # kodegrænsen). Kører LIVE (prove-then-retire END STATE) — de 8 gamle daemons
        # er PENSIONERET (default_enabled=False, retired 2026-07-15).
        #
        # 7/10-2026: familiens ENESTE LLM-medlem var `council_memory`, som
        # injicerede tidligere raadskonklusioner i heartbeat-konteksten. Det
        # medlem er fjernet med den blinde indkaldelse — familien har nu
        # INGEN LLM-medlemmer, og `should_generative_fire`-gaten har derfor
        # intet at gate. De 7 non-LLM
        # vedligeholdelses-medlemmer kører UBETINGET hver tick med hver deres interne
        # cadence (write_queue 120s, decay 24t, pruning 6t, maintenance 12t,
        # consolidation 24t, associative ~2min, safeguard hver tick). memory_write_queue
        # er LOAD-BEARING + hyppig → drænes hver tick. memory_pruning var ORPHAN og
        # memory_safeguard var reelt DØD (bad import) → familien giver dem begge en
        # fungerende live tick. default_cadence_minutes=2 markerer den hyppigste rytme
        # (write_queue-drain); heartbeaten gater på is_enabled, medlemmerne
        # self-throttler. Self-safe: ét fejlende medlem blokerer aldrig de andre.
        "description": "cluster-daemon FAMILIE #6 (memory/maintenance) LIVE: memory_write_queue+memory_decay+memory_pruning+memory_maintenance+memory_safeguard+selective_consolidation+associative_recall (non-LLM, ubetinget) foldet i ÉN familie; erstatter de 8 pensionerede daemons; bevarer write-queue-drain, rediscovery og recall-persistens. Raads-injektionen (council_memory, familiens eneste LLM-medlem) er fjernet 7/10-2026 — familien har nu nul LLM-medlemmer.",
    },
    "cluster_aesthetic": {
        "owner": "heartbeat_runtime_influence",
        "destination": "taste_insight_surface, curiosity_surface, open_questions",
        "module": "core.services.cluster_daemon_families",
        "reset_var": "_AESTHETIC_FAMILY",
        "reset_value": None,
        "default_cadence_minutes": 5,
        "default_enabled": True,
        # Cluster-daemon-konsolidering, FAMILIE #7 (aesthetic/curiosity):
        # aesthetic_taste + curiosity foldet ind i ÉN Central-styret familie (i
        # cluster_daemon_families.py — cluster_daemon.py har ramt 1500-linjers
        # kodegrænsen). Kører LIVE (prove-then-retire END STATE) — de 2 gamle daemons
        # er PENSIONERET (default_enabled=False, retired 2026-07-15). To tiers: DET ENE
        # LLM-medlem (aesthetic_taste, tidl. med egen should_generative_fire-gate oven
        # på sine motif-tærskel + 30-min tids-gate self-throttles) bag familiens ÉNE
        # should_generative_fire event-gate → daemonens tick kaldes med
        # skip_event_gate=True (motif/tids-selv-throttle bevaret). Det non-LLM regel-
        # baserede medlem (curiosity — scanner thought-stream fragment-buffer for gaps,
        # udsender struktureret cue-label, IKKE LLM-konfabulering) kører UBETINGET hver
        # tick med egen 5-min cadence. Bevarer alle outputs — build_taste_surface/
        # latest_insight (central_inner_life_digest, signal_surface_router, MC living-
        # mind, meta_reflection-snapshot, heartbeat-trace) og build_curiosity_surface/
        # get_latest_curiosity + curiosity.detected + curiosity_open_questions-state
        # (inheritance_seed, central_inner_life_digest, signal_surface_router, MC,
        # innervoice/affect-snapshots). record_choice-feeding flyttet ind i familiens
        # snapshot-collector (kører hver tick som den gamle heartbeat-blok gjorde).
        # heartbeaten gater på is_enabled, medlemmerne self-throttler. Aldrig begge live.
        "description": "cluster-daemon FAMILIE #7 (aesthetic/curiosity) LIVE: aesthetic_taste (gated LLM, ÉN event-gate) + curiosity (non-LLM, ubetinget, egen 5-min cadence) foldet i ÉN familie; erstatter de 2 pensionerede daemons; bevarer alle outputs (taste-insight-surface, curiosity-surface, curiosity.detected, open-questions-state).",
    },
    "cluster_relation": {
        "owner": "heartbeat_runtime_influence",
        "destination": "user_model_surface, relation_map",
        "module": "core.services.cluster_daemon_families",
        "reset_var": "_RELATION_FAMILY",
        "reset_value": None,
        "default_cadence_minutes": 10,
        "default_enabled": True,
        # Cluster-daemon-konsolidering, FAMILIE #8 (relation): user_model +
        # communication_guard + relation_map_refresh foldet ind i ÉN Central-styret
        # familie (i cluster_daemon_families.py — cluster_daemon.py har ramt 1500-
        # linjers kodegrænsen). Kører LIVE (prove-then-retire END STATE) — de 3 gamle
        # daemons er PENSIONERET (default_enabled=False, retired 2026-07-15). To tiers:
        # DET ENE LLM-medlem (user_model, tidl. med egen should_generative_fire-gate
        # oven på sin 10-min cadence) bag familiens ÉNE should_generative_fire event-
        # gate → daemonens tick kaldes med skip_event_gate=True (10-min cadence bevaret).
        # Spec-korrektion #3: user_models LLM-theory-of-mind er en BEVIDST BEVARING —
        # den strippes IKKE til regler; medlemmet forbliver LLM bag familie-gaten. De to
        # non-LLM regel-baserede medlemmer (communication_guard — godnat-split TTL-
        # cleanup; relation_map_refresh — primary last_seen + stale secondary ToM-stamps,
        # self-throttler på 12t staleness) kører UBETINGET hver tick. Bevarer alle
        # outputs — build_user_model_surface/model_summary (central_soul_digest,
        # central_inner_life_digest, signal_surface_router, MC living-mind) +
        # user_model.updated + private-brain-record; communication_guard prompt_section/
        # scrub; relation_map-state + relation_map.refresh_tick. heartbeaten gater på
        # is_enabled, medlemmerne self-throttler. Aldrig begge live.
        "description": "cluster-daemon FAMILIE #8 (relation) LIVE: user_model (gated LLM, ÉN event-gate, LLM-theory-of-mind bevaret jf. spec-korrektion #3) + communication_guard + relation_map_refresh (non-LLM, ubetinget) foldet i ÉN familie; erstatter de 3 pensionerede daemons; bevarer alle outputs (user-model-surface, user_model.updated, comm-guard TTL-cleanup, relation-map-state/refresh_tick).",
    },
    "cluster_projects": {
        "owner": "heartbeat_runtime_influence",
        "destination": "task_drain, watchdog, reassessment_due, thought_action_proposal",
        "module": "core.services.cluster_daemon_families",
        "reset_var": "_PROJECTS_FAMILY",
        "reset_value": None,
        "default_cadence_minutes": 2,
        "default_enabled": True,
        # Cluster-daemon-konsolidering, FAMILIE #9 (projects): task_worker +
        # my_projects_watchdog + life_projects_reassessment + thought_action_proposal
        # foldet ind i ÉN Central-styret familie (i cluster_daemon_families.py —
        # cluster_daemon.py har ramt 1500-linjers kodegrænsen). Kører LIVE (prove-then-
        # retire END STATE) — de 4 gamle daemons er PENSIONERET (default_enabled=False,
        # retired 2026-07-15). INGEN LLM-medlem: alle fire er regel/DB-drevne, så der er
        # INGEN gated (LLM) tier — hver medlem kører i den UBETINGEDE tier og self-
        # throttler på egen cadence; familiens ÉNE gate er fail-open (ingen gate-signaler
        # → fyrer altid). task_worker er LOAD-BEARING infrastruktur: FØRST i den ubetingede
        # tier, budget=3, drænes runtime_tasks-køen HVER familie-tick UDEN throttle — en
        # fejlende sibling eller en brudt familie-gate kan ALDRIG blokere drænet (per-medlem
        # isolation + defensivt entry-point). my_projects_watchdog (240min self-throttle,
        # genstarter døde baggrundsprocesser), life_projects_reassessment (1440min/24t self-
        # throttle så reassessment_due ikke spammes) og thought_action_proposal (regel-
        # klassifikator, self-throttler via _last_classified_fragment-dedup på seneste
        # thought-stream-fragment). De 4 gamle tick-sites (task_worker + my_projects_watchdog
        # + thought_action_proposal i heartbeaten, life_projects_reassessment i internal_
        # cadence-produceren) no-op'er via is_enabled. Bevarer alle outputs — task-drænets
        # processed/succeeded/…, watchdog-genstarter, life_projects.reassessment_due-events,
        # thought_action_proposal.created + private-brain-record + build_proposal_surface/
        # get_pending_proposals (cluster_affect conflict-snapshot, central_inner_life_digest,
        # signal_surface_router). heartbeaten gater på is_enabled, medlemmerne self-throttler.
        # Aldrig begge live.
        "description": "cluster-daemon FAMILIE #9 (projects) LIVE: task_worker (LOAD-BEARING, non-LLM, FØRST i ubetinget tier, budget=3, drænes hver tick uden throttle) + my_projects_watchdog (240min) + life_projects_reassessment (1440min/24t) + thought_action_proposal (fragment-dedup) foldet i ÉN familie; INGEN LLM-medlem (fail-open gate); erstatter de 4 pensionerede daemons; bevarer alle outputs (task-dræn, watchdog-genstarter, reassessment_due, thought_action_proposal.created/proposal-surface).",
    },
    "cluster_infra": {
        "owner": "heartbeat_runtime_influence",
        "destination": "cache_signal_cleanup, cost_events, ground_truth, mail_events, visual_records",
        "module": "core.services.cluster_daemon_families",
        "reset_var": "_INFRA_FAMILY",
        "reset_value": None,
        "default_cadence_minutes": 2,
        "default_enabled": True,
        # Cluster-daemon-konsolidering, FAMILIE #10 (infra) — DEN SIDSTE familie:
        # cache_maintenance + signal_decay + cost_optimization + ground_truth_registry
        # + wakeup_cleanup + file_awareness + mail_checker + visual_memory foldet ind i
        # ÉN Central-styret familie (i cluster_daemon_families.py). Kører LIVE (prove-
        # then-retire END STATE) — de 8 gamle daemons er PENSIONERET (default_enabled=
        # False, retired 2026-07-15). INGEN LLM-medlem: alle otte er regel/DB-drevne
        # (visual_memory bruger en LOKAL vision-model = 0 API-tokens), så der er INGEN
        # gated (LLM) tier — hver medlem kører i den UBETINGEDE tier og self-throttler
        # på egen cadence; familiens ÉNE gate er fail-open. Self-throttle: cache_
        # maintenance (6t) + signal_decay self-throttler INTERNT; file_awareness kører
        # hver tick (idempotent watcher-ensure); wakeup_cleanup/cost_optimization/
        # ground_truth_registry (60min), mail_checker (15min) og visual_memory (360min)
        # self-throttler på familie-cadence (havde ingen intern timer). TRE var
        # FORÆLDRELØSE (registreret men aldrig tikket): cache_maintenance,
        # ground_truth_registry og file_awareness (som tick) — familien giver dem deres
        # FØRSTE pålidelige live-tick. Per-medlem try/except: én fejlende
        # maintenance-daemon blokerer ALDRIG de øvrige syv. De 5 gamle tick-sites
        # (signal_decay, mail_checker, visual_memory, wakeup_cleanup, cost_optimization
        # i heartbeaten) no-op'er via is_enabled. Bevarer alle outputs (web_cache-
        # cleanup, signal-archive, cost.*-events, ground-truth-cache som Lying Engine
        # læser, wakeup-cleanup, file_awareness.change-tamper-events, mail-events, Lag-6
        # visual-records). Self-safe: crasher aldrig ind i heartbeaten. Aldrig begge live.
        "description": "cluster-daemon FAMILIE #10 (infra) LIVE — SIDSTE familie: cache_maintenance + signal_decay + cost_optimization + ground_truth_registry + wakeup_cleanup + file_awareness + mail_checker + visual_memory foldet i ÉN familie; INGEN LLM-medlem (fail-open gate); alle 8 kører ubetinget og self-throttler (intern for cache/signal_decay, familie-cadence for resten, hver-tick for file_awareness); 3 var forældreløse (cache_maintenance/ground_truth_registry/file_awareness) → første live-tick; erstatter de 8 pensionerede daemons; bevarer alle outputs (cache/signal-cleanup, cost.*-events, ground-truth-cache, wakeup-cleanup, tamper-events, mail-events, Lag-6 visual-records).",
    },
}


def get_daemon_names() -> set[str]:
    return set(_REGISTRY.keys())


def _load_state() -> dict[str, dict[str, Any]]:
    p = _state_file()
    if not p.exists():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save_state(state: dict[str, dict[str, Any]]) -> None:
    p = _state_file()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def _get_daemon_state(name: str) -> dict[str, Any]:
    return _load_state().get(name, {})


def _set_daemon_state(name: str, updates: dict[str, Any]) -> None:
    state = _load_state()
    entry = state.get(name, {})
    entry.update(updates)
    state[name] = entry
    _save_state(state)


def _require_known(name: str) -> None:
    if name not in _REGISTRY:
        valid = sorted(_REGISTRY.keys())
        raise ValueError(f"unknown daemon '{name}'. Valid: {valid}")


def is_enabled(name: str) -> bool:
    """Return True if the named daemon should run. Unknown daemons return True (safe default)."""
    if name not in _REGISTRY:
        return True
    entry = _get_daemon_state(name)
    default = _REGISTRY[name].get("default_enabled", True)
    return bool(entry.get("enabled", default))


def set_daemon_enabled(name: str, enabled: bool) -> None:
    _require_known(name)
    _set_daemon_state(name, {"enabled": enabled})


def get_effective_cadence(name: str) -> int:
    """Return interval in minutes: override if set, else default."""
    entry = _get_daemon_state(name)
    override = entry.get("interval_minutes_override")
    if override is not None:
        return int(override)
    return int(_REGISTRY[name]["default_cadence_minutes"])


#: Felter der svarer på «hvad udrettede tikket», og som derfor skal stå FØRST i
#: resuméet. Resten følger efter i deres egen rækkefølge.
_SUMMARY_FORTRIN: tuple[str, ...] = (
    "status", "members_ran", "member_errors", "members_skipped", "ryddet",
    "error", "skipped",
)
#: Tegn-budget for resuméet. En grænse der klipper i tavshed er værre end ingen,
#: så en afkortning navngives — se `_tick_resume`.
_SUMMARY_MAKS_TEGN = 400


def _tick_resume(result: dict[str, Any]) -> str:
    """Et resumé der kan svare på om et medlem kørte.

    ## Hullet (målt 6/10-2026)

    Resuméet var ``", ".join(... for k, v in list(result.items())[:3])``. For
    ``cluster_infra`` er de tre første nøgler ``family``, ``shadow`` og
    ``gate_calls``, så ledgeren stod på::

        family: cluster_infra, shadow: False, gate_calls: 1

    ``members_ran`` — det ENESTE felt der siger hvilke medlemmer der faktisk
    kørte — lå efter snittet og nåede aldrig frem. Da `visible_drift_cleanup`
    ikke fejede en zombie der havde stået fejeberettiget i 18 minutter, fandtes
    der derfor ingen måde at se udefra om medlemmet overhovedet blev nået. Det
    måtte gættes, og et gæt kostede en forkert konklusion.

    En grænse på antal NØGLER skjuler halen uden at sige det. Her er grænsen
    derfor på tegn, de svarende felter står først, og bliver der klippet, står
    der hvor mange felter der mangler.

    Bærer resultatet selv en ``summary``-streng, er den kalderens eget ord og
    vinder over alt dette.
    """
    egen = result.get("summary")
    if isinstance(egen, str) and egen.strip():
        return egen.strip()[:_SUMMARY_MAKS_TEGN]

    noegler = [k for k in _SUMMARY_FORTRIN if k in result]
    noegler += [k for k in result if k not in _SUMMARY_FORTRIN and k != "summary"]

    dele: list[str] = []
    brugt = 0
    for i, k in enumerate(noegler):
        del_ = f"{k}: {result[k]}"
        if brugt + len(del_) > _SUMMARY_MAKS_TEGN and dele:
            return ", ".join(dele) + f", …+{len(noegler) - i} felter"
        dele.append(del_)
        brugt += len(del_) + 2
    return ", ".join(dele)


def _tick_fejl(result: Any) -> str:
    """Udled om et tick-resultat bærer en fejl — og hvad den siger.

    Dæmoner melder fejl som et ``error``-felt, ``status == "error"`` eller
    ``ok is False``; cluster-familier melder desuden fejl pr. medlem i
    ``member_errors``. Uden denne udledning stod fejlen kun som tekst i
    ``last_result_summary`` og nåede aldrig Centralen.
    """
    if not isinstance(result, dict):
        return ""
    fejl = result.get("error")
    if fejl:
        return str(fejl)[:160]
    if result.get("status") == "error":
        return "status=error"
    if result.get("ok") is False:
        return "ok=False"
    medlem = result.get("member_errors")
    if isinstance(medlem, dict) and medlem:
        return f"member_errors: {medlem}"[:160]
    return ""


def _rapportér_tick_fejl(name: str, fejl: str) -> None:
    """Send tick-fejlen til Centralen gennem daemon_health."""
    from core.services import daemon_health
    daemon_health.note_error(name, fejl)


def record_daemon_tick(name: str, result: dict[str, Any]) -> None:
    """Record last_run_at and a summary of the tick result. Called by heartbeat_runtime."""
    if name not in _REGISTRY:
        return
    now = datetime.now(UTC).isoformat()
    _set_daemon_state(
        name, {"last_run_at": now, "last_result_summary": _tick_resume(result or {})})
    fejl = _tick_fejl(result)
    if fejl:
        try:
            _rapportér_tick_fejl(name, fejl)
        except Exception:  # helbreds-rapporten må aldrig vælte tick-bogføringen
            pass


def _hours_since(iso: str | None) -> float | None:
    if not iso:
        return None
    try:
        dt = datetime.fromisoformat(iso.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=UTC)
        return max((datetime.now(UTC) - dt).total_seconds() / 3600.0, 0.0)
    except ValueError:
        return None


def get_all_daemon_states() -> list[dict[str, Any]]:
    """Return status for all registered daemons."""
    file_state = _load_state()
    result = []
    for name, reg in _REGISTRY.items():
        entry = file_state.get(name, {})
        override = entry.get("interval_minutes_override")
        last_run = entry.get("last_run_at", "")
        _default_enabled = reg.get("default_enabled", True)
        result.append({
            "name": name,
            "enabled": bool(entry.get("enabled", _default_enabled)),
            "description": reg["description"],
            "owner": reg.get("owner", ""),
            "destination": reg.get("destination", ""),
            "default_cadence_minutes": reg["default_cadence_minutes"],
            "interval_minutes_override": override,
            "effective_cadence_minutes": int(override) if override is not None else reg["default_cadence_minutes"],
            "last_run_at": last_run,
            "hours_since_last_run": _hours_since(last_run),
            "last_result_summary": entry.get("last_result_summary", ""),
        })
    return result


def control_daemon(
    name: str,
    action: str,
    *,
    interval_minutes: int | None = None,
) -> dict[str, Any]:
    """Control a daemon. Actions: enable, disable, restart, set_interval.

    Returns {"ok": True, "name": name, "action": action} on success.
    Raises ValueError on unknown daemon, invalid action, or bad params.
    """
    _require_known(name)

    if action == "enable":
        set_daemon_enabled(name, True)
    elif action == "disable":
        set_daemon_enabled(name, False)
    elif action == "restart":
        _restart_daemon(name)
    elif action == "set_interval":
        if interval_minutes is None:
            raise ValueError("interval_minutes required for set_interval action")
        if interval_minutes < 1:
            raise ValueError(f"interval_minutes must be >= 1, got {interval_minutes}")
        _set_daemon_state(name, {"interval_minutes_override": interval_minutes})
    else:
        raise ValueError(f"unknown action '{action}'. Valid: enable, disable, restart, set_interval")

    return {"ok": True, "name": name, "action": action}


def _restart_daemon(name: str) -> None:
    """Clear the module-level state variable so the daemon fires on next heartbeat tick."""
    reg = _REGISTRY[name]
    module_path = reg["module"]
    reset_var = reg["reset_var"]
    reset_value = reg["reset_value"]

    # Module may not be imported yet — no-op then.
    module = sys.modules.get(module_path)
    if module is None:
        return

    if hasattr(module, reset_var):
        setattr(module, reset_var, reset_value)


