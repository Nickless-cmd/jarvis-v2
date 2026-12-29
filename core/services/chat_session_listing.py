"""Scoped chat-session listing and search."""
from __future__ import annotations
from core.services import chat_sessions as _facade

def list_chat_sessions(
    *, user_id: str | None = None, inkluder_arkiverede: bool = False,
    kind: str | None = None, kun_delte: bool = False,
) -> list[dict[str, object]]:
    """List chat sessions, optionally filtered to one user.

    When user_id is given, the SQL first finds sessions with at least one
    matching user message, then applies the same latest-user/workspace rule as
    the route access gate. This keeps a mixed historical session from being
    shown to a user who cannot subsequently open or write in it. Sessions
    where no user_id was ever recorded (older webchat rows) are EXCLUDED from
    a filtered query — they're either ambiguous or owner-only and should be
    approached explicitly via the unfiltered API.

    user_id=None preserves the legacy behavior (return everything) so
    Mission Control and other internal callers aren't affected.

    `kind` skiller chat fra code. None betyder ALT — samme valg som user_id:
    en ny parameter maa ikke stiltiende smalne det Mission Control og de andre
    interne kaldere allerede faar. Kun klienter der beder om én slags, faar én
    slags.

    `kun_delte` (5/12-2026) er den ENE parameter der smalner listen for en
    klient uden for Desk: kun sessioner brugeren selv har gjort synlige.
    Default False bevarer den fulde liste for Desk, CLI og alle interne kaldere
    — en ny parameter maa ikke stiltiende skjule noget for dem der ikke bad om
    det.
    """
    uid = (user_id or "").strip()
    art = (kind or "").strip().lower()
    art = art if art in ("chat", "code") else ""
    if uid:
        from core.identity.session_access import identitetsaliaser_for_bruger
        aliases = identitetsaliaser_for_bruger(uid) or (uid,)
        alias_marks = ", ".join("?" for _ in aliases)
        with _facade.connect() as conn:
            _facade._sikr_flag_kolonner(conn)
            rows = conn.execute(
                f"""
                SELECT
                    s.session_id,
                    s.title,
                    s.created_at,
                    s.updated_at,
                    COALESCE(s.pinned, 0) AS pinned,
                    COALESCE(s.archived, 0) AS archived,
                    COALESCE(s.remote_visible, 0) AS remote_visible,
                    COALESCE(s.kind, 'chat') AS kind,
                    COALESCE((
                        SELECT content
                        FROM chat_messages m
                        WHERE m.session_id = s.session_id
                        ORDER BY m.id DESC
                        LIMIT 1
                    ), '') AS last_message,
                    COALESCE((
                        SELECT COUNT(*)
                        FROM chat_messages m2
                        WHERE m2.session_id = s.session_id
                    ), 0) AS message_count,
                    -- Den autoritative ejer: STEMPLET først, udledt som
                    -- faldback — samme rækkefølge som `get_session_owner()`,
                    -- som adgangsgaten bruger (målt 2/12-2026). Her stod KUN
                    -- den udledte værdi (seneste brugerbesked), så listen og
                    -- gaten kunne være uenige om samme samtale: en blandet
                    -- samtale blev listet uden at kunne åbnes — eller åbnet
                    -- uden at blive listet. Begge retninger er målt.
                    COALESCE(
                        NULLIF(COALESCE(s.owner_user_id, ''), ''),
                        (
                            SELECT owner.user_id
                            FROM chat_messages owner
                            WHERE owner.session_id = s.session_id
                              AND owner.role = 'user'
                              AND owner.user_id IS NOT NULL
                              AND owner.user_id <> ''
                            ORDER BY owner.rowid DESC
                            LIMIT 1
                        ),
                        ''
                    ) AS owner_user_id,
                    s.workspace_kind,
                    -- Projektet. Kolonnen har ligget her hele tiden; den blev
                    -- bare aldrig sendt med, saa sidepanelet kunne ikke gruppere
                    -- efter projekt (Bjoern 16/9-2026).
                    s.workspace_root
                FROM chat_sessions s
                WHERE (
                    -- Ejer-stemplet tæller OGSÅ (23/10-2026). Uden denne gren
                    -- faldt en samtale oprettet af et AUTONOMT run ud af
                    -- ejerens liste: runnet skriver ingen brugerbesked, så
                    -- EXISTS-grenen var falsk — mens adgangsgaten
                    -- (`maa_tilgaa_session` → `get_session_owner`) læste
                    -- `chat_sessions.owner_user_id` FØRST og derfor gav lov.
                    -- Listen tilbød altså ikke det gaten ville åbne, og
                    -- Mikkels morgenrutine kunne ikke findes i hans app.
                    -- Reglen er den SAMME som gaten: stemplet først, og
                    -- `ejerstempel_tilhoerer_bruger` nedenfor afgør
                    -- arbejdsrums-aliaserne. Denne gren er kun kandidat-filter.
                    -- Tjek stemplet først, så egne samtaler kan springe
                    -- opslaget i chat_messages over.
                    COALESCE(s.owner_user_id, '') IN ({alias_marks})
                    OR EXISTS (
                        SELECT 1 FROM chat_messages mu
                        WHERE mu.session_id = s.session_id
                          AND mu.role = 'user'
                          AND mu.user_id IN ({alias_marks})
                    )
                )
                  AND (? = 1 OR COALESCE(s.archived, 0) = 0)
                  AND (? = '' OR COALESCE(s.kind, 'chat') = ?)
                  -- Remote control gælder KUN kode-sessioner (Bjørn 5/12-2026):
                  -- chat-sessioner er altid synlige i alle klienter, og kun
                  -- kode-sessioner kræver at brugeren har gjort dem synlige.
                  AND (? = 1 OR COALESCE(s.kind, 'chat') <> 'code'
                       OR COALESCE(s.remote_visible, 0) = 1)
                ORDER BY COALESCE(s.pinned, 0) DESC, s.updated_at DESC, s.id DESC
                """,
                (*aliases, *aliases, 1 if inkluder_arkiverede else 0, art, art,
                 0 if kun_delte else 1),
            ).fetchall()
        # SQL's EXISTS is an efficient candidate filter, but it is not the
        # ownership rule: a historical row can carry another user's stamp.
        # Keep this aligned with maa_tilgaa_session(), which uses the latest
        # stamped USER message and workspace aliases. Assistant/tool rows can
        # be written by another process identity and never transfer ownership.
        from core.identity.session_access import ejerstempel_tilhoerer_bruger

        # The workspace check can read users.json and resolve aliases in the
        # database. Reuse its answer only for this viewer and this list call.
        access_by_owner: dict[str, bool] = {}
        summaries = []
        for row in rows:
            owner = str(row["owner_user_id"] or "")
            if owner not in access_by_owner:
                access_by_owner[owner] = ejerstempel_tilhoerer_bruger(owner, uid)
            if access_by_owner[owner]:
                summaries.append(_facade._session_summary(dict(row)))
        return _facade._without_migrated_autonomous_sessions(summaries)
    with _facade.connect() as conn:
        _facade._sikr_flag_kolonner(conn)
        rows = conn.execute(
            """
            SELECT
                s.session_id,
                s.title,
                s.created_at,
                s.updated_at,
                COALESCE(s.pinned, 0) AS pinned,
                COALESCE(s.archived, 0) AS archived,
                COALESCE(s.remote_visible, 0) AS remote_visible,
                COALESCE(s.kind, 'chat') AS kind,
                COALESCE((
                    SELECT content
                    FROM chat_messages m
                    WHERE m.session_id = s.session_id
                    ORDER BY m.id DESC
                    LIMIT 1
                ), '') AS last_message,
                COALESCE((
                    SELECT COUNT(*)
                    FROM chat_messages m2
                    WHERE m2.session_id = s.session_id
                ), 0) AS message_count,
                s.workspace_kind,
                -- Samme kolonne som i forespoergslen ovenfor. Foerste rettelse
                -- ramte KUN den ene af de to, saa kaldet uden bruger-id svarede
                -- videre uden projekt — og listen saa tom ud paa praecis det
                -- felt der var hele pointen.
                s.workspace_root
            FROM chat_sessions s
            WHERE (? = 1 OR COALESCE(s.archived, 0) = 0)
              AND (? = '' OR COALESCE(s.kind, 'chat') = ?)
              -- Remote control gælder KUN kode-sessioner (Bjørn 5/12-2026).
              AND (? = 1 OR COALESCE(s.kind, 'chat') <> 'code'
                   OR COALESCE(s.remote_visible, 0) = 1)
            ORDER BY COALESCE(s.pinned, 0) DESC, s.updated_at DESC, s.id DESC
            """,
            (1 if inkluder_arkiverede else 0, art, art, 0 if kun_delte else 1),
        ).fetchall()
    summaries = [_facade._session_summary(dict(row)) for row in rows]
    return _facade._without_migrated_autonomous_sessions(summaries)


def _without_migrated_autonomous_sessions(
    sessions: list[dict[str, object]],
) -> list[dict[str, object]]:
    """Hide applied legacy cutover rows; never infer migration from a prefix."""
    from core.runtime.db_routines import hidden_migrated_source_ids

    ids = tuple(str(row.get("id") or row.get("session_id") or "") for row in sessions)
    hidden = hidden_migrated_source_ids(
        source_kind="autonomous_session", source_ids=ids,
    )
    return [
        row for row in sessions
        if str(row.get("id") or row.get("session_id") or "") not in hidden
    ]


def _make_snippet(content: str, query: str, width: int = 140) -> str:
    """Byg et kort uddrag centreret om første match (case-insensitive)."""
    content = (content or "").replace("\n", " ").strip()
    q = (query or "").strip().lower()
    if not q:
        return content[:width].strip()
    i = content.lower().find(q)
    if i < 0:
        return content[:width].strip()
    start = max(0, i - width // 3)
    end = min(len(content), i + len(query) + width // 2)
    snip = content[start:end].strip()
    return ("…" if start > 0 else "") + snip + ("…" if end < len(content) else "")


def search_chat_sessions(
    query: str, *, user_id: str | None = None, limit: int = 30,
) -> list[dict[str, object]]:
    """Søg sessioner på titel ELLER besked-indhold (user/assistant).

    Returnerer [{session_id, title, snippet, updated_at}], nyeste først.
    Scoping pr. bruger som list_chat_sessions: user_id sat → kun sessioner
    med mindst én besked stemplet med det user_id. user_id=None → alt.
    """
    q = (query or "").strip()
    if not q:
        return []
    like = f"%{q}%"
    lim = max(1, min(int(limit or 30), 50))
    uid = (user_id or "").strip()
    if uid:
        from core.services import chat_crypto
        if chat_crypto.medlem_for_raekke(user_id=uid):
            from core.services.chat_session_private_metadata import search_member_sessions
            return _facade._without_migrated_autonomous_sessions(
                search_member_sessions(q, uid, lim)
            )

    # BUNDET SØGNING (Bjørn 9. jul, "search_sessions hænger"): den gamle query brugte en KORRELERET
    # EXISTS-subquery PR. session (`content LIKE '%q%'` er ikke-indekserbar → fuld scan af
    # chat_messages × N sessioner = O(sessioner×beskeder) → minutter på en stor tabel → run/stream
    # hang, samme klasse som find_files. Nu: ÉT scan af chat_messages (nyeste-først, tidlig LIMIT så
    # SQLite kan stoppe) + separat titel-match. Plus en progress-handler-vagt der ABORTERER en løbsk
    # scan efter et fast budget, så søgningen ALDRIG kan hænge (fail-safe → delvise/tomme resultater).
    def _install_abort_budget(conn: _facade.sqlite3.Connection, max_ops: int = 8_000_000) -> None:
        state = {"n": 0}
        def _cb() -> int:
            state["n"] += 1
            return 1 if state["n"] > max_ops else 0   # !=0 → aborter query (OperationalError)
        try:
            conn.set_progress_handler(_cb, 20000)
        except Exception:
            pass

    by_session: dict[str, dict[str, object]] = {}
    with _facade.connect() as conn:
        _install_abort_budget(conn)
        # (1) besked-indholds-match — ÉT scan, nyeste-først, tidlig LIMIT.
        content_sql = (
            "SELECT m.session_id, s.title, s.updated_at, m.content AS snippet "
            "FROM chat_messages m JOIN chat_sessions s ON s.session_id = m.session_id "
            "WHERE m.content LIKE ? AND m.role IN ('user','assistant')"
        )
        params: list[object] = [like]
        if uid:
            content_sql += " AND m.user_id = ?"
            params.append(uid)
        content_sql += " ORDER BY m.id DESC LIMIT ?"
        params.append(lim * 4)   # lidt hovedrum til dedup pr. session
        # (2) titel-match — lille tabel; ved uid kræv mindst én besked fra brugeren.
        title_sql = "SELECT s.session_id, s.title, s.updated_at, NULL AS snippet FROM chat_sessions s WHERE s.title LIKE ?"
        title_params: list[object] = [like]
        if uid:
            title_sql += " AND EXISTS (SELECT 1 FROM chat_messages mu WHERE mu.session_id = s.session_id AND mu.user_id = ?)"
            title_params.append(uid)
        # Soegning sorteres efter TID, ikke efter fastgoerelse. Naar man
        # soeger, er det traeffet der taeller — en fastgjort samtale der
        # matcher daarligere skal ikke skubbe den rigtige ned. (Og
        # soegningen migrerer ikke kolonnerne, saa en ORDER BY paa dem
        # fejlede TAVST og gav nul traef.)
        title_sql += " ORDER BY s.updated_at DESC, s.id DESC LIMIT ?"
        title_params.append(lim)
        try:
            rows = list(conn.execute(content_sql, tuple(params)).fetchall())
            rows += list(conn.execute(title_sql, tuple(title_params)).fetchall())
        except _facade.sqlite3.OperationalError:
            rows = []   # abort-budget ramt → fail-safe (hellere tomt end hængende)

    for row in rows:
        d = dict(row)
        sid = str(d.get("session_id") or "")
        if not sid or sid in by_session:
            continue   # nyeste vundet (content-match kommer før titel; begge er nyeste-først)
        snippet_src = str(d.get("snippet") or d.get("title") or "")
        by_session[sid] = {
            "session_id": sid,
            "title": d.get("title") or "Samtale",
            "snippet": _facade._make_snippet(snippet_src, q),
            "updated_at": d.get("updated_at"),
        }
    out = sorted(by_session.values(), key=lambda r: str(r.get("updated_at") or ""), reverse=True)
    return _facade._without_migrated_autonomous_sessions(out[:lim])

