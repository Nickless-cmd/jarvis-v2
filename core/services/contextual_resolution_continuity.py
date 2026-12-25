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
DELIVERY_ABANDONED = "abandoned"
_OUTCOMES = (DELIVERY_COMPLETED, DELIVERY_FAILED, DELIVERY_ABANDONED)
#: En relation der aldrig blev leveret må ikke bære kontinuitet videre.
_IKKE_LEVERET = (DELIVERY_FAILED, DELIVERY_ABANDONED)


@dataclass(frozen=True)
class PurgeResult:
    """Resultatet af en rydning — skelner fejl fra nul matchende rækker.

    ``deleted=0`` med ``ok=True`` betyder «intet matchede» (en gyldig
    konstatering). ``deleted=0`` med ``ok=False`` betyder «sletningen kunne
    ikke udføres». Begge giver samme tal, og derfor må tallet ikke være det
    eneste svar.
    """

    deleted: int = 0
    ok: bool = True
    error: str = ""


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
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_cr_turns_session "
        "ON contextual_resolution_turns(session_id, updated_at)"
    )


def _conn() -> sqlite3.Connection | None:
    """Frisk forbindelse pr. kald — aldrig den delte pool-forbindelse.

    Målt 25/12-2026: ``db_core.connect()`` returnerer ÉN thread-local
    forbindelse. To tråde der skriver samtidig på den samme forbindelse giver
    ``SystemError: error return without exception set`` fra sqlite3 og tabte
    skrivninger. Kontinuitet er en lille, kold skrivning pr. tur — en frisk
    forbindelse pr. kald koster intet på hot-path og gør samtidige writes
    sikre.
    """
    try:
        from core.runtime import db_core

        conn = sqlite3.connect(str(db_core.DB_PATH), timeout=5.0)
        conn.isolation_level = None  # autocommit: hver execute committer selv
        key = str(db_core.DB_PATH)
        if key not in _ENSURED:
            ensure_tables(conn)
            _ENSURED.add(key)
        return conn
    except Exception:
        logger.warning("continuity: kunne ikke åbne DB", exc_info=True)
        return None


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
    now = _now_iso()
    started = _run_started_at(conn, run_id)
    body = json.dumps(list(payload or []), ensure_ascii=False)
    try:
        if field == "selected_json":
            cur = conn.execute(
                "INSERT INTO contextual_resolution_turns "
                "(session_id, message_id, owner_user_id, workspace_name, run_id, "
                " run_started_at, revision, selected_json, injected_json, abstain, "
                " delivery, created_at, updated_at) "
                "VALUES (?,?,?,?,?,?,1,?,'[]',?,'selected',?,?) "
                "ON CONFLICT(session_id, message_id) DO UPDATE SET "
                " owner_user_id=excluded.owner_user_id, "
                " workspace_name=excluded.workspace_name, "
                " revision=contextual_resolution_turns.revision + "
                "   CASE WHEN contextual_resolution_turns.run_id != excluded.run_id "
                "        THEN 1 ELSE 0 END, "
                " run_id=excluded.run_id, "
                " run_started_at=excluded.run_started_at, "
                " selected_json=excluded.selected_json, "
                " abstain=excluded.abstain, "
                " updated_at=excluded.updated_at "
                + _FORAELDET_VAERN,
                (
                    session_id, message_id, owner_user_id, workspace_name, run_id,
                    started, body, 1 if abstain else 0, now, now,
                ),
            )
        else:
            cur = conn.execute(
                "INSERT INTO contextual_resolution_turns "
                "(session_id, message_id, owner_user_id, workspace_name, run_id, "
                " run_started_at, revision, selected_json, injected_json, abstain, "
                " delivery, created_at, updated_at) "
                "VALUES (?,?,?,?,?,?,1,'[]',?,0,'injected',?,?) "
                "ON CONFLICT(session_id, message_id) DO UPDATE SET "
                " owner_user_id=excluded.owner_user_id, "
                " workspace_name=excluded.workspace_name, "
                " revision=contextual_resolution_turns.revision + "
                "   CASE WHEN contextual_resolution_turns.run_id != excluded.run_id "
                "        THEN 1 ELSE 0 END, "
                " run_id=excluded.run_id, "
                " run_started_at=excluded.run_started_at, "
                " injected_json=excluded.injected_json, "
                " delivery='injected', "
                " updated_at=excluded.updated_at "
                + _FORAELDET_VAERN,
                (
                    session_id, message_id, owner_user_id, workspace_name, run_id,
                    started, body, now, now,
                ),
            )
        return bool(cur.rowcount)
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
    et ældre run må ikke stemple en nyere leverance som fejlet.
    """
    if state not in _OUTCOMES:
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
        row = conn.execute(
            "SELECT message_id, run_id, revision, selected_json, injected_json, "
            "       abstain, delivery "
            "FROM contextual_resolution_turns "
            "WHERE session_id = ? AND owner_user_id = ? AND workspace_name = ? "
            "  AND message_id != ? "
            "  AND delivery NOT IN (?, ?) "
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
    return PriorResolution(
        injected_thread_ids=_thread_ids_from(injected),
        selected_thread_ids=_thread_ids_from(selected),
        message_id=str(row[0] or ""),
        revision=int(row[2] or 0),
        abstained=bool(row[5]),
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


def _purge(where: str, params: tuple[Any, ...], navn: str) -> PurgeResult:
    conn = _conn()
    if conn is None:
        return PurgeResult(0, ok=False, error="ingen db-forbindelse")
    try:
        cur = conn.execute(
            f"DELETE FROM contextual_resolution_turns WHERE {where}", params
        )
        return PurgeResult(int(cur.rowcount or 0), ok=True)
    except Exception as exc:  # sletning kan fejle paa laas — ok=False er aerlig, ikke tavs succes
        logger.warning("continuity: %s fejlede", navn, exc_info=True)
        return PurgeResult(0, ok=False, error=str(exc))


def purge_session(session_id: str) -> PurgeResult:
    """Slet alle tur-registreringer for én session."""
    sid = str(session_id or "").strip()
    if not sid:
        return PurgeResult(0, ok=False, error="tom session_id")
    return _purge("session_id = ?", (sid,), "purge_session")


def purge_owner(owner_user_id: str) -> PurgeResult:
    """Slet alle tur-registreringer for én ejer (GDPR Art. 17)."""
    uid = str(owner_user_id or "").strip()
    if not uid:
        return PurgeResult(0, ok=False, error="tom owner_user_id")
    return _purge("owner_user_id = ?", (uid,), "purge_owner")


def purge_expired(*, days: int = RETENTION_DAYS, now: str | None = None) -> PurgeResult:
    """Slet tur-registreringer ældre end ``days``."""
    try:
        cutoff = (
            datetime.fromisoformat(now) if now else datetime.now(timezone.utc)
        ) - timedelta(days=max(1, int(days)))
    except Exception as exc:  # ugyldigt now-argument er en fejl, ikke nul rækker
        return PurgeResult(0, ok=False, error=str(exc))
    return _purge("updated_at < ?", (cutoff.isoformat(),), "purge_expired")
