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
    ejer: str = "",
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
    # `ejer` er kun for interne kaldere UDEN request-kontekst (gateways, start_session fra et autonomt run); konteksten vinder altid.
    _ctx_id = str(current_user_id() or "").strip()
    opretter = _ctx_id or str(ejer or "").strip()   # RÅ id: krypteringsnøglen nedenfor bygger på det, uændret
    # Ejeren der PERSISTERES skal være kanonisk (24/12-2026): `current_user_id()` er pr. design det eksterne id, og en ny webklient-session
    # fik dermed Discord-id'et som ejer → ingen ACK-tilbud. Afvises hvis identiteten er tom, ukendt eller tvetydig; «system» bevares.
    from core.services import session_owner as _so
    ejer = _so.kanonisk_session_ejer(opretter, tillad_system=bool(_ctx_id))   # «system» kan kun komme fra konteksten, aldrig fra parameteren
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
             (workspace_kind or None), (workspace_root or None), art, ejer,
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


from core.services.chat_named_session import get_or_create_named_session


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


from core.services.chat_session_listing import (
    list_chat_sessions, _without_migrated_autonomous_sessions, _make_snippet, search_chat_sessions,
)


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
        # Arkivering ændrer ikke updated_at. En genåbnet genvej må ikke få
        # et 304-svar med de gamle flag.
        _sikr_flag_kolonner(conn)
        row = conn.execute(
            "SELECT updated_at, archived, pinned FROM chat_sessions WHERE session_id = ?",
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
    return f"{row[0]}-{int(bool(row[1]))}-{int(bool(row[2]))}-{agg[0]}-{agg[1]}-{agg[2]}-{agg[3]}"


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


def get_message_content(
    message_id: str,
    *,
    session_id: str | None = None,
    user_id: str | None = None,
) -> str | None:
    """Beskedindhold for ÉN besked via message_id — scopet til session/ejer.

    Persisterede events bærer kun minimal historik uden beskedtekst (beslutning
    3, 26/12-2026), så lyttere der før læste `message.content` fra `events` slår
    indholdet op her i stedet — chat_messages er sandheden. Dekrypterer
    medlems-workspaces. ``None`` = beskeden findes ikke, hører ikke til den
    opgivne session/ejer, eller kunne ikke dekrypteres (fail-closed — en
    krypteret række må aldrig lække som rå `enc:v1:`-tekst).
    """
    normalized = (message_id or "").strip()
    if not normalized:
        return None
    if not str(session_id or "").strip() and not str(user_id or "").strip():
        logger.warning("get_message_content: afvist uscopet opslag message_id=%s", normalized)
        return None
    with connect() as conn:
        row = conn.execute(
            "SELECT content, user_id, workspace_name, session_id, role "
            "FROM chat_messages WHERE message_id = ? LIMIT 1",
            (normalized,),
        ).fetchone()
    if row is None:
        return None
    raekke = dict(row)
    if session_id is not None and str(raekke.get("session_id") or "") != str(session_id):
        return None
    if user_id is not None and str(raekke.get("user_id") or "") != str(user_id):
        return None
    try:
        from core.services.chat_crypto import dekrypter_raekke, er_krypteret
        raekke = dekrypter_raekke(raekke)
        if er_krypteret(raekke.get("content")):
            logger.warning("get_message_content: kunne ikke dekryptere message_id=%s", normalized)
            return None
    except Exception:
        logger.warning("get_message_content: dekryptering fejlede for message_id=%s", normalized, exc_info=True)
        return None
    return str(raekke.get("content") or "")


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
            "SELECT session_id, user_id, workspace_name, content_json "
            "FROM chat_messages WHERE message_id = ?", (mid,)
        ).fetchone()
        if row is None or not row["content_json"]:
            return None
        decoded = dekrypter_sessionsraekker([dict(row)], str(row["session_id"]), conn=conn)[0]
    try:
        blokke = json.loads(str(decoded["content_json"]))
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
    return _client_session(session_id, recent_code=False)


RECENT_CODE_ROWS = 120


def recent_code_session(session_id: str) -> dict[str, object] | None:
    """Bounded view for clients opening an authorized Code conversation."""
    return _client_session(session_id, recent_code=True)


def _client_session(session_id: str, *, recent_code: bool) -> dict[str, object] | None:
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
                   workspace_kind, workspace_root, archived, pinned,
                   COALESCE(kind, 'chat') AS kind
            FROM chat_sessions
            WHERE session_id = ?
            """,
            (normalized,),
        ).fetchone()
        if session is None:
            return None
        if recent_code:
            if session["kind"] != "code":
                return None
            # One snapshot. COUNT uses the (session_id, id) index. Only the
            # newest rows carry message content into Python and decryption.
            messages = conn.execute(
                """
                SELECT message_id, role, content, content_json, created_at, user_id,
                       (SELECT COUNT(*) FROM chat_messages WHERE session_id = ?) AS total_count
                FROM chat_messages WHERE session_id = ?
                ORDER BY id DESC LIMIT ?
                """,
                (normalized, normalized, RECENT_CODE_ROWS),
            ).fetchall()
            messages.reverse()
            total = int(messages[0]["total_count"]) if messages else 0
        else:
            messages = conn.execute(
                """
                SELECT message_id, role, content, content_json, created_at, user_id
                FROM chat_messages
                WHERE session_id = ?
                ORDER BY id ASC
                """,
                (normalized,),
            ).fetchall()
            total = len(messages)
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
            "message_count": total,
        }
    )
    return {
        **summary,
        "workspace_kind": dict(session).get("workspace_kind"),
        "workspace_root": dict(session).get("workspace_root"),
        "messages": message_items,
        **({"history_truncated": True} if total > len(message_items) else {}),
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


from core.services.chat_message_write import append_chat_message  # compatibility re-export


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


from core.services.chat_session_context import (
    recent_chat_session_messages, chat_session_messages_since_last_compact, recent_chat_session_messages_by_user_turns, _ensure_compact_marker_git_sha_column, store_compact_marker, get_compact_marker_with_sha, get_compact_marker, recent_chat_tool_messages,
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


from core.services.chat_session_deletion import delete_chat_session  # re-export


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
