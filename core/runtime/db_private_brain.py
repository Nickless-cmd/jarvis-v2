"""Private brain records — Jarvis' EGNE private lag (private-carry-erindringer med
salience-decay, domæner og lifecycle-status).

Udskilt fra db.py (Boy Scout-reglen, 2026-06-15) — én naturlig sammenhængende
enhed: tabel-DDL + insert/list/get/status/salience/decay + row→dict-helper.
Re-eksporteres fra db.py for bagudkompat (mange daemons bruger
`from core.runtime.db import insert_private_brain_record` osv.).

#154: per-bruger-scope — insert stamper scope_uid(); list/get/get_salient
filtrerer user_id (et medlem ser ikke Jarvis'/owners private lag). Decay +
status/salience-update er bevidst uscopet (intern housekeeping pr. record_id).
"""
from __future__ import annotations

import json
import logging
import re
import sqlite3
from datetime import UTC, datetime
from typing import Any

from core.runtime.db_core import connect, _install_ensure_once_cache_for

logger = logging.getLogger(__name__)


def _ensure_private_brain_records_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS private_brain_records (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            record_id TEXT NOT NULL UNIQUE,
            record_type TEXT NOT NULL DEFAULT 'private-carry',
            layer TEXT NOT NULL DEFAULT 'private_brain',
            session_id TEXT NOT NULL DEFAULT '',
            run_id TEXT NOT NULL DEFAULT '',
            focus TEXT NOT NULL DEFAULT '',
            summary TEXT NOT NULL DEFAULT '',
            detail TEXT NOT NULL DEFAULT '',
            source_signals TEXT NOT NULL DEFAULT '',
            confidence TEXT NOT NULL DEFAULT 'medium',
            status TEXT NOT NULL DEFAULT 'active',
            salience REAL NOT NULL DEFAULT 1.0,
            domain TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            user_id TEXT
        )
        """
    )
    # Idempotente kolonne-tilføjelser for eksisterende tabeller.
    #
    # Skemaet læses FØRST. SQLite har ingen «ADD COLUMN IF NOT EXISTS», så et
    # blindt ALTER kaster «duplicate column name» hver gang kolonnen findes.
    # Målt 27/11-2026: funktionen kaldes fra 11 steder i denne fil, og det gav
    # 130 WARNING-linjer på fire minutter — støj der skjuler de ægte fejl i
    # journalen. Værre: en LÅST eller korrupt DB gav præcis samme udfald som
    # «kolonnen findes», så de to tilstande kunne ikke skelnes.
    _kolonner = {str(r[1]) for r in conn.execute("PRAGMA table_info(private_brain_records)")}
    if "salience" not in _kolonner:
        conn.execute(
            "ALTER TABLE private_brain_records ADD COLUMN salience REAL NOT NULL DEFAULT 1.0"
        )
    if "domain" not in _kolonner:
        conn.execute(
            "ALTER TABLE private_brain_records ADD COLUMN domain TEXT NOT NULL DEFAULT ''"
        )
    conn.commit()
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_private_brain_records_status "
        "ON private_brain_records(status, id DESC)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_private_brain_records_session "
        "ON private_brain_records(session_id, id DESC)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_private_brain_records_type "
        "ON private_brain_records(record_type, id DESC)"
    )
    # All links, including archived or ownerless rows, count in the prompt's
    # run-owner proof. Older databases may still need the user_id migration.
    if {"run_id", "user_id"} <= _kolonner:
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_private_brain_records_run_owner "
            "ON private_brain_records(run_id, user_id)"
        )
    # PARTIAL + COVERING, målt 13/10-2026: semantic_indexer's sweeper kalder
    # backfill_all() hvert 5. minut (288x/døgn), og dens id-query
    #   SELECT record_id FROM private_brain_records
    #    WHERE status NOT IN ('released','archived','superseded','deleted')
    #    ORDER BY created_at DESC
    # ramte en FULD SCAN + TEMP B-TREE: 204.210 rækker gennemlæst for at bruge ~17.000.
    # 92% af tabellen er released/archived og filtreres væk EFTER læsning.
    # Partial-vilkåret spejler queryens WHERE, så indekset kun bærer de aktive rækker
    # (1,1 MB mod tabellens 130 MB). record_id er med, så planen bliver covering og
    # tabelopslaget forsvinder helt. Målt: 0,06 s -> 0,00 s.
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_private_brain_records_active_created "
        "ON private_brain_records(created_at DESC, record_id) "
        "WHERE status NOT IN ('released','archived','superseded','deleted')"
    )


def _private_brain_record_from_row(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    return {
        "record_id": d.get("record_id", ""),
        "record_type": d.get("record_type", ""),
        "layer": d.get("layer", ""),
        "session_id": d.get("session_id", ""),
        "run_id": d.get("run_id", ""),
        "focus": d.get("focus", ""),
        "summary": d.get("summary", ""),
        "detail": d.get("detail", ""),
        "source_signals": d.get("source_signals", ""),
        "confidence": d.get("confidence", ""),
        "status": d.get("status", "active"),
        "salience": float(d.get("salience") or 1.0),
        "domain": d.get("domain", ""),
        "created_at": d.get("created_at", ""),
        "updated_at": d.get("updated_at", ""),
    }


# Boilerplate-gate (Bjørn 18. aug 2026) — på DB-INSERTET, det ENE choke-point alle
# skrive-stier passerer (_try_private OG de ~10 daemons der kalder direkte). ~39% af
# private_brain-records var nul-informations skabelon/telemetri: den største type
# (inner-note-carry) var brugerens chatbesked + to KONSTANTE sætninger — teksten fandtes
# allerede i chat-historikken. De fortyndede arkivet 10:1 og pressede livscyklussen så
# ægte førstepersons-materiale blev sluppet efter samme regel. Konservativ, nul-false-
# positive-signatur: konstant detail-streng + faste summary-mønstre. Se INNER_LIFE_AUDIT.md #3.
# KUN de to beviseligt-redundante signaler (konservativt, 18. aug 2026): inner-note-carry
# (konstant detail-streng, 31.5k — brugerens chatbesked, teksten findes i chat-historikken)
# og state-snapshot-carry ("I notice things feel steadier around X", 9.7k — ren telemetri).
# ~85% af boilerplate'en, nul tvetydighed. Bevidst UDELADT: "Idle consolidation settled"
# (bærer åben-løkke-indhold i focus) og "pressures tracked" — de kan indeholde signal.
_BOILERPLATE_DETAILS = frozenset({
    "A private inner note may return as bounded reflection when grounded in visible work.",
})
_BOILERPLATE_SUMMARY_PREFIXES = (
    "I notice a quiet inner thread around",
    "I notice things feel steadier around",
)
_BOILERPLATE_EXACT_SUMMARIES = frozenset({
    "I notice patterns appearing to carry forward.",
})
_DIARY_TEMPLATE_SUMMARY_RE = re.compile(
    r"^(?:Something around|A pattern around|A thread around|A trace around|Key moments around)\s+"
    r"(?P<focus>.+?)\s+"
    r"(?:appears? to be (?:easing out of active weight|releasing its hold|releasing or softening|releasing|fading from active view|loosening its grip|settling into place|taking shape|shaping direction)|seems less tightly held now)\.$"
)
_DIARY_MACHINE_ID_RE = re.compile(
    r"^(?:"
    r"(?:visible|autonomous|heartbeat|hb|run|session|distill|brief|wit|met|rel|snc|srr|pb|asg|agent|web|discord|telegram|cli)"
    r"[-_](?:[a-f0-9]{5,}[a-z0-9_-]*|[0-9]+[a-z0-9_-]*)"
    r"|[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}"
    r"|[a-f0-9]{8,}"
    r"|\d{4}-\d{2}-\d{2}"
    r")$",
    re.IGNORECASE,
)
_DIARY_EMPTY_FOCUSES = frozenset({"this area", "none", "no-session", "general-pattern"})


def _is_boilerplate_carry(summary: str, detail: str) -> bool:
    """True hvis en record er ren skabelon uden informationsindhold ud over det der allerede
    findes i chat-historikken. Konservativ: rammer kun kendte, beviseligt-redundante mønstre
    (inner-note-detail, state-snapshot-skabelon og nul-info diary-skabelon med run-id/tomt fokus),
    så varieret førstepersons-materiale og fokus-bærende diary-carries aldrig rammes."""
    s = (summary or "").strip()
    d = (detail or "").strip()
    if d and d in _BOILERPLATE_DETAILS:
        return True
    if any(s.startswith(p) for p in _BOILERPLATE_SUMMARY_PREFIXES):
        return True
    if s in _BOILERPLATE_EXACT_SUMMARIES:
        return True
    m = _DIARY_TEMPLATE_SUMMARY_RE.match(s)
    if m:
        focus = m.group("focus").strip()
        if focus.lower() in _DIARY_EMPTY_FOCUSES or _DIARY_MACHINE_ID_RE.match(focus):
            return True
    return False


def insert_private_brain_record(
    *,
    record_id: str,
    record_type: str,
    layer: str,
    session_id: str,
    run_id: str,
    focus: str,
    summary: str,
    detail: str,
    source_signals: str,
    confidence: str,
    created_at: str,
    domain: str = "",
) -> dict[str, Any]:
    from core.services.user_scope import scope_uid
    # Skriveside-kvalitetsgate: dropp nul-informations skabelon/telemetri FØR skrivning,
    # så de hverken fortynder arkivet eller presser den alders-baserede livscyklus.
    if _is_boilerplate_carry(summary, detail):
        return {}
    with connect() as conn:
        _ensure_private_brain_records_table(conn)
        conn.execute(
            """
            INSERT OR IGNORE INTO private_brain_records
                (record_id, record_type, layer, session_id, run_id,
                 focus, summary, detail, source_signals, confidence,
                 status, domain, created_at, updated_at, user_id)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'active', ?, ?, ?, ?)
            """,
            (
                record_id, record_type, layer, session_id, run_id,
                focus, summary, detail, source_signals, confidence,
                domain, created_at, created_at, scope_uid() or None,
            ),
        )
        conn.commit()
    return get_private_brain_record(record_id) or {}


def list_private_brain_records(
    *,
    limit: int = 20,
    session_id: str | None = None,
    status: str | None = None,
    record_type: str | None = None,
    exclude_record_types: tuple[str, ...] = (),
    _dream_surface: bool = False,
) -> list[dict[str, Any]]:
    from core.services.user_scope import scope_uid
    with connect() as conn:
        _ensure_private_brain_records_table(conn)
        clauses = []
        params: list[object] = []
        _uid = scope_uid()
        if _uid:
            clauses.append("user_id = ?")  # #154: kun egne private-brain-rækker
            params.append(_uid)
        if session_id:
            clauses.append("session_id = ?")
            params.append(session_id)
        if status:
            clauses.append("status = ?")
            params.append(status)
        if record_type:
            clauses.append("record_type = ?")
            params.append(record_type)
        if exclude_record_types:
            placeholders = ", ".join("?" for _ in exclude_record_types)
            clauses.append(f"(record_type IS NULL OR record_type NOT IN ({placeholders}))")
            params.extend(exclude_record_types)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        if _dream_surface and record_type == "dream" and 0 < limit <= 200:
            # Keep the exact scoped query and order. The read-only surface
            # consumes five text fields. Do not retain dreams between reads.
            try:
                packed = conn.execute(
                    "SELECT json_group_array(json_object('record_id',record_id,"
                    "'source_signals',source_signals,'domain',domain,'detail',detail,"
                    "'created_at',created_at)) FROM ("
                    "SELECT record_id,source_signals,domain,detail,created_at "
                    f"FROM private_brain_records {where} ORDER BY id DESC LIMIT ?)",
                    (*params, limit),
                ).fetchone()[0]
                return json.loads(packed)
            except (sqlite3.Error, ValueError, TypeError):
                pass  # Fall through to the regular read on older SQLite or binary rows.
        rows = conn.execute(
            f"SELECT * FROM private_brain_records {where} ORDER BY id DESC LIMIT ?",
            (*params, limit),
        ).fetchall()
    return [_private_brain_record_from_row(row) for row in rows]


def list_private_brain_records_older_than(
    *,
    status: str,
    older_than_iso: str,
    limit: int = 200,
    max_salience: float | None = None,
) -> list[dict[str, Any]]:
    """Records i ``status`` med ``created_at < older_than_iso``, ÆLDSTE først.

    Til alders-baseret lifecycle-nedtrapning (Bjørn 18. aug 2026): erstatter FIFO-position
    med faktisk modenhed. ``max_salience``: hvis sat, KUN records med ``salience <`` denne —
    så brugte/vigtige records (høj salience via memory_breathing) holdes tilbage i status.
    Auto-scopet til scope_uid() (#154), som resten af laget.
    """
    from core.services.user_scope import scope_uid
    with connect() as conn:
        _ensure_private_brain_records_table(conn)
        clauses = ["status = ?", "created_at < ?"]
        params: list[object] = [status, older_than_iso]
        _uid = scope_uid()
        if _uid:
            clauses.append("user_id = ?")
            params.append(_uid)
        if max_salience is not None:
            clauses.append("salience < ?")
            params.append(float(max_salience))
        where = "WHERE " + " AND ".join(clauses)
        rows = conn.execute(
            f"SELECT * FROM private_brain_records {where} ORDER BY id ASC LIMIT ?",
            (*params, int(limit)),
        ).fetchall()
    return [_private_brain_record_from_row(row) for row in rows]


def search_private_brain_records(
    query: str,
    *,
    limit: int = 60,
    exclude_status: str = "released",
) -> list[dict[str, Any]]:
    """Tekst-søgning (LIKE) over HELE private_brain_records — focus/summary/detail.

    Til recall (memory_recall_engine._gather_private_brain). Auto-scopet til
    scope_uid() (#154 — et medlem ser ikke owners private lag). Matcher records der
    indeholder MINDST ét signifikant query-ord (>3 tegn). Ekskluderer 'released'
    (bevidst glemte records genoplives ikke). Recency-orden; kalderen re-scorer.

    NB: LIKE-scan uden indeks. For en stor tabel (~92k) er FTS5 den rigtige
    perf-optimering hvis recall-latency bliver et problem.
    """
    from core.services.user_scope import scope_uid
    words = [w for w in query.lower().split() if len(w) > 3][:8]
    if not words:
        return []
    clauses: list[str] = []
    params: list[object] = []
    _uid = scope_uid()
    if _uid:
        clauses.append("user_id = ?")
        params.append(_uid)
    if exclude_status:
        clauses.append("status != ?")
        params.append(exclude_status)
    word_or: list[str] = []
    for w in words:
        like = f"%{w}%"
        word_or.append(
            "(LOWER(focus) LIKE ? OR LOWER(summary) LIKE ? OR LOWER(detail) LIKE ?)"
        )
        params.extend([like, like, like])
    clauses.append("(" + " OR ".join(word_or) + ")")
    where = "WHERE " + " AND ".join(clauses)
    with connect() as conn:
        _ensure_private_brain_records_table(conn)
        rows = conn.execute(
            f"SELECT * FROM private_brain_records {where} ORDER BY id DESC LIMIT ?",
            (*params, limit),
        ).fetchall()
    return [_private_brain_record_from_row(row) for row in rows]


def update_private_brain_record_status(
    record_id: str,
    *,
    status: str,
    updated_at: str,
) -> dict[str, Any] | None:
    """Lifecycle-overgang (active|settling|fading|released). Non-destruktiv."""
    with connect() as conn:
        _ensure_private_brain_records_table(conn)
        conn.execute(
            "UPDATE private_brain_records SET status = ?, updated_at = ? WHERE record_id = ?",
            (status, updated_at, record_id),
        )
        conn.commit()
    return get_private_brain_record(record_id)


def get_private_brain_record(record_id: str) -> dict[str, Any] | None:
    from core.services.user_scope import scope_uid
    _uid = scope_uid()
    with connect() as conn:
        _ensure_private_brain_records_table(conn)
        if _uid:
            row = conn.execute(
                "SELECT * FROM private_brain_records WHERE record_id = ? AND user_id = ?",
                (record_id, _uid),
            ).fetchone()
        else:
            row = conn.execute(
                "SELECT * FROM private_brain_records WHERE record_id = ?",
                (record_id,),
            ).fetchone()
    if row is None:
        return None
    return _private_brain_record_from_row(row)


def scoped_private_brain_records(record_ids: list[str]) -> dict[str, dict[str, Any]] | None:
    """Same live scoped rows and conversion as get_private_brain_record for a bounded prompt read."""
    from core.services.user_scope import scope_uid
    uid = scope_uid()
    if not uid or not record_ids or len(record_ids) > 100:
        return None
    marks = ",".join("?" for _ in record_ids)
    with connect() as conn:
        _ensure_private_brain_records_table(conn)
        rows = conn.execute(
            f"SELECT * FROM private_brain_records WHERE record_id IN ({marks}) AND user_id = ?",
            (*record_ids, uid),
        ).fetchall()
    return {row["record_id"]: _private_brain_record_from_row(row) for row in rows}


def update_private_brain_record_salience(record_id: str, salience: float) -> None:
    """Sæt salience (0.0–1.0) for en private-brain-record."""
    salience = max(0.0, min(1.0, salience))
    with connect() as conn:
        _ensure_private_brain_records_table(conn)
        conn.execute(
            "UPDATE private_brain_records SET salience = ?, updated_at = ? WHERE record_id = ?",
            (salience, datetime.now(UTC).isoformat(), record_id),
        )
        conn.commit()


def private_brain_salience_stats() -> dict[str, Any]:
    """Henfaldet over HELE den aktive population — ikke over prompt-vinduet.

    HVORFOR (23/11-2026, maalt). Laengslens integritet skal maales paa de poster
    der baeres, men `build_private_brain_context` er bundet til 6 poster af
    prompt-oekonomi — og de 6 er de NYESTE, saa deres gennemsnit er naesten per
    definition 1.0. Det ville goere koblingen tautologisk («de nyeste er
    friske»). Aggregatet her laeses i SQL over alle aktive poster, saa tallet
    beskriver den popula­tion der faktisk baeres over tid.

    En tom eller manglende maaling svarer 1.0: intet sporet er ikke det samme
    som alt glemt.
    """
    try:
        from core.services.user_scope import scope_uid
        _uid = scope_uid()
    except Exception:
        _uid = ""
    with connect() as conn:
        _ensure_private_brain_records_table(conn)
        if _uid:
            row = conn.execute(
                "SELECT COUNT(*), AVG(salience), "
                "SUM(CASE WHEN salience < 0.5 THEN 1 ELSE 0 END) "
                "FROM private_brain_records WHERE status = 'active' AND user_id = ?",
                (_uid,),
            ).fetchone()
        else:
            row = conn.execute(
                "SELECT COUNT(*), AVG(salience), "
                "SUM(CASE WHEN salience < 0.5 THEN 1 ELSE 0 END) "
                "FROM private_brain_records WHERE status = 'active'",
            ).fetchone()
    tracked = int(row[0] or 0) if row else 0
    avg = float(row[1]) if row and row[1] is not None else 1.0
    faded = int(row[2] or 0) if row else 0
    return {
        "integrity": round(max(0.0, min(1.0, avg)), 4),
        "tracked": tracked,
        "faded": faded,
        "source": "private-brain-salience" if tracked else "empty-population",
    }


def get_salient_private_brain_records(
    threshold: float = 0.3, limit: int = 20
) -> list[dict[str, Any]]:
    """Aktive records med salience >= threshold, salience-sorteret."""
    from core.services.user_scope import scope_uid
    _uid = scope_uid()
    with connect() as conn:
        _ensure_private_brain_records_table(conn)
        if _uid:
            rows = conn.execute(
                "SELECT * FROM private_brain_records WHERE status = 'active' AND salience >= ? "
                "AND user_id = ? ORDER BY salience DESC LIMIT ?",
                (threshold, _uid, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM private_brain_records WHERE status = 'active' AND salience >= ? "
                "ORDER BY salience DESC LIMIT ?",
                (threshold, limit),
            ).fetchall()
    return [_private_brain_record_from_row(r) for r in rows]


def decay_private_brain_records(decay_rate: float = 0.05, limit: int = 100) -> int:
    """Reducér salience på gamle aktive records. Returnerer antal opdaterede."""
    with connect() as conn:
        _ensure_private_brain_records_table(conn)
        now_iso = datetime.now(UTC).isoformat()
        rows = conn.execute(
            "SELECT record_id, salience FROM private_brain_records WHERE status = 'active' AND salience > 0 LIMIT ?",
            (limit,),
        ).fetchall()
        updated = 0
        for row in rows:
            new_salience = max(0.0, float(row["salience"]) - decay_rate)
            conn.execute(
                "UPDATE private_brain_records SET salience = ?, updated_at = ? WHERE record_id = ?",
                (new_salience, now_iso, row["record_id"]),
            )
            updated += 1
        conn.commit()
    return updated


def decay_private_brain_records_by_domain(
    domain_decay_rates: dict[str, float],
    default_rate: float = 0.05,
    limit: int = 200,
) -> dict[str, int]:
    """Per-domæne salience-decay på aktive records. Returnerer {domæne: antal}."""
    with connect() as conn:
        _ensure_private_brain_records_table(conn)
        now_iso = datetime.now(UTC).isoformat()
        rows = conn.execute(
            "SELECT record_id, salience, domain FROM private_brain_records "
            "WHERE status = 'active' AND salience > 0 LIMIT ?",
            (limit,),
        ).fetchall()
        counts: dict[str, int] = {}
        for row in rows:
            dom = str(row["domain"] or "").strip()
            rate = domain_decay_rates.get(dom, default_rate)
            new_salience = max(0.0, float(row["salience"]) - rate)
            conn.execute(
                "UPDATE private_brain_records SET salience = ?, updated_at = ? WHERE record_id = ?",
                (new_salience, now_iso, row["record_id"]),
            )
            bucket = dom if dom else "default"
            counts[bucket] = counts.get(bucket, 0) + 1
        conn.commit()
    return counts


# DDL'en kørte før ved HVERT opslag — funktionen har 11 kaldesteder i denne fil.
# Cachen kører den én gang pr. database-forbindelse i stedet; samme mønster som
# db_session_ledger og db_capability_approval bruger.
_install_ensure_once_cache_for(__name__)
