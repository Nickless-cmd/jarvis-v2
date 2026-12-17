"""Tilbageblik efter stilhed — saml løse ender op fra en afsluttet samtale.

Jarvis har faste kig (heartbeat/outreach) og ting med konkret tid på
(scheduled_tasks/routines), men intet pas, der efter en samtale går stille
genlæser den og spørger: hvad står stadig åbent? Hukommelses-konsolideringen
efter hver run producerer noter, ikke åbne løkker. Idle-konsolideringen er
intern og usynlig. Denne producent lukker det hul — og kun det.

Design, bevidst smalt:
* Trigger: seneste besked i sessionen er ældre end `quiet_minutes`, og
  sessionens sidste besked er ikke allerede kigget på (idempotency på
  sidste besked-id, så et tik i minuttet ikke producerer i det uendelige).
* Udtræk: deterministisk og læsbart — ubesvaret spørgsmål fra brugeren,
  løfte fra Jarvis om at vende tilbage, nævnt frist/dato, eksplicit
  udskudt beslutning. Ingen model i dette pas; en model kan forfine
  teksten senere, men porten skal være målbar først.
* Levering: højst én kandidat pr. tilbageblik, gennem den eksisterende
  `proactive_candidates`-kø, så presence-gate, caps og digest i
  `proactivity_bridge` gælder uændret. Tavshed er standardudfaldet:
  ingen løse ender, ingen kandidat.
* Flag: `conversation_lookback_enabled`, default False. Slået fra er
  tick() en no-op, der ikke engang læser databasen.
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable, Iterable

logger = logging.getLogger(__name__)

QUIET_MINUTES_DEFAULT = 45
MAX_LOOPS_IN_CANDIDATE = 3
_MAX_TEXT_CHARS = 240

_PROMISE_PATTERNS = (
    re.compile(r"\bjeg vender tilbage\b", re.IGNORECASE),
    re.compile(r"\bjeg (?:tjekker|undersøger|kigger på) (?:det|den|dette)\b", re.IGNORECASE),
    re.compile(r"\bkommer tilbage med\b", re.IGNORECASE),
)
_DEFERRED_PATTERNS = (
    re.compile(r"\bvi (?:tager|beslutter|afgør) (?:det|den) (?:senere|i morgen)\b", re.IGNORECASE),
    re.compile(r"\b(?:beslutning\w*|valg\w*) (?:står|er) (?:stadig )?åben\b", re.IGNORECASE),
    re.compile(r"\bventer på (?:dit|jeres) (?:svar|ja|valg)\b", re.IGNORECASE),
)
_NEGATION = re.compile(r"\b(?:ikke|aldrig|endnu ikke)\b", re.IGNORECASE)
_FULFILLED_PATTERNS = (
    re.compile(r"\bher er (?:svaret|resultatet|det)\b", re.IGNORECASE),
    re.compile(r"\bsvaret er\b", re.IGNORECASE),
    re.compile(r"\bdet er (?:gjort|klaret|færdigt|fundet)\b", re.IGNORECASE),
    re.compile(r"\b(?:besluttet|afgjort|valgt)\b", re.IGNORECASE),
)
_DEADLINE_PATTERNS = (
    re.compile(r"\b(?:senest|frist(?:en)?(?: er)?|deadline)\b[^.!?]{0,60}", re.IGNORECASE),
    re.compile(r"\b(?:i morgen|på (?:mandag|tirsdag|onsdag|torsdag|fredag|lørdag|søndag))\b[^.!?]{0,60}", re.IGNORECASE),
    re.compile(r"\b\d{1,2}[./-]\d{1,2}(?:[./-]\d{2,4})?\b[^.!?]{0,40}"),
)


@dataclass(frozen=True)
class Message:
    role: str
    text: str
    created_at: datetime
    message_id: str = ""
    session_id: str = ""
    user_id: str = ""
    workspace: str = ""


@dataclass(frozen=True)
class OpenLoop:
    kind: str  # unanswered_question | promise | deferred_decision | deadline
    text: str


def _clean(text: str) -> str:
    return " ".join(str(text or "").split())[:_MAX_TEXT_CHARS].strip()


def extract_open_loops(messages: Iterable[Message]) -> list[OpenLoop]:
    """Løse ender i én samtale, i samtaleorden, dedupliceret på tekst."""
    msgs = [m for m in messages if _clean(m.text)]
    loops: list[OpenLoop] = []
    seen: set[str] = set()

    def add(kind: str, text: str) -> None:
        cleaned = _clean(text)
        key = cleaned.lower()
        if cleaned and key not in seen:
            seen.add(key)
            loops.append(OpenLoop(kind=kind, text=cleaned))

    for i, msg in enumerate(msgs):
        # Indfriet senere i samtalen er ikke en løs ende (Codex-fund PR #37).
        fulfilled_later = any(
            m.role == "assistant"
            and not _NEGATION.search(m.text)
            and any(p.search(m.text) for p in _FULFILLED_PATTERNS)
            for m in msgs[i + 1:]
        )
        if msg.role == "assistant" and not fulfilled_later and not _NEGATION.search(msg.text):
            for pattern in _PROMISE_PATTERNS:
                if pattern.search(msg.text):
                    add("promise", msg.text)
                    break
        if not fulfilled_later:
            for pattern in _DEFERRED_PATTERNS:
                if pattern.search(msg.text):
                    add("deferred_decision", msg.text)
                    break
        for pattern in _DEADLINE_PATTERNS:
            match = pattern.search(msg.text)
            if match:
                add("deadline", match.group(0))
                break
        # Ubesvaret spørgsmål: brugerens spørgsmål uden et senere svar.
        if msg.role == "user" and "?" in msg.text:
            answered = any(m.role == "assistant" for m in msgs[i + 1:])
            if not answered:
                add("unanswered_question", msg.text)
    return loops


def build_candidate_text(loops: list[OpenLoop]) -> str:
    """Én kort kandidat-tekst, eller tom streng når der intet er at samle op."""
    if not loops:
        return ""
    labels = {
        "unanswered_question": "ubesvaret spørgsmål",
        "promise": "lovet opfølgning",
        "deferred_decision": "åben beslutning",
        "deadline": "nævnt frist",
    }
    parts = [f"{labels.get(loop.kind, loop.kind)}: {loop.text}" for loop in loops[:MAX_LOOPS_IN_CANDIDATE]]
    return "Fra vores sidste samtale står det her stadig åbent — " + "; ".join(parts)


def should_look_back(
    messages: list[Message],
    *,
    now: datetime,
    quiet_minutes: int = QUIET_MINUTES_DEFAULT,
    last_seen_message_id: str = "",
) -> bool:
    if not messages:
        return False
    last = messages[-1]
    if last.message_id and last.message_id == last_seen_message_id:
        return False
    age_minutes = (now - last.created_at).total_seconds() / 60.0
    return age_minutes >= quiet_minutes


# Holdbar markør pr. session i runtime_state_kv: nøglen binder workspace,
# principal, session og sidste besked-id, så genstart og flere workers ikke
# giver dubletter, og markøren sættes først EFTER accepteret kandidat eller
# dokumenteret "ingen løse ender" — en afvist enqueue må ikke give tab
# (GPT-feedback på PR #37).
_MARKER_PREFIX = "conversation_lookback."


def _marker_key(workspace: str, user_id: str, session_id: str, last_message_id: str = "") -> str:
    # Per-event identitet: uden message_id i nøglen ville første claim
    # blokere alle senere tilbageblik i samme session (GPT-fund v3).
    return f"{_MARKER_PREFIX}{workspace}|{user_id}|{session_id}|{last_message_id}"


def _read_marker(key: str) -> str:
    try:
        from core.runtime.db import get_runtime_state_value

        value = get_runtime_state_value(key, default=None)
        return str(value.get("last_message_id") or "") if isinstance(value, dict) else ""
    except Exception:
        logger.debug("conversation_lookback: markør kunne ikke læses", exc_info=True)
        return ""


def _write_marker(key: str, last_message_id: str) -> bool:
    try:
        from core.runtime.db import set_runtime_state_value

        set_runtime_state_value(key, {"last_message_id": last_message_id})
        return True
    except Exception:
        logger.debug("conversation_lookback: markør kunne ikke skrives", exc_info=True)
        return False


def _claim(key: str, last_message_id: str) -> bool:
    """Atomisk claim: INSERT OR IGNORE, kun én worker vinder.

    Claim før enqueue forhindrer dubletter ved samtidige workers. Crash
    efter claim før enqueue giver tab frem for dublet — det bevidste valg
    for en proaktiv besked. Afvist enqueue frigiver claimet igen.
    """
    try:
        import json as _json
        from datetime import datetime as _dt, timezone as _tz

        from core.runtime.db import connect

        with connect() as conn:
            cursor = conn.execute(
                "INSERT OR IGNORE INTO runtime_state_kv (key, value_json, updated_at) "
                "VALUES (?, ?, ?)",
                (key, _json.dumps({"last_message_id": last_message_id}),
                 _dt.now(_tz.utc).isoformat()),
            )
            conn.commit()
            return cursor.rowcount == 1
    except Exception:
        logger.debug("conversation_lookback: claim fejlede", exc_info=True)
        return False


def _release_claim(key: str, last_message_id: str = "") -> None:
    try:
        import json as _json

        from core.runtime.db import connect

        with connect() as conn:
            conn.execute(
                "DELETE FROM runtime_state_kv WHERE key = ? AND value_json = ?",
                (key, _json.dumps({"last_message_id": last_message_id})),
            )
            conn.commit()
    except Exception:
        logger.debug("conversation_lookback: claim kunne ikke frigives", exc_info=True)


def _flag_enabled() -> bool:
    try:
        from core.runtime.settings import load_settings

        return bool(getattr(load_settings(), "conversation_lookback_enabled", False))
    except Exception:
        logger.debug("conversation_lookback: flag kunne ikke læses", exc_info=True)
        return False


def _load_recent_sessions(limit: int = 60, max_sessions: int = 5) -> list[list[Message]]:
    """Ejerstemplede menneskesamtaler i ejerens registrerede workspace.

    Beskedforfattere er ikke sessions-ejerskab. Legacy uden stempel,
    autonome sessioner og fremmede workspaces må aldrig være kilder til
    en besked til maskinens ejer. Uden autoritativ identitet læses intet.
    """
    try:
        from core.identity.owner_resolver import owner_user_id
        from core.identity.users import find_user_by_discord_id
        from core.runtime.db import connect

        owner = str(owner_user_id() or "").strip()
        registered = find_user_by_discord_id(owner) if owner else None
        workspace = str(getattr(registered, "workspace", "") or "").strip()
        if not owner or not workspace or getattr(registered, "role", "") != "owner":
            return []
        with connect() as conn:
            session_rows = conn.execute(
                "SELECT s.session_id, MAX(m.id) AS last_id FROM chat_sessions s "
                "JOIN chat_messages m ON m.session_id = s.session_id "
                "WHERE s.owner_user_id = ? AND s.session_id LIKE 'chat-%' "
                "AND m.role = 'user' AND m.user_id = ? AND m.workspace_name = ? "
                "GROUP BY s.session_id ORDER BY last_id DESC LIMIT ?",
                (owner, owner, workspace, max(1, min(int(max_sessions), 20))),
            ).fetchall()
            all_rows = []
            for session_id, _last_id in session_rows:
                all_rows.append(conn.execute(
                    "SELECT m.message_id, m.session_id, m.role, m.content, "
                    "s.owner_user_id, m.created_at, m.workspace_name "
                    "FROM chat_messages m JOIN chat_sessions s ON s.session_id = m.session_id "
                    "WHERE m.session_id = ? AND s.owner_user_id = ? AND m.workspace_name = ? "
                    "AND (m.role = 'assistant' OR (m.role = 'user' AND m.user_id = ?)) "
                    "ORDER BY m.id DESC LIMIT ?",
                    (session_id, owner, workspace, owner, max(1, min(int(limit), 200))),
                ).fetchall())
    except Exception:
        logger.debug("conversation_lookback: kunne ikke læse chat_messages", exc_info=True)
        return []
    sessions: list[list[Message]] = []
    for rows in all_rows:
        messages: list[Message] = []
        for message_id, sid, role, content, user_id, created_at, workspace in reversed(rows):
            try:
                ts = datetime.fromisoformat(str(created_at).replace("Z", "+00:00"))
            except ValueError:
                logger.debug("conversation_lookback: ugyldigt tidsstempel", exc_info=True)
                continue
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=timezone.utc)
            messages.append(Message(
                role=str(role), text=str(content), created_at=ts,
                message_id=str(message_id), session_id=str(sid), user_id=str(user_id or ""),
                workspace=str(workspace or ""),
            ))
        if messages:
            sessions.append(messages)
    return sessions


def _enqueue(text: str, *, session_id: str, user_id: str) -> dict[str, Any]:
    from core.services.proactive_candidates import add_candidate

    return add_candidate(
        source="conversation_lookback", text=text, priority="medium",
        kind="open_loop", session_id=session_id, user_id=user_id or None,
    )


def tick(
    _seconds: float = 0.0,
    *,
    now: datetime | None = None,
    loader: Callable[[], list[list[Message]]] | None = None,
    enqueue: Callable[..., dict[str, Any]] | None = None,
    enabled: bool | None = None,
    quiet_minutes: int = QUIET_MINUTES_DEFAULT,
    read_marker: Callable[[str], str] | None = None,
    write_marker: Callable[[str, str], bool] | None = None,
    claim: Callable[[str, str], bool] | None = None,
    release_claim: Callable[[str, str], None] | None = None,
) -> dict[str, Any]:
    """Ét tilbageblik-pas. Selv-sikker: kaster aldrig ind i heartbeat."""
    try:
        if enabled is None:
            enabled = _flag_enabled()
        if not enabled:
            return {"status": "disabled"}
        now = now or datetime.now(timezone.utc)
        sessions = (loader or _load_recent_sessions)()
        if not sessions:
            return {"status": "no_messages"}
        for messages in sessions:
            if not messages:
                continue
            session_id = messages[-1].session_id
            owner = next((m.user_id for m in messages if m.user_id), "")
            workspace = next((m.workspace for m in messages if m.workspace), "")
            key = _marker_key(workspace, owner, session_id, messages[-1].message_id)
            if not should_look_back(
                messages, now=now, quiet_minutes=quiet_minutes,
                last_seen_message_id=(read_marker or _read_marker)(key),
            ):
                continue
            loops = extract_open_loops(messages)
            text = build_candidate_text(loops)
            if not text:
                (write_marker or _write_marker)(key, messages[-1].message_id)
                continue
            if not (claim or _claim)(key, messages[-1].message_id):
                continue  # en anden worker vandt claimet
            try:
                result = (enqueue or _enqueue)(
                    text, session_id=session_id, user_id=owner,
                )
            except Exception:
                (release_claim or _release_claim)(key, messages[-1].message_id)
                raise
            if str(result.get("status") or "") not in ("added", "duplicate"):
                (release_claim or _release_claim)(key, messages[-1].message_id)
            return {"status": "candidate", "loops": len(loops), "result": result}
        return {"status": "not_quiet_or_seen"}
    except Exception:
        logger.debug("conversation_lookback tick fejlede", exc_info=True)
        return {"status": "error"}
