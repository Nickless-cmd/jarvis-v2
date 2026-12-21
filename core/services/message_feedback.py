"""Ros og ris på Jarvis' svar — og hvad de bliver til.

Bjørn 12/9-2026: «sørg for de faktisk har en funktion der tjener ham … lad
folks ris og ros give en effekt … en gang om måneden reviewer han dem, og dem
af dem der er værd at gemme som enten læring eller overvejelser der kan hjælpe
senere, eller frasortere støj».

Indtil nu stod der i `MessageBubble.tsx`: *«Tommelen er indtil videre KUN
lokal markering. Der er ingen feedback-kanal til serveren endnu, og en knap
der lader som om den sender noget, er værre end ingen knap.»* Kommentaren var
ærlig; knappen var stadig en løgn over for den der trykkede.

## Hvorfor en wakeup og ikke en prompt-sektion

Fordi en prompt-sektion der aldrig bliver læst er husets hyppigste fejl —
`record_action` med nul kaldere, 24 kanaler slukket af en frossen blacklist,
lektier der aldrig nåede prompten. `schedule_self_wakeup` → `dispatch_due_wakeups`
er derimod en vej der ER efterprøvet ende-til-ende (Jarvis, 12/9-2026), og som
giver ham en RIGTIG tur at tænke i frem for et afsnit at skimme.

## Hvorfor den tier når der intet er

En månedlig påmindelse om nul stemmer lærer én at ignorere den månedlige
påmindelse. Tikket skriver kun en wakeup når der faktisk ligger noget.
"""
from __future__ import annotations

import logging
import re
from datetime import UTC, datetime, timedelta
from typing import Any

logger = logging.getLogger(__name__)

# En måned. Ikke 30 dage til punkt og prikke — cadencen skal bare være «sjældent
# nok til at der er noget at se på, tit nok til at det stadig er aktuelt».
_KADENCE_DAGE = 30
_MAKS_I_ET_REVIEW = 60

# Curated, single-grapheme repertoire. Whitelisting the complete strings
# accepts supported ZWJ/variation-selector sequences without accepting arbitrary
# text or several adjacent emoji as one reaction.
SUPPORTED_REACTIONS = frozenset("""
😀 😃 😄 😁 😆 😅 😂 🤣 😊 🙂 🙃 😉 😍 🥰 😘 😋 😜 🤪 🤗 🤭 🤫 🤔 🫡 😐 😑 😶 😏 😒 🙄 😬 🤥 😔 😪 😴 😷 🤒 🤢 🥵 🥶 🥴 😵 🤯 🥳 😎 🤓 🧐 😕 😟 🙁 ☹️ 😮 😲 😳 🥺 😢 😭 😱 😣 😞 😩 😤 😡 🤬 🙏 🫶 💖 💗 💓 💞 💕 💟 ❣️ 💔 ❤️ 🧡 💛 💚 💙 💜 🤎 🖤 🤍 🩷 🩵 💯 💢 💥 💫 💦 💨 👋 ✋ 🖖 👌 🤌 🤏 ✌️ 🤞 🫰 🌟 ⭐ 🌈 ☀️ 🔥 💧 🌊 🌱 🍀 🌸 🌻 🌹 🌍 🌙 ✨ ⚡ 💎 🧪 🧬 🔬 🔭 🛠️ ⚙️ 🧰 💻 🖥️ ⌨️ 🖱️ 📱 📡 🔋 💡 🔦 ⏰ 📈 📉 📊 🧮 🚀 🛸 🏠 🧭 ☕ 🍕 🥑 🥐 🍪 🍰 🧋 🥂
""".split()) | frozenset({"👨‍💻"})

_sidste_tick: datetime | None = None


def _sikr_tabel(conn) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS message_feedback (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            message_id  TEXT NOT NULL,
            session_id  TEXT NOT NULL DEFAULT '',
            user_id     TEXT NOT NULL DEFAULT '',
            vote        TEXT NOT NULL,
            reaction    TEXT NOT NULL DEFAULT '',
            created_at  TEXT NOT NULL,
            reviewed_at TEXT NOT NULL DEFAULT ''
        )
        """
    )
    # Keep emoji reactions in the existing per-message feedback row. This
    # avoids a parallel observation store while preserving thumbs-up/down.
    columns = {str(r[1]) for r in conn.execute("PRAGMA table_info(message_feedback)")}
    if "reaction" not in columns:
        conn.execute("ALTER TABLE message_feedback ADD COLUMN reaction TEXT NOT NULL DEFAULT ''")
    if "reaction_updated_at" not in columns:
        conn.execute("ALTER TABLE message_feedback ADD COLUMN reaction_updated_at TEXT NOT NULL DEFAULT ''")
    # Én stemme pr. besked pr. bruger. Uden den ville et dobbelttryk taelle to
    # gange, og et review ville se en styrke der ikke var der.
    conn.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_message_feedback_unik "
        "ON message_feedback(message_id, user_id)"
    )
    # Mutable current state remains in message_feedback. This append-only
    # lineage records human reactions without copying message text into a
    # learning store. Its lifetime follows chat_messages: conversation rows
    # are kept until the owner deletes/rewinds them (retention_coverage.py).
    conn.execute(
        """CREATE TABLE IF NOT EXISTS message_reaction_events (
            event_id       INTEGER PRIMARY KEY AUTOINCREMENT,
            message_id     TEXT NOT NULL,
            session_id     TEXT NOT NULL,
            scope_user_id  TEXT NOT NULL,
            actor_kind     TEXT NOT NULL,
            actor_id       TEXT NOT NULL,
            direction      TEXT NOT NULL,
            reaction       TEXT NOT NULL DEFAULT '',
            revision       INTEGER NOT NULL,
            event_kind     TEXT NOT NULL,
            created_at     TEXT NOT NULL,
            UNIQUE(message_id, actor_kind, actor_id, revision)
        )"""
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_reaction_events_scope "
        "ON message_reaction_events(scope_user_id, session_id, message_id, revision)"
    )
    # A reaction's source message is its retention boundary. This trigger
    # makes both explicit session deletion and rewind forget the lineage in
    # the same SQLite transaction as deleting the source row.
    conn.execute(
        """CREATE TRIGGER IF NOT EXISTS trg_reaction_lineage_delete_message
           AFTER DELETE ON chat_messages
           BEGIN
             DELETE FROM message_reaction_events WHERE message_id = OLD.message_id;
           END"""
    )


def sæt_stemme(
    *, message_id: str, session_id: str = "", user_id: str = "", vote: str,
) -> dict[str, Any]:
    """Gem (eller fjern) en stemme. `vote=''` fortryder.

    At fortryde SLETTER rækken frem for at gemme en tom streng: en stemme man
    har taget tilbage er ikke data om noget, og den skal ikke tælles med i et
    review som «neutral».
    """
    from core.runtime.db import connect
    mid = str(message_id or "").strip()
    if not mid:
        return {"status": "error", "error": "message_id mangler"}
    v = str(vote or "").strip().lower()
    if v not in ("up", "down", ""):
        return {"status": "error", "error": "vote skal være up, down eller tom"}
    with connect() as conn:
        _sikr_tabel(conn)
        if not v:
            conn.execute(
                "DELETE FROM message_feedback WHERE message_id = ? AND user_id = ?",
                (mid, str(user_id or "")),
            )
            conn.commit()
            return {"status": "ok", "vote": ""}
        conn.execute(
            """
            INSERT INTO message_feedback (message_id, session_id, user_id, vote, created_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(message_id, user_id) DO UPDATE SET
                vote = excluded.vote, created_at = excluded.created_at, reviewed_at = ''
            """,
            (mid, str(session_id or ""), str(user_id or ""), v, _nu()),
        )
        conn.commit()
    return {"status": "ok", "vote": v}


def stemmer_for_session(*, session_id: str, user_id: str = "") -> dict[str, str]:
    """Brugerens stemmer i én samtale: ``{message_id: 'up' | 'down'}``.

    Bruges når en klient (gen)indlæser en samtale, så op/ned-knapperne viser
    serverens sandhed frem for tomt lokalt state.
    """
    from core.runtime.db import connect
    sid = str(session_id or "").strip()
    if not sid:
        return {}
    uid = str(user_id or "")
    with connect() as conn:
        _sikr_tabel(conn)
        rows = conn.execute(
            """
            SELECT message_id, vote
            FROM message_feedback
            WHERE user_id = ?
              AND (
                  session_id = ?
                  OR (session_id = '' AND message_id IN (
                      SELECT message_id FROM chat_messages WHERE session_id = ?
                  ))
              )
            """,
            (uid, sid, sid),
        ).fetchall()
    return {
        str(r["message_id"]): str(r["vote"])
        for r in rows
        if str(r["vote"]) in ("up", "down")
    }


def sæt_reaktion(
    *, message_id: str, session_id: str, user_id: str, reaction: str,
    expected_revision: int | None = None,
) -> dict[str, Any]:
    """Set, replace or retract one supported reaction on a message.

    Reactions share the existing per-message/user current-state row, but do
    not become thumbs votes or enter the current thumbs-only review consumer.
    Each state change also appends a revision-bound, text-free observation.
    Repeating the current value is idempotent; removal appends a tombstone so
    consumers can detect that earlier revisions are no longer current.
    """
    from core.runtime.db import connect
    mid = str(message_id or "").strip()
    emoji = str(reaction or "")
    if not mid:
        return {"status": "error", "error": "message_id mangler"}
    if emoji and emoji not in SUPPORTED_REACTIONS:
        return {"status": "error", "error": "reaktionen skal være ét understøttet emoji"}
    now = _nu()
    uid = str(user_id or "")
    with connect() as conn:
        _sikr_tabel(conn)
        conn.execute("BEGIN IMMEDIATE")
        current = conn.execute(
            "SELECT reaction FROM message_feedback WHERE message_id = ? AND user_id = ?",
            (mid, uid),
        ).fetchone()
        old_emoji = str(current["reaction"] or "") if current else ""
        latest = conn.execute(
            """SELECT revision FROM message_reaction_events
               WHERE message_id = ? AND actor_kind = 'human' AND actor_id = ?
               ORDER BY revision DESC LIMIT 1""",
            (mid, uid),
        ).fetchone()
        old_revision = int(latest["revision"]) if latest else 0
        if expected_revision is not None and expected_revision != old_revision:
            return {"status": "conflict", "reaction": old_emoji, "revision": old_revision}
        if old_emoji == emoji:
            conn.commit()
            return {"status": "ok", "reaction": emoji, "revision": old_revision,
                    "event_kind": "noop", "changed": False}
        revision = old_revision + 1
        event_kind = "retract" if not emoji else ("replace" if old_emoji else "set")
        if not emoji:
            conn.execute(
                "UPDATE message_feedback SET reaction = '', reaction_updated_at = ? "
                "WHERE message_id = ? AND user_id = ?",
                (now, mid, uid),
            )
            conn.execute(
                "DELETE FROM message_feedback WHERE message_id = ? AND user_id = ? "
                "AND vote = '' AND reaction = ''",
                (mid, uid),
            )
        else:
            conn.execute(
                """INSERT INTO message_feedback
                   (message_id, session_id, user_id, vote, reaction, created_at, reaction_updated_at)
                   VALUES (?, ?, ?, '', ?, ?, ?)
                   ON CONFLICT(message_id, user_id) DO UPDATE SET
                       reaction = excluded.reaction,
                       reaction_updated_at = excluded.reaction_updated_at""",
                (mid, str(session_id or ""), uid, emoji, now, now),
            )
        conn.execute(
            """INSERT INTO message_reaction_events
               (message_id, session_id, scope_user_id, actor_kind, actor_id,
                direction, reaction, revision, event_kind, created_at)
               VALUES (?, ?, ?, 'human', ?, 'human_to_jarvis', ?, ?, ?, ?)""",
            (mid, str(session_id or ""), uid, uid, emoji, revision, event_kind, now),
        )
        conn.commit()
    return {"status": "ok", "reaction": emoji, "revision": revision,
            "event_kind": event_kind, "changed": True}


def registrer_jarvis_reaktion(
    *, message_id: str, session_id: str, scope_user_id: str, reaction: str,
) -> dict[str, Any]:
    """Record Jarvis' expressive reaction to an authenticated user's message.

    This is deliberately separate from ``message_feedback``: assistant
    expression is not human feedback and can never enter learning consumers.
    The caller must pass the run's already-authorized principal; no new model
    call or permission is created by this storage boundary.
    """
    from core.runtime.db import connect
    mid = str(message_id or "").strip()
    sid = str(session_id or "").strip()
    uid = str(scope_user_id or "").strip()
    emoji = str(reaction or "")
    if not mid or not sid or not uid:
        return {"status": "error", "error": "message, session og bruger kræves"}
    if emoji and emoji not in SUPPORTED_REACTIONS:
        return {"status": "error", "error": "reaktionen skal være ét understøttet emoji"}
    now = _nu()
    with connect() as conn:
        _sikr_tabel(conn)
        conn.execute("BEGIN IMMEDIATE")
        target = conn.execute(
            "SELECT session_id, role, user_id FROM chat_messages WHERE message_id = ?",
            (mid,),
        ).fetchone()
        if (target is None or str(target["session_id"]) != sid
                or str(target["role"]) != "user"
                or (str(target["user_id"] or "") and str(target["user_id"]) != uid)):
            return {"status": "error", "error": "beskeden er ikke brugerens i denne samtale"}
        latest = conn.execute(
            """SELECT reaction, revision FROM message_reaction_events
               WHERE message_id = ? AND actor_kind = 'assistant' AND actor_id = 'jarvis'
               ORDER BY revision DESC LIMIT 1""",
            (mid,),
        ).fetchone()
        old_emoji = str(latest["reaction"] or "") if latest else ""
        old_revision = int(latest["revision"]) if latest else 0
        if old_emoji == emoji:
            conn.commit()
            return {"status": "ok", "reaction": emoji, "revision": old_revision,
                    "event_kind": "noop", "changed": False}
        revision = old_revision + 1
        event_kind = "retract" if not emoji else ("replace" if old_emoji else "set")
        conn.execute(
            """INSERT INTO message_reaction_events
               (message_id, session_id, scope_user_id, actor_kind, actor_id,
                direction, reaction, revision, event_kind, created_at)
               VALUES (?, ?, ?, 'assistant', 'jarvis', 'jarvis_to_human', ?, ?, ?, ?)""",
            (mid, sid, uid, emoji, revision, event_kind, now),
        )
        conn.commit()
    return {"status": "ok", "reaction": emoji, "revision": revision,
            "event_kind": event_kind, "changed": True}


def reaktioner_for_session(*, session_id: str, user_id: str = "") -> dict[str, str]:
    """Read the authenticated user's current reactions for one session."""
    from core.runtime.db import connect
    sid = str(session_id or "").strip()
    if not sid:
        return {}
    with connect() as conn:
        _sikr_tabel(conn)
        rows = conn.execute(
            """SELECT message_id, reaction FROM message_feedback
               WHERE user_id = ? AND reaction <> '' AND (
                   session_id = ? OR (session_id = '' AND message_id IN (
                       SELECT message_id FROM chat_messages WHERE session_id = ?
                   )))""",
            (str(user_id or ""), sid, sid),
        ).fetchall()
    return {str(r["message_id"]): str(r["reaction"]) for r in rows}


def reaction_state_for_session(*, session_id: str, user_id: str) -> dict:
    """One snapshot of current human reactions and removal versions for CAS."""
    from core.runtime.db import connect
    if not session_id or not user_id:
        return {'reactions': {}, 'revisions': {}}
    with connect() as conn:
        _sikr_tabel(conn)
        rows = conn.execute(
            """SELECT e.message_id, e.reaction, e.revision FROM message_reaction_events e
               JOIN chat_messages m ON m.message_id=e.message_id AND m.session_id=e.session_id
               WHERE e.session_id=? AND e.scope_user_id=? AND e.actor_kind='human' AND e.actor_id=?
               AND NOT EXISTS (SELECT 1 FROM message_reaction_events n
                 WHERE n.message_id=e.message_id AND n.actor_kind=e.actor_kind
                 AND n.actor_id=e.actor_id AND n.revision>e.revision)
               UNION ALL
               SELECT f.message_id,f.reaction,0 FROM message_feedback f
               JOIN chat_messages m ON m.message_id=f.message_id
               WHERE f.user_id=? AND m.session_id=? AND f.reaction<>''
               AND NOT EXISTS (SELECT 1 FROM message_reaction_events n
                 WHERE n.message_id=f.message_id AND n.actor_kind='human' AND n.actor_id=f.user_id)""",
            (session_id, user_id, user_id, user_id, session_id),
        ).fetchall()
    return {'reactions': {str(r['message_id']): str(r['reaction']) for r in rows if r['reaction']},
            'revisions': {str(r['message_id']): int(r['revision']) for r in rows}}


def jarvis_reaktioner_for_session(*, session_id: str, user_id: str) -> dict[str, str]:
    """Project latest assistant expressions, scoped to existing user messages."""
    from core.runtime.db import connect
    if not session_id or not user_id:
        return {}
    with connect() as conn:
        _sikr_tabel(conn)
        rows = conn.execute(
            """SELECT e.message_id, e.reaction
               FROM message_reaction_events e
               JOIN chat_messages m ON m.message_id = e.message_id
               WHERE e.session_id = ? AND e.scope_user_id = ?
                 AND e.actor_kind = 'assistant' AND e.actor_id = 'jarvis'
                 AND m.session_id = e.session_id AND m.role = 'user'
                 AND (m.user_id = e.scope_user_id OR COALESCE(m.user_id, '') = '')
                 AND e.revision = (
                     SELECT MAX(newer.revision) FROM message_reaction_events newer
                     WHERE newer.message_id = e.message_id
                       AND newer.actor_kind = e.actor_kind AND newer.actor_id = e.actor_id
                 ) AND e.reaction <> ''""",
            (session_id, user_id),
        ).fetchall()
    return {str(row["message_id"]): str(row["reaction"]) for row in rows}


def reaktionshistorik_for_session(
    *, session_id: str, user_id: str = "", actor_kind: str = "human",
) -> list[dict[str, Any]]:
    """Return this user's revision history, including retraction tombstones.

    Message text is intentionally not copied here; a future governed consumer
    must resolve it through the authorized message/session boundary.
    """
    from core.runtime.db import connect
    sid, uid = str(session_id or "").strip(), str(user_id or "")
    kind = str(actor_kind or "human").strip()
    if not sid or not uid or kind not in {"human", "assistant"}:
        return []
    with connect() as conn:
        _sikr_tabel(conn)
        rows = conn.execute(
            """SELECT message_id, session_id, scope_user_id, actor_kind, actor_id,
                      direction, reaction, revision, event_kind, created_at
               FROM message_reaction_events
               WHERE session_id = ? AND scope_user_id = ? AND actor_kind = ?
               ORDER BY message_id, revision""",
            (sid, uid, kind),
        ).fetchall()
    return [dict(row) for row in rows]




def ugennemgåede(limit: int = _MAKS_I_ET_REVIEW) -> list[dict[str, Any]]:
    """Stemmer der endnu ikke er set på, ældste først."""
    from core.runtime.db import connect
    with connect() as conn:
        _sikr_tabel(conn)
        rows = conn.execute(
            """
            SELECT f.message_id, f.session_id, f.user_id, f.vote, f.created_at,
                   COALESCE((SELECT substr(content, 1, 400) FROM chat_messages m
                             WHERE m.message_id = f.message_id), '') AS uddrag
            FROM message_feedback f
            WHERE f.reviewed_at = '' AND f.vote IN ('up', 'down')
            ORDER BY f.created_at ASC
            LIMIT ?
            """,
            (max(1, int(limit)),),
        ).fetchall()
    return [dict(r) for r in rows]


def markér_gennemgået(message_ids: list[str]) -> int:
    from core.runtime.db import connect
    ids = [str(m) for m in (message_ids or []) if str(m).strip()]
    if not ids:
        return 0
    with connect() as conn:
        _sikr_tabel(conn)
        q = ",".join("?" for _ in ids)
        cur = conn.execute(
            f"UPDATE message_feedback SET reviewed_at = ? WHERE message_id IN ({q}) AND reviewed_at = ''",
            (_nu(), *ids),
        )
        conn.commit()
        return int(cur.rowcount or 0)


def byg_review_prompt(poster: list[dict[str, Any]]) -> str:
    """Den tekst Jarvis vågner op til.

    Den beder om en DOM, ikke om en opsummering: hver stemme skal ende som
    lektie, overvejelse eller støj. Uden det tredje udfald bliver alt til en
    lektie, og lektie-listen bliver ubrugelig — samme fejl som en badge der
    altid lyser.
    """
    op = sum(1 for p in poster if p.get("vote") == "up")
    ned = len(poster) - op
    linjer = [
        f"Månedens tilbagemeldinger: {op} tommel op, {ned} tommel ned.",
        "",
        "Gå dem igennem én ad gangen. For hver: er den værd at gemme som en",
        "LEKTIE (noget du gør anderledes fremover), som en OVERVEJELSE (noget",
        "der kan blive relevant senere), eller er den STØJ? Det tredje udfald er",
        "det vigtigste — uden det bliver alt til en lektie, og så er listen",
        "ubrugelig.",
        "",
        "Skriv det du beholder ned med de værktøjer du har. Resten lader du gå.",
        "",
    ]
    for p in poster:
        tegn = "👍" if p.get("vote") == "up" else "👎"
        uddrag = " ".join(str(p.get("uddrag") or "").split())[:240]
        linjer.append(f"{tegn} [{p.get('created_at', '')[:10]}] {uddrag or '(ingen tekst gemt)'}")
    return "\n".join(linjer)


def tick_feedback_review(now: datetime | None = None) -> dict[str, Any]:
    """Én gang om måneden: giv Jarvis månedens stemmer at tænke over.

    Selv-sikker og tavs når der intet er. En månedlig påmindelse om nul
    stemmer lærer én at ignorere den månedlige påmindelse.
    """
    global _sidste_tick
    nu = now or datetime.now(UTC)
    if _sidste_tick is not None and (nu - _sidste_tick) < timedelta(days=_KADENCE_DAGE):
        return {"planlagt": False, "grund": "kadence"}

    try:
        poster = ugennemgåede()
    except Exception as exc:
        logger.warning("message_feedback: kunne ikke læse stemmer: %s", exc, exc_info=True)
        return {"planlagt": False, "grund": "fejl", "fejl": str(exc)[:200]}

    # SÆT URET UANSET. Ellers ville en tom måned betyde at vi spurgte
    # databasen ved hvert eneste tick resten af måneden.
    _sidste_tick = nu
    if not poster:
        return {"planlagt": False, "grund": "ingen stemmer"}

    # GENNEM GATEWAYEN (12/11-2026, Bjørn: «lad os tage de 6 kilder med inden
    # deploy»). Kilden siger «der ligger stemmer der skal ses på»; indbakken
    # vurderer om der kan vækkes nu. Før bookede vi selv en vækning her — det
    # var en af de seks veje uden om den ene vækker.
    try:
        from core.services import message_feedback_inbox_adapter as _vaek_adapter
        from core.services.wake_gateway import anmod_om_vaekning

        kv = anmod_om_vaekning(
            kilde="message_feedback",
            sag="tilbagemeldinger:maanedlig",
            tekst=byg_review_prompt(poster),
            source_kind="message_feedback",
            source_id=_vaek_adapter.SOURCE_ID,
            occurrence_id=_vaek_adapter.build_occurrence(
                nu.isoformat(), [str(p.get("message_id") or "") for p in poster]),
        )
        if str(kv.get("status") or "") not in {"queued", "deduped"}:
            return {"planlagt": False, "grund": "wakeup afvist",
                    "fejl": kv.get("grund")}
    except Exception as exc:
        logger.warning("message_feedback: kunne ikke planlægge review: %s", exc, exc_info=True)
        return {"planlagt": False, "grund": "fejl", "fejl": str(exc)[:200]}

    # MARKÉR FØRST NÅR DEN ER PLANLAGT. Markerede vi før, ville en afvist
    # wakeup betyde at månedens stemmer forsvandt uden at nogen så dem.
    antal = markér_gennemgået([str(p.get("message_id") or "") for p in poster])
    logger.info("message_feedback: planlagde gennemgang af %d stemme(r)", antal)
    return {"planlagt": True, "antal": antal}


def _nu() -> str:
    return datetime.now(UTC).isoformat()


def _nulstil_for_tests() -> None:
    global _sidste_tick
    _sidste_tick = None


# ── Flade-scopet feedback (acceptscenarie 83, 18/12-2026) ───────────────────
# Besked-feedback (`message_feedback`) er pr. besked+bruger. En besked kan bære
# flere flader; en stemme på én flade må ikke tælle for en anden. Derfor en
# egen tabel nøglet på (message_id, surface_id, user_id). Revisionen gemmes som
# bevis for hvilken udgave brugeren så, men indgår ikke i nøglen: en ny
# revision af SAMME flade erstatter stemmen.
_SURFACE_ID_MAKS = 200
_SURFACE_TYPE_MAKS = 64
_SURFACE_TYPE_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")


def _sikr_flade_tabel(conn) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS surface_feedback (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            message_id    TEXT NOT NULL,
            session_id    TEXT NOT NULL,
            surface_id    TEXT NOT NULL,
            user_id       TEXT NOT NULL,
            vote          TEXT NOT NULL,
            revision      INTEGER NOT NULL DEFAULT 0,
            surface_type  TEXT NOT NULL DEFAULT '',
            created_at    TEXT NOT NULL
        )
        """
    )
    kolonner = {str(r["name"]) for r in conn.execute("PRAGMA table_info(surface_feedback)").fetchall()}
    if "surface_type" not in kolonner:
        conn.execute("ALTER TABLE surface_feedback ADD COLUMN surface_type TEXT NOT NULL DEFAULT ''")
    conn.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_surface_feedback_unik "
        "ON surface_feedback(message_id, surface_id, user_id)"
    )


def sæt_flade_stemme(
    *, message_id: str, session_id: str, surface_id: str, user_id: str,
    vote: str, revision: int = 0, surface_type: str = "",
) -> dict[str, Any]:
    """Gem/fjern en stemme på ÉN flade i en besked. ``vote=''`` fortryder."""
    from core.runtime.db import connect
    mid = str(message_id or "").strip()
    sid = str(surface_id or "").strip()
    uid = str(user_id or "").strip()
    if not mid or not uid:
        return {"status": "error", "error": "message_id og bruger kræves"}
    if not sid or len(sid) > _SURFACE_ID_MAKS:
        return {"status": "error", "error": "surface_id mangler eller er for langt"}
    v = str(vote or "").strip().lower()
    if v not in ("up", "down", ""):
        return {"status": "error", "error": "vote skal være up, down eller tom"}
    st = str(surface_type or "").strip().lower()
    if st and (len(st) > _SURFACE_TYPE_MAKS or not _SURFACE_TYPE_RE.match(st)):
        return {"status": "error", "error": "ugyldig surface_type"}
    try:
        rev = int(revision or 0)
    except (TypeError, ValueError):  # ikke-numerisk revision afvises eksplicit som valideringsfejl
        return {"status": "error", "error": "revision skal være et heltal"}
    if rev < 0:
        return {"status": "error", "error": "revision skal være >= 0"}
    with connect() as conn:
        _sikr_flade_tabel(conn)
        if not v:
            conn.execute(
                "DELETE FROM surface_feedback WHERE message_id = ? AND surface_id = ? "
                "AND user_id = ?", (mid, sid, uid),
            )
        else:
            conn.execute(
                """
                INSERT INTO surface_feedback
                    (message_id, session_id, surface_id, user_id, vote, revision, surface_type, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(message_id, surface_id, user_id) DO UPDATE SET
                    vote = excluded.vote, revision = excluded.revision,
                    surface_type = CASE
                        WHEN excluded.surface_type != '' THEN excluded.surface_type
                        ELSE surface_feedback.surface_type
                    END,
                    created_at = excluded.created_at
                """,
                (mid, str(session_id or ""), sid, uid, v, rev, st, _nu()),
            )
        conn.commit()
    return {"status": "ok", "surface_id": sid, "vote": v}


def flade_stemmer_for_session(*, session_id: str, user_id: str) -> dict[str, dict[str, str]]:
    """``{message_id: {surface_id: 'up'|'down'}}`` for brugerens egne stemmer."""
    from core.runtime.db import connect
    sid = str(session_id or "").strip()
    uid = str(user_id or "").strip()
    if not sid or not uid:
        return {}
    with connect() as conn:
        _sikr_flade_tabel(conn)
        rows = conn.execute(
            "SELECT message_id, surface_id, vote FROM surface_feedback "
            "WHERE session_id = ? AND user_id = ?", (sid, uid),
        ).fetchall()
    ud: dict[str, dict[str, str]] = {}
    for r in rows:
        ud.setdefault(str(r["message_id"]), {})[str(r["surface_id"])] = str(r["vote"])
    return ud


def flade_praeferencer_for_bruger(
    *, user_id: str, min_netto: int = 2,
) -> dict[str, Any]:
    """Read-only, bruger-scopet flade-præference udledt af ``surface_feedback``.

    Læser udelukkende den angivne brugers egne stemmer med kendt ``surface_type``.
    Skriver aldrig til databasen og ændrer hverken prompt, mandat eller politik;
    kræver mindst ``min_netto`` i nettoscore for at undgå at én enkelt stemme
    vælter præsentationen.
    """
    from core.runtime.db import connect
    uid = str(user_id or "").strip()
    terskel = max(1, int(min_netto))
    if not uid:
        return {"pr_type": {}, "foretrukne": [], "fravalgte": [], "min_netto": terskel}
    with connect() as conn:
        _sikr_flade_tabel(conn)
        rows = conn.execute(
            "SELECT surface_type, vote, COUNT(*) AS antal FROM surface_feedback "
            "WHERE user_id = ? AND surface_type != '' "
            "GROUP BY surface_type, vote",
            (uid,),
        ).fetchall()
    pr_type: dict[str, dict[str, int]] = {}
    for r in rows:
        st = str(r["surface_type"] or "").strip().lower()
        v = str(r["vote"] or "").strip().lower()
        if not st or v not in ("up", "down"):
            continue
        post = pr_type.setdefault(st, {"up": 0, "down": 0, "netto": 0})
        post[v] += int(r["antal"] or 0)
    for post in pr_type.values():
        post["netto"] = post["up"] - post["down"]
    foretrukne = sorted(
        (st for st, p in pr_type.items() if p["netto"] >= terskel),
        key=lambda st: (-pr_type[st]["netto"], st),
    )
    fravalgte = sorted(
        (st for st, p in pr_type.items() if p["netto"] <= -terskel),
        key=lambda st: (pr_type[st]["netto"], st),
    )
    return {
        "pr_type": pr_type,
        "foretrukne": foretrukne,
        "fravalgte": fravalgte,
        "min_netto": terskel,
    }
