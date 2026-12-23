"""Tool-concurrency policy (harness Part C).

Decides which of a round's tool calls may execute concurrently. POOL PER CALL
(23/12-2026, modelled on deepseek-harness `packages/core/tools/src/batch.ts`):
consecutive concurrency-safe calls form ONE bounded pool, and an exclusive call
is a barrier for ITSELF only — it runs alone, and the calls after it may again
run in parallel. Before this, the rule was ALL-OR-NOTHING: one unlisted call
made the whole round sequential, which made 85 % of multi-call rounds serial.

Anything unlisted/new/mutating is exclusive (fail-safe). Default mode is off
(byte-identical to today).

This module only CLASSIFIES — it never executes. The executor
(simple_tool_executor.py) enforces the safe-invocation mechanics.
"""
from __future__ import annotations

import os

_MAX_CONCURRENCY = 10  # samtidige læsere pr. pool (DSH's default: 10)

# Curated read-only allowlist. Every entry is side-effect-free (reads/searches/
# list/status/network-GET). Writes, operator_bash*, click/type/key, mutations,
# rollbacks, and approval-gated tools are DELIBERATELY excluded.
_PARALLEL_SAFE: frozenset[str] = frozenset({
    "read_file", "read_tool_result", "read_attachment", "read_self_docs",
    "read_model_config", "read_mood", "read_self_state", "read_chronicles",
    "read_dreams", "list_dir", "find_files", "search", "search_memory",
    "search_chat_history", "search_sessions", "list_initiatives",
    "list_proposals", "list_scheduled_tasks", "heartbeat_status",
    "operator_read_file", "operator_list_dir", "operator_list_windows",
    "operator_list_processes", "operator_process_status", "operator_process_list",
    "operator_scheduled_list", "operator_browser_get_text",
    "operator_browser_get_links", "operator_browser_status",
    "operator_clipboard_read", "operator_find_image", "web_fetch", "web_search",
    "operator_webfetch", "get_weather", "get_exchange_rate", "get_news",
    "madopskrift",
    "github_list_issues", "github_list_prs", "gmail_search", "gmail_list",
    "calendar_list_events", "drive_search", "docs_read", "sheets_read",
    "slides_read", "pdf_read", "note_list", "note_search", "hf_search_models",
    "hf_model_info",
    # Viden- og kode-opslag (rene læsere).
    "recall", "repo_recall", "find_symbol", "find_usages", "calculate",
    # Database-læsning: afviser alle skrivende nøgleord, kun SELECT/WITH slipper
    # igennem (db_query_tool._exec_db_query), og row_factory gendannes.
    "db_query",
    # Git-læsning.
    "git_status", "git_log", "git_diff", "git_branch", "git_blame",
    # Lister og indbakke (læser, kvitterer intet).
    "inbox", "list_agents", "list_plans", "list_side_tasks", "todo_list",
    "bash_session_list", "operator_bash_session_list", "desk_get_layout",
    "phone_adb_status", "veo_video_status", "video_budget_status",
    # Skærm- og fil-læsning (operator).
    "operator_glob", "operator_grep", "operator_screen_size",
    "operator_mouse_position", "operator_ocr_region",
    "jarvis_browser_read", "jarvis_browser_screenshot", "jarvis_browser_tabs",
    # Chat-kernens rene læsere (23/12-2026): beslutnings- og hjerneopslag,
    # geo/vejr-opslag og netværks-GET. Verificeret i koden: ingen skrivninger.
    # web_scrape kalder _observe_research_result — samme mønster som web_search
    # og web_fetch, der allerede er på listen.
    "decision_get", "decision_list", "memory_graph_query",
    "search_jarvis_brain", "read_brain_entry",
    "geocode", "reverse_geocode", "route_directions", "nearby_search",
    "google_weather", "google_air_quality", "geolocation_lookup",
    "web_scrape", "wolfram_query",
    # Resten af de rene læsere (23/12-2026, klassificeret én for én):
    # analyze_image læser et billede og returnerer tekst (ingen skrivning);
    # resurface_old_memory vælger en overskrift og returnerer den (læser);
    # operator_bash_output læser NY output fra en shell (read_async);
    # wait_agents venter på agenter og læser deres resultat.
    "analyze_image", "resurface_old_memory", "operator_bash_output",
    "wait_agents",
})

_MODE_ENV = "JARVIS_TOOL_CONCURRENCY_MODE"
_VALID_MODES = ("off", "on")


def concurrency_mode() -> str:
    """Current mode: 'off' | 'on'. Default 'off'. Env wins over config. Self-safe."""
    env = os.environ.get(_MODE_ENV)
    if env is not None:
        v = env.strip().lower()
        if v in _VALID_MODES:
            return v
    try:
        from core.runtime.settings import load_settings
        v = str(load_settings().extra.get("tool_concurrency_mode", "off")).strip().lower()
        return v if v in _VALID_MODES else "off"
    except Exception:
        return "off"


def _call_name(tc: dict) -> str:
    fn = tc.get("function") or {}
    return str(fn.get("name") or "")


def is_parallelizable(tool_calls: list[dict], *, mode: str) -> bool:
    """True iff mode=='on' AND >=2 calls AND every call name is in the allowlist.
    All-or-nothing: any unlisted/unnamed call → False. Never raises.

    Kept for callers that want the strict "can this WHOLE round run in one
    pool" answer. The executor now uses ``parallel_groups`` instead.
    """
    try:
        if mode != "on":
            return False
        if not tool_calls or len(tool_calls) < 2:
            return False
        for tc in tool_calls:
            name = _call_name(tc)
            if not name or name not in _PARALLEL_SAFE:
                return False
        return True
    except Exception:
        return False


def call_is_parallel_safe(tc: dict, *, mode: str) -> bool:
    """True iff mode=='on' AND this ONE call is a known read-only tool.

    Per-call classification: a mutating call does not make its neighbours
    exclusive. Never raises."""
    if mode != "on":
        return False
    try:
        name = _call_name(tc)
    except Exception:  # formloes call kan ikke klassificeres — den er eksklusiv
        return False
    return bool(name) and name in _PARALLEL_SAFE


def parallel_groups(tool_calls: list[dict], *, mode: str) -> list[list[int]]:
    """Segment a round into execution groups, DSH-style.

    Consecutive concurrency-safe calls form ONE parallel group (a bounded
    pool). An exclusive call is a barrier for itself only: it becomes its own
    single-element group, and the calls after it may again form a pool.

    Returns index groups in emission order. With mode != 'on' every call is
    its own group (pure sequential). Never raises."""
    if not tool_calls:
        return []
    if mode != "on":
        return [[i] for i in range(len(tool_calls))]
    try:
        safe = [call_is_parallel_safe(tc, mode=mode) for tc in tool_calls]
    except Exception:  # kan klassificeringen ikke gennemfoeres, er runden sekventiel
        return [[i] for i in range(len(tool_calls))]
    groups: list[list[int]] = []
    current: list[int] = []
    for i, is_safe in enumerate(safe):
        if is_safe:
            current.append(i)
        else:
            if current:
                groups.append(current)
                current = []
            groups.append([i])
    if current:
        groups.append(current)
    return groups
