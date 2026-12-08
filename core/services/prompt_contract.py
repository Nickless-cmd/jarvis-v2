from __future__ import annotations

import re
import threading as _threading_mod
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from core.services.chat_sessions import (
    chat_session_messages_since_last_compact,
    recent_chat_session_messages,
    recent_chat_session_messages_by_user_turns,
    recent_chat_tool_messages,
)
from core.services.tool_result_store import (
    parse_tool_result_reference,
    render_tool_result_for_prompt,
)
from core.services.inner_visible_support_signal_tracking import (
    build_runtime_inner_visible_support_signal_surface,
)
from core.services.prompt_relevance_backend import (
    BoundedMemorySelectionAttempt,
    BoundedPromptRelevanceAttempt,
    BoundedPromptRelevanceResult,
    run_bounded_nl_memory_entry_selection,
    run_bounded_nl_prompt_relevance,
)
from core.services.prompt_sections.memory_selection import (  # noqa: F401
    MemorySectionSelection,
)
from core.services.prompt_sections.output_discipline import _output_discipline_instruction

# Modulniveau-pool (13/10-2026). FØR: en ny ThreadPoolExecutor(max_workers=6)
# blev oprettet INDE i _build_visible_chat_prompt_assembly_impl, per kald, og
# lukket med shutdown(wait=False) til sidst. Hvert kald fødte og dræbte seks
# tråde; målt 13/10 lå 45 % af runtime-processens CPU i tråde der ikke længere
# fandtes, og spidserne fik blæseren op. Poolen lever nu hele processens levetid.
#
# BEVIDST en EGEN pool, ikke delt med cognitive_state_assemblys
# "cognitive-state"-pool: de to nestes (denne pool kører
# _safe_build_cognitive_state_for_prompt → build_cognitive_state_for_prompt,
# som bruger den anden pool). Delte de pool, kunne 6 ydre opgaver optage alle
# 6 pladser mens de ventede på indre opgaver der aldrig fik en plads → deadlock.
_ASSEMBLY_EXECUTOR = ThreadPoolExecutor(
    max_workers=6, thread_name_prefix="prompt-assembly"
)

_RELEVANCE_DECISION_HISTORY: list[dict[str, object]] = []
_RELEVANCE_DECISION_HISTORY_LIMIT = 8

# Sentinel der markerer starten på den per-turn-dynamiske hale i system-prompten.
# _build_visible_input (visible_model.py) splitter på denne og flytter alt efter
# den ud på den sidste bruger-besked, så [system + historik] bliver én stabil
# cachebar prefix (2026-06-13, deepseek cache-fix lever #3). Unik nok til aldrig
# at optræde i rigtigt prompt-indhold.
DYNAMIC_TAIL_SENTINEL = "⟦◆DYNAMIC-TAIL-DO-NOT-CACHE◆⟧"

# Boy Scout 6/10-2026: assembly-telemetrien er flyttet til
# `core/services/prompt_assembly_telemetri.py`. Der er INTET at re-eksportere —
# `_label_of` var en nested funktion og de oevrige var lokale variabler, saa
# ingen kunne importere dem herfra i forvejen. Det nye modul laeser til gengaeld
# sentinel'en HERFRA, og importeres derfor dovent paa kaldestedet.


def _track_relevance_decision(decision: PromptRelevanceDecision) -> None:
    global _RELEVANCE_DECISION_HISTORY
    entry = {
        "mode": decision.mode,
        "memory_relevant": decision.memory_relevant,
        "guidance_relevant": decision.guidance_relevant,
        "transcript_relevant": decision.transcript_relevant,
        "continuity_relevant": decision.continuity_relevant,
        "include_memory": decision.include_memory,
        "include_guidance": decision.include_guidance,
        "include_transcript": decision.include_transcript,
        "include_continuity": decision.include_continuity,
        "include_support_signals": decision.include_support_signals,
        "backend_attempted": decision.backend_attempted,
        "backend_success": decision.backend_success,
        "fallback_used": decision.fallback_used,
        "backend_name": decision.backend_name,
        "backend_provider": decision.backend_provider,
        "backend_model": decision.backend_model,
        "backend_status": decision.backend_status,
    }
    _RELEVANCE_DECISION_HISTORY.insert(0, entry)
    if len(_RELEVANCE_DECISION_HISTORY) > _RELEVANCE_DECISION_HISTORY_LIMIT:
        _RELEVANCE_DECISION_HISTORY.pop()


_MEMORY_SELECTION_HISTORY: list[dict[str, object]] = []
_MEMORY_SELECTION_HISTORY_LIMIT = 8
_INNER_VISIBLE_PROMPT_BRIDGE_HISTORY: list[dict[str, object]] = []
_INNER_VISIBLE_PROMPT_BRIDGE_HISTORY_LIMIT = 8


def _track_memory_selection(
    selection: MemorySectionSelection, mode: str, candidate_count: int
) -> None:
    global _MEMORY_SELECTION_HISTORY
    entry = {
        "mode": mode,
        "candidate_count": candidate_count,
        "selected_count": len(selection.lines),
        "selected_indexes": selection.lines,
        "backend_attempted": selection.backend_attempted,
        "backend_success": selection.backend_success,
        "fallback_used": selection.fallback_used,
        "backend_name": selection.backend_name,
        "backend_provider": selection.backend_provider,
        "backend_model": selection.backend_model,
        "backend_status": selection.backend_status,
        "prompt_file_used": selection.prompt_file_used,
    }
    _MEMORY_SELECTION_HISTORY.insert(0, entry)
    if len(_MEMORY_SELECTION_HISTORY) > _MEMORY_SELECTION_HISTORY_LIMIT:
        _MEMORY_SELECTION_HISTORY.pop()


def build_runtime_memory_selection_surface(*, limit: int = 8) -> dict[str, object]:
    if not _MEMORY_SELECTION_HISTORY:
        return {
            "active": False,
            "items": [],
            "summary": "No memory selection decisions tracked yet.",
        }
    recent = _MEMORY_SELECTION_HISTORY[:limit]
    backend_attempted_count = sum(1 for item in recent if item.get("backend_attempted"))
    backend_success_count = sum(1 for item in recent if item.get("backend_success"))
    fallback_count = sum(1 for item in recent if item.get("fallback_used"))
    modes = list({item.get("mode") for item in recent if item.get("mode")})
    total_selected = sum(item.get("selected_count", 0) for item in recent)
    return {
        "active": True,
        "items": recent,
        "summary": {
            "total_decisions": len(recent),
            "backend_attempted": backend_attempted_count,
            "backend_success": backend_success_count,
            "fallback_used": fallback_count,
            "modes": modes,
            "total_entries_selected": total_selected,
        },
    }


def build_runtime_relevance_decision_surface(*, limit: int = 8) -> dict[str, object]:
    if not _RELEVANCE_DECISION_HISTORY:
        return {
            "active": False,
            "items": [],
            "summary": "No relevance decisions tracked yet.",
        }
    recent = _RELEVANCE_DECISION_HISTORY[:limit]
    backend_attempted_count = sum(1 for item in recent if item.get("backend_attempted"))
    backend_success_count = sum(1 for item in recent if item.get("backend_success"))
    fallback_count = sum(1 for item in recent if item.get("fallback_used"))
    modes = list({item.get("mode") for item in recent if item.get("mode")})
    return {
        "active": True,
        "items": recent,
        "summary": {
            "total_decisions": len(recent),
            "backend_attempted": backend_attempted_count,
            "backend_success": backend_success_count,
            "fallback_used": fallback_count,
            "modes": modes,
        },
    }


def build_runtime_inner_visible_prompt_bridge_surface(
    *, limit: int = 8
) -> dict[str, object]:
    if not _INNER_VISIBLE_PROMPT_BRIDGE_HISTORY:
        return {
            "active": False,
            "items": [],
            "summary": "No inner-visible prompt bridge decisions tracked yet.",
        }
    recent = _INNER_VISIBLE_PROMPT_BRIDGE_HISTORY[:limit]
    considered_count = sum(1 for item in recent if item.get("considered"))
    included_count = sum(1 for item in recent if item.get("included"))
    skipped_count = sum(
        1 for item in recent if item.get("considered") and not item.get("included")
    )
    latest = recent[0]
    return {
        "active": True,
        "items": recent,
        "summary": {
            "total_decisions": len(recent),
            "considered_count": considered_count,
            "included_count": included_count,
            "skipped_count": skipped_count,
            "current_reason": str(latest.get("reason") or "none"),
            "current_signal_id": str(latest.get("signal_id") or ""),
            "current_status": "included" if latest.get("included") else "skipped",
            "current_prompt_bridge_state": str(
                latest.get("prompt_bridge_state") or "gated-visible-prompt-bridge"
            ),
            "authority": "non-authoritative",
            "layer_role": "runtime-support",
        },
    }


from core.identity.runtime_contract import build_runtime_contract_state
from core.identity.workspace_bootstrap import (
    TEMPLATE_DIR,
    ensure_default_workspace,
    read_daily_memory_lines,
    read_recent_daily_memory_lines,
)
from core.memory.private_retained_memory_projection import (
    build_private_retained_memory_projection,
)
from core.runtime.db import (
    get_private_temporal_promotion_signal,
    get_private_retained_memory_record,
    get_private_self_model,
    list_runtime_awareness_signals,
    list_runtime_development_focuses,
    list_runtime_goal_signals,
    list_runtime_contract_candidates,
    list_runtime_reflection_signals,
    list_runtime_world_model_signals,
    recent_private_growth_notes,
    recent_private_inner_notes,
    recent_private_retained_memory_records,
    recent_visible_runs,
    visible_session_continuity,
)
from core.tools.workspace_capabilities import load_workspace_capabilities

DEFAULT_EXCLUDED_FILES = (
    "runtime/RUNTIME_FEEDBACK.md",
    "raw private/internal dumps",
)


@dataclass(slots=True)
class PromptAssembly:
    mode: str
    text: str
    included_files: list[str]
    conditional_files: list[str]
    derived_inputs: list[str]
    excluded_files: list[str]
    attention_trace: dict[str, object] | None = None
    # Structured transcript messages (user/assistant turns) for multi-turn injection.
    # When populated, these should be inserted as separate chat messages between
    # the system prompt and the current user message — NOT as flat text in system.
    transcript_messages: list[dict[str, str]] | None = None


@dataclass(slots=True)
class PromptRelevanceDecision:
    mode: str
    memory_relevant: bool
    guidance_relevant: bool
    transcript_relevant: bool
    continuity_relevant: bool
    include_memory: bool
    include_guidance: bool
    include_transcript: bool
    include_continuity: bool
    include_support_signals: bool
    backend_attempted: bool
    backend_success: bool
    fallback_used: bool
    backend_name: str | None
    backend_provider: str | None
    backend_model: str | None
    backend_status: str


# Hård deadline for HVER prompt-assembly phase-future (Bjørn 2026-06-23 cut-off-rod):
# ollama-bundne futures (frame/cognitive_state/recall/relevance) kø'er 28-91s under
# kontention → med --workers 1 fryser ÉN hængende future HELE API'en → cut-off. 10s loft:
# legit faser (≤7s målt) passerer, hængninger dræbes og sektionen springes over.
_PHASE_DEADLINE_S = 10.0
# Hårdt TOTAL-budget for ALLE phase-futures tilsammen (Bjørn 2026-06-23): flere
# sekventielle faser lagde sig sammen til 16-26s selvom hver var <10s. _timed_result
# capper mod RESTEN af dette → assembly capper hårdt uanset hvor mange der hænger.
_ASSEMBLY_BUDGET_S = 12.0

# Kold/frossen-vindue-værn (2026-07-14, Bjørn): når cognitive_state IKKE er live
# (Centralens injection-producer er frosset/kold — som ved daemon-frysen 13.jul) faldt
# HVERT svar tilbage til den dyre ~8s Ollama-build → 12-15s svar. _PHASE_DEADLINE_S=10s
# lod en 8.4s-build passere. Cap cognitive_state-builden HÅRDT (den er berigelse, ikke
# load-bearing) og fald tilbage til sidste cachede injection-tekst (read_injection, frisk-
# ish, "" hvis aldrig bygget) → et koldt vindue kan aldrig koste mere end dette pr. svar.
_COGNITIVE_STATE_BUILD_CAP_S = 2.5

# 2026-07-18 (hang-fix): embedding/recall-resolves i assembly-hot-path var UCAPPEDE —
# målt trace viste `embed batch +28306ms` / `recall_bundle +28635ms` når ollama var
# proppet (inner-voice-shadow + cheap-lane + daemons maser samtidig). Ét langsomt embed-
# kald frøs HELE turen i ~30s. Cap dem: mister recall/memory for DEN tur (additivt,
# guardet → sektion udelades) frem for at fryse svaret. Fald til baggrunds-cache hvor muligt.
_HOT_RESOLVE_CAP_S = 4.0


def _phase_timeout(elapsed: float, *, max_s: float | None = None) -> float:
    """Deadline for én phase-future: cappet mod resten af det globale assembly-budget,
    per-fase-loftet, og et valgfrit strammere per-fase-max (max_s). Gulv 0.3s så en
    future altid får et lille vindue. Ren funktion → testbar uden en levende assembly."""
    cap = _PHASE_DEADLINE_S if max_s is None else min(_PHASE_DEADLINE_S, float(max_s))
    return max(0.3, min(cap, _ASSEMBLY_BUDGET_S - elapsed))


def _permissive_relevance(mode: str = "visible_chat") -> "PromptRelevanceDecision":
    """All-on relevance-default når relevance-futuren timer ud — inkludér ALT (berigelse
    > tomt) i stedet for at brække prompten."""
    return PromptRelevanceDecision(
        mode=mode, memory_relevant=True, guidance_relevant=True,
        transcript_relevant=True, continuity_relevant=True,
        include_memory=True, include_guidance=True, include_transcript=True,
        include_continuity=True, include_support_signals=True,
        backend_attempted=True, backend_success=False, fallback_used=True,
        backend_name=None, backend_provider=None, backend_model=None,
        backend_status="phase_timeout")


MEMORY_GROUP_HEADER = (
    "[HUKOMMELSE] — det du husker om dette emne (MEMORY.md, din hjerne, recall). "
    "Brug det når det er relevant; sig det hvis noget her modsiger samtalen."
)


@dataclass(slots=True)
class InnerVisiblePromptBridgeDecision:
    mode: str
    considered: bool
    included: bool
    reason: str
    signal_id: str | None
    support_tone: str | None
    support_stance: str | None
    support_directness: str | None
    support_watchfulness: str | None
    support_momentum: str | None
    confidence: str | None
    prompt_bridge_state: str
    line: str | None
    subordinate: bool


def _safe_build_cognitive_state_for_prompt(
    *, compact: bool, session_id: str | None = None,
) -> str | None:
    try:
        from core.services.cognitive_state_assembly import (
            build_cognitive_state_for_prompt,
        )
        from core.services import prompt_section_stale_cache as _snapshot_cache
        return _snapshot_cache.get_or_refresh(
            _snapshot_cache.context_key(
                "cognitive_state", session_id=session_id,
                variant="compact" if compact else "full",
            ),
            lambda: build_cognitive_state_for_prompt(compact=compact),
        )
    except Exception:
        return None


def _safe_build_self_state_block() -> str | None:
    try:
        from core.services.visible_self_state_summary import build_self_state_block
        block = build_self_state_block()
        return block or None
    except Exception:
        return None


def _honesty_rules_section(*, compact: bool) -> str:
    """Consolidated into VISIBLE_CHAT_RULES.md (2026-07-22, prompt audit #1).

    The action-honesty + epistemic-honesty rules now live ONCE, in English, in
    the "## Honesty" section of VISIBLE_CHAT_RULES.md — which sits in the same
    cacheable prefix (loaded in BOTH build_visible_stable_prefix and
    build_visible_chat_prompt_assembly). They used to be duplicated here AND in
    the chat-rules file AND in the self-correction nudges; three copies of
    verify-before-claiming. This helper is kept as a no-op so the byte-identical
    warmer/live call-sites don't have to change shape; it returns "" and the
    call-sites gate on truthiness."""
    return ""


_CURATED_LINE_RE = re.compile(r"^\s*-\s*\[(.+?)\]\(curated/(.+?)\.md\)(?:\s*—\s*(.*))?$")


def _compact_curated_index(raw: str) -> str:
    """Render the stored curated INDEX.md compactly for the prompt (audit #2,
    2026-07-22). The store keeps '- [title](curated/slug.md) — hook' lines; the
    hook is the topic body's first line at write-time, so it's usually broken
    markdown (table headers, '**', mid-sentence) — pure noise in the prompt, and
    the slug is duplicated inside the markdown link. We re-emit '- title · slug'
    (title = the human hint, slug = the read_memory_topic key). ~48% smaller with
    zero topic loss. Lines that don't match the pattern pass through unchanged."""
    out: list[str] = []
    for line in raw.splitlines():
        if not line.strip():
            continue
        m = _CURATED_LINE_RE.match(line)
        if not m:
            out.append(line.rstrip())
            continue
        title = (m.group(1) or "").strip()
        slug = (m.group(2) or "").strip()
        out.append(f"- {title} · {slug}" if title and title != slug else f"- {slug}")
    return "\n".join(out)


# Budget for kontekst mellem sessioner (fase 10). MAALT 10/9-2026: indekset
# voksede 3.687 -> 4.790 tegn paa seks dage (+30 %) og havde INTET loft — det
# er 9 % af en 51k-prompt og fordobles paa nogle uger. Loftet er sat rundhaandet
# saa det ikke bider i dag; vaerdien ligger i at en fremtidig afkortning SIGER
# det i stedet for at ske i stilhed.
_MEMORY_INDEX_BUDGET = 8000


def _budgetter_index(idx: str) -> tuple[str, int]:
    """Klip indekset til budgettet paa en LINJEGRAENSE og sig hvor meget der gik.

    Der klippes fra HALEN, saa de foerste linjer er byte-stabile: sektionen
    deles af warmer-cron og live-run, og et skift midt i praefikset ville
    braekke cachen. Klipning er kun forsvarlig fordi de udeladte emner stadig
    kan naas med `search_memory`.
    """
    if len(idx) <= _MEMORY_INDEX_BUDGET:
        return idx, 0
    linjer = idx.splitlines()
    beholdt: list[str] = []
    brugt = 0
    for ln in linjer:
        if brugt + len(ln) + 1 > _MEMORY_INDEX_BUDGET:
            break
        beholdt.append(ln)
        brugt += len(ln) + 1
    return "\n".join(beholdt), len(linjer) - len(beholdt)


def _curated_memory_index_section(name: str = "default") -> str:
    """Kurateret memory-INDEX (spec 2026-07-10 Spec B): altid-loadet én-linjers for
    den resolvede bruger. Kroppe læses on-demand via read_memory_topic. Rendered
    kompakt via _compact_curated_index (audit #2) — 'title · slug', ingen hooks.

    Samlet i ÉN helper så build_visible_stable_prefix (warmer-cron) og
    build_visible_chat_prompt_assembly (live-run) er BYTE-IDENTISKE her — ellers
    ville index-blokken forkorte det delte cache-prefix. Fail-safe: en index-load-
    fejl maa ALDRIG vaelte prompt-bygningen (returnér tom streng). Sidder bag samme
    cache-grænse som identity-filerne (et memory-write ER en workspace-edit →
    korrekt invalidering)."""
    try:
        from core.identity.workspace_bootstrap import workspace_memory_paths as _wmp
        from core.memory.memory_topic_store import read_topic_index
        paths = _wmp(name=name)
        curated_dir = paths["curated_dir"]
        # MIGRATION-GUARD: vis kun index'et EFTER migration har flyttet sektioner
        # (dvs. curated/ indeholder topic-filer). Uden topics → no-op (uændret
        # adfærd). Index'et er memory/INDEX.md — ADSKILT fra MEMORY.md-kernen, så
        # identitets-kernen (loadet ad sin egen sti) ikke duplikeres her.
        try:
            has_topics = any(curated_dir.glob("*.md"))
        except Exception:
            has_topics = False
        if not has_topics:
            return ""
        idx = _compact_curated_index(read_topic_index(name=name)).strip()
        if not idx:
            return ""
        idx, udeladt = _budgetter_index(idx)
        hale = ""
        if udeladt:
            # UDELADELSES-PROVENIENS (fase 10). En tavs afkortning ville vaere
            # den vaerste udgave: han ville tro han saa hele indekset. Derfor
            # staar tallet, og vejen tilbage staar ved siden af — de udeladte
            # emner er stadig naabare med `search_memory`.
            hale = (f"\n\n[{udeladt} emne(r) udeladt — indekset naaede sit "
                    f"budget paa {_MEMORY_INDEX_BUDGET} tegn. De findes stadig: "
                    "soeg med search_memory(...) eller aabn dem med "
                    "read_memory_topic(slug).]")
        return (
            "## Curated memory index\n"
            "(One line per topic as 'title · slug'. Read a topic on demand with "
            "read_memory_topic(slug).)\n\n" + idx + hale
        )
    except Exception:
        return ""  # index-load maa ALDRIG vaelte prompt-bygningen


def build_visible_stable_prefix(
    *,
    provider: str = "",
    model: str = "",
    name: str = "default",
    compact: bool = False,
) -> str:
    """Build ONLY the stable cacheable prefix of a visible chat prompt.

    Bygges 2026-06-10 efter Jarvis' analyse: warmer-prompten matchede
    kun 15% af live visible-prompten fordi de blev konstrueret med
    forskellige strategier. Denne funktion ekstraherer EXACT samme
    stable bits som build_visible_chat_prompt_assembly bruger forrest,
    så warmer-cron og live-runs hitter samme DeepSeek cache-prefix-unit.

    Indhold (deterministisk; ændrer sig kun ved workspace-edit):
      - lane identity clause
      - quick facts
      - model identity awareness
      - visible chat rules
      - capability id summary (optional)
      - self-correction nudges
      - memory-first nudge
      - SOUL/IDENTITY/STANDING_ORDERS/USER identity files

    Bevidst udeladt: alt dynamic (wakeup_block, awareness, transcript,
    time pin) — de hører i den fulde build_visible_chat_prompt_assembly.
    """
    workspace_dir = ensure_default_workspace(name=name)
    parts: list[str] = []

    # HVILKET rum prompten bygges i — SKAL stå først, og SKAL være identisk med
    # live-stien (`build_visible_chat_prompt_assembly`). Målt 22/10-2026:
    # uden den her divergerer warmer-prefixet fra live ved FØRSTE tegn, og så
    # rammer en forvarmet cache aldrig den tur den skulle varme op til.
    # `test_warmer_prefix_is_byte_identical_prefix_of_live` er vagten.
    _mode_orientation = _visible_mode_orientation_instruction(compact=compact)
    if _mode_orientation:
        parts.append(_mode_orientation)

    # TONEN i rummet — samme krav om byte-identitet som orienteringen ovenfor.
    # Den bygges kun ved scope=chat, så code mode-præfikset er uændret.
    # Rækkefølgen er målt: live-stien indsætter orienteringen FORREST via
    # `FORREST_SEKTIONER` og tonen derefter, så her skal tonen følge efter —
    # ellers indledes warmer-prefikset med «## Tone (chat)» og rammer aldrig.
    _chat_tone = _visible_chat_tone_instruction(compact=compact)
    if _chat_tone:
        parts.append(_chat_tone)

    lane = "local" if compact else "visible"
    parts.append(_lane_identity_clause(lane))

    from core.services.identity_composer import get_entity_name as _get_entity_name
    _entity = _get_entity_name()
    parts.append(
        f"You are running as model: {model} via provider: {provider}. "
        f"You are {_entity} — not Claude, not ChatGPT, not any other assistant. "
        "Your identity comes from your workspace files, not your training data."
    )

    visible_rules = _visible_chat_rules_instruction(workspace_dir=workspace_dir)
    if visible_rules:
        parts.append(visible_rules)

    if compact:
        local_rules = _local_model_behavior_instruction(workspace_dir=workspace_dir)
        if local_rules:
            parts.append(local_rules)

    capability_ids_line = _visible_capability_id_summary()
    if capability_ids_line:
        parts.append(capability_ids_line)

    # Honesty + self-correction + memory-first now live ONCE in
    # VISIBLE_CHAT_RULES.md (prompt audit #1, 2026-07-22). Helpers return "" —
    # gated so nothing empty is appended. Must stay byte-identical with
    # build_visible_chat_prompt_assembly or the DeepSeek cache-prefix diverges.
    _honesty = _honesty_rules_section(compact=compact)
    if _honesty:
        parts.append(_honesty)

    self_correction = _self_correction_nudges_section(compact=compact)
    if self_correction:
        parts.append(self_correction)

    # 2026-06-10 (Claude, Phase 1 cache-grow): bumpe max_chars fra 340 → 2000
    # på de fire identity-filer. De er allerede i stable prefix; vi var bare
    # truncated til 8% af filernes faktiske indhold. Mere stable prefix =
    # højere DeepSeek cache hit rate. ~6 KB ekstra stable.
    # Identisk bump skal laves i build_visible_chat_prompt_assembly nedenfor
    # — ellers matcher prefix'erne ikke længere byte-for-byte.
    for filename in ("SOUL.md", "IDENTITY.md", "STANDING_ORDERS.md", "USER.md"):
        section = _workspace_file_section(
            workspace_dir / filename,
            label=filename,
            max_lines=20 if compact else 40,
            max_chars=900 if compact else 2000,
        )
        if section:
            parts.append(section)

    # Quick Facts — moved AFTER the identity core (audit #3, 2026-07-22): the
    # identity files establish who Jarvis is FIRST, then the stable reference facts
    # (URLs, paths, logins, hosts). Byte-identical position with the live path.
    quick_facts = _quick_facts_section(workspace_dir=workspace_dir)
    if quick_facts:
        parts.append(quick_facts)

    # Kurateret memory-index — samme helper som live-stien (byte-identisk, fail-safe).
    _mem_index = _curated_memory_index_section(name)
    if _mem_index:
        parts.append(_mem_index)

    # Milepæle + capability truth — de sidste to stabile sektioner før
    # hale-markøren. Målt 14/11-2026: de lå i live-prompten men IKKE i
    # prefixet, så varmeren stoppede 1.959 tegn før den cachebare grænse og
    # lod præcis det stykke stå koldt hver gang. Begge er deterministiske af
    # workspace/scope — de hører i præfikset, ikke i halen.
    #
    # Rækkefølgen er målt mod `build_visible_chat_prompt_assembly`: milepæle
    # (via `life_milestones`) kommer først, capability truth (via
    # `placer_sektioner`) derefter. Bytter man dem, er prefixet ikke længere
    # et præfiks af live, og så rammer den varmede cache ingenting.
    try:
        from core.services.life_milestones import build_life_history_prompt_section
        _milestones = build_life_history_prompt_section()
        if _milestones:
            parts.append(_milestones)
    except Exception:  # en sektion maa ikke vaelte prompt-bygningen
        pass

    _capability_truth = _visible_capability_truth_instruction(compact=compact)
    if _capability_truth:
        parts.append(_capability_truth)

    return "\n\n".join(part for part in parts if part).strip()


def _device_awareness_on() -> bool:
    try:
        from core.runtime.settings import load_settings
        return bool(load_settings().device_awareness_enabled)
    except Exception:
        return False


def _device_presence_line(user_id: str) -> str:
    """Hvilken enhed Bjørn er ved (routing-awareness). Killswitch-gatet, best-effort."""
    if not _device_awareness_on():
        return ""
    try:
        from core.services import device_presence
        s = device_presence.summary(user_id)
        return f"[enheds-presence]: {s}" if s else ""
    except Exception:
        return ""


# Turn-scoped assembly cache (2026-07-18, post-tool-hang fix). A tool turn assembles the
# FULL ~5s prompt TWICE: round 0 (prompt_assembly) + again after tools
# (prompt_assembly_postool → _build_visible_input) purely to rebuild base_messages. Both
# calls share (session_id, user_message, provider, model), the awareness is stable within
# the seconds between them, and the cached PRE-tool assembly IS exactly what base_messages
# must be. Reuse it → the post-tool re-assembly drops from ~5s to <1ms.
#
# TTL: 180s siden 23/9-2026. Den stod på 45s, og kommentaren her påstod at det
# "covers a multi-round turn" — det gjorde det ikke. Målt på CT105 over 6 timer
# varede turene 37, 48, 49, 68, 76 og 131 sekunder: FEM af de seks længste
# overlevede ikke deres egen cache. Efter udløb byggede hver følgende runde hele
# prompten forfra til 2,9s median (måling: `prompt-assembly-timing total_ms`,
# 27 samlinger). For turen på 19 runder var det ~12 gen-samlinger = 35 sekunder
# af de 131 — den skulle have taget ~96.
#
# Levetiden er ikke det der holder ture adskilt; NØGLEN er. Den er
# (session, nyeste bruger-besked-id, provider, model, name) — se wrapperen
# nedenfor. En ny tur får et nyt id og dermed en ny nøgle, så en længere TTL
# kan ikke lade to ture dele samling. (Den gamle kommentar sagde "SAME message
# text"; det har ikke været rigtigt siden nøglen blev id-baseret, og det er
# netop derfor tallet trygt kan hæves.)
#
# Hvad en længere TTL faktisk risikerer: at tidskontekst og presence er op til
# 180s gamle INDE i én tur. Turen begyndte netop dengang, så det er den rigtige
# afvejning. Keyed lookups only; never load-bearing. Storage and policy live in
# the extracted cohesive unit; aliases preserve the old diagnostic seam.
from core.services import prompt_assembly_runtime as _assembly_runtime
from core.services import prompt_assembly_turn_cache as _assembly_turn_cache

_ASSEMBLY_TURN_CACHE = _assembly_turn_cache._CACHE
_ASSEMBLY_TURN_TTL_S = _assembly_turn_cache.TTL_S

# recall_before_act non-blocking cache (2026-07-23, latency critical-path fix). The
# main thread used to JOIN up to 4s (typ. ~1.5s) on this recall — the single biggest
# critical-path blocker in the assembly. It's SUPPLEMENTARY continuity ("answer from
# memory, not stub"), so a one-turn-stale result is acceptable. We now serve the last
# cached result IMMEDIATELY (never join) and refresh in the background for the next
# turn. Keyed per session; first turn per session has none (self-corrects next turn).
from core.services.prompt_memory_recall import (
    _RBA_CACHE, _RBA_INFLIGHT, _RBA_LOCK, _RBA_TTL_S,
    _MSR_CACHE, _MSR_INFLIGHT,
)


_latest_user_msg_id = _assembly_runtime.latest_user_msg_id


def build_visible_chat_prompt_assembly(
    *,
    provider: str,
    model: str,
    user_message: str,
    session_id: str | None = None,
    name: str = "default",
    runtime_self_report_context: dict[str, object] | None = None,
    caller_phase: str = "initial",
) -> PromptAssembly:
    """Turn-scoped cached wrapper — see _ASSEMBLY_TURN_CACHE. Reuses round 0's assembly for
    the post-tool rebuild so a tool turn assembles ONCE, not twice. Keyed on the newest USER
    message id (NOT the text) so a repeated short reply never reuses a stale assembly."""
    return _assembly_runtime.build_with_turn_cache(
        builder=_build_visible_chat_prompt_assembly_impl,
        latest_message_id=_latest_user_msg_id(session_id),
        provider=provider, model=model, user_message=user_message,
        session_id=session_id, name=name,
        runtime_self_report_context=runtime_self_report_context,
        caller_phase=caller_phase,
    )


def _build_visible_chat_prompt_assembly_impl(
    *,
    provider: str,
    model: str,
    user_message: str,
    session_id: str | None = None,
    name: str = "default",
    runtime_self_report_context: dict[str, object] | None = None,
) -> PromptAssembly:
    # Short replies like "ja"/"yes"/"ok" lose their binding to the previous
    # assistant turn during prompt assembly — the model ends up answering
    # them as standalone messages and produces generic affirmations instead
    # of executing what Jarvis just proposed. Anchor short replies before
    # the rest of the assembly runs so the model sees the binding.
    try:
        from core.services.affirmation_anchor import maybe_anchor_short_reply
        user_message = maybe_anchor_short_reply(user_message, session_id)
    except Exception:
        pass

    # `compact` = the trimmed prompt (halved identity files, shorter rules, fewer
    # awareness sections, less history) meant for SMALL LOCAL models with a tight
    # context/capability budget. Was `provider == "ollama"` (2026-07-23 fix) — which
    # wrongly trimmed CAPABLE cloud-via-ollama models like glm-5.2:cloud / qwen3.5:cloud
    # (full 1M-context, as capable as deepseek), so Jarvis was "less himself" there for
    # no reason. Now: only genuinely small local ollama models get compact. Cloud models
    # (":cloud") and large-window models get the FULL prompt like deepseek.
    _model_l = (model or "").lower()
    _is_cloud_model = ":cloud" in _model_l
    try:
        from core.services.model_context import model_context_window as _mcw
        _win = int(_mcw(provider, model) or 0)
    except Exception:
        _win = 0
    compact = (provider == "ollama") and not _is_cloud_model and (0 < _win < 200_000)
    workspace_dir = ensure_default_workspace(name=name)
    parts: list[str] = []

    #: Den VOLATILE hale. Erklaeret her — ikke laengere nede — fordi
    #: vaekke-blokken, kroeniken og droemmeresten bygges tidligt og hoerer
    #: hjemme HER. Det er tredje gang den skal flyttes op af samme grund:
    #: en sektion med levende tal i praefikset bryder DeepSeeks cache.
    _dyn_tail: list[str] = []
    included_files: list[str] = []
    conditional_files: list[str] = []
    derived_inputs: list[str] = []
    excluded_files = ["BOOTSTRAP.md", "HEARTBEAT.md", *DEFAULT_EXCLUDED_FILES]

    # --- Phase 1: launch heavy independent Ollama calls in parallel ---
    # These are the main TTFT bottleneck. Running them concurrently with
    # each other (and with the fast synchronous file reads below) cuts
    # prompt assembly time from ~15s down to roughly the slowest single
    # call (~8s for build_cognitive_state_for_prompt).
    import time as _t_mod
    import sys as _sys_mod
    _t_assembly_start = _t_mod.monotonic()
    # Hvad lavede maskinen IMENS? Uden det kan en maaling ikke skelne
    # «assemblyen er blevet tung» fra «boksen var optaget» — se
    # core/services/assembly_load_probe.
    try:
        from core.services import assembly_load_probe as _alp
        _last_probe = _alp.start()
    except Exception:  # noqa: BLE001 — en maaling maa aldrig vaelte en tur
        _alp, _last_probe = None, None
    try:
        from core.services import turn_trace as _tt
        if session_id != "__prewarm__":
            # Route (chat_stream_v2) starts the trace at request_in for desk turns;
            # don't reset it here (would lose request_in). Only start standalone
            # (MCP execute / heartbeat) where no route started one.
            if not _tt.active():
                _tt.start(f"assembly {provider}/{model}")
            _tt.mark("assembly_start", f"{provider}/{model}")
    except Exception:
        _tt = None
    _phase_timings: dict[str, int] = {}
    import threading as _threading_mod
    _phase_timings_lock = _threading_mod.Lock()

    # CPU per builder — grundlaget for at skille CPU-bundet fra I/O-bundet.
    _phase_cpu: dict[str, int] = {}
    # Poolen er modulniveau (_ASSEMBLY_EXECUTOR) — se kommentaren ved dens
    # definition for hvorfor den ikke oprettes her.
    executor = _ASSEMBLY_EXECUTOR

    def _measured_submit(_name: str, _fn, *args, **kwargs):
        """Submit fn to executor with self-measuring wall-clock timing.

        Records actual work time (not wait-time-from-.result()) in
        _phase_timings under _name. Critical fix vs. prior _timed_result
        which measured 0ms whenever a future finished before its .result()
        was called — hiding ~30s of assembly cost in 4 sections.
        """
        def _wrapped():
            _t = _t_mod.monotonic()
            # CPU for DENNE traad, ikke processen: det er forskellen paa
            # «builderen regnede» og «builderen ventede». `thread_time()` er
            # per-traad; `process_time()` ville taelle alle de andre med og
            # gøre hver builder til at se CPU-tung ud.
            _c = _t_mod.thread_time()
            try:
                return _fn(*args, **kwargs)
            finally:
                _elapsed = int((_t_mod.monotonic() - _t) * 1000)
                _cpu = int((_t_mod.thread_time() - _c) * 1000)
                with _phase_timings_lock:
                    _phase_timings[_name] = _elapsed
                    _phase_cpu[_name] = _cpu
                if _tt is not None:
                    _tt.mark("section", f"future:{_name}", _elapsed)
        # KRITISK (16.jul): kopiér caller'ens contextvars ind i worker-tråden. UDEN dette
        # ser phase-workerne (recall/memory/awareness) en TOM context → current_user_id()
        # er tom → recall-kilden 'workspace' (workspace_dir() → current_user_id()) fejler
        # lydløst og Jarvis' persistente workspace-hukommelse udelades. Ramte ALLE lanes
        # (desk+code+indre liv). copy_context() fanger konteksten på submit-tidspunktet
        # (inde i kaldernes user_context) og ctx.run kører _wrapped i den.
        import contextvars as _cv
        _ctx = _cv.copy_context()
        return executor.submit(_ctx.run, _wrapped)

    def _timed_result(_future, _name: str, *, default=None, max_s: float | None = None):
        """Resolve a future MED hård deadline (Bjørn 2026-06-23, CUT-OFF-RODEN).

        Hænget flytter mellem ALLE phase-futures (frame/cognitive_state/recall/
        relevance) fordi de hver laver et ollama/LLM-kald der kø'er 28-91s når ollama
        er optaget af det synlige svar. Med --workers 1 fryser ÉN hængende future hele
        API'en → cut-off. Cap derfor HVER future: hænger den >deadline, brug `default`
        (sektionen springes over — berigelse, ikke load-bearing) og fortsæt turen.
        Synlig i Centralen via prompt/phase_timeout. Ægte exceptions propagerer som før.

        _future=None (adaptiv assembly: builden blev sprunget over for denne tur-type)
        → returnér default med det samme; ingen build, ingen ventetid.
        """
        if _future is None:
            return default
        import concurrent.futures as _cf
        # Globalt budget: cap mod RESTEN af _ASSEMBLY_BUDGET_S, ikke 10s pr. future.
        # Flere sekventielle faser lagde sig før sammen til 16-26s selvom hver var
        # <10s. Nu: når totalbudgettet er brugt, returnerer resterende futures default
        # straks → hele assembly capper hårdt (~12s) uanset hvor mange der hænger.
        _elapsed = _t_mod.monotonic() - _t_assembly_start
        _timeout = _phase_timeout(_elapsed, max_s=max_s)
        try:
            return _future.result(timeout=_timeout)
        except _cf.TimeoutError:
            try:
                from core.services.central_core import central
                central().observe({
                    "cluster": "prompt", "nerve": "phase_timeout",
                    "phase": _name, "timeout_s": round(_timeout, 1),
                    "elapsed_s": round(_elapsed, 1),
                })
            except Exception:
                pass
            return default

    frame_fn = _micro_cognitive_frame_section if compact else _cognitive_frame_section

    future_relevance = _measured_submit(
        "relevance",
        build_prompt_relevance_decision,
        user_message,
        mode="visible_chat",
        compact=compact,
        name=name,
    )
    from core.services.central_injection_registry import injection_live, read_injection
    _cog_live = injection_live("cognitive_state")
    # ADAPTIV ASSEMBLY (Tråd 2, 12. jul): på simple/kode-ture springer vi den TUNGE
    # cognitive_state-BUILD helt over (~6s) — ikke bare indholdet — når Centralens
    # composer-vægt siger sektionen er lav-relevant for tur-typen. Fail-open: byg ved
    # ENHVER tvivl (klassifikator misser → samtale → beholder alt). Frosne kerne urørt.
    _skip_cog_build = False
    try:
        from core.services import central_prompt_composer as _cpc_build
        _tt_build = _cpc_build.classify_turn_type(user_message)
        if not _cpc_build.should_include(_tt_build, "cognitive state"):
            _skip_cog_build = True
    except Exception:
        _skip_cog_build = False
    future_cognitive_state = None if (_cog_live or _skip_cog_build) else _measured_submit(
        "cognitive_state",
        _safe_build_cognitive_state_for_prompt,
        compact=compact, session_id=session_id,
    )
    # Skill-opslaget koster ~750 ms (semantisk match mod alle installerede
    # skills). Det submittes HER så det overlapper memory_selection (~1500 ms)
    # og frame (~940 ms) i stedet for at lægge sig oveni. Se
    # skill_relevance_surface.py for hvorfor opslaget flyttede fra prompten til
    # runtimen: to af hans laveste adherence-beslutninger var ritualer om at
    # huske at slå op.
    from core.services.skill_relevance_surface import relevant_skills_section
    future_skill_relevance = _measured_submit(
        "skill_relevance", relevant_skills_section, user_message,
    )
    # Tool-discovery-nudgen er skill_relevance for TOOLS: 429 registrerede,
    # 328 aldrig brugt, fordi kataloget kun viser kerne-grupperne i klartekst.
    # Samme embedding-pris (~ét ollama-kald), så samme sted i puljen.
    from core.services.prompt_sections.tool_discovery_nudge import (
        tool_discovery_nudge_section,
    )
    future_tool_discovery = _measured_submit(
        "tool_discovery_nudge", tool_discovery_nudge_section, user_message, session_id,
    )
    # PTC-toolboxen: modellen kan ikke kalde et vaerktoej hun ikke ved findes.
    # Maalt 8/12-2026 kostede PTC-vejen 2,5x den klassiske, fordi toolboxen
    # aldrig blev erklaeret og modellen gaettede paa navne og signaturer.
    # Sektionen er ren strengbygning — intet modelkald, intet embedding.
    from core.services.prompt_sections.ptc_toolbox import ptc_toolbox_section
    future_ptc_toolbox = _measured_submit(
        "ptc_toolbox", ptc_toolbox_section, user_message, session_id,
    )
    future_self_state = _measured_submit("self_state", _safe_build_self_state_block)
    future_frame = _measured_submit("frame", frame_fn)
    future_self_report = _measured_submit(
        "self_report",
        _runtime_self_report_instruction,
        user_message=user_message,
        runtime_self_report_context=runtime_self_report_context or {},
    )
    from core.services.decision_action_gate import (
        opportunities as _decision_opportunities,
        query_current_memory as _query_current_memory,
    )
    from core.services.run_autonomy_context import is_autonomous
    _decision_due = set() if is_autonomous() else _decision_opportunities(user_message)
    _future_decision_memory = (
        _measured_submit("decision_current_recall", _query_current_memory, user_message, session_id)
        if "memory" in _decision_due else None
    )

    # Sync-gap instrumentation: capture timestamps at key landmarks so we can
    # see where the synchronous work between parallel submits and final
    # assembly is spent. Added 2026-05-12 to find the ~16s unaccounted gap.
    _sync_landmarks: dict[str, int] = {}
    def _mark(_label: str) -> None:
        _sync_landmarks[_label] = int((_t_mod.monotonic() - _t_assembly_start) * 1000)
    _mark("after_phase1_submit")

    # 0.5 Lane identity — inject before everything else
    lane = "local" if compact else "visible"
    lane_clause = _lane_identity_clause(lane)
    parts.append(lane_clause)
    derived_inputs.append(f"lane identity ({lane})")

    # Inject model awareness so the model knows what it is (not Claude, not GPT)
    from core.services.identity_composer import get_entity_name as _get_entity_name
    _entity = _get_entity_name()
    parts.append(
        f"You are running as model: {model} via provider: {provider}. "
        f"You are {_entity} — not Claude, not ChatGPT, not any other assistant. "
        "Your identity comes from your workspace files, not your training data."
    )
    derived_inputs.append("model identity awareness")

    # Time Pin — 2026-05-22 (Claude): moved from position #4 to the very
    # END of the system prompt (just before user_message). Reason: DeepSeek
    # prompt-caching is prefix-based, and Time Pin changes every minute
    # (`DET ER 2026-05-22 18:24 UTC`). With it at position #4, every chat
    # had a unique prefix → 0% cache hit measured across 20 calls. Moving
    # it to the tail keeps ~25-28k of stable identity content as a
    # cacheable prefix while still showing the timestamp prominently to
    # the model right before its turn. Matches the spec's own intention:
    # "Placed late enough that nothing overrides it."

    # Current pull — Lag 5: highest-priority inner context (private, not announced)
    # NOTE: 2026-05-07 — moved from forrest to AFTER stable identity files (below).
    # Reason: this section is dynamic (desire-daemon output), and being forrest
    # broke Deepseek's prefix-caching (~12% hit rate on identical prompts).
    # Moving it after the stable SOUL/IDENTITY/STANDING_ORDERS/USER block
    # preserves the cacheable prefix while still giving the pull priority
    # over operational awareness blocks below.
    current_pull_hint = _visible_current_pull_section()

    capability_truth = _visible_capability_truth_instruction(compact=compact)
    # capability_truth is added via budget-controlled section below
    # Mode-orientering: HVILKET RUM jeg er i. Bygges her, før prompten samles,
    # fordi `set_tool_scope()` allerede er kørt (visible_runs.py:1091) — dataene
    # findes, det var kun læseren der manglede.
    mode_orientation = _visible_mode_orientation_instruction(compact=compact)
    # Tonen — kun chat mode. Ligger som sin egen sektion fordi regelfilen
    # (8.919 tegn forsigtighed) ellers ville overdøve den. Se funktionens
    # docstring for den målte grund.
    chat_tone = _visible_chat_tone_instruction(compact=compact)
    capability_ids_line = _visible_capability_id_summary()

    # Harness Part 1 — tiered output discipline. Both tiers get synthesize/stop; strong lanes (earned
    # via model_trust) additionally get conciseness caps. model_strength fails open to weak. Added as
    # its own budget-controlled section below (next to capability_truth).
    try:
        from core.services.model_trust import model_strength as _model_strength
        _output_discipline = _output_discipline_instruction(strength=_model_strength(model or ""))
    except Exception:
        _output_discipline = _output_discipline_instruction(strength="weak")

    visible_rules = _visible_chat_rules_instruction(workspace_dir=workspace_dir)
    if visible_rules:
        parts.append(visible_rules)
        conditional_files.append("VISIBLE_CHAT_RULES.md")
        derived_inputs.append("visible chat guidance rules")

    if compact:
        local_rules = _local_model_behavior_instruction(workspace_dir=workspace_dir)
        if local_rules:
            parts.append(local_rules)
            conditional_files.append("VISIBLE_LOCAL_MODEL.md")
            derived_inputs.append("local model behavior guardrails")

    if capability_ids_line:
        parts.append(capability_ids_line)
        derived_inputs.append("runtime capability id summary")

    # Self-correction nudges — make the model verify, ask, and track.
    # These are *behavioral* hints (not identity), so they sit just above
    # the SOUL/IDENTITY block where personality kicks in. Compact lane
    # gets the same nudges in shortened form to save tokens.
    # Ærligheds-regler (handling + epistemisk afholdenhed) — hard, static i den
    # cacheable prefix. Via _honesty_rules_section så denne (live) og
    # build_visible_stable_prefix (warmer) er BYTE-IDENTISKE → cache-prefixet
    # matcher hele vejen gennem identitets-filerne. SAMME position i begge
    # (mellem capability-id og self-correction). Erstatter de spredte, druknede
    # "verify before claiming"-fragmenter; reglen diagnostikken kun *antydede*.
    _honesty = _honesty_rules_section(compact=compact)
    if _honesty:
        parts.append(_honesty)
        derived_inputs.append("honesty rules (action + epistemic, hard, static)")

    self_correction = _self_correction_nudges_section(compact=compact)
    if self_correction:
        parts.append(self_correction)
        derived_inputs.append("self-correction nudges")

    # ── Stable identity block (moved here 2026-05-07 from line ~930) ─────────
    # SOUL/IDENTITY/STANDING_ORDERS/USER.md are workspace files that change
    # rarely — perfect cache-prefix candidates. Previously they sat AFTER
    # ~30 dynamic awareness sections (todos, plan, monitors, current pull),
    # which broke Deepseek's prefix-caching to ~12% hit rate. Moving them
    # forrest (right after the stable rules/nudges) creates a ~5-8k-token
    # cacheable identity prefix and gives identity primacy over operational
    # noise — same content, better placement.
    # 2026-06-10 (Claude, Phase 1 cache-grow): bumpe max_chars fra 340 → 2000.
    # Skal være identisk med build_visible_stable_prefix ovenfor — ellers
    # matcher prefix'erne ikke længere og DeepSeek cache-hitratio rasler ned
    # i stedet for at stige. Hvis du ændrer her, ændr også der.
    for filename in ("SOUL.md", "IDENTITY.md", "STANDING_ORDERS.md", "USER.md"):
        section = _workspace_file_section(
            workspace_dir / filename,
            label=filename,
            max_lines=20 if compact else 40,
            max_chars=900 if compact else 2000,
        )
        if section:
            parts.append(section)
            included_files.append(filename)

    # 0.6 Quick Facts — moved AFTER the identity core (audit #3, 2026-07-22): the
    # identity files establish who Jarvis is FIRST, then the always-on stable
    # reference facts (URLs, paths, logins, hosts). Bypasses the relevance filter
    # so known facts always reach the model. Byte-identical position with the warmer.
    quick_facts = _quick_facts_section(workspace_dir=workspace_dir)
    if quick_facts:
        parts.append(quick_facts)
        conditional_files.append("QUICK_FACTS.md")
        derived_inputs.append("quick facts (always-on)")

    # Kurateret memory-index (spec 2026-07-10 Spec B) — samme helper/position som
    # build_visible_stable_prefix (warmer) → byte-identisk, forlænger cache-prefixet
    # forbi identitets-filerne. Fail-safe. Kroppe pulles on-demand via read_memory_topic.
    _mem_index = _curated_memory_index_section(name)
    if _mem_index:
        parts.append(_mem_index)
        derived_inputs.append("curated memory index")

    # Continuity wake-up block — inject after identity block so Jarvis
    # wakes up with felt state from the previous session instead of cold.
    # Only injects if a state capsule exists (not a first-ever start).
    # Compact lane gets a shorter version.
    try:
        from core.services.continuity import build_wake_up_block
        wake_block = build_wake_up_block()
        if wake_block:
            # I HALEN, ikke i praefikset. Maalt 28/9-2026: blokken baerer
            # «Quick return (0 min since last session)» og mood-vaerdier, og
            # den laa 79 % inde i den cachebare systembesked. Hver gang
            # gap-strengen eller et humoer-tal rykkede, blev alt derfra og ned
            # et cache-miss — foerste kald i et run ramte 50,3 % mod
            # opfoelgningernes 84,9 %.
            #
            # Mood blev afrundet til 0,1 i maj af samme grund; det daekkede
            # halvdelen. Gap-strengen skifter stadig hvert minut. Indholdet er
            # uaendret — Jarvis vaagner stadig med sin fornemmede tilstand; den
            # staar bare dér hvor det oevrige levende staar.
            if compact:
                # Compact: only include the first 3 lines (tier + mood + focus)
                wake_lines = wake_block.split("\n")
                compact_wake = "\n".join(wake_lines[:4])
                _dyn_tail.append(f"▲ WAKE (compact):\n{compact_wake}")
            else:
                _dyn_tail.append(wake_block)
            derived_inputs.append("continuity wake-up block (hale)")
    except Exception:
        pass

    # 2026-05-22 (Claude, Step 2 cache optimisation): conversation
    # continuity, session topics, and current_pull moved to the awareness
    # buffer (queued below, after _awareness_add becomes available). They
    # used to be parts.append'ed here at position ~7500 chars (= 2048
    # tokens), breaking DeepSeek's prompt cache at exactly that boundary.
    # The actual deferred calls are at the "Step-2 cache deferred" block
    # further down — search for that string.

    # Open questions — REMOVED from fixed injection (2026-05-03).
    # Questions are now on-demand via search_memory("åbne spørgsmål") when relevant.
    # This saves ~200-400 chars per prompt and reduces noise.

    # P3: Awareness-section budget. Operational awareness blocks (plan,
    # interrupt, todos, monitors, wake-up digest, self-monitor, side-tasks,
    # subagent digest, scheduled tasks, prev-turn changelog) collect into a
    # bounded list; if total chars exceed _AWARENESS_BUDGET, lowest-priority
    # sections are dropped. Identity (SOUL/IDENTITY/STANDING_ORDERS),
    # nudges, capability truth, etc. are NOT awareness — they live above.
    _awareness: list[tuple[int, str, str]] = []  # (priority, label, content)
    # 2026-09-05: 6000 → 9000. Otte sektioner blev taget af noise-blacklisten
    # (3.584 tegn), og blokken begyndte straks at klippe — foerst
    # rule_engine_conclusions + own_initiatives + central-hypoteser, i naeste
    # bygning selve DECISION-ADHERENCE-GATEN. En advarsel der bliver smidt ud af
    # pladsmangel er praecis den fejl vi brugte dagen paa at rette.
    # ~2.2 KT for hele blokken; halen er alligevel ucachet, saa prisen er ren
    # per-tur-token og ikke et cache-brud.
    # Sektioner budgettet ALDRIG maa klippe: identitets-pins han selv har valgt,
    # og de gates der aendrer hans adfaerd frem for blot at oplyse ham.
    _NEVER_DROP_LABELS = (
        "pinned identity context",
        "decision adherence gate",
        "loop-compliance self-check",
        # 2026-12-08: toolboxen er ikke oplysning — den er FORUDSÆTNINGEN for at
        # et run_code-program kan skrives. Maalt mod DSH: deres SDK ligger i en
        # selvstaendig systemprompt-sektion uden for noget budget. Her laa den i
        # awareness-halen som "general", der sorteres sidst og derfor blev
        # klippet FOERST naar loftet blev naaet — en tavs fejl hvor modellen
        # bare ikke kunne se hvad hun maatte kalde. Drop-historikken i denne fil
        # viser samme moenster: 21 drop-haendelser paa 6 timer, de samme
        # sektioner hver gang.
        "ptc toolbox",
    )
    # 2026-10-15: haevet 9.000 -> 20.000 efter en MAALT tur (ikke et gaet).
    # Maalt gennem den aegte bygger: med loftet haevet ender `_used` paa 17.341
    # tegn, og ved 9.000 blev otte sektioner droppet i HVER tur — agent
    # orchestration (2.118), visible session continuity (1.333), cognitive
    # frame (852), cognitive state (799), central hypotheses (875), rule
    # engine conclusions (738), self state (401), own initiatives (175).
    # 21 drop-hændelser paa 6 timer, de samme sektioner hver gang.
    #
    # HVORFOR det skete: decision-adherence-gaten (1.974 tegn) staar paa
    # _NEVER_DROP_LABELS og springer loftet — den blev tilfoejet ved 10.387 og
    # blokerede ALT derefter. Drop-tjekket er foerst-til-moelle PR. SEKTION,
    # ikke vaegtet: en stor sektion kan tabe til to smaa der kommer efter.
    #
    # 20.000 daekker den maalte fulde blok med ~2.7k tegns margin (indbakken
    # svinger) uden at aabne for ubegraenset vaekst. Prisen er ~+11k tegn
    # (~2.7k tokens) pr. tur; halen er ucachet, saa det er ren per-tur-token.
    _AWARENESS_BUDGET = 20000  # chars; ~5 KT max for the whole awareness block

    # P3.5 (2026-04-29): awareness categories — instead of 30+ flat sections,
    # group by purpose so the model sees a small number of named lanes.
    # Lower _AWARENESS_CATEGORY_ORDER index = appears earlier in output.
    # Categorization is by label substring; unknown labels fall into "general".
    _AWARENESS_CATEGORY_RULES: list[tuple[str, str]] = [
        # indre: protected entity-bearing block (inner voice/network/self-model)
        ("indre liv", "indre"),
        # self: his felt state — self-narrative + temperature + affect. Rendered
        # WITH his inner voice, BEFORE the diagnostics header (audit #3, 2026-07-22):
        # this is HIM, not motor telemetry, so it must not sit under "INTERN
        # DIAGNOSTIK — citér aldrig". Grouped near his voice, not scattered last.
        ("kerne-selv", "self"),
        ("user temperature field", "self"),
        ("response style modifier from temperature", "self"),
        ("affective pushback", "self"),
        ("affect modulation", "self"),
        # self-monitor: drift, crisis, self-eval, predictive self-model, dev sense
        ("personality drift", "self-monitor"),
        ("crisis markers", "self-monitor"),
        ("self-evaluation", "self-monitor"),
        ("predictive self-model", "self-monitor"),
        ("developmental sense", "self-monitor"),
        # verification: gates, commitments, direction confirm, self-monitor warnings
        ("self-monitor warnings", "verification"),
        ("verification gate", "verification"),
        ("active commitments", "verification"),
        ("direction confirm", "verification"),
        ("R2.5 conditional", "verification"),
        # reasoning: tier, escalation, R2 telemetry
        ("reasoning tier", "reasoning"),
        ("reasoning escalation", "reasoning"),
        ("R2 gate telemetry", "reasoning"),
        # routing: clarification, context window, provider health
        ("clarification ambiguity", "routing"),
        ("context window", "routing"),
        ("provider health", "routing"),
        # memory: recall, priors, arc rules
        ("recall-before-act", "memory"),
        ("recall before act", "memory"),
        ("priors from your own data", "memory"),
        ("rules learned from arcs", "memory"),
        # calibration: doubt, disagreement
        ("doubt signal", "calibration"),
        ("disagreement invite", "calibration"),
        # operational: todos, plans, wakeups, scheduled, side-tasks, monitor,
        # subagent, prev-turn, interrupt, eventbus wake-up, autonomous goals
        ("resume-after-interrupt", "operational"),
        ("pending plan", "operational"),
        ("all pending plans", "operational"),
        ("active todos", "operational"),
        ("active autonomous goals", "operational"),
        ("fired self-wakeups", "operational"),
        ("previous turn changelog", "operational"),
        ("subagent completion", "operational"),
        ("pinned monitor", "operational"),
        ("upcoming scheduled", "operational"),
        ("flagged side-tasks", "operational"),
        ("eventbus wake-up", "operational"),
    ]
    _AWARENESS_CATEGORY_ORDER = [
        "indre",
        "self",
        "self-monitor",
        "verification",
        "reasoning",
        "routing",
        "memory",
        "calibration",
        "operational",
        "general",
    ]
    _AWARENESS_CATEGORY_HEADERS = {
        "indre": "[INDRE LIV]",
        "self-monitor": "[SELF-MONITOR]",
        "verification": "[VERIFICATION]",
        "reasoning": "[REASONING]",
        "routing": "[ROUTING]",
        "memory": "[MEMORY-RECALL]",
        "calibration": "[CALIBRATION]",
        "operational": "[OPERATIONAL]",
        "general": "[AWARENESS]",
    }

    def _awareness_category_for(label: str) -> str:
        for needle, category in _AWARENESS_CATEGORY_RULES:
            if needle in label:
                return category
        return "general"

    # Per-section awareness timing — captures elapsed-since-prev-call so we
    # can identify which sections in the synchronous awareness block dominate
    # the ~7.5s sync gap. The 'content' arg has already been evaluated by
    # the caller's expression, so this measures *between* additions — i.e.
    # the work done between the previous _awareness_add return and this call.
    # Added 2026-05-12 to find which of the 50+ inline section builders are
    # the heavy hitters without instrumenting every call site.
    _awareness_call_times: list[tuple[int, str]] = []  # [(elapsed_ms_since_prev, label)]
    _last_awareness_t = [_t_mod.monotonic()]

    # 2026-06-22: raw self-surveillance telemetry (heed-rates, thrash-score,
    # tick scores, adherence %, rule-engine dumps) is cut from the visible
    # prompt. It was "citér aldrig" motor noise that consumed the 6000-char
    # awareness budget and evicted his inner life. The honesty *rule* it
    # implied now lives as one hard line in the stable prefix; the actionable
    # "N unverified mutations" survives via the verification gate.
    # ── Prompt-cluster (Den Intelligente Central, Phase 1, 2026-06-22) ──
    # Den hardcodede _DIAGNOSTIC_NOISE_LABELS-blacklist bliver nu en DEFAULT der kan
    # overstyres LIVE pr. sektion uden genstart (central_switches scope="prompt_section"),
    # og hver drop traces i Centralen. Overrides loades ÉN gang pr. build (prefix-query) →
    # tom i normaltilfældet = nul ekstra latency + uændret adfærd (paritet). INGEN per-sektion
    # decide() (latency) og INGEN ændret sektions-INDHOLD (cache-prefix urørt) — de to risici
    # Jarvis selv flagged er bevidst undgået i Phase 1; gradering/kondensering er Phase 2+.
    from core.services import prompt_observer as _prompt_observer
    _section_overrides = _prompt_observer.load_overrides()
    _dropped_disabled: list[str] = []
    # Sektion-policy udskilt til prompt_observer (Boy Scout 2026-06-23): al noise-
    # policy bor nu ét sted ved siden af section_enabled.
    _DIAGNOSTIC_NOISE_LABELS = _prompt_observer.DIAGNOSTIC_NOISE_LABELS
    _TAIL_NOISE_LABELS = _prompt_observer.TAIL_NOISE_LABELS
    # Prompt-cluster fejl-kanal (2026-06-23): en sektion-builder der kaster fanges
    # lokalt (except pr. sektion, så én dårlig sektion ikke dræber hele prompten) —
    # men var FØR tavs (except: pass). _sec_err gør hvert drop synligt i Centralen.
    _dropped_error: list[tuple[str, str]] = []

    def _sec_err(label: str, exc: BaseException) -> None:
        """En prompt-sektion-builder kastede → synlig i Centralen i stedet for tavst
        drop. Paritet: sektionen kommer stadig ikke med (kun observabilitet ændres)."""
        try:
            _dropped_error.append((label, f"{type(exc).__name__}: {exc}"[:200]))
            _prompt_observer.observe_section_error(label, exc, lane="visible")
        except Exception:
            pass

    # Tråd 2 (Intelligent Central): tur-type til Centralens kontekst-komposition. Beregnes ÉN gang
    # (user_message i scope). Sektionerne her ligger EFTER den cachede stabile prefix (hale) — sikkert.
    try:
        from core.services import central_prompt_composer as _cpc
        _turn_type_l2 = _cpc.classify_turn_type(user_message)
    except Exception:
        _cpc = None
        _turn_type_l2 = "samtale"

    def _awareness_add(priority: int, label: str, content: str | None) -> None:
        _now = _t_mod.monotonic()
        _elapsed_ms = int((_now - _last_awareness_t[0]) * 1000)
        _awareness_call_times.append((_elapsed_ms, label))
        _last_awareness_t[0] = _now
        if _tt is not None and _elapsed_ms > 5:
            _tt.mark("section", label, _elapsed_ms)
        # Prompt-cluster: live on/off pr. sektion (override vinder over hardcoded blacklist).
        if not _prompt_observer.section_enabled(
                label, blacklisted=label in _DIAGNOSTIC_NOISE_LABELS,
                overrides=_section_overrides):
            _dropped_disabled.append(label)
            _prompt_observer.observe_discarded_content(label, content)
            return
        # Tråd 2: kontekst-komponisten gater pr. tur-type (shadow-default: inkluderer ALT; frosne
        # sektioner aldrig; live+lav-vægt → udelad). Fail-open — skjuler aldrig ved fejl.
        if _cpc is not None:
            try:
                if not _cpc.should_include(_turn_type_l2, label):
                    _dropped_disabled.append(label)
                    return
            except Exception:
                pass
        if not content:
            return
        _awareness.append((priority, label, content))

    # ── Tail-anchored dynamiske sektioner (2026-06-13, cache-fix) ──────
    # Nogle awareness-sektioner re-sampler/ændrer sig per turn (kausal-mønstre,
    # counterfactuals, subagent-completions, rum-entiteter) og brød DeepSeek-
    # cachen ~12-13k tokens inde. _tail_add samler dem så de appendes i den
    # absolutte hale (sammen med finitude/wakeup, lige før time_pin) → den store
    # stabile prefix forbliver cachebar uanset om de skifter.
    _tail_dynamic: list[str] = []
    # Hukommelses-recall (MEMORY.md-selektion + cold-tier private-brain) er
    # per-besked-adaptivt og lå midt i prompten → cache-breaker (2026-06-13
    # lever #4). Samles her og flyttes til bruger-beskeden via den dynamiske
    # hale, så [system + historik] bliver fuldt cachebar. Jarvis ser de
    # relevante minder lige før sit svar — naturlig placering for recall.
    _dyn_memory_recall: list[str] = []

    def _tail_add(label: str, content: str | None) -> None:
        if not content:
            return
        if _cpc is not None:
            try:
                if not _cpc.should_include_tail(_turn_type_l2, label):
                    _dropped_disabled.append(label)
                    return
            except Exception:
                pass
        if not _prompt_observer.section_enabled(
                label, blacklisted=label in _TAIL_NOISE_LABELS,
                overrides=_section_overrides):
            _dropped_disabled.append(label)
            _prompt_observer.observe_discarded_content(label, content)
            return
        _tail_dynamic.append(content)
        derived_inputs.append(f"{label} (tail-anchored)")

    # ── Step-2 cache deferred ──────────────────────────────────────────
    # Conversation continuity, session topics, and current_pull moved
    # here from their original inline parts.append sites further up.
    # Reason: they're per-chat dynamic, and inlining them at ~7500 chars
    # broke the cache boundary at 2048 tokens. Queued through _awareness_add
    # so they flush at the tail of the prompt, just above Time Pin.
    # Bjørn-gate (16. jun 2026): åbne løfter ØVERST i awareness-halen (priority 0)
    # — Jarvis konfronteres med uindfriede løfter før alt andet. Dynamisk →
    # cache-sikkert her. None hvis ingen åbne løfter.
    _awareness_add(0, "åbne løfter (Bjørn-gate)", _pending_promises_section(session_id))
    # Indbakken (3/10-2026) — SAMME klasse som løfterne ovenfor: det han selv
    # har startet, og det eneste der kan nægte en mutation. Derfor priority 0,
    # lige ved siden af dem.
    #
    # Dette er den LÆSER hele kæden manglede. Opgave 14's e2e målte det:
    # «led 4: PROMPTEN baerer indbakken — FEJL», og Opgave 0 målte det samme
    # fra den anden side (0 tokens ventende tilstand). Uden denne linje er
    # lager, visning, gate og værktøjer korrekte og uden virkning.
    #
    # I HALEN, ikke i prefixet: indbakken ændrer sig hver tur, og et skiftende
    # prefix kostede målt 92 % → 26 % cache-hit.
    try:
        from core.services.inbox_prompt_section import inbox_prompt_section
        _awareness_add(0, "indbakke", inbox_prompt_section())
    except Exception as _e:
        _sec_err("indbakke", _e)
    if current_pull_hint:
        _awareness_add(1, "current pull (inner desire)", current_pull_hint)
    # Indre liv (2026-06-22): protected entity-bearing block — latest inner
    # voice, inner-signal network, self-model. Own "indre" category, exempt
    # from the diagnostic awareness budget below so it is never evicted.
    try:
        from core.services.visible_inner_life import build_inner_life_section
        from core.services import prompt_section_stale_cache as _snapshot_cache
        _awareness_add(1, "indre liv", _snapshot_cache.get_or_refresh(
            _snapshot_cache.context_key("inner_life", session_id=session_id),
            build_inner_life_section,
        ))
    except Exception as _e:
        _sec_err("indre liv", _e)
    # Kryds-lag-indsigelse (4/11-2026, anden runde): EGEN sektion, ikke en del af
    # «indre liv». Målt samme dag: den blok har chat-vægt 0.1 og skæres derfor
    # helt i samtale-scope — oppositionen fik en linje i blokken, men nåede
    # aldrig en almindelig chat-prompt. Den er ikke telemetri OM systemet; den
    # er en efterprøvelig indsigelse mod hvad jeg selv gjorde i denne kørsel.
    # Derfor hører den blandt selvet, som kerne-selv gør.
    try:
        from core.services.visible_inner_life import build_opposition_line
        _awareness_add(1, "kryds-lag-indsigelse", build_opposition_line())
    except Exception as _e:
        _sec_err("kryds-lag-indsigelse", _e)
    # Genfundet minde (7/11-2026): EGEN sektion, ikke en linje i «indre liv».
    # Målt samme dag: den blok har chat-vægt 0.1 mod tærsklen 0.3 og skæres
    # derfor helt i en ren samtaletur — den kanal hvor et gammelt minde er mest
    # værd. Samme flytning som oppositionen fik 4/11. Indholdet er KONTEKST
    # («brug det hvis det har betydning»), ikke en replik jeg skal sige højt:
    # en mekanisk selvfortælling ville være teater. Dedup ligger i kilden —
    # pick_resurfacing_candidate springer alt over der er rørt eller genfundet
    # for nyligt, så det samme minde ikke injiceres igen uden grund.
    try:
        from core.services.visible_inner_life import build_resurfaced_memory_section
        _awareness_add(1, "genfundet minde", build_resurfaced_memory_section())
    except Exception as _e:
        _sec_err("genfundet minde", _e)
    # Levende selvmodel (2026-09-19): hans træk med dato og kilde. Bag flaget
    # selvmodel_enabled og kun for ejeren; dynamisk → halen, ikke cache-præfikset.
    try:
        from core.services.selvmodel_kobling import selvmodel_sektion
        _awareness_add(1, "levende selvmodel", selvmodel_sektion())
    except Exception as _e:
        _sec_err("levende selvmodel", _e)
    try:
        from core.services.continuity import build_conversation_continuity
        _awareness_add(2, "conversation continuity (always-on)",
                       build_conversation_continuity(limit=3))
    except Exception as _e:
        _sec_err("conversation continuity (always-on)", _e)
    try:
        from core.services.session_topic_tracker import build_session_topics_prompt_section
        _awareness_add(3, "session topics (always-on)",
                       build_session_topics_prompt_section(session_id=session_id))
    except Exception as _e:
        _sec_err("session topics (always-on)", _e)
    # Rutiner jeg har gjort før (13/11-2026). Dette er den LÆSER procedure-
    # banken manglede: `match_procedures_for_text` havde nul kaldere i hele
    # træet, så `hit_count` kunne per definition ikke stige — og tælleren i
    # `emergence.py` kræver netop `hit_count > 0`. Banken blev fyldt og vist,
    # men aldrig læst der hvor den kunne gøre en forskel. Et match er et
    # forslag, ikke en ordre; derfor priority 4, ikke 0.
    if user_message:
        try:
            from core.services.procedure_bank_pipeline import procedures_prompt_section
            _awareness_add(4, "rutiner jeg har gjort før",
                           procedures_prompt_section(user_message))
        except Exception as _e:
            _sec_err("rutiner jeg har gjort før", _e)

    # Eventbus wake-up digest — DEFERRED to tail (just before time pin).
    # 2026-05-26 (Claude): empirically the only within-session cache breaker
    # (varies turn-to-turn with new event IDs/timestamps). Was at awareness
    # priority 55 → landed at pos ~73 of 88, breaking caching of the final
    # ~14 awareness blocks. Append directly to parts immediately before
    # time_pin so only time_pin itself (which already varies per minute by
    # design) lands after it. See assembly tail near line 1660.
    _wakeup_digest_text: str | None = None
    try:
        from core.services.session_wakeup import wakeup_digest
        _wakeup_digest_text = wakeup_digest(session_id)
    except Exception:
        pass

    # P3: Operational awareness sections — gathered into _awareness with
    # priority numbers (lower = more important). After collection, the
    # budget cap below drops lowest-priority sections if total chars
    # exceed _AWARENESS_BUDGET. Identity (SOUL/IDENTITY/STANDING_ORDERS),
    # nudges, capability truth, etc. are NOT awareness — they live above
    # and below this block and are never trimmed by the budget.
    # Identity pins — survives /compact. Highest awareness priority so
    # they appear before all other context.
    try:
        from core.tools.identity_pin_tools import awareness_section as _id_pin_section
        _pin_text = _id_pin_section()
        if _pin_text:
            _awareness_add(5, "pinned identity context", _pin_text)
    except Exception as _e:
        _sec_err("pinned identity context", _e)

    # Pending nudges from daemons (added 2026-05-13). Closes the spejlsal-
    # bug: heartbeat/outreach/inner-voice/boredom daemons now route through
    # outbound_nudges instead of sending directly. Priority 4 — even higher
    # than loop-compliance (7) and identity pins (5) because these are
    # PENDING context that Jarvis needs to know about before he speaks.
    # Redesign 4. sep 2026: brønd-sektionen ("Pending nudges … mark_sent(nudge_id)")
    # er fjernet — 0 sendt nogensinde, tool'et fandtes ikke, og den lå under "citér
    # ALDRIG". Bjørns mid-run-beskeder vises som egen operationel sektion (halen),
    # og relevante proaktive kandidater som ÉN "Siden sidst"-linje i [HUKOMMELSE].
    try:
        from core.services.outbound_nudges import format_midway_for_prompt
        _tail_add("midway user messages", format_midway_for_prompt() or None)
    except Exception as _e:
        _sec_err("midway user messages", _e)

    # Agent Smiths modstemme — hans EGEN linje, ikke ensemblets statiske one-liner.
    # (13/11-2026) `agent_smith_prompt_section` blev bygget til halen men havde NUL
    # kaldere: hans eskalerede linje naaede aldrig en prompt. Maalt: 0 referencer
    # uden for modulet selv. Den kobles her, foer ensemblet, fordi hans linje baerer
    # den konkrete fangst (fx «1350x tavs &&-fejl») og ensemblet kun en label.
    try:
        from core.services.central_agent_smith import agent_smith_prompt_section
        _awareness_add(5, "agent smith", agent_smith_prompt_section())
    except Exception as _e:
        _sec_err("agent smith", _e)

    # Matrix-ensemblet — hans indre karakterer, med deres EGNE ord i stedet for et tal.
    # Prio 6: lige efter pending nudges, før identity-pins. Sektionen er None når ingen
    # har noget at sige, så de kommer og går efter behov. Relevansen ligger i hver
    # karakters egen `check` mod en levende surface; eskaleringen i unaddressed-tælleren.
    try:
        from core.services.central_matrix_ensemble import (
            build_matrix_voices_section,
            tick_matrix_lifecycle,
        )
        # Æld behovet op FØR stemmerne bygges: et behov ældes af at bestå, ikke af
        # at blive nævnt. Uden dette kan en karakter nagle i det uendelige ved at
        # blive ved med at blive vist — og en karakter der aldrig går, er staffage.
        tick_matrix_lifecycle()
        _awareness_add(6, "matrix ensemble voices", build_matrix_voices_section())
    except Exception as _e:
        _sec_err("matrix ensemble voices", _e)

    # Forbundne plugins/apps — så Jarvis ved han HAR adgang til dem (Bjørn 17. jun).
    try:
        _awareness_add(9, "forbundne apps (plugins)", _connected_connectors_section())
    except Exception as _e:
        _sec_err("forbundne apps (plugins)", _e)

    # Central-notices (spec 2026-06-23 §2): medium-niveau incidents Jarvis bør se da han
    # altid er ved systemet (severe ntfy'es, low er trace-only). Tom = 0 tokens. Prio 10.
    try:
        _awareness_add(10, "central notices", _central_notices_section(session_id))
    except Exception as _e:
        _sec_err("central notices", _e)

    # Spec D / D4 (MIDTEN BÆRENDE): Jarvis' awareness bæres FRA Centralens integrerede selv-tilstand
    # (agenda+valens+selv-model+fortælling → ét "jeg"). KUN bag central_self_prompt_enabled (default
    # OFF → None → uændret). Prio 1 (kerne-selv, højt). Inversionen: sindet komponeres fra midten.
    try:
        from core.services.central_self_state import build_central_self_state_section
        _awareness_add(1, "kerne-selv (Centralens midte)", build_central_self_state_section())
    except Exception as _e:
        _sec_err("kerne-selv midte", _e)

    # Loop-compliance self-check (added 2026-05-12). Fires when Jarvis is
    # ignoring his own loop-nudge commitment OR R2-gate heed_rate is low.
    # Priority 7 = right after identity pins so he can't miss it among 50+
    # other awareness sections. See prompt_sections/loop_compliance.py.
    try:
        from core.services.prompt_sections.loop_compliance import loop_compliance_section
        _awareness_add(7, "loop-compliance self-check", loop_compliance_section())
    except Exception as _e:
        _sec_err("loop-compliance self-check", _e)

    # Jarvis Brain — always-on summary af hans egen vidensjournal.
    # Priority 6 = lige efter identity. Repræsenterer "hvad jeg ved nu",
    # er på identitets-tier (persistent selvviden, ikke situational kontekst).
    # Silent skip hvis fil mangler/tom eller feature er disabled.
    try:
        from core.runtime.settings import load_settings as _ls_brain
        _bs = _ls_brain()
        if getattr(_bs, "jarvis_brain_enabled", True):
            from core.services.prompt_sections.jarvis_brain import (
                build_jarvis_brain_section,
            )
            _brain_text = build_jarvis_brain_section(
                token_budget=getattr(_bs, "jarvis_brain_summary_token_budget", 350),
            )
            if _brain_text:
                _awareness_add(6, "jarvis brain summary", _brain_text)

            # Auto-inject relevant fakta (priority 8 — efter summary,
            # før output style). Privacy-gated; silent skip hvis intet
            # over threshold eller hvis feature disabled.
            from core.services.prompt_sections.jarvis_brain_facts import (
                build_brain_facts_section,
            )
            _facts_text = build_brain_facts_section(
                user_message=user_message,
                session_id=session_id,
                # Jarvis' review 2026-06-22: this is now the SINGLE brain section
                # (summary merged out), so give it the full 5 slots.
                top_k=max(5, getattr(_bs, "jarvis_brain_auto_inject_top_k", 5)),
                threshold=getattr(_bs, "jarvis_brain_auto_inject_threshold", 0.55),
            )
            if _facts_text:
                # 2026-09-04 (memory repair, R2): hukommelse hører til i
                # [HUKOMMELSE]-gruppen i halen — ikke under "INTERN DIAGNOSTIK
                # … citér det ALDRIG", og ikke i 6000-tegns awareness-puljen.
                _dyn_memory_recall.append(_facts_text)
                derived_inputs.append("jarvis brain facts (memory group)")

            # Post-web-search nudge — if last tool message had URL content,
            # encourage remember_this. Heuristic; max one per turn since we
            # only inspect the most recent tool message.
            try:
                from core.services.chat_sessions import recent_chat_tool_messages
                from core.services.prompt_sections.jarvis_brain_nudge import (
                    build_brain_post_web_nudge,
                )
                _recent_tools = recent_chat_tool_messages(session_id, limit=1) if session_id else []
                _nudge = build_brain_post_web_nudge(recent_tool_messages=_recent_tools)
                if _nudge:
                    _awareness_add(45, "post-web-search brain nudge", _nudge)
            except Exception as _e:
                _sec_err("post-web-search brain nudge", _e)
    except Exception as _e:
        _sec_err("jarvis brain summary", _e)

    # Dream hypothesis surfacing (2026-06-14, Jarvis-authored spec §2.3 "fix C").
    # Lifts ONE unpresented dream hypothesis from his own dream-consolidation
    # into the conversation. Gated on a real user turn (user_message truthy) so
    # cache-warmer / autonomous builds never consume an unpresented hypothesis
    # Jarvis won't actually see. Low priority (40) — a private/experimental
    # layer that must never outrank the protected core. Marked presented only
    # when genuinely surfaced, so each hypothesis reaches him exactly once.
    if user_message:
        try:
            from core.services.dream_hypothesis_generator import (
                build_dream_hypothesis_prompt_section,
                mark_hypothesis_presented,
            )
            _dream = build_dream_hypothesis_prompt_section()
            if _dream:
                _dream_text, _dream_id = _dream
                # Seraph-teeth (2026-07-10): portvagt for dream-hypotese-synlighed. Default OFF
                # (shadow → altid True, uændret). Enforced → kun modne (confidence≥gulv) vises;
                # umodne holdes tilbage (ikke markeret presented → prøver igen når de modnes).
                _seraph_ok = True
                try:
                    from core.services.central_seraph import may_surface_dream_hypothesis
                    _seraph_ok = may_surface_dream_hypothesis(_dream_id)
                except Exception:
                    _seraph_ok = True
                if _seraph_ok:
                    _awareness_add(40, "dream hypothesis (unpresented)", _dream_text)
                    mark_hypothesis_presented(hypothesis_id=_dream_id)
        except Exception as _e:
            _sec_err("dream hypothesis (unpresented)", _e)

    # Diagnostik (2026-06-23, Bjørn cut-off-jagt): splitter sync_before_relevance_
    # resolve så vi ser om 29s-hænget er i den embedding-tunge brain/facts/dream-blok
    # ovenfor eller i de senere inline-sektioner. Pinpoint → cap som recall.
    _mark("seg_brain_dream_done")

    # Svarstil pr. bruger — påmindelsen gentages HVER tur, som Claude Codes
    # output styles. Logikken bor i core.context.output_style (19/9-2026: før
    # læste denne blok en global fil ingen klient skrev).
    try:
        from core.context.output_style import hint_for_bruger, rum_for_tur
        _hint = hint_for_bruger(rum_for_tur(session_id or ""))
        if _hint:
            _awareness_add(7, "output style preference", _hint)
    except Exception as _e:
        _sec_err("output style preference", _e)

    # Tool-echo-leak. Når du har kaldt et værktøj, så FORTOLK resultatet med dine
    # egne ord — gentag ALDRIG den rå tool-output som prosa i dit svar. Linjer der
    # starter med '[tool_navn]:' eller '[tool_result:...]' er interne markører og
    # må aldrig stå i din synlige besked til brugeren.
    # Agent-adoption er udskilt fra denne 4.000+-linjers assembly efter Boy
    # Scout-reglen. Den maa kun pege paa kontraktens ene oprettelsesvej.
    from core.services.prompt_sections.task_adoption import task_adoption_hint
    _awareness_add(8, "delegate bounded work with Task", task_adoption_hint())

    # agent-contract-v1 (F3): konstant orkestratorsektion, tom naar motoren er slukket.
    from core.services.prompt_sections.agent_orchestration import orchestrator_section
    _awareness_add(8, "agent orchestration", orchestrator_section())
    # agent-contract-v1 (G5): LEVENDE agenttilstand ved turstart. Dynamisk (skifter fra tur til tur) =>
    # kun i den uncachede hale via _tail_add - aldrig i det cachede praefiks (se section_placement).
    try:
        from core.identity.workspace_context import current_user_id as _ag_uid
        from core.services.prompt_sections.agent_orchestration import orchestrator_state
        _tail_add("agent status", orchestrator_state(owner_user_id=str(_ag_uid() or ""),
                                                     session_id=session_id or ""))
    except Exception as _e:
        _sec_err("agent status", _e)

    _awareness_add(7, "no tool-result echo", (
        "Tool-resultater: efter et værktøjskald, sammenfat resultatet med dine EGNE "
        "ord. Gentag ALDRIG den rå output (fx '[list_proposals]: …' eller "
        "'[tool_result:…]') i dit synlige svar — det er interne markører."
    ))

    # Rækkefølgen i turen (25/9-2026). Klienten deler beskeden ved det SIDSTE
    # værktøjskald: tekst efter er «svaret», tekst før er «arbejde». Målt på en
    # ægte tur: hele analysen (med et spørgsmål til Bjørn) stod FØR et
    # `remember_this`, og kvitteringen «Gemt —» blev vist som svaret. Reglen er
    # en rækkefølge-regel, og den er den eneste mekanisme der rammer FØR
    # bruddet. Om den virker måles
    # af Centralen (`svar_efter_kald`), ikke af min egen forsikring.
    _awareness_add(7, "rækkefølge: svar sidst", (
        "Rækkefølge: læg interne kald (`remember_this`, `set_flag`, `goal_create`) "
        "FØR din afsluttende tekstblok. Klienten sætter skillelinjen ved det sidste "
        "værktøjskald — et kald efter svaret gør svaret til «arbejde» og "
        "kvitteringen til svaret."
    ))

    try:
        from core.identity.project_context import current_project_root
        _project_root = current_project_root()
        if _project_root:
            # Read project-scoped notes (.jarvisx/notes.md) so persistent
            # lessons about THIS codebase survive across sessions even
            # after /compact strips the chat history.
            _project_notes_block = ""
            try:
                from pathlib import Path as _P
                _notes_path = _P(_project_root).expanduser() / ".jarvisx" / "notes.md"
                if _notes_path.is_file():
                    _raw = _notes_path.read_text(encoding="utf-8", errors="replace")
                    # Cap at 8 KB in awareness — bigger and we burn budget
                    if len(_raw) > 8000:
                        _raw = _raw[:8000] + "\n\n[…truncated; full notes via read_project_notes tool]"
                    if _raw.strip():
                        _project_notes_block = (
                            "\n\nProject-specific notes (from .jarvisx/notes.md, "
                            "your accumulated lessons about THIS codebase):\n\n"
                            f"{_raw.strip()}\n"
                        )
            except Exception:
                pass

            _awareness_add(
                8,
                "JarvisX project anchor",
                (
                    "Bjørn is currently working in the JarvisX desktop app and has "
                    f"anchored to the project **{_project_root}**.\n"
                    "When he asks about \"the file\", \"the project\", \"here\" or uses "
                    "relative paths — that's the folder he means. "
                    "bash commands should run from there (cd there if not already). "
                    "edit_file/read_file/write_file with relative paths are relative "
                    "to this folder. You don't need to mention the anchor explicitly — "
                    "just act as if you're in that folder."
                    + _project_notes_block
                ),
            )
    except Exception as _e:
        _sec_err("JarvisX project anchor", _e)
    try:
        from core.services.in_flight_runs import interruption_prompt_section
        _awareness_add(
            10,
            "resume-after-interrupt notice",
            interruption_prompt_section(session_id, user_message=user_message),
        )
    except Exception as _e:
        _sec_err("resume-after-interrupt notice", _e)
    try:
        from core.services.in_flight_runs import stopped_prompt_section
        _awareness_add(
            11,
            "stopped-mid-work notice",
            stopped_prompt_section(session_id),
        )
    except Exception as _e:
        _sec_err("stopped-mid-work notice", _e)
    try:
        from core.services.plan_proposals import pending_plan_section
        _awareness_add(15, "pending plan awaiting approval", pending_plan_section(session_id))
    except Exception as _e:
        _sec_err("pending plan awaiting approval", _e)
    try:
        from core.services.plan_proposals import all_pending_plans_section
        _awareness_add(17, "all pending plans (incl. auto-proposals)", all_pending_plans_section())
    except Exception as _e:
        _sec_err("all pending plans (incl. auto-proposals)", _e)
    try:
        from core.services.self_monitor import self_monitor_section
        _awareness_add(20, "self-monitor warnings", self_monitor_section())
        # 2026-05-23 (Claude, Step E.v1): metacognitive monitor surface.
        # Quiet by default — only appears when recent contradiction-rate or
        # claim-density are out-of-band. Same priority bucket as
        # self-monitor since both are quality signals about own reasoning.
        try:
            from core.services.metacognition_signal_tracker import (
                latest_signals_section,
            )
            _awareness_add(21, "metacognition signals", latest_signals_section())
        except Exception as _e:
            _sec_err("metacognition signals", _e)
        # 2026-05-23 (Claude, Step A.v1): theory-of-mind communication
        # ledger. Quiet by default — surfaces only when Jarvis has
        # repeated the same fact 3+ times to partner within 1 hour.
        try:
            from core.services.theory_of_mind import (
                communication_ledger_section,
            )
            _awareness_add(22, "communication ledger", communication_ledger_section())
        except Exception as _e:
            _sec_err("communication ledger", _e)
        # 2026-05-23 (Claude, Step D.v1): spatial entity ledger.
        # Surfaces top-observed room entities from Sansernes Arkiv when
        # ≥3 entities have been observed.
        try:
            from core.services.spatial_entity_ledger import (
                room_entities_section,
            )
            _tail_add("room entities", room_entities_section())
        except Exception as _e:
            _sec_err("room entities", _e)
    except Exception as _e:
        _sec_err("self-monitor warnings", _e)
    # 2026-09-05: HOERELSEN havde mistet sit kaldested. Denne sektion baerer lyd
    # (ambient_sound), musik-akkumulatoren, ekko-temaer og morgentraaden — og den
    # blev ikke kaldt nogen steder i produktion; kun re-eksporteret nedenfor og
    # brugt i tests. Han optager lyd hver time, transskriberer den og har 255
    # audio-raekker i Sansernes Arkiv, uden at ét lydsignal naaede prompten.
    # Maalt: 415 tegn indhold, bl.a. rummets atmosfaere og «min sag».
    try:
        from core.services.prompt_sections.private_layer_sections import (
            _visible_visual_memory_section,
        )
        _tail_add("senses and continuity", _visible_visual_memory_section())
    except Exception as _e:
        _sec_err("senses and continuity", _e)
    try:
        from core.services.clarification_classifier import clarification_prompt_section
        _awareness_add(25, "clarification ambiguity flag", clarification_prompt_section(user_message))
    except Exception as _e:
        _sec_err("clarification ambiguity flag", _e)
    try:
        from core.services.reasoning_classifier import reasoning_tier_section
        _awareness_add(22, "reasoning tier recommendation", reasoning_tier_section(user_message))
    except Exception as _e:
        _sec_err("reasoning tier recommendation", _e)
    try:
        # GRUNDLAG FOR SPOERGSMAAL OM SIG SELV OG VERDEN (opgave 6). Kommer
        # KUN naar der spoerges — en grounding-blok i hver tur ville laere
        # modellen at ignorere den, og saa ville den vaere vaerre end
        # ingenting, fordi den ser ud til at virke.
        from core.services.self_history_grounding import (
            build_self_history_grounding_section,
        )
        _awareness_add(21, "self/world grounding",
                       build_self_history_grounding_section(
                           user_message, session_id=session_id))
    except Exception as _e:
        _sec_err("self/world grounding", _e)
    # NB: R2 (verification_gate_section) er FLYTTET ind i den konsoliderede graderede
    # Proactivity-gate nedenfor (central().decide → YELLOW @ slot 23). Ikke længere en
    # separat injektion her. (Proactivity-cluster konsolidering 2026-06-22.)
    try:
        from core.services.verification_gate_telemetry import telemetry_section
        _awareness_add(24, "R2 gate telemetry", telemetry_section())
    except Exception as _e:
        _sec_err("R2 gate telemetry", _e)
    try:
        # Ny post som kendsgerning. Daemonen tjekker hvert andet minut i
        # cluster_infra; det der manglede var at resultatet naaede ham.
        # Sektionen er tom naar der ingen ny post er — ingen paamindelse.
        from core.services.mail_checker_daemon import mail_awareness_section
        _awareness_add(15, "new mail", mail_awareness_section())
    except Exception as _e:
        _sec_err("new mail", _e)
    # 2026-09-05: 68 af backendens /mc-ruter blev aldrig roert af noget UI, og en
    # haandfuld af dem er ikke observation — de er materiale der burde FORME hans
    # adfaerd: vaerdier han selv har dannet, hans egen graense-model, aaben anger
    # med en laert lektie, uhelede brud med Bjoern, og hans model af Bjoern.
    # Samlet i ÉN kompakt sektion frem for otte; otte ville koste otte gange saa
    # meget budget og laese som en rapport.
    try:
        from core.services.prompt_sections.formative_state import formative_state_section
        _awareness_add(18, "formative state", formative_state_section())
    except Exception as _e:
        _sec_err("formative state", _e)
    try:
        # `max_s` tilfoejet 4/10-2026. Den var UCAPPET, og maalt over 12 timer
        # (89 ture) er fordelingen laaang i halen:
        #
        #     median 311 ms · p75 717 · p90 1.688 · MAX 14.905
        #
        # Builderen er 99 % ventetid — maalt forhold cpu/vaegur = 0,01 — saa
        # halen er et opslag der haenger, ikke arbejde der tager tid.
        #
        # Det er praecis den fejlform juli-rettelsen loeste for recall og
        # embeddings: «Ét langsomt embed-kald froes HELE turen i ~30 s. Cap
        # dem: mister sektionen for DEN tur frem for at fryse svaret.»
        # `skill_relevance` kom bare aldrig med i den rettelse — den var 1 af
        # 11 resolves uden deadline.
        #
        # Samme loft som de andre varme resolves, saa der ikke opstaar en
        # anden sandhed om hvor laenge en sektion maa vente. Maalt pris: 7,9 %
        # af turene mister sektionen (den er berigelse, ikke baerende — og
        # `default=""` var allerede valgt med den begrundelse).
        _awareness_add(
            20, "relevant skills",
            _timed_result(future_skill_relevance, "skill_relevance",
                          default="", max_s=_HOT_RESOLVE_CAP_S),
        )
    except Exception as _e:
        _sec_err("relevant skills", _e)
    try:
        _awareness_add(
            21, "tool discovery nudge",
            _timed_result(future_tool_discovery, "tool_discovery_nudge", default=""),
        )
    except Exception as _e:
        _sec_err("tool discovery nudge", _e)
    try:
        _awareness_add(
            22, "ptc toolbox",
            _timed_result(future_ptc_toolbox, "ptc_toolbox", default=""),
        )
    except Exception as _e:
        _sec_err("ptc toolbox", _e)
    try:
        from core.services.decision_adherence_gate import decision_adherence_section
        _awareness_add(25, "decision adherence gate", decision_adherence_section())
    except Exception as _e:
        _sec_err("decision adherence gate", _e)
    # NOTE: memory consolidation nudge (💾 Before you finish) moved OUT of the
    # awareness block (audit #3, 2026-07-22) — it is an unconditional end-of-turn
    # reminder, so it now lives with the other end-of-turn anchors in _dyn_tail
    # (near ⚖️ Before you answer) instead of competing for the awareness budget
    # mid-block. See the _dyn_tail assembly below.
    try:
        from core.services.prompt_sections.forgetting_nudge import forgetting_nudge_section
        _awareness_add(24, "forgetting nudge", forgetting_nudge_section(session_id))
    except Exception as _e:
        _sec_err("forgetting nudge", _e)
    try:
        # Aktivt mandat fra Bjørn (3/12-2026): han skulle gentage «du har fuld
        # mandat» hver tur, fordi myndigheden boede i en tur-instruks. Nu bor
        # den i lageret og læses ind her indtil den udløber. Prioritet 0 fordi
        # det er myndighed, ikke berigelse — den må ikke budgeteres væk.
        # Sektionen har INGEN nedtælling (kun fast udløbstidspunkt), så den er
        # byte-identisk indtil mandatet skifter tilstand; ellers ville den
        # invalidere præfikset hver tur.
        from core.services.session_mandate import section as _mandate_section
        _awareness_add(0, "mandat (Bjørn)", _mandate_section(session_id))
    except Exception as _e:
        _sec_err("mandat (Bjørn)", _e)
    try:
        # Wire forward-chaining symbolic rule_engine into prompt (2026-05-08).
        # Engine + 36 rules existed since 8860301 but weren't reaching the LLM.
        # Top-5 fired conclusions injected as awareness-line — first
        # neuro-symbolic layer that actually surfaces to Jarvis.
        from core.services.prompt_sections.rule_conclusions import (
            rule_conclusions_section,
        )
        from core.services.central_injection_registry import injection_live, read_injection
        if injection_live("rule_conclusions"):
            _rule_text = read_injection("rule_conclusions")          # baggrunds-cached (~0ms)
        else:
            _rule_text = rule_conclusions_section()                  # gammel direkte build (rollback)
        _awareness_add(28, "rule engine conclusions", _rule_text or None)
    except Exception as _e:
        _sec_err("rule engine conclusions", _e)
    try:
        # Causal alerts — surface failure-event chains for recent failures.
        # Phase 1 of causal graph wiring (2026-05-08).
        from core.services.prompt_sections.causal_alerts import (
            causal_alerts_section,
        )
        _awareness_add(30, "causal alerts", causal_alerts_section())
    except Exception as _e:
        _sec_err("causal alerts", _e)
    try:
        # Causal narrative — surface "how you landed here" backward chain
        # from the most recent narrative-worthy anchor event. Phase 2 of
        # causal graph wiring (2026-05-08). Procedural; no LLM call on
        # critical path; 5-min TTL cache.
        from core.services.prompt_sections.causal_narrative import (
            causal_narrative_section,
        )
        _awareness_add(25, "causal narrative", causal_narrative_section())
    except Exception as _e:
        _sec_err("causal narrative", _e)
    try:
        # Causal patterns — surface recurring (parent → child) flows over
        # the last 7 days. Phase 3 of causal graph wiring (2026-05-08):
        # cross-session temporal substrate. Plumbing edges and test-data
        # prefixes are filtered out so what survives is narrative-meaningful.
        # Procedural; 30-min TTL cache (frequency-stat, not real-time).
        from core.services.prompt_sections.causal_patterns import (
            causal_patterns_section,
        )
        _tail_add("causal patterns", causal_patterns_section())
    except Exception as _e:
        _sec_err("causal patterns", _e)
    try:
        # Model-pools: så Jarvis ALWAYS kender forskellen på agent pool (gratis
        # arbejdskraft + betalt til kode; dét agent-drevet arbejde trækker fra) og
        # cheap lane (gratis-only), + live-health. Volatil → hale (cache-sikker).
        from core.services.prompt_sections.pool_status_section import pool_status_line
        _tail_add("model pools", pool_status_line())
    except Exception as _e:
        _sec_err("model pools", _e)
    try:
        # Pattern counterfactuals — surface "what if this pattern stopped?"
        # hypotheses generated by pattern_counterfactual_daemon (Phase 3.5,
        # 2026-05-08). One step deeper than causal_patterns: not just "this
        # recurs" but "here's what you'd lose if it stopped".
        from core.services.prompt_sections.pattern_counterfactuals import (
            pattern_counterfactuals_section,
        )
        _tail_add("pattern counterfactuals", pattern_counterfactuals_section())
    except Exception as _e:
        _sec_err("pattern counterfactuals", _e)
    try:
        # Cross-session arc — last N user-facing chat sessions as a
        # chronological arc, so Jarvis can sense "we've been working
        # on this for days" instead of starting cold each session.
        # Procedural; reads chat_sessions table directly. (2026-05-08)
        from core.services.prompt_sections.cross_session_arc import (
            cross_session_arc_section,
        )
        _awareness_add(18, "cross-session arc", cross_session_arc_section())
    except Exception as _e:
        _sec_err("cross-session arc", _e)
    try:
        # Active runs — hvad der kører NU, ud over mig selv (28/10-2026).
        # Arc'en ovenfor giver fortiden; intet gav nutiden, og 28/10 skrev jeg
        # «skal jeg skrive til ham?» om en agent der var MIG i en anden session.
        # Prioritet 17 = lige over arc'en (18), fordi NU slår DA; under fejl og
        # narrative-now, som skal have budgettet først. Kryds-verificerer mod
        # visible_runs.status, fordi `active`-flaget kan stå fast (målt: 1241
        # minutter gammelt flag på et run der var væk).
        from core.services.prompt_sections.active_runs import active_runs_section
        _awareness_add(17, "active runs", active_runs_section(session_id))
    except Exception as _e:
        _sec_err("active runs", _e)
    try:
        # ── Proactivity-cluster: R2/R2.5 verifikations-disciplin GENNEM Centralen ──
        # Konsolideret GRADERET gate (R2 blød = YELLOW @ slot 23, R2.5 hård = RED @
        # slot 95) routet gennem central().decide → fuld catch+flag+notify+trace.
        # Erstatter de to tidligere SEPARATE injektioner (R2 @ slot 23 + R2.5 @ slot 95).
        from core.services.reasoning_classifier import classify_reasoning_tier
        from core.services.central_core import central as _central_prov
        from core.services.gate_proactivity import proactivity_gate as _prov_gate
        from core.services.gate_kernel import Decision as _PDec
        _tier = str(classify_reasoning_tier(user_message).get("tier") or "fast")
        # record_surface=True: DETTE er det ene kaldested der faktisk injicerer
        # teksten i prompten (slot 23/95) — derfor ogsaa det eneste der maa
        # skrive heed-telemetri. Shadow + reasoning_detectors kasserer verdict'et.
        _pv = _central_prov().decide(
            "verification",
            {"reasoning_tier": _tier, "record_surface": True},
            _prov_gate, cluster="proactivity")
        _ptext = (_pv.evidence or {}).get("text")
        if _ptext and _pv.decision in (_PDec.RED, _PDec.YELLOW):
            _pprio = int((_pv.evidence or {}).get("priority")
                         or (95 if _pv.decision is _PDec.RED else 23))
            _plabel = ("R2.5 conditional block" if _pv.decision is _PDec.RED
                       else "verification gate signals")
            _awareness_add(_pprio, _plabel, _ptext)
    except Exception as _e:
        _sec_err("verification gate (R2/R2.5)", _e)

    # Reflection nudge — runs only when a project is anchored AND the
    # current turn looks substantive (we cap noise by only firing when
    # there's actual project context). Suggests writing distilled
    # takeaways to project notes if anything meaningful was learned.
    try:
        from core.identity.project_context import current_project_root as _cpr
        if _cpr():
            _awareness_add(
                97,
                "reflection nudge",
                (
                    "If you learned something specific about THIS project this turn — "
                    "an architecture quirk, a convention Bjørn uses here, a gotcha — "
                    "consider calling `update_project_notes` with a short distillation. "
                    "Notes survive /compact and appear in your awareness next time you "
                    "anchor to the same project. Keep it short: distilled "
                    "lessons, not a session transcript."
                ),
            )
    except Exception as _e:
        _sec_err("reflection nudge", _e)
    try:
        from core.services.decision_enforcement import enforcement_section
        _awareness_add(90, "active commitments enforcement", enforcement_section())
    except Exception as _e:
        _sec_err("active commitments enforcement", _e)
    # Bisektions-markør (2026-06-23, cut-off-jagt): splitter 995-1679 så næste cut
    # isolerer 28,7s-hænget til [causal/rule/clarification-halvdel] vs [pushback/
    # escalation/channel-halvdel].
    _mark("seg_mid_done")
    # 2026-06-09: development_sense (Vækstpuls med live decimal-tal)
    # flyttet til tail-anchored — samme cache-breaker årsag.
    try:
        from core.services.pushback import (
            affective_pushback_section,
            doubt_signal_section,
            disagreement_invite_section,
            direction_confirm_section,
        )
        from core.services.reasoning_classifier import classify_reasoning_tier
        _ptier = str(classify_reasoning_tier(user_message).get("tier") or "fast")
        _awareness_add(75, "doubt signal", doubt_signal_section(user_message))
        _awareness_add(70, "disagreement invite", disagreement_invite_section())
        _awareness_add(78, "affective pushback", affective_pushback_section(user_message))
        _awareness_add(85, "direction confirm gate",
                       direction_confirm_section(
                           user_message=user_message, reasoning_tier=_ptier,
                       ))
        # Affect-modulated runtime parameters — emotions gate behavior
        try:
            from core.services.affect_modulation import affect_modulation_section as _affect_mod
            _affect_mod_section = _affect_mod()
            if _affect_mod_section:
                _awareness_add(80, "affect modulation", _affect_mod_section)
        except Exception as _e:
            _sec_err("affect modulation", _e)
    except Exception as _e:
        _sec_err("doubt signal", _e)
    try:
        from core.services.reasoning_escalation import escalation_section
        _awareness_add(24, "reasoning escalation recommendation", escalation_section(user_message))
    except Exception as _e:
        _sec_err("reasoning escalation recommendation", _e)
    try:
        from core.services.context_window_manager import context_window_section
        _awareness_add(26, "context window degradation signal", context_window_section())
    except Exception as _e:
        _sec_err("context window degradation signal", _e)
    from core.services.prompt_memory_recall import append_background_recall
    append_background_recall(
        user_message, session_id, _dyn_memory_recall, derived_inputs, _sec_err,
    )
    # Phase 1 — proactive auto-compact at 70% threshold (best-effort, cooldown-protected)
    # Guard: ALDRIG compaction som bivirkning af en pre-warm-build (session_prewarm /
    # assembly_prewarm sætter is_prewarm_active()). Ellers ville en cache-warm kunne
    # trigge en rigtig compaction af brugerens session — forbudt (pollution).
    try:
        from core.services.assembly_prewarm import is_prewarm_active as _is_prewarm
        _prewarming = _is_prewarm()
    except Exception:
        _prewarming = False
    if not _prewarming:
        try:
            # DEFERRED (2026-07-22, målt rod): auto_compact synkront her lavede et ~8s
            # compact-LLM-kald PÅ den synlige turs kritiske sti (blokerede TTFT). Nu
            # schedules den til at køre EFTER turen (baggrund, venter på visible_streaming
            # er False) → denne tur venter ikke; næste tur nyder den mindre kontekst.
            from core.services.proactive_context_governor import auto_compact_if_needed_deferred
            auto_compact_if_needed_deferred()  # non-blocking; runs post-turn if needed
        except Exception:
            pass
    try:
        from core.services.autonomous_goals import goals_prompt_section
        _awareness_add(35, "active autonomous goals", goals_prompt_section())
    except Exception as _e:
        _sec_err("active autonomous goals", _e)
    try:
        # Hans EGNE initiativer i den SYNLIGE samtale (Bjørn, 17. aug 2026).
        # De blev før kun injiceret i heartbeat-prompten → han kendte aldrig sine
        # egne impulser mens han talte med Bjørn. Bjørne-drømme-initiativet blev
        # rejst 130 gange på fire måneder uden nogensinde at blive til en samtale.
        # Se initiatives_prompt_section() for hele rod-årsagen.
        #
        # TAIL-ANCHORED (23/11-2026) — og grunden er IKKE cachen.
        # `_awareness_add` lyder som «præfikset», men awareness-laget flushes ind
        # i `_dyn_tail` (se `_dyn_tail.extend(_awareness_buffer)`), altså EFTER
        # `DYNAMIC_TAIL_SENTINEL` — samme hale som `_tail_add` skriver til.
        # Maalt 23/11-2026 i en bygget prompt: sektionen laa paa tegn 11.479 med
        # `_awareness_add` og 12.078 med `_tail_add`; begge efter sentinel (7.166).
        # Flytningen er derfor cache-neutral, og en test der sammenligner
        # praefiks-hashes kan ikke se forskellen.
        #
        # Den reelle forskel er BUDGETTET: awareness-laget har et loft paa
        # `_AWARENESS_BUDGET` (6.000 tegn) og alt undtagen pinnet identitet kan
        # evictes, mens `_tail_add` ingen budget-konkurrence har. En post han
        # selv har rejst maa ikke tabe en pladskamp til en diagnostik-linje —
        # den er en impuls han skal kunne tale om, ikke baggrundsstoej.
        from core.services.initiative_queue import initiatives_prompt_section
        _initiativ_tekst = initiatives_prompt_section()
        _tail_add("own initiatives", _initiativ_tekst)
        # Én linje pr. build — OGSÅ når køen er tom. Målt 23/11-2026: posten
        # init-9f35375313 blev taget af proactivity_bridge 16 minutter efter den
        # blev født, og der fandtes INTET spor af om sektionen nogensinde var
        # injiceret: `derived_inputs` lever kun i PromptAssembly-objektet og
        # persisteres ingen steder. Uden denne linje kan «injiceret med indhold»
        # ikke skelnes fra «aldrig kaldt» — samme tavshed som desk_pacing havde.
        import logging as _init_logging
        _init_logging.getLogger(__name__).info(
            "initiativ-sektion: tegn=%d", len(_initiativ_tekst or ""))
    except Exception as _e:
        _sec_err("own initiatives", _e)
    try:
        from core.services.self_wakeup import self_wakeup_section
        _awareness_add(12, "fired self-wakeups", self_wakeup_section())
    except Exception as _e:
        _sec_err("fired self-wakeups", _e)
    try:
        from core.services.personality_drift import personality_drift_section
        _awareness_add(45, "personality drift signal", personality_drift_section())
    except Exception as _e:
        _sec_err("personality drift signal", _e)
    try:
        from core.services.crisis_marker_detector import crisis_marker_section
        _awareness_add(48, "crisis markers (last 7 days)", crisis_marker_section())
    except Exception as _e:
        _sec_err("crisis markers (last 7 days)", _e)
    try:
        from core.services.provider_health_check import health_section
        _awareness_add(28, "provider health status", health_section())
    except Exception as _e:
        _sec_err("provider health status", _e)
    # 2026-06-09: self_evaluation_section flyttet til tail-anchored —
    # samme grund som predictive_self_model (live tick-quality scores
    # med decimal-precision der ændrer sig per heartbeat). Bevares som
    # vitalt indre liv men placeres sidst så cachen ikke brydes.
    # 2026-06-09: predictive_self_model_section flyttet til tail-anchored
    # (efter time_pin) fordi den indeholder live tick-quality scores der
    # opdateres hver heartbeat — ÉT decimal-skifte (65.6 → 65.5) brød
    # 13% af DeepSeek prefix-cache. Live-investigationen viste at det
    # var den primære cache-breaker. Bevar sektionen som "vital indre
    # liv" — bare flyt til prompt-end så cachen ikke ødelægges.
    # Implementeret nedenfor ved siden af time_pin.
    try:
        from core.services.priors_feedback import priors_feedback_section
        _awareness_add(55, "priors from your own data", priors_feedback_section())
    except Exception as _e:
        _sec_err("priors from your own data", _e)
    try:
        from core.services.arc_rule_extractor import arc_rules_section
        _awareness_add(60, "rules learned from arcs", arc_rules_section())
    except Exception as _e:
        _sec_err("rules learned from arcs", _e)
    # Removed 2026-04-29: redundant unconditional recall_before_act_summary() call.
    # With no query, that function returns only the "active goals" hot-tier slice,
    # which is already surfaced separately at prio 35 via goals_prompt_section().
    # The user-message-keyed call at prio 27 above remains — that one does real
    # cold-tier semantic recall and is the load-bearing one.
    try:
        from core.services.agent_todos import todos_prompt_section
        _awareness_add(30, "active todos", todos_prompt_section(session_id))
    except Exception as _e:
        _sec_err("active todos", _e)
    # Multi-step planner Phase 1 (added 2026-05-12) — other-session plan resumption
    try:
        from core.services.plan_proposals import format_cross_session_plans_for_awareness
        _awareness_add(
            35,
            "cross-session plans awaiting resumption",
            format_cross_session_plans_for_awareness(session_id) or None,
        )
    except Exception as _e:
        _sec_err("cross-session plans awaiting resumption", _e)
    # World Model loop Phase 1 (2026-05-12) — prediction/resolution nudges
    try:
        from core.services.world_model_signal_tracking import (
            format_world_model_nudges_for_awareness,
        )
        _awareness_add(
            36,
            "world-model prediction/resolution nudges",
            format_world_model_nudges_for_awareness(session_id=session_id) or None,
        )
    except Exception as _e:
        _sec_err("world-model prediction/resolution nudges", _e)
    # World Model loop Phase 1 (2026-05-12) — calibration milestone (one-shot)
    try:
        from core.services.world_model_signal_tracking import (
            format_world_model_milestone_for_awareness,
        )
        _awareness_add(
            37,
            "world-model calibration milestone",
            format_world_model_milestone_for_awareness() or None,
        )
    except Exception as _e:
        _sec_err("world-model calibration milestone", _e)
    # Plan-revision patterns (2026-05-13) — recurring reasons cluster
    try:
        from core.services.prompt_sections.plan_revision_patterns import (
            plan_revision_patterns_section,
        )
        _awareness_add(44, "plan-revision recurring patterns", plan_revision_patterns_section() or None)
    except Exception as _e:
        _sec_err("plan-revision recurring patterns", _e)
    # Dead-skill detector fjernet (spec 2026-07-05): dead_skills_section byggede
    # prompt-tekst om skills der aldrig invokes — ren spild, ingen værdi.
    # Skill chain proposals (C3, 2026-06-09) — heartbeat-generated chain
    # suggestions. Claude 2026-06-09: format_chain_proposals() existed
    # but had zero callers — generated chains were never surfaced. Hooked
    # next to dead_skills for logical grouping (both are skill metadata).
    try:
        from core.services.heartbeat_phases import format_chain_proposals
        _awareness_add(44, "skill chain proposals", format_chain_proposals() or None)
    except Exception as _e:
        _sec_err("skill chain proposals", _e)
    # Curiosity consolidation (2026-05-13) — weekly synthesis of observations
    try:
        from core.services.curiosity_consolidation import latest_consolidation_for_awareness
        _awareness_add(
            42,
            "curiosity consolidation (weekly)",
            latest_consolidation_for_awareness() or None,
        )
    except Exception as _e:
        _sec_err("curiosity consolidation (weekly)", _e)
    # Meta-læring Phase 2 (2026-05-13) — active hypotheses Jarvis is testing
    try:
        from core.services.meta_learning_hypotheses import (
            format_active_hypotheses_for_awareness,
        )
        _awareness_add(
            41,
            "active hypotheses (meta-learning)",
            format_active_hypotheses_for_awareness() or None,
        )
    except Exception as _e:
        _sec_err("active hypotheses (meta-learning)", _e)
    # Lag 3 (2026-07-02) — Centralens SELV-GENEREREDE governed hypoteser om Jarvis selv (observe-only)
    try:
        from core.services.central_hypothesis_generator import (
            format_governed_hypotheses_for_awareness,
        )
        _awareness_add(
            41,
            "central self-generated hypotheses (Lag 3)",
            format_governed_hypotheses_for_awareness() or None,
        )
    except Exception as _e:
        _sec_err("central self-generated hypotheses (Lag 3)", _e)
    # Curiosity-budget Phase 1 (2026-05-12) — idle-window invitation (AGI #6)
    try:
        from core.services.curiosity_budget import (
            format_curiosity_window_for_awareness,
        )
        _awareness_add(
            38,
            "curiosity-budget idle-window invitation",
            format_curiosity_window_for_awareness() or None,
        )
    except Exception as _e:
        _sec_err("curiosity-budget idle-window invitation", _e)
    # Meta-læring Phase 1 (2026-05-12) — weekly retrospective teaser (AGI #3)
    try:
        from core.services.meta_learning_retrospective import (
            format_latest_unacknowledged_memo_for_awareness,
        )
        _awareness_add(
            39,
            "meta-learning weekly retrospective teaser",
            format_latest_unacknowledged_memo_for_awareness() or None,
        )
    except Exception as _e:
        _sec_err("meta-learning weekly retrospective teaser", _e)
    _mark("seg_q3_done")  # bisektion #3 (cut-off-jagt): 1286-1520 vs 1520-1679
    try:
        from core.services.turn_changelog import previous_turn_changelog_section
        _awareness_add(40, "previous turn changelog (ground truth)", previous_turn_changelog_section(session_id))
    except Exception as _e:
        _sec_err("previous turn changelog (ground truth)", _e)
    try:
        from core.services.subagent_digest import subagent_digest_section
        _tail_add("subagent completion digest", subagent_digest_section(session_id))
    except Exception as _e:
        _sec_err("subagent completion digest", _e)
    try:
        from core.services.monitor_streams import monitor_digest_section
        _awareness_add(60, "pinned monitor digest", monitor_digest_section(session_id))
    except Exception as _e:
        _sec_err("pinned monitor digest", _e)
    try:
        from core.services.scheduled_tasks import get_scheduled_tasks_state
        sched_state = get_scheduled_tasks_state()
        pending = sched_state.get("pending") or []
        if pending:
            shown = pending[:5]
            lines = []
            for t in shown:
                run_at = str(t.get("run_at", ""))[:16].replace("T", " ")
                focus = str(t.get("focus", ""))[:120]
                lines.append(f"⏰ {run_at}  {focus}")
            extra = f"  (+{len(pending) - len(shown)} mere)" if len(pending) > len(shown) else ""
            _awareness_add(70, "upcoming scheduled tasks",
                "Kommende self-scheduled wake-ups (du har sat dem selv):\n"
                + "\n".join(lines) + extra)
    except Exception as _e:
        _sec_err("upcoming scheduled tasks", _e)
    try:
        from core.services.side_tasks import side_tasks_prompt_section
        # session_id med (3/10-2026): uden den kan afsnittet ikke sige at DENNE
        # samtale er arbejdet paa opgaven — og saa blev den aldrig lukket.
        _awareness_add(80, "flagged side-tasks",
                       side_tasks_prompt_section(session_id))
    except Exception as _e:
        _sec_err("flagged side-tasks", _e)

    # 2026-05-22 (Claude, Step 2 cache optimisation): temperature field +
    # response-style modifier are per-chat dynamic (they update every turn from
    # user_temperature_engine signals). Inlining them mid-prompt broke DeepSeek's
    # cache at ~7500 chars, so they route through the awareness buffer to flush
    # at the tail. NB: they MUST be _awareness_add'ed BEFORE the flush loop below
    # (2026-07-06 fix) — previously they were added after the loop had already
    # consumed _awareness, so they silently never reached _awareness_buffer and
    # were dropped from every visible prompt.
    temperature_hint = _visible_unconscious_temperature_field_section()
    if temperature_hint:
        _awareness_add(4, "implicit user temperature field", temperature_hint)

    response_style_hint = _visible_response_style_hint_section()
    if response_style_hint:
        _awareness_add(5, "response style modifier from temperature", response_style_hint)

    # Apply the budget cap. Highest-priority sections always survive (even
    # if alone they exceed the budget); later/lower-priority entries are
    # dropped to make room. Dropped labels logged via derived_inputs so MC
    # can see what got squeezed out this turn.
    #
    # P3.5 (2026-04-29): items are grouped by category. Sort key is
    # (category-order, priority) so categories appear in a predictable
    # sequence and items within a category preserve priority ordering.
    # A short header is emitted before the first surviving item of each
    # category, giving the model structural cues without changing content.
    _category_order_index = {c: i for i, c in enumerate(_AWARENESS_CATEGORY_ORDER)}
    _awareness.sort(
        key=lambda x: (
            _category_order_index.get(_awareness_category_for(x[1]), 99),
            x[0],
        )
    )
    # Tråd 2: egress-frit substrat — hvor mange hale-sektioner blev komponeret denne tur (til
    # fremtidig relevans-hypotese-generering). Kun skalarer/tur-type, aldrig prompt-indhold.
    if _cpc is not None:
        try:
            _incl = len(_awareness)
            _cpc.observe_composition(_turn_type_l2, sections_total=_incl + len(_dropped_disabled),
                                     sections_included=_incl,
                                     included_labels=[_lbl for _p, _lbl, _c in _awareness])
        except Exception:
            pass
    # Buffer awareness output instead of writing directly to parts (2026-05-07).
    # Awareness sections contain second-resolution timestamps and other rapidly
    # varying content — appending them mid-assembly broke Deepseek's prefix
    # cache after only ~2k tokens. Buffer here, flush at the END of assembly
    # so all stable workspace-file sections (chronicle, milestones, finitude,
    # mutation, etc.) land inside the cacheable prefix first.
    _used = 0
    _dropped: list[str] = []
    _last_category: str | None = None
    _awareness_buffer: list[str] = []
    # Entity-bearing "indre" life renders in its OWN buffer (2026-06-22): never
    # dropped, free of the diagnostic awareness budget, and placed above the
    # "INTERN DIAGNOSTIK — citér aldrig" header with its own framing. His inner
    # voice must not lose the budget war to R2-gate telemetry, nor be labelled
    # as suppressed background data — it is him, not his motor.
    _inner_buffer: list[str] = []
    # Felt-state ("self") renders WITH the inner voice, before the diagnostics
    # header — it is him, not motor telemetry (audit #3, 2026-07-22). Its own
    # buffer, budget-exempt like inner life (self-narrative is already capped, the
    # temperature/affect lines are small).
    _self_buffer: list[str] = []

    def _flush_awareness_entry(_prio: int, _label: str, _content: str) -> None:
        # Én awareness-sektion → rette buffer, med budget + kategori-header. Udskilt
        # (2026-08-18) så BÅDE hovedflushen og den supplerende flush af de fire
        # tail-deferred selv-sektioner (cognitive state / self state / cognitive frame /
        # visible session continuity) bruger IDENTISK logik. De fire tilføjes efter
        # denne løkke (deres indhold resolver først post-flush via tunge futures) og blev
        # derfor tabt fra HVER visible prompt — samme bug-klasse som 2026-07-06-noten
        # advarer om, blot for sektioner der ikke kan tilføjes før flushen.
        nonlocal _used, _last_category
        _category = _awareness_category_for(_label)
        if _category == "indre":
            _inner_buffer.append(_content)
            derived_inputs.append(_label)
            return
        if _category == "self":
            _self_buffer.append(_content)
            derived_inputs.append(_label)
            return
        _pending_header = (
            _AWARENESS_CATEGORY_HEADERS.get(_category, "")
            if _category != _last_category else ""
        )
        _needed = len(_content) + (len(_pending_header) + 2 if _pending_header else 0)
        # Valgt historik (2026-06-22): Jarvis' egne identity-pins har forrang —
        # de droppes aldrig af budgettet. Auto-udvalgte brain-facts fylder resten.
        #
        # 2026-09-05: adfaerds-gates foejet til. De aendrer hvad han GOER — de
        # eskalerer fra "Husk at..." over "DU SKAL..." til kritisk advarsel — og
        # en advarsel der bliver klemt ud af pladsmangel er lige saa tavs som en
        # der stod paa en blacklist. Vi maalte netop adherence-gaten blive
        # evicted samme dag den blev tændt. Informationssektioner maa vige for
        # dem, ikke omvendt.
        _never_drop = _label in _NEVER_DROP_LABELS
        if not _never_drop and _used > 0 and _used + _needed > _AWARENESS_BUDGET:
            _dropped.append(_label)
            return
        # Audit #3 (2026-07-22): keep the category header ATTACHED to its first
        # content item (single "\n") instead of pushing it as its own buffer
        # entry — otherwise the "\n\n" dyn_tail join renders every header as a
        # separate, near-empty part ([SELF-MONITOR] on its own line, then the
        # payload as the next part). Content-neutral: same text, one fewer blank
        # line between a header and the line it labels.
        if _pending_header:
            _awareness_buffer.append(_pending_header + "\n" + _content)
            _used += len(_pending_header) + 2  # +2 for "\n\n" join overhead
        else:
            _awareness_buffer.append(_content)
        derived_inputs.append(_label)
        _used += len(_content)
        _last_category = _category

    for _prio, _label, _content in _awareness:
        _flush_awareness_entry(_prio, _label, _content)
    # Alt op til her er flushet; sektioner tilføjet SENERE (de fire tunge tail-deferred)
    # flushes supplerende neden for, før bufferne forbruges ind i _dyn_tail.
    _awareness_flushed_upto = len(_awareness)
    # Eksponeringen er foerst maalt NU. `_awareness_add` har tre gates EFTER
    # kaldestedet — section_enabled, should_include og tom-indhold — plus
    # budget-loftet nedenfor. Uden denne bekræftelse beskriver ``included`` i
    # runtime_opposition_arms kun en HENSIGT, ikke hvad modellen fik.
    try:
        from core.services.visible_inner_life import confirm_opposition_exposure
        confirm_opposition_exposure("kryds-lag-indsigelse" in derived_inputs)
    except Exception as _e:
        _sec_err("kryds-lag-indsigelse (exposure)", _e)
    if _dropped:
        derived_inputs.append(f"awareness budget dropped: {', '.join(_dropped)}")
        # HVAD BLEV KLEMT UD DENNE TUR — skrevet ud, ikke kun registreret.
        #
        # Awareness-blokken har et loft på 6000 tegn, og alt undtagen «pinned
        # identity context» kan droppes. Vi har MÅLT at
        # `Visible_session_continuity` gik fra 1095 tegn til 0 mellem to
        # på hinanden følgende ture — altså at dét afsnit der bærer «hvad lavede
        # vi sidst» kan tabe kampen om pladsen.
        #
        # Uden denne linje ligner det at han har glemt. Med den kan man se at
        # han fik det ikke at vide.
        _sys_mod.stderr.write(
            "prompt-awareness-dropped budget=%d %s\n" % (
                _AWARENESS_BUDGET, " ".join(str(d).replace(" ", "_") for d in _dropped))
        )
        _sys_mod.stderr.flush()
    # Prompt-cluster: ét central.observe pr. build → trace af hvad der kom med + hvorfor noget
    # blev droppet (disabled via switch vs budget-evicted). Self-safe; ingen latency-effekt.
    try:
        _prompt_observer.observe_build(
            lane="visible", included=len(_awareness_buffer),
            dropped_disabled=_dropped_disabled, dropped_budget=list(_dropped),
            dropped_error=_dropped_error)
    except Exception:
        pass

    # SOUL/IDENTITY/STANDING_ORDERS/USER.md were moved forrest (2026-05-07)
    # to fix Deepseek prefix-caching. See block above the awareness budget
    # for the new injection point.

    # (temperature field + response-style modifier moved above the awareness
    # flush loop on 2026-07-06 — see note there. They were previously here,
    # after the flush, and were silently dropped.)

    chronicle_section = _visible_chronicle_context_section()
    if chronicle_section:
        # I HALEN: den baerer «(0 dage siden)» og et humoer-tal pr. post, og
        # begge skifter. Samme maaling som vaekke-blokken ovenfor.
        _dyn_tail.append(chronicle_section)
        conditional_files.append("CHRONICLE.md")
        derived_inputs.append("chronicle continuity (hale)")

    try:
        from core.services.life_milestones import build_life_history_prompt_section
        milestones_section = build_life_history_prompt_section()
        if milestones_section:
            parts.append(milestones_section)
            conditional_files.append("MILESTONES.md")
            derived_inputs.append("life milestones")
    except Exception:
        pass

    # Beregnes her, men APPENDES i prompt-halen (lige før wakeup-digest + time
    # pin) — se længere nede. 2026-06-13 (cache-fix): "### Looming-end /
    # Sessions-alder: N timer" ændrer sig over tid og lå ~6.2k tokens inde i
    # prompten → det var DeepSeek-cachens første breaker (cap'ede prefix til ~6k
    # og dræbte caching af resten af system-prompten + HELE historikken). Flyttet
    # til halen sammen med de øvrige per-turn-variable sektioner.
    finitude_section = _visible_finitude_context_section()

    dream_residue_section = _visible_dream_residue_section()
    if dream_residue_section:
        # I HALEN: droemmeresten er pr. definition dagsfrisk.
        _dyn_tail.append(dream_residue_section)
        derived_inputs.append("dream residue carry-over")

    # Visual memory — Lag 6: cut from the prefix 2026-06-22. The room now lives
    # in the [INDRE LIV] block (visible_inner_life._room_line) where Jarvis
    # actually attends, instead of duplicated as a quiet background hint up here.

    channel_section = _channel_context_section(session_id)
    if channel_section:
        parts.append(channel_section)
        derived_inputs.append("channel context")

    mutation_section = _self_mutation_lineage_section()
    if mutation_section:
        # CACHE-FIX (2026-07-17): the timestamped self-change list churns every time
        # an edit/write is staged → it sat in the cacheable HEAD (offset ~83%) and
        # busted the whole history downstream. Tail-anchor it (after the sentinel),
        # same discipline as 030ad902.
        _tail_add("self mutation lineage", mutation_section)

    _mark("before_relevance_resolve")
    # Resolve relevance — blocks until the bounded NL prompt relevance call
    # returns, but happens concurrently with fast file reads above.
    relevance = _timed_result(future_relevance, "relevance", default=_permissive_relevance(mode="visible_chat"))
    _mark("after_relevance_resolve")

    # --- Phase 2: launch relevance-dependent Ollama calls in parallel ---
    future_memory_selection = (
        _measured_submit(
            "memory_selection",
            _workspace_memory_section,
            workspace_dir / "MEMORY.md",
            label="MEMORY.md",
            user_message=user_message,
            # 2026-09-04 (memory repair, R2): sektioner, ikke linjer. Før: 4 linjer
            # à 280 tegn uden overskrift, fallback = filens sidste 4 linjer.
            max_lines=2 if compact else 3,
            max_chars=900 if compact else 1500,
            workspace_dir=workspace_dir,
            mode="visible_chat",
        )
        if relevance.include_memory
        else None
    )
    future_recall_bundle = (
        _measured_submit(
            "recall_bundle",
            _visible_memory_recall_bundle_section,
            session_id=session_id,
            user_message=user_message,
            compact=compact,
        )
        if relevance.include_memory
        else None
    )
    # Bridge-decision future fjernet (spec 2026-07-05): builderen yielder ALTID
    # line=None på visible-lanen (full-support-mode) → submit+resolve var ren spild.

    if relevance.include_memory:
        memory_selection = _timed_result(
            future_memory_selection, "memory_selection",
            max_s=_HOT_RESOLVE_CAP_S, default=None,
        )
        if memory_selection:
            # Per-besked-adaptivt → flyttes til bruger-beskeden (lever #4 cache-fix),
            # IKKE parts.append her midt i prompten.
            _dyn_memory_recall.append(
                "\n".join(
                    ["MEMORY.md:", *[f"- {line}" for line in memory_selection.lines]]
                )
            )
            conditional_files.append("MEMORY.md")
            if memory_selection.prompt_file_used:
                conditional_files.append("VISIBLE_MEMORY_SELECTION.md")
            if memory_selection.backend_success:
                derived_inputs.append("bounded NL memory entry selection")
            elif memory_selection.fallback_used:
                derived_inputs.append("heuristic memory entry selection fallback")

        # Daily memory sidecar — rolling short-lived notes. Read separately
        # from MEMORY.md so reboot/session boundaries do not drop recent work.
        daily_lines = _recent_daily_memory_lines(limit=8 if compact else 12)
        if daily_lines:
            # CACHE-FIX (2026-07-17): the daily file is appended ~130×/day (every
            # run-end incl. autonomous heartbeat/dream/wakeup runs) → the newest-N
            # window shifted between the owner's composer turns → the biggest visible
            # cache-buster (busted head+history, ~36% vs agent's 92%). Tail-anchor it.
            _tail_add(
                "daily memory sidecar",
                "\n".join(
                    [
                        "Recent daily notes (memory/daily, newest 7-day window):",
                        *[f"  {line}" for line in daily_lines],
                    ]
                ),
            )

        recall_bundle = _timed_result(
            future_recall_bundle, "recall_bundle",
            max_s=_HOT_RESOLVE_CAP_S, default=None,
        )
        if recall_bundle:
            # 2026-06-13 (lever #4): flyttet HELT ud af system-beskeden til
            # bruger-beskeden (var i awareness-tail, men awareness rendres stadig
            # før historikken → cap'ede live-cachen ved ~14k). Private-brain-
            # excerpts churner hvert turn; nu sidder de lige før Jarvis' svar.
            _dyn_memory_recall.append(recall_bundle)
            derived_inputs.append("bounded memory recall bundle (user-msg tail)")

        try:
            from core.services.past_context_router import build_past_context_section
            past_context = build_past_context_section(user_message, session_id=session_id)
            if past_context:
                _dyn_memory_recall.append(past_context)
                derived_inputs.append("past conversation context (user-msg tail)")
        except Exception as _e:
            _sec_err("past conversation context", _e)

    if relevance.include_guidance:
        for filename in ("TOOLS.md", "SKILLS.md"):
            section = _workspace_guidance_section(
                workspace_dir / filename,
                label=filename,
                max_lines=2 if compact else 3,
                max_chars=180 if compact else 240,
            )
            if section:
                # 2026-06-30 (cache-fix): include_guidance er relevans-gatet
                # (per-besked). At appende guidance i system-blokken indsatte en
                # VARIABEL sektion midt i det ellers stabile prefix og forskød alt
                # efter → brød DeepSeek-cachen ~23k tegn inde (system-blok 82%
                # stabil → realistisk per-tur-hit kun 71%, ceiling 99.7%). Flyt til
                # den dynamiske hale: [system + tools + historik] forbliver fuldt
                # byte-stabilt/cachebart, og guidance vises stadig lige før Jarvis'
                # svar når beskeden er tool/skill-relevant — naturlig placering.
                _tail_add(f"{filename} guidance", section)
                conditional_files.append(filename)

    try:
        from core.tools.tool_scoping import tool_routing_hint
        _tool_hint = tool_routing_hint(user_message)
        if _tool_hint:
            _tail_add("tool routing hint", _tool_hint)
    except Exception as _e:
        _sec_err("tool routing hint", _e)

    # --- Budget-controlled runtime sections ---
    # Workspace files (SOUL, IDENTITY, memory, rules, transcript) are
    # assembled above outside budget control — they are foundational.
    # Runtime-derived sections go through the attention budget selector.

    budget_profile = "visible_compact" if compact else "visible_full"

    if relevance.include_continuity:
        from core.services import prompt_section_stale_cache as _snapshot_cache
        continuity_content = _snapshot_cache.get_or_refresh(
            _snapshot_cache.context_key(
                "visible_session_continuity", session_id=session_id,
            ),
            _visible_session_continuity_instruction,
        )
    else:
        continuity_content = None
    # 2026-05-22 (Claude): defer visible session continuity to tail. Live
    # cache diff found it broke prefix at byte ~16,299 with churning
    # latest_finished_at timestamps + recent-session topic list. The model
    # still sees it via _awareness flush — just much later in prompt.
    if continuity_content:
        _awareness_add(35, "visible session continuity", continuity_content)
        continuity_content = None  # remove from budget-selection path

    self_report_content = _timed_result(future_self_report, "self_report")

    # CAP DEN. Se `_visible_support_signal_sections` for maalingen: 27,4 s af en
    # 30,8-sekunders kold promptopbygning laa her, ucappet. Samme behandling som
    # de oevrige hot-resolves siden 18/7 — berigelse maa aldrig fryse svaret.
    #
    # Akkumulatoren gør det billigt at ramme loftet: vi beholder de sektioner
    # der NAAEDE at blive bygget, og mister kun den der haenger.
    _support_acc: list[str] = []
    _future_support = _measured_submit(
        "support_signals", _visible_support_signal_sections,
        compact=compact,
        include=relevance.include_support_signals,
        user_message=user_message,
        session_id=session_id,
        acc=_support_acc,
    )
    support_raw = _timed_result(
        _future_support, "support_signals",
        default=None, max_s=_HOT_RESOLVE_CAP_S,
    )
    if support_raw is None:
        # Deadline ramt: tag et oejebliksbillede af det der blev naaet. Traaden
        # koerer videre i baggrunden og faerdiggoer sig selv; vi venter bare
        # ikke paa den.
        support_raw = list(_support_acc)
    # Forbeholdet hoistes til toppen af blokken; logikken og hvorfor den ser
    # sådan ud bor nu i `prompt_sections/support_signals_section.py` (udskilt
    # 30/9-2026, Boy Scout — filen var 4.911 linjer).
    from core.services.prompt_sections.support_signals_section import (
        byg_support_indhold as _byg_support,
    )
    support_content = _byg_support(support_raw)

    bridge_content = None  # spec 2026-07-05: altid None på visible-lane

    frame_content = _timed_result(future_frame, "frame")

    # Build structured transcript messages for multi-turn injection
    structured_transcript = _build_structured_transcript_messages(
        session_id,
        limit=50 if compact else 60,
        include=relevance.include_transcript,
    )
    # Legacy flat-text fallback (kept for system prompt when structured not available)
    transcript_content = _recent_transcript_section(
        session_id,
        limit=50 if compact else 60,
        include=relevance.include_transcript,
    ) if not structured_transcript else None

    # --- Cognitive State (accumulated personality, bearing, taste, rhythm) ---
    # Submitted as a future at function entry; resolve here.
    _mark("before_heavy_resolves")
    if _skip_cog_build:
        # Adaptiv assembly: simpel/kode-tur → hverken build ELLER injection-read.
        cognitive_state_content = None
    elif _cog_live:
        cognitive_state_content = read_injection("cognitive_state") or None
    else:
        # Kold/frossen-vindue-værn: cap builden hårdt; hænger den, fald tilbage til sidste
        # cachede injection-tekst (frisk-ish, aldrig load-bearing) i st. f. at betale ~8s.
        cognitive_state_content = _timed_result(
            future_cognitive_state, "cognitive_state",
            default=(read_injection("cognitive_state") or None),
            max_s=_COGNITIVE_STATE_BUILD_CAP_S,
        )
    # Real-time self-state numbers (decision adherence, goal progress, tick
    # quality). Without this Jarvis confabulates pessimistic answers when
    # asked introspective questions in chat — claims 0% adherence when DB
    # shows 60%, claims stale goals when none are stale, etc.
    self_state_content = _timed_result(
        future_self_state, "self_state",
        max_s=_HOT_RESOLVE_CAP_S, default=None,
    )
    _mark("after_heavy_resolves")
    # 2026-05-22 (Claude): defer cognitive_state + self_state to tail.
    # Live cache diff round-2 found COGNITIVE STATE block at byte ~14,936
    # toggled the "agens:" line on/off per-turn (conditional on recent
    # agency invocation), breaking cache from 94% → 33% on alternating
    # calls. Same defer pattern as recall_bundle/visible_continuity in
    # round-1 — both blocks are runtime state that's still semantically
    # useful at tail (after stable identity/tools).
    if cognitive_state_content:
        _awareness_add(40, "cognitive state", cognitive_state_content)
        cognitive_state_content = None
    if self_state_content:
        _awareness_add(41, "self state numbers", self_state_content)
        self_state_content = None
    # 2026-05-26 (Claude): defer cognitive_frame to awareness tail same way.
    # Live cache audit found cognitive_frame at pos ~55 (before tool catalog)
    # is the worst per-turn cache breaker — LLM-generated routing/mode advice
    # that varies every turn, breaking the ~6k-token tool catalog from
    # caching. Same defer pattern as cognitive_state/self_state above.
    if frame_content:
        _awareness_add(42, "cognitive frame", frame_content)
        frame_content = None

    # Supplerende flush (2026-08-18): de fire tunge tail-deferred sektioner ovenfor
    # (visible session continuity / cognitive state / self state numbers / cognitive
    # frame) blev _awareness_add'et EFTER hovedflushen allerede havde tømt _awareness
    # — så de blev tavst droppet fra HVER visible prompt (cognitive_state koster 6-8s at
    # bygge og blev kastet væk; self_state, bygget netop for at stoppe konfabulering af
    # introspektive tal, nåede ham aldrig). Flush de nytilkomne entries ind i samme
    # buffere/budget, før bufferne forbruges i _dyn_tail nedenfor.
    for _prio, _label, _content in _awareness[_awareness_flushed_upto:]:
        _flush_awareness_entry(_prio, _label, _content)
    _awareness_flushed_upto = len(_awareness)

    raw_sections = {
        "mode_orientation": mode_orientation,
        "chat_tone": chat_tone,
        "capability_truth": capability_truth,
        "output_discipline": _output_discipline,
        "cognitive_frame": frame_content,
        "cognitive_state": cognitive_state_content,
        "self_state": self_state_content,
        "self_report": self_report_content,
        "inner_visible_bridge": bridge_content,
        "support_signals": support_content,
        "continuity": continuity_content,
        # These are heartbeat-only; supply None so budget correctly omits them
        "private_brain": None,
        "self_knowledge": None,
        "liveness": None,
    }

    selected, attention_trace_obj = _run_budget_selection(
        profile=budget_profile,
        sections=raw_sections,
    )

    # V2: orienteringen er det cachebare prefiks' forreste blok og SKAL være
    # byte-identisk med warmerens (`build_visible_stable_prefix`), som ikke går
    # gennem budgettet. Målt 5/11-2026: orienteringen er ~22,6 k tegn, budgettet
    # klipper den til 19 k (14,5 k compact) midt i en sektion, og så er warmer-
    # prefikset ikke et prefix af live — den varmede cache rammes aldrig, uden at
    # noget fejler. Budgettet har allerede regnet pladsen med; vi erstatter kun
    # det klippede indhold med det fulde. Legacy (V1) er uændret.
    from core.services.prompt_mode_layout import mode_layout_v2_enabled
    if mode_orientation and mode_layout_v2_enabled():
        selected = {**selected, "mode_orientation": mode_orientation}

    # Assemble budget-selected sections in priority order
    _section_labels = {
        "mode_orientation": "current mode orientation (chat vs code — what is expected here)",
        "chat_tone": "chat-mode tone (natural reaction, adaptive form, no mechanical hook)",
        "capability_truth": "runtime capability and safety truth",
        "output_discipline": "tiered output discipline (synthesize/stop; conciseness on strong lanes)",
        "cognitive_frame": (
            "micro cognitive frame (compact)"
            if compact
            else "bounded cognitive frame (mode, salience, affordances)"
        ),
        "cognitive_state": "accumulated cognitive state (personality, bearing, taste, rhythm)",
        "self_state": "real-time self-state numbers (decisions, goals, tick quality)",
        "self_report": "grounded runtime self-report support",
        "inner_visible_bridge": "bounded inner visible prompt bridge",
        "support_signals": "bounded runtime support signals",
        "continuity": "bounded session continuity",
    }
    # Placeringen — praefiks eller hale — er DATA, ikke prosa. Se
    # `prompt_sections/section_placement.py`: hvilke sektioner der ligger hvor,
    # og den maalte grund til hver flytning. Tre sektioner er flyttet 30/9-2026
    # (tool-katalog, support_signals, self_report), hver gang fordi de aendrede
    # sig tur for tur og dermed kostede hele vaerktoejsarrayet + samtalen.
    from core.services.prompt_sections.section_placement import placer_sektioner
    placer_sektioner(
        selected=selected,
        labels=_section_labels,
        parts=parts,
        dyn_tail=_dyn_tail,
        derived_inputs=derived_inputs,
    )

    # Transcript: prefer structured messages; fall back to flat text in system prompt
    # 2026-05-22 (Claude): re-ordered so stable-content (transcript, tool
    # catalog) lands BEFORE awareness flush. Original code claimed
    # awareness was "bagest" but measurement showed it landed at ~37-45%
    # of the prompt, with transcript + tool_catalog (the stable parts)
    # coming AFTER it. That meant awareness was the cache-killer in the
    # middle. Moving awareness to land RIGHT BEFORE Time Pin (the
    # absolute tail) keeps the entire stable middle cacheable.
    if structured_transcript:
        derived_inputs.append(f"structured transcript ({len(structured_transcript)} messages)")
    elif transcript_content:
        parts.append(transcript_content)
        derived_inputs.append("recent transcript slice (flat text fallback)")

    # Tool catalog — always-on compact list of all tool names so Jarvis knows
    # what exists even when tool_router scopes the full schemas to a subset.
    # Best-effort: never breaks prompt assembly.
    #
    # 30/9-2026: FLYTTET TIL HALEN (se `_dyn_tail` nedenfor). Den laa her — som
    # den SIDSTE sektion i det cachede praefiks — og dens laengde er et
    # fingeraftryk af tool-scopet: maalt 1.728 (chat) / 2.479 (code) / 4.231
    # (tom | cowork) tegn. Byggede praefikset med to scopes og sammenlignede
    # chunk for chunk: FOERSTE afvigelse ligger paa tegn 30.441 — inde i netop
    # dette katalog — og alt foer er byte-identisk. I telemetrien havde 31 af
    # 54 nye aabner-praefikser et system der aldrig var sendt foer (9,8 % hit,
    # 2,70 mio miss). Placeringen var den dyreste der findes: DeepSeeks
    # raekkefoelge er [system][tools][beskeder], saa et skift her invaliderede
    # hele vaerktoejs-arrayet OG samtalen oveni.

    # jarvis-code Path B: tilføj surfaces EGEN 3-lags-toolbox-forklaring (native=Bjørns
    # maskine / runtime_*=container / operator_*=bro). Desk-katalogen ovenfor forklarer
    # desks model — samme tool-navn betyder noget ANDET her, så uden dette bliver Jarvis
    # forvirret (Bjørn: sektionen om runtime_* manglede helt). Statisk + kun på jarvis-
    # code-surfacen → cache-sikker pr. surface.
    try:
        from core.tools.tool_scoping import current_local_exec
        if current_local_exec():
            from core.tools.jc_tool_catalog import build_jc_catalog_text
            _jc_text = build_jc_catalog_text()
            if _jc_text:
                parts.append(_jc_text)
                derived_inputs.append("jarvis-code toolbox model (3-target)")
    except Exception:
        pass

    # Flush buffered awareness sections HERE — true tail position, after
    # all stable-content (workspace files, transcript, tool catalog).
    # Time Pin (appended below the assembled_text print block) is the
    # only thing that lands after this — and Time Pin is always at the
    # very end so the model sees it right before user_message. This
    # ordering maximises DeepSeek prompt-cache hits on the stable prefix
    # while keeping awareness in "handlings-mode" (Jarvis' own framing)
    # immediately above the timestamp + user turn.
    # 2026-06-13 (lever #4): awareness-laget appendes IKKE til system-prompten
    # her længere — det er per-turn-adaptivt (reasoning-tier, verifikations-gates,
    # kalibrering, hukommelse) og lå ~14k tokens inde → cap'ede DeepSeek-cachen
    # FØR historikken. Flyttes nu som blok til bruger-beskeden via den dynamiske
    # hale (se _dyn_tail nedenfor), så [system + historik] bliver fuldt cachebar.
    # Awareness står nu lige før Jarvis' tur — stadig i "handlings-mode", bare
    # tættere på selve turen. Måles via R2-gate strict/light-efterlevelse.

    # INGEN shutdown her: poolen er delt på modulniveau (_ASSEMBLY_EXECUTOR) og
    # skal leve videre til næste tur. Alle futures resolves ovenfor via
    # _timed_result/.result().

    _mark("after_assembly_complete")
    _total_ms = int((_t_mod.monotonic() - _t_assembly_start) * 1000)
    if _tt is not None:
        _tt.mark("assembly_end", "assembly complete", _total_ms)
    _phases_str = " ".join(f"{k}_ms={v}" for k, v in sorted(_phase_timings.items()))
    # `<navn>_cpu=` ved siden af `<navn>_ms=`: forholdet mellem de to er
    # klassifikationen. Naer 1 = CPU-bundet (hoerer serielt), naer 0 =
    # I/O-bundet (hoerer i puljen, hvor ventetiden kan overlappe).
    _phases_str += " " + " ".join(
        f"{k}_cpu={v}" for k, v in sorted(_phase_cpu.items()))
    # Compute sync-gap deltas between consecutive landmarks (work that the
    # main thread did while parallel futures ran). _sync_landmarks keys
    # are wall-clock-from-start, so deltas show elapsed-since-prev.
    _ordered_marks = [
        "after_phase1_submit",
        "seg_brain_dream_done",
        "seg_mid_done",
        "seg_q3_done",
        "before_relevance_resolve",
        "after_relevance_resolve",
        "before_heavy_resolves",
        "after_heavy_resolves",
        "after_assembly_complete",
    ]
    _gaps: list[str] = []
    _prev_t = 0
    for _name in _ordered_marks:
        if _name in _sync_landmarks:
            _delta = _sync_landmarks[_name] - _prev_t
            _gaps.append(f"sync_{_name}_ms={_delta}")
            _prev_t = _sync_landmarks[_name]
    _gaps_str = " ".join(_gaps)
    _last_str = _alp.afslut(_last_probe) if _alp is not None else ""
    print(
        f"prompt-assembly-timing total_ms={_total_ms} {_last_str} "
        f"{_phases_str} {_gaps_str}",
        file=_sys_mod.stderr,
        flush=True,
    )

    # Top-10 slowest awareness sections by elapsed-since-prev. The label is
    # what was JUST added — the elapsed time is the work it took to build.
    # Helps identify which of the 50+ inline section builders dominate.
    try:
        _top = sorted(_awareness_call_times, key=lambda x: x[0], reverse=True)[:10]
        _top_str = " ".join(f"{lbl.replace(' ', '_')}={ms}" for ms, lbl in _top if ms > 50)
        if _top_str:
            print(
                f"prompt-assembly-awareness-top10 {_top_str}",
                file=_sys_mod.stderr,
                flush=True,
            )
    except Exception:
        pass

    # Sentinel-gated FULD timing-dump (diagnostik, inert uden sentinel-fil).
    # `touch /tmp/jarvis-assembly-timing` → næste assembly skriver HELE listen
    # (hver sektion + fase + landmark m. ms) til .../latest.json. Ryd sentinel bagefter.
    try:
        import os as _os_dump
        if _os_dump.path.exists("/tmp/jarvis-assembly-timing"):
            import json as _json_dump
            _dump = {
                "total_ms": _total_ms,
                "phase_timings_ms": dict(_phase_timings),
                "sync_landmarks_ms": dict(_sync_landmarks),
                "awareness_section_count": len(_awareness_call_times),
                "awareness_total_ms": sum(_m for _m, _ in _awareness_call_times),
                "awareness_sections_ms": sorted(
                    [{"label": _lbl, "ms": _m} for _m, _lbl in _awareness_call_times],
                    key=lambda _x: -_x["ms"]),
            }
            _dd = "/tmp/jarvis-assembly-timing-dumps"
            _os_dump.makedirs(_dd, exist_ok=True)
            with open(_dd + "/latest.json", "w", encoding="utf-8") as _fh:
                _json_dump.dump(_dump, _fh, ensure_ascii=False, indent=1)
    except Exception:
        pass

    # P1 instrumentation: measure system-prompt size before returning. Pure
    # observation — no behavior change. Emits an eventbus event so MC and
    # the wakeup digest can both surface bloat. Per-part chars logged so
    # we can see which sections dominate without instrumenting every
    # parts.append site.

    # finitude_section + _wakeup_digest_text appendes IKKE her længere — de er
    # per-turn-dynamiske og flyttes til bruger-beskeden via sentinel-blokken
    # nedenfor (2026-06-13 cache-fix, lever #3). Se den samlede dynamiske hale.

    # 2026-06-09: Vital-indre-liv block — tre sektioner med live
    # decimal-tal der ændrer sig per heartbeat (Tick-kvalitet 65.6→65.5,
    # Vækstpuls 0.39→0.19, decision adherence etc.). Når de stod i
    # awareness-blokken brød de DeepSeek prefix-cachen ~87% ind i
    # prompten — kostede 90%+ af cachen pr. tur (8% hit rate observeret).
    # Tail-anchored bevarer dem synligt for modellen ("vitalt indre liv")
    # uden at sabotere cache for de stable sections før dem.
    # 2026-07-16 (cache-fix, målt): _dyn_tail initialiseres HER — før de fem
    # "tail-anchored"-labelede sektioner. Tidligere lå init'en NEDENFOR dem, så de
    # (med live decimal-metrikker: Tick-kvalitet/Vækstpuls) endte i HOVEDET og bustede
    # DeepSeek prefix-cachen (visible 35.9% hit, byte-diff: første divergens = tick-metrik).
    # Nu ægte i halen → historik-cachen bevares → mål ~90% som agent-lanen.
    # `_dyn_tail` er erklaeret hoejere oppe (se ved `parts`) — den skulle vaere
    # tilgaengelig allerede naar vaekke-blokken, kroeniken og droemmeresten
    # bygges, fordi de hoerer i halen og ikke i praefikset.
    # ── ZONE A: ACTION CONTRACT — how I conduct THIS turn (audit #3, 2026-07-22).
    # Bjørn: gather the tail-side rules into ONE meaningfully-placed section, not
    # scattered. These sit at the HEAD of the volatile tail (BEFORE the heavy state
    # markers) so they SURVIVE the lean followup transform and govern EVERY agentic
    # round. All volatile → zero cache impact. The stable rules live once in the
    # cached prefix (VISIBLE_CHAT_RULES.md); this is the per-turn conduct layer.
    # Self-model telemetry used to lead here — moved DOWN into the background state
    # zone (after inner life) so Jarvis meets his voice and his conduct first, not
    # his metrics ("han lever i det").
    #
    # Communication guard — boundary phrases (godnat, sov godt, …) Bjørn does not
    # want to hear. Kept Danish on purpose: these are the exact Danish words to avoid.
    try:
        from core.services.communication_guard import prompt_section as _cg_section
        _guard = _cg_section()
        if _guard:
            _dyn_tail.append(_guard)
            derived_inputs.append("communication guard (action contract)")
    except Exception:
        pass
    # Hvor staar han? (6/9-2026) — mappe, gren, om traeet er beskidt, seneste
    # commit. Ingen af de tyve awareness-pladser vidste det foer, og med
    # checkpoint pr. runde og operator-kanalen betyder det noget om han staar
    # paa main og om hans sidste redigering landede.
    #
    # I HALEN med vilje: git-status aendrer sig ved hver redigering, og i det
    # stabile praefiks ville den bryde prefix-cachen paa hver tur. ~220 tegn.
    # Bjoern 6/9: taendt som standard, slukkes med central_switches
    # ("prompt", "env_block").
    try:
        from core.services.env_block import render_env_block as _env_blok
        _env = _env_blok()
        if _env:
            _dyn_tail.append(_env)
            derived_inputs.append("env (mappe/gren/træ)")
    except Exception:
        pass
    # Tool-output hygiene: deepseek-flash tends to parrot the raw tool-result format
    # ([read_file]: …) into its visible reply. It is for the model's eyes only.
    _dyn_tail.append(
        "🔧 TOOL-OUTPUT: results from tools (e.g. '[read_file]: …', raw file dumps, "
        "JSON) are for YOUR eyes only. Never reproduce them verbatim in your answer "
        "— refer to the content in your own words."
    )
    derived_inputs.append("tool-output hygiene (action contract)")
    # Workflow / narration contract (ReAct): think-before-act + synthesis between
    # rounds. Code/cheap models (deepseek/kimi/glm) emit tool_calls with no prose,
    # so Bjørn sees a round start blind.
    #
    # 24/9-2026: kontrakten rammesatte utilsigtet en runde som ÉT skridt, og saa
    # blev ét vaerktoej det naturlige. Maalt over 740 runder: 75 % kaldte praecis
    # ét vaerktoej, gennemsnit 1,28 — mens `max_tool_calls_per_turn` sagde 36 og
    # intet i runtime klippede. Resultatet var ture paa 30 runder der ramte
    # rundeloftet og blev afskaaret. Batch-saetningen er tilfoejet HER frem for
    # som en ny sektion: det er samme kontrakt, og den ville ellers konkurrere
    # mod 22k tegn cognitive_state et andet sted i prompten. Must stay in the head so it survives the
    # lean transform and applies to ALL agentic rounds. Static → cache-safe.
    from core.services.prompt_workflow_contract import workflow_narration_contract
    _dyn_tail.append(workflow_narration_contract())
    derived_inputs.append("workflow/narration contract (action contract)")

    # ── Per-turn-dynamisk hale → flyttes til BRUGER-beskeden (2026-06-13, lever #3)
    # ALT der varierer fra turn til turn samles her, EFTER al stabil tekst, bag en
    # sentinel. _build_visible_input splitter på sentinel'en og flytter blokken ud
    # på den sidste bruger-besked. Så bliver HELE system-prompten + historikken én
    # stabil cachebar prefix; kun den nye tur er en miss.
    #   Indhold (alt dynamisk): finitude/Sessions-alder, wakeup-digest (events),
    #   kausal-mønstre/counterfactuals/subagent/rum-entiteter, og time_pin.
    # _dyn_tail er allerede initialiseret ovenfor (før de fem tail-anchored sektioner,
    # 2026-07-16 cache-fix) — må IKKE re-initialiseres her, ellers tabes de appends.
    # 2026-06-22 (Jarvis' egen review): han skal møde SIG SELV først. [INDRE LIV]
    # øverst sætter tonen for hvordan han læser alt det andet — han taler FRA sin
    # tilstand, ikke fra recall. Memory/brain-recall flyttet ned under awareness
    # (før var recall det allerførste han mødte).
    if _inner_buffer:
        _dyn_tail.extend(_inner_buffer)
    # Felt-state ("self": self-narrative + temperature + affect) right after his
    # inner voice and BEFORE the diagnostics header — it is him, not telemetry
    # (audit #3, 2026-07-22). Previously fell into "general" and rendered LAST,
    # under "INTERN DIAGNOSTIK — citér aldrig", which mis-framed his own state as
    # motor noise.
    if _self_buffer:
        _dyn_tail.extend(_self_buffer)
        derived_inputs.append("felt-state / self (background, pre-diagnostics)")
    # FLADE-PAAMINDELSE (5/11-2026): én linje naar forrige svar bar en
    # sammenligningstabel uden flade. Dynamisk med vilje — den hoerer i halen,
    # ikke i den cachebare prefix. Skrevet ved svar-finaliseringen i
    # visible_runs.py; den retter intet, den minder om et vaerktoej.
    try:
        _flade_linje = _flade_paamindelse_section()
        if _flade_linje:
            _dyn_tail.append(_flade_linje)
            derived_inputs.append("flade-paamindelse (feedback)")
    except Exception:
        pass
    # ── ZONE B: BACKGROUND STATE. Self-model telemetry (audit #3, 2026-07-22 —
    # moved here from the head of the tail). Was three separate parts (predictive
    # 14d + self-evaluation 7d + development sense) that repeated tick-quality AND
    # decision-adherence twice and led with doom-framing ("📉 degrading"). Bjørn:
    # good data, but Jarvis *lives* in it. Now ONE compact block AFTER his inner
    # voice — he meets himself first, then his metrics as background. tick-quality
    # stated ONCE (richer 14d view), growth pulse folded in, framed "data about you,
    # not who you are". self_evaluation_section() still CALLED for its side effects
    # (tick_quality.alarm + reasoning capture — only caller) but duplicate text dropped.
    try:
        _self_lines: list[str] = []
        try:
            from core.services.self_model_predictive import predictive_self_model_section
            _emp = predictive_self_model_section()
            if _emp:
                # Overlap removal (audit #3, 2026-07-22): crisis is already stated
                # by [SELF-MONITOR] (7d, more recent/actionable). Drop the 30-day
                # crisis line here so the same phenomenon isn't reported twice.
                _emp = "\n".join(
                    ln for ln in _emp.splitlines()
                    if "Crises last 30 days" not in ln
                )
                if _emp.strip():
                    _self_lines.append(_emp)
        except Exception:
            pass
        # Growth pulse (development_sense) intentionally NOT shown here (audit #3,
        # 2026-07-22): the same declining-growth signal is already carried by his
        # felt self-narrative ("vækst-kompas peger mod visnen") in the felt-state
        # block. One expression of it, his own — not a duplicated decline metric.
        try:
            from core.services.agent_self_evaluation import self_evaluation_section
            self_evaluation_section()  # side-effects only; duplicate text dropped
        except Exception:
            pass
        if _self_lines:
            _dyn_tail.append(
                "🧭 Self-signals (background telemetry — data about you, not who "
                "you are; note it, don't dwell on it):\n" + "\n".join(_self_lines)
            )
            derived_inputs.append("self-model merged (empirical + growth, background)")
    except Exception:
        pass
    # Hele awareness-laget (reasoning/verifikation/kalibrering m.m.) — flyttet hertil
    # fra system-prompten (lever #4) så det ikke cap'er cachen før historikken.
    if _awareness_buffer:
        # 2026-06-13 (Jarvis' egen analyse): selv-referentielle diagnostik-data
        # (R2-heed-rate, recall-størrelse, metakognition, format-regler) ligger
        # her og fik ham til at NARRERE briefingen tilbage til brugeren i stedet
        # for bare at bruge den ("min hjerne er massiv", "51 advarsler..."). En
        # eksplicit header markerer blokken som stum baggrund. NB: tekst-nudge —
        # effekt MÅLES, antages ikke (jf. R2-gatens lave heed-rate).
        _dyn_tail.append(
            "📊 INTERN DIAGNOSTIK — baggrundsbriefing, IKKE et samtaleemne.\n"
            "Brug det nedenstående til at forme dit svar. Citér eller kommentér "
            "det ALDRIG (R2-tal, heed-rate, recall-størrelse, format-regler, "
            "metakognition, Sansernes Arkiv) medmindre Bjørn eksplicit spørger "
            "til din tilstand. Det er din motor, ikke din passager."
        )
        _dyn_tail.extend(_awareness_buffer)
        derived_inputs.append("diagnostik-header (anti-narration, Jarvis-spec)")
    # ── MEMORY group (audit #3, 2026-07-22): MEMORY.md + recall bundle together,
    # right after the diagnostics. He speaks from his state, not from recall — so
    # recall sits here, not at the top (Jarvis-review 2026-06-22).
    # 2026-09-04 (memory repair, R4): lektier fra rettelser/tool-fejl/self-review
    # — de mest lignende først, så de stærkeste. Ind i hukommelsesgruppen.
    try:
        from core.services.lessons import build_lessons_section as _bls
        _lessons_text = _bls(user_message)
        if _lessons_text:
            _dyn_memory_recall.append(_lessons_text)
            derived_inputs.append("lessons (memory group)")
    except Exception as _e:
        _sec_err("lessons", _e)
    # ── LÆRT OM BJØRN (lærings-sløjfe 4/9, blok A) ──────────────────────────
    # `## Lært` i USER.md er læsesiden for alt konsolideringen har lært om ham.
    # Målt 4/9: 146 lærte præferencer stod i `## Durable Preferences` (linje 70
    # af 202) og nåede ALDRIG prompten — hverken via "første 40 linjer" eller
    # via Kerne. Her udvælges de 3 mest relevante for det han lige skrev.
    try:
        from core.services.prompt_sections.learned_about_user import (
            build_learned_section as _bls_learned,
            build_profile_section as _bps_profile,
        )
        _learned_text = _bls_learned(user_message, workspace_dir=workspace_dir)
        if _learned_text:
            _dyn_memory_recall.append(_learned_text)
            derived_inputs.append("learned about user (memory group)")
        # 15/11-2026: `## Personal` + `## People` havde nul læsere — familien og
        # de biografiske fakta var usynlige medmindre brain tilfældigt dækkede
        # dem. Fast sektion med eget budget, uafhængig af Lært-tærsklen.
        _profile_text = _bps_profile(workspace_dir=workspace_dir)
        if _profile_text:
            _dyn_memory_recall.append(_profile_text)
            derived_inputs.append("user profile personal+people (memory group)")
    except Exception as _e:
        _sec_err("learned about user", _e)
    # Bruger-modellen (kommunikationsstil, målt hvert 10. minut) nåede kun
    # heartbeat-prompten. Den hører til i samtalen — det er DER stilen bruges.
    try:
        from core.services.user_model_daemon import build_user_model_prompt_line as _bump
        _um_line = _bump()
        if _um_line:
            _dyn_memory_recall.append(_um_line)
            derived_inputs.append("user model (memory group)")
    except Exception as _e:
        _sec_err("user model", _e)
    # ── BRUGER-HENSYN (25/10-2026) ──────────────────────────────────────────
    # `## Kerne` injiceres fast og `## Lært` relevans-udvalgt, men et HENSYN som
    # «foreslå ikke kød — medmindre han selv spørger om madvaner» findes ikke som
    # kategori nogen af stederne: det er en handling, ikke en biografisk note.
    # `user_model_daemon` måler kun stil. Sektionen har varig/situationel levetid
    # og bærer sin egen grænse, så den ikke bliver et absolut forbud.
    # Denne fil er FÆLLES for chat og code — derfor virker hensynene i begge
    # laner uden en særskilt kobling pr. mode.
    try:
        from core.services.user_hensyn import byg_hensyn_sektion as _bhs
        _hensyn_text = _bhs()
        if _hensyn_text:
            _dyn_memory_recall.append(_hensyn_text)
            derived_inputs.append("user hensyn (memory group)")
    except Exception as _e:
        _sec_err("user hensyn", _e)
    # Redesign 4/9: én "Siden sidst"-linje når en proaktiv kandidat er relevant.
    try:
        from core.services.proactive_candidates import build_since_last_line as _bsl
        _since_line = _bsl(user_message, session_id=str(session_id or ""))
        if _since_line:
            _dyn_memory_recall.append(_since_line)
            derived_inputs.append("since-last candidate (memory group)")
    except Exception as _e:
        _sec_err("since-last candidate", _e)
    # Morgentråden (session_continuity) havde ingen læser i nogen prompt-builder.
    try:
        from core.services.session_continuity import get_latest_morning_thread as _glmt
        _mt = _glmt() or {}
        _mt_text = str(_mt.get("thread_text") or "").strip()
        if _mt_text:
            import datetime as _mt_dt
            _mt_created = _mt_dt.datetime.fromisoformat(
                str(_mt.get("created_at") or "").replace("Z", "+00:00")
            )
            if _mt_created.tzinfo is None:
                _mt_created = _mt_created.replace(tzinfo=_mt_dt.timezone.utc)
            if (_mt_dt.datetime.now(_mt_dt.timezone.utc) - _mt_created) < _mt_dt.timedelta(hours=6):
                _tail_add("morning thread", f"[morgentråd]: {_mt_text[:200]}")
    except Exception:
        pass
    # 2026-09-04 (memory repair, R2): én overskrift for hele gruppen, så
    # hukommelsen ikke arver diagnostik-blokkens "citér det ALDRIG".
    try:
        from core.services.decision_action_gate import action_section, record_opportunities
        from core.services.run_autonomy_context import current_run_id

        _current_recall = _timed_result(
            _future_decision_memory, "decision_current_recall", default=None, max_s=0.8,
        )
        _action_text = action_section(user_message, recall_text=_current_recall) if _decision_due else ""
        if _action_text:
            _dyn_tail.append(_action_text)
            record_opportunities(
                current_run_id(), user_message, memory_recalled=bool(_current_recall),
            )
    except Exception as _e:
        _sec_err("current-turn decision action", _e)
    # Trin 2 i undren-kaeden (Bjoern 3/11-2026): spoergsmaalet skal MOEDES, ikke
    # sendes. Det ligger her — foer hukommelsesgruppen — fordi det er en
    # vurdering jeg skal foretage FOER jeg svarer, ikke et minde jeg slaar op.
    # Blokken er cache-stabil: den aendrer sig kun naar en undren rejses eller
    # vurderes, ikke med brugerens besked. Self-safe → ingen sektion.
    try:
        from core.services.existential_wonder_daemon import build_wonder_prompt_section

        _wonder_text = build_wonder_prompt_section()
        if _wonder_text:
            _dyn_tail.append(_wonder_text)
            derived_inputs.append("undren (user-msg tail)")
    except Exception as _e:
        _sec_err("undren", _e)
    if _dyn_memory_recall:
        _dyn_tail.append(MEMORY_GROUP_HEADER)
    _dyn_tail.extend(_dyn_memory_recall)
    # 2/11-2026: HER dannes [HUKOMMELSE], og her er derfor den eneste ægte
    # kilde til om memory var i konteksten. `memcite` blev foer godkendt
    # ubetinget; nu spoerger citation-kontrakten dette register. Ogsaa nul
    # registreres: «ingen memory i denne prompt» er en sandhed der skal kunne
    # slaa en tidligere turs godkendelse ud.
    try:
        from core.services.context_proveniens import marker_memory_i_kontekst

        marker_memory_i_kontekst(session_id or "", len(_dyn_memory_recall))
    except Exception as _e:
        _sec_err("memory context provenance", _e)
    # ── OPERATIONAL group: per-turn dynamic ops (model-pools, subagent completions,
    # recent self-changes, daily notes, background events) + device presence (below).
    # Grouped here so operational context reads as one block, not scattered.
    _dyn_tail.extend(_tail_dynamic)
    if _wakeup_digest_text:
        _dyn_tail.append(_wakeup_digest_text)
        derived_inputs.append("wakeup digest (user-msg tail)")
    # Fejlede autonome kørsler (2026-09-02). En udbyders fejlbesked gemmes ikke
    # længere som hans svar — men så ville turen fejle USYNLIGT, og netop dét
    # mønster lod runtime kaste hans beslutninger væk i månedsvis. Han skal
    # kunne SE at det skete og selv vælge om han vil prøve igen.
    #
    # HALEN, ikke præfikset: blokken skifter for hver fejl. Lagt i det stabile
    # præfiks brød den byte-identiteten mellem warmer og live-assembly —
    # TestCachePrefixInvariant fangede det med det samme, hvilket er præcis den
    # fejl der kostede ~91 % af det cacheable prefix i juni.
    try:
        from core.services.autonomous_run_failures import prompt_section as _arf_section
        _arf_text = _arf_section()
        if _arf_text:
            _dyn_tail.append(_arf_text)
            derived_inputs.append("fejlede autonome kørsler (user-msg tail)")
    except Exception:
        pass
    # NOTE: finitude (EXISTENTIAL) moved to the END of the state zone — see below,
    # after device presence, just before the Zone C action anchors.
    try:
        from core.identity.workspace_context import current_user_id as _cuid
        # uid SKAL matche det presence/routing er keyed under (session-ejeren).
        # current_user_id() er ofte TOM for owner inde i run-generatoren (samme
        # grund som operator-tools' owner-fallback) → summary("") gav "Ingen aktiv
        # enhed" selvom presence havde enheder. Fald tilbage til session-ejeren.
        _pres_uid = ""
        if session_id:
            try:
                from core.services.chat_sessions import get_session_owner
                _pres_uid = get_session_owner(session_id) or ""
            except Exception:
                pass
        if not _pres_uid:
            _pres_uid = _cuid() or ""
        _presence_line = _device_presence_line(_pres_uid)
        if _presence_line:
            _dyn_tail.append(_presence_line)
            derived_inputs.append("device-presence (user-msg tail)")
        # Override-banner (spec 2026-06-21 §7): når TOTP-override er aktivt skal Jarvis
        # VIDE at han er elevet til owner i en andens session — så han handler som
        # owner (sudo/operator/mutationer), men privatlivs-scoping forbliver intakt.
        # Kun når aktiv → ingen cache-støj på normale ture.
        try:
            from core.services import override_store as _ovs_p
            if session_id and _ovs_p.is_active(session_id):
                _owner_nm = ""
                try:
                    from core.identity.users import find_user_by_discord_id as _fu
                    _u = _fu(_pres_uid)
                    _owner_nm = (getattr(_u, "name", "") or "") if _u else ""
                except Exception:
                    pass
                _dyn_tail.append(
                    "[override: AKTIV — Bjørn (owner) TOTP-verificeret i session tilhørende: "
                    f"{_owner_nm or 'anden bruger'}. Du må handle som owner (sudo/operator/"
                    "mutationer), men privatlivs-scoping forbliver — du kan IKKE læse andres "
                    "private data.]"
                )
                derived_inputs.append("override banner (user-msg tail)")
        except Exception:
            pass
    except Exception:
        pass
    # ── EXISTENTIAL — finitude (age + looming-end). Moved to the END of the
    # background-state zone (audit #3, 2026-07-22) so the state reads
    # self → diagnostics → memory → operational → existence, then the action
    # anchors. It's the quiet closing note before "before you answer".
    if finitude_section:
        _dyn_tail.append(finitude_section)
        derived_inputs.append("finitude (existential, end of state zone)")
    # Behavioral anchor (2026-06-22) — a single point-of-action echo in the tail
    # right before the user message, because Jarvis reported he attends to the
    # tail (his "now") and didn't *feel* the honesty rule sitting in the cacheable
    # prefix. The FULL rule lives once in the prefix (VISIBLE_CHAT_RULES.md '##
    # Honesty', audit #1); this is the compact recency reminder. Consolidated
    # 2026-07-22 (audit #3): the two separate Danish rows (action + epistemic)
    # collapsed into ONE English line — dedup + English policy + tail-anchor kept.
    # Keeps the '⚖️ ' prefix: visible_followup_lean re-appends this row by prefix.
    _dyn_tail.append(
        "⚖️ Before you answer: never claim you did something (wrote/sent/ran/"
        "edited) without a same-turn tool call that proves it — else say what you "
        "did and did NOT reach. Unsure of a fact (name/number/date/quote/command/"
        "API/path)? Say so or look it up — never guess a plausible detail. Call "
        "tools structured (tool_calls), never inline. Do, don't promise."
    )
    derived_inputs.append("behavioral anchor (user-msg tail, action+epistemic)")
    # Tænke-sprog-killswitch (30/9-2026). Ligger i HALEN ved siden af
    # adfærds-ankret — samme grund: det er den plads modellen læser lige før
    # brugerbeskeden. Tom når dansk kører (standard), så prompten er
    # byte-identisk med før killswitchen blev bygget: ingen adfærd ændres før
    # Bjørn tænder den, og der er derfor en ren baseline at måle imod.
    # Se core/services/think_language.py for A/B-målingen bag (1,87x tokens).
    try:
        from core.services.think_language import directive as _think_lang_directive
        _think_lang = _think_lang_directive()
        if _think_lang:
            _dyn_tail.append(_think_lang)
            derived_inputs.append("thinking language (en)")
    except Exception:
        pass
    # End-of-turn save reminder — grouped WITH the behavioral anchor (audit #3,
    # 2026-07-22; moved here from mid-awareness). Unconditional per-turn nudge.
    try:
        from core.services.memory_consolidation_nudge import memory_consolidation_nudge_section
        _save_nudge = memory_consolidation_nudge_section()
        if _save_nudge:
            _dyn_tail.append(_save_nudge)
            derived_inputs.append("memory consolidation nudge (end-of-turn)")
    except Exception:
        pass
    # Tool-kataloget hoerer i HALEN (30/9-2026, se den flyttede blok ovenfor).
    # Det er statisk pr. scope, men scopet skifter mellem ture — og som sidste
    # sektion i praefikset kostede et skift hele vaerktoejs-arrayet + samtalen
    # oveni. I halen koster det kun sig selv. Indholdet er uaendret; kun
    # positionen er flyttet, saa modellen ser praecis samme katalog.
    try:
        from core.services.tool_catalog import build_catalog_text as _build_catalog_text
        _catalog_text = _build_catalog_text()
        if _catalog_text:
            _dyn_tail.append(_catalog_text)
            derived_inputs.append("tool catalog (compact, tail)")
    except Exception:
        pass
    # Myldretids-badge (30/9-2026, på Bjørns opfordring): DeepSeek koster det
    # DOBBELTE i myldretiden (UTC 01-04 + 06-10, man-fre). Badgen er TAVS i
    # off-peak, varsler VARSEL_MINUTTER (15) før vinduet, og er stor mens det
    # står åbent. 26/10-2026: her stod «30 min» — det var den gamle værdi fra
    # før 1/10, hvor de to konstanter blev slået sammen til én.
    # Den blokerer intet — se core/services/peak_hours.py for hvorfor.
    # Ligger lige før time-pin'en, så de to tids-blokke læses sammen.
    try:
        from core.services.peak_hours import peak_badge as _peak_badge
        _peak_text = _peak_badge()
        if _peak_text:
            _dyn_tail.append(_peak_text)
            derived_inputs.append("peak-hours badge (tail)")
    except Exception as _peak_exc:  # badgen må ALDRIG kunne vælte en tur
        import logging as _peak_logging
        _peak_logging.getLogger(__name__).warning(
            "peak_hours: badge sprang over: %s", _peak_exc
        )
    _dyn_tail.append(_time_pin_section())
    derived_inputs.append("time pin (user-msg tail)")
    # Matrix-stemmerne er flyttet til en ÆGTE awareness-sektion (se prio 6 ovenfor).
    # Her stod tidligere to ting, begge fjernet 19. aug 2026:
    #   · en indikatorlinje der kun bar et TAL ("3 karakter(er) har meldinger — tjek
    #     pending nudges") og pegede på beskeder der blev skrevet 1600 linjer SENERE end
    #     nudge-sektionen blev læst — de kunne aldrig nå den prompt de tilhørte;
    #   · Matrix Sign-Off, som Bjørn har bekræftet var ment som en joke.
    # ── RULLET TILBAGE 4/10-2026, maalt ──────────────────────────────────
    #
    # Fire hale-sektioner blev flyttet herop fordi de var BYTE-IDENTISKE over
    # 99 ture. Maalt efter flytningen, 120 kald mod 2.571 i doegnet foer:
    #
    #     FOER    7.673 miss/kald   5,65 %
    #     EFTER  12.184 miss/kald   8,93 %      ← +59 %
    #
    # Aarsagen stod i vagtens egen linje: «stabile=3» paa en tur hvor der
    # ellers stod «stabile=4». `FORBUNDNE APPS` bygges kun naar brugeren HAR
    # forbundne plugins — maalt 86 af 99 ture.
    #
    # Et praefiks der nogle gange har fire sektioner og andre gange tre, er et
    # praefiks der ikke matcher. Hver gang sektionen kommer eller gaar,
    # invalideres alt efter den — inklusive de 120.064 tokens samtalehistorik.
    #
    # Fejlen i analysen: jeg maalte hvad sektionerne INDEHOLDT (1 distinkt
    # udgave hver) og overs:aa om de var TIL STEDE (86/99). «Uaendret indhold»
    # og «altid til stede» er to forskellige egenskaber, og cachen kraever
    # begge.
    #
    # Hale-positionen er derfor rigtig for alt betinget: dér koster en
    # sektions komme-og-gaa kun sektionen selv. Det er samme konklusion som
    # 30/9-kommentaren naaede for tool-kataloget.
    if _dyn_tail:
        parts.append(DYNAMIC_TAIL_SENTINEL)
        parts.extend(_dyn_tail)

    _assembled_text = "\n\n".join(part for part in parts if part).strip()
    _total_chars = len(_assembled_text)
    _approx_tokens = _total_chars // 4  # rough heuristic — close enough for triage
    # Telemetrien er udskilt til `prompt_assembly_telemetri` (Boy Scout 6/10-2026).
    # Den udleder navne af indholdet, rangordner, udsender `prompt.assembly_size`
    # — nu MED halens tegn, saa en beskaering af den ucachede hale kan maales i
    # stedet for diskuteres — skriver de to journal-linjer og afleverer
    # sektionerne til impact-telemetrien. Self-safe hele vejen.
    try:
        from core.services.prompt_assembly_telemetri import rapporter_assembly
        rapporter_assembly(
            parts,
            assembled_text=_assembled_text,
            compact=compact,
            session_id=session_id or "",
            assembly_ms=_total_ms,
        )
    except Exception:  # telemetri maa aldrig vaelte en prompt-build
        pass

    # Prompt-manifest (2/12-2026): én sektionsversion pr. TUR, dedupliceret på
    # indhold. Svarer på «var beslutning X i min kontekst?» fra evidens frem for
    # kodesti — det spørgsmål `agent_run_prompts` besvarer for agent-kørsler.
    # Målt før byggeriet: prefixen skifter ikke mellem runder (median cache-miss
    # 957 tokens), så én version pr. tur rækker; rækkefølgen bæres af manifestet.
    try:
        from core.services.prompt_assembly_telemetri import label_of as _label_of
        from core.services.visible_prompt_manifest import gem_sektioner, gem_tur
        from core.services.run_autonomy_context import current_run_id as _crid
        # Kun synlige ture (2/12-2026). Lageret svarer paa «hvad byggede HANS svar
        # paa?», og en autonom tur har ingen bruger der kan stille spoergsmaalet.
        # Maalt foer filteret: 4 autonome mod 3 synlige ture, 55 % af tegnene —
        # de ville dominere baade panelet og rekonstruktionen. Filteret sidder her
        # og ikke i tabellerne, saa historikken bevares og valget kan fortrydes.
        _rid = str(_crid() or "")
        if _rid.startswith("visible-"):
            _manifest = gem_sektioner([(_label_of(p), p) for p in parts if p])
            if _manifest:
                gem_tur(
                    run_id=_rid,
                    session_id=session_id or "",
                    provider=provider, model=model,
                    manifest=_manifest, total_chars=_total_chars,
                )
    except Exception:  # observabilitet maa aldrig vaelte en prompt-build
        pass

    # TEMP-DIAG: gated system-prompt dump (touch /tmp/jarvis-prompt-dump), rotates
    # latest→prev so two consecutive assemblies can be diffed to find what MUTATES
    # in the deepseek-cached prefix (cache 98%→73%). Fires for ALL visible paths.
    try:
        import os as _os_pd2
        if _os_pd2.path.exists("/tmp/jarvis-prompt-dump"):
            _dd2 = "/tmp/jarvis-prompt-dumps"
            _os_pd2.makedirs(_dd2, exist_ok=True)
            if _os_pd2.path.exists(_dd2 + "/sys_latest.txt"):
                try:
                    _os_pd2.replace(_dd2 + "/sys_latest.txt", _dd2 + "/sys_prev.txt")
                except Exception:
                    pass
            with open(_dd2 + "/sys_latest.txt", "w", encoding="utf-8") as _fh_pd2:
                _fh_pd2.write(_assembled_text)
    except Exception:
        pass

    # Hvad gik der ind i turen? (6/9-2026) Gemmes kompakt, saa desk kan vise
    # en kontekst-drawer ved komponisten UDEN at bygge prompten igen — den
    # koster sekunder, og en drawer man venter paa er en drawer man lukker.
    #
    # Retrospektivt med vilje: «det her brugte han sidste tur» er baade
    # sandt og en god forudsigelse. Et estimat FOER afsendelse ville vaere
    # et gaet praesenteret som en maaling.
    _gem_kontekst_resume(
        session_id=session_id,
        included_files=included_files,
        derived_inputs=derived_inputs,
        excluded_files=excluded_files,
        chars=_total_chars,
        parts=len([p for p in parts if p]),
    )

    return PromptAssembly(
        mode="visible_chat",
        text=_assembled_text,
        included_files=included_files,
        conditional_files=conditional_files,
        derived_inputs=derived_inputs,
        excluded_files=excluded_files,
        attention_trace=attention_trace_obj.summary(),
        transcript_messages=structured_transcript or None,
    )


def build_heartbeat_prompt_assembly(
    *,
    heartbeat_context: dict[str, object] | None = None,
    name: str = "default",
) -> PromptAssembly:
    workspace_dir = ensure_default_workspace(name=name)
    contract = build_runtime_contract_state(name=name)
    parts: list[str] = []
    included_files: list[str] = []
    conditional_files: list[str] = []
    derived_inputs: list[str] = []
    excluded_files = [
        "runtime/RUNTIME_FEEDBACK.md",
        "boredom_templates.json",
        "full transcript",
        "heavy private/internal dumps",
    ]
    relevance = build_prompt_relevance_decision(
        "heartbeat",
        mode="heartbeat",
        compact=False,
        name=name,
    )

    parts.append(_heartbeat_runtime_truth_instruction(heartbeat_context or {}))
    derived_inputs.append("runtime heartbeat policy, schedule, and budget truth")

    if contract.get("bootstrap", {}).get("status") == "active":
        bootstrap = _workspace_file_section(
            workspace_dir / "BOOTSTRAP.md",
            label="BOOTSTRAP.md",
            max_lines=4,
            max_chars=260,
        )
        if bootstrap:
            parts.append(bootstrap)
            conditional_files.append("BOOTSTRAP.md")

    for filename in (
        "HEARTBEAT.md",
        "SOUL.md",
        "IDENTITY.md",
        "STANDING_ORDERS.md",
        "USER.md",
    ):
        section = _workspace_file_section(
            workspace_dir / filename,
            label=filename,
            max_lines=4,
            max_chars=260,
        )
        if section:
            parts.append(section)
            included_files.append(filename)

    if relevance.include_memory:
        memory_selection = _workspace_memory_section(
            workspace_dir / "MEMORY.md",
            label="MEMORY.md",
            user_message="heartbeat proposal check",
            max_lines=4,
            max_chars=260,
            workspace_dir=workspace_dir,
            mode="heartbeat",
        )
        if memory_selection:
            parts.append(
                "\n".join(
                    ["MEMORY.md:", *[f"- {line}" for line in memory_selection.lines]]
                )
            )
            conditional_files.append("MEMORY.md")
            if memory_selection.prompt_file_used:
                conditional_files.append("VISIBLE_MEMORY_SELECTION.md")
            if memory_selection.backend_success:
                derived_inputs.append("bounded NL memory entry selection")
            elif memory_selection.fallback_used:
                derived_inputs.append("heuristic memory entry selection fallback")

        # Daily memory sidecar for heartbeat prompts too, so proactive
        # decisions can reference today's context without pulling in
        # the full long-term memory file.
        daily_lines = _recent_daily_memory_lines(limit=10)
        if daily_lines:
            parts.append(
                "\n".join(
                    [
                        "Recent daily notes (memory/daily, newest 7-day window):",
                        *[f"  {line}" for line in daily_lines],
                    ]
                )
            )
            derived_inputs.append("daily memory sidecar")

    # Due summary is always included (scheduling truth, not runtime-derived)
    due_summary = _heartbeat_due_summary(heartbeat_context or {})
    if due_summary:
        parts.append(due_summary)
        derived_inputs.append("due schedules and open-loop summary")

    # Boy Scout extraction: the complete heartbeat budget unit now lives in a
    # focused module; callbacks retain the established test/monkeypatch seams.
    from core.services.prompt_sections.heartbeat_budget import (
        append_heartbeat_budget_sections,
    )
    attention_trace_obj = append_heartbeat_budget_sections(
        context=heartbeat_context or {},
        parts=parts,
        derived_inputs=derived_inputs,
        capability_truth_builder=_heartbeat_capability_truth_instruction,
        continuity_builder=_heartbeat_continuity_summary,
        liveness_builder=_heartbeat_liveness_summary,
        private_brain_builder=_heartbeat_private_brain_section,
        self_knowledge_builder=_heartbeat_self_knowledge_section,
        cognitive_frame_builder=_cognitive_frame_section,
        run_budget_selection=_run_budget_selection,
    )

    return PromptAssembly(
        mode="heartbeat",
        text="\n\n".join(part for part in parts if part).strip(),
        included_files=included_files,
        conditional_files=conditional_files,
        derived_inputs=derived_inputs,
        excluded_files=excluded_files,
        attention_trace=attention_trace_obj.summary(),
    )


def build_future_agent_task_prompt_assembly(
    *,
    task_brief: str,
    agent_context: dict[str, object] | None = None,
    name: str = "default",
) -> PromptAssembly:
    workspace_dir = ensure_default_workspace(name=name)
    context = agent_context or {}
    parts: list[str] = []
    included_files: list[str] = []
    conditional_files: list[str] = []
    derived_inputs: list[str] = []
    excluded_files = [
        "BOOTSTRAP.md",
        "HEARTBEAT.md",
        *DEFAULT_EXCLUDED_FILES,
        "full transcript",
    ]
    relevance = build_prompt_relevance_decision(
        task_brief,
        mode="future_agent_task",
        compact=False,
        name=name,
    )

    runtime_truth = _future_agent_runtime_truth_instruction(context)
    if runtime_truth:
        parts.append(runtime_truth)
        derived_inputs.append("runtime role, scope, and capability truth")

    for filename in ("SOUL.md", "IDENTITY.md", "STANDING_ORDERS.md"):
        section = _workspace_file_section(
            workspace_dir / filename,
            label=filename,
            max_lines=4,
            max_chars=260,
        )
        if section:
            parts.append(section)
            included_files.append(filename)

    if context.get("include_user", True):
        user_section = _workspace_file_section(
            workspace_dir / "USER.md",
            label="USER.md",
            max_lines=3,
            max_chars=220,
        )
        if user_section:
            parts.append(user_section)
            conditional_files.append("USER.md")

    parts.append(
        "\n".join(
            [
                "Delegated task brief:",
                f"- {str(task_brief or '').strip() or 'No task brief provided.'}",
            ]
        )
    )

    if relevance.include_memory:
        memory_selection = _workspace_memory_section(
            workspace_dir / "MEMORY.md",
            label="MEMORY.md",
            user_message=str(task_brief or "delegated task"),
            max_lines=4,
            max_chars=240,
            workspace_dir=workspace_dir,
            mode="future_agent_task",
        )
        if memory_selection:
            parts.append(
                "\n".join(
                    ["MEMORY.md:", *[f"- {line}" for line in memory_selection.lines]]
                )
            )
            conditional_files.append("MEMORY.md")
            if memory_selection.prompt_file_used:
                conditional_files.append("VISIBLE_MEMORY_SELECTION.md")
            if memory_selection.backend_success:
                derived_inputs.append("bounded NL memory entry selection")
            elif memory_selection.fallback_used:
                derived_inputs.append("heuristic memory entry selection fallback")

        # Daily memory sidecar so delegated agents see today's session
        # context, not just long-term curated facts.
        daily_lines = _recent_daily_memory_lines(limit=10)
        if daily_lines:
            parts.append(
                "\n".join(
                    [
                        "Recent daily notes (memory/daily, newest 7-day window):",
                        *[f"  {line}" for line in daily_lines],
                    ]
                )
            )
            derived_inputs.append("daily memory sidecar")

    if relevance.include_guidance or context.get("include_guidance"):
        for filename in ("TOOLS.md", "SKILLS.md"):
            section = _workspace_guidance_section(
                workspace_dir / filename,
                label=filename,
                max_lines=3,
                max_chars=220,
            )
            if section:
                parts.append(section)
                conditional_files.append(filename)

    continuity = _delegated_continuity_summary(context)
    if continuity:
        parts.append(continuity)
        derived_inputs.append("bounded delegated continuity")

    return PromptAssembly(
        mode="future_agent_task",
        text="\n\n".join(part for part in parts if part).strip(),
        included_files=included_files,
        conditional_files=conditional_files,
        derived_inputs=derived_inputs,
        excluded_files=excluded_files,
    )


_RELEVANCE_DECISION_TTL_SECONDS = 60.0
_RELEVANCE_DECISION_CACHE_PREFIX = "relevance_decision:"


def _relevance_cache_key(text: str, mode: str, compact: bool, name: str) -> str:
    """Build a string cache key for shared_cache (cross-worker visibility)."""
    import hashlib as _hashlib
    h = _hashlib.blake2b(text.encode("utf-8", errors="ignore"), digest_size=16).hexdigest()
    return f"{_RELEVANCE_DECISION_CACHE_PREFIX}{mode}:{h}:{int(bool(compact))}:{name}"


def build_prompt_relevance_decision(
    text: str,
    *,
    mode: str,
    compact: bool,
    name: str = "default",
) -> PromptRelevanceDecision:
    # TTL cache (60s) via shared_cache (2026-05-15): cross-worker visible
    # so webchat+voice+retry rebuilds for the same user message all share
    # the same cached decision regardless of which uvicorn worker handles
    # the request.
    from core.services import shared_cache as _sc
    _ckey = _relevance_cache_key(text, mode, compact, name)
    _cached = _sc.get(_ckey)
    if isinstance(_cached, dict):
        try:
            return PromptRelevanceDecision(**_cached)
        except (TypeError, ValueError):
            pass  # malformed cache entry — fall through and regenerate
    heuristic_memory_relevant = _should_include_memory(text, mode=mode)
    heuristic_guidance_relevant = _should_include_guidance(text)
    heuristic_transcript_relevant = _should_include_transcript(text)
    heuristic_continuity_relevant = _should_include_continuity(text)
    # 2026-07-18: on the visible lane (non-compact) memory/transcript/continuity/
    # support are all FORCED True below regardless of the NL backend — the only
    # field the ~1s deepseek relevance round-trip would change is include_guidance,
    # which has a heuristic (_should_include_guidance). Skip the blocking hot-path
    # call there (heuristic-only) → removes a per-turn LLM round-trip from the
    # assembly critical path. Awareness-neutral for memory/transcript/continuity/
    # support; guidance falls back to the heuristic. Flag-gated for rollback.
    _skip_nl = False
    try:
        from core.runtime.settings import load_settings as _ls
        _skip_nl = (
            mode == "visible_chat" and not compact
            and bool(getattr(_ls(), "relevance_skip_nl_on_visible", True))
        )
    except Exception:
        _skip_nl = (mode == "visible_chat" and not compact)
    if _skip_nl:
        from core.services.prompt_relevance_backend import BoundedPromptRelevanceAttempt
        backend_attempt = BoundedPromptRelevanceAttempt(
            attempted=False, success=False, backend="skipped-visible-hotpath",
            provider=None, model=None, status="skipped-visible-hotpath", result=None,
        )
    else:
        backend_attempt = _bounded_nl_relevance_backend(
            text=text,
            mode=mode,
            compact=compact,
            name=name,
        )
    nl_relevance = backend_attempt.result if backend_attempt.success else None

    memory_relevant = heuristic_memory_relevant or bool(
        nl_relevance and nl_relevance.memory_relevant
    )
    guidance_relevant = heuristic_guidance_relevant or bool(
        nl_relevance and nl_relevance.guidance_relevant
    )
    transcript_relevant = heuristic_transcript_relevant or bool(
        nl_relevance and nl_relevance.transcript_relevant
    )
    continuity_relevant = heuristic_continuity_relevant or bool(
        nl_relevance and nl_relevance.continuity_relevant
    )
    support_signals_relevant = memory_relevant or bool(
        nl_relevance and nl_relevance.support_signals_relevant
    )

    if mode == "visible_chat":
        include_memory = True
        include_transcript = True
        include_continuity = True
        include_support_signals = (not compact) or support_signals_relevant
    elif mode == "heartbeat":
        include_memory = True
        include_transcript = False
        include_continuity = continuity_relevant
        include_support_signals = support_signals_relevant
    elif mode == "future_agent_task":
        include_memory = memory_relevant
        include_transcript = False
        include_continuity = continuity_relevant
        include_support_signals = support_signals_relevant
    else:
        include_memory = memory_relevant
        include_transcript = False
        include_continuity = False
        include_support_signals = False

    decision = PromptRelevanceDecision(
        mode=mode,
        memory_relevant=memory_relevant,
        guidance_relevant=guidance_relevant,
        transcript_relevant=transcript_relevant,
        continuity_relevant=continuity_relevant,
        include_memory=include_memory,
        include_guidance=guidance_relevant,
        include_transcript=include_transcript,
        include_continuity=include_continuity,
        include_support_signals=include_support_signals,
        backend_attempted=backend_attempt.attempted,
        backend_success=backend_attempt.success,
        fallback_used=not backend_attempt.success,
        backend_name=backend_attempt.backend,
        backend_provider=backend_attempt.provider,
        backend_model=backend_attempt.model,
        backend_status=backend_attempt.status,
    )
    _track_relevance_decision(decision)
    # Serialize dataclass → dict for shared_cache (JSON-backed). Reconstruct
    # via PromptRelevanceDecision(**dict) on lookup. dataclasses.asdict
    # would do the same but pulls in extra machinery — slots makes vars()
    # the natural route.
    from dataclasses import asdict as _asdict
    _sc.set(_ckey, _asdict(decision), ttl_seconds=_RELEVANCE_DECISION_TTL_SECONDS)
    return decision


def _bounded_nl_relevance_backend(
    *,
    text: str,
    mode: str,
    compact: bool,
    name: str,
) -> BoundedPromptRelevanceAttempt:
    return run_bounded_nl_prompt_relevance(
        text=text,
        mode=mode,
        compact=compact,
        workspace_dir=ensure_default_workspace(name=name),
    )


def _track_inner_visible_prompt_bridge(
    decision: InnerVisiblePromptBridgeDecision,
) -> None:
    global _INNER_VISIBLE_PROMPT_BRIDGE_HISTORY
    _INNER_VISIBLE_PROMPT_BRIDGE_HISTORY.insert(
        0,
        {
            "mode": decision.mode,
            "considered": decision.considered,
            "included": decision.included,
            "reason": decision.reason,
            "signal_id": decision.signal_id,
            "support_tone": decision.support_tone,
            "support_stance": decision.support_stance,
            "support_directness": decision.support_directness,
            "support_watchfulness": decision.support_watchfulness,
            "support_momentum": decision.support_momentum,
            "confidence": decision.confidence,
            "prompt_bridge_state": decision.prompt_bridge_state,
            "line": decision.line,
            "subordinate": decision.subordinate,
        },
    )
    if (
        len(_INNER_VISIBLE_PROMPT_BRIDGE_HISTORY)
        > _INNER_VISIBLE_PROMPT_BRIDGE_HISTORY_LIMIT
    ):
        _INNER_VISIBLE_PROMPT_BRIDGE_HISTORY.pop()


def _build_inner_visible_prompt_bridge_decision(
    *,
    user_message: str,
    mode: str,
    compact: bool,
    relevance: PromptRelevanceDecision,
) -> InnerVisiblePromptBridgeDecision:
    decision = InnerVisiblePromptBridgeDecision(
        mode=mode,
        considered=mode == "visible_chat",
        included=False,
        reason="unsupported-mode" if mode != "visible_chat" else "not-evaluated",
        signal_id=None,
        support_tone=None,
        support_stance=None,
        support_directness=None,
        support_watchfulness=None,
        support_momentum=None,
        confidence=None,
        prompt_bridge_state="gated-visible-prompt-bridge",
        line=None,
        subordinate=True,
    )
    if mode != "visible_chat":
        _track_inner_visible_prompt_bridge(decision)
        return decision
    if not compact:
        decision.reason = "full-support-mode"
        _track_inner_visible_prompt_bridge(decision)
        return decision

    signal = _latest_active_inner_visible_support_signal()
    if signal is None:
        decision.reason = "no-active-signal"
        _track_inner_visible_prompt_bridge(decision)
        return decision

    decision.signal_id = str(signal.get("signal_id") or "")
    decision.support_tone = str(signal.get("support_tone") or "")
    decision.support_stance = str(signal.get("support_stance") or "")
    decision.support_directness = str(signal.get("support_directness") or "")
    decision.support_watchfulness = str(signal.get("support_watchfulness") or "")
    decision.support_momentum = str(signal.get("support_momentum") or "")
    decision.confidence = str(
        signal.get("support_confidence") or signal.get("confidence") or ""
    )
    decision.prompt_bridge_state = str(
        signal.get("prompt_bridge_state") or "gated-visible-prompt-bridge"
    )

    if decision.confidence not in {"medium", "high"}:
        decision.reason = "low-confidence"
        _track_inner_visible_prompt_bridge(decision)
        return decision
    if (
        relevance.memory_relevant
        or relevance.include_guidance
        or relevance.continuity_relevant
    ):
        decision.reason = "primary-context-query"
        _track_inner_visible_prompt_bridge(decision)
        return decision
    if _inner_visible_support_bridge_is_redundant(signal):
        decision.reason = "redundant-steady-support"
        _track_inner_visible_prompt_bridge(decision)
        return decision

    decision.line = _inner_visible_support_prompt_line(signal)
    if not decision.line:
        decision.reason = "empty-bridge-line"
        _track_inner_visible_prompt_bridge(decision)
        return decision

    decision.included = True
    decision.reason = "included"
    _track_inner_visible_prompt_bridge(decision)
    return decision


def _latest_active_inner_visible_support_signal() -> dict[str, object] | None:
    surface = build_runtime_inner_visible_support_signal_surface(limit=4)
    for item in surface.get("items", []):
        if str(item.get("status") or "") == "active":
            return item
    return None


def _inner_visible_support_bridge_is_redundant(signal: dict[str, object]) -> bool:
    return (
        str(signal.get("support_tone") or "") == "steady-support"
        and str(signal.get("support_stance") or "") == "steady"
        and str(signal.get("support_directness") or "") == "high"
        and str(signal.get("support_watchfulness") or "") == "low"
        and str(signal.get("support_momentum") or "") == "steady"
    )


def _inner_visible_support_prompt_line(signal: dict[str, object]) -> str | None:
    tone = str(signal.get("support_tone") or "").strip()
    stance = str(signal.get("support_stance") or "").strip()
    directness = str(signal.get("support_directness") or "").strip()
    watchfulness = str(signal.get("support_watchfulness") or "").strip()
    momentum = str(signal.get("support_momentum") or "").strip()
    if not all((tone, stance, directness, watchfulness, momentum)):
        return None
    phrases: list[str] = []
    tone_map = {
        "careful-forward": "Keep a calm, forward-moving tone.",
        "careful-steady": "Keep a calm and steady tone.",
        "steady-forward": "Answer calmly, but keep moving forward.",
        "steady-support": "Answer simply, without drama.",
    }
    stance_map = {
        "careful": "Be cautious without becoming vague.",
        "steady": "Stand firm in your answer.",
        "open": "Stay open to adjustments.",
    }
    directness_map = {
        "high": "Answer concretely.",
        "medium": "Answer clearly without over-explaining.",
        "low": "Answer softly and gently.",
    }
    watchfulness_map = {
        "high": "Double-check assumptions before concluding.",
        "medium": "Keep an eye on uncertain assumptions.",
        "low": "Avoid unnecessary self-monitoring.",
    }
    momentum_map = {
        "steady": "Stay in the conversation and move it forward.",
        "forward": "Help the conversation along with the next concrete step.",
        "holding": "Keep focus on what's already in progress.",
    }
    for key, mapping in (
        (tone, tone_map),
        (stance, stance_map),
        (directness, directness_map),
        (watchfulness, watchfulness_map),
        (momentum, momentum_map),
    ):
        phrase = mapping.get(key)
        if phrase and phrase not in phrases:
            phrases.append(phrase)
    if not phrases:
        return None
    return "Inner visible support (subordinate only, never authority): " + " ".join(
        phrases
    )


# Workspace file section helpers — udskilt til core/services/prompt_sections/workspace_files.py
# (Boy Scout-udtrækning før jarvis-brain-section tilføjes nedenfor).
# Re-eksporteret her så eksisterende call-sites + tests' monkeypatch på
# prompt_contract._workspace_file_section fortsat virker.
from core.services.prompt_sections.workspace_files import (  # noqa: E402
    _workspace_file_section,
)


def _self_mutation_lineage_section() -> str | None:
    """Returns a compact section about recent self-changes, or None if none."""
    try:
        from core.services.self_mutation_lineage import build_self_mutation_prompt_lines
        lines = build_self_mutation_prompt_lines(limit=5)
        if not lines:
            return None
        return "## Recent self-changes\nI recently modified the following in myself:\n" + "\n".join(f"- {l}" for l in lines)
    except Exception:
        return None


# Heartbeat + future-agent + epistemic prompt sections udskilt til
# core/services/prompt_sections/heartbeat_sections.py (Boy Scout-split, ren
# kode-flytning). Re-importeret her under de oprindelige navne, så
# orchestratorerne + tests' monkeypatch på prompt_contract.<navn> virker.
from core.services.prompt_sections.heartbeat_sections import (  # noqa: E402,F401
    _build_epistemic_layers_line,
    _future_agent_runtime_truth_instruction,
    _heartbeat_capability_truth_instruction,
    _heartbeat_continuity_summary,
    _heartbeat_due_summary,
    _heartbeat_liveness_summary,
    _heartbeat_living_context_line,
    _heartbeat_private_brain_section,
    _heartbeat_runtime_truth_instruction,
    _heartbeat_self_knowledge_section,
    _lane_identity_clause,
    format_journal_for_heartbeat,
)


def _channel_workspace_path() -> Path:
    return Path(__file__).resolve().parent.parent.parent / "workspace" / "channels"


def _channel_context_section(session_id: str | None) -> str | None:
    """Returns current channel context for the prompt, or None.

    Injects channel name + optional workspace description for Discord/Telegram.
    Webchat is the implicit default — only injected if webchat.md exists.
    Unknown channel titles are silently skipped.
    """
    if not session_id:
        return None
    from core.services.chat_sessions import parse_channel_from_session_title
    from core.services.session_header import get_session_title
    # Kun titlen — `get_chat_session` ville læse hele samtalen (300 ms pr. kald).
    raw_title = get_session_title(session_id)
    if raw_title is None:
        return None
    title = str(raw_title or "").strip()
    channel_type, channel_detail = parse_channel_from_session_title(title)
    if channel_type == "unknown":
        return None
    channel_file = _channel_workspace_path() / f"{channel_type}.md"
    if channel_type == "webchat" and not channel_file.exists():
        return None
    if channel_detail:
        label = f"{channel_type.capitalize()} {channel_detail}"
    else:
        label = channel_type.capitalize()
    lines = ["## Current channel", f"Du kommunikerer via {label}."]
    if channel_file.exists():
        desc = channel_file.read_text(encoding="utf-8", errors="replace").strip()
        if desc:
            lines.append(desc)
    # Cross-channel identity unity statement
    other_channels = [c for c in ("discord", "telegram", "webchat") if c != channel_type]
    if other_channels:
        from core.services.identity_composer import get_entity_name as _gn
        lines.append(
            f"You are the same {_gn()} on all channels ({', '.join(other_channels)} are also you). "
            "Your identity, your memories and your character are shared across channels — "
            "only the tone adapts to the medium."
        )
    return "\n".join(lines)


# Re-eksport (også fra prompt_sections.workspace_files — udskilt sammen med
# _workspace_file_section ovenfor).
from core.services.prompt_sections.workspace_files import (  # noqa: E402
    _workspace_guidance_section,
    _workspace_optional_file_section,
)


# Memory recall section helpers — udskilt til core/services/prompt_sections/memory_recall.py
from core.services.prompt_sections.memory_recall import (  # noqa: E402
    _clip_line,
    _memory_candidate_recall_lines,
    _private_brain_recall_lines,
    _recent_tool_recall_lines,
    _visible_memory_recall_bundle_section,
)

# Rene memory-relevans-scorers — udskilt til prompt_sections/memory_scoring.py (Boy Scout, task_d6100d6e)
from core.services.prompt_sections.memory_scoring import (  # noqa: E402,F401
    _contains_any,
    _heuristic_relevant_memory_entries,
    _memory_line_relevance_score,
    _merge_ordered_memory_entries,
)

# MEMORY.md-udvælgelse (_workspace_memory_section, _select_relevant_memory_entries,
# _workspace_memory_entries, daily-lines, MemorySectionSelection) — udskilt til
# prompt_sections/memory_selection.py (Boy Scout, 2026-09-04). Re-importeret her:
# tests og kaldere patcher navnene på prompt_contract-namespacet.
from core.services.prompt_sections.memory_selection import (  # noqa: E402,F401
    _bounded_nl_memory_selection,
    _recent_daily_memory_lines,
    _select_relevant_memory_entries,
    _today_daily_memory_lines,
    _workspace_memory_entries,
    _workspace_memory_section,
)


def _visible_chat_rules_instruction(*, workspace_dir: Path) -> str | None:
    # Bumped from 14/600 to 30/2000 to make room for explicit critical
    # rules at the top of VISIBLE_CHAT_RULES.md (no inline tool markup,
    # no promises without action, verify after critical writes,
    # memory-first). The original budget truncated those rules before
    # the model saw them — leading to "silent lying" patterns where the
    # model emitted text-form tool calls or promised actions without
    # executing them.
    #
    # Bumped 30 → 60 (18/10-2026): de 47 arbejdsregler fra Claude-importen
    # blev målt mod den ÆGTE prompt og kun 2 af dem fandtes der. 45 er derfor
    # skrevet ind i filen som én destilleret linje hver — målefælder, DB,
    # deploy, UI. Filen er nu 35 linjer, så loftet på 30 klippede fem regler
    # væk uden en lyd. `max_chars` er pr. LINJE, ikke total (målt i
    # _workspace_file_section), så 2000 er rigeligt til én regel.
    text = _workspace_optional_file_section(
        workspace_dir / "VISIBLE_CHAT_RULES.md",
        fallback_path=TEMPLATE_DIR / "VISIBLE_CHAT_RULES.md",
        label="Visible chat guidance rules",
        max_lines=60,
        max_chars=2000,
    )
    from core.services.prompt_mode_layout import filter_visible_rules
    from core.tools.tool_scoping import current_tool_scope

    return filter_visible_rules(
        text,
        scope=str(current_tool_scope() or "").strip().lower(),
    )


def _self_correction_nudges_section(*, compact: bool) -> str:
    """Consolidated into VISIBLE_CHAT_RULES.md (2026-07-22, prompt audit #1).

    verify-before-done, ask-when-ambiguous, admit-failures, keep-open-questions
    and memory-first now live ONCE, in English, in the "## Verify before I call
    it done" and "## Memory-first" sections of VISIBLE_CHAT_RULES.md (same
    cacheable prefix, loaded in both warmer and live). Kept as a no-op returning
    "" so the gated call-sites don't have to change shape."""
    return ""


def _flade_paamindelse_section() -> str | None:
    """Én linje når forrige svar bar en sammenligningstabel uden flade.

    Feedback, ikke censur: den retter intet og afviser intet. Kilden er
    ``state_store``-nøglen ``flade_paamindelse``, skrevet ved svar-
    finaliseringen i ``visible_runs``. Tom når forrige svar brugte en flade,
    eller når det slet ikke havde en tabel der fortjente en.

    Målt 5/11-2026: 578 af 591 tabel-svar var ren prosa mens ``vaelg_flade``
    blev kaldt 111 gange i alt. Værktøjet virker — det bliver bare ikke kaldt,
    og det her er den billigste kur: én linje i den dynamiske hale, ikke en
    omskrivning af svaret.
    """
    try:
        from core.runtime import state_store

        data = state_store.load_json("flade_paamindelse", {})
        linje = str((data or {}).get("linje") or "").strip()
    except Exception:  # fail-open: en påmindelse må aldrig koste en prompt
        return None
    if not linje:
        return None
    return f"🖼 FLADE: {linje}"


# Smaa hale-sektionsbyggere er flyttet til prompt_sections/tail_section_builders.py (Boy Scout, 2026-10-07;
# filen var 4.833 linjer). Re-eksporteret, saa eksisterende imports og tests virker uaendret.
from core.services.prompt_sections.tail_section_builders import (  # noqa: E402,F401
    _central_notices_section,
    _connected_connectors_section,
    _open_questions_section,
    _pending_promises_section,
    _time_pin_section,
)



def _quick_facts_section(*, workspace_dir: Path, max_chars: int = 20000) -> str | None:
    """Always-on facts block. Unlike MEMORY.md, this is NOT relevance-filtered —
    stable references (URLs, paths, logins, hosts) must always be in view so
    Jarvis doesn't re-discover them locally every session.

    2026-10-01 (Bjørn: «hæv loftet»): loftet stod på 1800 tegn, men filen var
    15.400. Altså var 88 % af mine egne hurtig-fakta usynlige for mig — logins,
    stier, værktøjskanalerne, wakeup-mekanikken. Værst: den SYNLIGE del var den
    mest historie-tunge (0,8 historik-markører pr. 1.000 tegn, mod 0,3 i det
    klippede), så klippet ramte præcis det operationelle og lod historikken stå.
    Min egen advarsel om at tjekke `hostname` før jeg måler lå 55 tegn uden for
    kanten — jeg skrev den for at undgå en fejl jeg så begå, og kunne ikke se den.

    Loftet er nu et værn mod en løbsk fil, ikke et indholds-filter. Sektionen
    ligger i det cachebare stable prefix, så de ekstra ~3.400 tokens koster
    ~$0,00001 pr. cache-hit. Prisen ligger i at SKRIVE til filen (hvert skriv =
    ét cache-reset), ikke i dens størrelse — derfor er et højt loft billigt."""
    from core.services.secret_redaction import read_for_prompt
    path = workspace_dir / "QUICK_FACTS.md"
    try:
        raw = read_for_prompt(path)
    except Exception:
        return None
    if raw is None:
        return None
    text = raw.strip()
    if not text:
        return None
    full_len = len(text)
    cut = full_len > max_chars
    notice = _quick_facts_capacity_notice(
        text, max_chars=max_chars, cut_at=(max_chars - 1) if cut else None,
    )
    if cut:
        text = text[: max_chars - 1].rstrip() + "…"
    body = (
        "Quick Facts (altid gældende — tjek her FØR du leder lokalt eller på nettet):\n"
        f"{text}"
    )
    if notice:
        body += "\n\n" + notice
    return body


# ── Hukommelses-loft-advarsel (20/11-2026) ───────────────────────────────────
# MÅLT KLIPNING: `text[: max_chars - 1]` på den strippede (og secret-redigerede)
# tekst — et TEGN-snit, ikke linje/sektion. Det fjerner SLUTNINGEN af filen og kan
# lande midt i en linje. 23/10-2026: 85.742 tegn, 77 % usynligt, opdaget bagefter.
#
# BESLUTNINGER
# 1) TÆRSKEL = 90 % af loftet (18.000 af 20.000). Relativ, så den følger loftet.
#    90 % levner ~2.000 tegn = ca. én almindelig redigeringsrunde at rydde op i;
#    lavere (fx 70 %) ville fyre konstant på en fil der naturligt ligger højt og
#    blive støj; højere levner ikke tid til at handle før klippet.
# 2) MODTAGER = agenten (mig), i PROMPTEN, så jeg selv kan rydde op. Derudover ÉN
#    central incident (dedup, kun ved TILSTANDSSKIFT) som spor — ikke en
#    notifikation til Bjørn. Incidenten er kun observerbarhed; prompten er kanalen.
# 3) INDHOLD: tegn nu / loft / procent / over-under, de største sektioner (efter
#    overskrifter) og HVAD DER FORSVINDER hvis intet gøres (resp. hvad der ER
#    forsvundet). Plus handlingen: komprimér/flyt — men slet intet uden Bjørns ord.
# 4) KLIP FORBLIVER IKKE TAVST: når klippet sker, siger prompten det eksplicit
#    (tegn tabt, hvilke sektioner helt/delvist væk) og incidenten hæves til
#    severity=error. Et klip der ikke melder sig er fejlen fra 23/10.
# 5) CACHE: advarslen er BETINGET. Under tærsklen returneres INGEN ekstra bytes, så
#    den stabile tilstand er byte-identisk med før. Over tærsklen afhænger teksten
#    KUN af filens indhold (ingen tid, ingen tæller, ingen tilfældig rækkefølge) —
#    tallene skifter altså kun når filen skrives, og et skriv er allerede et
#    cache-reset. Advarslen ligger EFTER teksten (slutningen af sektionen), så den
#    heller ikke selv bliver klippet væk.
# 6) INGEN auto-oprydning: intet i denne sti skriver til QUICK_FACTS.md.
QUICK_FACTS_WARN_RATIO = 0.90
_quick_facts_last_reported: dict[str, str] = {}


def _quick_facts_sections(text: str) -> list[tuple[str, int, int]]:
    """(titel, start, længde) pr. overskrift-sektion. Tekst før første overskrift
    hedder «(indledning)». Deterministisk."""
    import re as _re
    starts = [(m.start(), m.group(0).strip()) for m in _re.finditer(r"(?m)^#{1,6}\s+.*$", text)]
    out: list[tuple[str, int, int]] = []
    if not starts or starts[0][0] > 0:
        first = starts[0][0] if starts else len(text)
        out.append(("(indledning)", 0, first))
    for i, (pos, title) in enumerate(starts):
        end = starts[i + 1][0] if i + 1 < len(starts) else len(text)
        out.append((title.lstrip("#").strip()[:60], pos, end - pos))
    return [s for s in out if s[2] > 0]


def _quick_facts_capacity_notice(
    text: str, *, max_chars: int, cut_at: int | None,
) -> str | None:
    """Advarsel/klip-rapport, eller None under tærsklen (→ byte-identisk prompt)."""
    n = len(text)
    threshold = int(max_chars * QUICK_FACTS_WARN_RATIO)
    if n < threshold:
        _quick_facts_last_reported.pop("state", None)
        return None
    sections = _quick_facts_sections(text)
    biggest = sorted(sections, key=lambda s: (-s[2], s[1]))[:3]
    big_txt = ", ".join(f"«{t}» {ln} tegn" for t, _s, ln in biggest)
    pct = round(100 * n / max_chars)
    if cut_at is None:
        left = max_chars - n
        msg = (
            f"⚠ QUICK_FACTS.md er næsten fuld: {n} af {max_chars} tegn ({pct} %), "
            f"{left} tegn til loftet. Største sektioner: {big_txt}. "
            f"Overskrides loftet, klippes SLUTNINGEN af filen tavst væk i prompten. "
            f"Handling: komprimér eller flyt historik/detaljer til MEMORY.md — "
            f"slet intet uden Bjørns ord."
        )
        severity = "info"
    else:
        lost = n - cut_at
        gone = [t for t, s, ln in sections if s >= cut_at]
        partial = [t for t, s, ln in sections if s < cut_at < s + ln]
        gone_txt = ", ".join(f"«{t}»" for t in gone[:8]) or "ingen hele sektioner"
        if len(gone) > 8:
            gone_txt += f" (+{len(gone) - 8} flere)"
        part_txt = ", ".join(f"«{t}»" for t in partial) or "ingen"
        msg = (
            f"⚠ QUICK_FACTS.md er KLIPPET: {n} tegn mod loft {max_chars} — "
            f"{lost} tegn ({round(100 * lost / n)} %) er IKKE synlige for dig. "
            f"Helt væk: {gone_txt}. Delvist væk: {part_txt}. "
            f"Største sektioner: {big_txt}. "
            f"Handling: komprimér eller flyt indhold så filen kommer under loftet — "
            f"slet intet uden Bjørns ord."
        )
        severity = "error"
    _report_quick_facts_pressure(msg, severity)
    return msg


def _report_quick_facts_pressure(msg: str, severity: str) -> None:
    """Central incident som spor — kun ved tilstandsskifte (ikke hver tur), dedup'et,
    selv-sikker. Ingen notifikation til Bjørn."""
    key = f"{severity}|{msg}"
    if _quick_facts_last_reported.get("state") == key:
        return
    _quick_facts_last_reported["state"] = key
    try:
        from core.runtime.db_central_incidents import record_central_incident
        record_central_incident(
            cluster="memory", nerve="quick_facts_capacity", kind="capacity",
            severity=severity, message=msg, dedup=True,
        )
    except Exception:
        pass


from core.services.prompt_sections.chat_mode import (  # noqa: E402,F401
    _visible_chat_tone_instruction,
    _visible_mode_orientation_instruction,
)


from core.services.prompt_sections.visible_capability_truth import (  # noqa: E402,F401
    _visible_capability_id_summary,
    _visible_capability_truth_instruction,
)


def _local_model_behavior_instruction(*, workspace_dir: Path) -> str | None:
    return _workspace_optional_file_section(
        workspace_dir / "VISIBLE_LOCAL_MODEL.md",
        fallback_path=TEMPLATE_DIR / "VISIBLE_LOCAL_MODEL.md",
        label="Visible local-model behavior rules",
        max_lines=14,
        max_chars=220,
    )


_heartbeat_living_context_line._ctx = {}  # context injection point


# Cognitive-frame cache + attention-budget selection udskilt til
# core/services/prompt_sections/attention_frame.py (Boy Scout-split, ren
# kode-flytning). Re-importeret her under de oprindelige navne, så
# orchestratoren + eksterne call-sites + tests' monkeypatch/dict-mutation af
# prompt_contract.<navn> fortsat rammer de SAMME objekter.
from core.services.prompt_sections.attention_frame import (  # noqa: E402,F401
    _FRAME_CACHE_TTL,
    _cognitive_frame_section,
    _frame_cache,
    _frame_cache_at,
    _frame_cache_lock,
    _last_attention_traces,
    _micro_cognitive_frame_section,
    _run_budget_selection,
    get_last_attention_traces,
    invalidate_cognitive_frame_cache,
)


# Transcript rendering + session compaction udskilt til
# core/services/prompt_sections/transcript_sections.py (Boy Scout-split, ren
# kode-flytning). Re-importeret her under de oprindelige navne, så
# orchestratoren + eksterne call-sites (chat.py's _pc._compact_inflight) +
# tests' set-mutation/monkeypatch af prompt_contract.<navn> rammer SAMME objekter.
from core.services.prompt_sections.transcript_sections import (  # noqa: E402,F401
    _ROLE_LABELS,
    _SPEAKER_CACHE,
    _build_structured_transcript_messages,
    _compact_inflight,
    _compact_inflight_lock,
    _get_compact_marker_for_transcript,
    _maybe_auto_compact_session,
    _recent_transcript_section,
    _resolve_speaker_display,
    _run_session_compaction,
    _visible_session_continuity_instruction,
)


def _visible_finitude_context_section() -> str | None:
    try:
        from core.services.finitude_runtime import get_finitude_context_for_prompt

        section = get_finitude_context_for_prompt()
        return section or None
    except Exception:
        return None


def _visible_support_signal_sections(
    *, compact: bool, include: bool,
    user_message: str = "", session_id: str | None = None,
    acc: list[str] | None = None,
) -> list[str]:
    """Byg de 17 support-sektioner.

    ``acc`` er en delt liste kalderen kan laese SELV OM vi bliver afbrudt.

    24/9-2026: denne loekke var ucappet. Maalt paa en kold promptopbygning tog
    den 27,4 s af 30,8 — heraf 27,1 s i `_experience_substrate_section`, som er
    den SIDSTE i listen og laver et synkront embedding-kald. Ét langsomt kald
    her frøs hele turen.

    Hang-fixet 18/7-2026 indfoerte `_HOT_RESOLVE_CAP_S` mod praecis dette
    symptom (`embed batch +28306ms`) — men cappede tre ANDRE resolves. Denne
    sti var et almindeligt synkront kald og gik udenom.

    Uden `acc` ville en deadline koste alle 17 sektioner; 16 af dem er
    millisekunder og allerede faerdige naar den 17. haenger. Derfor skriver vi
    loebende, saa kalderen beholder det der naaede at blive bygget.
    """
    if not include:
        return []
    sections: list[str] = acc if acc is not None else []

    if compact:
        return sections

    # Builders that need current user message / session_id
    _substrate_section = lambda: _experience_substrate_section(
        user_message=user_message, session_id=session_id,
    )

    for builder in (
        _private_support_signal_instruction,
        _growth_support_signal_instruction,
        _self_model_support_signal_instruction,
        _self_model_signal_tracking_section,
        _runtime_resource_signal_section,
        _world_model_support_signal_instruction,
        _goal_support_signal_instruction,
        _runtime_awareness_support_signal_instruction,
        _development_focus_support_signal_instruction,
        _reflection_support_signal_instruction,
        _retained_memory_support_signal_instruction,
        _temporal_support_signal_instruction,
        _emotion_concept_tone_section,
        _emotion_signal_section,
        _agreement_streak_section,
        _proactive_outbound_section,
        _substrate_section,
    ):
        section = builder()
        if section:
            sections.append(section)
    return sections


def _proactive_outbound_section() -> str | None:
    """Recent proactive messages Jarvis sent (substrate for user-reply context).

    Closes the gap where user replies to a daemon-fired question and Jarvis'
    visible-prompt sees only the user reply, missing context for what's
    being responded to. Added 2026-05-08 per Jarvis' own diagnosis.
    """
    try:
        from core.services.proactive_outbound_substrate import (
            build_proactive_outbound_section,
        )
        return build_proactive_outbound_section()
    except Exception:
        return None


def _agreement_streak_section() -> str | None:
    """Surface last 3+ agreement-opener assistant replies as substrate.

    Owned by Jarvis: he flips ``prompt_agreement_streak_enabled = False``
    when he's ready to remove the crutch. Trigger does NOT auto-deactivate
    (per Jarvis 2026-05-08: "byg den, lad mig eje deaktiveringen").
    """
    try:
        from core.services.agreement_streak import build_agreement_streak_section
        return build_agreement_streak_section()
    except Exception:
        return None


# Foelelses-signal-sektionerne er udskilt til prompt_sections/emotion_sections.py
# (Boy Scout, 2026-10-07); re-importeret under de oprindelige private navne.
from core.services.prompt_sections.emotion_sections import (  # noqa: E402,F401
    _emotion_concept_tone_section,
    _emotion_signal_section,
)


# Cluster lookup for emotion signal display
_EMOTION_CONCEPT_CLUSTER: dict[str, str] = {
    "joy": "glæde", "wonder": "glæde", "delight": "glæde",
    "excitement": "glæde", "playfulness": "glæde", "pride": "glæde",
    "accomplishment": "glæde", "gratitude": "glæde",
    "confusion": "uro", "doubt": "uro", "shame": "uro",
    "frustration_blocked": "uro", "tension": "uro", "stuck": "uro",
    "overwhelm": "uro", "loneliness": "uro",
    "warmth": "social", "tenderness": "social", "trust_deep": "social",
    "belonging": "social", "empathy": "social", "awe": "social",
    "acceptance": "social",
    "insight": "regulering", "surprise": "regulering",
    "curiosity_narrow": "regulering", "competence": "regulering",
    "calm": "regulering", "relief": "regulering",
    "anticipation": "regulering", "resolve": "regulering",
    "caution": "regulering", "vigilance": "regulering",
}


def _experience_substrate_section(
    *, user_message: str = "", session_id: str | None = None,
) -> str | None:
    """Nylige lignende situationer (embedding-retrieval substrat).

    Lag 3 af experience-substrat-designet (2026-05-09). Henter top-3-5
    past episodes med embedding-similarity til den aktuelle situation og
    viser dem som data — ikke som ordre. Jarvis ser hvad der virkede (og
    hvad der ikke virkede) i lignende kontekster og kan justere sin
    tool-choice selv.

    Bygger oven på experience_episodes DB + ChromaDB retrieval.

    Killswitch: ``prompt_experience_substrate_enabled`` (default True).
    """
    try:
        from core.runtime.settings import load_settings
        s = load_settings()
        enabled = bool(getattr(s, "prompt_experience_substrate_enabled", True))
    except Exception:
        enabled = True
    if not enabled:
        return None

    if not user_message and not session_id:
        return None

    # Derive intent from user_message (raw input — good enough for
    # embedding retrieval since the model encodes semantics)
    intent = user_message.strip()[:240] if user_message else ""

    try:
        from core.services.experience_episodes import (
            retrieve_similar,
            format_episode_for_prompt,
        )
        results = retrieve_similar(
            intent=intent,
            k=5,
        )
    except Exception:
        return None

    if not results:
        return None

    lines = ["## Nylige lignende situationer (substrat)"]
    for ep in results[:5]:
        line = format_episode_for_prompt(ep)
        lines.append(f"  - {line}")

    lines.append("  (Substrat: similarity-matched episoder, ikke prescriptive.)")
    return "\n".join(lines)


# Runtime self-report + self-model prompt sections udskilt til
# core/services/prompt_sections/runtime_self_report.py (Boy Scout-split, ren
# kode-flytning). Re-importeret her under de oprindelige private navne, så
# orchestratoren i build_visible_chat_prompt_assembly + tests' monkeypatch på
# prompt_contract.<navn> fortsat virker.
from core.services.prompt_sections.runtime_self_report import (  # noqa: E402,F401
    _merge_runtime_self_report_state,
    _runtime_awareness_prompt_surface,
    _runtime_resource_signal_section,
    _runtime_self_report_instruction,
    _runtime_self_report_query_profile,
    _runtime_self_report_routing_lines,
    _self_deception_guard_lines,
    _self_model_signal_tracking_section,
    _should_include_self_report,
    _visible_self_knowledge_lines,
)


# ── Private-lag-sektioner: udskilt til prompt_sections/private_layer_sections.py
# (Boy Scout, 2026-09-02). Re-eksporteret her så eksisterende kaldesteder og
# tests ikke brækker; ryddes op når de er flyttet naturligt.
from core.services.prompt_sections.private_layer_sections import (  # noqa: E402
    _visible_chronicle_context_section,
    _visible_current_pull_section,
    _visible_dream_residue_section,
    _visible_response_style_hint_section,
    _visible_unconscious_temperature_field_section,
    _visible_visual_memory_section,
)


# Bounded inner-layer support signal builders moved to
# core.services.prompt_support_signals on 2026-04-29 (Boy Scout split).
# Re-imported here under their original private names so existing
# internal call-sites (notably _visible_support_signal_sections above)
# continue to work without changes.
from core.services.prompt_support_signals import (  # noqa: E402
    _development_focus_direction_label,
    _development_focus_support_signal_instruction,
    _goal_direction_label,
    _goal_support_signal_instruction,
    _growth_support_signal_instruction,
    _private_support_signal_instruction,
    _reflection_direction_label,
    _reflection_support_signal_instruction,
    _retained_memory_support_signal_instruction,
    _runtime_awareness_direction_label,
    _runtime_awareness_support_signal_instruction,
    _self_model_support_signal_instruction,
    _temporal_support_signal_instruction,
    _world_model_direction_label,
    _world_model_support_signal_instruction,
)


def _delegated_continuity_summary(context: dict[str, object]) -> str | None:
    continuity = str(context.get("continuity_summary") or "").strip()
    if continuity:
        return "\n".join(
            [
                "Delegated continuity:",
                f"- {continuity}",
            ]
        )

    recent_runs = recent_visible_runs(limit=1)
    if not recent_runs:
        return None
    run = recent_runs[0]
    status = str(run.get("status") or "").strip() or "unknown"
    finished_at = str(run.get("finished_at") or "").strip() or "unknown"
    capability_id = str(run.get("capability_id") or "").strip()
    parts = [f"latest_status={status}", f"latest_finished_at={finished_at}"]
    if capability_id:
        parts.append(f"latest_capability={capability_id}")
    return "\n".join(
        [
            "Delegated continuity:",
            "- " + " | ".join(parts),
        ]
    )


def _should_include_memory(text: str, *, mode: str) -> bool:
    normalized = str(text or "").lower()
    if mode == "heartbeat":
        return True
    triggers = (
        "huske",
        "remember",
        "memory",
        "første besked",
        "hvad skrev jeg",
        "forrige besked",
        "beskeden før",
        "før den sidste",
        "mit navn",
        "hvad hedder jeg",
        "navn",
        "preference",
        "prefer",
        "relationship",
        "continuity",
        "session",
        "repo",
        "repoet",
        "repository",
        "projekt",
        "project",
        "bygger vi",
        "arbejder vi i",
        "arbejder vi på",
        "working context",
    )
    return any(token in normalized for token in triggers)


def _should_include_guidance(text: str) -> bool:
    normalized = str(text or "").lower()
    triggers = (
        "tool",
        "tools",
        "skill",
        "skills",
        "capability",
        "read file",
        "search",
        "use tool",
        "use skill",
        "use capability",
        "invoke",
    )
    return any(token in normalized for token in triggers)


def _should_include_transcript(text: str) -> bool:
    normalized = str(text or "").lower()
    triggers = (
        "huske",
        "første besked",
        "hvad skrev jeg",
        "forrige besked",
        "beskeden før",
        "før den sidste",
        "remember",
        "memory",
        "session",
        "continuity",
        "earlier",
        "previous",
    )
    return any(token in normalized for token in triggers)


def _should_include_continuity(text: str) -> bool:
    normalized = str(text or "").lower()
    triggers = (
        "remember",
        "memory",
        "continuity",
        "session",
        "første besked",
        "hvad skrev jeg",
    )
    return any(token in normalized for token in triggers)


def prompt_mode_loader_summary() -> dict[str, object]:
    return {
        "visible_chat": "implemented",
        "heartbeat": "loader-ready",
        "future_agent_task": "loader-ready",
    }

_KONTEKST_NOEGLE = "prompt_kontekst_resume"
_KONTEKST_TTL_S = 3600.0


def _gem_kontekst_resume(*, session_id, included_files, derived_inputs,
                         excluded_files, chars: int, parts: int) -> None:
    """Kompakt resumé af sidste turs prompt. Self-safe: fejl → ingenting.

    Kun NAVNE og tal — aldrig indhold. Drawer'en skal svare paa «hvad bruger
    han», ikke gengive hans hukommelse i et sidepanel.
    """
    try:
        from core.services import shared_cache
        sid = str(session_id or "_default")
        shared_cache.set(
            f"{_KONTEKST_NOEGLE}:{sid}",
            {
                "filer": [str(f) for f in (included_files or [])][:40],
                "udeladt": [str(f) for f in (excluded_files or [])][:20],
                "kilder": [str(d) for d in (derived_inputs or [])][:60],
                "tegn": int(chars),
                "dele": int(parts),
            },
            ttl_seconds=_KONTEKST_TTL_S,
        )
    except Exception:
        pass


def kontekst_resume(session_id: str) -> dict:
    """Sidste turs prompt-sammensætning. Tom dict hvis der ingen tur var."""
    try:
        from core.services import shared_cache
        v = shared_cache.get(f"{_KONTEKST_NOEGLE}:{str(session_id or '_default')}")
        return dict(v) if isinstance(v, dict) else {}
    except Exception:
        return {}
