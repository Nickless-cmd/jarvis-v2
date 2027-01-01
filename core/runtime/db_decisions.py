"""Behavioral decisions store — commitments Jarvis makes to himself.

A decision is a concrete directive Jarvis has chosen to follow in the
future, often born from a reflection ("I noticed I cut people off —
from now on I'll pause before replying"). Unlike a passive reflection,
a decision surfaces in the heartbeat every cycle and can be reviewed
for adherence.

Schema:
- behavioral_decisions: one row per commitment (directive, rationale,
  status, trigger_cue, adherence metadata)
- behavioral_decision_reviews: append-only reviews of how well the
  decision is being kept (so Jarvis can notice drift or success)
"""
from __future__ import annotations

import sqlite3
import uuid
from datetime import UTC, datetime
from typing import Any

from core.runtime.db import connect


VALID_STATUSES = {"active", "paused", "revoked", "fulfilled"}


def _add_column_if_missing(
    conn: sqlite3.Connection, table: str, column: str, ddl_type: str
) -> None:
    """Idempotent ALTER TABLE — _ensure_tables kaldes ved HVERT opslag.

    SQLite har ingen «ADD COLUMN IF NOT EXISTS», saa vi laeser skemaet foerst.
    Uden det ville anden kaldsvej kaste «duplicate column name» og vaelte
    hvert eneste beslutnings-opslag.
    """
    cols = {str(row[1]) for row in conn.execute(f"PRAGMA table_info({table})")}
    if column not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl_type}")


def _ensure_tables(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS behavioral_decisions (
            decision_id TEXT PRIMARY KEY,
            directive TEXT NOT NULL,
            rationale TEXT,
            trigger_cue TEXT,
            trigger_name TEXT,
            status TEXT NOT NULL DEFAULT 'active',
            priority INTEGER NOT NULL DEFAULT 50,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            last_reviewed_at TEXT,
            adherence_score REAL,
            source_record_id TEXT,
            source_type TEXT,
            created_by TEXT,
            revoked_reason TEXT,
            revoked_evidence TEXT
        )
        """
    )
    # Migration 30/10-2026: revocationer bar ingen grund.
    #
    # Maalt samme dag: 144 raekker med status='revoked' — 71 fra user-feedback,
    # 41 fra reflection, 11 fra measurement — og ingen af dem kunne sige HVORFOR
    # politikken blev fjernet. `revoke_decision` HAVDE en reason-parameter hele
    # tiden, men den blev kun sendt til en ephemeral event. Agent Smith kaldte
    # den med en rigtig grund (central_agent_smith.py:526) og grunden forsvandt.
    #
    # Backfill bevidst udeladt: de 144 eksisterende har ingen grund, og en
    # gaettet grund er vaerre end ingen. NULL betyder «ikke registreret».
    _add_column_if_missing(conn, "behavioral_decisions", "revoked_reason", "TEXT")
    _add_column_if_missing(conn, "behavioral_decisions", "revoked_evidence", "TEXT")
    # Revision af direktivet (23/12-2026, side-9634aa5628): da en aktiv
    # beslutning fik en semantisk ny formulering, arvede den den gamle
    # revisions adherence (0,90) og blev derfor filtreret væk af gaten
    # (≥ 0,60) uden at den nye instruktion nogensinde nåede prompten.
    # Tidsstemplet er grænsen: kun domme EFTER revisionen tæller.
    _add_column_if_missing(conn, "behavioral_decisions", "directive_revised_at", "TEXT")
    # scope_tools tilføjes her og ikke kun i db_schema: tabellen oprettes først
    # her ved første opslag, så en frisk DB nåede aldrig schema-migreringen
    # (målt 29/12-2026, PR #71).
    _add_column_if_missing(conn, "behavioral_decisions", "scope_tools", "TEXT")
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_decisions_status "
        "ON behavioral_decisions (status, priority DESC, updated_at DESC)"
    )
    # (14/11-2026, GPT's tredje indvending — maalt) Et FUND maa kun blive ÉN
    # beslutning. `create_decision` dedupliker paa direktiv-TEKST med et SELECT
    # foer INSERT, og det er et check-og-skriv: to samtidige kald med samme
    # `source_record_id` kan begge passere den og indsaette hver sin raekke.
    # Maalt paa en kopi af den levende base: to traade, samme fund-id → TO
    # beslutninger (dec_329c… og dec_c722…), mens `central_consequences` kun
    # havde ÉN raekke. Den anden beslutning var en foraeldroes forpligtelse:
    # den findes, den overlever, og intet fund peger paa den.
    #
    # `central_consequences` havde allerede en unik indeks paa `fund_id` — men
    # den beskyttede SPORET, ikke BESLUTNINGEN. Et vaern skal staa der hvor
    # raekken bliver til, ellers er det dekoration.
    #
    # Partiel — men ikke af den grund jeg foerst skrev. (14/11-2026, GPT's
    # fjerde indvending, maalt.) Jeg skrev at en fuld unik indeks ville tillade
    # praecis ÉN beslutning uden `source_record_id`. Det er FORKERT: SQLite
    # behandler NULL som distinkt i et unikt indeks, saa tre NULL-raekker gik
    # lige igennem en fuld indeks (maalt). Det er den TOMME STRENG den kun
    # tillader én af — og praecis dét er grunden til at indeksen er partiel:
    # et kald der sender `source_record_id=''` frem for NULL ville ellers
    # optage den ene tilladte plads og afvise alle senere beslutninger uden
    # fund med «UNIQUE constraint failed». En tavs fejl hos en senere kalder,
    # for en vaerdi ingen nogensinde ville savne.
    #
    # I drift pr. 14/11-2026: 397 raekker med NULL, 1 med et fund. Ingen tom
    # streng — men indeksen skal ikke vaere korrekt for den tilstand der
    # tilfaeldigvis findes, kun for dem der kan opstaa.
    conn.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_decisions_source_record "
        "ON behavioral_decisions (source_record_id) "
        "WHERE source_record_id IS NOT NULL AND source_record_id != ''"
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS behavioral_decision_reviews (
            review_id TEXT PRIMARY KEY,
            decision_id TEXT NOT NULL,
            created_at TEXT NOT NULL,
            verdict TEXT NOT NULL,
            note TEXT,
            evidence TEXT,
            revision_at TEXT,
            FOREIGN KEY (decision_id) REFERENCES behavioral_decisions(decision_id)
        )
        """
    )
    # Revisionen en dom bedømmer (23/12-2026, GPT-review): tidsstemplet alene
    # kunne ikke skelne en FORSINKET dom (skrevet efter revisionen om adfærd
    # fra før) fra en dom der gælder den nye instruktion. `revision_at` er den
    # aktive revision ved skrivetidspunktet — kun domme med samme revision som
    # beslutningen tæller i adherence.
    _add_column_if_missing(conn, "behavioral_decision_reviews", "revision_at", "TEXT")
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_decision_reviews_decision "
        "ON behavioral_decision_reviews (decision_id, created_at DESC)"
    )


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def create_decision(
    *,
    directive: str,
    rationale: str | None = None,
    trigger_cue: str | None = None,
    priority: int = 50,
    source_record_id: str | None = None,
    source_type: str | None = None,
    created_by: str | None = None,
) -> dict[str, Any]:
    decision_id = _new_id("dec")
    now = _now_iso()
    with connect() as conn:
        _ensure_tables(conn)
        conn.execute(
            """
            INSERT INTO behavioral_decisions (
                decision_id, directive, rationale, trigger_cue, status,
                priority, created_at, updated_at, source_record_id,
                source_type, created_by
            ) VALUES (?, ?, ?, ?, 'active', ?, ?, ?, ?, ?, ?)
            """,
            (
                decision_id,
                directive.strip(),
                (rationale or "").strip() or None,
                (trigger_cue or "").strip() or None,
                max(0, min(100, int(priority))),
                now,
                now,
                source_record_id,
                source_type,
                created_by,
            ),
        )
        conn.commit()
    return get_decision(decision_id) or {}


def append_review(
    *,
    decision_id: str,
    verdict: str,
    note: str | None = None,
    evidence: str | None = None,
) -> dict[str, Any] | None:
    """Record a self-assessment: how am I doing on this?

    verdict: 'kept', 'broken', 'partial', 'irrelevant'
    Updates adherence_score as rolling average of (kept=1.0, partial=0.5,
    broken=0.0, irrelevant=ignored) over the last 20 reviews.
    """
    decision = get_decision(decision_id)
    if not decision:
        return None
    review_id = _new_id("rev")
    now = _now_iso()
    with connect() as conn:
        _ensure_tables(conn)
        revised_at = _directive_revised_at(conn, decision_id) or ""
        conn.execute(
            """
            INSERT INTO behavioral_decision_reviews (
                review_id, decision_id, created_at, verdict, note, evidence,
                revision_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                review_id,
                decision_id,
                now,
                verdict.strip(),
                (note or "").strip() or None,
                (evidence or "").strip() or None,
                revised_at or None,
            ),
        )
        # Legacy per-turn LLM suspicions were written as broken reviews.
        # Only independently assessed reviews belong in the adherence score.
        adherence, _, _ = _verified_adherence(conn, decision_id)
        # Compare-and-set: en samtidig direktivrevision må ikke overskrives
        # med en score der blev regnet før revisionen.
        conn.execute(
            """
            UPDATE behavioral_decisions
               SET last_reviewed_at = ?,
                   adherence_score = ?,
                   updated_at = ?
             WHERE decision_id = ?
               AND COALESCE(directive_revised_at, '') = ?
            """,
            (now, adherence, now, decision_id, revised_at),
        )
        conn.commit()
    return get_decision(decision_id)


#: Hvor mange TAELLENDE domme der kraeves, foer en adherence-score maa dannes.
#: Under graensen er svaret «ikke maalt» (None) — ikke «brudt».
_MIN_VERDICTS: int = 3
#: Beslutning 21/12-2026 (side-5fa5cc1ad0, valg a): behold taersklen paa 0.5
#: frem for at saenke den eller skifte til rent antal, og eksponér daekning og
#: unknown-udvanding eksplicit i `decision_adherence_summary`, saa naevneren
#: aldrig kan laeses som hele flaaden.
_MIN_COVERAGE: float = 0.5


def _directive_revised_at(conn: sqlite3.Connection, decision_id: str) -> str | None:
    """Tidspunktet for den seneste semantiske direktivændring, hvis nogen."""
    try:
        row = conn.execute(
            "SELECT directive_revised_at FROM behavioral_decisions WHERE decision_id = ?",
            (decision_id,),
        ).fetchone()
    except sqlite3.Error:  # ældre skema uden kolonnen → ingen revisionsgrænse
        return None
    value = row[0] if row is not None else None
    return str(value) if value else None


def _window_adherence_stats(
    conn: sqlite3.Connection, decision_id: str,
) -> dict[str, Any]:
    """Compute rolling 20-review adherence score, coverage, and exclusion reason."""
    # Legacy tolerance for old automatic suspicions, not a current producer.
    # Irrelevante og ugyldige verdicts filtreres i SQL FOER LIMIT, saa de ikke
    # fortraenger taellende/unknown domme ud af 20-vinduet.
    #
    # En dom fra FØR den seneste semantiske direktivændring bedømte en ANDEN
    # instruktion og må ikke bære den nye revisions adherence. Dommene bliver
    # liggende (append-only) — de tælles bare ikke i dette vindue.
    revised_at = _directive_revised_at(conn, decision_id)
    if revised_at:
        rows = conn.execute(
            """
            SELECT verdict, created_at FROM behavioral_decision_reviews
             WHERE decision_id = ? AND created_at >= ?
               AND COALESCE(revision_at, '') = ?
               AND (note IS NULL OR note NOT LIKE 'Auto-detected breach:%')
               AND LOWER(TRIM(verdict)) IN ('kept', 'partial', 'broken', 'unknown')
             ORDER BY created_at DESC, rowid DESC LIMIT 20
            """,
            (decision_id, revised_at, revised_at),
        ).fetchall()
    else:
        rows = conn.execute(
            """
            SELECT verdict, created_at FROM behavioral_decision_reviews
             WHERE decision_id = ?
               AND (note IS NULL OR note NOT LIKE 'Auto-detected breach:%')
               AND LOWER(TRIM(verdict)) IN ('kept', 'partial', 'broken', 'unknown')
             ORDER BY created_at DESC, rowid DESC LIMIT 20
            """,
            (decision_id,),
        ).fetchall()
    return _score_window(
        [str(row["verdict"]).lower().strip() for row in rows],
        str(rows[0]["created_at"]) if rows else None,
    )


def _score_window(verdicts: list[str], last_reviewed_at: str | None) -> dict[str, Any]:
    values = {"kept": 1.0, "partial": 0.5, "broken": 0.0}
    scored = [values[v] for v in verdicts if v in values]
    unmeasured = verdicts.count("unknown")
    # Et maal kraever mere end et par domme (5/10-2026).
    #
    # Maalt samme dag: 72 af 80 aktive beslutninger havde <=2 taellende domme,
    # og ALLE 19 der stod paa 0.0 havde <=2 — ingen af dem havde >=5. Scoren er
    # et gennemsnit over de sidste 20 domme, men de fleste beslutninger naar
    # aldrig 20, og to domme i traek giver 0.0 i ugevis. En ung beslutning kan
    # derfor ikke passere taersklen paa 0.6, og muren af «brudte» beslutninger
    # voksede monotont — praecis den fejlform gatens egen begrundelse advarer
    # mod: «et baand der kan revoke, sletter systematisk de svaere og beholder
    # de lette.»
    #
    # Under graensen returneres None, som betyder IKKE MAALT: gaten laeser None
    # som «aldrig reviewet» og springer beslutningen over, og indbakken
    # registrerer den ikke. Dommene slettes ikke — de ligger append-only, saa
    # grundlaget vokser videre og en score danner sig selv naar der er nok.
    window_total = len(scored) + unmeasured
    coverage = len(scored) / window_total if window_total else 0.0
    has_min_verdicts = len(scored) >= _MIN_VERDICTS
    has_min_coverage = coverage >= _MIN_COVERAGE
    score = sum(scored) / len(scored) if has_min_verdicts and has_min_coverage else None
    if score is not None:
        status = "scored"
    elif has_min_verdicts and not has_min_coverage:
        status = "unknown_diluted"
    elif window_total == 0:
        status = "unreviewed"
    else:
        status = "insufficient_verdicts"
    return {
        "score": score,
        "last_reviewed_at": last_reviewed_at,
        "counted": len(scored),
        "unknown": unmeasured,
        "window_total": window_total,
        "coverage": coverage,
        "status": status,
    }


def _verified_adherence(
    conn: sqlite3.Connection, decision_id: str,
) -> tuple[float | None, str | None, int]:
    stats = _window_adherence_stats(conn, decision_id)
    return stats["score"], stats["last_reviewed_at"], stats["unknown"]


def _coverage_windows(conn: sqlite3.Connection, ids: list[str]):
    """Read each requested window once per batch, preserving duplicates and missing IDs.

    Each inner scan can stop after 20 valid reviews via idx_decision_reviews_decision.
    Only four comma-free, normalised verdicts survive the SQL filter.
    """
    for start in range(0, len(ids), 400):
        batch = ids[start:start + 400]
        placeholders = ",".join(["(?)"] * len(batch))
        for row in conn.execute(
            f"""
            WITH requested(did) AS (VALUES {placeholders})
            SELECT (
                SELECT group_concat(v) FROM (
                    SELECT lower(trim(r.verdict)) AS v
                    FROM behavioral_decision_reviews r
                    WHERE r.decision_id = q.did
                      AND (coalesce(d.directive_revised_at, '') = ''
                           OR (r.created_at >= d.directive_revised_at
                               AND coalesce(r.revision_at, '') = d.directive_revised_at))
                      AND (r.note IS NULL OR r.note NOT LIKE 'Auto-detected breach:%')
                      AND lower(trim(r.verdict)) IN ('kept', 'partial', 'broken', 'unknown')
                    ORDER BY r.created_at DESC, r.rowid DESC LIMIT 20
                )
            )
            FROM requested q LEFT JOIN behavioral_decisions d ON d.decision_id = q.did
            """,
            batch,
        ):
            yield _score_window(row[0].split(",") if row[0] else [], None)


def decision_adherence_coverage(decision_ids: list[str]) -> dict[str, Any]:
    """Compute adherence coverage and unknown-dilution breakdown for decisions.

    Uses the exact same 20-review window and thresholds (`_MIN_VERDICTS`,
    `_MIN_COVERAGE`) as `_verified_adherence`. `unknown` reviews are included
    in the denominator (`counted / (counted + unknown)`), whereas `irrelevant`
    and legacy auto-breach rows are excluded before windowing.
    """
    ids = [str(did) for did in decision_ids if did]
    if not ids:
        return {
            "total": 0,
            "scored": 0,
            "excluded_unknown": 0,
            "insufficient_verdicts": 0,
            "never_reviewed": 0,
            "counted_reviews": 0,
            "unknown_reviews": 0,
            "window_reviews": 0,
            "review_coverage": None,
            "decision_coverage": None,
            "min_coverage": _MIN_COVERAGE,
            "min_verdicts": _MIN_VERDICTS,
        }
    scored = 0
    excluded_unknown = 0
    insufficient_verdicts = 0
    never_reviewed = 0
    counted_reviews = 0
    unknown_reviews = 0
    with connect() as conn:
        _ensure_tables(conn)
        for stats in _coverage_windows(conn, ids):
            counted_reviews += stats["counted"]
            unknown_reviews += stats["unknown"]
            status = stats["status"]
            if status == "scored":
                scored += 1
            elif status == "unknown_diluted":
                excluded_unknown += 1
            elif status == "insufficient_verdicts":
                insufficient_verdicts += 1
            else:
                never_reviewed += 1
    total = len(ids)
    window_reviews = counted_reviews + unknown_reviews
    review_coverage = (
        round(counted_reviews / window_reviews, 4) if window_reviews else None
    )
    decision_coverage = round(scored / total, 4) if total else None
    return {
        "total": total,
        "scored": scored,
        "excluded_unknown": excluded_unknown,
        "insufficient_verdicts": insufficient_verdicts,
        "never_reviewed": never_reviewed,
        "counted_reviews": counted_reviews,
        "unknown_reviews": unknown_reviews,
        "window_reviews": window_reviews,
        "review_coverage": review_coverage,
        "decision_coverage": decision_coverage,
        "min_coverage": _MIN_COVERAGE,
        "min_verdicts": _MIN_VERDICTS,
    }


def format_adherence_coverage_summary(
    *,
    score: float | None,
    reviewed: int,
    total: int,
    excluded_unknown: int,
    insufficient_verdicts: int = 0,
    never_reviewed: int = 0,
) -> str:
    """Render an explicit coverage line so the denominator cannot be read as the fleet."""
    head = (
        f"score {score}% — målt på {reviewed} af {total}"
        if score is not None
        else f"ingen score — målt på 0 af {total}"
    )
    reasons: list[str] = []
    if excluded_unknown:
        reasons.append(f"{excluded_unknown} udeladt pga. unknown-udvanding")
    if insufficient_verdicts:
        reasons.append(f"{insufficient_verdicts} med for få tællende domme")
    if never_reviewed:
        reasons.append(f"{never_reviewed} aldrig reviewet")
    return f"{head}, {', '.join(reasons)}" if reasons else head


def repair_legacy_auto_adherence() -> int:
    """Rebuild stored scores after legacy automatic suspicions polluted them.

    The append-only reviews remain intact for audit. Safe to run repeatedly.
    """
    with connect() as conn:
        _ensure_tables(conn)
        ids = [str(row["decision_id"]) for row in conn.execute(
            "SELECT decision_id FROM behavioral_decisions"
        ).fetchall()]
        for decision_id in ids:
            score, reviewed_at, _ = _verified_adherence(conn, decision_id)
            conn.execute(
                "UPDATE behavioral_decisions SET adherence_score = ?, "
                "last_reviewed_at = ? WHERE decision_id = ?",
                (score, reviewed_at, decision_id),
            )
        conn.commit()
    return len(ids)


def update_decision(
    decision_id: str,
    *,
    directive: str | None = None,
    rationale: str | None = None,
    trigger_cue: str | None = None,
    trigger_name: str | None = None,
    priority: int | None = None,
    status: str | None = None,
    revoked_reason: str | None = None,
    revoked_evidence: str | None = None,
) -> dict[str, Any] | None:
    """Update mutable fields on a decision.

    Semantics:
    - ``None``  → field is left unchanged
    - ``""``    → field is cleared to NULL (rationale/trigger_cue/trigger_name)
    - otherwise → field is set to the given value

    ``status`` must be one of VALID_STATUSES; ``priority`` is clamped 0-100.
    Returns the updated row (or None if decision_id is unknown).
    """
    if status is not None and status not in VALID_STATUSES:
        return None
    current = get_decision(decision_id)
    if not current:
        return None

    sets: list[str] = []
    params: list[Any] = []
    revised = False
    if directive is not None:
        new_norm = " ".join(str(directive).split()).strip().lower()
        old_norm = " ".join(str(current.get("directive") or "").split()).strip().lower()
        revised = bool(new_norm) and new_norm != old_norm
        sets.append("directive = ?")
        params.append(str(directive).strip())
    if rationale is not None:
        sets.append("rationale = ?")
        params.append(str(rationale).strip() or None)
    if trigger_cue is not None:
        sets.append("trigger_cue = ?")
        params.append(str(trigger_cue).strip() or None)
    if trigger_name is not None:
        sets.append("trigger_name = ?")
        params.append(str(trigger_name).strip() or None)
    if priority is not None:
        sets.append("priority = ?")
        params.append(max(0, min(100, int(priority))))
    if status is not None:
        sets.append("status = ?")
        params.append(status)
    if revoked_reason is not None:
        sets.append("revoked_reason = ?")
        params.append(str(revoked_reason).strip() or None)
    if revoked_evidence is not None:
        sets.append("revoked_evidence = ?")
        params.append(str(revoked_evidence).strip() or None)
    if not sets:
        return get_decision(decision_id)  # nothing to change — return as-is

    now = _now_iso()
    if revised:
        # Ny revision arver ikke den gamle revisions adherence-evidens.
        sets.append("directive_revised_at = ?")
        params.append(now)
        sets.append("adherence_score = NULL")
    sets.append("updated_at = ?")
    params.append(now)
    params.append(decision_id)
    with connect() as conn:
        _ensure_tables(conn)
        conn.execute(
            f"UPDATE behavioral_decisions SET {', '.join(sets)} "
            "WHERE decision_id = ?",
            params,
        )
        conn.commit()
    return get_decision(decision_id)


def set_status(
    decision_id: str,
    new_status: str,
    *,
    reason: str | None = None,
    evidence: str | None = None,
) -> dict[str, Any] | None:
    """Sæt status. Ved 'revoked' SKAL reason følge med og persisteres.

    Grunden blev tidligere kun sendt til en event og forsvandt dermed. Nu skrives
    den i rækken, så politik-før kan sammenlignes med politik-efter.
    """
    if new_status not in VALID_STATUSES:
        return None
    if not get_decision(decision_id):
        return None
    now = _now_iso()
    sets = ["status = ?", "updated_at = ?"]
    params: list[Any] = [new_status, now]
    if new_status == "revoked":
        sets.append("revoked_reason = ?")
        params.append((reason or "").strip() or None)
        if evidence is not None:
            sets.append("revoked_evidence = ?")
            params.append(str(evidence).strip() or None)
    params.append(decision_id)
    with connect() as conn:
        _ensure_tables(conn)
        conn.execute(
            f"UPDATE behavioral_decisions SET {', '.join(sets)} "
            "WHERE decision_id = ?",
            params,
        )
        conn.commit()
    return get_decision(decision_id)


def get_decision(decision_id: str) -> dict[str, Any] | None:
    with connect() as conn:
        _ensure_tables(conn)
        row = conn.execute(
            "SELECT * FROM behavioral_decisions WHERE decision_id = ?",
            (decision_id,),
        ).fetchone()
    if row is None:
        return None
    return dict(row)


def list_decisions(
    *,
    status: str | None = "active",
    limit: int | None = 50,
) -> list[dict[str, Any]]:
    """List decisions, newest priority first.

    ``limit=None`` means *no cap*. Dedup'en i
    ``behavioral_decisions.create_decision`` bruger det: loftet på 100 var
    aldrig en semantisk grænse, men den slap igennem som default og lod
    samme direktiv blive oprettet i dublet så snart tabellen voksede forbi
    loftet (26/9-2026).
    """
    where = ""
    params: list[Any] = []
    if status and status != "all":
        where = "WHERE status = ?"
        params.append(status)
    query = (
        f"SELECT * FROM behavioral_decisions {where} "
        "ORDER BY priority DESC, updated_at DESC"
    )
    if limit is not None:
        query += " LIMIT ?"
        params.append(int(limit))
    with connect() as conn:
        _ensure_tables(conn)
        rows = conn.execute(query, params).fetchall()
    return [dict(r) for r in rows]


def list_reviews(decision_id: str, *, limit: int = 20) -> list[dict[str, Any]]:
    with connect() as conn:
        _ensure_tables(conn)
        rows = conn.execute(
            "SELECT * FROM behavioral_decision_reviews "
            "WHERE decision_id = ? ORDER BY created_at DESC LIMIT ?",
            (decision_id, int(limit)),
        ).fetchall()
    return [dict(r) for r in rows]


def delete_decision(decision_id: str) -> bool:
    with connect() as conn:
        _ensure_tables(conn)
        cur = conn.execute(
            "DELETE FROM behavioral_decisions WHERE decision_id = ?",
            (decision_id,),
        )
        conn.execute(
            "DELETE FROM behavioral_decision_reviews WHERE decision_id = ?",
            (decision_id,),
        )
        conn.commit()
    return (cur.rowcount or 0) > 0


def count_decisions(*, status: str | None = None) -> int:
    where = ""
    params: list[Any] = []
    if status:
        where = "WHERE status = ?"
        params.append(status)
    with connect() as conn:
        _ensure_tables(conn)
        row = conn.execute(
            f"SELECT COUNT(*) AS c FROM behavioral_decisions {where}",
            params,
        ).fetchone()
    return int(row["c"] if row else 0)
