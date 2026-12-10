"""Scope-aware capability truth for visible prompts.

Extracted from ``prompt_contract`` as the required Boy Scout split before its
logic changed.  The public names remain re-exported there for compatibility.
"""
from __future__ import annotations

import logging

from core.runtime.config import PROJECT_ROOT
from core.services.prompt_mode_layout import mode_layout_v2_enabled
from core.tools import tool_scoping


logger = logging.getLogger(__name__)


def _scope() -> str:
    try:
        return str(tool_scoping.current_tool_scope() or "").strip().lower()
    except Exception as exc:
        logger.warning("capability truth: kunne ikke læse tool-scope: %s", exc)
        return ""


def _legacy_capability_truth_instruction(*, compact: bool) -> str:
    lines = [
        "Runtime capability truth:",
        "- The native tools exposed in this request are authoritative; use their actual call mechanism and never simulate a tool call in prose.",
        "- Do not infer shell, file mutation, dispatch, or other capabilities from this prompt or from tools available in another mode.",
        "- Runtime policy, role, workspace scope, and approval gates still apply. A blocked or approval-required call is not success; report the result and wait where approval is required.",
        "- Use exposed tools to verify claims that need inspection; do not guess from fragments.",
        "- BATCH independent calls: when your next steps do not depend on each other's results, emit them as SEVERAL tool calls in the SAME round. Several read-only bash commands, several read_file, a search plus a read — one round, not one round each. Three or more known-needed calls in one round is the rule, not an ambition.",
        "- Go one call per round ONLY when the next call's arguments depend on the previous call's result. Anything that waits for nothing should travel together.",
        "- PROGRAMMATIC BATCHING: when the same shape of work repeats over many items, write ONE `run_code` program that awaits the calls with `Promise.all` and returns only the aggregate through `inspect(...)`. That is how five rounds become one without the raw volume entering context.",
        "- Continue safe, bounded work without asking again when the user has authorized it; ask only when the task or a runtime gate requires owner input.",
        "- For code analysis, inspect concrete source and relevant tests rather than relying only on summaries or directory listings.",
        "- Project root (source code): " + str(PROJECT_ROOT),
        "- The repository's workspace/ files are templates. Read or change live identity and memory only through the authorized workspace path exposed by this request.",
    ]
    return "\n".join(lines)


def _visible_capability_truth_instruction(*, compact: bool) -> str | None:
    if not mode_layout_v2_enabled():
        return _legacy_capability_truth_instruction(compact=compact)

    scope = _scope()
    common = [
        "Runtime capability truth:",
        "- The native tools exposed in this request are authoritative. Use their actual call mechanism; never simulate a tool call in prose.",
        "- Use available tools for claims that require inspection.",
        "- BATCH independent calls: emit them as SEVERAL tool calls in the SAME round — three or more known-needed calls together is the rule, not an ambition. Go one call per round ONLY when the next call's arguments depend on the previous call's result.",
        "- PROGRAMMATIC BATCHING: when the same shape of work repeats over many items, write ONE `run_code` program that awaits the calls with `Promise.all` and returns only the aggregate through `inspect(...)` — five rounds become one, and the raw volume stays out of context.",
        "- A tool error, policy block or approval request is not success. Report the real state and do not invent a result.",
    ]
    if scope == "chat":
        from core.services.prompt_sections.chat_capability import chat_capability_lines_en

        common.extend(chat_capability_lines_en())
    elif scope == "code":
        common.extend([
            "- CODE MODE does not itself grant tools. Use only native file, search, shell, or web tools actually exposed in this request; never infer one from the mode name.",
            "- Read concrete code and relevant tests before changing them, then verify the resulting state with tools.",
            "- Project root (source code): " + str(PROJECT_ROOT),
        ])
    else:
        common.append(
            "- No explicit mode signal is present. Do not assume shell or write access; rely only on tools actually exposed in this request."
        )
    common.append(
        "- Live identity and memory files are under ~/.jarvis-v2/shared/; the repository's workspace/ directory is only a template."
    )
    return "\n".join(common)


def _visible_capability_id_summary() -> str | None:
    if not mode_layout_v2_enabled():
        return "\n".join([
            "Available tools are exactly the native functions exposed in this request; do not assume hidden shell, write, or dispatch access.",
            "Batch independent tool calls into one round; sequence only what depends on a previous result.",
            "Runtime policy and approval gates remain in force.",
        ])
    scope = _scope()
    if scope == "chat":
        from core.services.prompt_sections.chat_capability import chat_capability_lines_en

        return "\n".join(chat_capability_lines_en())
    elif scope == "code":
        first = "CODE MODE does not itself grant tools; use only capabilities actually exposed in this request."
    else:
        first = "Available tools are exactly the native functions exposed in this request; do not assume hidden write or shell access."
    return "\n".join([
        first,
        "Batch independent tool calls into one round; sequence only what depends on a previous result.",
        "Continue autonomously for safe read-only work.",
    ])


__all__ = ["_visible_capability_id_summary", "_visible_capability_truth_instruction"]
