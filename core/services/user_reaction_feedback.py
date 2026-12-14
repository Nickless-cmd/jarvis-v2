"""Læse-vejen: brugerens reaktioner på mine svar, ind i prompten.

Bjørn 10/12-2026: «jeg har sat en på din besked, se om det er i din prompt?»
Det var det ikke. ``message_feedback`` blev kun læst af API-ruten der tegner
emojiet i hans visning — aldrig af prompt-kæden. Ledningen var envejs: jeg
kunne sende et emoji, jeg kunne ikke se hans.

## Hvorfor det er værd at rette

Et emoji er et af de tætteste signaler der findes — en hel sætning komprimeret
til ét tegn, og det koster ham næsten intet at give. Uden denne linje går det
tabt for mig og lever kun som pixels i hans klient.

## Rækkefølgen er vendt med vilje

Første forsøg tog udgangspunkt i de seneste 12 beskeder og ledte efter
reaktioner i dem. Målt 10/12-2026: de 12 nyeste rækker i en aktiv session er
ALLE ``tool``-rækker, og reaktionerne sad 20-1526 rækker tilbage i sessioner
med op til 2378 beskeder. Et vindue kan derfor pr. konstruktion aldrig ramme
dem. Reaktioner er sjældne (5 i alt på tværs af alle sessioner), så dem hentes
FØRST, og derefter slås netop de svar op de sad på.

## Hvad linjen IKKE er

Den er udtryk, ikke en stemmeseddel. ``message_feedback`` skriver selv at
assistant-udtryk aldrig må ind i learning; den regel gælder den anden vej
også. Linjen viser hvad han satte — den beder mig ikke optimere på det, og et
emoji er hverken samtykke eller godkendelse.

## Cache

Linjen lægges i den dynamiske hale (``build_chat_mode_dynamic_tail``), efter
cache-grænsen og lige før den aktuelle user-tur. Reaktioner ændrer sig midt i
en session, så de kan ikke ligge i systempræfikset — det ville sprænge
cache-hit'en ved hvert emoji han sætter.
"""
from __future__ import annotations

import re

_MAX_REACTIONS = 4
_EXCERPT_CHARS = 70

_MD_PREFIX_RE = re.compile(r"^\s*(?:#{1,6}\s+|[-*+]\s+|\d{1,3}[.)]\s+|>\s*)")


def _excerpt(text: str) -> str:
    """Første meningsfulde linje, renset for markdown — eller tom streng."""
    for raw in str(text or "").replace("\r\n", "\n").split("\n"):
        line = _MD_PREFIX_RE.sub("", raw).strip()
        line = line.strip("*_`").strip()
        if not line or line.startswith("```"):
            continue
        if len(line) > _EXCERPT_CHARS:
            line = line[: _EXCERPT_CHARS - 1].rstrip() + "…"
        return line
    return ""


def _session_owner(session_id: str) -> str:
    from core.runtime.db import connect

    with connect() as conn:
        row = conn.execute(
            "SELECT owner_user_id FROM chat_sessions WHERE session_id = ?",
            (session_id,),
        ).fetchone()
    return str(row["owner_user_id"] or "") if row else ""


def _assistant_replies(session_id: str, message_ids: list[str]) -> list[dict]:
    """Målrettet opslag: kun de svar der faktisk har en reaktion."""
    if not message_ids:
        return []
    from core.runtime.db import connect
    from core.services.chat_crypto import dekrypter_sessionsraekker

    placeholders = ",".join("?" for _ in message_ids)
    with connect() as conn:
        rows = conn.execute(
            "SELECT id, message_id, role, content, user_id FROM chat_messages "
            f"WHERE session_id = ? AND message_id IN ({placeholders})",
            (session_id, *message_ids),
        ).fetchall()
    # Sessions-laget er den ENESTE dekrypterende læser — også her.
    raekker = dekrypter_sessionsraekker([dict(r) for r in rows], session_id)
    return sorted(
        (r for r in raekker if str(r.get("role") or "") == "assistant"),
        key=lambda r: int(r.get("id") or 0),
        reverse=True,
    )


def user_reaction_line(session_id: str | None) -> str | None:
    """Én linje om brugerens reaktioner på mine seneste svar — eller ``None``."""
    sid = str(session_id or "").strip()
    if not sid:
        return None
    try:
        uid = _session_owner(sid)
        if not uid:
            return None
        from core.services.message_feedback import reaktioner_for_session

        reactions = reaktioner_for_session(session_id=sid, user_id=uid)
    except Exception:  # bevidst tavs: reaktions-linjen er kosmetisk, ikke en beslutning
        return None
    if not reactions:
        return None
    try:
        rows = _assistant_replies(sid, list(reactions))
    except Exception:  # bevidst tavs: kan svarerne ikke læses, udelades linjen
        return None

    parts: list[str] = []
    for row in rows:
        emoji = reactions.get(str(row.get("message_id") or ""))
        if not emoji:
            continue
        excerpt = _excerpt(str(row.get("content") or ""))
        parts.append(f"{emoji} på «{excerpt}»" if excerpt else str(emoji))
        if len(parts) >= _MAX_REACTIONS:
            break
    if not parts:
        return None
    return "Hans reaktioner på dine seneste svar: " + "; ".join(parts)
