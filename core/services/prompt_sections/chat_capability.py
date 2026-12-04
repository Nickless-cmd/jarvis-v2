"""Chat Mode B+: kapabilitetssætningen GENERERES fra det faktiske Chat-katalog.

Før B+ var sætningen håndskrevet og modsagde kataloget (audit C1: «ingen shell»
mens kataloget bar 8 operator_*-shelltools). Nu afledes både det der påstås og
det der benægtes af ``allowed_tool_names(scope="chat")`` — så prompt og katalog
ikke kan skilles igen. Kun Chat bruger dette modul; Code-stien er urørt.
"""
from __future__ import annotations

import logging

logger = logging.getLogger(__name__)

# (dansk label, engelsk label, værktøjer hvor MINDST ét skal være i kataloget)
_FAMILIES: list[tuple[str, str, frozenset[str]]] = [
    ("read-only læsning af repo, system og Nexus", "read-only repo, system and Nexus research",
     frozenset({"read_file", "search", "find_files", "git_log", "git_diff", "repo_recall", "mcp"})),
    ("web og nyheder", "web and news", frozenset({"web_search", "web_fetch", "get_news"})),
    ("hukommelse", "memory", frozenset({"recall", "search_memory", "remember_this"})),
    ("vejr og regning", "weather, data and math",
     frozenset({"get_weather", "calculate", "wolfram_query", "get_exchange_rate"})),
    ("Home Assistant", "Home Assistant", frozenset({"home_assistant"})),
    ("mail og kalender", "mail and calendar",
     frozenset({"read_mail", "gmail_search", "calendar_list_events"})),
    ("medier og flader", "images, media and conversation surfaces",
     frozenset({"analyze_image", "vis_graf", "vaelg_flade", "render_mermaid"})),
]
_SHELL = frozenset({"bash", "bash_session_run", "operator_bash", "operator_channel"})
_MUTATION = frozenset({"write_file", "edit_file", "delete_file", "checkpoint", "commit_attributed"})
_DISPATCH = frozenset({
    "Task", "integrate_agent_work", "review_agent_work", "start_session",
    "activate_side_task", "send_message_to_agent",
})


def chat_catalog_names() -> frozenset[str]:
    """Det faktiske Chat-katalog for den aktuelle rolle (samme gate som schemas)."""
    from core.tools.simple_tools import TOOL_DEFINITIONS
    from core.tools.tool_scoping import allowed_tool_names

    try:
        from core.identity.workspace_context import effective_role

        role = str(effective_role() or "").strip().lower()
    except Exception:
        role = ""
    names = [str(((d or {}).get("function") or {}).get("name") or "") for d in TOOL_DEFINITIONS]
    return frozenset(allowed_tool_names(role=role, scope="chat", all_names=[n for n in names if n]))


def _has_operator_shell(catalog: frozenset[str]) -> bool:
    return any(n.startswith("operator_") for n in catalog)


def chat_capability_facts() -> dict[str, object]:
    try:
        catalog = chat_catalog_names()
    except Exception:
        logger.warning("chat capability: katalog kunne ikke afgøres", exc_info=True)
        return {"ok": False}
    have = [(da, en) for da, en, tools in _FAMILIES if catalog & tools]
    return {
        "ok": True,
        "families": have,
        "shell": bool(catalog & _SHELL) or _has_operator_shell(catalog),
        "mutation": bool(catalog & _MUTATION),
        "dispatch": bool(catalog & _DISPATCH),
    }


def chat_capability_sentence_da() -> str:
    """Én dansk linje til mode-orienteringen: hvad Chat kan, og hvad den ikke kan."""
    facts = chat_capability_facts()
    if not facts["ok"]:
        return "- Dine værktøjer er præcis dem der er eksponeret i denne request; antag ikke skjult shell- eller skriveadgang."
    can = ", ".join(da for da, _ in facts["families"]) or "samtale"  # type: ignore[union-attr]
    parts = [f"- Dine værktøjer her (fra det faktiske Chat-katalog): {can}."]
    absent = []
    if not facts["shell"]:
        absent.append("shell")
    if not facts["mutation"]:
        absent.append("filskrivning")
    if not facts["dispatch"]:
        absent.append("arbejdsdispatch (agenter, integration, side-opgaver)")
    if absent:
        ingen = " eller ".join(absent)
        parts.append(f"Ingen {ingen} — påstå ikke at du kan.")
    return " ".join(parts)


def chat_capability_lines_en() -> list[str]:
    """To engelske linjer til «Runtime capability truth» — samme kilde som ovenfor."""
    facts = chat_capability_facts()
    if not facts["ok"]:
        return ["- Rely only on the tools actually exposed in this request; do not assume hidden shell or write access."]
    can = ", ".join(en for _, en in facts["families"]) or "conversation"  # type: ignore[union-attr]
    lines = [f"- CHAT MODE tools (derived from the actual Chat catalog): {can}."]
    absent = []
    if not facts["shell"]:
        absent.append("generic shell")
    if not facts["mutation"]:
        absent.append("file write/edit")
    if not facts["dispatch"]:
        absent.append("work dispatch (agents, integration, side-task execution)")
    if absent:
        lines.append(f"- Chat has no {', '.join(absent)}. Research and read directly; if execution or mutation is required, say briefly that it belongs in code mode.")
    else:
        lines.append("- Research and read directly with the tools exposed in this request.")
    return lines


__all__ = [
    "chat_capability_facts", "chat_capability_lines_en",
    "chat_capability_sentence_da", "chat_catalog_names",
]
