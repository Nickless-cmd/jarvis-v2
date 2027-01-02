"""Per-turn tool selection.

Returns a ToolSelection containing the names of tools to send with full
schema this turn.

Tre udfald, ikke to: hele registret ved killswitch eller subsystem-fejl, den
fulde selektion (kerne + embedding-picks) naar confidence er over taersklen, og
KUN kernen naar den er under. Den sidste gren er ikke en fejl-fallback — den er
normal tilstand for chitchat, og modellen kan hente resten med
`load_more_tools`. Denne docstring paastod tidligere at lav confidence gav hele
registret; det holdt ikke laengere efter grenen blev aendret (maalt 14/11-2026).
"""
from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from core.eventbus.bus import event_bus
from core.runtime.db import connect
from core.runtime.settings import RuntimeSettings

logger = logging.getLogger(__name__)

_QUESTION_WORDS_DA_EN = {
    "hvor", "hvad", "hvem", "hvorfor", "hvordan", "hvornår",
    "what", "where", "why", "how", "who", "when",
}
_AFFIRMATIONS = {"ja", "nej", "ok", "okay", "godt", "go", "sure", "yes", "no"}

# Hardcoded fallback when call-log is empty and pinned set isn't loaded.
_BOOTSTRAP_FALLBACK_CORE = [
    "read_file", "write_file", "edit_file", "grep", "list_dir",
    "bash", "pause_and_ask", "remember_this", "recall_memories",
    "search_memory", "web_search", "decision_create",
    "todo_add", "load_more_tools",
    "git_status", "git_log", "git_diff",
    "discord_channel", "send_message",
    "scheduled_task_create", "goal_create",
    "search_sessions", "todo_complete", "web_fetch",
]


@dataclass
class ToolSelection:
    selected_names: list[str]
    always_core: list[str] = field(default_factory=list)
    embedding_picks: list[str] = field(default_factory=list)
    confidence: float | None = 0.0
    threshold: float | None = 0.0
    fallback_used: bool = False
    fallback_reason: str = ""
    elapsed_ms: int = 0
    reason: str = ""


# Handleverber, dansk og engelsk. `\w{0,3}` daekker boejninger (laeg→laegge,
# send→sender) uden at «find» ogsaa rammer «findings».
_IMPERATIVE_VERBS = re.compile(
    r"\b(vis|hent|send|find|søg|opret|slet|skriv|læs|læg|kør|tjek|ret|lav|gem|"
    r"flyt|kopiér|kopier|skift|sæt|kald|print|tilføj|fjern|start|stop|åbn|luk|"
    r"byg|deploy|commit|push|pull|check|run|show|list|get|read|write|fix|add|"
    r"open|make|move|copy)\w{0,3}\b"
)


def _clarity_signal(msg: str) -> float:
    """Hvor sandsynligt er det at turen har brug for et vaerktoej?

    Maalt 6/9-2026 mod GRUNDSANDHED — 1.200 beskeder, hvor labelen er om det
    NAESTE assistent-svar i samme session faktisk indeholdt `tool_use`. Samme
    tabel, samme session, ordnet paa id: ingen tidsmatch paa tvaers.

    Den GAMLE formel gav +0,15 for at vaere et SPOERGSMAAL og intet for en
    befaling. Resultatet var ikke bare svagt — det var VENDT OM:

        gammel formel   snit m/vaerktoej 0,688 · uden 0,691 · forskel −0,0035

    Den gav altsaa ikke-vaerktoejs-beskeder en anelse HOEJERE score. Og
    signalet vejer 40 % af confidence.

    Grunden er sprogets form: en vaerktoejs-forespoergsel er naesten altid en
    BEFALING — «vis mig de seneste commits», «send en mail», «laeg et moede
    ind» — mens spoergsmaal ofte bare er samtale. Maalt paa de 1.200:

        spoergsmaal     38,8 % af vaerktoejs-ture mod 36,8 % uden  → +2,0 %
        imperativ       43,4 %                    mod 26,2 %      → +17,1 %

    Jarvis foreslog imperativ + domaeneord (fil/kalender/commit) for at holde
    «sig hej til Michelle» ude. Praecisionen er bedre, men konjunktionen
    daekker kun 16,3 % af vaerktoejs-turene mod 43,4 % — den taber mere i
    recall end den vinder. Maalt: +8,9 % mod +17,1 %.

    Bonussen er EKSKLUSIV (imperativ vinder over spoergsmaal), saa budgettet
    ikke bare vokser:

        ny formel       snit m/vaerktoej 0,791 · uden 0,753 · forskel +0,0385
    """
    msg = (msg or "").strip()
    if not msg:
        return 0.0
    words = re.findall(r"\w+", msg.lower())
    if not words:
        return 0.0
    if len(words) == 1 and words[0] in _AFFIRMATIONS:
        return 0.15
    if len(words) < 3:
        return 0.30
    has_q = any(w in _QUESTION_WORDS_DA_EN for w in words) or "?" in msg
    has_imperative = bool(_IMPERATIVE_VERBS.search(msg.lower()))
    bonus = 0.25 if has_imperative else (0.10 if has_q else 0.0)
    base = 0.55 + bonus + min(0.15, len(words) * 0.01)
    return min(1.0, base)


#: Confidence-formlens loft. KONSTANT med vilje.
#:
#: Det var tidligere `adaptive_floor = max(0.30, 0.60 - load_more_rate*2)`, altsaa
#: et loft der faldt naar `load_more`-raten steg. Koblingen var cirkulaer OG
#: havde omvendt fortegn, maalt 14/11-2026:
#:
#:   hoej load_more -> lavere loft -> lavere confidence -> UNDER taersklen
#:                  -> kun 70 kerne-vaerktoejer -> faerre vaerktoejer til raadighed
#:                  -> MERE load_more -> ...
#:
#: Formlen blev skrevet mens grenen under taersklen sendte HELE registret: der
#: betoed et hoejt load_more-tal «udvid». Grenen blev senere aendret til kun at
#: sende kernen (for at spare ~38K tokens paa chitchat), og dermed vendte den
#: samme multiplikator effekten til «indskraenk».
#:
#: Maalt konsekvens: raten gik 0,033 -> 0,102, loftet faldt 0,534 -> 0,396, og
#: taersklen 0,380 laa pludselig over det — 47 % af turene fik kun kernen. Med
#: fast loft 0,60 ville confidence vaere 0,552 BAADE foer og efter 4/11-2026:
#: hele faldet var multiplikatoren. `_clarity_signal` laa stabilt 0,70-0,80 hele
#: perioden, og forholdet confidence/loft 0,89-0,99.
#:
#: Loftet maa derfor ikke afhaenge af et signal hvis eneste aarsag er routerens
#: egen praecision. 0,60 er den vaerdi formlen havde ved rate 0.
_CONFIDENCE_CEILING = 0.60


def _score(user_message: str, *, top_sim: float) -> float:
    """Hvor sikkert rammer beskeden noget UDENFOR kerne-vaerktoejerne?

    To input og intet andet: beskedens form (`_clarity_signal`) og hvor godt den
    rammer kataloget (`top_sim`). Alt der maaler routerens EGEN historik hoerer
    ikke her — se `_CONFIDENCE_CEILING` for maalingen bag.
    """
    msg_clarity = _clarity_signal(user_message)
    similarity_strength = min(top_sim / 0.7, 1.0) if top_sim > 0 else 0.0
    return (msg_clarity * 0.4 + similarity_strength * 0.6) * _CONFIDENCE_CEILING


def _all_tool_names() -> list[str]:
    from core.tools.simple_tools import get_tool_definitions
    return [
        ((d.get("function") or {}).get("name") or d.get("name") or "")
        for d in (get_tool_definitions() or [])
    ]


# Værktøjer der aldrig bliver kaldt FØR de findes.
#
# `_always_core_set` er frekvens-drevet: pinned ∪ top-N over 7 dages
# `tool.invoked`. Et værktøj med nul kald kommer derfor aldrig ind i kernen —
# og kan derfor aldrig blive kaldt første gang. Det er en koldstart-fælde, og
# den rammer især handlings-veje: man svarer først på en mail naar man KAN
# svare, så fraværet af kald er ikke evidens for at værktøjet er overflødigt.
#
# Målt 10/11-2026: `gmail_send` (fuldt implementeret bag approval-kort) og
# `gmail_get` (fuld brødtekst via format=full) stod begge i kataloget og i
# prunerens SAFETY_FLOOR, men hverken i pinned eller i top-N. Router-vejen —
# den der vinder i `turens_vaerktoejer` — gav 68 navne uden dem: jeg kunne se
# emnet på en mail men ikke læse eller besvare den.
#
# Listen er BEVIDST kort: den er til usynlige handlings-veje, ikke en generel
# udvidelse af kernen (hver tilføjelse koster prompt-tokens på hver tur).
# Tilføjer man her, skal `tool_router_always_core_size` kunne rumme det —
# ellers fortrænger man et hyppigt kaldt værktøj, og så er kuren værre end
# sygdommen. Kernen blev målt til 68 af loftet 70 samme dag.
_KOLDSTART_KERNE = ["gmail_get", "gmail_send"]


def _always_core_set(limit: int) -> list[str]:
    """Top-N tools by 7-day call count ∪ pinned set ∪ coldstart, with fallback."""
    from core.services.tool_tagger import get_pinned_set
    try:
        pinned = get_pinned_set()
    except Exception:
        pinned = set()
    try:
        with connect() as c:
            # `datetime('now')` giver MELLEMRUM mellem dato og tid, mens
            # `events.created_at` er ISO med 'T'. 'T' (84) sorterer efter
            # mellemrum (32), saa en mellemrums-graense slipper hele
            # graensedoegnet igennem. Maalt 29/9-2026: 59.779 raekker mod
            # 58.686 med den rigtige form — 1.093 for mange (1,9 %). Samme
            # faelde ramte tre andre maalinger samme doegn.
            rows = c.execute(
                "SELECT json_extract(payload_json, '$.tool') AS tool, COUNT(*) AS n "
                "FROM events WHERE kind = 'tool.invoked' "
                "AND created_at >= replace(datetime('now', '-7 days'), ' ', 'T') "
                "GROUP BY tool ORDER BY n DESC LIMIT ?",
                (max(limit, 200),),
            ).fetchall()
        used_top = [r[0] for r in rows if r[0]][:limit]
    except Exception as exc:
        logger.warning("tool_router._always_core_set query failed: %s", exc)
        used_top = []

    # Bootstrap-nettet skal stadig virke: er BÅDE pinned og kald-loggen tom,
    # er der ingen evidens at bygge en kerne på — så send den hardcodede liste
    # i stedet for en kerne bestaaende af to koldstart-navne.
    if not pinned and not used_top:
        return list(_BOOTSTRAP_FALLBACK_CORE)

    # Koldstart-navnene staar FOERST i `rest`, saa de overlever klippet nedenfor
    # uanset hvor faa kalds-pladser der er tilbage.
    core = list(dict.fromkeys(list(_KOLDSTART_KERNE) + list(pinned) + used_top))

    pinned_in_core = [n for n in core if n in pinned]
    rest = [n for n in core if n not in pinned]
    out = pinned_in_core + rest[: max(0, limit - len(pinned_in_core))]
    return out



def kald_pr_bruger(dage: int = 7) -> dict[str, dict[str, int]]:
    """Hvilke vaerktoejer kalder hver bruger — grundlaget kernen mangler.

    `_always_core_set` ovenfor er ÉN global liste uden bruger- eller
    rolle-dimension. Bjoern 29/9-2026: «andre brugere har andre tool saet..
    vores maaling holder stadig ikke.» Den her svarer ikke paa hvad kernen
    SKAL vaere — den goer det muligt at se om der overhovedet ER forskellige
    saet, foer nogen skaerer kassen efter ét menneskes uge.

    Identiteten laeses fra payloadens rod (`tool_call_telemetry`); kald fra
    foer den aendring har den ikke og lander under ``UKENDT``. Det er med
    vilje synligt: 63 % manglede feltet da det blev maalt.
    """
    ud: dict[str, dict[str, int]] = {}
    try:
        with connect() as c:
            rows = c.execute(
                "SELECT COALESCE(json_extract(payload_json, '$.user_id'), 'UKENDT') AS u, "
                "json_extract(payload_json, '$.tool') AS tool, COUNT(*) AS n "
                "FROM events WHERE kind = 'tool.invoked' "
                "AND created_at >= replace(datetime('now', ?), ' ', 'T') "
                "GROUP BY u, tool ORDER BY u, n DESC",
                (f"-{int(dage)} days",),
            ).fetchall()
    except Exception as exc:
        logger.warning("tool_router.kald_pr_bruger query failed: %s", exc)
        return ud
    for r in rows:
        if not r[1]:
            continue
        ud.setdefault(str(r[0]), {})[str(r[1])] = int(r[2])
    return ud

def _load_more_rate_7d() -> float:
    try:
        with connect() as c:
            decisions = c.execute(
                "SELECT COUNT(*) FROM tool_router_decisions "
                "WHERE created_at >= datetime('now', '-7 days')"
            ).fetchone()[0]
            load_more = c.execute(
                "SELECT COUNT(*) FROM tool_router_load_more "
                "WHERE created_at >= datetime('now', '-7 days')"
            ).fetchone()[0]
        if not decisions:
            return 0.0
        return float(load_more) / float(decisions)
    except Exception:
        return 0.0


def _confidence_buckets(values: list[float], n_buckets: int = 10) -> list[int]:
    buckets = [0] * n_buckets
    for value in values:
        idx = min(n_buckets - 1, max(0, int(float(value) * n_buckets)))
        buckets[idx] += 1
    return buckets


def _count_missed_tools(rows) -> list[dict[str, object]]:
    counts: dict[str, int] = {}
    for row in rows:
        try:
            names = json.loads(row[0] or "[]")
        except Exception:
            names = []
        for name in names:
            if isinstance(name, str) and name:
                counts[name] = counts.get(name, 0) + 1
    return [
        {"name": name, "count": count}
        for name, count in sorted(counts.items(), key=lambda item: item[1], reverse=True)[:10]
    ]


def build_tool_router_surface() -> dict[str, object]:
    """Mission Control surface for tool router state.

    Read-only projection: observes persisted router decisions and config,
    but never invokes tool selection or imports the full tool registry.
    """
    settings = RuntimeSettings()
    now = datetime.now(timezone.utc)
    today_iso = now.strftime("%Y-%m-%dT00:00:00+00:00")
    d7_iso = (now - timedelta(days=7)).isoformat()

    try:
        with connect() as c:
            decisions_today = c.execute(
                "SELECT COUNT(*) FROM tool_router_decisions WHERE created_at >= ?",
                (today_iso,),
            ).fetchone()[0]
            decisions_7d = c.execute(
                "SELECT COUNT(*) FROM tool_router_decisions WHERE created_at >= ?",
                (d7_iso,),
            ).fetchone()[0]
            fallback_7d = c.execute(
                "SELECT COUNT(*) FROM tool_router_decisions "
                "WHERE fallback_used = 1 AND created_at >= ?",
                (d7_iso,),
            ).fetchone()[0]
            load_more_7d = c.execute(
                "SELECT COUNT(*) FROM tool_router_load_more WHERE created_at >= ?",
                (d7_iso,),
            ).fetchone()[0]
            avg_saved = c.execute(
                "SELECT AVG(tokens_saved_estimate) FROM tool_router_decisions "
                "WHERE created_at >= ?",
                (d7_iso,),
            ).fetchone()[0] or 0
            avg_elapsed = c.execute(
                "SELECT AVG(elapsed_ms) FROM tool_router_decisions WHERE created_at >= ?",
                (d7_iso,),
            ).fetchone()[0] or 0
            confidence_rows = c.execute(
                "SELECT confidence FROM tool_router_decisions WHERE created_at >= ?",
                (d7_iso,),
            ).fetchall()
            recent_rows = c.execute(
                "SELECT created_at, user_message_preview, confidence, threshold, "
                "fallback_used, fallback_reason, "
                "json_array_length(selected_names_json) AS selected_count, elapsed_ms "
                "FROM tool_router_decisions ORDER BY id DESC LIMIT 10"
            ).fetchall()
            miss_rows = c.execute(
                "SELECT resolved_names_json FROM tool_router_load_more WHERE created_at >= ?",
                (d7_iso,),
            ).fetchall()
    except Exception as exc:
        logger.warning("tool_router surface query failed: %s", exc)
        return {
            "active": False,
            "mode": "tool-router",
            "enabled": bool(settings.tool_router_enabled),
            "summary": {"error": str(exc)},
            "authority": "db-derived-read-only",
        }

    fallback_rate = (float(fallback_7d) / float(decisions_7d)) if decisions_7d else 0.0
    load_more_rate = (float(load_more_7d) / float(decisions_7d)) if decisions_7d else 0.0
    confidences = [float(r[0]) for r in confidence_rows if r[0] is not None]

    return {
        "active": bool(settings.tool_router_enabled),
        "mode": "tool-router",
        "enabled": bool(settings.tool_router_enabled),
        "config": {
            "threshold": settings.tool_router_threshold,
            "always_core_size": settings.tool_router_always_core_size,
            "k_embeddings": settings.tool_router_k_embeddings,
            "embedding_model": settings.tool_router_embedding_model,
        },
        "summary": {
            "decisions_today": int(decisions_today),
            "decisions_7d": int(decisions_7d),
            "fallback_rate_7d": fallback_rate,
            "load_more_rate_7d": load_more_rate,
            "avg_tokens_saved_7d": int(avg_saved),
            "avg_elapsed_ms": float(avg_elapsed),
        },
        "confidence_histogram": _confidence_buckets(confidences),
        "top_missed_tools_7d": _count_missed_tools(miss_rows),
        "recent_decisions": [
            {
                "at": row[0],
                "preview": row[1],
                "confidence": row[2],
                "threshold": row[3],
                "fallback_used": bool(row[4]),
                "fallback_reason": row[5],
                "selected_count": row[6],
                "elapsed_ms": row[7],
            }
            for row in recent_rows
        ],
        "authority": "db-derived-read-only",
    }


def select_tools(
    *, user_message: str, session_id: str | None, lane: str, run_id: str | None = None,
    prepared_query=None,
) -> ToolSelection:
    """Select a subset of tools for this turn. Always returns a ToolSelection."""
    started_at = time.monotonic()
    settings = RuntimeSettings()

    if not settings.tool_router_enabled:
        sel = ToolSelection(
            selected_names=_all_tool_names(),
            fallback_used=True,
            fallback_reason="killswitch-off",
            reason="tool_router_enabled=False",
            elapsed_ms=int((time.monotonic() - started_at) * 1000),
        )
        _persist(sel, user_message, session_id, lane, run_id)
        return sel

    try:
        return _select_inner(
            user_message=user_message,
            session_id=session_id,
            lane=lane,
            run_id=run_id,
            settings=settings,
            started_at=started_at,
            prepared_query=prepared_query,
        )
    except Exception as exc:
        logger.exception("tool_router.select_tools failed; falling back to full list")
        sel = ToolSelection(
            selected_names=_all_tool_names(),
            fallback_used=True,
            fallback_reason=f"router-error: {type(exc).__name__}",
            reason=str(exc)[:200],
            elapsed_ms=int((time.monotonic() - started_at) * 1000),
        )
        _persist(sel, user_message, session_id, lane, run_id)
        return sel


def _sprog_bro_taendt() -> bool:
    """Live-kontakt for sprog-broen. Self-safe: kan config ikke laeses, er den TIL."""
    try:
        from core.runtime.settings import load_settings
        return bool(load_settings().extra.get("tool_router_language_bridge_enabled", True))
    except Exception:
        return True


def _embedding_query(user_message: str) -> str:
    """Forespoergslen der embeddes — dansk broet til engelsk.

    Modellen (nomic-embed-text) er engelsk-centrisk og tool-beskrivelserne er
    engelske, mens Bjoern skriver dansk. Maalt 6/9-2026 paa 60 aegte beskeder:

      · confidence flytter sig IKKE (median +0,0000, max +0,0060) og INGEN
        besked krydser taersklen i nogen retning — porten er uaendret.
      · Gevinsten er MARGINEN, ikke medlemskabet:
            calendar_create_event   rang 30 af 30  →  rang 2
            calendar_list_events    rang  3        →  rang 1
        Plads 30 af 30 er et moentkast; én konkurrent mere og vaerktoejet var
        ude. Plads 2 er robust.
      · Prisen: 12 af 60 beskeder faar udskiftning i halen af de 30 (checkpoint,
        gmail_list, speak). Symmetrisk stoej — de 70 always_core daekker det
        almindelige uanset.

    Kun embedding-INPUTTET aendres. `_score` faar stadig den RAA besked, saa
    msg_clarity maaler hans faktiske sprog.
    """
    besked = user_message or ""
    if not _sprog_bro_taendt():
        return besked
    try:
        from core.services.query_language_bridge import normalise_for_embedding
        return normalise_for_embedding(besked)
    except Exception as exc:  # broen maa aldrig kunne vaelte routeren
        logger.debug("tool_router: sprog-bro fejlede: %s", exc)
        return besked


def _select_inner(
    *, user_message, session_id, lane, run_id, settings, started_at, prepared_query=None,
) -> ToolSelection:
    from core.services.tool_embeddings import top_k_similar

    always_core = _always_core_set(settings.tool_router_always_core_size)
    threshold = float(settings.tool_router_threshold)

    try:
        sim = top_k_similar(
            _embedding_query(user_message),
            k=settings.tool_router_k_embeddings,
            # Kort deadline MED VILJE. Et timeout her er ikke en fejl, det er
            # et fravalg: vi gaar videre med kerne-vaerktoejerne frem for at
            # lade turen staa stille. Se `tool_router_embed_timeout_s` for
            # maalingen bag de 4 sekunder.
            timeout_s=float(getattr(settings, "tool_router_embed_timeout_s", 4.0) or 4.0),
            **({"prepared_query": prepared_query, "session_id": session_id, "lane": lane}
               if prepared_query is not None else {}),
        )
    except Exception as exc:
        logger.warning("tool_router: embedding lookup failed: %s", exc)
        sim = []

    top_sim = sim[0][1] if sim else 0.0
    confidence = _score(user_message or "", top_sim=top_sim)

    if confidence < threshold:
        # Low-confidence case (chitchat, single-word affirmations, vague
        # questions) used to fall back to ALL ~300 tool schemas — costing
        # ~38K prompt tokens per turn for messages where no tool will
        # likely be called anyway. Send always_core only; the model can
        # call load_more_tools(query=...) on demand for anything outside
        # the core. Killswitch-off and router-error paths still send the
        # full set so safety isn't reduced when the router itself fails.
        sel = ToolSelection(
            selected_names=list(always_core),
            always_core=always_core,
            embedding_picks=[n for n, _ in sim],
            confidence=confidence,
            threshold=threshold,
            fallback_used=False,
            fallback_reason="confidence-below-threshold-core-only",
            elapsed_ms=int((time.monotonic() - started_at) * 1000),
            reason=(
                f"confidence={confidence:.3f} < threshold={threshold:.3f}; "
                f"sending always_core only ({len(always_core)} tools)"
            ),
        )
        _persist(sel, user_message, session_id, lane, run_id)
        return sel

    embedding_picks = [n for n, _ in sim if n not in set(always_core)]
    selected = list(dict.fromkeys(always_core + embedding_picks))[:100]

    sel = ToolSelection(
        selected_names=selected,
        always_core=always_core,
        embedding_picks=embedding_picks,
        confidence=confidence,
        threshold=threshold,
        fallback_used=False,
        elapsed_ms=int((time.monotonic() - started_at) * 1000),
        reason=f"selected={len(selected)} core={len(always_core)} emb={len(embedding_picks)}",
    )
    _persist(sel, user_message, session_id, lane, run_id)
    return sel


def record_session_pin(names, *, user_message, session_id, lane, run_id, elapsed_ms):
    """Keep the audit row without fabricating a confidence score for a non-ranking."""
    try:
        sel = ToolSelection(selected_names=names, confidence=None, threshold=None,
                            fallback_reason="session-pin", elapsed_ms=elapsed_ms)
        _persist(sel, user_message, session_id, lane, run_id)
    except Exception as exc:
        logger.warning("session-pin telemetry unavailable (%s)", type(exc).__name__)


def _persist(
    sel: ToolSelection, user_message: str, session_id: str | None, lane: str, run_id: str | None,
) -> None:
    preview = (user_message or "")[:200]
    full_count = len(_all_tool_names())
    tokens_saved = max(0, (full_count - len(sel.selected_names)) * 130)
    payload = {
        "run_id": run_id, "session_id": session_id, "lane": lane,
        "user_message_preview": preview,
        "selected_count": len(sel.selected_names),
        "fallback_used": bool(sel.fallback_used),
        "always_core_count": len(sel.always_core),
        "embedding_picks_count": len(sel.embedding_picks),
        "confidence": sel.confidence, "threshold": sel.threshold,
        "elapsed_ms": sel.elapsed_ms,
        "would_have_sent_full": full_count,
        "tokens_saved_estimate": tokens_saved,
    }
    try:
        event_bus.publish("tool_router.decision", payload)
    except Exception:
        pass
    try:
        with connect() as c:
            # HER SKAL VAGTEN IND — MEN FOERST NAAR HAENDELSEN UDGIVES.
            #
            # `projection_tool_router.guard_direct_write` findes og er testet,
            # og den var koblet ind her i et par timer den 12/9-2026. Den blev
            # koblet FRA igen, fordi vagten fjerner den eneste skriver:
            #
            #   * `KIND = "tool_router_decision"` optraeder ÉT sted i repoet —
            #     sin egen definition. Ingen udgiver haendelsen.
            #   * `session_handle.py:240-246` registrerer kun `chat_messages`,
            #     ved navn. Router-projektionen folder aldrig i produktion.
            #   * `chat-e58f16c561a6474` ER allerede i `ledger` og havde 82
            #     raekker her, den nyeste skrevet i det sekund vi maalte.
            #
            # Med vagten inde ville den session miste sin router-telemetri ved
            # naeste genstart — i tavshed, fordi afvisningen fanges nedenfor.
            # Vagtens egen fejlbesked siger «skriv haendelsen til hovedbogen i
            # stedet», og den vej findes ikke: `append_unowned` AFVISER en
            # ledger-session, saa en udgiver kraever et SessionHandle med lease
            # midt i en tur der maaske selv holder den.
            #
            # Raekkefoelgen er altsaa: udgiv haendelsen, generalisér
            # registreringsstedet, og KOBL SAA vagten ind. En vagt der spaerrer
            # den gamle vej foer den nye findes, er ikke et vaern — det er
            # tavst datatab.
            c.execute(
                "INSERT INTO tool_router_decisions("
                "run_id, session_id, lane, user_message_preview, "
                "selected_names_json, always_core_names_json, embedding_picks_json, "
                "confidence, threshold, fallback_used, fallback_reason, "
                "elapsed_ms, tokens_saved_estimate, created_at) "
                # `datetime('now')` gav `2026-09-11 19:38:09` — mellemrum og
                # ingen zone, hvor hver anden tabel i huset skriver ISO med
                # `+00:00`. En laeser med `fromisoformat` fik en naiv datetime
                # og behandlede den som lokal tid, altsaa to timer forkert om
                # sommeren. Tiden er stadig UTC; nu siger raekken det ogsaa.
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    run_id, session_id, lane, preview,
                    json.dumps(sel.selected_names), json.dumps(sel.always_core),
                    json.dumps(sel.embedding_picks),
                    sel.confidence, sel.threshold,
                    1 if sel.fallback_used else 0, sel.fallback_reason,
                    sel.elapsed_ms, tokens_saved,
                    datetime.now(timezone.utc).isoformat(),
                ),
            )
            c.commit()
    except Exception as exc:
        logger.warning("tool_router._persist failed: %s", exc)
