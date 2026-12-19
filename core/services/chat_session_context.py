"""Session context readers and compact markers."""
from __future__ import annotations
from core.services import chat_sessions as _facade

def recent_chat_session_messages(session_id: str, *, limit: int = 12) -> list[dict[str, str]]:
    normalized = (session_id or "").strip()
    if not normalized:
        return []
    with _facade.connect() as conn:
        rows = conn.execute(
            """
            SELECT message_id, role, content, created_at, user_id, reasoning_content,
                   content_json
            FROM chat_messages
            WHERE session_id = ? AND role != 'compact_marker'
            ORDER BY id DESC
            LIMIT ?
            """,
            (normalized, max(limit, 1)),
        ).fetchall()
    # §16.2 / task 3.3: sessions-laeserne er de ENESTE der dekrypterer.
    # Alle andre laesere af chat_messages ser cifferteksten, og det er
    # meningen — nordstjernen siger at hverken Bjoern eller Jarvis maa
    # kunne laese en andens private session. No-op for owner-raekker.
    return _facade.dekrypter_sessionsraekker(
        [
            {
                # `message_id` kom til 20/9-2026: komponistens forslag skal kunne
                # pege på DEN besked det blev udledt af, når valget registreres.
                # Et ekstra felt bryder ingen læser — de plukker de nøgler de bruger.
                "message_id": str(row["message_id"] or ""),
                "role": str(row["role"]),
                "content": str(row["content"]),
                "created_at": str(row["created_at"]),
                "user_id": str(row["user_id"] or ""),
                "reasoning_content": str(row["reasoning_content"] or ""),
            }
            for row in reversed(rows)
        ],
        normalized,
    )


def chat_session_messages_since_last_compact(
    session_id: str,
    *,
    max_total: int = 4000,
) -> list[dict[str, str]]:
    """Hent ALT efter seneste compact_marker (eller hele session hvis ingen).

    2026-06-09 (cache-fix): den anden variant
    `recent_chat_session_messages_by_user_turns` har sliding-window adfærd
    der bryder DeepSeek prefix-cache hver tur (ældste turn dropped + nyeste
    appended → 0% transcript-cache). Den her er growing-window: prefix er
    stabilt mellem turns, kun nye beskeder ændrer det. Når compact rammer
    (200K tokens default), opdateres compact_marker og dette starter forfra
    med kortere historie.

    Net effekt: cache hit rate på transcript-delen forventes >80% mellem
    compactions, vs ~0% med sliding-window.
    """
    normalized = (session_id or "").strip()
    if not normalized:
        return []
    with _facade.connect() as conn:
        # Find seneste compact_marker id (hvis nogen)
        marker_row = conn.execute(
            "SELECT id FROM chat_messages WHERE session_id = ? "
            "AND role = 'compact_marker' ORDER BY id DESC LIMIT 1",
            (normalized,),
        ).fetchone()
        if marker_row is not None:
            since_id = int(marker_row["id"])
            rows = conn.execute(
                """
                SELECT id, role, content, created_at, user_id, reasoning_content
                FROM chat_messages
                WHERE session_id = ? AND role != 'compact_marker' AND id > ?
                ORDER BY id ASC LIMIT ?
                """,
                (normalized, since_id, max_total),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT id, role, content, created_at, user_id, reasoning_content
                FROM chat_messages
                WHERE session_id = ? AND role != 'compact_marker'
                ORDER BY id ASC LIMIT ?
                """,
                (normalized, max_total),
            ).fetchall()
    # §16.2 / task 3.3: sessions-laeserne er de ENESTE der dekrypterer.
    # Alle andre laesere af chat_messages ser cifferteksten, og det er
    # meningen — nordstjernen siger at hverken Bjoern eller Jarvis maa
    # kunne laese en andens private session. No-op for owner-raekker.
    return _facade.dekrypter_sessionsraekker(
        [
            {
                "id": int(row["id"]),
                "role": str(row["role"]),
                "content": str(row["content"]),
                "created_at": str(row["created_at"]),
                "user_id": str(row["user_id"] or ""),
                "reasoning_content": str(row["reasoning_content"] or ""),
            }
            for row in rows
        ],
        normalized,
    )


def recent_chat_session_messages_by_user_turns(
    session_id: str,
    *,
    user_turns: int = 30,
    max_total: int = 4000,
) -> list[dict[str, str]]:
    """Hent de seneste N *user-turns* og alt der hører til dem.

    Anchor er user-beskeder: vi finder id'et på den N'te-seneste user
    message og returnerer alt med id >= det (user, assistant, tool —
    `compact_marker` ekskluderes). Det betyder at "30 turns" rent
    faktisk = 30 reelle samtale-runder, ikke 30 tilfældige rows hvor
    de fleste kan være interne tool-resultater fra en enkelt agentic
    runde.

    Baggrund (2026-06-09): den gamle `recent_chat_session_messages(
    limit=60)` tællte alle roller. I tool-tunge sessions (3-8 tool
    calls per assistant-svar) endte 54 ud af 60 slots med at være
    tool-rows, så kun ~6 ægte user/assistant turns overlevede ud i
    prompt'en. Det er den arkitektoniske rod til "Jarvis husker kun
    5-6 beskeder afbag."

    `max_total` er en hård safety-cap der bevarer de *nyeste* rows
    hvis en enkelt user-turn fylder absurd meget (autonomous loop,
    skill-chain). 4000 rows × selv 1500 chars gennemsnit = ~6 MB, og
    derefter rammer vi auto-compact alligevel.
    """
    normalized = (session_id or "").strip()
    if not normalized:
        return []
    user_turns = max(user_turns, 1)
    with _facade.connect() as conn:
        anchor_row = conn.execute(
            """
            SELECT id FROM chat_messages
            WHERE session_id = ? AND role = 'user'
            ORDER BY id DESC LIMIT 1 OFFSET ?
            """,
            (normalized, user_turns - 1),
        ).fetchone()
        if anchor_row is None:
            # Færre user-turns end ønsket — tag bare alle non-marker rows
            rows = conn.execute(
                """
                SELECT role, content, created_at, user_id, reasoning_content
                FROM chat_messages
                WHERE session_id = ? AND role != 'compact_marker'
                ORDER BY id ASC
                LIMIT ?
                """,
                (normalized, max_total),
            ).fetchall()
        else:
            anchor_id = int(anchor_row["id"])
            rows = conn.execute(
                """
                SELECT role, content, created_at, user_id, reasoning_content
                FROM chat_messages
                WHERE session_id = ? AND role != 'compact_marker' AND id >= ?
                ORDER BY id ASC
                LIMIT ?
                """,
                (normalized, anchor_id, max_total),
            ).fetchall()
    # §16.2 / task 3.3: sessions-laeserne er de ENESTE der dekrypterer.
    # Alle andre laesere af chat_messages ser cifferteksten, og det er
    # meningen — nordstjernen siger at hverken Bjoern eller Jarvis maa
    # kunne laese en andens private session. No-op for owner-raekker.
    return _facade.dekrypter_sessionsraekker(
        [
            {
                "role": str(row["role"]),
                "content": str(row["content"]),
                "created_at": str(row["created_at"]),
                "user_id": str(row["user_id"] or ""),
                "reasoning_content": str(row["reasoning_content"] or ""),
            }
            for row in rows
        ],
        normalized,
    )


def _ensure_compact_marker_git_sha_column() -> None:
    """Add git_sha column to chat_messages if it doesn't exist (idempotent migration)."""
    try:
        from core.runtime.db import connect as _connect
        with _connect() as _conn:
            _conn.execute(
                "ALTER TABLE chat_messages ADD COLUMN git_sha TEXT NOT NULL DEFAULT ''"
            )
    except Exception:
        pass  # Column already exists


def store_compact_marker(
    session_id: str,
    summary_text: str,
    git_sha: str = "",
) -> str:
    """Store a compact marker for the session. Returns the marker message_id.

    If git_sha is provided, it's stored alongside the marker for later
    freshness checks (Lag B — see core/context/compact_ground_truth.py).
    """
    _facade._ensure_compact_marker_git_sha_column()
    normalized_session = (session_id or "").strip()
    if not normalized_session:
        raise ValueError("session_id must not be empty")
    normalized_content = str(summary_text or "").strip()
    if not normalized_content:
        raise ValueError("summary_text must not be empty")
    normalized_git_sha = (git_sha or "").strip()
    timestamp = _facade.datetime.now(_facade.UTC).isoformat()
    marker_id = f"compact-{_facade.uuid4().hex}"
    from core.runtime.db_session_ledger import storage_mode as _tilstand
    with _facade.connect() as conn:
        try:
            kanonisk = _tilstand(normalized_session, conn=conn) == "ledger"
        except Exception:
            _facade.logger.warning("chat_sessions: kunne ikke laese storage_mode for %s — "
                           "skriver markoeren som legacy", normalized_session,
                           exc_info=True)
            kanonisk = False
        if not kanonisk:
            from core.services.projection_chat_messages import guard_direct_write
            guard_direct_write(normalized_session, conn=conn)
            # En markør sammenfatter samtalen omkring sig. For en members
            # session er den derfor lige så følsom som beskederne — men den
            # skrives uden workspace og bruger, så ejerskabet hentes fra
            # sessionens egne rækker.
            from core.services.chat_crypto import (
                kryptering_slaaet_til, krypter, medlem_for_session,
            )
            _medlem = medlem_for_session(normalized_session, conn=conn)
            _indhold = normalized_content
            _kr_flag = 0
            if _medlem is not None and kryptering_slaaet_til():
                _indhold = krypter(normalized_content, _medlem)
                _kr_flag = 1
            conn.execute(
                """
                INSERT INTO chat_messages (message_id, session_id, role, content, git_sha,
                                           created_at, encrypted)
                VALUES (?, ?, 'compact_marker', ?, ?, ?, ?)
                """,
                (marker_id, normalized_session, _indhold, normalized_git_sha,
                 timestamp, _kr_flag),
            )

    # En markør ER en `chat_messages`-række — samme tabel, samme id-kolonne,
    # bare en anden rolle. Derfor følger den nøjagtig samme to veje som en
    # besked: gennem handlet når ledgeren er sandheden, ellers i skyggen.
    #
    # Den KASTEDE tidligere for en ledger-session, fordi markør-skrivningen
    # ikke var koblet. Det var den rigtige opførsel dengang — fejl højt frem
    # for tavst at skrive en række der ikke kan genskabes — men det var en
    # landmine, og nu er den koblet.
    if kanonisk:
        from core.services.ledger_write_path import append_message as _ledger_skriv
        _ledger_skriv(normalized_session, role="compact_marker",
                      content=normalized_content, created_at=timestamp,
                      git_sha=normalized_git_sha, message_id=marker_id,
                      owner="compact")
    else:
        from core.services.shadow_ledger_writer import shadow_append
        shadow_append(normalized_session, message_id=marker_id,
                      role="compact_marker", content=normalized_content,
                      created_at=timestamp, git_sha=normalized_git_sha)
    return marker_id


def get_compact_marker_with_sha(session_id: str) -> tuple[str | None, str | None]:
    """Return (summary, git_sha) of the most recent compact marker, or (None, None)."""
    try:
        _facade._ensure_compact_marker_git_sha_column()
    except Exception:
        pass
    normalized = (session_id or "").strip()
    if not normalized:
        return (None, None)
    with _facade.connect() as conn:
        row = conn.execute(
            """
            SELECT content, git_sha FROM chat_messages
            WHERE session_id = ? AND role = 'compact_marker'
            ORDER BY id DESC
            LIMIT 1
            """,
            (normalized,),
        ).fetchone()
    if row:
        return (str(row["content"]), str(row["git_sha"]) if row["git_sha"] else None)
    return (None, None)


def get_compact_marker(session_id: str) -> str | None:
    """Return the most recent compact marker summary for the session, or None."""
    normalized = (session_id or "").strip()
    if not normalized:
        return None
    with _facade.connect() as conn:
        row = conn.execute(
            """
            SELECT content FROM chat_messages
            WHERE session_id = ? AND role = 'compact_marker'
            ORDER BY id DESC
            LIMIT 1
            """,
            (normalized,),
        ).fetchone()
    return str(row["content"]) if row else None


def recent_chat_tool_messages(session_id: str, *, limit: int = 6) -> list[dict[str, str]]:
    normalized = (session_id or "").strip()
    if not normalized:
        return []
    with _facade.connect() as conn:
        rows = conn.execute(
            """
            SELECT role, content, created_at
            FROM chat_messages
            WHERE session_id = ? AND role = 'tool'
            ORDER BY id DESC
            LIMIT ?
            """,
            (normalized, max(limit, 1)),
        ).fetchall()
    # §16.2 / task 3.3: sessions-laeserne er de ENESTE der dekrypterer.
    # Alle andre laesere af chat_messages ser cifferteksten, og det er
    # meningen — nordstjernen siger at hverken Bjoern eller Jarvis maa
    # kunne laese en andens private session. No-op for owner-raekker.
    return _facade.dekrypter_sessionsraekker(
        [
            {
                "role": str(row["role"]),
                "content": str(row["content"]),
                "created_at": str(row["created_at"]),
            }
            for row in reversed(rows)
        ],
        normalized,
    )

