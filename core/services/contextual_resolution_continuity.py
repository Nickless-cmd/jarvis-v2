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
"""
from __future__ import annotations

import json
import logging
import sqlite3
from datetime import datetime, timezone
from typing import Any

from core.services.contextual_resolution import PriorResolution

logger = logging.getLogger(__name__)

_ENSURED: set[str] = set()
_THREAD_PREFIX = "thr-"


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
            revision INTEGER NOT NULL DEFAULT 1,
            selected_json TEXT NOT NULL DEFAULT '[]',
            injected_json TEXT NOT NULL DEFAULT '[]',
            abstain INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            PRIMARY KEY (session_id, message_id)
        )
        """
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
            conn.commit()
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
    if field not in ("selected_json", "injected_json"):
        return False
    conn = _conn()
    if conn is None:
        return False
    now = _now_iso()
    body = json.dumps(list(payload or []), ensure_ascii=False)
    try:
        if field == "selected_json":
            conn.execute(
                "INSERT INTO contextual_resolution_turns "
                "(session_id, message_id, owner_user_id, workspace_name, run_id, "
                " revision, selected_json, injected_json, abstain, created_at, updated_at) "
                "VALUES (?,?,?,?,?,1,?,'[]',?,?,?) "
                "ON CONFLICT(session_id, message_id) DO UPDATE SET "
                " owner_user_id=excluded.owner_user_id, "
                " workspace_name=excluded.workspace_name, "
                " revision=contextual_resolution_turns.revision + "
                "   CASE WHEN contextual_resolution_turns.run_id != excluded.run_id "
                "        THEN 1 ELSE 0 END, "
                " run_id=excluded.run_id, "
                " selected_json=excluded.selected_json, "
                " abstain=excluded.abstain, "
                " updated_at=excluded.updated_at",
                (
                    session_id, message_id, owner_user_id, workspace_name, run_id,
                    body, 1 if abstain else 0, now, now,
                ),
            )
        else:
            conn.execute(
                "INSERT INTO contextual_resolution_turns "
                "(session_id, message_id, owner_user_id, workspace_name, run_id, "
                " revision, selected_json, injected_json, abstain, created_at, updated_at) "
                "VALUES (?,?,?,?,?,1,'[]',?,0,?,?) "
                "ON CONFLICT(session_id, message_id) DO UPDATE SET "
                " owner_user_id=excluded.owner_user_id, "
                " workspace_name=excluded.workspace_name, "
                " revision=contextual_resolution_turns.revision + "
                "   CASE WHEN contextual_resolution_turns.run_id != excluded.run_id "
                "        THEN 1 ELSE 0 END, "
                " run_id=excluded.run_id, "
                " injected_json=excluded.injected_json, "
                " updated_at=excluded.updated_at",
                (
                    session_id, message_id, owner_user_id, workspace_name, run_id,
                    body, now, now,
                ),
            )
        return True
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


def prior_for(
    *,
    session_id: str,
    message_id: str,
    owner_user_id: str | None = None,
    workspace_name: str | None = None,
) -> PriorResolution | None:
    """Forrige TUR i samme (ejer, workspace, session) — aldrig samme besked.

    Returnerer kun autoritative runtime-thread-id'er. Fail-closed: ukendt
    binding, ingen tidligere tur eller læsefejl → ``None``.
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
            "SELECT message_id, run_id, revision, selected_json, injected_json, abstain "
            "FROM contextual_resolution_turns "
            "WHERE session_id = ? AND owner_user_id = ? AND workspace_name = ? "
            "  AND message_id != ? "
            "ORDER BY updated_at DESC, rowid DESC LIMIT 1",
            (sid, owner, ws, mid),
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
            "injected_json, abstain, created_at, updated_at "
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
    }


# ---------------------------------------------------------------------------
# Retention, sletning og erasure (25/12-2026)
#
# Tabellen baerer ejer + workspace + session + besked og er dermed
# personhenfoerbar. Den skal kunne ryddes paa tre maader: pr. session (naar
# samtalen slettes), pr. ejer (GDPR Art. 17) og efter alder (retention).
# Ingen af dem maa vaere tavse: hver returnerer antal slettede raekker.
# ---------------------------------------------------------------------------

#: Hvor laenge en tur-registrering maa ligge. Kontinuitet raekker kun til
#: naeste tur; en maaned er rigeligt og holder tabellen kompakt.
RETENTION_DAYS = 30


def purge_session(session_id: str) -> int:
    """Slet alle tur-registreringer for én session. 0 ved ukendt/fejl."""
    sid = str(session_id or "").strip()
    if not sid:
        return 0
    conn = _conn()
    if conn is None:
        return 0
    try:
        cur = conn.execute(
            "DELETE FROM contextual_resolution_turns WHERE session_id = ?", (sid,)
        )
        conn.commit()
        return int(cur.rowcount or 0)
    except Exception:  # sletning kan fejle paa laas — 0 er aerlig, ikke tavs succes
        logger.warning("continuity: purge_session fejlede", exc_info=True)
        return 0


def purge_owner(owner_user_id: str) -> int:
    """Slet alle tur-registreringer for én ejer (GDPR Art. 17)."""
    uid = str(owner_user_id or "").strip()
    if not uid:
        return 0
    conn = _conn()
    if conn is None:
        return 0
    try:
        cur = conn.execute(
            "DELETE FROM contextual_resolution_turns WHERE owner_user_id = ?", (uid,)
        )
        conn.commit()
        return int(cur.rowcount or 0)
    except Exception:  # erasure kan fejle paa laas — 0 er aerlig, ikke tavs succes
        logger.warning("continuity: purge_owner fejlede", exc_info=True)
        return 0


def purge_expired(*, days: int = RETENTION_DAYS, now: str | None = None) -> int:
    """Slet tur-registreringer aeldre end ``days``. Returnerer antal slettede."""
    conn = _conn()
    if conn is None:
        return 0
    try:
        from datetime import datetime, timedelta, timezone

        cutoff = (
            datetime.fromisoformat(now)
            if now
            else datetime.now(timezone.utc)
        ) - timedelta(days=max(1, int(days)))
        cur = conn.execute(
            "DELETE FROM contextual_resolution_turns WHERE updated_at < ?",
            (cutoff.isoformat(),),
        )
        conn.commit()
        return int(cur.rowcount or 0)
    except Exception:  # retention kan fejle paa laas — 0 er aerlig, ikke tavs succes
        logger.warning("continuity: purge_expired fejlede", exc_info=True)
        return 0
