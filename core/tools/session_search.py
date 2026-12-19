"""search_sessions tool — cross-channel session search with keyword and semantic modes."""
from __future__ import annotations

from typing import Any

from core.runtime.db import connect
from core.services.chat_sessions import parse_channel_from_session_title

TOOL_DEFINITION = {
    "type": "function",
    "function": {
        "name": "search_sessions",
        "description": (
            "Search across all past chat sessions from all channels (Discord, Telegram, webchat). "
            "Supports keyword matching and semantic similarity search. "
            "Use to recall what was discussed on a specific channel, or to find conversations about a topic."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "What to search for — a topic, phrase, or concept.",
                },
                "mode": {
                    "type": "string",
                    "enum": ["keyword", "semantic", "both"],
                    "description": "Search mode. 'keyword' = exact phrase match, 'semantic' = meaning-based, 'both' = combined (default).",
                },
                "channel": {
                    "type": "string",
                    "enum": ["discord", "telegram", "webchat", "all"],
                    "description": "Filter by channel. Default: 'all'.",
                },
                "since": {
                    "type": "string",
                    "description": "Only return results after this ISO date, e.g. '2026-04-01'.",
                },
                "until": {
                    "type": "string",
                    "description": "Only return results before this ISO date, e.g. '2026-04-20'.",
                },
                "limit": {
                    "type": "integer",
                    "description": "Max results to return (default 10, max 30).",
                },
            },
            "required": ["query"],
        },
    },
}

_CHANNEL_TITLE_PATTERNS: dict[str, str] = {
    "discord": "Discord%",
    "telegram": "Telegram%",
    "webchat": "New chat",
}


def _channel_title_filter(channel: str) -> tuple[str, list[Any]]:
    if channel == "all" or channel not in _CHANNEL_TITLE_PATTERNS:
        return ("", [])
    pattern = _CHANNEL_TITLE_PATTERNS[channel]
    if channel == "webchat":
        return ("AND (s.title = ? OR s.title IS NULL)", [pattern])
    return ("AND s.title LIKE ?", [pattern])


def _row_to_result(row: Any, *, match_type: str) -> dict[str, Any]:
    content = str(row["content"] or "")
    title = str(row["session_title"] or row["session_id"] or "")
    channel_type, channel_detail = parse_channel_from_session_title(title)
    return {
        "message_id": row["message_id"],
        "session_id": row["session_id"],
        "session_title": title,
        "channel": channel_type,
        "channel_detail": channel_detail,
        "role": row["role"],
        "content": content[:2000] + ("…" if len(content) > 2000 else ""),
        "created_at": str(row["created_at"] or "")[:19],
        "match_type": match_type,
    }


def _user_scope_clause(user_id: str) -> tuple[str, list[Any]]:
    """Privatlivs-guard (multi-user northstar): begræns søgningen til sessions der
    tilhører den anmodende bruger — dvs. har MINDST ÉN besked stemplet med dennes
    user_id. Medlemmer (rigtige Discord-ID'er) ser kun deres egne; owner kun sine.
    Tom uid matcher kun user_id='' (legacy/uattribueret owner-æra) — ALDRIG medlemmers
    data, da medlemsbeskeder altid bærer et ikke-tomt discord-id. Fail-closed.
    """
    # Kun regel A: du postede i sessionen. Teams-grenen (delt team-session) blev
    # fjernet 19. aug 2026 sammen med Teams-featuren — scopet er dermed STRAMMERE,
    # aldrig løsere.
    clause = (
        "AND EXISTS (SELECT 1 FROM chat_messages mu "
        "WHERE mu.session_id = m.session_id AND COALESCE(mu.user_id, '') = ?)"
    )
    return clause, [str(user_id or "")]


def _krypterede_traef(
    conn: Any,
    *,
    query: str,
    channel: str,
    since: str | None,
    until: str | None,
    limit: int,
    user_id: str,
) -> list[dict[str, Any]]:
    """Søg i den kaldendes EGNE krypterede beskeder ved at dekryptere i hukommelsen.

    Målt 25/11-2026: `chat_messages.content` er ``enc:v1:<base64>`` for medlemmer
    (se `core/services/chat_crypto.py`). Både `content LIKE ?` og embedding af
    `content` arbejdede derfor på ciffertekst — Michelle fik nul hit på «opskrift»
    selv om ordet stod i hendes egen samtale. Rækkerne er allerede scope-filtreret
    til den kaldende gennem `_user_scope_clause`, så dekrypteringen rører ikke
    andres data, og klarteksten findes kun i dette kalds hukommelse.
    """
    from core.services import chat_crypto

    needle = str(query or "").strip().lower()
    if not needle:
        return []

    channel_clause, channel_params = _channel_title_filter(channel)
    user_clause, user_params = _user_scope_clause(user_id)
    date_clauses: list[str] = []
    date_params: list[str] = []
    if since:
        date_clauses.append("AND m.created_at >= ?")
        date_params.append(since)
    if until:
        date_clauses.append("AND m.created_at <= ?")
        date_params.append(until)

    sql = f"""
        SELECT m.message_id, m.role, m.content, m.created_at, m.session_id,
               s.title AS session_title
        FROM chat_messages m
        LEFT JOIN chat_sessions s ON s.session_id = m.session_id
        WHERE m.encrypted = 1
          AND m.role IN ('user', 'assistant')
          {user_clause}
          {channel_clause}
          {' '.join(date_clauses)}
        ORDER BY m.id DESC
        LIMIT 5000
    """
    params: list[Any] = user_params + channel_params + date_params
    rows = conn.execute(sql, params).fetchall()

    ud: list[dict[str, Any]] = []
    medlem_per_session: dict[str, str | None] = {}
    for row in rows:
        sid = str(row["session_id"] or "")
        if sid not in medlem_per_session:
            # Én nøgleopslag pr. session, ikke pr. besked.
            medlem_per_session[sid] = chat_crypto.medlem_for_session(sid, conn=conn)
        medlem = medlem_per_session[sid]
        if str(row["content"] or "").startswith(chat_crypto._CANONICAL_PREFIX):
            foreign = conn.execute(
                "SELECT 1 FROM chat_messages WHERE session_id=? AND COALESCE(user_id,'')<>'' "
                "AND user_id<>? LIMIT 1", (sid, str(user_id or "")),
            ).fetchone()
            medlem = None if foreign else chat_crypto._verified_canonical_member(str(user_id or ""), conn=conn)
        elif not medlem or medlem != str(user_id or ""):
            # Samme spærring som i `db_fts._search_encrypted_for_owner`: en delt
            # session må ikke give den ene part den andens nøgle.
            continue
        if not medlem:
            continue
        tekst = chat_crypto.dekrypter(row["content"] or "", medlem)
        if chat_crypto.er_krypteret(tekst) or needle not in tekst.lower():
            continue
        ud.append({
            "message_id": row["message_id"], "role": row["role"],
            "content": tekst, "created_at": row["created_at"],
            "session_id": row["session_id"],
            "session_title": row["session_title"],
        })
        if len(ud) >= limit:
            break
    return ud


def _dekrypter_raekker(rows: list[Any], user_id: str) -> list[Any]:
    """Klartekst for den kaldende — se `_krypterede_traef` for hvorfor det er nødvendigt.

    Uden dette blev cifferteksten både embeddet (semantisk søgning på base64) og
    returneret til brugeren som om det var svaret.
    """
    from core.services import chat_crypto

    if not rows:
        return rows
    if not any(chat_crypto.er_krypteret(r["content"]) for r in rows):
        return rows
    medlem_per_session: dict[str, str | None] = {}
    ud: list[Any] = []
    for row in rows:
        sid = str(row["session_id"] or "")
        if sid not in medlem_per_session:
            medlem_per_session[sid] = chat_crypto.medlem_for_session(sid)
        medlem = medlem_per_session[sid]
        if str(row["content"] or "").startswith(chat_crypto._CANONICAL_PREFIX):
            with connect() as conn:
                own = conn.execute(
                    "SELECT 1 FROM chat_messages WHERE session_id=? AND user_id=? LIMIT 1",
                    (sid, str(user_id or "")),
                ).fetchone()
                foreign = conn.execute(
                    "SELECT 1 FROM chat_messages WHERE session_id=? AND COALESCE(user_id,'')<>'' "
                    "AND user_id<>? LIMIT 1", (sid, str(user_id or "")),
                ).fetchone()
                medlem = (chat_crypto._verified_canonical_member(str(user_id or ""), conn=conn)
                          if own and not foreign else None)
        elif not medlem or medlem != str(user_id or ""):
            # Kun den kaldendes EGEN nøgle — se `_krypterede_traef`.
            ud.append(row)
            continue
        if not medlem:
            ud.append(row)
            continue
        kopi = dict(row)
        kopi["content"] = chat_crypto.dekrypter(row["content"] or "", medlem)
        ud.append(kopi)
    return ud


def _keyword_search(
    query: str,
    *,
    channel: str,
    since: str | None,
    until: str | None,
    limit: int,
    user_id: str = "",
) -> list[dict[str, Any]]:
    channel_clause, channel_params = _channel_title_filter(channel)
    user_clause, user_params = _user_scope_clause(user_id)
    date_clauses: list[str] = []
    date_params: list[str] = []
    if since:
        date_clauses.append("AND m.created_at >= ?")
        date_params.append(since)
    if until:
        date_clauses.append("AND m.created_at <= ?")
        date_params.append(until)

    sql = f"""
        SELECT m.message_id, m.role, m.content, m.created_at, m.session_id,
               s.title AS session_title
        FROM chat_messages m
        LEFT JOIN chat_sessions s ON s.session_id = m.session_id
        WHERE m.content LIKE ?
          AND m.role IN ('user', 'assistant')
          {user_clause}
          {channel_clause}
          {' '.join(date_clauses)}
        ORDER BY m.id DESC
        LIMIT ?
    """
    params: list[Any] = [f"%{query}%"] + user_params + channel_params + date_params + [limit]

    with connect() as conn:
        rows = conn.execute(sql, params).fetchall()
        # LIKE ser ikke gennem `enc:v1:`-ciffertekst — supplér for ejeren selv.
        krypterede = _krypterede_traef(
            conn, query=query, channel=channel, since=since, until=until,
            limit=limit, user_id=user_id,
        )

    ud = [_row_to_result(row, match_type="keyword") for row in rows]
    sete = {r["message_id"] for r in ud}
    ud.extend(
        _row_to_result(r, match_type="keyword")
        for r in krypterede if r["message_id"] not in sete
    )
    return ud[:limit]


def _embed_query(text: str) -> list[float] | None:
    """Embed text via Ollama. Returns None if unavailable."""
    try:
        import json
        import urllib.request

        payload = json.dumps({"model": "nomic-embed-text", "prompt": text}).encode()
        # SAMME embed-endpoint som resten (24/9-2026). Adressen stod hardkodet
        # her og pegede paa det GPU Jarvis' arbejdsmodel koerer paa; under
        # belastning kostede det sekunder i stedet for millisekunder.
        try:
            from core.services.semantic_memory import embed_base_url
            _base = embed_base_url()
        except Exception:
            _base = "http://localhost:11434"   # fungerende faldback, ikke tavshed
        req = urllib.request.Request(
            f"{_base}/api/embeddings",
            data=payload,
            method="POST",
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            return json.loads(resp.read())["embedding"]
    except Exception:
        return None


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    import math
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


def _semantic_search(
    query: str,
    *,
    channel: str,
    since: str | None,
    until: str | None,
    limit: int,
    user_id: str = "",
) -> list[dict[str, Any]]:
    query_embedding = _embed_query(query)
    if query_embedding is None:
        return []

    channel_clause, channel_params = _channel_title_filter(channel)
    user_clause, user_params = _user_scope_clause(user_id)
    date_clauses: list[str] = []
    date_params: list[str] = []
    if since:
        date_clauses.append("AND m.created_at >= ?")
        date_params.append(since)
    if until:
        date_clauses.append("AND m.created_at <= ?")
        date_params.append(until)

    sql = f"""
        SELECT m.message_id, m.role, m.content, m.created_at, m.session_id,
               s.title AS session_title
        FROM chat_messages m
        LEFT JOIN chat_sessions s ON s.session_id = m.session_id
        WHERE m.role IN ('user', 'assistant')
          {user_clause}
          {channel_clause}
          {' '.join(date_clauses)}
        ORDER BY m.id DESC
        LIMIT 300
    """
    params: list[Any] = user_params + channel_params + date_params

    with connect() as conn:
        rows = conn.execute(sql, params).fetchall()

    # Ciffertekst giver meningsløse embeddings — se `_dekrypter_raekker`.
    rows = _dekrypter_raekker(rows, user_id)

    if not rows:
        return []

    scored: list[tuple[float, Any]] = []
    for row in rows:
        content = str(row["content"] or "")[:800]
        row_embedding = _embed_query(content)
        if row_embedding is None:
            continue
        score = _cosine_similarity(query_embedding, row_embedding)
        scored.append((score, row))

    scored.sort(key=lambda t: t[0], reverse=True)
    return [_row_to_result(row, match_type="semantic") for _, row in scored[:limit]]


def _merge_results(
    keyword_results: list[dict],
    semantic_results: list[dict],
    limit: int,
) -> list[dict]:
    seen: set[str] = set()
    merged: list[dict] = []
    for r in semantic_results:
        mid = r["message_id"]
        if mid not in seen:
            seen.add(mid)
            merged.append({**r, "match_type": "semantic"})
    for r in keyword_results:
        mid = r["message_id"]
        if mid not in seen:
            seen.add(mid)
            merged.append({**r, "match_type": "keyword"})
        else:
            for m in merged:
                if m["message_id"] == mid:
                    m["match_type"] = "both"
    return merged[:limit]


def exec_search_sessions(args: dict[str, Any]) -> dict[str, Any]:
    query = str(args.get("query") or "").strip()
    if not query:
        return {"status": "error", "error": "query is required"}

    mode = str(args.get("mode") or "both")
    channel = str(args.get("channel") or "all")
    since = args.get("since") or None
    until = args.get("until") or None
    limit = min(int(args.get("limit") or 10), 30)

    # PRIVATLIVS-GUARD (multi-user northstar): scope til den anmodende bruger, så
    # hverken owner ELLER en autonom-run kan søge i en anden brugers sessions/DMs.
    # privacy_scoped_user_id() returnerer None under TOTP-override (§6.5: kontrol-
    # bagdøren må ikke læse en andens private session) → vi returnerer INTET.
    try:
        from core.identity.workspace_context import privacy_scoped_user_id
        _scoped = privacy_scoped_user_id()
    except Exception:
        _scoped = ""
    if _scoped is None:
        return {"status": "ok", "count": 0, "results": [],
                "text": "Søgning blokeret under owner-override (kontrol-bagdør, ikke data-bagdør)."}
    _uid = (_scoped or "").strip()

    try:
        keyword_results: list[dict] = []
        semantic_results: list[dict] = []
        fallback_note = ""

        if mode in ("keyword", "both"):
            keyword_results = _keyword_search(
                query, channel=channel, since=since, until=until, limit=limit, user_id=_uid
            )

        if mode in ("semantic", "both"):
            semantic_results = _semantic_search(
                query, channel=channel, since=since, until=until, limit=limit, user_id=_uid
            )
            if not semantic_results and mode == "semantic":
                fallback_note = " (Ollama unavailable, no semantic results)"
            elif not semantic_results and mode == "both":
                fallback_note = " (semantic unavailable, keyword only)"

        if mode == "both":
            results = _merge_results(keyword_results, semantic_results, limit)
        elif mode == "semantic":
            results = semantic_results or keyword_results
        else:
            results = keyword_results

        if not results:
            # Phase 2 Lag 11 (true forgetting): recall-empty telemetry so
            # the future correlation daemon can detect search-near-fade
            # patterns. Best-effort — never blocks the response.
            try:
                from core.services.memory_recall_telemetry import emit_recall_empty
                emit_recall_empty(tool="search_sessions", query=query)
            except Exception:
                pass
            return {
                "status": "ok",
                "count": 0,
                "text": f"No sessions found matching '{query}'{fallback_note}",
                "results": [],
            }

        lines = [f"Found {len(results)} result(s) for '{query}'{fallback_note}:\n"]
        for r in results:
            ts = r["created_at"][:16]
            ch = r["channel_detail"] or r["channel"]
            lines.append(f"[{ts}] {r['role'].upper()} via {ch} ({r['match_type']}):\n{r['content']}\n")

        return {
            "status": "ok",
            "count": len(results),
            "results": results,
            "text": "\n".join(lines),
        }

    except Exception as exc:
        return {"status": "error", "error": str(exc)}
