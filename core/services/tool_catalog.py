"""Compact tool catalog for system prompt.

Lists all registered tool names + a 1-line description so Jarvis always
knows what exists, even when the full tool definitions sent on a turn
are a subset (selected by tool_router). Cached in-memory; invalidated
when the tool registry hash changes.
"""
from __future__ import annotations

import hashlib
import json
from typing import Optional

from core.tools.simple_tools import get_tool_definitions

_HEADER = (
    "KERNE-VÆRKTØJER (grupperet — de mest brugte). Du ser de relevante som native "
    "function-defs hver tur; resten findes via load_more_tools(query=\"...\").\n"
    "SE FØRST EFTER I DINE EGNE function-defs: står værktøjet der, så kald det "
    "direkte. load_more_tools er KUN til dem der ikke er der.\n"
    "Og det er TO trin: load_more_tools(query=\"…\") giver dig skemaet — derefter "
    "kalder du værktøjet med call_loaded_tool(navn=\"…\", argumenter={…}). Et hentet "
    "værktøj kan IKKE kaldes direkte; det står ikke i din function-def-liste.\n"
)

# 30/9-2026: de to trin staar her fordi kataloget er det sted han slaar op FOER
# han henter. Hentningens eget resultat peger ogsaa paa `call_loaded_tool`, og
# dispatcherens beskrivelse siger det — men begge kommer FOERST naar han
# allerede har hentet. Kataloget laerte ham kun halvdelen af flowet.
#
# Ved legacy-placeringen koster en tekstændring ingen prefix-cache: kataloget
# bygges efter cache-grænsen. V3 kan lægge det i de separat varmede chat/code-
# prefixer; dér kræver en registry-/tekstændring én ny warm per scope. Det er
# acceptabelt, fordi ændringen er deploy-sjælden, og V3 har egen kill switch.

# 30/9-2026: linjen ovenfor er tilføjet efter en maaling. Over 30 dage blev der
# hentet 541 vaerktoejsnavne, og ~80 af dem (15 %) var vaerktoejer der ALLEREDE
# laa i turens native function-defs — `notify_user` 20 gange, `recall_memories`
# 19, `search_memory` 6. Kataloget naevnte dem, og modellen krydstjekkede ikke
# sit eget array.
#
# Det koster INGEN cache: merge-logikken i `visible_runs` springer et vaerktoej
# over der allerede er der (`_xn not in _existing_names`), saa praefikset roerer
# sig ikke. Det koster en RUNDE — latens og tokens for et kald der ikke behoevede
# at ske.
#
# HVORFOR IKKE EN HAARD FILTRERING. Vaerktoejet kan ikke vide hvad der ligger i
# turens array; `load_more_tools` faar hverken sessionen eller listen. Jeg
# proevede den naerliggende tilnaermelse — «det deterministiske kernesaet fra en
# tom brugerbesked» — og MAALTE at den er usikker: `heartbeat_status` falder ud
# af saettet ved to ud af seks realistiske beskeder. Havde vaerktoejet svaret
# «den har du allerede», kunne modellen ikke kalde den. En forkert filtrering
# koster mere end de 15 %.
#
# Den eksakte kilde findes kun i `visible_runs`, som bygger arrayet — og at
# traade listen derfra ned gennem `_execute_simple_tool_calls` til
# `_prepare_call` er en aendring paa den varmeste sti i systemet for et problem
# uden cache-omkostning. Prompten er det rette sted for en prompt-skabt vane.

# 2026-06-22: the full ~445-tool text catalog was 59% of the visible system
# prompt (~7.5k tokens) and fully redundant with the native tool definitions
# sent on every turn. Replaced with a curated core set + a load_more_tools
# pointer. Discoverability is preserved (native defs + query-based fetch);
# the token cost is not.
#
# 2026-06-23 (Bjørn): Jarvis kunne ikke huske NOGEN af sine værktøjer — den
# flade 16-liste manglede hans selv-styrings- og operator-evner. Udvidet til en
# grupperet, kategoriseret kerne så han kender sine vigtigste kapabiliteter
# (især self_restart/self_wakeup + operator-desktop). Navnene SKAL matche de
# faktisk registrerede tool-navne, ellers skjules de stille.
_CORE_TOOL_GROUPS: list[tuple[str, list[str]]] = [
    ("Filer & kode", [
        "read_file", "write_file", "edit_file", "search", "find_files",
        "bash", "run_pytest", "db_query", "git_status",
        # 27/10-2026: de fem andre git-vaerktoejer stod i «+ N flere» — altsaa
        # findbare kun ved at soege efter et navn man ikke vidste fandtes. Det
        # er praecis den fejl `git_status` selv led af: den stod HER, men i
        # ingen scope-liste. Begge dele skal vaere sande for at et vaerktoej
        # findes i praksis.
        "git_log", "git_diff", "git_branch", "git_blame",
        "publish_file",
    ]),
    # Visning er ikke pynt: naar tal eller struktur ER pointen, er en graf
    # eller et diagram svaret — og en mur af prosa skjuler det. Vaerktoejerne
    # fandtes fra foer, men stod i hverken en mode-liste eller her (maalt
    # 27/10-2026), samme fejlklasse som billedvaerktoejerne 13/9.
    ("Visning & diagrammer", [
        "vis_graf", "vis_widget", "render_mermaid",
    ]),
    ("Agenter", [
        "Task", "wait_agents", "list_agents", "send_message_to_agent",
        "followup_agent", "interrupt_agent", "close_agent",
        "review_agent_work", "integrate_agent_work",
    ]),
    # 6/9-2026: todo-vaerktoejerne fandtes med service, fem tools OG en
    # prompt-sektion der siger «max ÉN maa vaere ▶» — men de var usynlige i
    # ALLE scopes og fraviaerende her. Prompten mindede ham altsaa om en evne han
    # ikke kunne naa. Det er vaerre end at mangle den: den peger paa noget der
    # ikke er der.
    ("Arbejdshukommelse", [
        "todo_list", "todo_add", "todo_update_status", "todo_set", "todo_remove",
    ]),
    ("Web", ["web_search", "web_fetch"]),
    # At se selv: har den model der svarer oejne, faar den pixels direkte;
    # ellers laeser en vision-model billedet og svarer paa spoergsmaalet.
    #
    # Og at TEGNE. Vaerktoejerne fandtes fra 13/9-2026, men stod hverken i en
    # mode-liste eller her — saa de laa i «+ N flere vaerktoejer» og kunne kun
    # findes ved at soege efter et navn man ikke vidste fandtes. Et vaerktoej
    # der kraever at man kender det i forvejen, er ikke tilgaengeligt.
    ("Syn & billeder", ["read_attachment", "nano_banana_image",
                        "nano_banana_image_edit", "openrouter_image",
                        "openrouter_image_edit", "veo_video_generate",
                        "veo_video_status", "veo_video_cancel",
                        "video_budget_status"]),
    # Eksterne vaerktoejer via MCP — ét vaerktoej, mange servere bagved.
    ("MCP (eksterne værktøjer)", ["mcp"]),
    ("Hukommelse", [
        # `recall` stod IKKE her — samme fejlklasse som `explore` og `spawn_agent_task`:
        # evnen fandtes, var registreret og pinnet, men inventaret nævnte den ikke.
        "recall", "repo_recall", "search_memory", "recall_memories", "remember_this",
        "read_memory_topic", "write_memory_topic",
        # 24/11-2026: pensionering fandtes som service-funktion men havde ingen
        # indgang — en bevisført beslutning kunne ikke føres ud i livet.
        "retire_mistake", "retire_strength",
    ]),
    ("Selv-styring", [
        "restart_self", "read_self_state", "read_self_docs",
        "schedule_self_wakeup", "list_self_wakeups", "cancel_self_wakeup",
        "schedule_task", "schedule_recurring",
        # 24/11-2026: samme familie som `schedule_self_wakeup` — jeg booker en
        # vækning på en betingelse (CI-kørslen er afgjort) i stedet for at polle.
        "ci_vent_paa", "ci_venter",
    ]),
    ("Operator (din egen maskine/desktop)", [
        # Aabn kanalen, saa gaar `bash` derover af sig selv — i stedet for at
        # skulle huske operator_-navnene ved hvert eneste kald.
        "operator_channel",
        "operator_bash", "operator_read_file", "operator_write_file",
        # Bygget 5-6/9 og skjult af samme grund som explore: de stod ikke her.
        "operator_edit_file", "operator_multi_edit",
        # Fortryd en hel runde — automatisk foto foer hver redigering.
        "checkpoint",
        "operator_run_in_background", "operator_bash_output", "operator_kill_shell",
        "operator_list_dir", "operator_launch_app", "operator_screenshot",
        "operator_browser_open", "operator_keyboard_type", "operator_mouse_click",
        "operator_reminder", "operator_wakeup", "operator_speak", "operator_notify",
    ]),
    # Stemmen ud i rummet (19/12-2026). Stod i katalog og handlers, men i ingen
    # scope-liste — og blev derfor aldrig sendt. Katalogteksten bygges EFTER
    # cache-graensen, saa denne linje koster ikke praefiks-cachen noget.
    ("Tale & lyd", ["speak"]),
    ("Notifikation", ["notify_user", "notify_out"]),
]
# Flad liste (bevarer bagudkompatibilitet for evt. eksterne kald + dedup-tælling).
_CORE_TOOLS = [name for _grp, names in _CORE_TOOL_GROUPS for name in names]

_cached_text: Optional[str] = None
_cached_hash: Optional[str] = None


def _short_desc(tool_def: dict) -> str:
    # 2026-05-08: cap descriptions at 50 chars (was 120). When tool_router
    # prunes per-turn, the model sees ~70-100 schemas with full descriptions
    # already; the catalog only needs to be a "what else exists" hint so the
    # model can decide which load_more_tools(names=[...]) to call. Cutting
    # descriptions roughly halves the catalog (~25K → ~13K chars).
    fn = tool_def.get("function") or tool_def
    desc = str(fn.get("description") or "").strip()
    head = desc.split("\n", 1)[0]
    if "." in head[:50]:
        head = head.split(".", 1)[0] + "."
    return head[:50].strip() or "(no description)"


def _registry_hash() -> str:
    defs = get_tool_definitions() or []
    payload = json.dumps(
        sorted(
            (
                (d.get("function") or {}).get("name") or d.get("name") or "",
                _short_desc(d),
            )
            for d in defs
        ),
        ensure_ascii=False,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _render_catalog_text() -> str:
    """Return cached catalog text; rebuild only if tool registry changed."""
    global _cached_text, _cached_hash
    h = _registry_hash()
    if _cached_text is not None and _cached_hash == h:
        return _cached_text
    defs = get_tool_definitions() or []
    by_name = {
        ((d.get("function") or {}).get("name") or d.get("name") or ""): d
        for d in defs
    }
    lines = [_HEADER]
    shown = 0
    for group_name, names in _CORE_TOOL_GROUPS:
        group_lines: list[str] = []
        for name in names:
            d = by_name.get(name)
            if d:
                group_lines.append(f"- {name}: {_short_desc(d)}")
                shown += 1
        if group_lines:
            lines.append(f"\n{group_name}:")
            lines.extend(group_lines)
    remaining = max(0, len(defs) - shown)
    if remaining:
        # Ingen tal i teksten. `len(defs)` foelger live-tilstand (desk-bro,
        # telefon, adb, connectors) mens vaerktoejssaettet, der sendes, er
        # laast pr. session — og kataloget staar i systemprompten FOER
        # historikken. Et tal der skifter 58 -> 59 midt i samtalen gav miss paa
        # alt efter byte ~11k: 26 af 26 same-laengde-skift i telemetrien var
        # kun denne chunk (~18 % af tur-skiftene i code mode, 15-70k miss).
        lines.append(
            "\n+ flere værktøjer (operator-desktop, kalender, mail, "
            "discord, billede/video, hjerne, skills, git, home-assistant m.fl.). "
            "Brug load_more_tools(query=\"…\") for at finde dem du mangler ved navn."
        )
    text = "\n".join(lines)
    _cached_text = text
    _cached_hash = h
    return text


def build_catalog_text() -> str:
    """Return the cache-late catalog, or empty when V3 moved it cache-first."""
    from core.services.prompt_mode_layout import scope_stable_blocks_v3_enabled

    if scope_stable_blocks_v3_enabled():
        return ""
    return _render_catalog_text()


def stable_catalog_text() -> str:
    """Return the catalog only for a V3-warmed, scope-specific prefix."""
    from core.services.prompt_mode_layout import scope_stable_blocks_v3_enabled

    if not scope_stable_blocks_v3_enabled():
        return ""
    return _render_catalog_text()


def catalog_token_estimate() -> int:
    """Rough char/4 token estimate of the current catalog."""
    return max(1, len(_render_catalog_text()) // 4)


def invalidate_cache() -> None:
    """Force next call to rebuild. Useful in tests."""
    global _cached_text, _cached_hash
    _cached_text = None
    _cached_hash = None
