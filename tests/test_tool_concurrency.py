# tests/test_tool_concurrency.py
from core.services.tool_concurrency import (
    is_parallelizable, concurrency_mode, parallel_groups,
    call_is_parallel_safe, _PARALLEL_SAFE, _MAX_CONCURRENCY,
)


def _call(name):
    return {"function": {"name": name, "arguments": {}}}


def test_allowlist_has_core_readers_not_writers():
    assert "read_file" in _PARALLEL_SAFE
    assert "search_memory" in _PARALLEL_SAFE
    assert "write_file" not in _PARALLEL_SAFE
    assert "operator_bash" not in _PARALLEL_SAFE
    assert "operator_write_file" not in _PARALLEL_SAFE


def test_viden_og_git_laesere_er_parallelle():
    """23/12-2026: udvidet med rene læsere — recall, git-læsning, lister, skærm."""
    for navn in ("recall", "repo_recall", "find_symbol", "find_usages",
                 "git_status", "git_log", "git_diff", "git_branch", "git_blame",
                 "inbox", "list_agents", "list_plans", "list_side_tasks",
                 "todo_list", "veo_video_status", "video_budget_status",
                 "operator_glob", "operator_grep", "operator_ocr_region",
                 "jarvis_browser_read", "jarvis_browser_screenshot"):
        assert navn in _PARALLEL_SAFE, navn


def test_chat_kernens_laesere_er_parallelle():
    """23/12-2026: chat-kernens rene læsere — beslutninger, hjerne, geo/vejr, GET."""
    for navn in ("decision_get", "decision_list", "memory_graph_query",
                 "search_jarvis_brain", "read_brain_entry",
                 "geocode", "reverse_geocode", "route_directions",
                 "nearby_search", "google_weather", "google_air_quality",
                 "geolocation_lookup", "web_scrape", "wolfram_query"):
        assert navn in _PARALLEL_SAFE, navn


def test_resten_af_de_rene_laesere_er_parallelle():
    """23/12-2026: klassificeret én for én — billede, resurfacing, shell-output, agent-vent."""
    for navn in ("analyze_image", "resurface_old_memory",
                 "operator_bash_output", "wait_agents"):
        assert navn in _PARALLEL_SAFE, navn


def test_chat_kernens_skrivere_forbliver_ude():
    """Samme grænse som code: skrivende og handlende chat-værktøjer er ude."""
    for navn in ("decision_create", "decision_update", "decision_revoke",
                 "remember_this", "memory_upsert_section", "inbox_ack",
                 "todo_add", "adjust_mood", "speak", "react_to_message",
                 "send_push_notification", "home_assistant", "central_query",
                 "publish_file", "pdf_create", "write_handover",
                 "set_chat_flow_preference", "veo_video_generate",
                 "veo_video_cancel", "open_ui_panel", "desk_show_pane"):
        assert navn not in _PARALLEL_SAFE, navn


def test_db_query_er_parallel_og_observerende_ikke():
    """db_query er ren læsning (kun SELECT/WITH). observe_media skriver en
    observations-post og run_code går gennem PTC-dispatch — de skal blive ude."""
    assert "db_query" in _PARALLEL_SAFE
    assert "observe_media" not in _PARALLEL_SAFE
    assert "run_code" not in _PARALLEL_SAFE


def test_skrivende_og_godkendelsesvaerktoejer_forbliver_ude():
    for navn in ("todo_add", "todo_update_status", "todo_remove", "todo_set",
                 "inbox_ack", "inbox_done", "inbox_drop", "nexus_post",
                 "mcp", "run_code", "load_more_tools", "desk_show_pane",
                 "jarvis_browser_click", "jarvis_browser_type",
                 "jarvis_browser_navigate", "Task", "integrate_agent_work",
                 "review_agent_work", "flag_side_task", "activate_side_task",
                 "dismiss_side_task", "commit_attributed", "remember_this"):
        assert navn not in _PARALLEL_SAFE, navn


def test_all_safe_two_plus_on_is_parallelizable():
    calls = [_call("read_file"), _call("search_memory")]
    assert is_parallelizable(calls, mode="on") is True


def test_one_unsafe_present_blocks_whole_round():
    calls = [_call("read_file"), _call("write_file")]
    assert is_parallelizable(calls, mode="on") is False


def test_single_call_not_parallelizable():
    assert is_parallelizable([_call("read_file")], mode="on") is False


def test_mode_off_never_parallelizes():
    calls = [_call("read_file"), _call("search_memory")]
    assert is_parallelizable(calls, mode="off") is False


def test_unknown_tool_not_parallelizable():
    calls = [_call("read_file"), _call("some_new_tool_xyz")]
    assert is_parallelizable(calls, mode="on") is False


def test_empty_or_malformed_calls_safe():
    assert is_parallelizable([], mode="on") is False
    assert is_parallelizable([{"function": {}}, {"function": {}}], mode="on") is False


def test_concurrency_mode_defaults_off(monkeypatch):
    monkeypatch.delenv("JARVIS_TOOL_CONCURRENCY_MODE", raising=False)
    monkeypatch.setattr("core.runtime.settings.load_settings",
                        lambda: type("S", (), {"extra": {}})())
    assert concurrency_mode() == "off"


def test_concurrency_mode_env_wins(monkeypatch):
    monkeypatch.setenv("JARVIS_TOOL_CONCURRENCY_MODE", "on")
    assert concurrency_mode() == "on"


def test_max_concurrency_is_positive():
    assert _MAX_CONCURRENCY >= 2


# ── Gruppe-modellen (DSH: pool pr. kald, barriere kun for det eksklusive) ──

def test_parallel_groups_consecutive_readers_form_one_pool():
    calls = [_call("read_file"), _call("search_memory"), _call("git_status")]
    assert parallel_groups(calls, mode="on") == [[0, 1, 2]]


def test_exclusive_call_is_barrier_for_itself_only():
    """Ét skrivende kald stopper ikke læserne efter det — de får deres egen pool."""
    calls = [
        _call("read_file"), _call("search_memory"),
        _call("write_file"),
        _call("read_file"), _call("git_log"),
    ]
    assert parallel_groups(calls, mode="on") == [[0, 1], [2], [3, 4]]


def test_parallel_groups_mode_off_is_sequential():
    calls = [_call("read_file"), _call("search_memory")]
    assert parallel_groups(calls, mode="off") == [[0], [1]]


def test_parallel_groups_empty():
    assert parallel_groups([], mode="on") == []


def test_call_is_parallel_safe_per_call():
    assert call_is_parallel_safe(_call("read_file"), mode="on") is True
    assert call_is_parallel_safe(_call("write_file"), mode="on") is False
    assert call_is_parallel_safe(_call("read_file"), mode="off") is False
