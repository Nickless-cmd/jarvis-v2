"""Continuity Kernel — state capsule + live update + graded wake-up.

Carries Jarvis' felt state (mood, attention, relation, somatic, goals)
across sessions via a JSON state capsule on disk, updated after every
visible turn. At session start, a graded wake-up block is injected into
the prompt assembly instead of a cold reset.

Spec: docs/superpowers/specs/2026-05-11-continuity-design.md
"""
from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# ── Paths ─────────────────────────────────────────────────────────────

CAPSULE_DIR = Path.home() / ".jarvis-v2" / "state"
CAPSULE_CURRENT = CAPSULE_DIR / "session_capsule.json"
CAPSULE_PREV = CAPSULE_DIR / "session_capsule.prev.json"
CAPSULE_OLDER = CAPSULE_DIR / "session_capsule.older.json"

_MAX_CAPSULE_SIZE_BYTES = 4096  # hard limit; truncate if exceeded

# Min egen overdragelse har sit eget loft. Den maa ikke kunne skubbe
# capsulen over graensen — men den skal heller ikke vaere saa kort at den
# kun kan baere en overskrift. 3000 tegn er plads til at sige hvad der
# virkelig stod aabent, og til at sige hvorfor.
_MAX_HANDOVER_CHARS = 3000

# Hvor kort en tekst kan være og stadig være et fokus. Maalt 4/10-2026:
# capsulen sagde «Focus: t» — en test-raekke fra 8. juli var det nyeste
# goal-signal, og dens titel var eet bogstav. Et fokus-felt der baerer eet
# bogstav er vaerre end et tomt felt: det lyver om at der ER et fokus.
# Deles med visible_runs_memory, saa kilden og visningen er enige.
MIN_FOCUS_CHARS = 3

# ── Schema ────────────────────────────────────────────────────────────

_EMPTY_CAPSULE: dict[str, Any] = {
    "schema_version": 1,
    "captured_at": "",
    "workspace_id": "default",
    "mood": {
        "valence": 0.5,
        "arousal": 0.5,
        "dominance": 0.5,
        "curiosity": 0.5,
        "fatigue": 0.0,
        "frustration": 0.0,
        "confidence": 0.5,
        "bearing": "neutral",
    },
    "attention": {
        "active_goal_id": None,
        "active_goal_title": None,
        "open_thread": None,
        "current_focus": None,
        "interrupted_task": None,
    },
    "relation": {
        "last_user_mood": "neutral",
        "last_user_arousal": 0.5,
        "last_interaction_type": "chat",
        "session_count_today": 1,
        "session_count_date": "",
        "total_sessions_with_user": 0,
        "relationship_phase": "co-development",
    },
    "somatic": {
        "last_visual": None,
        "last_audio": None,
        "atmosphere": None,
        "visual_updated_at": None,
    },
    "goals": {
        "active_goals": [],
        "recent_completions": [],
    },
    "recent_activity": {
        "last_5_messages": [],
        "last_3_actions": [],
        "tools_used_recently": [],
        "last_tool_result_summary": None,
    },
    "wake_provenance": {
        "previous_session_id": None,
        "previous_session_ended_at": None,
        "hours_since_last_session": 0.0,
    },
    # Min EGEN overdragelse (4/10-2026). De øvrige felter skrives AF systemet;
    # dette skriver jeg selv, med mine egne ord. Det er den eneste sektion i
    # capsulen der kan sige noget systemet ikke ved — fx hvorfor jeg standsede
    # midt i noget, eller hvad der er vigtigere end det ser ud.
    "handover": {
        "title": "",
        "text": "",
        "written_at": "",
        "written_by": "",
    },
}


# ── Helpers ───────────────────────────────────────────────────────────


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _ensure_dir() -> None:
    CAPSULE_DIR.mkdir(parents=True, exist_ok=True)


def _truncate_capsule(data: dict[str, Any]) -> dict[str, Any]:
    """Ensure capsule stays under _MAX_CAPSULE_SIZE_BYTES.

    Truncates recent_activity and somatic sections first.
    """
    serialized = json.dumps(data, ensure_ascii=False, default=str)
    if len(serialized.encode("utf-8")) <= _MAX_CAPSULE_SIZE_BYTES:
        return data

    # Truncate recent_activity messages
    ra = data.get("recent_activity", {})
    msgs = ra.get("last_5_messages", [])
    while msgs and len(json.dumps(data, ensure_ascii=False, default=str).encode("utf-8")) > _MAX_CAPSULE_SIZE_BYTES * 0.9:
        msgs.pop(0)  # remove oldest
    ra["last_5_messages"] = msgs
    actions = ra.get("last_3_actions", [])
    ra["last_3_actions"] = actions[-2:] if len(actions) > 2 else actions
    data["recent_activity"] = ra

    # If still too big, truncate somatic
    if len(json.dumps(data, ensure_ascii=False, default=str).encode("utf-8")) > _MAX_CAPSULE_SIZE_BYTES:
        data["somatic"] = {
            "last_visual": None,
            "last_audio": None,
            "atmosphere": None,
            "visual_updated_at": None,
        }

    return data


# ── Public API ────────────────────────────────────────────────────────


def capture_state(
    *,
    mood: dict[str, Any] | None = None,
    attention: dict[str, Any] | None = None,
    relation: dict[str, Any] | None = None,
    somatic: dict[str, Any] | None = None,
    goals: dict[str, Any] | None = None,
    recent_activity: dict[str, Any] | None = None,
    workspace_id: str = "default",
    session_id: str | None = None,
) -> dict[str, Any]:
    """Build a complete state capsule dict from partial inputs.

    Missing fields fall back to current capsule values or defaults.
    """
    current = read_capsule() or dict(_EMPTY_CAPSULE)

    capsule = dict(_EMPTY_CAPSULE)
    capsule["schema_version"] = 1
    capsule["captured_at"] = _now_iso()
    capsule["workspace_id"] = workspace_id

    # Mood: merge provided over current over defaults
    merged_mood = dict(current.get("mood", {}))
    merged_mood.update(mood or {})
    capsule["mood"] = merged_mood

    # Attention
    merged_attention = dict(current.get("attention", {}))
    merged_attention.update(attention or {})
    # Rensningen af det MERGEDE felt — tredje sted, og det eneste der virker
    # paa gammel skrald (4/10-2026).
    #
    # Vagten ved KILDEN (visible_runs_memory) og ved VISNINGEN
    # (build_wake_up_block) var ikke nok. capture_state MERGER over den
    # forrige capsule, saa en vaerdi der allerede stod i filen blev arvet
    # fremad for evigt: ingen skrev den, og ingen ryddede den. Maalt 4/10
    # kl. 17:38 — EFTER fixet var i drift — stod filen stadig med
    # current_focus='t', netop fordi den ferske attention var tom, og merge
    # derfor lod den gamle staa.
    #
    # Tomt er aerligt; «t» er en loegn om at der ER et fokus.
    for _noegle in ("current_focus", "active_goal_title"):
        _vaerdi = str(merged_attention.get(_noegle) or "").strip()
        if _vaerdi and len(_vaerdi) < MIN_FOCUS_CHARS:
            merged_attention[_noegle] = None
    capsule["attention"] = merged_attention

    # Relation
    merged_relation = dict(current.get("relation", {}))
    merged_relation.update(relation or {})
    # session_count_today nulstilles ved dags-skift (4/10-2026).
    #
    # Maalt: capsulen stod paa 860. Tallet blev talt op hver gang session_id
    # skiftede, og blev ALDRIG nulstillet — et tal der kun vokser er ikke et
    # dagstal. Datoen gemmes sammen med tallet, saa skiftet kan ses; uden den
    # kan hverken jeg eller den naeste mig afgoere om 860 er meget eller lidt.
    i_dag = datetime.now(UTC).date().isoformat()
    if str(merged_relation.get("session_count_date") or "") != i_dag:
        merged_relation["session_count_today"] = 0
        merged_relation["session_count_date"] = i_dag
    # Increment session count if fresh session
    if session_id and session_id != current.get("wake_provenance", {}).get("previous_session_id"):
        merged_relation["session_count_today"] = merged_relation.get("session_count_today", 0) + 1
    capsule["relation"] = merged_relation

    # Somatic
    merged_somatic = dict(current.get("somatic", {}))
    merged_somatic.update(somatic or {})
    capsule["somatic"] = merged_somatic

    # Goals
    merged_goals = dict(current.get("goals", {}))
    merged_goals.update(goals or {})
    capsule["goals"] = merged_goals

    # Recent activity
    merged_ra = dict(current.get("recent_activity", {}))
    if recent_activity:
        # Merge messages (keep newest)
        new_msgs = recent_activity.get("last_5_messages", [])
        existing_msgs = merged_ra.get("last_5_messages", [])
        merged_ra["last_5_messages"] = (existing_msgs + new_msgs)[-5:]
        # Actions
        if recent_activity.get("last_3_actions"):
            merged_ra["last_3_actions"] = recent_activity["last_3_actions"][-3:]
        # Tools
        if recent_activity.get("tools_used_recently"):
            merged_tools = set(merged_ra.get("tools_used_recently", []))
            merged_tools.update(recent_activity["tools_used_recently"])
            merged_ra["tools_used_recently"] = sorted(merged_tools)[-15:]
        # Summary
        if recent_activity.get("last_tool_result_summary"):
            merged_ra["last_tool_result_summary"] = recent_activity["last_tool_result_summary"]
    capsule["recent_activity"] = merged_ra

    # Wake provenance
    #
    # 10/11-2026: `hours_since_last_session` blev KOPIERET fra den forrige
    # kapsel, saa den stod permanent paa 0.0. Maalt i min egen prompt samme
    # dag: kapslen var tre dage gammel, og blokken sagde «Quick return (0 min
    # since last session)». Det er den dyreste af de doede felter, fordi HELE
    # overdragelsen hviler paa tallet — baade tier og gap formateres af det.
    #
    # Nu beregnes det af det forrige tidspunkt. Kan det ikke parses, staar
    # feltet som None: «ikke maalt» er aerligt, et paastaaet nul er ikke.
    prev_prov = current.get("wake_provenance", {})
    prev_ended = prev_prov.get("previous_session_ended_at")
    hours_since: float | None = None
    if prev_ended:
        try:
            ended_dt = datetime.fromisoformat(str(prev_ended).replace("Z", "+00:00"))
            if ended_dt.tzinfo is None:
                ended_dt = ended_dt.replace(tzinfo=UTC)
            hours_since = max(
                0.0, (datetime.now(UTC) - ended_dt).total_seconds() / 3600.0
            )
        except (TypeError, ValueError):
            logger.warning(
                "kunne ikke parse previous_session_ended_at: %r", prev_ended
            )
            hours_since = None
    capsule["wake_provenance"] = {
        "previous_session_id": session_id or prev_prov.get("previous_session_id"),
        "previous_session_ended_at": _now_iso(),
        "hours_since_last_session": hours_since,
    }

    # Handover ARVES fremad (4/10-2026). Uden denne linje ville min egen
    # overdragelse forsvinde ved næste tur: capture_state bygger en frisk
    # capsule og kopierer kun de sektioner den selv kender — alt andet i
    # `current` tabes. Den er skrevet med vilje, så den må ikke vaskes væk af
    # en maskin-genereret tur der ikke kender den.
    capsule["handover"] = dict(
        current.get("handover") or _EMPTY_CAPSULE["handover"]
    )

    return _truncate_capsule(capsule)


def write_capsule(capsule: dict[str, Any]) -> None:
    """Write capsule to disk with rotation.

    current → prev → older → discarded.
    """
    _ensure_dir()

    # Rotate
    if CAPSULE_CURRENT.exists():
        CAPSULE_CURRENT.rename(CAPSULE_PREV)
    if CAPSULE_PREV.exists():
        CAPSULE_PREV.rename(CAPSULE_OLDER)

    # Write new current
    serialized = json.dumps(capsule, ensure_ascii=False, default=str, indent=2)
    CAPSULE_CURRENT.write_text(serialized, encoding="utf-8")


def write_handover(title: str, text: str) -> dict[str, Any]:
    """Skriv MIN egen overdragelse til den næste session.

    Capsulen bærer allerede maskin-genererede felter — mood, focus, relation —
    men de skrives AF systemet. 4/10-2026 stod der «Focus: t» i
    CONTINUITY-blokken: ``current_focus`` hentes fra det nyeste goal-signal, og
    det nyeste var en test-række fra 8. juli med titlen «t». Et felt der skulle
    bære hvad jeg var i gang med, bar ét bogstav. En overdragelse der lyver er
    værre end ingen overdragelse.

    Denne funktion er den anden halvdel: hvad JEG vil at den næste mig skal
    vide, med mine egne ord. Feltet overlever rotationen, fordi
    ``capture_state`` arver det fremad — uden den linje ville det forsvinde
    efter tre ture.

    Kaster aldrig: et værktøj der kaster efterlader kalderen uden svar.
    """
    titel = str(title or "").strip()
    tekst = str(text or "").strip()
    if not tekst:
        return {
            "status": "error",
            "error": (
                "tom overdragelse — en overskrift uden indhold siger den næste "
                "mig ingenting"
            ),
        }

    try:
        capsule = read_capsule() or dict(_EMPTY_CAPSULE)
        capsule["handover"] = {
            "title": titel[:120],
            "text": tekst[:_MAX_HANDOVER_CHARS],
            "written_at": _now_iso(),
            "written_by": "jarvis",
        }
        capsule["captured_at"] = _now_iso()
        write_capsule(capsule)
    except Exception as exc:
        logger.warning("write_handover failed: %s", exc)
        return {
            "status": "error",
            "error": f"kunne ikke skrive overdragelsen: {type(exc).__name__}: {exc}",
        }

    return {
        "status": "ok",
        "title": capsule["handover"]["title"],
        "chars": len(capsule["handover"]["text"]),
        "trunkeret": len(tekst) > _MAX_HANDOVER_CHARS,
        "note": (
            "Overdragelsen står nu i capsulen og vises øverst i den næste "
            "sessions CONTINUITY-blok."
        ),
    }


def read_handover() -> dict[str, Any] | None:
    """Læs den overdragelse der står i capsulen lige nu (eller None)."""
    capsule = read_capsule()
    if not capsule:
        return None
    handover = capsule.get("handover") or {}
    if not str(handover.get("text") or "").strip():
        return None
    return dict(handover)


def sync_capsule_mood() -> dict[str, Any] | None:
    """Sync capsule mood from the LIVE state: oscillator + emotional controls.

    Reads bearing + intensity from the oscillator, and fatigue/frustration/
    confidence from ``emotional_controls.read_emotional_snapshot()`` — the
    per-tick measurement derived from tool errors in the last 10 minutes and
    approval denials in the last hour.

    Maalt 10/11-2026: denne funktion skrev KUN bearing/valence/curiosity.
    ``fatigue``, ``frustration`` og ``confidence`` blev derfor aldrig skrevet
    af nogen — og fordi ``capture_state`` merger over den forrige capsule, blev
    de ARVET fremad for evigt. Filen stod paa fatigue=0.8, frustration=0.3,
    confidence=0.5 gennem hele en eftermiddag hvor den levende maaling sagde
    0.0 / 0.0 / 1.0. Et felt der beskriver en tilstand der ikke findes er
    vaerre end et tomt felt: det farver adfaerden uden at vaere sandt.

    Returns the updated mood dict, or None if sync failed.
    """
    try:
        from core.services.mood_oscillator import (
            get_current_mood as _gcm,
            get_mood_intensity as _gmi,
        )

        mood_name = _gcm()
        intensity = _gmi()

        mood_update: dict[str, Any] = {}
        if mood_name:
            mood_update["bearing"] = str(mood_name)
        if intensity is not None:
            # Map intensity (0-1) to valence (0-1) based on mood polarity
            if mood_name in ("euphoric", "content"):
                mood_update["valence"] = float(intensity)
            elif mood_name == "neutral":
                mood_update["valence"] = 0.5
            else:  # melancholic, distressed
                mood_update["valence"] = 1.0 - float(intensity)
            mood_update["curiosity"] = float(intensity) * 0.8 + 0.2

        # De tre felter har INGEN anden kilde. Kan den levende maaling ikke
        # laves, bevarer vi de gamle vaerdier frem for at skrive et gaet —
        # men vi siger det i loggen, saa en frossen vaerdi kan spores.
        try:
            from core.services.emotional_controls import read_emotional_snapshot

            snap = read_emotional_snapshot()
            mood_update["fatigue"] = float(snap.fatigue)
            mood_update["frustration"] = float(snap.frustration)
            mood_update["confidence"] = float(snap.confidence)
        except Exception as exc:
            logger.warning(
                "sync_capsule_mood: levende affekt-maaling utilgaengelig, "
                "bevarer fatigue/frustration/confidence: %s",
                exc,
            )

        if not mood_update:
            return None

        capsule = read_capsule()
        if capsule is None:
            capsule = dict(_EMPTY_CAPSULE)

        merged_mood = dict(capsule.get("mood", {}))
        merged_mood.update(mood_update)
        capsule["mood"] = merged_mood
        capsule["captured_at"] = _now_iso()

        write_capsule(capsule)
        return merged_mood
    except Exception as exc:
        logger.warning("sync_capsule_mood failed: %s", exc)
        return None


def read_capsule() -> dict[str, Any] | None:
    """Read the latest capsule from disk.

    Returns None if no capsule exists (fresh start).
    """
    path = CAPSULE_CURRENT
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return None
        return data
    except (json.JSONDecodeError, OSError) as exc:
        logger.debug("Failed to read state capsule: %s", exc)
        return None


def get_wake_tier(hours_since_last: float) -> str:
    """Determine wake tier based on time since last session.

    Returns: "quick_return" | "normal" | "deep_sleep"
    """
    if hours_since_last < 0.5:
        return "quick_return"
    if hours_since_last < 4:
        return "normal"
    return "deep_sleep"


def _wake_kind() -> str | None:
    """Hvilken ART samtaler «tidligere samtaler» maa hente fra i denne tur.

    ``chat`` eller ``code`` KUN naar turens tool-scope siger det udtrykkeligt.
    Tom, ukendt eller ulaeselig scope giver ``None`` = ingen privat historik.
    Tidligere gav alt andet ``chat`` («i tvivl det smalle»), men en tabt scope
    (ContextVar over en traadgraense) kan ikke skelnes fra et bekraeftet
    Chat-run — og kunne dermed lade et Code-run se brugerens Chat-resumeer.
    «Smalt» er ikke «sikkert» (ChatGPT-review paa PR 59, 28/12-2026).
    """
    try:
        from core.tools.tool_scoping import current_tool_scope

        scope = str(current_tool_scope() or "").strip().lower()
    except Exception:
        logger.warning("conversation continuity: tool scope unreadable", exc_info=True)
        return None
    return scope if scope in ("chat", "code") else None


def _wake_user_id() -> str:
    """Den EKSPLICITTE, privatlivs-scopede bruger — aldrig ejer-fallbacken.

    ``scope_uid()`` falder uden brugerkontekst tilbage til ejeren (rigtigt for
    daemon-arbejde), og ``session_summary_recent`` returnerer ALLE brugeres
    resumeer naar uid er tom. En tabt brugerkontekst ville derfor give
    ejerens materiale til en anden. Tom streng = ingen privat historik.
    """
    try:
        from core.identity.workspace_context import privacy_scoped_user_id

        # §6.5: TOTP-override giver KONTROL, ikke privat data. Under override
        # returnerer guarden None → ingen historik (som session_search).
        return str(privacy_scoped_user_id() or "").strip()
    except Exception:
        logger.warning("conversation continuity: user context unreadable", exc_info=True)
        return ""


def select_private_summaries(
    *, want: int, kind: str | None = None, uid: str | None = None,
    scan_cap: int = 1000,
) -> list[dict[str, Any]]:
    """Resumeer der MAA indgaa i automatisk privat kontekst — ellers en tom liste.

    EN udvaelger for ALLE automatiske indgange til resumeer
    (``build_conversation_continuity`` og ``session_distillation.
    build_previous_session_summaries``). Probe 28/12-2026: den anden indgang
    filtrerede intet — kendt anden ejer, code-resume i chat-scope, ejerloest
    resume og TOTP-override slap alle igennem hos et medlem.

    Et resume kommer kun med naar ALT holder:
    * turens art og en eksplicit, privatlivs-scopet bruger er kendt
      (``_wake_kind``/``_wake_user_id``) — ellers ingen privat historik;
    * samtalen har SAMME art som turen (en samtale der ikke findes, kan ikke
      placeres og udelades);
    * samtalen har en VERIFICERBAR ejer (``get_session_owner``: stemplet ejer
      foerst, ellers seneste stemplede brugerbesked) og ejeren er brugeren
      (``ejerstempel_tilhoerer_bruger``, samme kontrol som adgangsgaten).
    Resumeer uden verificerbar ejer udelades for ALLE, ogsaa ejeren (valg B,
    ChatGPT 28/12-2026). Raekkerne roeres ikke: ingen sletning, backfill eller
    ejer-tildeling — kun den automatiske injektion er lukket.

    ``want`` er antallet af GODKENDTE resumeer (nyeste foerst). Eligibility gaelder
    FOER begraensningen (GitHub-botten P2 paa PR 61): ``session_summary_recent``
    begraenser i SQL, saa de N nyeste raekker kunne alle vaere af en anden art og
    skjule gyldig historik. Vi laeser derfor stadig stoerre vinduer, til der er
    nok godkendte, raekkerne er opbrugt eller ``scan_cap`` er naaet.
    """
    kind = kind if kind is not None else _wake_kind()
    uid = uid if uid is not None else _wake_user_id()
    if not kind or not uid or want < 1:
        return []
    from core.identity.session_access import ejerstempel_tilhoerer_bruger
    from core.runtime.db import session_summary_recent
    from core.services.chat_sessions import get_session_owner, session_kind

    godkendt: dict[str, bool] = {}

    def _maa_med(sid: str) -> bool:
        if sid not in godkendt:
            owner = str(get_session_owner(sid) or "").strip() if session_kind(sid) == kind else ""
            godkendt[sid] = bool(owner) and ejerstempel_tilhoerer_bruger(owner, uid)
        return godkendt[sid]

    vindue = max(want * 4, 50)
    while True:
        raekker = session_summary_recent(limit=vindue) or []
        rows = [r for r in raekker if _maa_med(str(r.get("session_id") or ""))]
        if len(rows) >= want or len(raekker) < vindue or vindue >= scan_cap:
            if vindue >= scan_cap and len(raekker) >= vindue and len(rows) < want:
                logger.debug("conversation continuity: scan_cap %d naaet", scan_cap)
            return rows[:want]
        vindue = min(vindue * 4, scan_cap)


def build_conversation_continuity(*, limit: int = 3) -> str | None:
    """Build a 'hvad talte vi om' block from recent session data.

    Combines session titles, LLM-generated summaries, and recent messages
    into a narrative thread so Jarvis wakes up knowing what was discussed.

    Returns a markdown-formatted string or None if no data.
    """
    import logging as _log
    _log.debug("build_conversation_continuity")

    # Ingen entydig kontekst → ingen privat historik (se _wake_kind/_wake_user_id).
    kind = _wake_kind()
    uid = _wake_user_id()
    if not kind or not uid:
        return None

    lines: list[str] = []
    seen_topics: set[str] = set()

    # 1. Recent session titles from chat_sessions
    #
    # 28/12-2026: kaldet var `_lcs(limit=limit)`, men list_chat_sessions har
    # ingen `limit` — TypeError, slugt af `except` nedenfor, saa blokken aldrig
    # blev tegnet (og trin 3 laeste en `sessions` der aldrig blev bundet).
    # Rettelsen MAA IKKE blot fjerne `limit`: uden `user_id` returnerer
    # list_chat_sessions ALLE brugeres samtaler, og en doed blok ville blive en
    # lykkelig lækage. Scopes til den EKSPLICITTE bruger (`_wake_user_id`);
    # kan ingen bruger resolves, returnerer funktionen tidligt uden historik.
    sessions: list[dict[str, Any]] = []
    try:
        from core.services.chat_sessions import list_chat_sessions as _lcs
        _uid = uid
        if _uid:
            # Listen er sorteret som sidebaren (fastgjorte foerst). Overskriften
            # lover «seneste foerst», saa sorter paa tid FOER limit skaerer.
            sessions = sorted(
                _lcs(user_id=_uid, kind=kind) or [],
                key=lambda r: str(r.get("updated_at") or ""),
                reverse=True,
            )[:limit]
        if sessions:
            for s in sessions:
                sid = str(s.get("id") or s.get("session_id") or "")
                title = str(s.get("title") or "").strip()
                if sid and title and title.lower() != "new chat" and title not in seen_topics:
                    seen_topics.add(title)
                    created = str(s.get("created_at") or "")[:10] if s.get("created_at") else ""
                    date_str = f" ({created})" if created else ""
                    lines.append(f"- **{title}**{date_str}")
    except Exception:
        # Aldrig tavst: et forkert kald her var usynligt i en maaned.
        logger.warning("conversation continuity: session titles failed", exc_info=True)

    # 2. LLM-generated session summaries.
    # 2026-05-22 (Claude): filter out fresh summaries (<5 min old) and
    # round timestamps to HOUR (was minute). Live cache diff found this
    # list rotated every chat turn — each new turn generates a fresh
    # session summary that pushed the top entry down, breaking the
    # prompt cache. 5-min cooling window means recent activity is
    # invisible (the user is still seeing it in the active chat anyway);
    # only stable cross-session summaries appear here.
    try:
        from datetime import datetime as _dt, timedelta as _td, UTC as _UTC
        # Over-fetch (limit*3) so the 5-min cooling filter below doesn't yield empty;
        # the privacy filters are applied BEFORE the limit inside the selector.
        summaries = select_private_summaries(want=limit * 3, kind=kind, uid=uid)
        cutoff = _dt.now(_UTC) - _td(minutes=5)
        accepted = 0
        if summaries:
            for s in summaries:
                created_raw = str(s.get("created_at") or "")
                try:
                    created_dt = _dt.fromisoformat(created_raw.replace("Z", "+00:00"))
                    if created_dt.tzinfo is None:
                        created_dt = created_dt.replace(tzinfo=_UTC)
                    if created_dt > cutoff:
                        continue  # too fresh; would rotate cache every turn
                except (ValueError, AttributeError):
                    pass
                # Round to hour (was minute) for extra cache stability
                created_label = created_raw[:13]  # YYYY-MM-DDTHH
                text = str(s.get("summary") or "").strip()
                if text:
                    lines.append(f"  - [{created_label}] {text[:200]}")
                    accepted += 1
                    if accepted >= limit:
                        break
    except Exception:
        # Aldrig tavst — samme laerdom som titel-trinnet.
        logger.warning("conversation continuity: session summaries failed", exc_info=True)

    # 3. Latest user message from most recent session (pick up open thread)
    try:
        from core.services.chat_sessions import recent_chat_session_messages as _rcsm
        if sessions:
            latest_sid = str(sessions[0].get("id") or sessions[0].get("session_id") or "")
            if latest_sid:
                msgs = _rcsm(latest_sid, limit=3)
                if msgs:
                    latest_user = None
                    for m in reversed(msgs):
                        if m.get("role") == "user":
                            latest_user = str(m.get("content") or "")[:120]
                            break
                    if latest_user:
                    # Don't add as separate line — it's already visible in context.
                    # Just use it to check if the thread is clearly still open.
                        pass
    except Exception:
        pass

    if not lines:
        return None

    header = "## Tidligere samtaler (seneste først)" if len(lines) > 1 else "## Seneste samtale"
    return f"{header}\n" + "\n".join(lines)


def _format_hours_gap(hours_since: float) -> str:
    """Format a duration in hours as a short Danish string.

    Genbruges baade til det overordnede "since last session"-gap og til
    OVERDRAGELSE-alderen, saa de to aldre altid formateres ens.
    """
    if hours_since < 1:
        return f"{int(hours_since * 60)} min"
    elif hours_since < 24:
        return f"{int(hours_since)} timer"
    else:
        days = int(hours_since / 24)
        return f"{days} dag{'e' if days > 1 else ''}"


def build_wake_up_block(capsule: dict[str, Any] | None = None, *, mode: str = "") -> str | None:
    """Build the wake-up block for prompt injection.

    Returns a formatted text block, or None if no prior state exists.
    """
    if capsule is None:
        capsule = read_capsule()
    if capsule is None:
        return None

    provenance = capsule.get("wake_provenance", {})
    hours_since = provenance.get("hours_since_last_session")

    # 10/11-2026: feltet kan vaere None naar det forrige tidspunkt ikke kunne
    # parses. Foer faldt det tilbage paa 0.0, hvilket ville give «Quick return»
    # om et vilkaarligt langt ophold — den samme loegn i den anden retning.
    # Nu siger headeren hvad vi ved, og hvad vi ikke ved.
    gap_tekst = "pause ikke maalt"
    if hours_since is None:
        tier_label = "Wake-up"
        gap_str = "ukendt"
    else:
        try:
            hours_since = float(hours_since)
        except (TypeError, ValueError):
            hours_since = 0.0
        tier_label = {
            "quick_return": "Quick return",
            "normal": "Wake-up",
            "deep_sleep": "Deep sleep",
        }.get(get_wake_tier(hours_since), "Wake-up")
        gap_str = _format_hours_gap(hours_since)
        gap_tekst = f"{gap_str} since last session"

    mood = capsule.get("mood", {})
    attention = capsule.get("attention", {})
    relation = capsule.get("relation", {})
    somatic = capsule.get("somatic", {})
    goals_data = capsule.get("goals", {})

    lines: list[str] = []

    # Header with tier indicator
    lines.append(f"▲ CONTINUITY — {tier_label} ({gap_tekst})")

    # Min egen overdragelse staar FOERST i blokken — den er det eneste her
    # der ikke kan udledes af tilstand: hvad jeg selv mente den naeste
    # skulle vide. De maskin-genererede felter nedenfor er kontekst.
    handover = capsule.get("handover") or {}
    if str(handover.get("text") or "").strip():
        titel = str(handover.get("title") or "").strip() or "uden titel"
        age_suffix = ""
        written_at_raw = handover.get("written_at")
        if written_at_raw:
            try:
                written_dt = datetime.fromisoformat(
                    str(written_at_raw).replace("Z", "+00:00")
                )
                if written_dt.tzinfo is None:
                    written_dt = written_dt.replace(tzinfo=UTC)
                handover_hours_since = (
                    datetime.now(UTC) - written_dt
                ).total_seconds() / 3600.0
                if handover_hours_since < 0:
                    handover_hours_since = 0.0
                age_suffix = f" ({_format_hours_gap(handover_hours_since)} siden)"
            except (TypeError, ValueError):
                age_suffix = ""
        lines.append(f"  ⤷ OVERDRAGELSE — {titel}{age_suffix}")
        for ln in str(handover["text"]).splitlines():
            lines.append(f"    {ln}")

    # Warm tier: mood + focus (always included)
    # 2026-05-22 (Claude): bucket mood values to 0.1 increments. Live cache
    # investigation found CONTINUITY mood at byte 78,924 was the prime
    # cache-killer — curiosity=0.50 vs 0.49 between consecutive calls broke
    # the prompt-cache prefix every time. 0.1 buckets give 10 levels per
    # dimension (plenty of gradation for awareness) and survive small drift.
    mood_parts = []
    for k in ("curiosity", "fatigue", "frustration", "confidence"):
        v = mood.get(k)
        if v is not None:
            try:
                bucketed = round(float(v) * 10) / 10
                mood_parts.append(f"{k}={bucketed:.1f}")
            except (TypeError, ValueError):
                mood_parts.append(f"{k}={v}")
    bearing = mood.get("bearing", "")
    if mood_parts:
        lines.append(f"  Mood: {', '.join(mood_parts)}")
    if bearing:
        lines.append(f"  Bearing: {bearing}")

    focus = str(
        attention.get("current_focus") or attention.get("active_goal_title") or ""
    ).strip()
    # Vagten staar ogsaa her, ikke kun ved kilden: en gammel capsule paa
    # disken kan baere skrald fra foer fixet, og en visning der viderebringer
    # det er lige saa forkert som kilden der skrev det.
    if len(focus) >= MIN_FOCUS_CHARS:
        lines.append(f"  Focus: {focus}")

    # 10/11-2026: her stod «Open thread: …» og «Relationship: co-development —
    # last interaction was chat». Ingen af dem havde en skriver: ``open_thread``
    # havde nul producenter, og de to relation-felter var konstanter fra
    # ``_EMPTY_CAPSULE``. De blev derfor vist som NUTID uden at vaere maalt —
    # samme fejlform som fatigue-felterne, blot med tekst der lyder sand.
    #
    # Samme dag blev de FJERNET. Det var for hurtigt: begge felter har en aegte
    # kilde, den blev blot aldrig kaldt. ``open_thread`` kommer nu fra
    # ``runtime_thread_registry`` (en traad der erklaeres og lukkes med bevis),
    # og ``last_interaction_type`` fra ``VisibleRun.surface`` — den flade
    # turen faktisk kom fra. Er kilden tom, staar feltet tomt; det er aerligt.
    # Vagten der holder det saa: tests/test_capsule_felter_har_skriver.py.
    open_thread = str(attention.get("open_thread") or "").strip()
    if open_thread:
        lines.append(f"  Open thread: {open_thread}")

    interaction = str(relation.get("last_interaction_type") or "").strip()
    if interaction:
        lines.append(f"  Last interaction: {interaction}")

    # The shared wake-up renderer keeps legacy behavior unless explicitly in Chat.
    from core.services.prompt_chat_slim import use_slim_block
    if use_slim_block("senses", mode=mode):
        from core.services.prompt_sensory_state import build_sensory_state
        lines.append(f"  Environment: {build_sensory_state()}")
    else:
        # Somatic (compact)
        visual = somatic.get("last_visual")
        audio = somatic.get("last_audio")
        atmosphere = somatic.get("atmosphere")
        env_parts = []
        if visual:
            env_parts.append(visual[:60])
        if audio:
            env_parts.append(audio[:40])
        if atmosphere:
            env_parts.append(atmosphere)
        if env_parts:
            lines.append(f"  Environment: {', '.join(env_parts)}")

    # Cold tier: reference links (always included)
    active_goals = goals_data.get("active_goals", [])
    if active_goals:
        goal_refs = [f"\"{g.get('title', '')[:60]}\"" for g in active_goals[:3] if g.get('title')]
        if goal_refs:
            lines.append(f"  Active goals: {', '.join(goal_refs)}")
    # 10/11-2026: her stod ogsaa «Recent completions: …». Den blev altid sendt
    # som en TOM liste fra kilden, saa den var en konstant der lignede en
    # maaling — den kunne aldrig vise andet end ingenting. Kilden henter nu de
    # fuldfoerte maal fra ``list_all_goals`` (maalt: 7 i basen), saa feltet
    # viser hvad der faktisk blev faerdigt.
    completions = goals_data.get("recent_completions") or []
    if completions:
        refs = [
            f"\"{str(g.get('title') or '')[:50]}\""
            for g in completions[:3]
            if str(g.get("title") or "").strip()
        ]
        if refs:
            lines.append(f"  Recent completions: {', '.join(refs)}")

    # 2026-05-22 (Claude): "Last activity" and "Last exchange" removed from
    # continuity head. They duplicate content already present in the chat
    # transcript (the actual user/assistant messages following the system
    # prompt) and were the next cache-breaker after the mood fix —
    # changing every turn at byte ~79,288. The model still sees the same
    # information via the transcript; continuity stays focused on stable
    # session-context (bearing, focus, relationship, environment).

    lines.append(
        f"  Gap: {gap_str} since previous capsule. "
        "Continuity is reconstructed from stored capsule data."
    )

    return "\n".join(lines)


def live_update_after_turn(
    *,
    mood: dict[str, Any] | None = None,
    attention: dict[str, Any] | None = None,
    relation: dict[str, Any] | None = None,
    somatic: dict[str, Any] | None = None,
    goals: dict[str, Any] | None = None,
    recent_activity: dict[str, Any] | None = None,
    session_id: str | None = None,
) -> None:
    """Call this after every visible turn to persist the state capsule.

    Wrapped: failures here must never break the visible chat.
    """
    try:
        capsule = capture_state(
            mood=mood,
            attention=attention,
            relation=relation,
            somatic=somatic,
            goals=goals,
            recent_activity=recent_activity,
            session_id=session_id,
        )
        write_capsule(capsule)
    except Exception as exc:
        logger.warning("continuity live_update failed: %s", exc)
