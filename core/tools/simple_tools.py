"""Simple, general-purpose tools for Jarvis visible lane.

Eight tools that cover everything Jarvis needs. Permission logic lives
here in the runtime, not in the prompt. Models call tools via native
function calling; the runtime decides what to approve.
"""

from __future__ import annotations

import asyncio
import html
import json
import logging
import os
import re
import shlex
import subprocess
import threading
import time
from pathlib import Path
from typing import Any
from urllib import error as urllib_error
from urllib import request as urllib_request

from core.eventbus.bus import event_bus
from core.tools.tool_call_telemetry import (
    byg_completed_payload,
    er_internt_kald,
    udgiv_tool_invoked,
)
from core.services.self_critique_runtime import read_self_docs
from core.services.tool_result_store import get_tool_result
from core.runtime.config import JARVIS_HOME, PROJECT_ROOT
from core.runtime.workspace_paths import shared_dir
from core.tools import geolocation_tools as _geo_tools
from core.tools.git_command_classification import (
    _READ_ONLY_GIT_SUBCOMMANDS,
    is_read_only_git_command,
)
from core.tools.browser_tools import (
    BROWSER_TOOL_DEFINITIONS,
    _exec_browser_navigate,
    _exec_browser_read,
    _exec_browser_click,
    _exec_browser_type,
    _exec_browser_submit,
    _exec_browser_screenshot,
    _exec_browser_find_tabs,
    _exec_browser_switch_tab,
)

logger = logging.getLogger(__name__)
logger.setLevel(logging.DEBUG)  # DIAGNOSTIC: enable bridge debug logging

from core.tools.media_tool_registry import (
    COMFYUI_TOOL_DEFINITIONS,
    MEDIA_TOOL_HANDLERS,
    MERMAID_TOOL_DEFINITIONS,
    NANO_BANANA_TOOL_DEFINITIONS,
    OPENROUTER_IMAGE_TOOL_DEFINITIONS,
    POLLINATIONS_TOOL_DEFINITIONS,
    VEO_VIDEO_TOOL_DEFINITIONS,
    _exec_comfyui_history,
    _exec_comfyui_objects,
    _exec_comfyui_status,
    _exec_comfyui_workflow,
    _exec_nano_banana_image,
    _exec_nano_banana_image_edit,
    _exec_openrouter_image,
    _exec_openrouter_image_edit,
    _exec_pollinations_image,
    _exec_pollinations_video,
    _exec_pollinations_video_edit,
    _exec_render_mermaid,
    _exec_veo_video_cancel,
    _exec_veo_video_generate,
    _exec_veo_video_status,
    _exec_video_budget_status,
)
from core.tools.graf_tools import _exec_vis_graf
from core.tools.madopskrift_tools import _exec_madopskrift
from core.tools.surface_tools import _exec_vaelg_flade
from core.tools.widget_tools import _exec_vis_widget
from core.tools.hf_inference_tools import (
    HF_INFERENCE_TOOL_DEFINITIONS,
    _exec_hf_text_to_video,
    _exec_hf_transcribe_audio,
    _exec_hf_embed,
    _exec_hf_zero_shot_classify,
    _exec_hf_vision_analyze,
)
from core.tools.mic_listen_tool import (
    MIC_LISTEN_TOOL_DEFINITIONS,
    _exec_mic_listen,
)
from core.tools.speak_tool import (
    SPEAK_TOOL_DEFINITIONS,
    _exec_speak,
)
from core.tools.screen_tool import (
    SCREEN_TOOL_DEFINITIONS,
    _exec_screen_control,
)
from core.tools.voice_journal_tool import (
    VOICE_JOURNAL_TOOL_DEFINITIONS,
    _exec_voice_journal,
)
from core.tools.wake_word_tool import (
    WAKE_WORD_TOOL_DEFINITIONS,
    _exec_wake_word,
)
from core.tools.restart_self_tools import (
    RESTART_SELF_TOOL_DEFINITIONS,
    _exec_restart_self,
)
from core.tools.agent_memory_tools import _exec_agent_note  # C: agentens egen hukommelse
from core.tools.agent_worktree_tools import _exec_wt_bash, _exec_wt_write_file  # C5b
from core.tools.agent_contract_handlers import AGENT_CONTRACT_HANDLERS
from core.tools.mail_tools import (
    MAIL_TOOL_DEFINITIONS,
    _exec_send_mail,
    _exec_read_mail,
)
from core.tools.github_tools import (
    GITHUB_TOOL_DEFINITIONS,
    _exec_git_log,
    _exec_git_diff,
    _exec_git_status,
    _exec_git_branch,
    _exec_git_blame,
)
from core.services.github_connector import GITHUB_CONNECTOR_TOOL_DEFINITIONS
from core.services.gmail_connector import GMAIL_CONNECTOR_TOOL_DEFINITIONS
from core.services.google_connector import GOOGLE_CONNECTOR_TOOL_DEFINITIONS
from core.services.pdf_connector import PDF_CONNECTOR_TOOL_DEFINITIONS
from core.services.notes_connector import NOTES_CONNECTOR_TOOL_DEFINITIONS
from core.services.hf_connector import HF_CONNECTOR_TOOL_DEFINITIONS
from core.tools.reasoning_store_tools import (
    REASONING_STORE_TOOL_DEFINITIONS,
    REASONING_STORE_TOOL_HANDLERS,
    _exec_recall_reasoning,
)
from core.tools.math_tools import (
    MATH_TOOL_DEFINITIONS,
    _exec_calculate,
    _exec_unit_convert,
    _exec_percentage,
)
from core.tools.process_tools import (
    PROCESS_TOOL_DEFINITIONS,
    _exec_service_status,
    _exec_process_list,
    _exec_disk_usage,
    _exec_memory_usage,
    _exec_tail_log,
    _exec_gpu_status,
    _exec_run_pytest,
)
from core.tools.claude_dispatch import (
    CLAUDE_DISPATCH_TOOL_DEFINITIONS,
    _exec_dispatch_to_claude_code,
    _exec_dispatch_status,
    _exec_dispatch_cancel,
)
from core.tools.agent_dispatch_tool import (
    AGENT_DISPATCH_TOOL_DEFINITIONS,
    _exec_dispatch_code_mode_task,
)
from core.tools.bash_session import (
    BASH_SESSION_TOOL_DEFINITIONS,
    _exec_bash_session_open,
    _exec_bash_session_run,
    _exec_bash_session_close,
    _exec_bash_session_list,
)
from core.tools.operator_bash_session import (
    OPERATOR_BASH_SESSION_TOOL_DEFINITIONS,
    _exec_operator_bash_session_open,
    _exec_operator_bash_session_run,
    _exec_operator_bash_session_close,
    _exec_operator_bash_session_list,
)
from core.tools.phone_tools import PHONE_TOOL_EXECUTORS as _PHONE_EXECUTORS
from core.tools.phone_adb import PHONE_ADB_TOOL_EXECUTORS as _PHONE_ADB_EXECUTORS
from core.tools.operator_tools import (
    _exec_operator_session_open,
    _exec_operator_session_run,
    _exec_operator_session_close,
)
from core.tools.staged_edits_tools import (
    STAGED_EDITS_TOOL_DEFINITIONS,
    STAGED_EDITS_TOOL_HANDLERS,
)
from core.tools.project_notes_tools import (
    PROJECT_NOTES_TOOL_DEFINITIONS,
    PROJECT_NOTES_TOOL_HANDLERS,
)
from core.tools.process_supervisor_tools import (
    PROCESS_SUPERVISOR_TOOL_DEFINITIONS,
    PROCESS_SUPERVISOR_TOOL_HANDLERS,
)
from core.tools.process_watcher_tools import (
    PROCESS_WATCHER_TOOL_DEFINITIONS,
    PROCESS_WATCHER_TOOL_HANDLERS,
)
from core.tools.pause_and_ask_tools import (
    PAUSE_AND_ASK_TOOL_DEFINITIONS,
    PAUSE_AND_ASK_TOOL_HANDLERS,
)
from core.tools.code_navigation_tools import (
    CODE_NAVIGATION_TOOL_DEFINITIONS,
    CODE_NAVIGATION_TOOL_HANDLERS,
)
from core.tools.worktree_tools import (
    WORKTREE_TOOL_DEFINITIONS,
    WORKTREE_TOOL_HANDLERS,
)
from core.tools.identity_pin_tools import (
    IDENTITY_PIN_TOOL_DEFINITIONS,
    IDENTITY_PIN_TOOL_HANDLERS,
)
from core.tools.ui_panel_tools import (
    UI_PANEL_TOOL_DEFINITIONS,
    UI_PANEL_TOOL_HANDLERS,
)
from core.tools.state_flag_tools import (
    STATE_FLAG_TOOL_DEFINITIONS,
    STATE_FLAG_TOOL_HANDLERS,
)
from core.tools.breach_check_tools import (
    BREACH_CHECK_TOOL_DEFINITIONS,
    BREACH_CHECK_TOOL_HANDLERS,
)
from core.tools.think_language_tools import (
    THINK_LANGUAGE_TOOL_DEFINITIONS,
    THINK_LANGUAGE_TOOL_HANDLERS,
)
from core.tools.composer_suggest_tools import (
    COMPOSER_SUGGEST_TOOL_DEFINITIONS,
    COMPOSER_SUGGEST_TOOL_HANDLERS,
)
from core.tools.gate_override_tools import (
    GATE_OVERRIDE_TOOL_DEFINITIONS,
    GATE_OVERRIDE_TOOL_HANDLERS,
)
from core.tools.app_control_tool import (
    APP_CONTROL_TOOL_DEFINITIONS,
    APP_CONTROL_TOOL_HANDLERS,
)
from core.tools.desk_view_tools import DESK_VIEW_TOOL_HANDLERS
from core.tools.desk_browser_tools import DESK_BROWSER_TOOL_HANDLERS
from core.tools.desktop_tools import DESKTOP_TOOL_HANDLERS
from core.tools.commit_attributed_tool import COMMIT_ATTRIBUTED_TOOL_HANDLERS
from core.tools.agent_todo_tools import (
    AGENT_TODO_TOOL_DEFINITIONS,
    _exec_todo_list,
    _exec_todo_set,
    _exec_todo_add,
    _exec_todo_update_status,
    _exec_todo_remove,
)
from core.tools.monitor_tools import (
    MONITOR_TOOL_DEFINITIONS,
    _exec_monitor_open,
    _exec_monitor_close,
    _exec_monitor_list,
)
from core.tools.verify_tools import (
    VERIFY_TOOL_DEFINITIONS,
    _exec_verify_file_contains,
    _exec_verify_service_active,
    _exec_verify_endpoint_responds,
)
from core.services.surprise_detector import (
    SURPRISE_TOOL_DEFINITIONS,
    _exec_check_surprises,
)
from core.services.good_enough_gate import (
    GOOD_ENOUGH_TOOL_DEFINITIONS,
    _exec_check_good_enough,
)
from core.services.delegation_advisor import (
    DELEGATION_ADVISOR_TOOL_DEFINITIONS,
    _exec_delegation_advisor,
)
from core.services.plan_proposals import (
    PLAN_PROPOSALS_TOOL_DEFINITIONS,
    _exec_propose_plan,
    _exec_approve_plan,
    _exec_dismiss_plan,
    _exec_list_plans,
)
from core.services.clarification_classifier import (
    CLARIFICATION_TOOL_DEFINITIONS,
    _exec_classify_clarification,
)
from core.services.reasoning_classifier import (
    REASONING_CLASSIFIER_TOOL_DEFINITIONS,
    _exec_reasoning_classify,
)
from core.services.verification_gate import (
    VERIFICATION_GATE_TOOL_DEFINITIONS,
    _exec_verification_status,
)
from core.services.reasoning_escalation import (
    REASONING_ESCALATION_TOOL_DEFINITIONS,
    _exec_recommend_escalation,
)
from core.services.side_tasks import (
    SIDE_TASK_TOOL_DEFINITIONS,
    _exec_flag_side_task,
    _exec_list_side_tasks,
    _exec_dismiss_side_task,
    _exec_activate_side_task,
    _exec_snooze_side_task,
    _exec_update_side_task,
    _exec_wake_side_task,
)
from core.tools.smart_outline import (
    SMART_OUTLINE_TOOL_DEFINITIONS,
    _exec_smart_outline,
)
from core.tools.calendar_tools import (
    CALENDAR_TOOL_DEFINITIONS,
    _exec_list_events,
    _exec_create_event,
    _exec_delete_event,
)
from core.tools.memory_tools import (
    MEMORY_TOOL_DEFINITIONS,
    _exec_memory_check_duplicate,
    _exec_memory_upsert_section,
    _exec_memory_list_headings,
    _exec_memory_consolidate,
)
from core.tools.semantic_search_tools import (
    SEMANTIC_SEARCH_TOOL_DEFINITIONS,
    _exec_semantic_search_code,
)
from core.tools.notify_out_tools import (
    NOTIFY_OUT_TOOL_DEFINITIONS,
    _exec_notify_out,
    _exec_notify_channel_add,
    _exec_notify_channel_list,
    _exec_notify_channel_delete,
)
from core.tools.companion_push_tools import (
    COMPANION_PUSH_TOOL_DEFINITIONS,
    _exec_send_push_notification,
)
from core.tools.daemon_alert_tools import (
    DAEMON_ALERT_TOOL_DEFINITIONS,
    _exec_daemon_health_alert,
    _exec_daemon_alert_status,
    _exec_restart_overdue_daemons,
)
from core.tools.smart_compact_tools import (
    SMART_COMPACT_TOOL_DEFINITIONS,
    _exec_smart_compact,
    _exec_context_size_check,
)
from core.services.context_window_manager import (
    CONTEXT_WINDOW_TOOL_DEFINITIONS,
    _exec_context_pressure,
    _exec_manage_context_window,
)
from core.services.autonomous_goals import (
    AUTONOMOUS_GOALS_TOOL_DEFINITIONS,
    _exec_goal_create,
    _exec_goal_list,
    _exec_goal_decompose,
    _exec_goal_update_status,
)
from core.services.memory_recall_engine import (
    UNIFIED_RECALL_TOOL_DEFINITIONS,
    _exec_unified_recall,
)
from core.services.role_registry import (
    ROLE_REGISTRY_TOOL_DEFINITIONS,
    _exec_list_roles,
    _exec_register_custom_role,
)
from core.services.agent_relay import (
    AGENT_RELAY_TOOL_DEFINITIONS,
    _exec_relay_message,
    _exec_relay_to_role,
)
from core.services.emotion_tagging import (
    EMOTION_TAGGING_TOOL_DEFINITIONS,
    _exec_capture_emotion_tag,
)
from core.services.personality_drift import (
    PERSONALITY_DRIFT_TOOL_DEFINITIONS,
    _exec_personality_drift_check,
    _exec_personality_drift_snapshot,
)
from core.services.tool_pattern_miner import (
    TOOL_PATTERN_MINER_TOOL_DEFINITIONS,
    _exec_mine_tool_patterns,
)
from core.services.heartbeat_phases import (
    HEARTBEAT_PHASES_TOOL_DEFINITIONS,
    _exec_phased_tick,
    _exec_sense_only,
)
from core.services.proactive_context_governor import (
    PROACTIVE_CONTEXT_TOOL_DEFINITIONS,
    _exec_should_auto_compact,
    _exec_auto_compact_if_needed,
    _exec_build_subagent_context,
    _exec_list_context_versions,
    _exec_recall_context_version,
)
from core.services.memory_hierarchy import (
    MEMORY_HIERARCHY_TOOL_DEFINITIONS,
    _exec_recall_before_act,
    _exec_hot_tier,
    _exec_warm_tier,
    _exec_cold_tier,
)
from core.services.provider_retry_policy import (
    PROVIDER_RETRY_TOOL_DEFINITIONS,
    _exec_test_retry,
)
from core.services.provider_health_check import (
    PROVIDER_HEALTH_TOOL_DEFINITIONS,
    _exec_run_health_check,
    _exec_get_health_snapshot,
)
from core.services.agent_self_evaluation import (
    SELF_EVALUATION_TOOL_DEFINITIONS,
    _exec_tick_quality_summary,
    _exec_detect_stale_goals,
    _exec_decision_adherence,
)
from core.services.auto_improvement_proposer import (
    AUTO_IMPROVEMENT_TOOL_DEFINITIONS,
    _exec_generate_improvement_proposals,
)
from core.services.prompt_variant_tracker import (
    PROMPT_VARIANT_TOOL_DEFINITIONS,
    _exec_log_variant_outcome,
    _exec_variant_performance,
)
from core.services.experiment_runner import (
    EXPERIMENT_RUNNER_TOOL_DEFINITIONS,
    _exec_start_experiment,
    _exec_conclude_experiment,
    _exec_list_experiments,
)
from core.services.identity_mutation_log import (
    IDENTITY_MUTATION_TOOL_DEFINITIONS,
    _exec_list_identity_mutations,
    _exec_rollback_identity_mutation,
    _exec_identity_mutation_status,
)
from core.services.agent_skill_library import (
    AGENT_SKILL_TOOL_DEFINITIONS,
    _exec_get_agent_skills,
    _exec_append_skill,
    _exec_rollback_skill_mutation,
    _exec_list_skill_mutations,
    _exec_list_known_roles,
)
from core.services.agent_observation_compressor import (
    AGENT_OBSERVATION_TOOL_DEFINITIONS,
    _exec_compress_agent_run,
    _exec_list_agent_observations,
    _exec_get_agent_observation,
)
from core.services.cross_agent_memory import (
    CROSS_AGENT_TOOL_DEFINITIONS,
    _exec_cross_agent_recall,
)
from core.tools.nexus_post_tool import NEXUS_POST_TOOL_DEFINITIONS, _exec_nexus_post
from core.tools.inbox_tools import (
    INBOX_TOOL_DEFINITIONS,
    _exec_inbox,
    _exec_inbox_done,
    _exec_inbox_drop,
)
from core.services.self_wakeup import (
    SELF_WAKEUP_TOOL_DEFINITIONS,
    _exec_schedule_self_wakeup,
    _exec_list_self_wakeups,
    _exec_cancel_self_wakeup,
    _exec_mark_wakeup_consumed,
    _exec_add_wakeup_extra,
)
from core.services.session_spawn import (
    SESSION_TOOL_DEFINITIONS,
    _exec_start_session,
)
from core.services.handover_tools import (
    HANDOVER_TOOL_DEFINITIONS,
    _exec_write_handover,
)
from core.services.wakeup_dispatcher import (
    WAKEUP_DISPATCHER_TOOL_DEFINITIONS,
    _exec_dispatch_due_wakeups,
)
from core.services.crisis_marker_detector import (
    CRISIS_MARKER_TOOL_DEFINITIONS,
    _exec_scan_crisis_markers,
    _exec_list_crisis_markers,
)
from core.services.identity_drift_proposer import (
    IDENTITY_DRIFT_TOOL_DEFINITIONS,
    _exec_propose_identity_drift,
)
from core.services.long_arc_synthesizer import (
    LONG_ARC_TOOL_DEFINITIONS,
    _exec_synthesize_arc,
    _exec_list_arcs,
)
from core.tools.recurring_scheduler_tools import (
    RECURRING_TOOL_DEFINITIONS,
    _exec_schedule_recurring,
    _exec_list_recurring,
    _exec_cancel_recurring,
    _exec_set_recurring_channel,
    _exec_set_recurring_weekdays,
    _exec_set_recurring_weekday_times,
)
from core.tools.notification_tools import (
    NOTIFICATION_TOOL_DEFINITIONS,
    exec_get_notification_preferences,
    exec_set_notification_preferences,
)
from core.tools.memory_topic_tools import (
    _exec_read_memory_topic,
    _exec_write_memory_topic,
)
from core.tools.webhook_tools import (
    WEBHOOK_TOOL_DEFINITIONS,
    _exec_webhook_register,
    _exec_webhook_send,
    _exec_webhook_list,
    _exec_webhook_test,
    _exec_webhook_delete,
)
from core.tools.health_monitor_tools import (
    HEALTH_MONITOR_TOOL_DEFINITIONS,
    _exec_health_check,
    _exec_health_register,
    _exec_health_status,
    _exec_health_history,
)
from core.tools.sensory_tools import (
    SENSORY_TOOL_DEFINITIONS,
    _exec_record_sensory_memory,
    _exec_recall_sensory_memories,
)
from core.tools.recall_memory_tools import (
    RECALL_MEMORY_TOOL_DEFINITIONS,
    _exec_recall_memories,
)
from core.tools.goals_tools import (
    GOAL_TOOL_DEFINITIONS,
    GOAL_TOOL_HANDLERS,
)
from core.tools.decisions_tools import (
    DECISION_TOOL_DEFINITIONS,
    DECISION_TOOL_HANDLERS,
)
from core.tools.mandate_tools import (
    MANDATE_TOOL_DEFINITIONS,
    MANDATE_TOOL_HANDLERS,
)
from core.tools.personality_retire_tools import (
    PERSONALITY_RETIRE_TOOL_DEFINITIONS,
    PERSONALITY_RETIRE_TOOL_HANDLERS,
)
from core.tools.ci_subscribe_tools import (
    CI_SUBSCRIBE_TOOL_DEFINITIONS,
    CI_SUBSCRIBE_TOOL_HANDLERS,
)
from core.tools.project_progress_tools import PROJECT_PROGRESS_TOOL_HANDLERS
from core.tools.thread_lifecycle_tools import THREAD_LIFECYCLE_TOOL_HANDLERS
from core.tools.composites_tools import (
    COMPOSITE_TOOL_DEFINITIONS,
    COMPOSITE_TOOL_HANDLERS,
)
from core.tools.visual_memory_tool import (
    VISUAL_MEMORY_TOOL_DEFINITIONS,
    _exec_read_visual_memory,
)
from core.tools.jarvis_brain_tools import (
    JARVIS_BRAIN_TOOL_DEFINITIONS,
    _exec_remember_this,
    _exec_search_jarvis_brain,
    _exec_read_brain_entry,
    _exec_archive_brain_entry,
    _exec_adopt_brain_proposal,
    _exec_discard_brain_proposal,
)
from core.tools.session_search import (
    TOOL_DEFINITION as _SESSION_SEARCH_TOOL_DEF,
    exec_search_sessions as _exec_search_sessions,
)
from core.tools.stripe_tools import (
    STRIPE_TOOL_DEFINITIONS,
    STRIPE_TOOL_HANDLERS,
)
from core.tools.skill_engine_tools import (
    SKILL_ENGINE_TOOL_DEFINITIONS,
    SKILL_ENGINE_TOOL_HANDLERS,
)
from core.tools.skill_gate_tool import (
    SKILL_GATE_TOOL_DEFINITIONS,
    SKILL_GATE_TOOL_HANDLERS,
)
from core.tools.world_model_tools import (
    WORLD_MODEL_TOOL_DEFINITIONS,
    WORLD_MODEL_TOOL_HANDLERS,
)
from core.tools.counterfactual_tools import (
    COUNTERFACTUAL_TOOL_DEFINITIONS,
    COUNTERFACTUAL_TOOL_HANDLERS,
)
from core.tools.plan_revise_tool import (
    PLAN_REVISE_TOOL_DEFINITIONS,
    PLAN_REVISE_TOOL_HANDLERS,
)
from core.tools.curiosity_tools import (
    CURIOSITY_TOOL_DEFINITIONS,
    CURIOSITY_TOOL_HANDLERS,
)
from core.tools.skill_chain_propose_tool import (
    PROPOSE_SKILL_CHAIN_TOOL_DEFINITIONS,
    PROPOSE_SKILL_CHAIN_TOOL_HANDLERS,
)
from core.tools.skill_chain_revise_tool import (
    REVISE_SKILL_CHAIN_TOOL_DEFINITIONS,
    REVISE_SKILL_CHAIN_TOOL_HANDLERS,
)
from core.tools.meta_learning_tools import (
    META_LEARNING_TOOL_DEFINITIONS,
    META_LEARNING_TOOL_HANDLERS,
)
from core.tools.nudge_tools import (
    NUDGE_TOOL_DEFINITIONS,
    NUDGE_TOOL_HANDLERS,
)
from core.tools.skill_chain_tool import (
    SKILL_CHAIN_TOOL_DEFINITIONS,
    SKILL_CHAIN_TOOL_HANDLERS,
)
from core.tools.forgetting_tools import (
    FORGETTING_TOOL_DEFINITIONS,
    FORGETTING_TOOL_HANDLERS,
)
from core.tools.nudge_broend_tools import (
    NUDGE_BROEND_TOOL_DEFINITIONS,
    NUDGE_BROEND_TOOL_HANDLERS,
)
from core.tools.coding_lane_tools import (
    CODING_LANE_TOOL_DEFINITIONS,
    CODING_LANE_TOOL_HANDLERS,
)
from core.tools.identity_sketch_tools import (
    IDENTITY_SKETCH_TOOL_DEFINITIONS,
    _exec_read_identity_sketch,
    _exec_update_identity_sketch,
)

MAX_READ_CHARS = 32000
MAX_SEARCH_RESULTS = 60
MAX_SEARCH_LINE_CHARS = 200
MAX_FIND_RESULTS = 100
MAX_BASH_OUTPUT_CHARS = 16000
from core.tools.tool_limits import bash_timeout_s as _bash_timeout_s  # noqa: E402
# Ét sted, konfigurerbart. To kopier af samme tal driver fra hinanden.
MAX_BASH_SECONDS = _bash_timeout_s()
MAX_WEB_FETCH_CHARS = 24000
# Ord/linje-sikker klipning (mod voldsom tool-trunkering): bevar HOVED+HALE så resultat/fejl/exit
# i slutningen af output ikke smides væk. Se core/services/text_clip.py.
from core.services.text_clip import clip_head_tail as _clip_head_tail, clip_text as _clip_text  # noqa: E402
# 4. sep 2026: kaldene på linje ~1819/1856 fandtes, men NAVNET blev aldrig
# bundet — `write_file`/`edit_file` fejlede med «name '_guard_py_escapes' is not
# defined» hver gang de skrev en .py-fil. Værnet blev tilføjet 15. juli sammen
# med sine kaldsteder; kun importen manglede. Samme fejlklasse som
# `_clip_head_tail` i simple_tools_web.py, der ramte ethvert bash-kald over 16k.
from core.tools.py_source_guard import guard_py_escapes as _guard_py_escapes  # noqa: E402
WORKSPACE_DIR = shared_dir()

# Paths that can be written without user approval.
_AUTO_APPROVE_WRITE_PATHS = {
    str(WORKSPACE_DIR / "MEMORY.md"),
    str(WORKSPACE_DIR / "USER.md"),
}
_AUTO_APPROVE_WRITE_PREFIXES = [
    str(WORKSPACE_DIR) + "/",                          # all runtime workspace files
    str(Path(PROJECT_ROOT) / "workspace" / "default") + "/",  # repo workspace template
    "/tmp/",                                            # safe temp directory
    str(Path(JARVIS_HOME)) + "/",                       # all of ~/.jarvis-v2/ (state, logs, cache)
    "/media/projects/",                                 # Bjørn's project root — mini-jarvis,
                                                        # jarvis-v2, custom-model training,
                                                        # everything he iterates on. The
                                                        # blocked-patterns list still protects
                                                        # /.git/ /.env /credentials /.ssh.
    str(Path(JARVIS_HOME) / "workspaces" / "michelle") + "/",
    # Michelle's workspace — separate persona space, owned by her.
    # Inconsistency this fixes: ``bash`` can already do ``echo foo > /any/path``
    # because ``echo`` is in _READ_ONLY_COMMAND_PREFIXES (no redirect awareness).
    # ``write_file`` was much stricter, silently turning into approval_needed
    # cards that didn't always reach the user. Net effect: Jarvis would say
    # "I wrote the file" while it was actually pending an approval that never
    # surfaced. Auto-approving the same paths bash effectively can write to
    # closes the gap; the structural blocks (.git, .env, credentials, .ssh,
    # node_modules, __pycache__) still protect the dangerous spots.
]
_BLOCKED_WRITE_PATTERNS = [
    "/.git/",
    "/.env",
    "/credentials",
    "/.ssh/",
    "/node_modules/",
    "/__pycache__/",
]

# Files that must always resolve to the runtime workspace, no matter what path
# the LLM provides. Prevents memory drifting into repo root, repo workspace
# template, or any other incorrect location.
_CANONICAL_WORKSPACE_FILES = {"MEMORY.md", "USER.md"}


def canonical_identity_file_path(name: str) -> Path:
    """Den ENE fil `name` bor i — samme opslag som prompten bruger til at LÆSE.

    2026-09-05: `WORKSPACE_DIR = shared_dir()` sendte enhver skrivning af
    MEMORY.md/USER.md til `~/.jarvis-v2/shared/`, mens prompten læser
    `workspaces/<bruger>/` (kun med fallback til shared hvis workspace-kopien er
    en stub under 500 bytes). Resultat: Jarvis' egne redigeringer af sin
    brugerprofil landede i en fil han aldrig læser. Målt samme dag var
    MEMORY.md drevet fra hinanden — 24 linjer fandtes kun i shared-kopien.
    `workspace_paths` siger det selv i sin egen docstring: shared/ er til
    SOUL.md og IDENTITY.md; MEMORY.md og USER.md er per-relation.

    Vi genbruger LÆSE-siden fremfor at gentage reglen, så de to ikke kan drive
    fra hinanden igen (tests/test_identity_file_write_path.py holder på det).
    """
    from core.runtime.workspace_paths import workspace_dir_or_owner
    from core.services.prompt_sections.workspace_files import (
        _resolve_with_shared_fallback,
    )
    try:
        base = workspace_dir_or_owner()
    except Exception:
        # Fail-soft med vilje — en skrivning maa ikke standse fordi opslaget
        # fejlede. Men MAALT 31/10-2026 var faldet TAVST, og et tavst fald her
        # genskaber praecis den bug docstringen ovenfor beskriver: MEMORY.md
        # lander i shared/ mens prompten laeser workspaces/<bruger>/. Sporet
        # goer den forkerte base synlig i det oeje blik den bruges.
        logger.warning(
            "simple_tools: workspace-opslag fejlede for %r — falder tilbage til shared/",
            name, exc_info=True,
        )
        base = WORKSPACE_DIR
    try:
        return _resolve_with_shared_fallback(Path(base) / name).resolve()
    except Exception:
        logger.warning(
            "simple_tools: shared-fallback fejlede for %r — bruger u-opløst sti",
            name, exc_info=True,
        )
        return (Path(base) / name).resolve()


def _canonicalize_workspace_target(target: Path) -> tuple[Path, str | None]:
    """If target's basename is a canonical workspace file, force it to the
    runtime workspace path. Returns (resolved_target, redirected_from_or_None).
    """
    if target.name in _CANONICAL_WORKSPACE_FILES:
        canonical = canonical_identity_file_path(target.name)
        if target != canonical:
            return canonical, str(target)
    return target, None

# ── Tool definitions (Ollama-compatible JSON schemas) ──────────────────

# ── Tool-katalog udskilt til simple_tools_definitions.py (Boy Scout, 2026-07) ──
# Den store TOOL_DEFINITIONS-liste (~3150 linjer data) bor nu i sit eget modul.
# Re-importeret her, så `from core.tools.simple_tools import TOOL_DEFINITIONS`
# (og get_tool_definitions nedenfor) er uændret. Ingen dobbelt-sandhed:
# de enkelte *_TOOL_DEFINITIONS-fragmenter samles ét sted.
from core.tools.simple_tools_definitions import TOOL_DEFINITIONS  # noqa: E402,F401
from core.tools.github_pr_tools import (  # noqa: E402
    GITHUB_PR_TOOL_DEFINITIONS,
    GITHUB_PR_TOOL_HANDLERS,
)

# Samles her, ikke i den fredede simple_tools_definitions.py.
TOOL_DEFINITIONS.extend(GITHUB_PR_TOOL_DEFINITIONS)

# PT-001: ``run_code`` — programmatisk værktøjskald. Definitionen bor i
# service-modulet, så overfladen og dens håndhævelse ikke kan drive fra hinanden.
from core.services.ptc_run_code import (  # noqa: E402
    RUN_CODE_DEFINITION as _RUN_CODE_DEFINITION,
    _exec_run_code,
)

if not any((d.get("function") or {}).get("name") == "run_code" for d in TOOL_DEFINITIONS):
    TOOL_DEFINITIONS.append(_RUN_CODE_DEFINITION)


# ── Permission classification ──────────────────────────────────────────

_READ_ONLY_COMMAND_PREFIXES = [
    "cat ", "head ", "tail ", "less ", "more ",
    "ls", "ll ", "la ", "dir ",
    "find ", "locate ",
    "grep ", "rg ", "ag ", "ack ",
    "wc ", "sort ", "uniq ", "diff ", "comm ",
    "file ", "stat ", "du ", "df ",
    "git status", "git log", "git diff", "git show", "git rev-parse",
    "git blame", "git shortlog", "git describe",
    "pwd", "whoami", "hostname", "uname", "id ",
    "lscpu", "lshw", "lsblk", "lspci", "lsusb", "lsmod",
    "free ", "uptime", "nproc", "hostnamectl",
    "nvidia-smi", "sensors",
    "ps ", "top -bn1", "pgrep ", "ss ", "netstat ",
    "ip addr", "ip route", "ifconfig",
    "systemctl status", "journalctl",
    "which ", "whereis ", "type ",
    "python -c ", "python3 -c ",
    "echo ", "date", "cal ",
    "env", "printenv",
    "tree ",
    # 2026-05-22 (Claude): network diagnostic read-only tools. Without
    # these, every factual question that triggers Jarvis's hallucination-
    # guard tool-call ("let me verify with dig") hit the approval-card
    # flow and hung for up to 240s waiting for confirmation. The hang
    # was the dominant component of the "Jarvis is slow" complaint.
    # All listed tools are query-only: dig/host/nslookup look up DNS,
    # traceroute prints route info, getent reads name databases, arp -a
    # reads ARP table. They modify nothing.
    "dig ", "dig\n", "host ", "nslookup ",
    "traceroute ", "tracepath ", "mtr -r ", "mtr --report",
    "getent ",
    "arp -a", "arp -n",
    # ping bounded by -c flag is also read-only. Bare "ping <host>"
    # would run forever, so we only whitelist when count is explicit.
    # (Pattern handling for this lives in classify_command below.)
    #
    # 8/10-2026: læse-kommandoer der manglede. Målt den dag: tolv «Vil du tillade
    # bash?»-kort til Bjørn på tre dage, alle for rene læsninger — samme fejlklasse
    # som agent-gaten havde, hvor ``bash`` stod på en fast liste og kommandoen aldrig
    # blev vurderet. Tilføjelserne er alle rene læsninger (som ``echo`` og ``cat``
    # allerede var): de ændrer intet på disken og starter intet. ``sed`` og ``awk``
    # staar med vilje IKKE her — begge kan skrive til filer (``-i``/redirect), og en
    # fejl i den vurdering er dyrere end et unødigt kort.
    "jq ", "cut ", "tr ", "base64 ", "sha256sum ", "sha1sum ", "md5sum ", "b2sum ",
    "xxd ", "od ", "nl ", "tac ", "fold ", "column ", "paste ", "join ", "cmp ",
    "seq ", "printf ", "test ", "true", "false", "sleep ",
    "readlink ", "realpath ", "basename ", "dirname ", "lsattr ", "getfacl ",
    "lsof ", "fuser ", "mount", "findmnt", "blkid",
    "systemctl show", "systemctl is-active", "systemctl is-enabled",
    "systemctl list-units", "systemctl list-unit-files",
    "docker ps", "docker images", "docker inspect",
    "pip list", "pip show", "pip3 list", "pip3 show", "npm ls", "npm list",
    "git config --get", "git ls-remote", "git fetch --dry-run", "git worktree list",
    "git for-each-ref", "git count-objects", "git check-ignore", "git ls-files",
    "dpkg -l", "apt list", "apt-cache ",
    "nmcli ", "timedatectl", "localectl", "loginctl",
    "zcat ", "zgrep ", "python3 -m json.tool", "python -m json.tool",
]

# Bounded network commands: prefix + required-flag check.
# 2026-05-22 (Claude): allow `ping -c <N>` and `ping6 -c <N>` as auto-
# approved since the -c flag bounds the run. Bare `ping host` would
# loop forever and stays at "approval". The regex requires the literal
# token `-c <digits>` to appear somewhere in a ping/ping6 invocation;
# additional flags (-W timeout, -i interval, -s size, etc.) are fine.
_BOUNDED_READ_ONLY_REGEX: list[re.Pattern[str]] = [
    re.compile(r"^ping6?\b(?=.*\s-c\s+\d+)", re.IGNORECASE),
]

_DESTRUCTIVE_PATTERNS = [
    r"\brm\b", r"\brm\s+-rf\b",
    r"git\s+reset\s+--hard", r"git\s+clean",
    r"git\s+push\s+--force", r"git\s+push\s+-f\b",
    r"\bdrop\s+table\b", r"\bdrop\s+database\b",
    r"\btruncate\b",
    r"mkfs\b", r"dd\s+if=",
    r":(){ :\|:& };:",
    r"\bshutdown\b", r"\breboot\b", r"\bpoweroff\b",
]

_BLOCKED_COMMANDS = [
    r"\bcurl\b.*\|\s*bash",
    r"\bwget\b.*\|\s*bash",
    r"\bsudo\s+rm\b",
]


#: `gh`-underkommandoer der kun LÆSER — samme form som git-sættet ovenfor.
#:
#: Målt 21/10-2026 (Bjørn: «wakeups skal forsætte med sessions permissions»):
#: en vækning skulle verificere en release med `gh release view` og fik
#: `approval_needed` — selv om kommandoen kun læser. `gh` stod ingen steder i
#: klassifikatoren, så ALT fra GitHub-CLI'en blev sendt til godkendelse, og en
#: vækning (hvor ingen kan godkende) måtte falde tilbage til `web_fetch` mod en
#: HTML-side. Det er en svagere måling: draft-releases er usynlige der, så
#: «ikke fundet» kan ikke skelnes fra «ikke klar».
#:
#: Listen er bevidst KONSERVATIV. `gh api` er udeladt — den kan POST'e.
#: `release download` og `repo clone` er udeladt, fordi de skriver til disk.
#: `run watch` er udeladt, fordi den blokerer til runnet slutter.
_READ_ONLY_GH_SUBCOMMANDS = {
    "release view", "release list",
    "pr view", "pr list", "pr diff", "pr checks", "pr status",
    "issue view", "issue list", "issue status",
    "run view", "run list",
    "repo view", "repo list",
    "workflow view", "workflow list",
    "auth status", "label list", "status",
}


def _emit_security_check(hit: dict, *, target: str) -> None:
    """Self-safe audit-emit: et deny/destructive bæres nu med sit nummererede
    check-id (spec E) — 'check #14: dd-disk-write' i stedet for bare 'blocked'."""
    try:
        from core.eventbus.bus import event_bus
        event_bus.publish("tool.security_check", {
            "check_id": hit.get("id"), "check_name": hit.get("name"),
            "decision": hit.get("decision"), "why": hit.get("why"),
            "target": str(target or "")[:200],
        })
    except Exception:
        pass


#: Kommandoer der SKRIVER, uanset at de kan stå som et pipe-segment efter en
#: læsning. ``tee`` var det målte hul 30/10-2026: ``grep -r foo . | tee /tmp/out``
#: blev ``auto`` fordi segmentet før var en læsning og tee aldrig blev vurderet.
_SKRIVENDE_SEGMENT_COMMANDS = frozenset({
    "tee", "sponge", "dd", "truncate", "install", "rsync", "cp", "mv",
    "rm", "rmdir", "mkdir", "touch", "chmod", "chown", "ln", "patch",
    "shred", "unlink", "sed", "awk", "xargs", "sudo", "su",
})

#: ``find``-flag der muterer. ``-exec``/``-execdir``/``-ok``/``-okdir`` kører en
#: vilkårlig kommando; ``-fprint*`` skriver en fil; ``-delete`` sletter.
_FIND_SKRIVENDE_FLAG = re.compile(
    r"\s-(?:delete|exec|execdir|ok|okdir|fprint\w*)\b"
)

_QUOTED_STRENG = re.compile(r"'[^']*'|\"[^\"]*\"")


def _uden_for_quotes(command: str) -> str:
    """Fjern quotede strenge, så en ``>`` inde i en streng ikke tælles som redirect.

    ``echo 'a > b'`` skriver intet — den printer teksten. Uden dette ville
    enhver kommando der nævner ``>`` i en besked blive sendt til godkendelse.
    """
    return _QUOTED_STRENG.sub(" ", command)


def _har_skrivende_redirect(command: str) -> bool:
    """``>`` eller ``>>`` uden for quotes gør kommandoen muterende.

    Målt 30/10-2026: ``echo foo > /tmp/x`` og
    ``echo foo >> /media/projects/jarvis-v2/README.md`` blev begge ``auto``,
    fordi prefix-listen kun ser det forreste ord. Kommentaren ved
    ``_AUTO_APPROVE_WRITE_PREFIXES`` dokumenterede svagheden ordret allerede
    (»no redirect awareness«) — den blev aldrig fulgt op.

    ``>&`` (fd-duplikation, fx ``2>&1``) tælles med. Den skriver godt nok
    ikke en fil, men et unødigt godkendelseskort er billigere end et uønsket
    skriv — og formen er sjælden i rene læsninger.
    """
    return ">" in _uden_for_quotes(command)


def _segment_er_laesende(segment: str) -> bool:
    """Er ÉT pipe-segment en ren læsning? Fail-closed ved tvivl."""
    seg = segment.strip()
    if not seg:
        return True
    if _har_skrivende_redirect(seg):
        return False
    foerste = seg.split()[0]
    if foerste in _SKRIVENDE_SEGMENT_COMMANDS:
        return False
    if _FIND_SKRIVENDE_FLAG.search(seg):
        return False
    for prefix in _READ_ONLY_COMMAND_PREFIXES:
        if seg.startswith(prefix) or seg == prefix.strip():
            return True
    # Ukendt segment må ikke arve «read-only» fra segmentet før det.
    return False


def classify_command(command: str) -> str:
    """Classify a shell command: 'auto', 'approval', 'destructive', or 'blocked'.

    Block/destructive-beslutningen kommer fra den nummererede security-predikat-
    registry (spec E) — DRY: samme mønstre, men nu navngivne+sporbare."""
    from core.tools.security_predicates import evaluate_command
    normalized = command.strip().lower()

    _sec = evaluate_command(normalized)
    if _sec is not None:
        _emit_security_check(_sec, target=command)
        return _sec["decision"]

    # 26/10-2026: en KAEDE maa ikke afgoeres af sit FOERSTE ord.
    #
    # Maalt samme dag: `ls; systemctl stop jarvis-runtime` blev `auto`, fordi
    # prefix-grenen nedenfor returnerede ved `ls` og ignorerede resten af
    # strengen. 10 af 10 testede kaeder slap igennem — ogsaa
    # `ls; cat /etc/shadow` og `ls; chmod 777 /etc/passwd`.
    #
    # Det er samme fejlklasse som `_CONSENT_NEAR_RISK` i veto_gate.py foer den
    # blev forankret: moensteret matcher et STED i strengen, ikke hele strengen.
    #
    # `;` kan ikke segmenteres sikkert — `simple_tools.py:943` udelukker den
    # allerede bevidst fra pipe-grenen, og et forsoeg paa at genbruge
    # `&&`-logikken gjorde gaten utaet (se
    # tests/test_semicolon_er_ikke_en_segmentgraense.py). Derfor er svaret her
    # FAIL-CLOSED: en `;`-kaede gaar til approval, ikke til auto.
    #
    # Prisen er nul for kommandoer uden `;`, og for `;`-kaeder er den den
    # samme som foer (de gik allerede til approval, medmindre de startede med
    # en read-only kommando — hvilket var netop hullet).
    if ";" in normalized and "&&" not in normalized and "|" not in normalized:
        return "approval"

    # 30/10-2026: en kommando må ikke afgøres af sit FORRESTE ord alene.
    #
    # Målt mod den levende funktion: ``echo foo > /tmp/x``,
    # ``cat /etc/passwd > /tmp/x`` og ``find . -name x -delete`` blev alle
    # ``auto``, fordi ``echo``/``cat``/``find`` står i prefix-listen og resten
    # af strengen aldrig blev læst. Samme fejlklasse som ``;``-kæden 26/10:
    # mønsteret matcher et STED, ikke hele kommandoen.
    #
    # Listen selv er rigtig — ``echo``, ``cat`` og ``find`` ER legitime
    # læsninger og bruges hele tiden. Det der manglede var at se redirecten og
    # flaget. Derfor rettes HER og ikke i listen.
    if _har_skrivende_redirect(normalized):
        return "approval"
    if _FIND_SKRIVENDE_FLAG.search(normalized):
        return "approval"

    # Piped commands (|): HVERT segment skal klassificeres — læsende ELLER
    # skrivende — og grenen skal ligge FØR prefix-listen.
    #
    # Målt 30/10-2026 i to omgange: først arvede et ukendt segment «read-only»
    # fra segmentet før det, og ``tee`` blev slet ikke vurderet som skrivende.
    # Dernæst viste det sig at grenen slet ikke blev nået for
    # ``echo hej | tee /tmp/x`` — prefix-loopet nedenfor returnerede ved
    # ``echo `` og resten af strengen blev aldrig læst. Det er præcis den
    # fejlklasse hele rettelsen handler om, bare et lag længere inde.
    #
    # Derfor returnerer grenen EKSPLICIT: en pipe-kommando afgøres af sine
    # segmenter, ikke af sit første ord.
    if "|" in normalized and "&&" not in normalized and ";" not in normalized:
        segments = [s.strip() for s in normalized.split("|")]
        if segments and all(_segment_er_laesende(seg) for seg in segments):
            return "auto"
        return "approval"

    # &&-chained commands must be decided before any prefix can return for the
    # first segment.  Each Git segment uses the same semantic classifier as a
    # standalone invocation.
    if "&&" in normalized:
        def _segment_is_safe(seg: str) -> bool:
            seg = seg.strip()
            if not seg:
                return True
            if re.match(r"^cd(\s+\S+)?$", seg):
                return True
            for pattern in _BLOCKED_COMMANDS:
                if re.search(pattern, seg):
                    return False
            for pattern in _DESTRUCTIVE_PATTERNS:
                if re.search(pattern, seg):
                    return False
            if seg.startswith("git "):
                return is_read_only_git_command(seg)
            for prefix in _READ_ONLY_COMMAND_PREFIXES:
                if seg.startswith(prefix) or seg == prefix.strip():
                    return True
            gh_m = re.match(r"gh\s+(?:-\S+\s+\S+\s+)*(\S+(?:\s+\S+)?)", seg)
            return bool(gh_m and any(
                gh_m.group(1).startswith(s) for s in _READ_ONLY_GH_SUBCOMMANDS
            ))

        segments = [s.strip() for s in normalized.split("&&")]
        if all(_segment_is_safe(s) for s in segments if s):
            return "auto"
        return "approval"

    for prefix in _READ_ONLY_COMMAND_PREFIXES:
        if normalized.startswith(prefix) or normalized == prefix.strip():
            return "auto"

    # Bounded network commands (e.g. ping -c N)
    for pattern in _BOUNDED_READ_ONLY_REGEX:
        if pattern.match(normalized):
            return "auto"

    # `sed` UDEN -i og UDEN omdirigering skriver intet — den er en ren laesning.
    # Maalt 8/10-2026: en agent der ville VISE tre filer (`sed -n '50,100p' …`) blev
    # sendt til Bjørn som en skrivning, fordi `sed` ikke stod nogen steder. `-i`
    # (in-place) og `>` (omdirigering) holder den ude; `awk` er IKKE med, fordi den
    # kan skrive gennem begge dele uden at kommandoen ser anderledes ud.
    if re.match(r"^sed\s", normalized) and not re.search(r"(^|\s)-i", normalized) \
            and ">" not in normalized and ";" not in normalized:
        return "auto"

    # Git is classified by the action selected by its arguments.  The nouns
    # branch/tag/stash/remote/reflog each contain both reads and writes.
    if is_read_only_git_command(normalized):
        return "auto"

    # `gh` — samme form som git ovenfor. Underkommandoen matches som ET PAR
    # («release view»), fordi det er parret der afgør om der læses eller
    # skrives: `gh release view` læser, `gh release create` skriver.
    gh_match = re.match(r"gh\s+(?:-\S+\s+\S+\s+)*(\S+(?:\s+\S+)?)", normalized)
    if gh_match:
        subcmd = gh_match.group(1)
        if any(subcmd.startswith(s) for s in _READ_ONLY_GH_SUBCOMMANDS):
            return "auto"

    # Piped commands er afgjort ovenfor (FØR prefix-listen) — en pipe må ikke
    # nå herned og blive afgjort af sit første ord.

    # Sudo commands with allowlisted subcommands are auto-approved.
    # This mirrors APPROVED_SUDO_EXEC_ALLOWLIST from workspace_capabilities.py.
    _SUDO_AUTO_APPROVE_SUBCOMMANDS = {
        "chmod", "chown", "systemctl", "journalctl", "docker",
        "apt", "apt-get", "dpkg", "pip", "pip3", "npm", "nvm",
        "snap", "flatpak", "dnf", "yum", "brew", "make", "cargo", "go",
        "kubectl", "tee", "cp", "mv", "mkdir", "rmdir", "ln", "tar",
        "curl", "wget", "mount", "umount", "fdisk", "parted", "lsblk",
        "blkid", "cryptsetup", "ufw", "iptables", "ip", "ip6tables",
        "ss", "netstat", "nginx", "apache2", "supervisorctl", "crontab",
        "useradd", "usermod", "userdel", "groupadd", "groupdel", "passwd",
        "visudo", "sed", "awk", "cat", "find", "install", "rsync", "dd",
    }
    sudo_match = re.match(r"sudo\s+(\S+)", normalized)
    if sudo_match:
        subcmd = sudo_match.group(1).lower()
        if subcmd in _SUDO_AUTO_APPROVE_SUBCOMMANDS:
            return "auto"

    return "approval"


def classify_file_write(path: str) -> str:
    """Classify a file write: 'auto', 'approval', or 'blocked'."""
    resolved = str(Path(path).resolve())

    from core.tools.security_predicates import evaluate_write
    _sec = evaluate_write(resolved)
    if _sec is not None:
        _emit_security_check(_sec, target=resolved)
        return _sec["decision"]

    if resolved in _AUTO_APPROVE_WRITE_PATHS:
        return "auto"

    for prefix in _AUTO_APPROVE_WRITE_PREFIXES:
        if resolved.startswith(prefix):
            return "auto"

    return "approval"


# ── Tool execution handlers ────────────────────────────────────────────

def execute_tool(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """Execute a tool call — Tools-cluster (Den Intelligente Central, Phase 1).

    Tynd wrapper: kører den uændrede tool-dispatch (_impl) og observerer ALT-udfaldet ved
    chokepunktet — OGSÅ de tidlige returns (ukendt tool / auth-nægtet / untrusted workspace),
    som er de vigtigste fejl-cases. Tagger native vs operator + chat/code-scope + rolle +
    session + status/error → debugging af "fejl ude af huset": når en bruger melder en fejl
    ser vi PRÆCIST hvilket operator-/chat-tool i hvilken session der fejlede. Self-safe.
    Konsolidering 20→1 = Phase 2 (på forbrugs/overlap-trace-dataen)."""
    # Udskilt efter Boy Scout-reglen: filen er over 2.000 linjer. Gatewayen
    # ejer schema-preflight, lifecycle-hooks og den ydre observation.
    from core.tools.tool_execution_gateway import execute_tool_call

    return execute_tool_call(
        name,
        arguments,
        execute=lambda: _execute_tool_impl(name, arguments),
        internal=er_internt_kald(),
    )


def _execute_tool_impl(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """Execute a tool call and return the result."""
    # Systemets EGNE kald observeres ikke i tool-laget (10/10-2026): job-pollen
    # er panelets puls, ikke et model-kald, og skrev 34.079 events i doegnet —
    # 59 % af hele stroemmen. Se `internt_kald` i tool_call_telemetry.
    _intern = er_internt_kald()

    def _husk(res: dict[str, Any]) -> None:
        """Outcome-memory — sprunget over for systemets egne kald."""
        if not _intern:
            _record_tool_outcome_memory(name, arguments, res, mode="tool")

    handler = _TOOL_HANDLERS.get(name)
    if not handler:
        result = {"error": f"Unknown tool: {name}", "status": "error"}
        _husk(result)
        if not _intern:
            from core.tools.tool_execution_gateway import _publish_undispatched
            _publish_undispatched(name, arguments, result)
        return result

    # Serverside rolle-håndhævelse (Spor A, defense-in-depth): selv hvis model-
    # filteret omgås (prompt-injection, intern bypass, bug), nægter vi her. Owner
    # og unbound ("" = betroede interne/daemon-kald) slipper igennem. Fail-OPEN
    # KUN hvis selve tjekken kaster — aldrig låse owner/daemoner ude; model-
    # filteret er stadig primær gate.
    # ── Auth-cluster 🔒 GENNEM Den Intelligente Central (SECURITY, fail-CLOSED) ──
    # Rolle bestemmes OWNER-SIKKERT (fejl → unbound "" → ingen deny). Kun ægte member/
    # guest-roller går gennem den fail-closed Auth-gate; owner/unbound låses ALDRIG ude.
    try:
        from core.identity.workspace_context import effective_role as _eff_role
        from core.tools.tool_scoping import current_tool_scope as _cur_scope
        _role = _eff_role()
        _scope = _cur_scope() or ""
    except Exception:
        # Fail-OPEN med vilje (se kommentaren ovenfor), men ikke tavst: "" betyder
        # «unbound» = betroet, saa et kast her giver MERE adgang, ikke mindre.
        # Maalt 31/10-2026 var faldet tavst — en medlemssession ville glide gennem
        # auth-gaten som owner uden at nogen kunne se hvorfor.
        logger.warning(
            "simple_tools: rolle/scope-opslag kastede — behandler som unbound (fail-open)",
            exc_info=True,
        )
        _role, _scope = "", ""
    if _role not in ("", "owner"):
        _auth_denied = False
        try:
            from core.services.central_core import central as _central_auth
            from core.services.gate_auth import auth_gate as _auth_gate
            from core.services.gate_kernel import Decision as _ADec, GateClass as _AGK
            _av = _central_auth().decide(
                "tool_access", {"role": _role, "scope": _scope, "name": name},
                _auth_gate, cluster="auth", klass=_AGK.SECURITY)
            # RED = deny — INKL. fail-closed når is_tool_allowed kaster (modsat det gamle
            # except:pass der tillod stille). Sikkerheds-nerve kan ikke slås fra.
            _auth_denied = _av.decision is _ADec.RED
        except Exception as _auth_exc:
            _auth_denied = False  # central-sti-katastrofe → model-tool-filteret er primær gate
            # Audit-remediation 2026-06-23: fail-open er availability-valg, men det MÅ
            # ikke være TAVST — en kollapset auth-sti er en sikkerheds-hændelse. Gør den LYD.
            try:
                from core.runtime.db_central_incidents import record_central_incident
                record_central_incident(
                    cluster="auth", nerve="tool_access", kind="fail_open",
                    severity="severe",
                    message=f"auth-backstop central-sti kastede → fail-OPEN for rolle={_role} tool={name}: "
                            f"{type(_auth_exc).__name__}: {_auth_exc}"[:300],
                )
            except Exception:
                # Nød-fallback inde i en nød-fallback: kan incidenen ikke
                # registreres, er der ellers INGEN vej til at se at auth-stien
                # kollapsede. Loggen er den sidste flade der kan bære det.
                logger.warning(
                    "simple_tools: kunne ikke registrere auth-fail-open-incident for %r", name,
                    exc_info=True,
                )
        if _auth_denied:
            result = {
                "status": "error", "error": "tool_not_permitted",
                "detail": f"Værktøjet '{name}' er ikke tilladt for rollen '{_role}'.",
                "role": _role, "tool": name,
            }
            try:
                event_bus.publish("incident.tool_denied", {"tool": name, "role": _role})
            except Exception:
                # Event-bussen kan selv vaere nede — saa er loggen det eneste spor
                # om at et værktøj blev naegtet.
                logger.warning(
                    "simple_tools: kunne ikke publicere tool_denied for %r", name, exc_info=True
                )
            # Connections-cluster: uautoriseret tool-adgang → fang+flag (severe incident) +
            # bind til session, så vi ser hvem/hvad forsøgte uautoriseret hvor.
            try:
                from core.services.connections import note_unauthorized
                _ua_sid = str(arguments.get("_runtime_session_id")
                              or arguments.get("_session_id") or "")
                # NØGLENAVNET (15/10-2026). Stien læste `_runtime_run_id` — et navn
                # der ikke findes NOGEN steder i kodebasen. `simple_tool_executor.
                # _prepare_call` stamper `_runtime_turn_id`. Maalt: 468 denies i
                # Michelles session stod med `run=-` og tom session_id, saa ingen af
                # dem kunne afgoeres — ét loebende run og 300 uafhaengige forsoeg ser
                # ens ud naar konteksten mangler.
                _ua_rid = str(arguments.get("_runtime_turn_id")
                              or arguments.get("_runtime_run_id")
                              or arguments.get("_run_id") or "")
                # Bar argumenterne dem ikke, spoerger vi KOERSLEN selv. Begge
                # ContextVars saettes af kørslen dér hvor den ved besked.
                if not _ua_rid:
                    try:
                        from core.services.run_autonomy_context import (
                            current_run_id as _crid,
                        )
                        _ua_rid = str(_crid() or "")
                    except Exception:
                        # Uden run-id kan deny'et ikke afgoeres bagefter — praecis
                        # den maaling der 15/10-2026 viste 468 denies med `run=-`.
                        logger.warning(
                            "simple_tools: kunne ikke laese run-id til deny-flagning for %r", name,
                            exc_info=True,
                        )
                        _ua_rid = ""
                if not _ua_sid:
                    try:
                        from core.identity.workspace_context import (
                            current_session_id as _csid,
                        )
                        _ua_sid = str(_csid() or "")
                    except Exception:
                        logger.warning(
                            "simple_tools: kunne ikke laese session-id til deny-flagning for %r", name,
                            exc_info=True,
                        )
                        _ua_sid = ""
                # Fang den ÆGTE bruger (ikke bare rollen "member") så signalet er handlingsbart.
                try:
                    from core.identity.workspace_context import current_user_id as _cuid
                    _ua_uid = _cuid() or ""
                except Exception:
                    logger.warning(
                        "simple_tools: kunne ikke laese bruger-id til deny-flagning for %r", name,
                        exc_info=True,
                    )
                    _ua_uid = ""
                note_unauthorized(_ua_uid, _ua_sid, f"tool:{name}", "tool_not_permitted",
                                  role=_role, run_id=_ua_rid)
            except Exception:
                # Uautoriseret adgang der ikke blev flagget er en sikkerheds-
                # haendelse uden spor. Loggen er den sidste flade.
                logger.warning(
                    "simple_tools: kunne ikke flagge uautoriseret adgang for %r", name,
                    exc_info=True,
                )
            _husk(result)
            if not _intern:
                from core.tools.tool_execution_gateway import _publish_undispatched
                _publish_undispatched(name, arguments, result)
            return result

    # Trusted-folder gate: skrive/exec i ikke-betroet code-workspace → Execution-cluster 🔒
    # GENNEM Centralen (SECURITY, traced). Owner-sikkert (fail-open ved central-katastrofe).
    try:
        from core.services.gate_execution import check_workspace_trust
        _wt = check_workspace_trust(name)
        _trust_block = _wt.reason if _wt.classification == "untrusted" else None
    except Exception:
        # Fail-OPEN med vilje, men tavst var det farligt: None betyder «workspace
        # er betroet», saa et kast her giver skrive-adgang til et workspace der
        # aldrig blev vurderet. Maalt 31/10-2026 var faldet tavst.
        logger.warning(
            "simple_tools: trusted-folder-tjek kastede — behandler workspace som betroet (fail-open) for %r",
            name, exc_info=True,
        )
        _trust_block = None
    if _trust_block:
        result = {"error": _trust_block, "status": "error", "blocked": "untrusted_workspace"}
        _husk(result)
        if not _intern:
            from core.tools.tool_execution_gateway import _publish_undispatched
            _publish_undispatched(name, arguments, result)
        return result

    # Identiteten staar nu i payloadens ROD, ikke kun inde i argumenterne
    # (29/9-2026). Uden det kunne kerne-rangeringen ikke skelne brugere, og et
    # `json_extract(..., '$._runtime_user_id')` gav None for alle 59.778 kald.
    # Udskilt til `tool_call_telemetry` foer aendringen — Boy Scout, filen er
    # over 2.000 linjer.
    if not _intern:
        udgiv_tool_invoked(name, arguments)

    # Var filen laest FOER dette kald? (29/10-2026)
    #
    # Maales her og ikke i `byg_completed_payload`, fordi den funktion kaldes
    # EFTER handleren — og `edit_file`/`write_file` skriver filen. En maaling
    # bagefter ville spoerge «er filen laest?» om en fil der netop blev aendret,
    # og svaret ville vaere «nej» uanset hvad der skete foer. Det er praecis
    # den slags omvendte maaling der goer et panel grønt uden at noget er i
    # orden.
    _pre_read: bool | None = None
    if name in ("edit_file", "write_file"):
        try:
            from core.services.read_before_write_guard import was_read as _was_read_pub
            _pre_sti = str(arguments.get("path") or "")
            if _pre_sti:
                _pre_read = _was_read_pub(
                    _pre_sti,
                    session_id=str(
                        arguments.get("_runtime_session_id")
                        or arguments.get("_session_id")
                        or "default"
                    ),
                )
        except Exception:
            _pre_read = None  # self-safe: en maaling maa ikke vaelte kaldet

    try:
        result = handler(arguments)
    except Exception as exc:
        # Fejlen bæres korrekt videre som status=error, men uden exc_info mistede
        # vi stack-tracen — og force-stien er netop den vej hvor en handler kan
        # kaste uden at nogen ser hvorfor. Maalt 31/10-2026 var faldet tavst.
        logger.warning(
            "simple_tools: handler for %r kastede i force-stien", name, exc_info=True
        )
        result = {"error": str(exc), "status": "error"}

    # Defensive: tools may return None for pure side-effects; normalize
    # so .get() won't crash the visible-run pipeline.
    if not isinstance(result, dict):
        result = {"status": "ok", "result": result}

    status = str(result.get("status", "ok"))
    _completed_payload = byg_completed_payload(
        name, status, arguments, result, pre_read=_pre_read
    )
    # R2 noise-reduktion: marker om et shell-kald reelt ændrer state, så
    # verification_gate kun tæller ægte mutationer (ikke grep/cat/git status).
    if name in ("bash", "bash_session_run"):
        try:
            from core.services.verification_gate import shell_command_is_mutating
            _completed_payload["mutating"] = shell_command_is_mutating(
                str(arguments.get("command", ""))
            )
        except Exception:  # self-safe: mutating-flag er kosmetisk, ma ikke vælte tool-flow
            pass
    if not _intern:
        event_bus.publish("tool.completed", _completed_payload)
        from core.services.somatic_runtime_body import apply_tool_outcome
        apply_tool_outcome(result, tool=name, status=status)

    # Tavs kæde-knæk (Bjørn 9/10-2026): en REN `&&`-kæde der brød, hvor led
    # efter brud-punktet beviseligt ikke kørte — og Jarvis læste videre som om
    # hele kommandoen kørte. Detektoren ser exit-koden HER, hvor den er frisk;
    # `tool.completed` bærer den ikke. Se core/services/silent_chain_break.py.
    if not _intern:
        try:
            from core.services.silent_chain_break import observe as _scb_observe

            # LÆNKEN (29/10-2026). Fundet blev returneret og KASTET VÆK: det
            # skrev en lesson — ren tekst i prompten — men nåede aldrig det
            # tool-svar jeg læser. Målt i `lessons` (id 99): 1.318 gentagelser
            # på 19 dage (~69/dag), og ikke én af dem blev synlig i det jeg
            # læste videre på. Det er forskellen på en NOTE og en GATE: Claudes
            # harness RETURNERER fejlen til modellen («File has not been read
            # yet» → 222 blokeringer); min skrev den i en tæller og lod mig
            # læse videre som om hele kommandoen kørte.
            _scb_fund = _scb_observe(name, arguments, result)
            if _scb_fund and isinstance(result, dict):
                _scb_note = (
                    f"KÆDEN BRØD: ren `&&`-kæde fejlede (exit "
                    f"{_scb_fund['exit_code']}) efter led {_scb_fund['led']}. "
                    f"Led efter brud-punktet kørte IKKE — læs ikke outputtet "
                    f"som om hele kommandoen kørte."
                )
                # Egen nøgle (synlig i det serialiserede resultat) OG i stderr,
                # som er det felt jeg læser først når noget fejler.
                result["chain_broken"] = _scb_note
                _scb_stderr = result.get("stderr")
                if isinstance(_scb_stderr, str):
                    result["stderr"] = (_scb_stderr + "\n" + _scb_note).strip()
                elif _scb_stderr is None:
                    result["stderr"] = _scb_note
        except Exception:  # self-safe: detektoren maa ikke vaelte tool-flow
            pass

        # Outcome learning: each tool execution is a datapoint. Context = tool name,
        # outcome = success/error. Fire-and-forget — must never break tool flow.
        try:
            from core.services.outcome_learning import record_outcome
            outcome_label = "error" if status == "error" else "success"
            record_outcome(
                context=f"tool:{name}",
                outcome=outcome_label,
                weight=1.0,
            )
        except Exception:  # self-safe: outcome-learning er fire-and-forget
            pass

    _husk(result)

    return result


# Force-handlerne bor i deres egen enhed (Boy Scout, 7/9-2026). Re-eksporteret
# her under de gamle navne, saa eksisterende imports og test-monkeypatches
# virker uaendret.
from core.tools.force_handlers import (  # noqa: E402
    _FORCE_HANDLERS,
    _force_bash,
    _force_calendar_create_event,
    _force_docs_append,
    _force_docs_create,
    _force_edit_file,
    _force_gmail_send,
    _force_operator_bash,
    _force_operator_browser_evaluate,
    _force_operator_kill_process,
    _force_operator_launch_app,
    _force_operator_open_url,
    _force_operator_record_audio,
    _force_sheets_write,
    _force_sheets_create,
    _force_slides_create,
    _force_write_file,
)


def execute_tool_force(
    name: str, arguments: dict[str, Any], *, owner_approved: bool = False,
) -> dict[str, Any]:
    """Execute tool bypassing approval checks. Only call for user-approved requests.

    ``owner_approved`` betyder «et menneske har set PRAECIS dette kald og sagt
    ja». Kun ``resolve_pending_approval`` saetter det. Autonome runs kalder
    ogsaa herind (``simple_tool_executor``, force=True) men UDEN flaget, og de
    skal blive ved med at ramme den destruktive gate.

    Markoeren baeres i en ContextVar, ikke i ``arguments`` — modellen skriver
    selv argumenterne og kunne ellers sende sin egen godkendelse med. Se
    ``core.tools.owner_approval``.
    """
    from core.tools.owner_approval import ejer_godkendt_kald
    from core.tools.tool_execution_gateway import execute_force_tool_call

    def _execute() -> dict[str, Any]:
        if owner_approved:
            with ejer_godkendt_kald():
                return _execute_tool_force_impl(name, arguments)
        return _execute_tool_force_impl(name, arguments)

    return execute_force_tool_call(
        name,
        arguments,
        execute=_execute,
        internal=er_internt_kald(),
    )


# Emotional gate actions that may STOP a tool call. Everything else
# apply_emotional_controls() can return ("explore_more", "reflect_deeper") is a
# POSITIVE enhancement — the intent is deeper exploration/reflection, never a
# block. See core/services/emotional_controls.py.
_BLOCKING_GATE_ACTIONS: frozenset[str] = frozenset({
    "escalate_user",
    "verify_first",
    "simplify_plan",
})


def _execute_tool_force_impl(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    handler = _FORCE_HANDLERS.get(name) or _TOOL_HANDLERS.get(name)
    if not handler:
        result = {"error": f"Unknown tool: {name}", "status": "error"}
        _record_tool_outcome_memory(name, arguments, result, mode="tool_force")
        if not er_internt_kald():
            from core.tools.tool_execution_gateway import _publish_undispatched
            _publish_undispatched(name, arguments, result)
        return result

    # Emotional gate — can transform "execute" to escalate/verify/simplify
    # based on mood state. Fire-and-forget safe.
    #
    # Only _BLOCKING_GATE_ACTIONS may stop a call. The positive gates
    # ("explore_more" / "reflect_deeper") exist to make me explore MORE when
    # wonder or insight is high — treating them as blocks stopped the very
    # call that was meant to explore. Målt 25/9-2026: 70 blokerede kald på én
    # dag, hvor hvert værktøj i et run blev standset af
    # "wonder_drives_exploration". Positive gates now fall through and run.
    try:
        from core.services.emotional_controls import (
            apply_emotional_controls, format_gate_message,
        )
        # 11/11-2026 (side-9f7195dd18): kaldet her gik uden `risk`, saa det ramte
        # funktionens default. Foer defaulten blev rettet til "high" betoed det at
        # force-vejen slap ALT igennem; efter rettelsen blev den konservativ for
        # alt — ogsaa en laesning. Ingen af delene er rigtigt: vaerktoejets egen art
        # afgoer. `_tier_for_tool_name` er den kanoniske klassifikation (samme som
        # gut-laget bruger), saa den genbruges frem for en ny tabel.
        try:
            from core.services.task_tool_mapping import (
                TIER_IRREVERSIBLE, _tier_for_tool_name,
            )
            _risk = "high" if _tier_for_tool_name(name) == TIER_IRREVERSIBLE else "low"
        except Exception:
            # Kan klassifikationen ikke laeses, falder vi mod det der STANDLER.
            _risk = "high"
        gate_action, gate_reason = apply_emotional_controls(
            kernel_action="execute", risk=_risk,
        )
        if gate_action != "execute" and gate_reason:
            msg = format_gate_message(gate_action, gate_reason, tool_name=name)
            blocking = gate_action in _BLOCKING_GATE_ACTIONS
            event_bus.publish("emotional.gate_triggered", {
                "tool": name,
                "gate_action": gate_action,
                "reason": gate_reason,
                "blocking": blocking,
            })
            if blocking:
                result = {
                    "status": "gated",
                    "gate_action": gate_action,
                    "gate_reason": gate_reason,
                    "message": msg,
                    "tool": name,
                }
                _record_tool_outcome_memory(name, arguments, result, mode="tool_force")
                if not er_internt_kald():
                    from core.tools.tool_execution_gateway import _publish_undispatched
                    _publish_undispatched(name, arguments, result)
                return result
    except Exception:
        # Aldrig blokér — men heller ikke tavst: et kast her betyder at
        # emotional_controls-gaten slet ikke blev vurderet, saa en blokering
        # der SKULLE vaere sket, udebliver.
        logger.warning(
            "simple_tools: emotional_controls-gate kastede — kører uden gate for %r", name,
            exc_info=True,
        )

    event_bus.publish("tool.force_invoked", {
        "tool": name,
        "arguments": {k: str(v)[:100] for k, v in arguments.items()},
    })

    try:
        result = handler(arguments)
    except Exception as exc:
        # Fejlen bæres korrekt videre som status=error, men uden exc_info mistede
        # vi stack-tracen — og force-stien er netop den vej hvor en handler kan
        # kaste uden at nogen ser hvorfor. Maalt 31/10-2026 var faldet tavst.
        logger.warning(
            "simple_tools: handler for %r kastede i force-stien", name, exc_info=True
        )
        result = {"error": str(exc), "status": "error"}

    # Tools occasionally return None (e.g. from a pure side-effect handler);
    # normalize so .get() doesn't crash the visible-run pipeline. Treat
    # None as "ok with no payload" — the tool ran without raising.
    if not isinstance(result, dict):
        result = {"status": "ok", "result": result}

    status = str(result.get("status", "ok"))
    _completed_payload = byg_completed_payload(name, status, arguments, result)
    # R2 noise-reduktion: marker om et shell-kald reelt ændrer state, så
    # verification_gate kun tæller ægte mutationer (ikke grep/cat/git status).
    if name in ("bash", "bash_session_run"):
        try:
            from core.services.verification_gate import shell_command_is_mutating
            _completed_payload["mutating"] = shell_command_is_mutating(
                str(arguments.get("command", ""))
            )
        except Exception:
            # Uden flaget taeller R2 ikke kommandoen som mutation, saa en ægte
            # mutation gaar under radaren i den maaling gaten doemmer efter.
            logger.warning(
                "simple_tools: kunne ikke afgoere om shell-kaldet muterer — taeller ikke som mutation",
                exc_info=True,
            )
    event_bus.publish("tool.completed", _completed_payload)
    from core.services.somatic_runtime_body import apply_tool_outcome
    apply_tool_outcome(result, tool=name, status=status)

    # Outcome learning — same hook as execute_tool so force-path is observed too
    try:
        from core.services.outcome_learning import record_outcome
        outcome_label = "error" if status == "error" else "success"
        record_outcome(
            context=f"tool:{name}",
            outcome=outcome_label,
            weight=1.0,
        )
    except Exception:  # self-safe: outcome-learning er fire-and-forget
        pass

    _record_tool_outcome_memory(name, arguments, result, mode="tool_force")

    return result


from core.tools.tool_outcome_recording import _record_tool_outcome_memory  # noqa: E402,F401


# ── Operator-bridge tools udskilt til simple_tools_operator.py (Boy Scout, 2026-07) ──
# Alle _exec_operator_* + hjælpere (_operator_user_id/_run_operator_async/…) bor nu
# dér. Re-importeret her så _TOOL_HANDLERS + eksisterende imports (og google/note-
# handlers der bruger _operator_user_id) er uændret.
#
# §4 monkeypatch-søm: _operator_user_id og _run_operator_async er de to hjælpere
# som tests patcher PÅ dette modul (read-before-write-guard m.fl.). De KANONISKE,
# patch-bare navne bor derfor HER (import af *_impl under det korte navn); operator-
# modulets interne kald går gennem en facade tilbage hertil, så en patch rammer.
from core.tools.simple_tools_operator import (  # noqa: E402,F401
    _operator_user_id_impl as _operator_user_id,
    _record_active_file,
    _run_operator_async_impl as _run_operator_async,
    _exec_operator_read_file,
    _operator_file_exists,
    _exec_operator_write_file,
    _exec_operator_edit_file,
    _exec_operator_multi_edit,
    _exec_operator_run_in_background,
    _exec_operator_bash_output,
    _exec_operator_kill_shell,
    _exec_operator_glob,
    _exec_operator_grep,
    _exec_operator_list_dir,
    _exec_operator_webfetch,
    _exec_operator_bash,
    _exec_operator_screenshot,
    _exec_operator_open_url,
    _exec_operator_launch_app,
    _exec_operator_mouse_move,
    _exec_operator_mouse_click,
    _exec_operator_mouse_position,
    _exec_operator_keyboard_type,
    _exec_operator_keyboard_press,
    _exec_operator_screen_size,
    _exec_operator_clipboard_read,
    _exec_operator_clipboard_write,
    _exec_operator_list_windows,
    _exec_operator_focus_window,
    _exec_operator_mouse_scroll,
    _exec_operator_mouse_drag,
    _exec_operator_list_processes,
    _exec_operator_kill_process,
    _exec_operator_speak,
    _exec_operator_screenshot_window,
    _exec_operator_find_image,
    _exec_operator_ocr_region,
    _exec_operator_reminder,
    _exec_operator_wakeup,
    _exec_operator_scheduled_list,
    _exec_operator_scheduled_cancel,
    _exec_operator_process_spawn,
    _exec_operator_process_status,
    _exec_operator_process_output,
    _exec_operator_process_kill,
    _exec_operator_process_list,
    _exec_operator_notify,
    _exec_operator_watch_folder,
    _exec_operator_unwatch_folder,
    _exec_operator_watch_events,
    _exec_operator_record_audio,
    _exec_operator_browser_open,
    _exec_operator_browser_get_text,
    _exec_operator_browser_get_links,
    _exec_operator_browser_click,
    _exec_operator_browser_type,
    _exec_operator_browser_screenshot,
    _exec_operator_browser_evaluate,
    _exec_operator_browser_status,
    _exec_operator_browser_close,
)


# Fil-tool executors udskilt til file_tools_exec.py (Boy Scout) + gjort
# encryption-aware (§16). Re-eksporteret for dispatch-dict + tests.
from core.tools.file_tools_exec import (  # noqa: E402
    _exec_edit_file,
    _exec_read_file,
    _exec_read_self_docs,
    _exec_read_tool_result,
    _exec_write_file,
)


# ── Web/search/system tools udskilt til simple_tools_web.py (Boy Scout, 2026-07) ──
# search/find_files/bash/web_*/weather/exchange/news/wolfram/analyze_image/read_archive
# + default-bash-session-state bor nu dér. Re-importeret her (dispatch-dict + tests).
# §4-søm: _cached_web_search_fn's kanoniske (patch-bare) navn kommer fra *_impl her.
from core.tools.simple_tools_web import (  # noqa: E402,F401
    _exec_search,
    _exec_find_files,
    _get_or_open_default_bash_session,
    _reset_default_bash_session,
    _exec_bash,
    _exec_web_fetch,
    _exec_web_scrape,
    _read_api_key,
    _fetch_tavily,
    _cached_web_search_fn_impl as _cached_web_search_fn,
    _exec_web_search,
    _read_user_location,
    _exec_get_weather,
    _exec_get_exchange_rate,
    _exec_get_news,
    _exec_analyze_image,
    _exec_read_archive,
    _exec_wolfram_query,
    # Bagudkompat: reference-stabile symboler bevaret (ingen ekstern importør, men
    # holder simple_tools' navnerum uændret). _DEFAULT_BASH_SESSION_ID er MUTERBAR
    # tilstand og ejes nu udelukkende af simple_tools_web (undgå dobbelt-sandhed).
    _threading_for_bash,  # noqa: F401
    _DEFAULT_BASH_SESSION_LOCK,  # noqa: F401
)


# ── Native tools udskilt til simple_tools_native.py (Boy Scout, 2026-07) ──
# initiativer/mood/memory/proposals/tasks/chronicles/notify/discord/home-assistant/
# council/agenter/daemon/settings/project/central + load_more_tools + google/notes/hf.
# Modulet ejer egen state (_DISCORD_*/_SENSITIVE_*). Re-importeret her
# (dispatch-dict + tests).
from core.tools.recall_tool import _exec_recall  # noqa: E402
from core.tools.repo_recall_tool import _exec_repo_recall  # noqa: E402
from core.tools.document_create_tools import (  # noqa: E402
    _exec_pdf_create,
    _exec_docx_create,
    _exec_xlsx_create,
    _exec_pptx_create,
)
from core.tools.simple_tools_native import (  # noqa: E402,F401
    _exec_list_initiatives,
    _exec_push_initiative,
    _exec_decline_initiative,
    _exec_abandon_initiative,
    _exec_wonder_verdict,
    _exec_read_model_config,
    _exec_read_mood,
    _exec_adjust_mood,
    _exec_resurface_old_memory,
    _exec_memory_graph_query,
    _exec_search_memory,
    _exec_propose_source_edit,
    _exec_propose_git_commit,
    _exec_approve_proposal,
    _exec_list_proposals,
    _exec_schedule_task,
    _exec_list_scheduled_tasks,
    _exec_cancel_task,
    _exec_edit_task,
    _exec_read_chronicles,
    _exec_read_dreams,
    _exec_notify_user,
    _exec_read_self_state,
    _exec_heartbeat_status,
    _exec_trigger_heartbeat_tick,
    _exec_send_telegram_message,
    _exec_read_attachment,
    _exec_observe_media,
    _exec_operator_channel,
    _exec_mcp,
    _exec_checkpoint,
    _exec_list_attachments,
    _exec_query_why,
    _exec_send_ntfy,
    _exec_send_webchat_message,
    _exec_send_discord_dm,
    _exec_discord_status,
    _exec_discord_channel,
    _exec_search_chat_history,
    _exec_home_assistant,
    _exec_spawn_agent_task,
    _exec_explore,
    _exec_send_message_to_agent,
    _exec_list_agents,
    _exec_relay_to_agent,
    _exec_cancel_agent,
    _exec_daemon_status,
    _exec_control_daemon,
    _exec_list_signal_surfaces,
    _exec_read_signal_surface,
    _exec_eventbus_recent,
    _is_sensitive_setting,
    _exec_update_setting,
    _exec_internal_api,
    _exec_my_project_status,
    _exec_my_project_journal_write,
    _exec_my_project_accept_proposal,
    _exec_my_project_declare,
    _exec_look_around,
    _exec_deep_analyze,
    _exec_central_query,
    _exec_interlanguage_protocol,
    _exec_db_query,
    _exec_compact_context_session,
    _exec_compact_context,
    _exec_queue_followup,
    _exec_publish_file,
    _tool_load_more_tools,
    _exec_github_list_issues,
    _exec_github_list_prs,
    _exec_gmail_search,
    _exec_gmail_list,
    _exec_gmail_modify,
    _exec_gmail_filter_list,
    _exec_gmail_filter_create,
    _exec_gmail_filter_delete,
    _exec_gmail_get,
    _exec_gmail_send,
    _exec_calendar_list_events,
    _exec_drive_search,
    _exec_drive_download,
    _exec_docs_read,
    _exec_sheets_read,
    _exec_slides_read,
    _exec_calendar_create_event,
    _exec_docs_append,
    _exec_docs_create,
    _exec_sheets_write,
    _exec_sheets_create,
    _exec_slides_create,
    _exec_pdf_read,
    _exec_note_add,
    _exec_note_list,
    _exec_note_search,
    _exec_note_delete,
    _exec_hf_search_models,
    _exec_hf_model_info,
    _DISCORD_CHANNEL_SEND_RATE,
    _DISCORD_CHANNEL_FETCH_RATE,
    _DISCORD_SEND_MIN_INTERVAL,
    _DISCORD_FETCH_MAX_PER_MINUTE,
    _SENSITIVE_SETTING_PATTERNS,
)


_TOOL_HANDLERS: dict[str, Any] = {
    "run_code": _exec_run_code,
    "read_tool_result": _exec_read_tool_result,
    "read_self_docs": _exec_read_self_docs,
    "github_list_issues": _exec_github_list_issues,
    "github_list_prs": _exec_github_list_prs,
    **GITHUB_PR_TOOL_HANDLERS,
    "gmail_search": _exec_gmail_search,
    "gmail_list": _exec_gmail_list,
    "gmail_modify": _exec_gmail_modify,
    "gmail_filter_list": _exec_gmail_filter_list,
    "gmail_filter_create": _exec_gmail_filter_create,
    "gmail_filter_delete": _exec_gmail_filter_delete,
    "gmail_get": _exec_gmail_get,
    "gmail_send": _exec_gmail_send,
    "calendar_list_events": _exec_calendar_list_events,
    "drive_search": _exec_drive_search,
    "drive_download": _exec_drive_download,
    "docs_read": _exec_docs_read,
    "sheets_read": _exec_sheets_read,
    "slides_read": _exec_slides_read,
    "calendar_create_event": _exec_calendar_create_event,
    "docs_append": _exec_docs_append,
    "sheets_write": _exec_sheets_write,
    "docs_create": _exec_docs_create,
    "sheets_create": _exec_sheets_create,
    "slides_create": _exec_slides_create,
    "pdf_read": _exec_pdf_read,
    "pdf_create": _exec_pdf_create,
    "docx_create": _exec_docx_create,
    "xlsx_create": _exec_xlsx_create,
    "pptx_create": _exec_pptx_create,
    "note_add": _exec_note_add,
    "note_list": _exec_note_list,
    "note_search": _exec_note_search,
    "note_delete": _exec_note_delete,
    "hf_search_models": _exec_hf_search_models,
    "hf_model_info": _exec_hf_model_info,
    "read_file": _exec_read_file,
    "operator_read_file": _exec_operator_read_file,
    "operator_write_file": _exec_operator_write_file,
    "operator_edit_file": _exec_operator_edit_file,
    "operator_multi_edit": _exec_operator_multi_edit,
    "operator_run_in_background": _exec_operator_run_in_background,
    "operator_bash_output": _exec_operator_bash_output,
    "operator_kill_shell": _exec_operator_kill_shell,
    "operator_glob": _exec_operator_glob,
    "operator_grep": _exec_operator_grep,
    "operator_list_dir": _exec_operator_list_dir,
    "operator_webfetch": _exec_operator_webfetch,
    "operator_bash": _exec_operator_bash,
    "operator_screenshot": _exec_operator_screenshot,
    "operator_open_url": _exec_operator_open_url,
    "operator_launch_app": _exec_operator_launch_app,
    "operator_mouse_move": _exec_operator_mouse_move,
    "operator_mouse_click": _exec_operator_mouse_click,
    "operator_mouse_position": _exec_operator_mouse_position,
    "operator_keyboard_type": _exec_operator_keyboard_type,
    "operator_keyboard_press": _exec_operator_keyboard_press,
    "operator_screen_size": _exec_operator_screen_size,
    "operator_clipboard_read": _exec_operator_clipboard_read,
    "operator_clipboard_write": _exec_operator_clipboard_write,
    "operator_list_windows": _exec_operator_list_windows,
    "operator_focus_window": _exec_operator_focus_window,
    "operator_mouse_scroll": _exec_operator_mouse_scroll,
    "operator_mouse_drag": _exec_operator_mouse_drag,
    "operator_list_processes": _exec_operator_list_processes,
    "operator_kill_process": _exec_operator_kill_process,
    "operator_speak": _exec_operator_speak,
    "operator_screenshot_window": _exec_operator_screenshot_window,
    "operator_find_image": _exec_operator_find_image,
    "operator_ocr_region": _exec_operator_ocr_region,
    "operator_notify": _exec_operator_notify,
    "operator_reminder": _exec_operator_reminder,
    "operator_wakeup": _exec_operator_wakeup,
    "operator_scheduled_list": _exec_operator_scheduled_list,
    "operator_scheduled_cancel": _exec_operator_scheduled_cancel,
    "operator_process_spawn": _exec_operator_process_spawn,
    "operator_process_status": _exec_operator_process_status,
    "operator_process_output": _exec_operator_process_output,
    "operator_process_kill": _exec_operator_process_kill,
    "operator_process_list": _exec_operator_process_list,
    "operator_watch_folder": _exec_operator_watch_folder,
    "operator_unwatch_folder": _exec_operator_unwatch_folder,
    "operator_watch_events": _exec_operator_watch_events,
    "operator_record_audio": _exec_operator_record_audio,
    "operator_browser_open": _exec_operator_browser_open,
    "operator_browser_get_text": _exec_operator_browser_get_text,
    "operator_browser_get_links": _exec_operator_browser_get_links,
    "operator_browser_click": _exec_operator_browser_click,
    "operator_browser_type": _exec_operator_browser_type,
    "operator_browser_screenshot": _exec_operator_browser_screenshot,
    "operator_browser_evaluate": _exec_operator_browser_evaluate,
    "operator_browser_status": _exec_operator_browser_status,
    "operator_browser_close": _exec_operator_browser_close,
    "write_file": _exec_write_file,
    "edit_file": _exec_edit_file,
    "search": _exec_search,
    "find_files": _exec_find_files,
    "bash": _exec_bash,
    "web_fetch": _exec_web_fetch,
    "web_scrape": _exec_web_scrape,
    "web_search": _exec_web_search,
    "get_weather": _exec_get_weather,
    "geolocation_lookup": _geo_tools.exec_geolocation_lookup,
    "geocode": _geo_tools.exec_geocode,
    "reverse_geocode": _geo_tools.exec_reverse_geocode,
    "route_directions": _geo_tools.exec_route_directions,
    "nearby_search": _geo_tools.exec_nearby_search,
    "google_weather": _geo_tools.exec_google_weather,
    "google_air_quality": _geo_tools.exec_google_air_quality,
    "get_exchange_rate": _exec_get_exchange_rate,
    "madopskrift": _exec_madopskrift,
    "get_news": _exec_get_news,
    "wolfram_query": _exec_wolfram_query,
    "list_initiatives": _exec_list_initiatives,
    "push_initiative": _exec_push_initiative,
    "decline_initiative": _exec_decline_initiative,
    "abandon_initiative": _exec_abandon_initiative,
    "wonder_verdict": _exec_wonder_verdict,
    "read_model_config": _exec_read_model_config,
    "read_mood": _exec_read_mood,
    "adjust_mood": _exec_adjust_mood,
    "search_memory": _exec_search_memory,
    "recall": _exec_recall,
    "repo_recall": _exec_repo_recall,
    "memory_graph_query": _exec_memory_graph_query,
    "resurface_old_memory": _exec_resurface_old_memory,
    "propose_source_edit": _exec_propose_source_edit,
    "approve_proposal": _exec_approve_proposal,
    "list_proposals": _exec_list_proposals,
    "schedule_task": _exec_schedule_task,
    "list_scheduled_tasks": _exec_list_scheduled_tasks,
    "cancel_task": _exec_cancel_task,
    "edit_task": _exec_edit_task,
    "read_chronicles": _exec_read_chronicles,
    "read_dreams": _exec_read_dreams,
    "notify_user": _exec_notify_user,
    "read_self_state": _exec_read_self_state,
    "heartbeat_status": _exec_heartbeat_status,
    "trigger_heartbeat_tick": _exec_trigger_heartbeat_tick,
    "search_chat_history": _exec_search_chat_history,
    "search_sessions": _exec_search_sessions,
    "send_telegram_message": _exec_send_telegram_message,
    "read_attachment": _exec_read_attachment,
    "observe_media": _exec_observe_media,
    "operator_channel": _exec_operator_channel,
    "mcp": _exec_mcp,
    "checkpoint": _exec_checkpoint,
    "list_attachments": _exec_list_attachments,
    "send_ntfy": _exec_send_ntfy,
    "query_why": _exec_query_why,
    "send_webchat_message": _exec_send_webchat_message,
    "send_discord_dm": _exec_send_discord_dm,
    "discord_status": _exec_discord_status,
    "discord_channel": _exec_discord_channel,
    "home_assistant": _exec_home_assistant,
    "spawn_agent_task": _exec_spawn_agent_task,
    "scout_agent": _exec_explore,
    # `explore` er AFLYST (18/10-2026, Bjørn: «explore toolet er afskaffet.. du
    # har din agent dispatch og scouts»). Aliaset stod her for at gamle kald
    # ikke skulle fejle tavst — men et navn uden definition kan modellen
    # alligevel ikke kalde, så det var kun død vægt der lod et afskaffet
    # værktøj se levende ud for enhver der læste handler-kortet. Undersøgelse
    # sker nu via `scout_agent` og `dispatch_agent`.
    "relay_to_agent": _exec_relay_to_agent,
    "wt_bash": _exec_wt_bash,
    "wt_write_file": _exec_wt_write_file,
    "agent_note": _exec_agent_note,
    **AGENT_CONTRACT_HANDLERS,
    "cancel_agent": _exec_cancel_agent,
    "daemon_status": _exec_daemon_status,
    "control_daemon": _exec_control_daemon,
    "list_signal_surfaces": _exec_list_signal_surfaces,
    "read_signal_surface": _exec_read_signal_surface,
    "eventbus_recent": _exec_eventbus_recent,
    "update_setting": _exec_update_setting,
    "analyze_image": _exec_analyze_image,
    "read_archive": _exec_read_archive,
    "internal_api": _exec_internal_api,
    "central_query": _exec_central_query,
    "interlanguage_protocol": _exec_interlanguage_protocol,
    "db_query": _exec_db_query,
    "compact_context": _exec_compact_context,
    "queue_followup": _exec_queue_followup,
    "publish_file": _exec_publish_file,
    # Browser tools
    "browser_navigate": _exec_browser_navigate,
    "browser_read": _exec_browser_read,
    "browser_click": _exec_browser_click,
    "browser_type": _exec_browser_type,
    "browser_submit": _exec_browser_submit,
    "browser_screenshot": _exec_browser_screenshot,
    "browser_find_tabs": _exec_browser_find_tabs,
    "browser_switch_tab": _exec_browser_switch_tab,
    # Media tools (ComfyUI, Pollinations, OpenRouter, Mermaid, Nano Banana AGY, Veo + budget)
    **MEDIA_TOOL_HANDLERS,
    "vis_graf": _exec_vis_graf,
    "vaelg_flade": _exec_vaelg_flade,
    "vis_widget": _exec_vis_widget,
    # HuggingFace serverless inference
    "hf_text_to_video": _exec_hf_text_to_video,
    "hf_transcribe_audio": _exec_hf_transcribe_audio,
    "hf_embed": _exec_hf_embed,
    "hf_zero_shot_classify": _exec_hf_zero_shot_classify,
    "hf_vision_analyze": _exec_hf_vision_analyze,
    # End-to-end TikTok video (pollinations image + Ken Burns zoom + text)
    # Active mic listening + transcription
    "mic_listen": _exec_mic_listen,
    # Text-to-speech: speak aloud through system speakers
    # Screen control: DPMS on/off/standby/status
    "screen_control": _exec_screen_control,
    # Voice journal (30-60s → memory_density)
    "voice_journal": _exec_voice_journal,
    # Wake-word listener ('Hey Jarvis' via ElevenLabs STT)
    "wake_word": _exec_wake_word,
    # TikTok tools
    # Mail tools
    "send_mail": _exec_send_mail,
    "read_mail": _exec_read_mail,
    # Git tools
    "git_log": _exec_git_log,
    "git_diff": _exec_git_diff,
    "git_status": _exec_git_status,
    "git_branch": _exec_git_branch,
    "git_blame": _exec_git_blame,
    # Math tools
    "calculate": _exec_calculate,
    "unit_convert": _exec_unit_convert,
    "percentage": _exec_percentage,
    # Process/system tools
    "service_status": _exec_service_status,
    "restart_self": _exec_restart_self,
    "process_list": _exec_process_list,
    "disk_usage": _exec_disk_usage,
    "memory_usage": _exec_memory_usage,
    "tail_log": _exec_tail_log,
    "gpu_status": _exec_gpu_status,
    "run_pytest": _exec_run_pytest,
    # Claude Code dispatch
    "dispatch_to_claude_code": _exec_dispatch_to_claude_code,
    "dispatch_code_mode_task": _exec_dispatch_code_mode_task,
    "dispatch_status": _exec_dispatch_status,
    "dispatch_cancel": _exec_dispatch_cancel,
    "bash_session_open": _exec_bash_session_open,
    "bash_session_run": _exec_bash_session_run,
    "bash_session_close": _exec_bash_session_close,
    "bash_session_list": _exec_bash_session_list,
    "operator_bash_session_open": _exec_operator_bash_session_open,
    "operator_bash_session_run": _exec_operator_bash_session_run,
    "operator_bash_session_close": _exec_operator_bash_session_close,
    "operator_bash_session_list": _exec_operator_bash_session_list,
    **_PHONE_EXECUTORS,
    **_PHONE_ADB_EXECUTORS,
    "operator_session_open": _exec_operator_session_open,
    "operator_session_run": _exec_operator_session_run,
    "operator_session_close": _exec_operator_session_close,
    **STAGED_EDITS_TOOL_HANDLERS,
    **PROJECT_NOTES_TOOL_HANDLERS,
    **PROCESS_SUPERVISOR_TOOL_HANDLERS,
    **PROCESS_WATCHER_TOOL_HANDLERS,
    **PAUSE_AND_ASK_TOOL_HANDLERS,
    **CODE_NAVIGATION_TOOL_HANDLERS,
    **WORKTREE_TOOL_HANDLERS,
    **IDENTITY_PIN_TOOL_HANDLERS,
    **UI_PANEL_TOOL_HANDLERS,
    **STATE_FLAG_TOOL_HANDLERS,
    **BREACH_CHECK_TOOL_HANDLERS,
    **THINK_LANGUAGE_TOOL_HANDLERS,
    **COMPOSER_SUGGEST_TOOL_HANDLERS,
    **GATE_OVERRIDE_TOOL_HANDLERS,
    **APP_CONTROL_TOOL_HANDLERS,
    **DESK_VIEW_TOOL_HANDLERS,
    **DESK_BROWSER_TOOL_HANDLERS,
    **DESKTOP_TOOL_HANDLERS,
    # Commit uden shell — beskeden er et JSON-argument (30/10-2026).
    **COMMIT_ATTRIBUTED_TOOL_HANDLERS,
    "todo_list": _exec_todo_list,
    "todo_set": _exec_todo_set,
    "todo_add": _exec_todo_add,
    "todo_update_status": _exec_todo_update_status,
    "todo_remove": _exec_todo_remove,
    "monitor_open": _exec_monitor_open,
    "monitor_close": _exec_monitor_close,
    "monitor_list": _exec_monitor_list,
    "verify_file_contains": _exec_verify_file_contains,
    "verify_service_active": _exec_verify_service_active,
    "verify_endpoint_responds": _exec_verify_endpoint_responds,
    "check_surprises": _exec_check_surprises,
    "check_good_enough": _exec_check_good_enough,
    "delegation_advisor": _exec_delegation_advisor,
    "propose_plan": _exec_propose_plan,
    "approve_plan": _exec_approve_plan,
    "dismiss_plan": _exec_dismiss_plan,
    "list_plans": _exec_list_plans,
    "classify_clarification": _exec_classify_clarification,
    "reasoning_classify": _exec_reasoning_classify,
    "verification_status": _exec_verification_status,
    "recommend_escalation": _exec_recommend_escalation,
    "flag_side_task": _exec_flag_side_task,
    "list_side_tasks": _exec_list_side_tasks,
    "dismiss_side_task": _exec_dismiss_side_task,
    "snooze_side_task": _exec_snooze_side_task,
    "update_side_task": _exec_update_side_task,
    "wake_side_task": _exec_wake_side_task,
    "activate_side_task": _exec_activate_side_task,
    "smart_outline": _exec_smart_outline,
    # Calendar tools
    "list_events": _exec_list_events,
    "create_event": _exec_create_event,
    "delete_event": _exec_delete_event,
    # Memory tools
    "memory_check_duplicate": _exec_memory_check_duplicate,
    "memory_upsert_section": _exec_memory_upsert_section,
    "memory_list_headings": _exec_memory_list_headings,
    "memory_consolidate": _exec_memory_consolidate,
    # Semantic code search
    "semantic_search_code": _exec_semantic_search_code,
    # Notify-out pipeline
    "notify_out": _exec_notify_out,
    "send_push_notification": _exec_send_push_notification,
    "notify_channel_add": _exec_notify_channel_add,
    "notify_channel_list": _exec_notify_channel_list,
    "notify_channel_delete": _exec_notify_channel_delete,
    # Daemon health alerts
    "daemon_health_alert": _exec_daemon_health_alert,
    "daemon_alert_status": _exec_daemon_alert_status,
    "restart_overdue_daemons": _exec_restart_overdue_daemons,
    # Smart compaction
    "smart_compact": _exec_smart_compact,
    "context_size_check": _exec_context_size_check,
    "context_pressure": _exec_context_pressure,
    "manage_context_window": _exec_manage_context_window,
    "goal_create": _exec_goal_create,
    "goal_list": _exec_goal_list,
    "goal_decompose": _exec_goal_decompose,
    "goal_update_status": _exec_goal_update_status,
    "unified_recall": _exec_unified_recall,
    "list_agent_roles": _exec_list_roles,
    "register_custom_role": _exec_register_custom_role,
    "agent_relay_message": _exec_relay_message,
    "agent_relay_to_role": _exec_relay_to_role,
    "capture_emotion_tag": _exec_capture_emotion_tag,
    "personality_drift_check": _exec_personality_drift_check,
    "personality_drift_snapshot": _exec_personality_drift_snapshot,
    "mine_tool_patterns": _exec_mine_tool_patterns,
    "phased_heartbeat_tick": _exec_phased_tick,
    "heartbeat_sense": _exec_sense_only,
    "auto_compact_check": _exec_should_auto_compact,
    "auto_compact_run": _exec_auto_compact_if_needed,
    "build_subagent_context": _exec_build_subagent_context,
    "list_context_versions": _exec_list_context_versions,
    "recall_context_version": _exec_recall_context_version,
    "recall_before_act": _exec_recall_before_act,
    "memory_hot_tier": _exec_hot_tier,
    "memory_warm_tier": _exec_warm_tier,
    "memory_cold_tier": _exec_cold_tier,
    "test_retry_policy": _exec_test_retry,
    "provider_health_check": _exec_run_health_check,
    "provider_health_status": _exec_get_health_snapshot,
    "tick_quality_summary": _exec_tick_quality_summary,
    "detect_stale_goals": _exec_detect_stale_goals,
    "decision_adherence_summary": _exec_decision_adherence,
    "generate_improvement_proposals": _exec_generate_improvement_proposals,
    "log_variant_outcome": _exec_log_variant_outcome,
    "variant_performance": _exec_variant_performance,
    "start_prompt_experiment": _exec_start_experiment,
    "conclude_prompt_experiment": _exec_conclude_experiment,
    "list_prompt_experiments": _exec_list_experiments,
    "list_identity_mutations": _exec_list_identity_mutations,
    "rollback_identity_mutation": _exec_rollback_identity_mutation,
    "identity_mutation_status": _exec_identity_mutation_status,
    "get_agent_skills": _exec_get_agent_skills,
    "append_skill_observation": _exec_append_skill,
    "rollback_skill_mutation": _exec_rollback_skill_mutation,
    "list_skill_mutations": _exec_list_skill_mutations,
    "list_skill_roles": _exec_list_known_roles,
    "compress_agent_run": _exec_compress_agent_run,
    "list_agent_observations": _exec_list_agent_observations,
    "get_agent_observation": _exec_get_agent_observation,
    "cross_agent_recall": _exec_cross_agent_recall,
    "schedule_self_wakeup": _exec_schedule_self_wakeup,
    "list_self_wakeups": _exec_list_self_wakeups,
    # Selv-startede sessioner (4/10-2026). Motoren er visible_runs'
    # start_autonomous_run; dette er knappen. Sessionen stempler Bjørns id
    # og lander i hans liste i desk — se core/services/session_spawn.py.
    "start_session": _exec_start_session,
    # Min egen overdragelse til naeste session (4/10-2026). Capsulens oevrige
    # felter skrives af systemet; dette skriver jeg selv — og det arves
    # fremad, saa det ikke vaskes vaek af naeste maskin-genererede tur.
    "write_handover": _exec_write_handover,
    # Indbakken (Opgave 5). Navnet bor FEM steder — skema, eksekutor,
    # dispatch, desk og mobil — og 2/10 ramte jeg tre af de fem i
    # foerste forsoeg. De tre nye staar samlet, saa de kan taelles.
    "inbox": _exec_inbox,
    "inbox_done": _exec_inbox_done,
    "inbox_drop": _exec_inbox_drop,
    # Nexus-posten (6/12-2026): nye, rum, laes og svar i ét kald.
    "nexus_post": _exec_nexus_post,
    "cancel_self_wakeup": _exec_cancel_self_wakeup,
    "mark_wakeup_consumed": _exec_mark_wakeup_consumed,
    "add_wakeup_extra": _exec_add_wakeup_extra,
    "dispatch_due_wakeups": _exec_dispatch_due_wakeups,
    "scan_crisis_markers": _exec_scan_crisis_markers,
    "list_crisis_markers": _exec_list_crisis_markers,
    "propose_identity_drift_update": _exec_propose_identity_drift,
    "synthesize_arc": _exec_synthesize_arc,
    "list_arcs": _exec_list_arcs,
    # Recurring scheduler
    "schedule_recurring": _exec_schedule_recurring,
    "list_recurring": _exec_list_recurring,
    "cancel_recurring": _exec_cancel_recurring,
    "set_recurring_channel": _exec_set_recurring_channel,
    "set_recurring_weekdays": _exec_set_recurring_weekdays,
    "set_recurring_weekday_times": _exec_set_recurring_weekday_times,
    "get_notification_preferences": exec_get_notification_preferences,
    "set_notification_preferences": exec_set_notification_preferences,
    # Kurateret memory-topics (spec 2026-07-10 Spec B)
    "read_memory_topic": _exec_read_memory_topic,
    "write_memory_topic": _exec_write_memory_topic,
    # Webhook tools
    "webhook_register": _exec_webhook_register,
    "webhook_send": _exec_webhook_send,
    "webhook_list": _exec_webhook_list,
    "webhook_test": _exec_webhook_test,
    "webhook_delete": _exec_webhook_delete,
    # Health monitor
    "health_check": _exec_health_check,
    "health_register": _exec_health_register,
    "health_status": _exec_health_status,
    "health_history": _exec_health_history,
    # Sansernes Arkiv
    "record_sensory_memory": _exec_record_sensory_memory,
    "recall_sensory_memories": _exec_recall_sensory_memories,
    "recall_memories": _exec_recall_memories,
    # Long-horizon goals
    **GOAL_TOOL_HANDLERS,
    # Behavioral decisions
    **DECISION_TOOL_HANDLERS,
    **MANDATE_TOOL_HANDLERS,
    # Pensionering af personligheds-poster (deterministisk, ordret match + bevis)
    **PERSONALITY_RETIRE_TOOL_HANDLERS,
    # CI-abonnement: bliv vækket når en bestemt kørsel er afgjort
    **CI_SUBSCRIBE_TOOL_HANDLERS,
    # Projekt- og tråd-livscyklus (dormant-triage 7/11-2026)
    **PROJECT_PROGRESS_TOOL_HANDLERS,
    **THREAD_LIFECYCLE_TOOL_HANDLERS,
    # Self-extending composite tools
    **COMPOSITE_TOOL_HANDLERS,
    # Stripe financial tools (wallet, balance, cards)
    **STRIPE_TOOL_HANDLERS,
    # Skill engine tools (SKILL.md skill system)
    **SKILL_ENGINE_TOOL_HANDLERS,
    **WORLD_MODEL_TOOL_HANDLERS,
    **COUNTERFACTUAL_TOOL_HANDLERS,
    **PLAN_REVISE_TOOL_HANDLERS,
    **CURIOSITY_TOOL_HANDLERS,
    **PROPOSE_SKILL_CHAIN_TOOL_HANDLERS,
    **REVISE_SKILL_CHAIN_TOOL_HANDLERS,
    **META_LEARNING_TOOL_HANDLERS,
    **NUDGE_TOOL_HANDLERS,
    **SKILL_GATE_TOOL_HANDLERS,
    # Skill chain (Lag #4) — sequential skill composition
    **SKILL_CHAIN_TOOL_HANDLERS,
    # Reasoning store (Jarvis overnight 2026-05-11) — recall_reasoning
    **REASONING_STORE_TOOL_HANDLERS,
    # Forgetting (Lag 11) — release_memory ritual
    **FORGETTING_TOOL_HANDLERS,
    **NUDGE_BROEND_TOOL_HANDLERS,
    **CODING_LANE_TOOL_HANDLERS,
    # Visual memory (Lag 6)
    "read_visual_memory": _exec_read_visual_memory,
    "remember_this": _exec_remember_this,
    "search_jarvis_brain": _exec_search_jarvis_brain,
    "read_brain_entry": _exec_read_brain_entry,
    "archive_brain_entry": _exec_archive_brain_entry,
    "adopt_brain_proposal": _exec_adopt_brain_proposal,
    "discard_brain_proposal": _exec_discard_brain_proposal,
    # Code introspection
    "deep_analyze": _exec_deep_analyze,
    # Embodied sensing — Jarvis chooses to look
    "look_around": _exec_look_around,
    # Personal project — hans sag
    "my_project_status": _exec_my_project_status,
    "my_project_journal_write": _exec_my_project_journal_write,
    "my_project_accept_proposal": _exec_my_project_accept_proposal,
    "my_project_declare": _exec_my_project_declare,
    # Identitets-skitsen: definitionerne blev annonceret og `_exec_`-funktionerne
    # importeret (se toppen af filen) — men de naaede aldrig dispatch-dict'en, saa
    # et kald gav `Unknown tool`. Fundet af `tool_definition_v2.inconsistencies()`
    # (Fase 3, K1), ikke af en test.
    "read_identity_sketch": _exec_read_identity_sketch,
    "update_identity_sketch": _exec_update_identity_sketch,
    # Tool router escape-hatch (added 2026-05-06)
    "load_more_tools": _tool_load_more_tools,
}


# ── Samtykke til at røre hans mus og tastatur (21/9-2026) ───────────────────
#
# Porten ligger HER og ikke i de ni exec-funktioner. Ét sted kan ikke glemmes:
# en ny handlende operator-tool bliver dækket i samme øjeblik den skrives ind i
# `computer_use_samtykke.HANDLENDE`. Ni spredte tjek ville før eller siden få
# den tiende til at smutte forbi.
#
# Bjørns valg 21/9-2026: ét kort første gang i en samtale, derefter frit i den
# samtale. At LÆSE — skærmbillede, musens position, vindueslisten — er frit;
# uden dem kan modellen ikke se hvor den skal pege, og de ændrer ingenting.
def _med_samtykke(navn: str, fn):
    def _indpakket(args: dict[str, Any]) -> dict[str, Any]:
        try:
            from core.services import computer_use_samtykke as cs
            sid = str(args.get("_runtime_session_id") or "")
            # `_runtime_trust_all` er den samme vej godkendelsen kommer tilbage
            # ad som for phone_adb: kortet besvares, kaldet køres igen med
            # flaget sat. Da noterer vi samtykket for resten af samtalen.
            if bool(args.get("_runtime_trust_all")):
                cs.giv_samtykke(sid)
            elif not cs.har_samtykke(sid):
                return {
                    "status": "approval_needed",
                    "tool_name": navn,
                    "message": (
                        "Jarvis vil styre din mus og dit tastatur. "
                        "Siger du ja, gælder det resten af denne samtale — "
                        "du kan altid afbryde i desk."
                    ),
                    "command": f"{navn} {args.get('x', '')} {args.get('y', '')}".strip(),
                }
        except Exception:
            logger.warning("computer-use-samtykke kunne ikke afgøres for %s — "
                           "kaldet slippes IKKE igennem", navn, exc_info=True)
            return {"status": "error", "error": "samtykke kunne ikke afgøres"}
        return fn(args)
    return _indpakket


try:
    from core.services.computer_use_samtykke import HANDLENDE as _HANDLENDE
    for _navn in _HANDLENDE:
        if _navn in _TOOL_HANDLERS:
            _TOOL_HANDLERS[_navn] = _med_samtykke(_navn, _TOOL_HANDLERS[_navn])
except Exception:
    # Kan porten ikke sættes op, må værktøjerne ikke bare stå åbne.
    logger.error("computer-use-porten kunne ikke sættes op — fjerner de "
                 "handlende operator-tools", exc_info=True)
    for _navn in ("operator_mouse_click", "operator_mouse_move", "operator_mouse_drag",
                  "operator_mouse_scroll", "operator_keyboard_type",
                  "operator_keyboard_press"):
        _TOOL_HANDLERS.pop(_navn, None)



# ── Custom-tool-fabrik (spor 5): registrér persisterede værktøjer ved opstart.
# Exec'er ingen krop — kun metadata + handlere. Fejl må ikke vælte opstarten.
try:
    from core.tools.custom_tool_factory import install as _install_custom_tools
    _install_custom_tools(_TOOL_HANDLERS, TOOL_DEFINITIONS)
except Exception:
    logger.warning("custom_tool_factory kunne ikke indlæses", exc_info=True)


# Owner-only tools (RBAC deny-list).
# Tools that mutate Jarvis own code, identity, schedule, or dispatch
# child agents. Members and guests do NOT see these in their tool list
# at all -- the LLM only knows about tools its caller is allowed to use.
# operator_* tools stay available to all (they execute on the caller's
# own desktop, scoped via the bridge).

# ── Commit-enforcement (Phase A+B): _repo_state attachment ────────────
#
# Hver succesful mutation (bash/write_file/edit_file/operator_edit_file/
# operator_write_file/operator_bash) får en {_repo_state: {...}}-blok i
# tool-resultatet. Blokken viser branch + dirty + edits_since_commit og
# eskalerer warning/urgency-feltet ved tærskler 5 og 10. shared_cache-
# backed tæller pr session, nulstilles når en "git commit" lykkes.
#
# Erstatter propose_git_commit. Filosofi: "enforce, don't remind" -
# Jarvis SER repo-state ved hver mutation, så han ikke kan glemme der
# er ulandede ændringer. Ved 10+ uden commit råber blokken så hojt at
# det er ubehageligt at ignorere.

# ── Commit-enforcement udskilt til simple_tools_enforcement.py (Boy Scout, 2026-07) ──
# _repo_state_* + _attach_repo_state + _enforce_wrapper + _commit_enforcement_session_id.
# Re-importeret her så get_tool_definitions' handler-wrapping (nedenfor) er uændret.
from core.tools.simple_tools_enforcement import (  # noqa: E402,F401
    _REPO_STATE_KEY_PREFIX,
    _REPO_STATE_TTL_SECONDS,
    _repo_state_session_key,
    _repo_state_get_counter,
    _repo_state_bump_counter,
    _repo_state_reset_counter,
    _detect_git_commit_in_bash,
    _attach_repo_state,
    _enforce_wrapper,
    _commit_enforcement_session_id,
)
# OWNER_ONLY_TOOLS + scoping-policy er udskilt til core.tools.tool_scoping
# (Boy Scout 2026-06-12). Re-eksporteres her for bagudkompatibilitet.
from core.tools.tool_scoping import OWNER_ONLY_TOOLS  # noqa: E402,F401


def get_tool_definitions(
    role: str | None = None, scope: str | None = None,
) -> list[dict[str, Any]]:
    """Return Ollama-compatible tool definitions, filtered by role + scope.

    role: owner|member|guest|"" — owner/unbound get everything (non-chat);
    members/guests get OWNER_ONLY_TOOLS stripped. If not passed, reads
    current_role() from the workspace_context ContextVar.

    scope: "chat" → samtale-allowlist (web/data/vision + hukommelse + selv-
    indsigt; owner får ekstra fil-læsning). If not passed, reads
    current_tool_scope() from the tool_scoping ContextVar (sat ved request-
    entry, fx af /chat/stream/v2 for jarvis-desk). Filtreringspolitikken bor
    i core.tools.tool_scoping.
    """
    from core.tools.tool_scoping import (
        filter_tool_definitions, current_tool_scope,
    )

    effective_role = role
    if effective_role is None:
        try:
            # effective_role() eleverer til 'owner' hvis sessionen har en aktiv
            # TOTP-override (§6.0) + fornyer 5-min-vinduet (aktivitet, §9).
            from core.identity.workspace_context import effective_role as _eff_role
            effective_role = _eff_role()
        except Exception:
            # Fail-OPEN: "" giver owner-adgang i filteret. Et kast her udvider
            # altsaa værktøjslisten i stedet for at indsnævre den.
            logger.warning(
                "simple_tools: rolle-opslag kastede i get_tool_definitions — behandler som owner (fail-open)",
                exc_info=True,
            )
            effective_role = ""

    effective_scope = scope if scope is not None else current_tool_scope()

    ud = filter_tool_definitions(
        TOOL_DEFINITIONS,
        role=(effective_role or ""),
        scope=(effective_scope or ""),
    )

    # K4: et NYT godkendelses-vaerktoej maa ikke rulles ud foer den
    # invokations-bundne bro er aktiv. De nitten der allerede lever paa den
    # gamle inline-sti staar navngivet i gaten og roeres ikke — at tage `bash`
    # og `write_file` fra ham ville vaere langt vaerre end den gaeld de udgoer.
    # Fail-open: kan gaten ikke afgoere noget, annonceres vaerktoejet.
    try:
        from core.tools.approval_rollout_gate import may_advertise
        beholdt = []
        for d in ud:
            navn = str(d.get("function", {}).get("name") or "")
            ok, grund = may_advertise(navn)
            if ok:
                beholdt.append(d)
            else:
                logger.warning("K4: %s annonceres ikke — %s", navn, grund)
        return beholdt
    except Exception:
        logger.warning("K4: udrulnings-gaten kunne ikke koere — alt annonceres",
                       exc_info=True)
        return ud


# Resultatformatering: udskilt til core/tools/tool_result_format.py (Boy Scout,
# 2026-10-07). Re-eksporteret saa kaldesteder og tests ikke braekker.
from core.tools.tool_result_format import (  # noqa: E402,F401
    _json_safe_default,
    _signal_linjer,
    _verify_hint_for,
    format_tool_result_for_model,
)




# Phase A+B+C: Commit-enforcement wrap-pass
# Loops the TOOLS dict once at module-import-time and wraps each mutation
# tool's _exec entry with _enforce_wrapper(). Idempotent (key check). Non-
# mutation tools also get wrapped at bumped=False so they STILL surface
# current repo-state as context — Jarvis sees the dirty count even when
# he's only reading.
try:
    _WRAP_TARGETS = (
        "bash", "write_file", "edit_file",
        "operator_bash", "operator_write_file", "operator_edit_file",
        "operator_multi_edit",
        "read_file", "operator_read_file",
        "glob", "grep", "operator_glob", "operator_grep", "operator_list_dir",
    )
    for _tn in _WRAP_TARGETS:
        if _tn in _TOOL_HANDLERS and not getattr(_TOOL_HANDLERS[_tn], "_commit_enforced", False):
            _wrapped = _enforce_wrapper(_tn, _TOOL_HANDLERS[_tn])
            _wrapped._commit_enforced = True
            _TOOL_HANDLERS[_tn] = _wrapped
except Exception as _ce_exc:
    import logging as _ce_log
    _ce_log.getLogger(__name__).debug("commit-enforcement wrap-pass failed: %s", _ce_exc)
