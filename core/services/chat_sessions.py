from __future__ import annotations

import json
import logging
import sqlite3
from datetime import UTC, datetime
from uuid import uuid4

from core.services.content_blocks import reconstruct_blocks_from_legacy
from core.services.tool_result_store import (
    build_tool_result_reference,
    get_tool_result,
    parse_tool_result_reference,
    save_tool_result,
)
from core.runtime.db import connect
from core.services.chat_crypto import dekrypter_sessionsraekker
from core.services.chat_session_private_metadata import decrypt_session_text, encrypt_session_text
from core.runtime.db_core import skriv_med_genforsoeg
from core.identity.samtale_scope import aktuel_samtale_workspace

logger = logging.getLogger(__name__)


def _load_tool_result_for_reconstruct(result_id: str) -> dict | None:
    """Serve-on-read loader: slå et gammelt tool-resultat op fra tool_result_store.
    Mapper store-formatet (nøgle ``result``) til rekonstruktionens ``content``.
    Best-effort — aldrig kast."""
    if not result_id:
        return None
    try:
        data = get_tool_result(result_id)
    except Exception:
        return None
    if not isinstance(data, dict):
        return None
    return {
        "tool_name": str(data.get("tool_name") or ""),
        "content": str(data.get("result") or ""),
    }


def _content_json_for_row(
    role: str, content: str, raw_json: object, *, hent_resultat: bool = True
) -> list[dict]:
    """Adapter: gemt content_json parses; ellers rekonstruér fra tekst (best-effort,
    serve-on-read for gamle beskeder uden content_json).

    `hent_resultat=False` springer opslaget i tool_result_store over, så blokken
    bærer sin REFERENCE i stedet for hele værktøjs-outputtet. Se
    `get_chat_session`, hvor sessionens værktøjs-rækker bruger det.
    """
    if raw_json:
        try:
            parsed = json.loads(str(raw_json))
            if isinstance(parsed, list):
                return parsed
        except Exception:
            pass
    return reconstruct_blocks_from_legacy(
        role,
        content,
        load_result=(_load_tool_result_for_reconstruct if hent_resultat else lambda _id: None),
    )


def create_chat_session(
    *, title: str = "New chat",
    workspace_kind: str | None = None, workspace_root: str | None = None,
    kind: str = "chat",
) -> dict[str, object]:
    # `team_id` fjernet 19. aug 2026 med Teams-featuren. Kolonnen bliver liggende i
    # eksisterende databaser (data røres ikke), men intet skriver den mere.
    from core.runtime.db import _ensure_chat_session_workspace_columns
    session_id = f"chat-{uuid4().hex}"
    created_at = datetime.now(UTC).isoformat()
    normalized_title = _normalize_title(title) or "New chat"
    title_origin = "auto" if _er_pladsholder(normalized_title) else "explicit"
    # Hvem bad om denne samtale? Spørgsmålet stilles HER, hvor svaret findes —
    # ikke bagefter ud fra hvem der tilfældigvis skrev sidst (19/10-2026).
    # Tom streng er et ærligt «ved det ikke»: en oprettelse uden for en
    # request-kontekst (fx en test eller et internt kald) må ikke gætte.
    from core.identity.workspace_context import current_user_id, current_workspace_name
    opretter = str(current_user_id() or "").strip()
    if normalized_title != "New chat":
        normalized_title = encrypt_session_text(
            normalized_title, session_id,
            user_id=opretter, workspace_name=current_workspace_name() or "",
        )
    # Kun to slags. En ukendt vaerdi bliver til 'chat' frem for at blive skrevet
    # ned: en raekke med kind='kode' (dansk stavning, et tastefejl, hvad som
    # helst) ville vaere usynlig i BEGGE lister, og en samtale man ikke kan
    # finde igen er vaerre end en der staar det forkerte sted.
    art = "code" if str(kind or "").strip().lower() == "code" else "chat"
    with connect() as conn:
        _ensure_chat_session_workspace_columns(conn)
        _sikr_flag_kolonner(conn)
        conn.execute(
            """
            INSERT INTO chat_sessions (session_id, title, created_at, updated_at,
                                       workspace_kind, workspace_root, kind,
                                       owner_user_id, title_origin)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (session_id, normalized_title, created_at, created_at,
             (workspace_kind or None), (workspace_root or None), art, opretter,
             title_origin),
        )
    # Ledger-kanariefugl (fase 11): er den armet, baerer DENNE session
    # observationsvinduet. Fail-safe — en kanariefugl maa aldrig kunne vaelte
    # oprettelsen af en samtale.
    try:
        from core.services.ledger_canary import maybe_enroll_new_session
        maybe_enroll_new_session(session_id)
    except Exception:
        pass
    return get_chat_session(session_id) or {
        "session_id": session_id,
        "title": normalized_title,
        "created_at": created_at,
        "updated_at": created_at,
        "last_message": "",
        "message_count": 0,
        "messages": [],
    }


def get_or_create_named_session(session_id: str, title: str) -> str:
    """Idempotent: sikr at en session med EKSPLICIT id findes (opret hvis ny).

    Bruges til deterministiske, roterende autonome sessioner (`auto-{origin}-{dato}`)
    så autonome runs ikke længere funneler ind i én udødelig "Autonomous"-silo. INSERT
    OR IGNORE → race-fri på tværs af api+runtime-processer. Returnerer session_id.
    Self-safe: ved fejl returneres id'et alligevel (kalder bruger det som session).
    """
    from core.runtime.db import _ensure_chat_session_workspace_columns
    now = datetime.now(UTC).isoformat()
    normalized_title = _normalize_title(title) or "Autonomous"
    try:
        with connect() as conn:
            _ensure_chat_session_workspace_columns(conn)
            conn.execute(
                """
                INSERT OR IGNORE INTO chat_sessions
                    (session_id, title, created_at, updated_at)
                VALUES (?, ?, ?, ?)
                """,
                (session_id, normalized_title, now, now),
            )
    except Exception:
        pass
    return session_id


def most_recent_session_id_for_user(user_id: str) -> str:
    """Session_id of the most recently updated session BELONGING to `user_id`.

    Målt 26/10-2026: `most_recent_session_id()` har ingen `WHERE user_id` — den
    tager den nyeste session i HELE systemet. En rutine der leverede til «den
    sidst aktive session» skrev derfor til en anden brugers session. Det var
    grunden til at rutine-leverancen blev gjort session-neutral med vilje; den
    beslutning var rigtig, men løsningen var at scopet manglede, ikke at
    sessionen skulle afvises.

    Koblingen er `chat_messages.user_id` + `workspace_name` — IKKE
    `chat_sessions.owner_user_id`, hvis id-format ikke matcher `users.user_id`
    (numeriske id'er dér er Discord-id'er). Samme kobling som
    `list_chat_sessions` bruger.

    Returnerer '' naar brugeren ikke har nogen session — kalderen skal selv
    afgøre om der saa skal falde tilbage til inbox.
    """
    uid = str(user_id or "").strip()
    if not uid:
        return ""
    with connect() as conn:
        row = conn.execute(
            """
            SELECT s.session_id
              FROM chat_sessions s
             WHERE EXISTS (
                   SELECT 1 FROM chat_messages m
                    WHERE m.session_id = s.session_id
                      AND m.user_id = ?
             )
             ORDER BY s.updated_at DESC, s.id DESC
             LIMIT 1
            """,
            (uid,),
        ).fetchone()
    return str(row[0]) if row and row[0] else ""


def most_recent_session_id() -> str:
    """Lightweight: session_id of the most recently updated session.

    Returns the raw session_id of the most recent session (ORDER BY updated_at
    DESC, id DESC over all sessions) via ONE query — without the per-row
    correlated subqueries + _session_summary/_preview_text formatting of every
    session that list_chat_sessions() does. Note: _session_summary renames the
    column to "id", so callers reading sessions[0]["session_id"] were silently
    getting None; this returns the real id. Used on the hot assembly path.
    """
    with connect() as conn:
        row = conn.execute(
            "SELECT session_id FROM chat_sessions ORDER BY updated_at DESC, id DESC LIMIT 1"
        ).fetchone()
    return str(row[0]) if row and row[0] else ""


def _sikr_flag_kolonner(conn) -> None:
    """Doven migration: `pinned` og `archived` paa chat_sessions.

    Samme moenster som `git_sha` i chat_messages — kolonnerne staar ikke i
    CREATE TABLE, saa en frisk database har dem ikke, og foerste opslag ville
    falde over dem. LISTNINGEN skal ogsaa kalde den, ikke kun saetteren: foerste
    udgave migrerede kun fra `set_session_flags`, og saa fejlede
    `SELECT s.pinned` med «no such column» for ALLE lister paa en base hvor
    ingen endnu havde fastgjort noget.

    INGEN CACHE. Foerste udgave havde et modul-flag der huskede «allerede
    proevet», og det var forkert: forbindelsen kan pege paa en ANDEN database
    end sidst — i testene giver `isolated_runtime` en ny base pr. test, og
    flaget sagde saa at kolonner var sikret i en base der aldrig havde set dem.
    Et procesvist flag kan ikke huske noget om en base der er skiftet ud.

    Prisen er to ALTER-forsoeg der fejler hurtigt pr. opslag. Det er billigt
    ved siden af de subselects forespoergslen allerede laver — og langt
    billigere end en cache der lyver.
    """
    for kolonne in ("pinned", "archived", "remote_visible"):
        try:
            conn.execute(f"ALTER TABLE chat_sessions ADD COLUMN {kolonne} INTEGER NOT NULL DEFAULT 0")
        except Exception:
            pass  # findes allerede
    try:
        conn.execute("ALTER TABLE chat_sessions ADD COLUMN kind TEXT NOT NULL DEFAULT 'chat'")
    except Exception:
        pass  # findes allerede
    else:
        # ENGANGS-tilbagefyld, og kun her: `else` koerer udelukkende naar ALTER
        # lykkedes, altsaa praecis én gang pr. database. Laa den udenfor, ville
        # hver listning skrive oven i en `kind` nogen siden havde aendret.
        #
        # Titlen er den ENESTE oplysning der findes om de gamle raekker: desk's
        # CodeView har siden begyndelsen kaldt sessions.create('Kode-session'),
        # og der var ingen anden markoer. Det er et gaet - men det er et
        # engangsgaet paa historikken, ikke en regel systemet koerer paa.
        try:
            conn.execute(
                "UPDATE chat_sessions SET kind = 'code' WHERE title = 'Kode-session'"
            )
        except Exception:
            pass
    # EJERSKABS-BEVISET (19/10-2026). Bjørn: «stemple ejerskab på sessionen ved
    # oprettelsen». Indtil nu blev ejeren UDLEDT af den seneste brugerbesked, så
    # beviset afhang af hvem der tilfældigvis skrev sidst — og et autonomt run
    # skriver Bjørns id på sin egen prompt. Kolonnen her er stemplet på det
    # tidspunkt samtalen blev oprettet, hvor vi VED hvem der bad om den.
    #
    # Tom streng = ukendt (rækker fra før kolonnen fandtes). De falder tilbage
    # til den gamle afledning, så ingen historik ændrer ejer ved migreringen.
    try:
        conn.execute("ALTER TABLE chat_sessions ADD COLUMN owner_user_id TEXT NOT NULL DEFAULT ''")
    except Exception:
        pass  # findes allerede


def set_session_flags(
    session_id: str, *, pinned: bool | None = None, archived: bool | None = None,
) -> dict[str, object]:
    """Saet fastgjort/arkiveret paa én samtale. Kun de felter der gives.

    `None` betyder «roer ikke» — ikke «sæt falsk». Uden den skelnen ville et
    kald der kun vil arkivere ogsaa komme til at frigoere en fastgjort samtale.

    Fastgjort OG arkiveret paa samme tid giver ingen mening: en samtale man har
    lagt vaek skal ikke staa oeverst. Arkivering frigoer derfor fastgoerelsen.
    """
    sid = str(session_id or "").strip()
    if not sid:
        return {"status": "error", "error": "session_id mangler"}
    if pinned is None and archived is None:
        return {"status": "error", "error": "intet at aendre"}
    with connect() as conn:
        _sikr_flag_kolonner(conn)
        saet: list[str] = []
        vaerdier: list[object] = []
        if archived is not None:
            saet.append("archived = ?")
            vaerdier.append(1 if archived else 0)
            if archived:
                saet.append("pinned = 0")
        if pinned is not None:
            saet.append("pinned = ?")
            vaerdier.append(1 if pinned else 0)
            if pinned:
                saet.append("archived = 0")
        vaerdier.append(sid)
        cur = conn.execute(
            f"UPDATE chat_sessions SET {', '.join(saet)} WHERE session_id = ?", vaerdier,
        )
        if cur.rowcount != 1:
            return {"status": "error", "error": f"ukendt samtale: {sid}"}
        raekke = conn.execute(
            "SELECT pinned, archived FROM chat_sessions WHERE session_id = ?", (sid,),
        ).fetchone()
    return {
        "status": "ok", "id": sid,
        "pinned": bool(raekke[0]), "archived": bool(raekke[1]),
    }


def set_session_remote_visible(session_id: str, visible: bool) -> dict[str, object]:
    """Er sessionen synlig i andre klienter end Desk? Standard: nej.

    Bjørn 5/12-2026: «synlig/ikk synlig i andre klient, standard off — brugeren
    vælger selv, uden udløb». Desk er den centrale flade og ser ALTID alt; dette
    flag styrer kun hvad PWA og mobil maa baere. Formaalet er dataminimering:
    telefonen skal ikke loade samtaler den ikke skal have.

    Tilstanden ligger i databasen, ikke i klientens lager — ellers arvede en ny
    enhed en gammel indstilling, og «standard slukket» gjaldt kun foerste gang.
    """
    sid = str(session_id or "").strip()
    if not sid:
        return {"status": "error", "error": "session_id mangler"}
    with connect() as conn:
        _sikr_flag_kolonner(conn)
        cur = conn.execute(
            "UPDATE chat_sessions SET remote_visible = ? WHERE session_id = ?",
            (1 if visible else 0, sid),
        )
        if cur.rowcount != 1:
            return {"status": "error", "error": f"ukendt samtale: {sid}"}
    return {"status": "ok", "id": sid, "visible": bool(visible)}


def session_remote_visible(session_id: str) -> bool:
    """Er DENNE session delt med klienter uden for Desk? Ukendt → nej."""
    sid = str(session_id or "").strip()
    if not sid:
        return False
    with connect() as conn:
        _sikr_flag_kolonner(conn)
        row = conn.execute(
            "SELECT COALESCE(remote_visible, 0) FROM chat_sessions WHERE session_id = ?",
            (sid,),
        ).fetchone()
    return bool(row[0]) if row else False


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
        with connect() as conn:
            _sikr_flag_kolonner(conn)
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
                    EXISTS (
                        SELECT 1 FROM chat_messages mu
                        WHERE mu.session_id = s.session_id
                          AND mu.role = 'user'
                          AND mu.user_id IN ({alias_marks})
                    )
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
                    OR COALESCE(s.owner_user_id, '') IN ({alias_marks})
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
        # Owneren hentes i samme query, så en stor liste ikke giver ét
        # databaseopslag pr. samtale.
        from core.identity.session_access import ejerstempel_tilhoerer_bruger
        owned_rows = [
            dict(row) for row in rows
            if ejerstempel_tilhoerer_bruger(str(row["owner_user_id"] or ""), uid)
        ]
        summaries = [_session_summary(row) for row in owned_rows]
        return _without_migrated_autonomous_sessions(summaries)
    with connect() as conn:
        _sikr_flag_kolonner(conn)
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
    summaries = [_session_summary(dict(row)) for row in rows]
    return _without_migrated_autonomous_sessions(summaries)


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
            return _without_migrated_autonomous_sessions(
                search_member_sessions(q, uid, lim)
            )

    # BUNDET SØGNING (Bjørn 9. jul, "search_sessions hænger"): den gamle query brugte en KORRELERET
    # EXISTS-subquery PR. session (`content LIKE '%q%'` er ikke-indekserbar → fuld scan af
    # chat_messages × N sessioner = O(sessioner×beskeder) → minutter på en stor tabel → run/stream
    # hang, samme klasse som find_files. Nu: ÉT scan af chat_messages (nyeste-først, tidlig LIMIT så
    # SQLite kan stoppe) + separat titel-match. Plus en progress-handler-vagt der ABORTERER en løbsk
    # scan efter et fast budget, så søgningen ALDRIG kan hænge (fail-safe → delvise/tomme resultater).
    def _install_abort_budget(conn: sqlite3.Connection, max_ops: int = 8_000_000) -> None:
        state = {"n": 0}
        def _cb() -> int:
            state["n"] += 1
            return 1 if state["n"] > max_ops else 0   # !=0 → aborter query (OperationalError)
        try:
            conn.set_progress_handler(_cb, 20000)
        except Exception:
            pass

    by_session: dict[str, dict[str, object]] = {}
    with connect() as conn:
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
        except sqlite3.OperationalError:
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
            "snippet": _make_snippet(snippet_src, q),
            "updated_at": d.get("updated_at"),
        }
    out = sorted(by_session.values(), key=lambda r: str(r.get("updated_at") or ""), reverse=True)
    return _without_migrated_autonomous_sessions(out[:lim])


def session_version(session_id: str) -> str | None:
    """Billig nøgle der ændrer sig præcis når sessionens indhold gør.

    Målt på Bjørns session (381 beskeder): 0,6ms mod 23ms for at bygge hele
    svaret. Bruges til ETag/304 og til versions-cachen, så desk's poll hvert
    6. sekund hverken koster serialisering eller 1,75 MB over netværket når
    intet er ændret.

    ``SUM(LENGTH(content))`` er med med vilje: uden den ville en besked der
    redigeres in-place — samme antal, samme højeste id — se uændret ud, og
    rettelsen ville aldrig nå klienten. ``updated_at`` fra sessionen fanger
    titel-omdøbning og workspace-skift.

    Returnerer None hvis sessionen ikke findes, så kalderen kan svare 404 uden
    at bygge noget.
    """
    normalized = (session_id or "").strip()
    if not normalized:
        return None
    with connect() as conn:
        row = conn.execute(
            "SELECT updated_at FROM chat_sessions WHERE session_id = ?",
            (normalized,),
        ).fetchone()
        if row is None:
            return None
        agg = conn.execute(
            """
            SELECT COUNT(*), COALESCE(MAX(id), 0),
                   COALESCE(SUM(LENGTH(content)), 0),
                   COALESCE(SUM(LENGTH(COALESCE(content_json, ''))), 0)
            FROM chat_messages WHERE session_id = ?
            """,
            (normalized,),
        ).fetchone()
    return f"{row[0]}-{agg[0]}-{agg[1]}-{agg[2]}-{agg[3]}"


def session_kind(session_id: str) -> str | None:
    """Samtalens ART ('chat'/'code') — ét felt, ingen historik.

    Samme grund som ``session_version`` ovenfor: at bygge hele samtalen for at
    læse ét metadata-felt er den last der gjorde Bjørns session til 21,5 MB.
    Ruten har brug for arten for at afgøre tool-scope (24/9-2026) og må ikke
    betale for 381 beskeder for at få svaret.

    Returnerer None hvis sessionen ikke findes — kalderen skal kunne skelne
    «chat» fra «findes ikke».
    """
    normalized = (session_id or "").strip()
    if not normalized:
        return None
    with connect() as conn:
        _sikr_flag_kolonner(conn)
        row = conn.execute(
            "SELECT COALESCE(kind, 'chat') FROM chat_sessions WHERE session_id = ?",
            (normalized,),
        ).fetchone()
    return str(row[0]) if row else None


# ── Klient-grænse for compact_marker (12/9-2026) ───────────────────────────
# Markørens content er HELE den serialiserede transcript, når summariser-
# modellen fejler og falder tilbage til «Mechanical fallback» (målt: 111.507
# tegn i Bjørns session). Den er intern bogholderi — prompt-stien ekskluderer
# den seks steder (`role != 'compact_marker'`) — men `get_chat_session` sendte
# den RÅT til klienten. Mobilens MessageList har ingen gren for rollen, så den
# faldt i default og blev tegnet som en almindelig boble: `[Bjørn] Ja og
# commit` … `[tool:tool]` … `«Use read_tool_result with result_id=…»`.
#
# Under grænsen er content en rigtig, kort summary — den vises uændret. Det er
# kun den maskinelle fallback, der er rå, og den skal ikke forbi en klient.
_COMPACT_MARKER_CLIENT_LIMIT = 400


def _client_message_content(role: str, content: str) -> str:
    """Hvad klienten må se. Intern bogholderi bliver til én kort, ærlig linje."""
    if role != "compact_marker" or len(content) <= _COMPACT_MARKER_CLIENT_LIMIT:
        return content
    return f"Samtalen blev komprimeret — {len(content):,} tegn arkiveret".replace(",", ".")


def get_message_reasoning(message_id: str) -> str | None:
    """Den FULDE tankestrøm bag ét svar — dovent, kun når nogen beder om den.

    Blokken klienten får (`_with_thinking_block`) bærer bevidst kun HALEN
    (`text[-4000:]`): en ræsonnering kan være titusindvis af tegn, og
    `get_chat_session` sender HELE sessionen ved hvert poll. Da 14
    kompakterings-markører blev sendt rå med, voksede svaret til 17,94 MB —
    den fejl må fuld tænkning ikke gentage.

    Derfor dette smalle opslag: ÉN besked, når en avanceret bruger folder
    linjen ud og beder om at se resten. Bjørns valg (12/9-2026): standarden
    er ChatGPT-agtig — kun halen — og hele strømmen er et tilvalg.

    ``None`` = beskeden findes ikke (kalderen svarer 404). Tom streng =
    beskeden har ingen gemt ræsonnering (en model der ikke tænkte) — det er
    et gyldigt svar, ikke en fejl.
    """
    normalized = (message_id or "").strip()
    if not normalized:
        return None
    with connect() as conn:
        row = conn.execute(
            "SELECT reasoning_content FROM chat_messages WHERE message_id = ?",
            (normalized,),
        ).fetchone()
    if row is None:
        return None
    return str(row["reasoning_content"] or "")



# Hvor meget af et værktøjs-resultat der følger med samtalen. Resten hentes
# når nogen folder linjen ud — samme greb som tænke-blokkens hale.
TOOL_RESULT_GRAENSE = 2000


def _er_json(tekst: str) -> bool:
    try:
        json.loads(tekst)
    except Exception:
        return False
    return True


def _afkort_tool_resultater(blokke: list[dict]) -> list[dict]:
    """Lange værktøjs-resultater bærer kun deres begyndelse ud til klienten.

    Målt 20/9-2026 på Bjørns samtale: 2.309 resultater på 5,7 MB, hvoraf
    2,5 MB ligger efter de første 2.000 tegn. Det er hele filer og lange
    bash-output, som ingen læser uden at folde linjen ud.

    To ting røres IKKE:
      - **JSON-resultater** (0,33 MB i alt). Klienten parser dem for at tegne
        «+N −M» og sammendraget; et afkortet JSON-dokument ville ikke kunne
        parses, og tallene ville forsvinde fra linjen.
      - Alt under grænsen — langt de fleste linjer står derfor helt som før.

    Den afkortede blok bærer `truncated` og `total_chars`, så klienten kan
    sige det ærligt og hente resten via
    `GET /chat/messages/{id}/tool-result/{tool_use_id}`.
    """
    ud: list[dict] = []
    for b in blokke:
        if (
            isinstance(b, dict)
            and b.get("type") == "tool_result"
            and isinstance(b.get("content"), str)
            and len(b["content"]) > TOOL_RESULT_GRAENSE
            and not _er_json(b["content"])
        ):
            ud.append({
                **b,
                "content": b["content"][:TOOL_RESULT_GRAENSE],
                "truncated": True,
                "total_chars": len(b["content"]),
            })
        else:
            ud.append(b)
    return ud


def get_message_tool_result(message_id: str, tool_use_id: str) -> str | None:
    """Ét fuldt værktøjs-resultat — dovent, kun når nogen folder linjen ud.

    ``None`` = beskeden eller kaldet findes ikke (kalderen svarer 404).
    """
    mid = (message_id or "").strip()
    tid = (tool_use_id or "").strip()
    if not mid or not tid:
        return None
    with connect() as conn:
        row = conn.execute(
            "SELECT content_json FROM chat_messages WHERE message_id = ?", (mid,)
        ).fetchone()
    if row is None or not row["content_json"]:
        return None
    try:
        blokke = json.loads(str(row["content_json"]))
    except Exception:
        return None
    for b in blokke if isinstance(blokke, list) else []:
        if isinstance(b, dict) and b.get("type") == "tool_result" and b.get("tool_use_id") == tid:
            return str(b.get("content") or "")
    return None


def get_chat_session(session_id: str) -> dict[str, object] | None:
    """HELE samtalens historik i ét synkront kald. UDFASET for nye kaldere.

    Det var den her der gjorde Bjørns samtale til en nyttelast på 21,5 MB, og
    formen inviterer til det: man beder om «samtalen» og får alt hvad der
    nogensinde er sagt. Målt 20/9-2026: 45 kaldesteder, og 14 af dem læser
    hele historikken for at bruge ÉT metadata-felt.

    Eksisterende kaldere må blive. Nye er forbudt, og `verify_history_reads`
    håndhæver det. Brug i stedet:

    * ``get_session_owner(sid)`` — ejeren
    * ``session_version(sid)`` — versionen uden beskederne
    * ``recent_chat_session_messages(sid, limit=N)`` — et BUNDET vindue
    * ``chat_session_messages_since_last_compact(...)`` — kun det nye

    Nye domæner designer deres felter og deres projektion SAMMEN, så
    tilstanden kan genskabes uden at læse historikken igennem. Skal noget
    ægte bruge hele historikken — en fork, en eksport — er det stadig
    lovligt, men så skal det stå i grundlinjen som et bevidst valg.
    """
    normalized = (session_id or "").strip()
    if not normalized:
        return None
    with connect() as conn:
        # Samme grund som i listningen: kolonnen staar ikke i CREATE TABLE, saa
        # en frisk database ville falde over `s.kind` her.
        _sikr_flag_kolonner(conn)
        session = conn.execute(
            """
            SELECT session_id, title, created_at, updated_at,
                   workspace_kind, workspace_root,
                   COALESCE(kind, 'chat') AS kind
            FROM chat_sessions
            WHERE session_id = ?
            """,
            (normalized,),
        ).fetchone()
        if session is None:
            return None
        messages = conn.execute(
            """
            SELECT message_id, role, content, content_json, created_at, user_id
            FROM chat_messages
            WHERE session_id = ?
            ORDER BY id ASC
            """,
            (normalized,),
        ).fetchall()
    messages = dekrypter_sessionsraekker([dict(row) for row in messages], normalized)
    message_items = []
    for row in messages:
        role = str(row["role"])
        raw_content = str(row["content"])
        content = _client_message_content(role, raw_content)
        # Blokke bygget af den RÅ tekst må ikke følge med ud, når teksten blev
        # trimmet — så ville transcripten lække ad bagdøren i stedet.
        # Værktøjs-rækker bærer kun en KVITTERING i deres tekst
        # («[tool_result:<id>]»), og det fulde output ligger i
        # tool_result_store. Slog vi det op her, ville 1,3 MB kvitteringer
        # blive til 8,4 MB output — ved HVER hentning af samtalen (målt
        # 20/9-2026 på Bjørns session). Og det bliver læst af INGEN: desk
        # filtrerer rollen fra (`role === 'user' || 'assistant'`), mobilen
        # tegner kun rækkens korte tekst, og eksporten springer den over.
        # Værktøjslinjerne på skærmen kommer fra assistent-beskedens egne
        # blokke. Referencen følger med, så en klient der VIL have outputtet
        # kan hente det.
        if role == "compact_marker" and content != raw_content:
            blocks = []
        elif role == "tool" and not row["content_json"]:
            # Rækkens tekst sendes allerede i `content`, og blokken ville være
            # en ORDRET kopi af den — 1,3 MB dobbelt pr. hentning. Mobilen
            # tegner `content`, desk filtrerer rollen fra, eksporten springer
            # den over. Har en række FAKTISK gemte blokke, sendes de som de er.
            blocks = []
        else:
            blocks = _afkort_tool_resultater(
                _content_json_for_row(
                    role, content, row["content_json"], hent_resultat=(role != "tool")
                )
            )
        item = {
            "id": str(row["message_id"]),
            "role": role,
            "content": content,
            "content_json": blocks,
            "ts": _time_label(str(row["created_at"])),
            "created_at": str(row["created_at"]),
            # HVEM DER SKREV RÆKKEN (15/11-2026). Tom betyder «skrevet af
            # systemet, ikke af et menneske». Det er sådan rutinens
            # opgave-linje — opgave/svar-parets første halvdel, skrevet af
            # `routine_session.append_run` — kan skelnes fra en besked Bjørn
            # selv skrev i samme session. Målt samme dag: 169 system-rækker
            # med tomt felt mod 3 med hans id. Uden feltet måtte fladen gætte
            # ud fra indholdet, og så ville hans EGEN besked forsvinde.
            "user_id": str(row["user_id"] or ""),
        }
        # RUN-ID MED UD (6/10-2026). Klienten holder en bro-kopi af det
        # streamede svar efter `message_stop` og skal kunne se hvilken af
        # serverens rækker der ER den — ellers afdublerer den på prosa vi selv
        # har omskrevet, og brugeren ser samme svar to gange. Se
        # `besked_run_kobling` for målingen og for hvorfor koblingen bor i
        # hukommelsen i stedet for i en kolonne.
        #
        # Feltet UDELADES når vi ikke ved det (tomt kort efter en genstart), så
        # klienten kan skelne «uvist» fra «et andet run» og falde tilbage på sit
        # tekst-match. Et tomt felt der betød «fremmed» ville droppe en bro der
        # skulle bevares — og så forsvinder svaret i stedet for at stå dobbelt.
        if role == "assistant":
            try:
                from core.services.besked_run_kobling import run_for
                _rid = run_for(str(row["message_id"]))
            except Exception:
                _rid = ""
            if _rid:
                item["run_id"] = _rid
        message_items.append(item)
    summary = _session_summary(
        {
            **dict(session),
            "last_message": message_items[-1]["content"] if message_items else "",
            "message_count": len(message_items),
        }
    )
    return {
        **summary,
        "workspace_kind": dict(session).get("workspace_kind"),
        "workspace_root": dict(session).get("workspace_root"),
        "messages": message_items,
    }


def set_session_workspace(session_id: str, *, kind: str | None, root: str | None) -> None:
    """Bind (eller skift) en sessions Code-mode workspace."""
    from core.runtime.db import _ensure_chat_session_workspace_columns
    sid = (session_id or "").strip()
    if not sid:
        return
    with connect() as conn:
        _ensure_chat_session_workspace_columns(conn)
        conn.execute(
            "UPDATE chat_sessions SET workspace_kind = ?, workspace_root = ? WHERE session_id = ?",
            (kind or None, root or None, sid),
        )
        conn.commit()


def _besked_brugte_forslaget(besked: str, forslag: str) -> bool:
    """Står forslagets tekst i den besked han sendte?

    Sammenligningen er normaliseret (whitespace og store/små bogstaver), men
    ellers bogstavelig: et forslag han rettede i, tæller ikke som brugt. Det er
    den forsigtige side — bliver et brugt forslag hængende én gang for meget,
    er det en linje i feltet; bliver et ubrugt forslag ryddet, er det et tab.
    """
    a = " ".join((besked or "").split()).lower()
    b = " ".join((forslag or "").split()).lower()
    return bool(a and b and b in a)


def _ryd_komponist_forslag(session_id: str, content: str = "") -> None:
    """Ryd komponistens forslag naar det er BRUGT, AFVIST eller AFLØST.

    ## Omlagt 17/11-2026: rydningen spørger nu om BRUG, ikke om visning

    Bjoern 7/10-2026: «dine suggested next task skal altid nulstilles i
    composer naar en ny tur starter, ellers haenger gamle ved over mange
    beskeder». Reglen staar ved magt — men den blev implementeret som «blev
    det SET, ryddes det», og det gjorde hentningen éngangs.

    Maalt 17/11-2026 i `composer_choices` + `chat_messages`: et forslag blev
    vist 11:30:31, taget med Tab 11:31:00 og ryddet ved turstart 11:31 — 58
    minutter før Bjørn kiggede efter det og konstaterede at komponisten var
    tom. Han kaldte det en genstart der spiste forslaget; det var denne regel.
    Et forslag der blot er vist er ikke forældet — det er UDELUKKENDE set.

    Rydningen sker derfor nu paa tre vilkaar, og kun dem:

      * `afvist` (Escape) eller `eget` (han skrev selv) — han tog stilling.
      * hans besked indeholder forslagets tekst — det blev brugt.
      * et nyere forslag i samme session — `gem_forslag` sletter det gamle.

    Et forslag han hverken brugte eller afviste bliver liggende, saa det kan
    hentes igen efter en genstart. Det hober sig ikke op: der er højst ét pr.
    session, og alders-loftet i `foreslaa_naeste_detaljer` rydder det naar det
    er `FORSLAG_MAKS_ALDER_H` gammelt.

    Fejler afgørelsen, ryddes der IKKE — den sikre side er at rydde for lidt.
    """
    from core.runtime.db_composer_choice import valg_for
    from core.runtime.db_composer_jarvis import kig_forslag, ryd_forslag

    eget = kig_forslag(session_id=session_id)
    if not eget:
        return
    valg = valg_for(forslag_id=str(eget.get("forslag_id") or ""))
    if valg in ("afvist", "eget"):
        ryd_forslag(session_id=session_id)
        return
    if _besked_brugte_forslaget(content, str(eget.get("forslag") or "")):
        ryd_forslag(session_id=session_id)


# Værktøjer der henter indhold udefra og derfor kan bære indlejret injection.
_EXTERNAL_CONTENT_TOOLS = frozenset({
    "web_fetch", "web_scrape", "web_search", "web_fetch_exa", "web_search_exa",
})


def append_chat_message(
    *,
    session_id: str,
    role: str,
    content: str,
    created_at: str | None = None,
    tool_name: str | None = None,
    tool_arguments: dict[str, object] | None = None,
    full_content: str | None = None,
    user_id: str | None = None,
    workspace_name: str | None = None,
    reasoning_content: str = "",
    content_json: str | None = None,
    run_id: str | None = None,
) -> dict[str, object]:
    normalized_session = (session_id or "").strip()
    if not normalized_session:
        raise ValueError("session_id must not be empty")
    normalized_role = (role or "").strip()
    # `approval_request` er UI-historik, ikke samtaletekst: et godkendelses-
    # kort der bliver liggende i transcriptet efter reload. Den er bevidst
    # IKKE en model-rolle — `transcript_sections` springer den over, saa den
    # aldrig naar prompten (se den fil). Samme praecedens som `compact_marker`:
    # en raekke i samme tabel, med en anden rolle.
    if normalized_role not in {
        "user", "assistant", "tool", "compact_marker", "approval_request",
    }:
        raise ValueError(
            "role must be user, assistant, tool, compact_marker, "
            "or approval_request"
        )
    normalized_content = str(content or "").strip()
    if not normalized_content:
        raise ValueError("content must not be empty")

    timestamp = created_at or datetime.now(UTC).isoformat()

    # Cross-client dedup (2026-07-12): sessioner holdes af serveren og DELES på tværs
    # af live-klienter (desk chat/code, mobil-companion, jarvis-code) der mirror/stream
    # til hinanden. Den SAMME brugerbesked kan derfor lande her to gange (mirror/retry)
    # → modellen ser beskeden dobbelt ("jeg fik din besked to gange"). Verificeret i
    # prod: 249 på-hinanden-følgende identiske bruger-dubletter, nogle 3× i træk.
    # Dedup ved konvergens-punktet: hvis den SENESTE besked i sessionen er en IDENTISK
    # brugerbesked inden for vinduet (= intet assistent-svar imellem), er det en dublet
    # → returnér den eksisterende række uden at indsætte igen (og uden at dobbelt-fyre
    # feel-layer-signalerne nedenfor). Fanger IKKE ægte gentagelser: de har et
    # assistent-svar imellem, så seneste besked er 'assistant', ikke 'user'.
    if normalized_role == "user":
        try:
            _dup = _recent_duplicate_user_message(normalized_session, normalized_content, timestamp)
        except Exception:
            _dup = None
        if _dup is not None:
            print(f"[chat] dedup: droppede dublet-brugerbesked session={normalized_session[:20]} "
                  f"len={len(normalized_content)}", flush=True)
            return _dup

        # En ny TUR starter her — og et forslag fra den forrige tur hoerer ikke
        # til denne. Bjoern 7/10-2026: «dine suggested next task skal altid
        # nulstilles i composer naar en ny tur starter, ellers haenger gamle ved
        # over mange beskeder». Det blev maalt samme aften: et forslag skrevet
        # 18:23 laa stadig i basen 3,5 time senere og blev returneret som
        # «aktuelt» efter hver tur, fordi foraeldelses-tjekket kun saa ét svar ad
        # gangen gennem et vindue paa seks raekker.
        #
        # Rydningen hoerer til HER, hvor turen BEGYNDER: det er et faktum og ikke
        # et gaet paa et tidsvindue. Forslaget skrives MENS turen koerer, altsaa
        # efter denne raekke — en frisk tur rammes derfor ikke af sin egen
        # rydning. Fejler den, maa chat-persisteringen ikke maerke det.
        try:
            _ryd_komponist_forslag(normalized_session, normalized_content)
        except Exception:  # en rydning maa ikke kunne vaelte chat-persisteringen
            pass

    # Feel-layer: let incoming user text produce a micro-resonance signal
    # BEFORE meaning-making. Fire-and-forget — never break chat persistence.
    if normalized_role == "user":
        try:
            from core.services.text_resonance import resonate
            resonate(normalized_content, source=f"chat:{normalized_session}")
        except Exception:
            pass
        # Lag 10: structural temperature stream — per-message synchronous
        # signal computation. Fire-and-forget, never block chat persistence.
        try:
            from core.services.user_temperature_engine import run_structural_stream
            run_structural_stream(
                workspace_id=current_workspace_name(),
                message=normalized_content,
                message_at=timestamp,
            )
        except Exception:
            pass
        # emotion-trigger: warmth/playfulness/tenderness from user-message content
        try:
            from core.services.emotion_concepts_channel_triggers import (
                on_channel_message_appended,
            )
            on_channel_message_appended({
                "session_id": normalized_session,
                "message": {"role": "user", "content": normalized_content},
            })
        except Exception:
            pass

    # Relationel varme: den følte kvalitet af relationen (tillid/legesyge/omsorg)
    # blev aldrig fodret — observe_* havde ingen kaldere (målt 7/11-2026), så
    # trust stod på 0.5 for evigt. Autonome sessioner tæller ikke: ingen partner
    # er til stede, så Jarvis' egne monologer er ikke omsorg givet til nogen.
    if normalized_role in ("user", "assistant"):
        try:
            from core.services.theory_of_mind import _is_autonomous_session
            if not _is_autonomous_session(normalized_session):
                from core.services import relational_warmth
                if normalized_role == "user":
                    relational_warmth.observe_incoming_text(normalized_content)
                else:
                    relational_warmth.observe_outgoing_text(normalized_content)
        except Exception:  # varmen er en maaling; fejl maa ikke tabe beskeden
            pass

    if normalized_role == "tool" and not parse_tool_result_reference(normalized_content):
        normalized_tool_name = (tool_name or _infer_tool_name_from_content(normalized_content) or "tool").strip()
        # 5/9-2026: STOREN faar hele resultatet, samtalen faar det klippede.
        # Referencen der laegges i samtalen lover «Use read_tool_result ... to
        # inspect the full output»; indtil nu blev kun den klippede tekst gemt,
        # saa midten (i ét maalt tilfaelde 131.200 tegn) fandtes ingen steder.
        _stored = str(full_content or "").strip() or normalized_content
        # Indlejret prompt-injection i eksternt indhold: scan_tool_output havde ingen
        # kaldere (målt 7/11-2026), så fundne mønstre nåede aldrig audit-loggen.
        # Kun scanning + registrering; teksten ændres IKKE.
        if normalized_tool_name in _EXTERNAL_CONTENT_TOOLS:
            try:
                from core.services.abuse_monitor import scan_tool_output
                scan_tool_output(_stored, source=normalized_tool_name)
            except Exception:  # scanningen er en registrering; den maa ikke tabe resultatet
                pass
        # ── G2: den foerste referenceproducerende vej (8/12-2026) ──────────
        # Raekkefoelgen er med vilje: referencen skrives FOERST naar der findes
        # en verificeret runtime-kontekst, og den gamle store er stadig
        # fallback. `reference_from_tool_result` returnerer None uden en
        # saadan kontekst (CLI, worker uden transport-graense), og saa sker
        # praecis det samme som foer — ingen adfaerdsaendring dér.
        #
        # Referencen faar sit EGET id (`rr:tool_result:<32 hex>`), som er det
        # DIL-bindingen og klienthydreringen laeser. Det gamle `tool-result-`
        # id bevares uaendret, saa alle eksisterende laesere (read_tool_result,
        # expand-kortet, GET-ruten) virker som foer.
        # Det KANONISKE resultat: er teksten JSON, gemmes strukturen — ikke
        # strengen. Uden det kan DIL-bindingen ikke pege ind i resultatet
        # (`{ref:<id>@<rev>.<sti>}` kraever en sti), og klienten ville staa
        # med en blob den ikke kan vise felter fra. Teksten bevares uaendret
        # i den gamle store, saa alle eksisterende laesere er upaavirkede.
        _ref_payload: object = _stored
        _ref_media = "text/plain"
        try:
            _parsed = json.loads(_stored)
        except (ValueError, TypeError):  # ikke JSON: teksten ER det kanoniske resultat, og det er gyldigt
            pass
        else:
            if isinstance(_parsed, (dict, list)):
                _ref_payload = _parsed
                _ref_media = "application/json"
        _ref = None
        try:
            from core.services.reference_contract import reference_from_tool_result

            _ref = reference_from_tool_result(
                tool_name=normalized_tool_name,
                result=_ref_payload,
                kind="tool_result",
                media_type=_ref_media,
                metadata={"tool_name": normalized_tool_name},
            )
        except Exception:  # en reference er additiv; fejl maa ikke tabe resultatet
            _ref = None
        # G2 (Bjoern 9/12-2026): en post hvor referenceproduktionen blev
        # FORSOEGT men fejlede maa ikke se ud som en post der aldrig var
        # kandidat. Uden markeringen tog `read_tool_result` den gamle gren og
        # leverede hele blobben — praecis den alternative adgangsvej den nye
        # vej skulle lukke. Markeringen goer at laeseren fejler LUKKET.
        _ref_attempted = _ref is None and _ref_payload is not _stored
        _extra = {}
        if _ref is not None:
            _extra = {"reference_id": _ref.id, "reference_revision": _ref.revision}
        elif _ref_attempted:
            _extra = {"reference_failed": True}
        result_id = save_tool_result(
            normalized_tool_name,
            tool_arguments or {},
            _stored,
            created_at=timestamp,
            extra_fields=_extra or None,
        )
        normalized_content = build_tool_result_reference(
            result_id,
            tool_name=normalized_tool_name,
            summary=normalized_content,
        )
        if _ref is not None:
            # Referencen annonceres i samme blok som det gamle id, saa
            # klienten kan hydrere uden en ekstra modelinferens.
            normalized_content += (
                f"\n[ref:{_ref.id}@{_ref.revision} — {_ref.kind}, "
                f"{_ref.media_type}, {_ref.bytes} bytes]"
            )
    message_id = f"message-{uuid4().hex}"
    # Run-identitet: kalderens eget run (ContextVar sat af koerslen) — en
    # eksplicit vaerdi vinder. Tom streng = ukendt; aldrig et gaet.
    _run_id = (run_id or "").strip()
    if not _run_id:
        try:
            from core.services.run_autonomy_context import current_run_id as _crid
            _run_id = str(_crid() or "").strip()
        except Exception:
            _run_id = ""
    # Genforsøg ved kortvarig skrivelås (20/9-2026). Blokken herunder er ÉN
    # transaktion: fejler en sætning, ruller den poolede forbindelse tilbage,
    # og intet er skrevet — derfor er et nyt forsøg sikkert.
    #
    # Hvorfor det betyder noget her og ikke kun for telemetri: fanget i en
    # testkørsel 20/9-2026 som «sqlite3.OperationalError: database is locked»
    # på netop denne INSERT. Samme fejl i drift ville koste Bjørn hans besked —
    # og funktionen siger selv nedenfor, at det er det værste udfald.
    def _skriv_raekken() -> tuple[bool, str, str]:
        with connect() as conn:
            exists = conn.execute(
                "SELECT session_id, title, title_origin FROM chat_sessions WHERE session_id = ?",
                (normalized_session,),
            ).fetchone()
            if exists is None:
                raise ValueError("chat session not found")

            # Resolve user_id + workspace_name in this priority order:
            # 1. Explicit caller-provided values (used by discord_gateway when
            #    persisting the inbound user message *before* the worker thread
            #    sets the workspace_context — without this, user-authored rows
            #    end up with empty user_id and the model can't tell speakers apart).
            # 2. Current ContextVar (set by start_autonomous_run for assistant turns).
            # 3. Empty fallback.
            _user_id = (user_id or "").strip()
            _workspace_name = (workspace_name or "").strip()
            if not _user_id or not _workspace_name:
                try:
                    from core.identity.workspace_context import (
                        current_user_id as _cuid,
                        current_workspace_name as _cwn,
                    )
                    if not _user_id:
                        _user_id = _cuid() or ""
                    if not _workspace_name:
                        _workspace_name = _cwn() or ""
                except Exception:
                    pass

            # For en ledger-session er `chat_messages` en PROJEKTION: hændelsen
            # skrives i ledgeren, og RÆKKEN er noget projektoren laver bagefter.
            # Det er hele forskellen på en tabel man skriver i, og en tabel man
            # udleder.
            from core.runtime.db_session_ledger import storage_mode as _tilstand
            try:
                _kanonisk = _tilstand(normalized_session, conn=conn) == "ledger"
            except Exception:
                # Kan tilstanden ikke læses, skrives rækken som altid. Retningen er
                # valgt bevidst: alternativet er at brugeren MISTER sin besked fordi
                # et opslag fejlede, og det er værre end en række projektoren ikke
                # har lavet. Logges højt, fordi det for en kanonisk session ville
                # give en række der ikke kan genskabes.
                logger.warning("chat_sessions: kunne ikke laese storage_mode for %s — "
                               "skriver som legacy", normalized_session, exc_info=True)
                _kanonisk = False

            if not _kanonisk:
                # Vagten bliver stående som sikkerhedsnet: enhver ANDEN skriver der
                # måtte finde vej hertil for en ledger-session, skal stoppes.
                from core.services.projection_chat_messages import guard_direct_write
                guard_direct_write(normalized_session, conn=conn)

                # §16.2 / task 3.3 — den gamle, direkte vej skal kryptere
                # præcis som projektoren gør for kanoniske sessioner. Ellers
                # ville hvilken LAGRINGSFORM sessionen tilfældigvis har,
                # afgøre om en members beskeder ligger læsbare.
                from core.services.chat_crypto import krypter_raekke
                _kr = krypter_raekke({
                    "content": normalized_content,
                    "reasoning_content": str(reasoning_content or ""),
                    "content_json": content_json,
                    "user_id": _user_id,
                    "workspace_name": _workspace_name,
                    "session_id": normalized_session,
                }, conn=conn)
                conn.execute(
                    """
                    INSERT INTO chat_messages (message_id, session_id, role, content,
                                                user_id, workspace_name,
                                                reasoning_content, content_json, created_at,
                                                encrypted, run_id)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (message_id, normalized_session, normalized_role, _kr["content"],
                     _user_id, _workspace_name, _kr["reasoning_content"],
                     _kr["content_json"], timestamp, int(_kr.get("encrypted") or 0),
                     _run_id),
                )

            next_title = str(exists["title"])
            next_title_origin = str(exists["title_origin"] or "legacy")
            if normalized_role == "user" and next_title == "New chat":
                next_title = _normalize_title(normalized_content) or next_title
                next_title_origin = "first_message"
                next_title = encrypt_session_text(
                    next_title, normalized_session,
                    user_id=_user_id, workspace_name=_workspace_name,
                )

            conn.execute(
                """
                UPDATE chat_sessions
                SET title = ?, title_origin = ?, updated_at = ?
                WHERE session_id = ?
                """,
                (next_title, next_title_origin, timestamp, normalized_session),
            )

        return _kanonisk, _user_id, _workspace_name

    _kanonisk, _user_id, _workspace_name = skriv_med_genforsoeg(_skriv_raekken)
    if _kanonisk:
        # Ledgeren er sandheden: skriv gennem handlet (lease + fencing), og lad
        # DET køre projektoren. Kalderen får først sin besked tilbage når rækken
        # findes — ellers kunne kaldet returnere en besked ingen læser kan se.
        #
        # Kaster hvis det fejler. MED VILJE anderledes end skygge-skrivningen:
        # her er der ingen anden kopi af beskeden, så en tavs fejl ville være
        # tabt data.
        from core.services.ledger_write_path import append_message as _ledger_skriv
        _ledger_skriv(normalized_session, role=normalized_role,
                      content=normalized_content, created_at=timestamp,
                      user_id=_user_id, workspace_name=_workspace_name,
                      reasoning_content=str(reasoning_content or ""),
                      content_json=content_json, message_id=message_id,
                      run_id=_run_id)
    else:
        # Skygge-skrivning. EFTER commit, aldrig fatal: `chat_messages` er
        # stadig sandheden, og en bruger må ikke miste sin besked fordi et
        # eksperiment fejlede. Springer selv over for `legacy`.
        from core.services.shadow_ledger_writer import shadow_append
        shadow_append(normalized_session, message_id=message_id,
                      role=normalized_role, content=normalized_content,
                      created_at=timestamp, user_id=_user_id,
                      workspace_name=_workspace_name,
                      reasoning_content=str(reasoning_content or ""),
                      content_json=content_json, run_id=_run_id)

    besked = {
        "id": message_id,
        "role": normalized_role,
        "content": normalized_content,
        "reasoning_content": str(reasoning_content or ""),
        "content_json": content_json,
        "ts": _time_label(timestamp),
        "created_at": timestamp,
    }

    # Brugerens egne beskeder annonceres nu ogsaa.
    #
    # `experience_correction_listener` lytter efter `channel.chat_message_appended`
    # og kraever `role == "user"` — den fanger Bjoerns rettelser («nej», «forkert»,
    # «du misforstod») og goer dem til lektier. Den har koert hele tiden.
    #
    # Men de 1.478 haendelser der fandtes, blev ALLE publiceret fra
    # visible_runs_outcomes.py:329 med role="assistant" — altsaa Jarvis' eget
    # svar. Listeneren afviste hver eneste paa foerste linje og faldt igennem
    # til `continue`. Derfor 0 correction-lektier, nogensinde. Maalt 7/9-2026.
    #
    # Udsendes fra append_chat_message frem for fra de fem kaldsteder, saa
    # enhver vej ind (mobil, desk, Discord, Telegram, openai-compat) er daekket
    # af ét sted. Discord-abonnenten filtrerer eksplicit paa role="assistant",
    # saa brugerbeskeder laekker ikke derover.
    #
    # Fire-and-forget: en doed event-bus maa aldrig koste en gemt besked.
    if normalized_role == "user":
        _navngiv_fra_foerste_besked(normalized_session, content)
        try:
            from core.eventbus.bus import event_bus
            event_bus.publish("channel.chat_message_appended", {
                "session_id": normalized_session,
                "message": besked,
                "source": "chat-append",
            })
        except Exception:
            pass

    return besked


# Titler ingen har valgt. En session der stadig hedder én af disse maa gerne
# omdoebes af sin foerste brugerbesked; alt andet er brugerens eget valg.
_PLADSHOLDER_TITLER = frozenset({
    "new chat", "ny samtale", "ny chat", "kode session", "code session",
    "untitled", "uden titel", "",
})


def _er_pladsholder(titel: str) -> bool:
    """Er titlen en pladsholder — uanset hvordan den er stavet?

    HER LAA FEJLEN (fundet 16/9-2026). Saettet indeholdt «kode session» med
    MELLEMRUM, men desk opretter sessionen som «Kode-session» med BINDESTREG.
    Ét tegn til forskel, og omdoebningen fyrede aldrig: 12 kode-sessioner stod
    som «Kode-session» med perfekte foerste beskeder — «Godmorgen», «Er du
    der?», «hey.. samle lige op fra vores sidste samtale» — der aldrig blev
    brugt. Bjoern: «kode sessioner arver stadig ikk navn fra foerste besked».

    Derfor sammenlignes der ikke laengere paa den noejagtige streng. Bindestreg
    og understreg regnes som mellemrum, saa «Kode-session», «kode_session» og
    «Kode  Session» alle rammer den samme post. En liste over stavemaader vil
    altid komme bagud for dem der skriver dem.
    """
    t = " ".join(str(titel or "").replace("-", " ").replace("_", " ").split()).lower()
    return t in _PLADSHOLDER_TITLER


def _navngiv_fra_foerste_besked(session_id: str, content: str) -> None:
    """Doeb sessionen efter det foerste brugeren skrev i den.

    Foer 8/9-2026 gjorde INGEN dette. `rename_chat_session` fandtes, men blev
    kun kaldt fra en manuel API-rute, saa hver chat-session hed «Ny samtale» —
    ogsaa den med 683 beskeder. Sidepanelet blev en liste af identiske navne.

    Kun pladsholder-titler roeres: har brugeren selv navngivet sessionen, eller
    baerer den en maskin-titel med betydning («Autonom · Hjerteslag · …»,
    «💭 Proaktive spoergsmaal»), bliver den staaende.

    Self-safe og tavs: en session uden navn er et skoenhedsproblem, en braekket
    besked-gemning er det ikke.
    """
    tekst = " ".join(str(content or "").split()).strip()
    if not tekst:
        return
    try:
        with connect() as conn:
            row = conn.execute(
                "SELECT title FROM chat_sessions WHERE session_id = ?",
                (session_id,)).fetchone()
            if row is None:
                return
            if not _er_pladsholder(row["title"]):
                return
            conn.execute(
                """UPDATE chat_sessions
                   SET title = ?, title_origin = 'first_message'
                   WHERE session_id = ?""",
                (encrypt_session_text(_normalize_title(tekst), session_id), session_id))
            conn.commit()
    except Exception as exc:
        logger.debug("chat_sessions: kunne ikke navngive %s: %s", session_id, exc)


_DEDUP_WINDOW_SECONDS = 900  # 15 min: fanger mirror/retry + perceived-failure-resends


#: Rækker der IKKE er et svar på brugerens besked, og som derfor ikke må bryde
#: dedup-kæden. Målt 7/10-2026: dagens tre dublet-par havde alle ikke-svar
#: imellem sig — fire `tool`-rækker i det ene, `assistant: "Generation
#: cancelled."` i det andet — så den gamle «kun den SENESTE række»-regel var
#: blind præcis når dubletten opstod.
_DEDUP_SVAR_MARKOERER = ("Generation cancelled.",)
_DEDUP_KIG = 8


def _recent_duplicate_user_message(
    session_id: str, content: str, now_ts: str
) -> dict[str, object] | None:
    """Returnér en identisk brugerbesked-række inden for dedup-vinduet, HVIS der
    ikke ligger et RIGTIGT assistent-svar imellem den og nu, ellers None.

    `tool`-rækker og syntetiske afbrydelses-markører springes over: de er ikke
    svar på beskeden, og et run der bliver afbrudt midt i en værktøjs-runde
    skriver dem mellem de to identiske beskeder. Self-safe."""
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT message_id, role, content, reasoning_content, content_json, created_at
            FROM chat_messages
            WHERE session_id = ? AND role != 'compact_marker'
            ORDER BY id DESC LIMIT ?
            """,
            (session_id, _DEDUP_KIG),
        ).fetchall()
    for row in rows:
        rolle = str(row["role"])
        tekst = str(row["content"])
        if rolle == "user":
            if tekst != content:
                return None  # en ANDEN brugerbesked → ikke en dublet
            try:
                prev = datetime.fromisoformat(str(row["created_at"]).replace("Z", "+00:00"))
                now = datetime.fromisoformat(str(now_ts).replace("Z", "+00:00"))
                if (now - prev).total_seconds() > _DEDUP_WINDOW_SECONDS:
                    return None  # for gammel → behandl som ny (sikkerheds-ventil)
            except Exception:
                pass  # kan ikke parse tid → seneste er identisk user, dedup konservativt
            return {
                "id": str(row["message_id"]),
                "role": "user",
                "content": content,
                "reasoning_content": str(row["reasoning_content"] or ""),
                "content_json": row["content_json"],
                "ts": _time_label(str(row["created_at"])),
                "created_at": str(row["created_at"]),
            }
        if rolle == "tool":
            continue  # værktøjs-output er ikke et svar
        if rolle == "assistant" and tekst.strip() in _DEDUP_SVAR_MARKOERER:
            continue  # afbrydelses-markør, ikke et svar
        return None  # et rigtigt assistent-svar imellem → ægte gentagelse
    return None


def _infer_tool_name_from_content(content: str) -> str:
    normalized = str(content or "").strip()
    if normalized.startswith("[") and "]:" in normalized:
        return normalized[1:].split("]:", 1)[0].strip()
    return ""


def recent_user_message_texts(*, limit: int = 1500) -> list[str]:
    """Brugerens seneste beskeder paa TVAERS af sessioner — kun teksten.

    Bygget til ordstatistik (se ``tool_lexical_match.hyppige_ord_hos_brugeren``),
    ikke til at vise noget. Derfor kun `content`, og derfor ingen tidsvindue:
    «de seneste N» er stabilt, mens et vindue i `datetime('now')` mod ISO-T/Z-
    stempler enten rammer hele tabellen eller ingenting.

    Meget korte beskeder («ok», «kør») bidrager ikke med ord der betyder noget
    og skaevvrider naevneren, saa de sorteres fra i selve forespoergslen.
    """
    # LÆKKEN 26/9-2026: uden workspace-filteret var «de seneste N
    # bruger-beskeder» alles beskeder. Fail-closed: intet workspace, intet ord.
    ws = aktuel_samtale_workspace()
    if not ws:
        return []
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT content FROM chat_messages
            WHERE role = 'user' AND workspace_name = ?
              AND length(content) BETWEEN 15 AND 2000
            ORDER BY created_at DESC
            LIMIT ?
            """,
            (ws, max(1, int(limit))),
        ).fetchall()
    return [str(r["content"] or "") for r in rows]


def recent_chat_session_messages(session_id: str, *, limit: int = 12) -> list[dict[str, str]]:
    normalized = (session_id or "").strip()
    if not normalized:
        return []
    with connect() as conn:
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
    return dekrypter_sessionsraekker(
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
    with connect() as conn:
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
    return dekrypter_sessionsraekker(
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
    with connect() as conn:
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
    return dekrypter_sessionsraekker(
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
    _ensure_compact_marker_git_sha_column()
    normalized_session = (session_id or "").strip()
    if not normalized_session:
        raise ValueError("session_id must not be empty")
    normalized_content = str(summary_text or "").strip()
    if not normalized_content:
        raise ValueError("summary_text must not be empty")
    normalized_git_sha = (git_sha or "").strip()
    timestamp = datetime.now(UTC).isoformat()
    marker_id = f"compact-{uuid4().hex}"
    from core.runtime.db_session_ledger import storage_mode as _tilstand
    with connect() as conn:
        try:
            kanonisk = _tilstand(normalized_session, conn=conn) == "ledger"
        except Exception:
            logger.warning("chat_sessions: kunne ikke laese storage_mode for %s — "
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
        _ensure_compact_marker_git_sha_column()
    except Exception:
        pass
    normalized = (session_id or "").strip()
    if not normalized:
        return (None, None)
    with connect() as conn:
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
    with connect() as conn:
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
    with connect() as conn:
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
    return dekrypter_sessionsraekker(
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


def rename_chat_session(
    session_id: str, *, title: str, origin: str = "user",
    expected_title: str | None = None, expected_origin: str | None = None,
) -> dict[str, object] | None:
    normalized = (session_id or "").strip()
    new_title = _normalize_title(title) or "New chat"
    if not normalized:
        return None
    if new_title != "New chat":
        new_title = encrypt_session_text(new_title, normalized)
    now = datetime.now(UTC).isoformat()
    title_origin = str(origin or "user").strip() or "user"
    with connect() as conn:
        where = ["session_id = ?"]
        params: list[object] = [new_title, title_origin, now, normalized]
        if expected_title is not None:
            where.append("title = ?")
            params.append(expected_title)
        if expected_origin is not None:
            where.append("title_origin = ?")
            params.append(expected_origin)
        cursor = conn.execute(
            "UPDATE chat_sessions SET title = ?, title_origin = ?, updated_at = ? "
            f"WHERE {' AND '.join(where)}",
            tuple(params),
        )
        if cursor.rowcount == 0:
            return None
    return get_chat_session(normalized)


def delete_chat_session(session_id: str) -> bool:
    # ── SessionEnd-hook ──────────────────────────────────────────────────
    # Foer sletningen: `block` betyder behold sessionen. Bagefter findes den
    # ikke, saa det er her dommen kan gaelde.
    try:
        from core.services import lifecycle_hooks as _lh_se
        if "SessionEnd" in _lh_se.WIRED_EVENTS and _lh_se.hooks_for("SessionEnd"):
            _d = _lh_se.fire("SessionEnd", {"session_id": str(session_id or "")})
            if _d.get("action") == "block":
                return False
    except Exception:
        pass

    normalized = (session_id or "").strip()
    if not normalized:
        return False
    with connect() as conn:
        conn.execute("DELETE FROM chat_messages WHERE session_id = ?", (normalized,))
        conn.execute("DELETE FROM chat_sessions WHERE session_id = ?", (normalized,))
    return True


def _session_summary(row: dict[str, object]) -> dict[str, object]:
    session_id = str(row.get("session_id") or "")
    return {
        "id": session_id,
        "title": decrypt_session_text(str(row.get("title") or "New chat"), session_id),
        "created_at": str(row.get("created_at") or ""),
        "updated_at": str(row.get("updated_at") or ""),
        "last_message": _preview_text(decrypt_session_text(
            str(row.get("last_message") or ""), session_id,
        )) or "Ready",
        "message_count": int(row.get("message_count") or 0),
        "workspace_kind": (str(row.get("workspace_kind")) if row.get("workspace_kind") else None),
        # PROJEKTET — stien til arbejdstraeet. Gemt siden begyndelsen, men
        # aldrig sendt med, saa sidepanelet ikke kunne gruppere efter projekt.
        "workspace_root": (str(row.get("workspace_root")) if row.get("workspace_root") else None),
        "pinned": bool(row.get("pinned") or 0),
        "archived": bool(row.get("archived") or 0),
        # Er samtalen synlig uden for Desk? Standard nej (5/12-2026).
        "remote_visible": bool(row.get("remote_visible") or 0),
        # IKKE det samme som `workspace_kind` ovenfor. Den siger HVOR arbejdet
        # koerer (container/workstation); denne siger hvilken FLADE samtalen
        # hoerer til. To felter, to spoergsmaal, naesten samme navn — derfor
        # staar det skrevet her.
        "kind": (str(row.get("kind")) if row.get("kind") else "chat"),
    }


def _normalize_title(value: str) -> str:
    text = " ".join((value or "").split()).strip()
    if not text:
        return ""
    return text[:48] + ("…" if len(text) > 48 else "")


def _preview_text(value: str) -> str:
    text = " ".join((value or "").split()).strip()
    if not text:
        return ""
    return text[:64] + ("…" if len(text) > 64 else "")


def _time_label(value: str) -> str:
    try:
        dt = datetime.fromisoformat(value)
    except ValueError:
        return value
    return dt.astimezone().strftime("%I:%M %p")


def parse_channel_from_session_title(title: str | None) -> tuple[str, str | None]:
    """Parse channel type and detail from a session title.

    Returns (channel_type, channel_detail) where channel_type is one of:
    'discord', 'telegram', 'webchat', 'unknown'.

    Examples:
        "Discord DM"         -> ("discord", "DM")
        "Discord #123456789" -> ("discord", "#123456789")
        "Telegram DM"        -> ("telegram", "DM")
        "New chat"           -> ("webchat", None)
        None                 -> ("webchat", None)
        "Something weird"    -> ("unknown", None)
    """
    if not title or title.strip() in ("New chat", ""):
        return ("webchat", None)
    t = title.strip()
    if t == "Discord DM":
        return ("discord", "DM")
    if t.startswith("Discord #"):
        return ("discord", t[len("Discord "):])
    if t.startswith("Discord"):
        return ("discord", None)
    if t == "Telegram DM":
        return ("telegram", "DM")
    if t.startswith("Telegram"):
        return ("telegram", None)
    return ("unknown", None)


def get_session_owner(session_id: str) -> str | None:
    """Hvem ejer samtalen? STEMPLET ved oprettelsen først, afledning som faldback.

    Rækkefølgen er hele pointen (19/10-2026). Indtil nu blev ejeren udelukkende
    UDLEDT af den seneste brugerbesked med et stempel — og det bevis afhang af
    hvem der tilfældigvis skrev sidst. Et autonomt run skriver Bjørns id på sin
    EGEN prompt, så en silo kunne se ud som hans samtale; og en delt samtale
    kunne skifte ejer ved næste besked.

    ``chat_sessions.owner_user_id`` er stemplet på oprettelsestidspunktet, hvor
    vi vidste hvem der bad om samtalen. Den er derfor beviset, og besked-rækkerne
    er kun faldback for historik fra før kolonnen fandtes (tom streng).

    Assistant- og tool-rækker kan blive skrevet af en anden procesidentitet end
    samtalens bruger. De må derfor aldrig flytte samtalens ejerskab.
    Returnerer None for ustemplede (legacy) sessioner."""
    sid = (session_id or "").strip()
    if not sid:
        return None
    from core.runtime.db import connect
    with connect() as c:
        try:
            row = c.execute(
                "SELECT owner_user_id FROM chat_sessions WHERE session_id=?",
                (sid,),
            ).fetchone()
        except Exception:
            # Kolonnen findes ikke i denne base endnu (migreringen er doven).
            # Så er der intet stempel at læse — faldback nedenfor, som før.
            row = None
        stemplet = str(row[0] or "").strip() if row else ""
        if stemplet:
            return stemplet
        row = c.execute(
            """SELECT user_id FROM chat_messages
               WHERE session_id=? AND role='user'
                 AND user_id IS NOT NULL AND user_id<>''
               ORDER BY rowid DESC LIMIT 1""",
            (sid,),
        ).fetchone()
    return row[0] if row else None

def latest_user_content_json(session_id: str) -> str | None:
    """`content_json` for sessionens SENESTE brugerbesked.

    Bruges af prompt-samlingen til at finde de billeder der hører til netop
    denne tur. Beskeden persisteres FØR samlingen, så den seneste user-række
    ER den aktuelle tur.

    Self-safe: enhver fejl → None (turen bygges som hidtil, uden billeder).
    """
    sid = str(session_id or "").strip()
    if not sid:
        return None
    try:
        from core.runtime.db import connect
        with connect() as conn:
            row = conn.execute(
                """
                SELECT content_json FROM chat_messages
                WHERE session_id = ? AND role = 'user'
                ORDER BY created_at DESC, rowid DESC LIMIT 1
                """,
                (sid,),
            ).fetchone()
        return str(row[0]) if row and row[0] else None
    except Exception:
        return None
