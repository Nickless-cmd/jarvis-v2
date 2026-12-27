"""Kontinuitet for Contextual Resolution — tidligere resolution som eksplicit input.

Hvorfor: ``resolve_context`` er tilstandsløs og har ingen besked→tråd-kobling
(målt 25/12-2026). Kun én kandidattype bærer en autoritativ ``thread_id``:
``runtime-tråd`` (``ref = thr-…``). Denne modul registrerer hver TURS
resolution — valgte og faktisk injicerede relationer SEPARAT — så næste tur
kan få den som eksplicit ``PriorResolution``.

Det er IKKE en parallel hukommelsesautoritet: ingen beskeder, ingen recall,
ingen tråde. Kun en kompakt beslutningslog pr. tur, bundet til kanonisk ejer,
workspace, session, besked, run og revision.

Turen er ``(session_id, message_id)`` — ikke ``run_id``. Samme turs
lean-runder og retries genbruger beskedens id og opdaterer SAMME række;
revision bumpes kun når samme tur re-resolves med et nyt run. Derfor bliver
de aldrig til nye samtaleture.

Læsning er fail-closed: manglende binding, anden ejer/workspace/session eller
ingen tidligere tur giver ``None`` — aldrig en gættet relation.

Livscyklus (25/12-2026): tabellen bærer ejer + workspace + session + besked og
er dermed personhenførbar. Den ryddes på tre måder — pr. session (når samtalen
slettes), pr. ejer (GDPR Art. 17) og efter alder (retention) — og hver rydning
returnerer et ``PurgeResult`` der skelner «slettede 0 rækker» fra «fejlede».
"""
from __future__ import annotations

import json
import logging
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from core.services.contextual_resolution import PriorResolution

logger = logging.getLogger(__name__)

_ENSURED: set[str] = set()
_THREAD_PREFIX = "thr-"

#: Leverancetilstande. «selected» = persisteret valg (endnu ikke leveret),
#: «injected» = faktisk injiceret i prompten, «completed» = turen blev
#: afsluttet, «failed»/«abandoned» = leverancen fejlede eller blev aldrig
#: færdig. Persisteret resolution er altså ikke det samme som en leverance.
DELIVERY_SELECTED = "selected"
DELIVERY_INJECTED = "injected"
DELIVERY_COMPLETED = "completed"
DELIVERY_FAILED = "failed"
DELIVERY_CANCELLED = "cancelled"
DELIVERY_INTERRUPTED = "interrupted"
DELIVERY_ABANDONED = "abandoned"
_OUTCOMES = (
    DELIVERY_COMPLETED,
    DELIVERY_FAILED,
    DELIVERY_CANCELLED,
    DELIVERY_INTERRUPTED,
    DELIVERY_ABANDONED,
)
#: En relation der aldrig blev leveret må ikke bære kontinuitet videre.
#: «interrupted» er med vilje IKKE her: et afbrudt run kan have injiceret
#: konteksten og svaret halvt — det er uafsluttet, ikke fejlet, og bærer
#: derfor kun den styrke det faktisk nåede (samme regel som «injected»).
_IKKE_LEVERET = (DELIVERY_FAILED, DELIVERY_CANCELLED, DELIVERY_ABANDONED)

#: Run-status fra ``visible_runs`` → leverancetilstand. Én oversættelse, så
#: run-livscyklussen og kontinuitetstabellen ikke kan glide fra hinanden.
_RUN_STATUS_TIL_LEVERANCE = {
    "completed": DELIVERY_COMPLETED,
    "failed": DELIVERY_FAILED,
    "cancelled": DELIVERY_CANCELLED,
    "interrupted": DELIVERY_INTERRUPTED,
    "abandoned": DELIVERY_ABANDONED,
}


@dataclass(frozen=True)
class PurgeResult:
    """Resultatet af en rydning — skelner fejl fra nul matchende rækker.

    ``deleted=0`` med ``ok=True`` betyder «intet matchede» (en gyldig
    konstatering). ``deleted=0`` med ``ok=False`` betyder «sletningen kunne
    ikke udføres». Begge giver samme tal, og derfor må tallet ikke være det
    eneste svar. ``tombstones`` er antallet af ryddede tombstone-rækker (kun
    relevant for ejer- og aldersrydning, hvor tombstonen selv ryddes).
    """

    deleted: int = 0
    ok: bool = True
    error: str = ""
    tombstones: int = 0
    superseded: bool = False


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def ensure_tables(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS contextual_resolution_turns (
            session_id TEXT NOT NULL,
            message_id TEXT NOT NULL,
            owner_user_id TEXT NOT NULL DEFAULT '',
            workspace_name TEXT NOT NULL DEFAULT '',
            run_id TEXT NOT NULL DEFAULT '',
            run_started_at TEXT NOT NULL DEFAULT '',
            revision INTEGER NOT NULL DEFAULT 1,
            selected_json TEXT NOT NULL DEFAULT '[]',
            injected_json TEXT NOT NULL DEFAULT '[]',
            abstain INTEGER NOT NULL DEFAULT 0,
            delivery TEXT NOT NULL DEFAULT 'selected',
            run_binding TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            PRIMARY KEY (session_id, message_id)
        )
        """
    )
    cols = {
        row[1]
        for row in conn.execute("PRAGMA table_info(contextual_resolution_turns)").fetchall()
    }
    if "delivery" not in cols:
        conn.execute(
            "ALTER TABLE contextual_resolution_turns "
            "ADD COLUMN delivery TEXT NOT NULL DEFAULT 'selected'"
        )
    if "run_started_at" not in cols:
        conn.execute(
            "ALTER TABLE contextual_resolution_turns "
            "ADD COLUMN run_started_at TEXT NOT NULL DEFAULT ''"
        )
    if "run_binding" not in cols:
        conn.execute(
            "ALTER TABLE contextual_resolution_turns "
            "ADD COLUMN run_binding TEXT NOT NULL DEFAULT ''"
        )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_cr_turns_session "
        "ON contextual_resolution_turns(session_id, updated_at)"
    )
    # Tombstone: en slettet session skal ikke kunne genopstaa ved en forsinket
    # skrivning fra et run der stadig var i gang da samtalen blev slettet.
    # Uden den genopretter INSERT-grenen i `_upsert` rækken (målt 25/12-2026).
    # Den baerer ejer, saa den kan ryddes ved GDPR-erasure (purge_owner) og
    # ikke bliver et permanent lager; aldersrydning rydder den efter
    # RETENTION_DAYS.
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS contextual_resolution_tombstones (
            session_id TEXT PRIMARY KEY,
            owner_user_id TEXT NOT NULL DEFAULT '',
            deleted_at TEXT NOT NULL
        )
        """
    )
    tcols = {
        row[1]
        for row in conn.execute(
            "PRAGMA table_info(contextual_resolution_tombstones)"
        ).fetchall()
    }
    if "owner_user_id" not in tcols:
        conn.execute(
            "ALTER TABLE contextual_resolution_tombstones "
            "ADD COLUMN owner_user_id TEXT NOT NULL DEFAULT ''"
        )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_cr_tombstones_owner "
        "ON contextual_resolution_tombstones(owner_user_id)"
    )
    # Genforsøgskø for fejlede sessionsrydninger: en fejlet purge skal have en
    # dokumenteret vej tilbage. Aldersbaseret retention rammer først efter
    # RETENTION_DAYS, saa en frisk session der fejlede ville ligge urørt længe.
    # Posten fjernes først når rydningen faktisk lykkes; indtil da afviser
    # `_upsert` skrivninger til sessionen (samme vaern som tombstonen).
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS contextual_resolution_pending_purges (
            session_id TEXT PRIMARY KEY,
            owner_user_id TEXT NOT NULL DEFAULT '',
            requested_at TEXT NOT NULL,
            attempts INTEGER NOT NULL DEFAULT 1,
            last_error TEXT NOT NULL DEFAULT ''
        )
        """
    )


def _conn(*, ensure: bool = True) -> sqlite3.Connection | None:
    """Frisk forbindelse pr. kald — aldrig den delte pool-forbindelse.

    Målt 25/12-2026: ``db_core.connect()`` returnerer ÉN thread-local
    forbindelse. To tråde der skriver samtidig på den samme forbindelse giver
    ``SystemError: error return without exception set`` fra sqlite3 og tabte
    skrivninger. Kontinuitet er en lille, kold skrivning pr. tur — en frisk
    forbindelse pr. kald koster intet på hot-path og gør samtidige writes
    sikre.

    ``ensure=False`` (purge-stien): rydning må ikke oprette tabellerne. En
    tom DB skal kunne ryddes uden at flaget tændes eller skemaet vokser —
    ellers bliver en sletning til en skrivehandling.
    """
    try:
        from core.runtime import db_core

        conn = sqlite3.connect(str(db_core.DB_PATH), timeout=5.0)
        conn.isolation_level = None  # autocommit: hver execute committer selv
        key = str(db_core.DB_PATH)
        if ensure and key not in _ENSURED:
            ensure_tables(conn)
            _ENSURED.add(key)
        return conn
    except Exception:
        logger.warning("continuity: kunne ikke åbne DB", exc_info=True)
        return None


def _flag_er_til() -> bool:
    """Er Contextual Resolution tændt? Kontinuitet er en del af den funktion.

    Flaget er den eneste autoritet: er det FRA, må kontinuitet hverken skrive,
    læse eller oprette skema. Fejl i flag-opslaget er fail-closed (FRA).
    """
    try:
        from core.services.contextual_resolution import contextual_resolution_enabled

        return bool(contextual_resolution_enabled())
    except Exception:  # flag-opslaget kan fejle i baggrundskoersler — FRA er det sikre svar
        logger.debug("continuity: flag-opslag fejlede", exc_info=True)
        return False


def current_binding() -> tuple[str, str]:
    """Kanonisk ejer og workspace fra den aktive kontekst — '' når ukendt."""
    try:
        from core.identity import workspace_context as wc

        return (
            str(wc.current_user_id() or "").strip(),
            str(wc.current_workspace_name() or "").strip(),
        )
    except Exception:  # kontekst kan mangle i baggrundskoersler — tom binding er fail-closed
        return "", ""


def _resolve_binding(
    owner_user_id: str | None, workspace_name: str | None
) -> tuple[str, str]:
    if owner_user_id is not None and workspace_name is not None:
        return str(owner_user_id or "").strip(), str(workspace_name or "").strip()
    owner, ws = current_binding()
    if owner_user_id is not None:
        owner = str(owner_user_id or "").strip()
    if workspace_name is not None:
        ws = str(workspace_name or "").strip()
    return owner, ws


def current_message_id(session_id: str) -> str:
    """Den aktuelle besked-id — turn-nøglen sammen med session_id."""
    try:
        from core.services.contextual_resolution import _aktuelt_besked_id

        return _aktuelt_besked_id(session_id)
    except Exception:  # uden besked-id findes ingen turn-noegle — tom er fail-closed
        return ""


def entries_from_resolution(res: Any) -> list[dict[str, Any]]:
    """Kompakt repræsentation af en Resolution til registrering."""
    out: list[dict[str, Any]] = []
    for c in list(getattr(res, "candidates", None) or []):
        out.append(
            {
                "kind": str(getattr(c, "kind", "") or ""),
                "ref": str(getattr(c, "ref", "") or ""),
                "title": str(getattr(c, "title", "") or "")[:80],
                "score": round(float(getattr(c, "score", 0.0) or 0.0), 3),
            }
        )
    return out


def _thread_ids_from(entries: Any) -> tuple[str, ...]:
    """Kun autoritative runtime-thread-id'er kan bære trådkontinuitet."""
    out: list[str] = []
    for e in entries or ():
        if not isinstance(e, dict):
            continue
        if str(e.get("kind") or "") != "runtime-tråd":
            continue
        ref = str(e.get("ref") or "").strip()
        if ref.startswith(_THREAD_PREFIX) and ref not in out:
            out.append(ref)
    return tuple(out)


def _run_started_at(conn: sqlite3.Connection, run_id: str) -> str:
    """Runnens autoritative starttid fra ``visible_runs`` — ikke skrivetidspunktet.

    Skrivetidspunktet kan ikke ordne to runs: en forsinket retry fra et ældre
    run skriver SENERE og har derfor et nyere vægurstidsstempel. ``started_at``
    sættes når runnet oprettes og kan ikke flyttes af en forsinket skrivning.
    Ukendt run → '' (fail-closed, aldrig et gæt).
    """
    rid = str(run_id or "").strip()
    if not rid:
        return ""
    try:
        row = conn.execute(
            "SELECT started_at FROM visible_runs WHERE run_id = ? ORDER BY id DESC LIMIT 1",
            (rid,),
        ).fetchone()
    except Exception:  # ingen visible_runs-tabel eller laesefejl → ukendt, ikke et gaet
        return ""
    return str(row[0] or "") if row else ""


#: Værnet mod forældede skrivninger: et ældre run må ikke overskrive en nyere
#: resolution — heller ikke når det skriver senere. Ordenen kommer fra runnets
#: ``started_at``, ikke fra ``updated_at`` (som er skrivetiden). Samme run må
#: altid opdatere sine egne felter; et ukendt run (ingen ``visible_runs``-række)
#: kan ikke overskrive et kendt runs række.
_FORAELDET_VAERN = (
    "WHERE ("
    " contextual_resolution_turns.run_id = excluded.run_id"
    " OR (excluded.run_started_at != ''"
    "     AND (contextual_resolution_turns.run_started_at = ''"
    "          OR excluded.run_started_at > contextual_resolution_turns.run_started_at))"
    ")"
)


def _session_findes(conn: sqlite3.Connection, session_id: str) -> bool:
    """Findes sessionen? Kun en ``chat_sessions``-række gælder som bevis for liv.

    Målt 26/12-2026: alle legitime sessionstyper har rækken — DM
    (``discord_sessions``), autonome runs (``visible_autonomous_run``) og
    recovery kører alle gennem ``create_chat_session``, og
    ``append_chat_message`` nægter at skrive til en session uden den
    («chat session not found»). De 66 legacy-sessioner i live-DB har beskeder
    uden række; de er alle fra april 2026 og kan ikke modtage nye beskeder, så
    de kan heller ikke få ny kontinuitet. En efterladt eller genoprettet besked
    (rewind/projektion skriver direkte i ``chat_messages``) må derfor IKKE gøre
    en slettet session levende igen. Kan tabellen ikke læses — fail-closed.
    """
    sid = str(session_id or "").strip()
    if not sid:
        return False
    try:
        return bool(
            conn.execute(
                "SELECT 1 FROM chat_sessions WHERE session_id = ?", (sid,)
            ).fetchone()
        )
    except sqlite3.OperationalError:  # tabellen findes ikke (isoleret DB) → fail-closed: nej
        return False


def _run_binding_status(
    conn: sqlite3.Connection,
    run_id: str,
    session_id: str,
    owner_user_id: str,
    workspace_name: str,
) -> str:
    """Klassificér run-bindingen gennem den delte kontrol i chat_message_write.

    «verified» / «contradictory» / «unverified» / «absent». Kun «verified» er
    autoritativ evidens; «unverified» (ukendt run, manglende skema, laasefejl)
    kan ikke modsiges, men maa ikke senere baere relationel evidens.
    """
    from core.services.chat_message_write import run_binding_status

    return run_binding_status(
        conn, run_id, session_id, owner_user_id, workspace_name
    )


def _run_binding_stemmer(
    conn: sqlite3.Connection,
    run_id: str,
    session_id: str,
    owner_user_id: str,
    workspace_name: str,
) -> bool:
    """Stemmer run-bindingen? Kun en MODSTRIDENDE binding afvises."""
    return (
        _run_binding_status(conn, run_id, session_id, owner_user_id, workspace_name)
        != "contradictory"
    )


def _upsert(
    *,
    session_id: str,
    message_id: str,
    run_id: str,
    owner_user_id: str,
    workspace_name: str,
    field: str,
    payload: list[dict[str, Any]],
    abstain: bool | None = None,
) -> bool:
    """Skriv ét felt for én tur.

    Værnet mod forældede samtidige writes er run-ordenen, ikke væguret: en
    forsinket retry fra et ældre run skriver senere (nyt ``updated_at``) men
    bærer et ældre ``run_started_at`` og bliver en no-op i stedet for at
    overskrive en nyere revision. Returnerer ``False`` når skrivningen blev
    afvist som forældet (rowcount 0) eller fejlede.
    """
    if field not in ("selected_json", "injected_json"):
        return False
    conn = _conn()
    if conn is None:
        return False
    body = json.dumps(list(payload or []), ensure_ascii=False)
    try:
        # Atomisk med purge: skrive-laasen tages FOER tombstone-kontrollen, saa
        # en samtidig purge ikke kan naa ind mellem kontrol og skrivning. Uden
        # transaktion genopretter INSERT-grenen rækken (målt 25/12-2026).
        conn.execute("BEGIN IMMEDIATE")
        try:
            if conn.execute(
                "SELECT 1 FROM contextual_resolution_tombstones WHERE session_id = ?",
                (session_id,),
            ).fetchone():
                conn.execute("ROLLBACK")
                return False
            # Tombstonen ryddes efter RETENTION_DAYS. Uden dette vaern ville en
            # forsinket skrivning kunne genoprette raekken EFTER udloebet.
            # Sessionen findes hvis den har en chat_sessions-raekke ELLER
            # beskeder i chat_messages (legacy-sessioner, maalt 66 i live-DB).
            # Kan det ikke afgoeres, er svaret nej — fail-closed.
            if not _session_findes(conn, session_id):
                conn.execute("ROLLBACK")
                return False
            # Run-bindingen maa stemme med den autoritative run-raekke. En
            # modstridende binding afvises; en uverificeret skrives med
            # markeringen «unverified», saa den ikke senere kan baere autoritativ
            # relationel evidens.
            binding = _run_binding_status(
                conn, run_id, session_id, owner_user_id, workspace_name
            )
            if binding == "contradictory":
                conn.execute("ROLLBACK")
                return False
            # En fejlet purge der endnu ikke er genforsøgt: sessionen er død for
            # skrivninger indtil genforsøget lykkes (ellers kunne en forsinket
            # skrivning genoprette rækken i mellemtiden).
            if conn.execute(
                "SELECT 1 FROM contextual_resolution_pending_purges "
                "WHERE session_id = ?",
                (session_id,),
            ).fetchone():
                conn.execute("ROLLBACK")
                return False
            now = _now_iso()
            started = _run_started_at(conn, run_id)
            if field == "selected_json":
                cur = conn.execute(
                    "INSERT INTO contextual_resolution_turns "
                    "(session_id, message_id, owner_user_id, workspace_name, run_id, "
                    " run_started_at, revision, selected_json, injected_json, abstain, "
                    " delivery, run_binding, created_at, updated_at) "
                    "VALUES (?,?,?,?,?,?,1,?,'[]',?,'selected',?,?,?) "
                    "ON CONFLICT(session_id, message_id) DO UPDATE SET "
                    " owner_user_id=excluded.owner_user_id, "
                    " workspace_name=excluded.workspace_name, "
                    " revision=contextual_resolution_turns.revision + "
                    "   CASE WHEN contextual_resolution_turns.run_id != excluded.run_id "
                    "        THEN 1 ELSE 0 END, "
                    " run_id=excluded.run_id, "
                    " run_binding=excluded.run_binding, "
                    " delivery=CASE WHEN contextual_resolution_turns.run_id "
                    "   != excluded.run_id THEN 'selected' "
                    "   ELSE contextual_resolution_turns.delivery END, "
                    " run_started_at=excluded.run_started_at, "
                    " selected_json=excluded.selected_json, "
                    " abstain=excluded.abstain, "
                    " updated_at=excluded.updated_at "
                    + _FORAELDET_VAERN,
                    (
                        session_id, message_id, owner_user_id, workspace_name, run_id,
                        started, body, 1 if abstain else 0, binding, now, now,
                    ),
                )
            else:
                cur = conn.execute(
                    "INSERT INTO contextual_resolution_turns "
                    "(session_id, message_id, owner_user_id, workspace_name, run_id, "
                    " run_started_at, revision, selected_json, injected_json, abstain, "
                    " delivery, run_binding, created_at, updated_at) "
                    "VALUES (?,?,?,?,?,?,1,'[]',?,0,'injected',?,?,?) "
                    "ON CONFLICT(session_id, message_id) DO UPDATE SET "
                    " owner_user_id=excluded.owner_user_id, "
                    " workspace_name=excluded.workspace_name, "
                    " revision=contextual_resolution_turns.revision + "
                    "   CASE WHEN contextual_resolution_turns.run_id != excluded.run_id "
                    "        THEN 1 ELSE 0 END, "
                    " run_id=excluded.run_id, "
                    " run_binding=excluded.run_binding, "
                    " run_started_at=excluded.run_started_at, "
                    " injected_json=excluded.injected_json, "
                    " delivery='injected', "
                    " updated_at=excluded.updated_at "
                    + _FORAELDET_VAERN,
                    (
                        session_id, message_id, owner_user_id, workspace_name, run_id,
                        started, body, binding, now, now,
                    ),
                )
            conn.execute("COMMIT")
            return bool(cur.rowcount)
        except Exception:
            try:
                conn.execute("ROLLBACK")
            except Exception:  # forbindelsen er død efter fejlen; den oprindelige fejl skal ud
                pass
            raise
    except Exception:
        logger.warning("continuity: kunne ikke gemme %s", field, exc_info=True)
        return False


def record_selection(
    *,
    session_id: str,
    message_id: str,
    run_id: str = "",
    selected: list[dict[str, Any]] | None = None,
    abstain: bool = False,
    owner_user_id: str | None = None,
    workspace_name: str | None = None,
) -> bool:
    """Registrér hvad resolveren VALGTE (før filtrering/budget)."""
    if not _flag_er_til():
        return False
    sid = str(session_id or "").strip()
    mid = str(message_id or "").strip()
    if not sid or not mid:
        return False
    owner, ws = _resolve_binding(owner_user_id, workspace_name)
    if not owner or not ws:
        return False
    return _upsert(
        session_id=sid,
        message_id=mid,
        run_id=str(run_id or ""),
        owner_user_id=owner,
        workspace_name=ws,
        field="selected_json",
        payload=list(selected or []),
        abstain=bool(abstain),
    )


def record_injection(
    *,
    session_id: str,
    message_id: str,
    run_id: str = "",
    injected: list[dict[str, Any]] | None = None,
    owner_user_id: str | None = None,
    workspace_name: str | None = None,
) -> bool:
    """Registrér hvad der FAKTISK blev injiceret i prompten — separat fra valget."""
    if not _flag_er_til():
        return False
    sid = str(session_id or "").strip()
    mid = str(message_id or "").strip()
    if not sid or not mid:
        return False
    owner, ws = _resolve_binding(owner_user_id, workspace_name)
    if not owner or not ws:
        return False
    return _upsert(
        session_id=sid,
        message_id=mid,
        run_id=str(run_id or ""),
        owner_user_id=owner,
        workspace_name=ws,
        field="injected_json",
        payload=list(injected or []),
    )


def record_outcome(
    *,
    session_id: str,
    message_id: str,
    run_id: str = "",
    state: str = DELIVERY_COMPLETED,
) -> bool:
    """Registrér leverancens udfald for den tur der blev persisteret.

    Kun rækken for det RUN der leverede opdateres: en forsinket afslutning fra
    et ældre run må ikke stemple en nyere leverance som fejlet. Idempotent:
    samme udfald to gange er en no-op der stadig svarer ``True``.
    """
    if state not in _OUTCOMES:
        return False
    if not _flag_er_til():
        return False
    sid = str(session_id or "").strip()
    mid = str(message_id or "").strip()
    if not sid or not mid:
        return False
    conn = _conn()
    if conn is None:
        return False
    try:
        cur = conn.execute(
            "UPDATE contextual_resolution_turns SET delivery = ?, updated_at = ? "
            "WHERE session_id = ? AND message_id = ? AND run_id = ?",
            (state, _now_iso(), sid, mid, str(run_id or "")),
        )
        return bool(cur.rowcount)
    except Exception:  # udfald er telemetri — fejl må ikke vælte turen
        logger.warning("continuity: kunne ikke gemme udfald", exc_info=True)
        return False


def record_run_outcome(run_id: str, *, status: str) -> bool:
    """Knyt run-livscyklussens afslutning til kontinuitetstabellen.

    Kaldt fra den ENESTE sti alle terminale run-stier konvergerer gennem
    (``_stemple_afslutning_synkront``) — ingen parallel livscyklus-mekanisme.

    Bruger den autoritative run-binding DIREKTE i ``contextual_resolution_turns``
    (kolonnen ``run_id``) i stedet for at rekonstruere ``message_id`` gennem
    ``chat_messages``: rækken ved allerede hvilket run der resolverede turen.

    Manglende binding (0 rækker) og tvetydig binding (>1 række med samme
    ``run_id``) → ``False`` (fail-closed, intet gæt, ingen række rørt).
    Ukendt run-status → ``False``.

    Terminale tilstande er stabile: samme udfald to gange er en idempotent
    no-op der svarer ``True``; et allerede afsluttet udfald overskrives ikke af
    en senere status. Recovery sker gennem et NYT run der overtager rækken.
    """
    rid = str(run_id or "").strip()
    if not rid:
        return False
    if not _flag_er_til():
        return False
    state = _RUN_STATUS_TIL_LEVERANCE.get(str(status or "").strip())
    if state is None:
        return False
    conn = _conn()
    if conn is None:
        return False
    try:
        conn.execute("BEGIN IMMEDIATE")
        try:
            rows = conn.execute(
                "SELECT session_id, message_id, delivery "
                "FROM contextual_resolution_turns WHERE run_id = ?",
                (rid,),
            ).fetchall()
            if len(rows) != 1:
                conn.execute("ROLLBACK")
                return False
            sid = str(rows[0][0] or "").strip()
            mid = str(rows[0][1] or "").strip()
            current = str(rows[0][2] or DELIVERY_SELECTED)
            if current == state:
                conn.execute("ROLLBACK")
                return True
            if current in _OUTCOMES:
                conn.execute("ROLLBACK")
                return False
            cur = conn.execute(
                "UPDATE contextual_resolution_turns SET delivery = ?, updated_at = ? "
                "WHERE session_id = ? AND message_id = ? AND run_id = ? "
                "AND delivery = ?",
                (state, _now_iso(), sid, mid, rid, current),
            )
            conn.execute("COMMIT")
            return bool(cur.rowcount)
        except Exception:
            try:
                conn.execute("ROLLBACK")
            except Exception:  # forbindelsen er død efter fejlen; den oprindelige fejl skal ud
                pass
            raise
    except Exception:  # udfald er telemetri — fejl må ikke vælte run-afslutningen
        logger.warning("continuity: kunne ikke gemme run-udfald", exc_info=True)
        return False


def prior_for(
    *,
    session_id: str,
    message_id: str,
    owner_user_id: str | None = None,
    workspace_name: str | None = None,
) -> PriorResolution | None:
    """Forrige TUR i samme (ejer, workspace, session) — aldrig samme besked.

    Returnerer kun autoritative runtime-thread-id'er. En tur hvis leverance
    fejlede eller blev opgivet bærer ikke kontinuitet videre. Fail-closed:
    ukendt binding, ingen tidligere tur eller læsefejl → ``None``.
    """
    if not _flag_er_til():
        return None
    sid = str(session_id or "").strip()
    mid = str(message_id or "").strip()
    if not sid or not mid:
        return None
    owner, ws = _resolve_binding(owner_user_id, workspace_name)
    if not owner or not ws:
        return None
    conn = _conn()
    if conn is None:
        return None
    try:
        pladsholdere = ", ".join("?" for _ in _IKKE_LEVERET)
        row = conn.execute(
            "SELECT message_id, run_id, revision, selected_json, injected_json, "
            "       abstain, delivery, run_binding "
            "FROM contextual_resolution_turns "
            "WHERE session_id = ? AND owner_user_id = ? AND workspace_name = ? "
            "  AND message_id != ? "
            f"  AND delivery NOT IN ({pladsholdere}) "
            "ORDER BY updated_at DESC, rowid DESC LIMIT 1",
            (sid, owner, ws, mid, *_IKKE_LEVERET),
        ).fetchone()
    except Exception:
        logger.warning("continuity: prior-opslag fejlede", exc_info=True)
        return None
    if not row:
        return None
    try:
        selected = json.loads(row[3] or "[]")
        injected = json.loads(row[4] or "[]")
    except Exception:  # korrupt JSON kan ikke baere kontinuitet — fail-closed
        return None
    delivery = str(row[6] or DELIVERY_SELECTED)
    injected_ids = _thread_ids_from(injected)
    selected_ids = _thread_ids_from(selected)
    if delivery == DELIVERY_INTERRUPTED:
        # Et afbrudt run maa kun baere evidens der FAKTISK naaede prompten: et
        # valg der aldrig blev injiceret er ikke leveret, og en afbrudt tur maa
        # derfor ikke viderefoere blot «selected».
        selected_ids = ()
        if not injected_ids:
            return None
    return PriorResolution(
        injected_thread_ids=injected_ids,
        selected_thread_ids=selected_ids,
        message_id=str(row[0] or ""),
        revision=int(row[2] or 0),
        abstained=bool(row[5]),
        run_binding=str(row[7] or ""),
    )


def get_turn(session_id: str, message_id: str) -> dict[str, Any] | None:
    """Rå række til diagnose/tests — ikke brugt af resolveren."""
    sid = str(session_id or "").strip()
    mid = str(message_id or "").strip()
    if not sid or not mid:
        return None
    conn = _conn()
    if conn is None:
        return None
    try:
        row = conn.execute(
            "SELECT owner_user_id, workspace_name, run_id, revision, selected_json, "
            "injected_json, abstain, created_at, updated_at, delivery, run_started_at "
            "FROM contextual_resolution_turns WHERE session_id = ? AND message_id = ?",
            (sid, mid),
        ).fetchone()
    except Exception:  # diagnose-opslag: laesefejl giver None
        return None
    if not row:
        return None
    return {
        "owner_user_id": row[0],
        "workspace_name": row[1],
        "run_id": row[2],
        "revision": int(row[3] or 0),
        "selected": json.loads(row[4] or "[]"),
        "injected": json.loads(row[5] or "[]"),
        "abstain": bool(row[6]),
        "created_at": row[7],
        "updated_at": row[8],
        "delivery": str(row[9] or DELIVERY_SELECTED),
        "run_started_at": str(row[10] or ""),
    }


def summary() -> dict[str, Any]:
    """Kompakt tilstand for hele tabellen — til Centralen og diagnose."""
    conn = _conn()
    if conn is None:
        return {"ok": False, "error": "ingen db-forbindelse", "turns": 0, "by_delivery": {}}
    try:
        rows = conn.execute(
            "SELECT delivery, COUNT(*) FROM contextual_resolution_turns GROUP BY delivery"
        ).fetchall()
        by_delivery = {str(r[0] or ""): int(r[1] or 0) for r in rows}
        total = sum(by_delivery.values())
        oldest, newest = conn.execute(
            "SELECT MIN(updated_at), MAX(updated_at) FROM contextual_resolution_turns"
        ).fetchone()
        return {
            "ok": True,
            "turns": total,
            "by_delivery": by_delivery,
            "oldest": str(oldest or ""),
            "newest": str(newest or ""),
        }
    except Exception as exc:
        logger.warning("continuity: summary fejlede", exc_info=True)
        return {"ok": False, "error": str(exc), "turns": 0, "by_delivery": {}}


def emit_observation() -> bool:
    """Send den kompakte tilstand til Centralen gennem den eksisterende observe-kanal.

    Ingen ny log, ingen ny tabel: ét observe-event pr. kald, samme form som
    infra_sense bruger. Fejler Centralen, er det ikke en fejl i kontinuiteten.
    """
    data = summary()
    if not data.get("ok"):
        return False
    try:
        from core.services.central_core import central

        central().observe(
            {
                "cluster": "memory",
                "nerve": "contextual_resolution_turns",
                "kind": "observe",
                "turns": data["turns"],
                "by_delivery": data["by_delivery"],
                "oldest": data.get("oldest") or "",
                "newest": data.get("newest") or "",
            }
        )
        return True
    except Exception:  # observerbarhed maa aldrig vaelte den kaldende sti
        logger.warning("continuity: Centralen-observerbarhed fejlede", exc_info=True)
        return False


# ---------------------------------------------------------------------------
# Retention, sletning og erasure (25/12-2026)
#
# Tabellen baerer ejer + workspace + session + besked og er dermed
# personhenfoerbar. Den skal kunne ryddes paa tre maader: pr. session (naar
# samtalen slettes), pr. ejer (GDPR Art. 17) og efter alder (retention).
# Ingen af dem maa vaere tavse: hver returnerer et PurgeResult der skelner
# fejl fra nul matchende raekker.
# ---------------------------------------------------------------------------

#: Hvor laenge en tur-registrering maa ligge. Kontinuitet raekker kun til
#: naeste tur; en maaned er rigeligt og holder tabellen kompakt.
RETENTION_DAYS = 30


def _session_owner(conn: sqlite3.Connection, session_id: str) -> str:
    """Ejer til tombstone-identitetsbinding — fra rækkerne, ellers chat_sessions."""
    try:
        rows = conn.execute(
            "SELECT DISTINCT owner_user_id FROM contextual_resolution_turns "
            "WHERE session_id = ? AND owner_user_id != ''",
            (session_id,),
        ).fetchall()
        if rows:
            return str(rows[0][0] or "")
    except Exception:  # ejer-opslag er et vaern — tom er fail-closed
        pass
    try:
        row = conn.execute(
            "SELECT owner_user_id FROM chat_sessions WHERE session_id = ?",
            (session_id,),
        ).fetchone()
        if row:
            return str(row[0] or "")
    except Exception:  # chat_sessions kan mangle i en isoleret DB
        pass
    return ""


#: Antal mislykkede genforsøg før sletningsforpligtelsen eskaleres til Centralen.
PENDING_ESCALATE_ATTEMPTS = 3


def _escalate_pending(session_id: str, attempts: int, error: str) -> None:
    """Eskalér en vedvarende fejlet sletning til Centralen (persistent incident).

    Genbruger den eksisterende incident-log (samme kanal som config_drift og
    central_watch). dedup=True bumper én åben incident i stedet for at
    oversvømme panelet. Kaster aldrig — eskalering må ikke vælte genforsøget.
    """
    try:
        from core.runtime.db_central_incidents import record_central_incident

        record_central_incident(
            cluster="memory",
            nerve="contextual_resolution_pending_purges",
            kind="purge_failed",
            severity="error",
            message=(
                f"Sletningsforpligtelse for session {str(session_id)[:24]} har "
                f"fejlet {int(attempts)} gange: {str(error or '')[:120]}"
            ),
            dedup=True,
        )
    except Exception:
        logger.warning("continuity: eskalering fejlede", exc_info=True)


def _escalate_registration_failure(session_id: str, error: str) -> None:
    """En fejlet registrering af genforsøget selv skal kunne ses udefra.

    Uden denne vej ville en sletning der fejler OG en kø der ikke kan skrives
    forsvinde i en loglinje — præcis det lager uden lifecycle som køen findes
    for at undgå. Samme incident-kanal som eskaleringen, dedup=True.
    """
    try:
        from core.runtime.db_central_incidents import record_central_incident

        record_central_incident(
            cluster="memory",
            nerve="contextual_resolution_pending_purges",
            kind="pending_registration_failed",
            severity="error",
            message=(
                f"Kunne ikke registrere genforsøg for session "
                f"{str(session_id)[:24]}: {str(error or '')[:120]}"
            ),
            dedup=True,
        )
    except Exception:
        logger.warning(
            "continuity: eskalering af registreringsfejl fejlede", exc_info=True
        )


_PENDING_VERSION = "session_id=? AND owner_user_id=? AND requested_at=? AND attempts=?"


def _record_pending(session_id: str, error: str, *, retry: tuple | None = None) -> None:
    """Notér en fejlet sessionsrydning saa den kan genforsøges."""
    conn = _conn(ensure=False)
    if conn is None:
        _escalate_registration_failure(session_id, "ingen db-forbindelse")
        return
    try:
        if retry is not None:
            # Et andet sweep eller en ejer-sletning kan have indfriet kravet
            # efter rollback. Undgå at genoprette det eller tælle en nyere fejl.
            cur = conn.execute(
                "UPDATE contextual_resolution_pending_purges SET attempts=attempts+1, "
                f"last_error=? WHERE {_PENDING_VERSION}", (str(error or "")[:200], *retry))
            if not cur.rowcount:
                return
        else:
            conn.execute(
                "INSERT INTO contextual_resolution_pending_purges "
                "(session_id, owner_user_id, requested_at, attempts, last_error) "
                "VALUES (?, ?, ?, 1, ?) ON CONFLICT(session_id) DO UPDATE SET "
                " attempts=contextual_resolution_pending_purges.attempts + 1, "
                " last_error=excluded.last_error",
                (session_id, _session_owner(conn, session_id), _now_iso(), str(error or "")[:200]),
            )
        row = conn.execute(
            "SELECT attempts FROM contextual_resolution_pending_purges "
            "WHERE session_id = ?",
            (session_id,),
        ).fetchone()
        attempts = int(row[0] or 0) if row else 0
        if attempts >= PENDING_ESCALATE_ATTEMPTS:
            _escalate_pending(session_id, attempts, error)
    except Exception as exc:
        logger.warning("continuity: kunne ikke notere fejlet purge", exc_info=True)
        _escalate_registration_failure(session_id, str(exc))


def _tabel_findes(conn: sqlite3.Connection, navn: str) -> bool:
    """En læsefejl skal nå kalderen, som skal skelne den fra en tom database."""
    return bool(conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name = ?", (navn,),
    ).fetchone())


def _purge(where: str, params: tuple[Any, ...], navn: str, *, retry: tuple | None = None) -> PurgeResult:
    conn = _conn(ensure=False)
    if conn is None:
        return PurgeResult(0, ok=False, error="ingen db-forbindelse")
    try:
        if not _tabel_findes(conn, "contextual_resolution_turns"):
            if retry is not None:
                return PurgeResult(0, ok=False, error="manglende kontinuitetstabel")
            return PurgeResult(0, ok=True)
        # Rækker, tombstone og kvittering står eller falder sammen.
        conn.execute("BEGIN IMMEDIATE")
        try:
            if navn == "purge_session" and params:
                if retry is not None and not conn.execute(
                    f"SELECT 1 FROM contextual_resolution_pending_purges WHERE {_PENDING_VERSION}",
                    retry,
                ).fetchone():
                    conn.execute("ROLLBACK")
                    return PurgeResult(superseded=True)
                owner = _session_owner(conn, str(params[0]))
            else:
                owner = ""
            cur = conn.execute(
                f"DELETE FROM contextual_resolution_turns WHERE {where}", params
            )
            deleted = int(cur.rowcount or 0)
            tombstone_deleted = 0
            # Tombstone ved sessionssletning: en forsinket skrivning fra et run
            # der stadig var i gang maa ikke genoprette rækken. Den baerer ejer
            # saa den kan ryddes ved erasure; den ryddes selv efter alder.
            if navn == "purge_session" and params and _tabel_findes(
                conn, "contextual_resolution_tombstones"
            ):
                written = conn.execute(
                    "INSERT INTO contextual_resolution_tombstones "
                    "(session_id, owner_user_id, deleted_at) VALUES (?, ?, ?) "
                    "ON CONFLICT(session_id) DO UPDATE SET "
                    " owner_user_id=excluded.owner_user_id, "
                    " deleted_at=excluded.deleted_at",
                    (str(params[0]), owner, _now_iso()),
                )
                if written.rowcount != 1:
                    raise sqlite3.IntegrityError("manglende tombstone ved rydning")
            elif navn == "purge_owner" and params:
                if _tabel_findes(conn, "contextual_resolution_tombstones"):
                    tcur = conn.execute(
                        "DELETE FROM contextual_resolution_tombstones "
                        "WHERE owner_user_id = ?",
                        (str(params[0]),),
                    )
                    tombstone_deleted = int(tcur.rowcount or 0)
                if _tabel_findes(conn, "contextual_resolution_pending_purges"):
                    conn.execute(
                        "DELETE FROM contextual_resolution_pending_purges "
                        "WHERE owner_user_id = ?",
                        (str(params[0]),),
                    )
            elif navn == "purge_expired" and params:
                if _tabel_findes(conn, "contextual_resolution_tombstones"):
                    tcur = conn.execute(
                        "DELETE FROM contextual_resolution_tombstones "
                        "WHERE deleted_at < ?",
                        params,
                    )
                    tombstone_deleted = int(tcur.rowcount or 0)
                # Genforsoegekoeen ryddes IKKE efter alder. En sletnings-
                # forpligtelse der forsvinder efter 30 dage uden gennemfoert
                # sletning efterlader data for evigt (maalt 25/12-2026).
                # Forpligtelsen er kompakt (session + ejer + forsoeg), bliver
                # til den lykkes, og eskaleres ved vedvarende fejl.
            if navn == "purge_session" and params:
                if conn.execute(
                    "SELECT 1 FROM contextual_resolution_turns WHERE session_id=? LIMIT 1", params
                ).fetchone():
                    raise sqlite3.IntegrityError("kontekstrækker tilbage efter rydning")
                if _tabel_findes(conn, "contextual_resolution_pending_purges"):
                    conn.execute("DELETE FROM contextual_resolution_pending_purges WHERE session_id=?", params)
                    if conn.execute(
                        "SELECT 1 FROM contextual_resolution_pending_purges WHERE session_id=?", params
                    ).fetchone():
                        raise sqlite3.IntegrityError("genforsøgspost tilbage efter rydning")
            conn.execute("COMMIT")
            return PurgeResult(deleted, ok=True, tombstones=tombstone_deleted)
        except Exception:
            try:
                conn.execute("ROLLBACK")
            except Exception:  # forbindelsen er død efter fejlen; den oprindelige fejl skal ud
                pass
            raise
    except Exception as exc:  # sletning kan fejle paa laas — ok=False er aerlig, ikke tavs succes
        logger.warning("continuity: %s fejlede", navn, exc_info=True)
        return PurgeResult(0, ok=False, error=str(exc))


def purge_session(session_id: str) -> PurgeResult:
    """Slet alle tur-registreringer for én session.

    Fejler rydningen, noteres den i genforsøgskøen; posten fjernes først når
    rydningen faktisk lykkes. Indtil da afviser ``_upsert`` skrivninger til
    sessionen. ``retry_pending_purges`` (kaldt af retention-sweepen) er den
    dokumenterede vej tilbage.
    """
    sid = str(session_id or "").strip()
    if not sid:
        return PurgeResult(0, ok=False, error="tom session_id")
    res = _purge("session_id = ?", (sid,), "purge_session")
    if not res.ok:
        _record_pending(sid, res.error)
    return res


def purge_owner(owner_user_id: str) -> PurgeResult:
    """Slet alle tur-registreringer for én ejer (GDPR Art. 17).

    Rydder ogsaa ejerens tombstones og genforsøgsposter — identitetsbindingen
    (owner_user_id) goer at tombstonen ikke bliver et permanent lager.
    """
    uid = str(owner_user_id or "").strip()
    if not uid:
        return PurgeResult(0, ok=False, error="tom owner_user_id")
    return _purge("owner_user_id = ?", (uid,), "purge_owner")


def purge_expired(*, days: int = RETENTION_DAYS, now: str | None = None) -> PurgeResult:
    """Slet tur-registreringer ældre end ``days`` — og tombstones efter alder.

    Tombstone-retention bruger samme horisont: en tombstone skal kun leve saa
    laenge en forsinket skrivning kan naa frem, og den maa ikke blive et
    permanent lager.
    """
    try:
        cutoff = (
            datetime.fromisoformat(now) if now else datetime.now(timezone.utc)
        ) - timedelta(days=max(1, int(days)))
    except Exception as exc:  # ugyldigt now-argument er en fejl, ikke nul rækker
        return PurgeResult(0, ok=False, error=str(exc))
    return _purge("updated_at < ?", (cutoff.isoformat(),), "purge_expired")


def retry_pending_purges() -> dict[str, Any]:
    """Genforsøg sessionsrydninger der fejlede (dokumenteret vej tilbage).

    Kaldt fra den daglige retention-sweep. En fejlet purge efterlader en post i
    ``contextual_resolution_pending_purges``; posten fjernes først når rydningen
    faktisk lykkes. Indtil da afviser ``_upsert`` skrivninger til sessionen, saa
    en forsinket skrivning ikke genopretter rækken i mellemtiden.
    """
    conn = _conn(ensure=False)
    if conn is None:
        return {"ok": False, "error": "ingen db-forbindelse", "retried": 0, "succeeded": 0}
    try:
        if not _tabel_findes(conn, "contextual_resolution_pending_purges"):
            # En installation uden kontinuitet har ingen kø og skal ikke oprette en.
            if not _tabel_findes(conn, "contextual_resolution_turns"):
                return {"ok": True, "retried": 0, "succeeded": 0}
            raise sqlite3.OperationalError("manglende genforsøgskø")
        rows = conn.execute(
            "SELECT session_id,owner_user_id,requested_at,attempts FROM contextual_resolution_pending_purges"
        ).fetchall()
    except Exception as exc:  # En ulæselig kø kan ikke rapporteres som tom.
        return {"ok": False, "error": str(exc), "retried": 0, "succeeded": 0}
    succeeded = failed = 0
    for row in rows:
        sid = row[0]
        if not sid or not sid.strip():
            failed += 1
            continue
        res = _purge("session_id = ?", (sid,), "purge_session", retry=tuple(row))
        if res.superseded:
            continue
        if res.ok:
            succeeded += 1
        else:
            failed += 1
            _record_pending(sid, res.error, retry=tuple(row))
    result = {"ok": not failed, "retried": succeeded + failed, "succeeded": succeeded}
    if failed:
        result.update(failed=failed, error="ufuldstændig sessionsrydning")
    return result
