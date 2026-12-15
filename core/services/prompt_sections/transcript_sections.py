"""Transcript rendering + session compaction for prompts.

Udskilt fra core/services/prompt_contract.py (Boy Scout-split, ren
kode-flytning, 0 logik-ændring). Re-importeret i prompt_contract under de
oprindelige navne, så orchestratoren + eksterne call-sites (chat.py's
_pc._compact_inflight) + tests' monkeypatch/set-mutation af
prompt_contract.<navn> fortsat rammer de SAMME objekter. Kun ren flytning.
"""
from __future__ import annotations

import contextvars as _contextvars
import threading as _threading_mod
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from core.services.tool_result_store import render_tool_result_for_prompt

# Eksplicit ramme om historiske tool-resultater i transskriptet. Konstant (byte-stabil
# → cache-sikker) og bevidst tydelig: dette er noget der blev GIVET til modellen, ikke
# noget den selv skrev. Se _tool_results_as_input().
_TOOL_INPUT_FRAME = "⟦værktøjs-resultat⟧"


def _prefix_absolute_transcript_time(content: str, raw_created_at: object) -> str:
    """Prefix one utterance with its immutable Copenhagen wall-clock time.

    The database timestamp is converted for this specific instant so DST is
    historical truth, not today's offset. Invalid/missing legacy values are
    deliberately ignored: transcript assembly must never fail on timestamp
    metadata. Absolute text is byte-stable between prompt builds; relative
    age text would invalidate DeepSeek's cached prefix on every turn.
    """
    raw = str(raw_created_at or "").strip()
    if not raw:
        return content
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        stamp = parsed.astimezone(ZoneInfo("Europe/Copenhagen")).strftime(
            "%Y-%m-%d %H:%M"
        )
    except (TypeError, ValueError, OverflowError, OSError):  # Dårlig legacy-metadata må ikke vælte prompten.
        return content
    return f"[{stamp}] {content}"


def _approval_udfald(item: dict) -> str:
    """Hvilket udfald baerer et godkendelses-kort? ``pending`` hvis ukendt.

    ## Hvorfor (22/11-2026)

    `content_json` er en liste af blokke med ``status`` (se
    `approval_runtime.persist_approval_message`). Ældre rækker kan mangle den —
    derfor læses teksten som fallback: præfikset står bogstaveligt i `content`
    («Godkendt:», «Afvist:», «Udløb uden svar:», «Godkendelse afventer:»).

    Ukendt udfald behandles som ``pending``: hellere skjule et kort vi ikke kan
    tyde end at paastaa et udfald der aldrig blev skrevet.
    """
    import json as _json

    raa = item.get("content_json")
    if raa:
        try:
            blokke = _json.loads(raa) if isinstance(raa, str) else raa
            if isinstance(blokke, list):
                for blok in blokke:
                    if isinstance(blok, dict) and blok.get("type") == "approval":
                        status = str(blok.get("status") or "").strip()
                        if status:
                            return status
        except (ValueError, TypeError):
            # Ulaesbar JSON er ikke en fejl vi skal rapportere: raekken kan vaere
            # skrevet af en aeldre version. Tekst-fallbacken nedenfor daekker den.
            pass
    tekst = str(item.get("content") or "")
    for praefiks, status in (
        ("Godkendt:", "approved"),
        ("Afvist:", "denied"),
        ("Udløb uden svar:", "expired"),
        ("Godkendelse afventer:", "pending"),
    ):
        if tekst.startswith(praefiks):
            return status
    return "pending"


def _approval_udfald_tekst(item: dict) -> str:
    """Én linje der forklarer HVORFOR et tool-svar ligger i historikken.

    Kortets egen tekst baerer allerede værktøj og kommando («Godkendt: bash —
    cd …»). Vi tilføjer kun det der ellers ikke kan læses ud af rækkefølgen:
    at afgørelsen faldt EFTER turen, så resultatet ikke er svar på noget jeg
    lige har spurgt om.
    """
    tekst = " ".join(str(item.get("content") or "").split()).strip()
    if not tekst:
        tekst = "godkendelses-kort"
    udfald = _approval_udfald(item)
    if udfald == "approved":
        return f"{tekst} — afgjort efter turen; resultatet nedenfor kom tilbage til samtalen"
    if udfald == "denied":
        return f"{tekst} — afvist; handlingen blev ikke udført"
    if udfald == "expired":
        return f"{tekst} — udløb uden svar; handlingen blev ikke udført"
    return tekst


def _efterfoelges_af_tool(window: list[dict], index: int) -> bool:
    """Kommer der et ``tool``-svar umiddelbart efter dette kort?

    Kun dér er kortet nødvendigt: det forklarer hvorfor resultatet ligger i
    historikken uden en tur der bad om det. Et kort hvis resultat den levende
    tur selv læste, skal ikke fylde i prompten.

    «Umiddelbart» er målt, ikke gættet: med en løsere regel (spring over alle
    mellemliggende kort) kom 18 af 38 kort med i én session — de 17 var kort
    hvis resultat var læst for længst. Med denne regel er det kun de kort der
    faktisk efterlader et svar uden en tur.
    """
    if index + 1 >= len(window):
        return False
    return str(window[index + 1].get("role") or "") == "tool"


def _tool_results_as_input() -> bool:
    """Skal historiske tool-resultater bæres på USER-siden i stedet for at blive flettet
    ind i den foregående assistant-besked?

    Rod (Bjørn 18. aug 2026): den gamle rendering (`assistant.content += "\\n(<resultat>)"`)
    lærte Jarvis at assistent-beskeder indeholder tool-output. Da han fabrikerede fem
    tool-resultater, var det mønster-fuldførelse af hans eget transskript — ikke
    opfindsomhed. Et tool-resultat er INPUT, ikke model-output; attributionen skal
    afspejle det. Default ON; live-toggle `transcript_tool_results_as_input` så det kan
    slås fra uden redeploy hvis en provider reagerer dårligt.
    """
    try:
        from core.runtime.db_core import get_runtime_state_bool
        return get_runtime_state_bool("transcript_tool_results_as_input", default=True)
    except Exception:
        return True


# Hentere fra chat_sessions + db routes via prompt_contract-facaden, IKKE direkte.
# Grund (monkeypatch-søm): tests patcher fx
# `prompt_contract.chat_session_messages_since_last_compact` /
# `prompt_contract.visible_session_continuity` og forventer at disse (nu
# udskilte) transcript-byggere ser patchen. Ville vi importere navnene direkte
# her, ville bare-navn-opslaget ramme DETTE moduls globale og patchen på
# prompt_contract-navnet ville være usynlig → tavs regression. Ved at slå op på
# facade-modulet ved kald-tid honoreres patchen; upatched er de byte-identiske
# med de oprindelige funktioner (prompt_contract re-eksporterer dem forrest).
def chat_session_messages_since_last_compact(*args, **kwargs):
    from core.services import prompt_contract as _pc
    return _pc.chat_session_messages_since_last_compact(*args, **kwargs)


def _lifecycle_enabled() -> bool:
    try:
        from core.runtime.settings import load_settings
        return bool(getattr(load_settings(), "tool_result_lifecycle_enabled", False))
    except Exception:
        return False


def _cold_floor_for(session_id: str) -> int:
    try:
        from core.context.tool_result_lifecycle import get_cold_floor
        return get_cold_floor(session_id)
    except Exception:
        return 0


def recent_chat_session_messages(*args, **kwargs):
    from core.services import prompt_contract as _pc
    return _pc.recent_chat_session_messages(*args, **kwargs)


def recent_chat_session_messages_by_user_turns(*args, **kwargs):
    from core.services import prompt_contract as _pc
    return _pc.recent_chat_session_messages_by_user_turns(*args, **kwargs)


def visible_session_continuity(*args, **kwargs):
    from core.services import prompt_contract as _pc
    return _pc.visible_session_continuity(*args, **kwargs)


def _visible_session_continuity_instruction() -> str | None:
    continuity = visible_session_continuity()
    if not continuity["active"]:
        return None

    parts = [
        f"latest_status={continuity.get('latest_status') or 'unknown'}",
        f"latest_finished_at={continuity.get('latest_finished_at') or 'unknown'}",
    ]
    if continuity.get("latest_capability_id"):
        parts.append(f"latest_capability={continuity['latest_capability_id']}")
    lines = [
        "Visible session continuity:",
        "- " + " | ".join(parts),
    ]

    # Add conversation-level topic summary from recent messages
    # so Jarvis knows WHAT was discussed, not just that something happened.
    try:
        from core.services.chat_sessions import (
            list_chat_sessions,
        )
        _sessions = list_chat_sessions(limit=1)
        if _sessions:
            _latest_title = str(_sessions[0].get("title") or "").strip()
            if _latest_title and _latest_title != "New chat":
                lines.append(f"Last conversation topic: {_latest_title[:120]}")
    except Exception:
        pass

    # Inject LLM-generated session summaries for genuine cross-session memory
    try:
        from core.services.session_distillation import (
            build_previous_session_summaries,
        )

        prev_summaries = build_previous_session_summaries(limit=3)
        if prev_summaries:
            lines.append(prev_summaries)
    except Exception:
        pass

    recent_runs = list(continuity.get("recent_run_summaries") or [])[:3]
    if recent_runs:
        lines.append("Recent visible carry-over (newest first):")
        for item in recent_runs:
            run_parts = [
                f"status={item.get('status') or 'unknown'}",
                f"finished_at={item.get('finished_at') or 'unknown'}",
            ]
            if item.get("capability_id"):
                run_parts.append(f"cap={item.get('capability_id')}")
            lines.append("- " + " | ".join(run_parts))
    return "\n".join(lines)

def _recent_transcript_section(
    session_id: str | None,
    *,
    limit: int,
    include: bool,
) -> str | None:
    """Legacy flat-text fallback — used only when structured messages are not viable."""
    if not session_id or not include:
        return None
    # 2026-06-09: growing-window (cache-fix). Se kommentar i
    # _build_structured_transcript_messages.
    history = chat_session_messages_since_last_compact(session_id, max_total=4000)
    if not history:
        history = recent_chat_session_messages_by_user_turns(
            session_id, user_turns=max(limit, 1), max_total=4000,
        )
    if not history:
        return None
    lines = [
        "Recent transcript slice:",
        "Newest line is last.",
        "Tool lines are internal Jarvis-only observations, not user-visible chat.",
    ]
    window = history
    # CACHE-FIX (2026-06-30): recency-UAFHÆNGIG rendering (samme rod-årsag som
    # _build_structured_transcript_messages — se dér). Alle tool-results: stabil
    # summary, ét fast budget → byte-identiske tur efter tur → cachen holder.
    try:
        from core.runtime.settings import load_settings as _ls_render
        _tool_hist_cap = int(getattr(_ls_render(), "tool_result_history_max_chars", 1500))
    except Exception:
        _tool_hist_cap = 1500
    from core.services.agentic_checkpoints import _unclassified_checkpoint_restricted as _model_projection_enabled
    _model_projection = _model_projection_enabled()
    for index, item in enumerate(window):
        raw_role = item["role"]
        if raw_role == "tool" and _model_projection:
            lines.append("Internal tool result: Resultatet kan ikke bruges i et synligt svar.")
            continue
        if raw_role == "approval_request" and _model_projection:
            lines.append("Godkendelsesudfald kan ikke verificeres.")
            continue
        if raw_role != "user" and _model_projection:
            lines.append("Et tidligere svar kan ikke verificeres.")
            continue
        if raw_role == "user":
            role = "User"
        elif raw_role == "tool":
            role = "Internal tool result"
        else:
            from core.services.identity_composer import get_entity_name as _gnr
            role = _gnr()
        content = render_tool_result_for_prompt(
            str(item.get("content") or ""),
            expand=False,
            max_chars=_tool_hist_cap,
        )
        lines.append(f"{role}: {content}")
    return "\n".join(lines)

_SPEAKER_CACHE: dict[str, str] = {}

_ROLE_LABELS = {"member": "medlem", "guest": "gæst"}

def _resolve_speaker_display(user_id: str) -> str:
    """Map a chat_messages.user_id (Discord ID, etc.) to et afsender-præfiks med
    navn + rolle (Spor D, 16. jun).

    - Owner → kun navn ("Bjørn") — han ved det er sig selv.
    - Member/anden kendt rolle → "Navn (medlem)".
    - Ukendt user_id (ikke i users.json) → "Gæst (ukendt)" — så Jarvis VED at en
      fremmed taler i en fælleskanal (genkendelse + tillids-kalibrering; Spor A's
      lås forhindrer at gæsten kan få ham til at handle).
    - Tom user_id → "" (intet præfiks).

    Cached in-process. Bruges kun til multi-user prompt-bevidsthed i fælleskanaler;
    persisteres aldrig i selve chat-historikken.
    """
    if not user_id:
        return ""
    if user_id in _SPEAKER_CACHE:
        return _SPEAKER_CACHE[user_id]
    label = ""
    try:
        from core.identity.users import find_user_by_discord_id
        u = find_user_by_discord_id(user_id)
        if u is None:
            label = "Gæst (ukendt)"
        else:
            name = (getattr(u, "name", "") or "").strip()
            role = (getattr(u, "role", "") or "").strip().lower()
            if not name:
                label = "Gæst (ukendt)"
            elif role and role != "owner":
                label = f"{name} ({_ROLE_LABELS.get(role, role)})"
            else:
                label = name
    except Exception:
        label = ""
    _SPEAKER_CACHE[user_id] = label
    return label

def _build_structured_transcript_messages(
    session_id: str | None,
    *,
    limit: int,
    include: bool,
    bivirkninger: bool = True,
) -> list[dict[str, str]]:
    """Build structured chat messages from recent transcript.

    ``bivirkninger=False`` er for LAESERE der kun vil maale (desks kontekst-
    ring). Uden den startede en visnings-poll komprimeringen og kunne omskrive
    markoeren med et synkront LLM-kald — se chat.py:/context-usage.

    Returns list of {"role": "user"|"assistant", "content": "..."} dicts.
    Tool messages are compressed into the preceding assistant message as
    a short summary line, so they don't consume separate message slots.
    """
    if not session_id or not include:
        return []
    # 2026-06-09 (cache-fix revision): switched to growing-window since-compact.
    #
    # The user-turn-anchored fetch (committed earlier in the day) garanterer
    # at "60 user-turns" betyder 60 reelle samtale-runder, ikke 60 tool-rows.
    # MEN den er en *sliding* window — hver ny besked drop'er den ældste, så
    # transcript-prefix er ALDRIG identisk turn-til-turn. Det dræbte DeepSeek
    # prompt-cache (live hit rate 3-5% observeret) fordi ~90% af input-tokens
    # er transcript.
    #
    # Growing-window er den korrekte tradeoff: transcript vokser indtil
    # compact-marker rammer (200K-tærskel), og imellem er prefix stabilt så
    # cachen rammer ~80%+. Compact-systemet håndterer trimming.
    #
    # Fallback til paired-fetch kun hvis growing returnerer ingenting
    # (defensive).
    history = chat_session_messages_since_last_compact(session_id, max_total=4000)
    if not history:
        # "Siden compact" er tomt. To tilfælde:
        #  (a) Sessionen ER compacted (et compact_marker findes) men intet ligger EFTER det —
        #      markøren skrives med højeste id, så lige efter compaction er vinduet tomt. Her må
        #      vi IKKE loade hele 60-user-turn-vinduet: summary'en (prepended nedenfor) dækker
        #      det gamle, og et ubundet load er cache-uvenligt + redundant (Bjørn 2026-06-23).
        #      Load kun et lille bundet recent-vindue (2× keep_recent verbatim-turns).
        #  (b) Aldrig-compacted session → behold det fulde 60-turn-fallback.
        from core.services.chat_sessions import get_compact_marker
        _keep_recent = 20
        try:
            from core.runtime.settings import load_settings as _ls_keep
            _keep_recent = int(_ls_keep().context_keep_recent or 20)
        except Exception:
            pass
        if get_compact_marker(session_id):
            history = recent_chat_session_messages(session_id, limit=2 * _keep_recent)
        else:
            history = recent_chat_session_messages_by_user_turns(
                session_id, user_turns=max(limit, 1), max_total=4000,
            )
    if not history:
        return []

    # Afbrydelses-noten er en besked til MENNESKET — den maa ikke ind i det
    # modellen ser. Maalt 5/9: tre stubs i traek i én session fik DeepSeek til at
    # skrive den SAMME saetning igen paa en almindelig prompt (komplet
    # delta-stroem, first_pass completed, nul tool-kald). Ét aegte cut avlede
    # derfra en uendelig raekke af falske. Se `interruption_notice`.
    try:
        from core.services.interruption_notice import strip_interruption_notices
        history = strip_interruption_notices(history)
        if not history:
            return []
    except Exception:
        pass

    # 3/10-2026: samme behandling af vaerns-noterne. Fire af dem er i jeg-form,
    # tre bar en invitation («Sig til»), og alle fem naaede modellen fordi de
    # appender til `_a_parts` — som ER naeste rundes model-input. Filtreret i
    # samme tur af `_exchange_text`; her paa tvaers af ture, saa en note gemt i
    # gaar ikke bliver et moenster modellen efterligner i dag.
    try:
        from core.services.visible_run_guard_notices import (
            fjern_menneske_noter_fra_historik,
        )
        history = fjern_menneske_noter_fra_historik(history)
        if not history:
            return []
    except Exception:
        # Modulet har ingen modul-logger, saa den hentes her. Et bart
        # `logger.warning` ville kaste NameError INDE i handleren og goere en
        # filterfejl til et nedbrud — praecis den fejlform vagten mod tavse
        # undtagelser findes for.
        import logging
        logging.getLogger(__name__).warning(
            "transcript: kunne ikke filtrere vaerns-noter", exc_info=True)

    # Cache-bevidst microcompact (19/9-2026): gamle tool-resultater stubbes bag
    # en KLAEBENDE graense, der kun rykker naar cachen maalt er kold (≥ 3 t).
    # Den gamle regel stubbede efter 60 min — midt i en varm cache — og slap
    # stubbene igen ved naeste tur: to cache-brud pr. pause. Se microcompact.
    # Kun en rigtig prompt-bygning maa flytte graensen; ring-pollen maaler.
    try:
        from core.context.microcompact import apply_cache_aware_microcompact
        history, _microcompact_stats = apply_cache_aware_microcompact(
            history, session_id=str(session_id or ""), persist=bivirkninger,
        )
    except Exception:
        pass

    # Phase 1: Merge consecutive tool messages into the preceding assistant turn.
    # Tool results become a short "[tool_name: status/summary]" annotation.
    window = history
    # ── CACHE-FIX (2026-06-30): recency-UAFHÆNGIG tool-result-rendering ───────
    # FØR (2026-06-09): seneste 20 tool-results fik expand=True/4000 tegn, ældre
    # expand=False/1200. Et resultat der gled fra "seneste 20" → "ældre" (bare
    # fordi samtalen voksede én tur) gen-renderedes fra 4000→1200 → DE SAMME
    # historik-bytes ændrede sig hver tur → DeepSeek-cache-prefixet brækkede fra
    # det punkt (verificeret rod-årsag: tool-tunge sessioner ~28% hit vs ~90% loft).
    # NU: ALLE historiske tool-results renderes ens (stabil summary, ét fast
    # budget) → byte-identiske tur efter tur → cachen holder. Fuldt resultat er på
    # disk (read_tool_result); nuværende turs resultater er fulde via followup-
    # exchanges. Append-only-immutabilitet = forskningskonsensus (Manus/Anthropic/
    # arXiv "Don't Break the Cache"). Budget er tunbart via settings.
    try:
        from core.runtime.settings import load_settings as _ld_trh
        _tool_hist_cap = int(getattr(_ld_trh(), "tool_result_history_max_chars", 1500))
    except Exception:
        _tool_hist_cap = 1500
    # ── COLD-TIER (flag-gated): tool-results below the session's cold_floor
    # render as a one-line stub (from the reference string only, never disk).
    # Read ONCE per build so _cold_floor is constant through the loop → each
    # historical tool item renders byte-identically turn-to-turn until the floor
    # discretely advances at run-end (a different subsystem). Same cache-safety
    # invariant as the warm path above.
    _cold_on = _lifecycle_enabled()
    _cold_floor = _cold_floor_for(session_id) if _cold_on else 0
    _collapse_on = _round_collapse_enabled()
    _cold_run: list[str] = []   # buffer: konsekutive COLD tool-navne
    from core.services.agentic_checkpoints import _unclassified_checkpoint_restricted as _model_projection_enabled
    _model_projection = _model_projection_enabled()
    merged: list[dict[str, str]] = []
    for index, item in enumerate(window):
        raw_role = str(item.get("role") or "")
        # `approval_request` er en UI-raekke (godkendelses-kortet i
        # transcriptet), ikke noget nogen sagde. Uden denne spring ville den
        # falde i `else`-grenen nedenfor og blive laest som ASSISTANT-tekst —
        # altsaa som noget jeg selv havde skrevet. Maalt 31/10-2026: grenen
        # daekker alt der ikke er user/tool, saa den antagelse holdt ikke.
        #
        # MEN et AFGJORT kort er ikke UI (22/11-2026). Raekken baerer udfaldet
        # («Godkendt: bash — …»), og naar den blev slettet, stod det efterfoelgende
        # `tool`-svar tilbage som et svar paa ingenting: maalt i samtalen
        # chat-f5a6b0d9630c425fb8e4f6220c5fcb81, hvor to kort blev godkendt
        # 22:37 — 10-15 min efter turen havde svaret — og resultatet landede som
        # bare tool-raekker uden en tur der bad om dem. Naeste tur kunne ikke se
        # at kommandoen var koert EFTER turen var doed.
        #
        # Kun naar kortet FAKTISK efterlader et tool-svar maa det fylde: maalt i
        # samme session havde 7 af 19 afgjorte kort et tool-svar som naeste raekke.
        # De oevrige 12 blev laest af den levende tur og forklarer intet — at
        # skrive dem ind ville vaere 12 linjer stoej for nul betydning.
        #
        # UNDTAGELSE: et afslag eller udloeb har pr. definition intet tool-svar
        # (handlingen skete aldrig), og netop dét skal naeste tur vide — ellers
        # kan den finde paa at koere den igen som om intet var sket.
        if raw_role == "approval_request":
            if _model_projection:
                merged.append({"role": "user", "content": "Godkendelsesudfald kan ikke verificeres."})
                continue
            _udfald = _approval_udfald(item)
            if _udfald == "pending":
                continue
            if _udfald == "approved" and not _efterfoelges_af_tool(window, index):
                continue
            merged.append({
                "role": "user",
                "content": f"{_TOOL_INPUT_FRAME} {_approval_udfald_tekst(item)}",
            })
            continue
        # render_tool_result_for_prompt was being called for *all* roles with
        # max_chars=240, which silently chopped any user/assistant message
        # over 240 chars (Mini-Jarvis's 467-char replies showed up to Jarvis
        # as "tjekke nær…"). The tool-summary truncation only makes sense for
        # actual tool messages — apply it only there. User/assistant text
        # gets normal whitespace normalization and the per-role cap below.
        raw_content = str(item.get("content") or "")
        if raw_role == "tool" and _model_projection:
            raw_content = "Resultatet kan ikke bruges i et synligt svar."
        elif raw_role != "user" and _model_projection:
            # Old assistant prose may paraphrase tool values; its source set is
            # unknown. Keep a truthful placeholder until source-bound replay.
            raw_content = "Et tidligere svar kan ikke verificeres."
        _mid = int(item.get("id", 0) or 0) if raw_role == "tool" else 0
        _is_cold_tool = bool(
            raw_role == "tool" and _cold_on and _mid and _mid <= _cold_floor
        )
        # Sekvensen af konsekutive COLD-results er brudt → flush bufferen som
        # ét rundesummary, FØR den aktuelle besked renderes.
        if _collapse_on and _cold_run and not _is_cold_tool:
            _summary = _render_collapsed_round(_cold_run)
            _cold_run = []
            if _summary:
                if _tool_results_as_input():
                    merged.append({"role": "user",
                                   "content": f"{_TOOL_INPUT_FRAME} {_summary}"})
                elif merged and merged[-1]["role"] == "assistant":
                    merged[-1]["content"] += f"\n({_summary})"
                else:
                    merged.append({"role": "assistant", "content": f"({_summary})"})
        if raw_role == "tool":
            # cold = id <= floor (warm = id > floor) — matches the lifecycle
            # module's accounting convention (compute_new_floor: warm=id>floor,
            # _candidate_by_tokens returns the ceiling-crossing id as cold).
            if _is_cold_tool:
                content = render_tool_result_for_prompt(
                    raw_content, expand=False, stub=True,
                )
                if _collapse_on:
                    # Buffer i stedet for at udsende: hele sekvensen bliver til
                    # ét summary når den brydes (eller ved vinduets slut).
                    _cold_run.append(_tool_name_from_stub(content))
                    continue
            else:
                content = render_tool_result_for_prompt(
                    raw_content,
                    expand=False,            # stabil summary-form (fuldt på disk)
                    max_chars=_tool_hist_cap,  # recency-UAFHÆNGIGT fast budget
                )
        else:
            content = " ".join(raw_content.split()).strip()
        if not content:
            continue

        if raw_role == "tool":
            # Compress tool result into a short annotation (samme faste cap)
            tool_summary = content[:_tool_hist_cap]
            if _tool_results_as_input():
                # ── TRANSSKRIPT-HULLET (Bjørn 18. aug 2026) ──────────────────
                # FØR blev historiske tool-resultater flettet ind i den foregående
                # ASSISTANT-besked som "\n(<resultat>)". Dermed lærte Jarvis' egen
                # historik ham at assistent-beskeder INDEHOLDER tool-output — og
                # den dag han fabrikerede fem tool-resultater var det ikke
                # opfindsomhed, men mønster-fuldførelse af hans eget transskript.
                # Et tool-resultat er INPUT til modellen, ikke noget den har sagt.
                # Nu bæres de på user-siden med en eksplicit ramme. Fase 2 nedenfor
                # merger på hinanden følgende same-role, så alternations-kravet
                # holder og intet indhold tabes.
                merged.append({
                    "role": "user",
                    "content": f"{_TOOL_INPUT_FRAME} {tool_summary}",
                })
            elif merged and merged[-1]["role"] == "assistant":
                # Gammel adfærd (flag slået fra): annotation på forrige assistant-besked
                merged[-1]["content"] += f"\n({tool_summary})"
            else:
                # No preceding assistant message — attach to a synthetic one
                merged.append({"role": "assistant", "content": f"({tool_summary})"})
            continue

        if raw_role == "user":
            # Truncate user messages. 8000 chars (~2000 tokens) per message —
            # bumped 2026-06-09 fra 2400 nu hvor visible lane kører 1M context.
            # Giver Bjørn rigelig plads til multi-paragraph briefs uden silent
            # chopping; selv 60 turns × 8000 chars = 480k chars = ~120k tokens,
            # langt under 1M-budget.
            if len(content) > 8000:
                content = content[:7997].rstrip() + "…"
            # Multi-user awareness: when a user_id is recorded for the message,
            # resolve to display name and prefix the content. Without this, in a
            # shared channel (Discord public, multi-member workspace) the model
            # cannot tell which human is speaking — Bjørn vs Michelle look
            # identical to it. The prefix is plain prose, not a marker.
            uid = str(item.get("user_id") or "").strip()
            if uid:
                speaker = _resolve_speaker_display(uid)
                if speaker:
                    content = f"{speaker}: {content}"
            created_at = str(item.get("created_at") or "")
            content = _prefix_absolute_transcript_time(content, created_at)
            if len(content) > 8000:
                content = content[:7997].rstrip() + "…"
            merged.append({
                "role": "user", "content": content, "created_at": created_at,
            })
        else:
            # assistant — symmetric 8000-char cap (bumped 2026-06-09 fra 2400)
            # så Jarvis' egne tidligere svar ikke truncates mid-sentence i hans
            # egen working memory. Samme rationale som user-cap: 1M context har
            # rigelig headroom.
            if len(content) > 8000:
                content = content[:7997].rstrip() + "…"
            created_at = str(item.get("created_at") or "")
            content = _prefix_absolute_transcript_time(content, created_at)
            if len(content) > 8000:
                content = content[:7997].rstrip() + "…"
            assistant_msg: dict[str, str] = {
                "role": "assistant", "content": content, "created_at": created_at,
            }
            # Thinking-mode replay: Deepseek v4-pro/reasoner kræver at
            # reasoning_content fra prior assistant-turns sendes med tilbage.
            # Vi gemmer det nu pr. message i chat_messages.reasoning_content;
            # threades her ind i transcript-output så API'et får det.
            r_content = "" if _model_projection else str(item.get("reasoning_content") or "").strip()
            if r_content:
                # Capper reasoning ved 2400: Deepseek thinking-mode KRÆVER at
                # feltet er der (400 uden — se 949712ba), men bryder sig ikke
                # om hvor langt det er. 52d6563e bumpede til 8000 sammen med
                # tekst-caps ("1M har headroom") — målt 19. aug 2026 kostede
                # det 14,6k tokens STALE tænkning pr. tur (31% af transkriptet)
                # i ren TTFT-last. Cappen er konstant/recency-uafhængig →
                # byte-stabil tur-til-tur (cache-invarianten holder).
                if len(r_content) > 2400:
                    r_content = r_content[:2397].rstrip() + "…"
                assistant_msg["reasoning_content"] = r_content
            # MN-004 (Bjoern 9/12-2026): kontinuitetstilstanden skal overleve at
            # beskeden bygges forfra. Transcriptet laver et NYT dict med kun
            # role/content/created_at, saa markeringen baeres eksplicit over —
            # ellers laeses en tabt tur som bevaret i naeste gennemloeb.
            for _felt in ("reasoning_provenance", "reasoning_translated"):
                if not _model_projection and _felt in item:
                    assistant_msg[_felt] = item[_felt]
            merged.append(assistant_msg)

    # Halen: slutter vinduet midt i en cold-sekvens, ville den ellers forsvinde
    # lydløst — og så ville Jarvis ikke ane at der HAR været aktivitet der.
    if _collapse_on and _cold_run:
        _summary = _render_collapsed_round(_cold_run)
        _cold_run = []
        if _summary:
            if _tool_results_as_input():
                merged.append({"role": "user",
                               "content": f"{_TOOL_INPUT_FRAME} {_summary}"})
            elif merged and merged[-1]["role"] == "assistant":
                merged[-1]["content"] += f"\n({_summary})"
            else:
                merged.append({"role": "assistant", "content": f"({_summary})"})

    # Phase 2: Ensure alternating user/assistant turns (required by some models).
    # Drop messages that break alternation rather than fabricating filler.
    result: list[dict[str, str]] = []
    expected_role = None  # None means either is fine
    for msg in merged:
        role = msg["role"]
        if expected_role is None:
            result.append(msg)
            expected_role = "assistant" if role == "user" else "user"
        elif role == expected_role:
            result.append(msg)
            expected_role = "assistant" if role == "user" else "user"
        else:
            # Same role twice — merge with previous if possible
            if result and result[-1]["role"] == role:
                result[-1]["content"] += "\n" + msg["content"]
            else:
                result.append(msg)
                expected_role = "assistant" if role == "user" else "user"

    # Legacy summaries can paraphrase tool values without source provenance.
    # Do not replay or create them while either security pilot is active.
    # ── Compact marker injection ───────────────────────────────────────────
    if session_id and not _model_projection:
        # Facade-opslag (monkeypatch-søm): tests patcher
        # prompt_contract._get_compact_marker_for_transcript /
        # ._maybe_auto_compact_session og forventer at denne (udskilte) bygger
        # ser patchen. Bare-navn ville ramme dette moduls global → usynlig patch.
        from core.services import prompt_contract as _pc
        if bivirkninger:
            marker_summary = _pc._get_compact_marker_for_transcript(session_id)
        else:
            # Kun laes: ingen mismatch-tjek, ingen omskrivning.
            try:
                from core.services.chat_sessions import get_compact_marker
                marker_summary = get_compact_marker(session_id)
            except Exception:
                marker_summary = None
        if marker_summary:
            result = [
                {
                    "role": "user",
                    "content": f"[Komprimeret historik fra tidligere i samtalen:\n{marker_summary}]",
                },
                {"role": "assistant", "content": "Forstået."},
            ] + result

        # ── Auto-compact check ─────────────────────────────────────────────
        # Kun naar transskriptet bygges til en PROMPT. Maalt 15/9-2026 16:18:49:
        # komprimeringen startede midt i en agentisk runde, hvor ingen prompt
        # blev bygget — udloest af desks ring-poll (hvert 6. s, hvert 1,2 s
        # mens der komprimeres).
        if bivirkninger:
            try:
                from core.runtime.settings import load_settings as _load_compact_settings
                _compact_settings = _load_compact_settings()
                _pc._maybe_auto_compact_session(session_id, result, _compact_settings)
            except Exception:
                pass

    return result

_ROUND_COLLAPSE_KEY = "tool_result_round_collapse"


def _round_collapse_enabled() -> bool:
    """Kollaps konsekutive COLD tool-results til ÉT rundesummary. Default OFF.

    Codex' A/B/C-eksperiment 20. aug 2026 (samme transcript, samme slutbesked,
    samme model — kun rendering varieret):

    | arm                          | prompt-tok | median synlig tekst |
    |------------------------------|-----------:|--------------------:|
    | A nuværende (individuelle)   |    125.047 |             26,41 s |
    | B kollapset pr. runde        |    105.186 |              9,21 s |
    | C kollapset + padding til A  |    125.047 |              6,31 s |

    C gav evidens for en indholdseffekt: identisk tokenvægt med A, men 4×
    hurtigere til synlig tekst. Padding er dog ikke semantisk neutral, så det
    er ikke et rent bevis. Hver stub bærer et 32-tegns UUID, et 40-tegns
    indholdsfragment og "(read_tool_result)"; 337 af dem ligner 337 ting der
    kan slås op. Alle ni replay-kald brugte hele reasoning-budgettet, også
    efter kollaps, så replay-resultatet kan ikke tilskrives stubs alene.

    A og B gav begge 3/3 korrekte attributioner; B mistede ingen målbar
    kvalitet. Eksperimentet er dog n=3, og C's padding er ikke semantisk
    neutral — derfor bag flag, ikke som default.

    CACHE-INVARIANTEN HOLDER: grupperingen udledes KUN af beskedrækkefølgen og
    cold_floor. Begge er faste gennem en prompt-build og mellem floor-
    avanceringer (som kun sker diskret ved run-slut), så de samme historik-
    bytes renderes identisk tur efter tur. Det er samme garanti som den
    eksisterende cold-stubbing — IKKE recency-baseret pruning, som brækkede
    DeepSeek-cachen 30. juni (28% hit vs 90% loft).
    """
    try:
        from core.runtime.db_core import get_runtime_state_bool
        return get_runtime_state_bool(_ROUND_COLLAPSE_KEY, default=False)
    except Exception:
        return False


def _tool_name_from_stub(stub: str) -> str:
    """Træk tool-navnet ud af en cold-stub. Formatet er
    `[tool_result:<id> — <navn>: <snippet> (read_tool_result)]`.
    Ukendt form → "værktøj", så et enkelt afvigende format ikke vælter noget."""
    try:
        head = stub.split("—", 1)[1]
        return head.split(":", 1)[0].strip() or "værktøj"
    except Exception:
        return "værktøj"


def _render_collapsed_round(tool_names: list[str]) -> str:
    """Ét deterministisk summary for en sekvens af kollapsede cold-results.

    Bevarer HVAD der skete (antal + hvilke værktøjer), fjerner det der skaber
    støj: de individuelle UUID'er og indholdsfragmenterne. Sorteret efter
    antal, så outputtet er stabilt for samme input — cache-kravet.
    """
    if not tool_names:
        return ""
    counts: dict[str, int] = {}
    for n in tool_names:
        counts[n] = counts.get(n, 0) + 1
    parts = [f"{n}×{c}" if c > 1 else n
             for n, c in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))]
    return (f"[{len(tool_names)} tidligere værktøjskald: {', '.join(parts)} "
            f"— resultater beskåret]")


def _get_compact_marker_for_transcript(session_id: str) -> str | None:
    """Fetch the most recent compact marker for this session (monkeypatchable).

    Lag D: Before returning, runs compact-mismatch detection on recent user
    messages. If the user has corrected a compaction claim, auto-regenerates
    the marker and returns the corrected version.
    """
    try:
        from core.services.chat_sessions import get_compact_marker
        from core.context.compact_ground_truth import (
            detect_compact_mismatch_in_chat,
            auto_regenerate_compact_marker,
        )

        # Check if user messages contradict the compact marker
        mismatches = detect_compact_mismatch_in_chat(session_id)
        if mismatches:
            high_confidence = any(m.get("confidence") == "high" for m in mismatches)
            if high_confidence:
                import logging as _lg
                _lg.getLogger(__name__).info(
                    "compact_heal: session=%s has %d high-confidence mismatches — regenerating",
                    session_id, sum(1 for m in mismatches if m.get("confidence") == "high"),
                )
                auto_regenerate_compact_marker(session_id)

        # Return the (possibly regenerated) marker
        return get_compact_marker(session_id)
    except Exception:
        return None

# Dedup: kun én baggrunds-compaction ad gangen pr. session.

_compact_inflight: set[str] = set()

_compact_inflight_lock = _threading_mod.Lock()

# ── Komprimering: flyttet til core.context.kompaktering (18/9-2026) ────────
#
# Navnene staar her som tynde soem, fordi tests patcher dem via
# prompt_contract (`_pc._run_session_compaction`) og kalder
# `_make_structured_summariser` direkte.

def _make_structured_summariser(focus: str | None = None, *, session_id: str | None = None):
    from core.context.kompaktering import StruktureretOpsummering
    return StruktureretOpsummering(focus, session_id=session_id)


def _run_session_compaction(
    session_id: str,
    keep_recent: int,
    *,
    low_water_tokens: int = 15_000,
    focus: str | None = None,
) -> None:
    """Baggrundstraaden. Selve arbejdet sker i kompaktering.komprimer_session;
    her ryddes flagene op, hvordan det end gaar."""
    _ = keep_recent  # afloest af en token-baseret hale; beholdt for kalderne
    try:
        from core.context.kompaktering import komprimer_session
        result = komprimer_session(
            session_id, udloeser="auto", focus=focus, low_water_tokens=low_water_tokens,
        )
        if result is not None:
            try:
                from core.services.finitude_runtime import note_context_compaction
                note_context_compaction(
                    session_id=session_id,
                    freed_tokens=int(result.freed_tokens or 0),
                    summary_text=str(result.summary_text or ""),
                )
            except Exception:
                pass
    except Exception as exc:
        import logging as _log
        _log.getLogger(__name__).warning("auto_compact_session failed: %s", exc)
    finally:
        with _compact_inflight_lock:
            _compact_inflight.discard(session_id)
        # Det delte flag skal ogsaa ned — ellers lyser indikatoren i den ANDEN
        # proces til TTL'en udloeber. Se compaction_signal.
        from core.context import compaction_signal as _cs
        _cs.marker_slut(session_id)

def _maybe_auto_compact_session(
    session_id: str,
    current_messages: list[dict],
    settings,
) -> None:
    """Trigger session compact hvis transcript-tokens overstiger tærsklen — i BAGGRUNDEN.

    2026-06-23 (Bjørn): summariserings-LLM-kaldet kørte FØR synkront på prompt-assembly-
    hot-path → blokerede brugerens tur i flere sekunder når det udløstes. Nu spawnes det i
    en baggrundstråd (deduppet pr. session): den nuværende tur fortsætter uændret (trimmen
    beskytter den), og den NÆSTE tur nyder godt af det skrevne compact_marker.
    """
    from core.context.token_estimate import estimate_messages_tokens
    from core.context.compaction_policy import compaction_decision
    from core.services.model_context import model_context_window

    # Model-BEVIDST beslutning (2026-07-18 live-compaction spec):
    #  PRIMÆR   = absolut opmærksomheds-budget (35k), model-UAFHÆNGIG → holder Jarvis skarp
    #             selv på deepseek-flash's 1M-vindue (den gamle max(130k, frac×1M)=650k fyrede
    #             ALDRIG → hele historikken blev sendt hver tur).
    #  SIKKERHED = model-vindue × safety_fraction (backstop; skalerer glm-5.1 256k / flash 1M).
    _budget = int(getattr(settings, "context_attention_budget_tokens", 35_000) or 35_000)
    _low = int(getattr(settings, "context_attention_low_water_tokens", 15_000) or 15_000)
    _safety = float(getattr(settings, "context_compact_safety_fraction", 0.85) or 0.85)
    # Den faste system-prefix tælles MED (målt 9/11-2026).
    #
    # Triggeren målte kun det rendrede transcript, mens requesten også bærer
    # identitet, regler, værktøjskatalog og hukommelses-sektioner. Målt på en
    # levende kørsel: assembly 25.623 tokens, request 442.449 tegn ≈ 110.000
    # tokens — triggeren så 77 % af konteksten og fyrede ved «80k» når den
    # reelle kontekst var ~105k. Derfor faldt konteksten aldrig til det niveau
    # budgettet lover: efter komprimering stod den på fast-prefix + markør.
    #
    # `stable_prefix_tokens` er self-safe og giver 0 ved fejl, så et manglende
    # estimat falder tilbage til den gamle adfærd frem for at blokere turen.
    from core.services.prompt_overhead import stable_prefix_tokens

    _prefix_tokens = stable_prefix_tokens(
        provider=str(getattr(settings, "visible_model_provider", "") or ""),
        model=str(getattr(settings, "visible_model_name", "") or ""),
        session_id=session_id,
    )
    decision = compaction_decision(
        estimate_messages_tokens(current_messages) + int(_prefix_tokens),
        provider=str(getattr(settings, "visible_model_provider", "") or ""),
        model=str(getattr(settings, "visible_model_name", "") or ""),
        attention_budget=_budget,
        low_water=_low,
        safety_fraction=_safety,
        model_window_fn=model_context_window,
    )
    if not decision.should_compact:
        return
    # Sidste forsoeg gav ingen fremdrift, og intet nyt er kommet: et nyt
    # forsoeg er samme kald med samme udfald. Start ikke engang en traad.
    from core.context.kompaktering import staar_fast
    if staar_fast(session_id):
        return
    with _compact_inflight_lock:
        if session_id in _compact_inflight:
            return
        _compact_inflight.add(session_id)
    # Spejl flaget til det delte lager. `_compact_inflight` er pr. proces, og
    # prompten bygges baade i jarvis-api og jarvis-runtime — desk spoerger kun
    # den ene. Se compaction_signal for maalingen der viste det.
    from core.context import compaction_signal as _cs
    _cs.marker_start(session_id)
    try:
        # Facade-opslag (monkeypatch-søm): tests patcher
        # prompt_contract._run_session_compaction og forventer at baggrundstråden
        # kalder patchen. Bare-navn ville ramme dette moduls global.
        from core.services import prompt_contract as _pc
        # Bær den synlige kørsels kontekst med i tråden (målt 10/10-2026).
        #
        # Tråden startede uden `copy_context()`, så den arvede ikke
        # `run_autonomy_context._run_id`. `compact_llm._er_hans_tur()` læser
        # netop den, svarede falsk, og komprimeringen faldt til cheap lane —
        # hvis korte svar (29.466 af 60.000 under 60 tokens) kvalitetsgaten
        # afviser, hvorefter den mekaniske fallback tager over.
        # Målt i `compaction_log`: 34 af 110 komprimeringer over 30 dage.
        #
        # Samme mønster som `prompt_memory_recall` (baggrundsarbejde der skal
        # se den session og det workspace det arbejder på). Tråden læser og
        # opsummerer — den udfører ingen værktøjer, så konteksten bærer ingen
        # autorisation videre.
        _kompakt_ctx = _contextvars.copy_context()
        _threading_mod.Thread(
            target=_kompakt_ctx.run,
            args=(_pc._run_session_compaction, session_id,
                  int(getattr(settings, "context_keep_recent", 20) or 20)),
            kwargs={"low_water_tokens": decision.low_water_target},
            name=f"compact-{str(session_id)[:12]}", daemon=True,
        ).start()
    except Exception:
        with _compact_inflight_lock:
            _compact_inflight.discard(session_id)
        _cs.marker_slut(session_id)
