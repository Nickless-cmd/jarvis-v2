"""Persist and resolve runtime contract candidates within their owning workspace."""
from __future__ import annotations

import sqlite3

from core.runtime.db_core import (
    _accumulated_counts,
    connect,
    _merge_text_fragments,
    _stronger_ranked_value,
    _rank_for,
    _CONFIDENCE_RANKS,
    _SOURCE_KIND_RANKS,
    _EVIDENCE_CLASS_RANKS,
    TERMINAL_CANDIDATE_STATUSES,
)


def upsert_runtime_contract_candidate(
    *,
    candidate_id: str,
    candidate_type: str,
    target_file: str,
    status: str,
    source_kind: str,
    source_mode: str,
    actor: str,
    session_id: str,
    run_id: str,
    canonical_key: str,
    summary: str,
    reason: str,
    evidence_summary: str,
    support_summary: str,
    confidence: str,
    evidence_class: str,
    support_count: int,
    session_count: int,
    created_at: str,
    updated_at: str,
    status_reason: str = "",
    proposed_value: str = "",
    write_section: str = "",
    owner_workspace: str = "",
) -> dict[str, object]:
    """Insert or merge a runtime contract candidate, keyed on
    (candidate_type, target_file, canonical_key, owner_workspace).

    Looks up an existing proposed/approved row for that key; inserts when none
    exists, otherwise merges (stronger source_kind/confidence/evidence_class,
    concatenated summaries, max support/session counts, bumped merge_count; a
    lower-ranked evidence_class keeps the existing summary/reason, and an already
    ``approved`` status is preserved). Returns the persisted row dict with
    ``was_created``/``was_updated``/``merge_state`` meta. Raises if the row cannot
    be re-read.

    ``owner_workspace`` (9/10-2026) er kandidatens ophav. Den er en del af
    nøglen, så to brugeres kandidater med samme canonical_key ikke flettes til
    én række — og så apply-vejen kan skrive til den rigtige fil i stedet for
    til den workspace der tilfældigvis er aktiv.
    """
    with connect() as conn:
        _ensure_runtime_contract_candidate_table(conn)
        # Serialize the merge with session deletion and evidence withdrawal.
        if not conn.in_transaction:
            conn.execute("BEGIN IMMEDIATE")
        existing = None
        if canonical_key:
            existing = conn.execute(
                """
                SELECT
                    candidate_id,
                    status,
                    source_kind,
                    source_mode,
                    actor,
                    session_id,
                    run_id,
                    summary,
                    reason,
                    evidence_summary,
                    support_summary,
                    status_reason,
                    proposed_value,
                    write_section,
                    confidence,
                    evidence_class,
                    support_count,
                    session_count,
                    merge_count,
                    created_at,
                    updated_at
                FROM runtime_contract_candidates
                WHERE candidate_type = ?
                  AND target_file = ?
                  AND canonical_key = ?
                  AND owner_workspace = ?
                ORDER BY id DESC
                LIMIT 1
                """,
                (candidate_type, target_file, canonical_key, owner_workspace),
            ).fetchone()

        # A scrubbed row is a tombstone. Fresh evidence starts at count one.
        if existing is not None and existing["status"] == "withdrawn":
            existing = None

        # Deletion can win the race between the service lookup and this write.
        # Never persist an escalation whose support disappeared in that window.
        if (source_mode == "end_of_run_memory_consolidation"
                and evidence_class == "repeated_cross_session"
                and (existing is None or existing["status"] not in {"proposed", "approved"}
                     or not owner_workspace or not existing["session_id"]
                     or existing["session_id"] == session_id)):
            evidence_class = "runtime_inference"
            support_summary = support_summary.replace("evidence=repeated", "evidence=inferred")

        if existing is not None and str(existing["status"] or "") in TERMINAL_CANDIDATE_STATUSES:
            # 2/10-2026: opslaget så før kun `proposed`/`approved`, så en
            # `applied` nøgle var USYNLIG. Samme kendsgerning blev derfor
            # indsat på ny og dræbt på ny som `superseded` — 21.258 af 21.460
            # stable-context-rækker var den sløjfe. Er nøglen afgjort, returnér
            # den eksisterende række uændret; indsæt intet og flet intet.
            resolved_id = str(existing["candidate_id"])
            upsert_meta = {
                "was_created": False,
                "was_updated": False,
                "merge_state": "duplicate-terminal",
            }
        elif existing is None:
            conn.execute(
                """
                INSERT INTO runtime_contract_candidates (
                    candidate_id,
                    candidate_type,
                    target_file,
                    status,
                    source_kind,
                    source_mode,
                    actor,
                    session_id,
                    run_id,
                    owner_workspace,
                    canonical_key,
                    summary,
                    reason,
                    evidence_summary,
                    support_summary,
                    status_reason,
                    proposed_value,
                    write_section,
                    confidence,
                    evidence_class,
                    support_count,
                    session_count,
                    merge_count,
                    created_at,
                    updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    candidate_id,
                    candidate_type,
                    target_file,
                    status,
                    source_kind,
                    source_mode,
                    actor,
                    session_id,
                    run_id,
                    owner_workspace,
                    canonical_key,
                    summary,
                    reason,
                    evidence_summary,
                    support_summary,
                    status_reason,
                    proposed_value,
                    write_section,
                    confidence,
                    evidence_class,
                    max(int(support_count or 0), 1),
                    max(int(session_count or 0), 1),
                    0,
                    created_at,
                    updated_at,
                ),
            )
            conn.commit()
            resolved_id = candidate_id
            upsert_meta = {
                "was_created": True,
                "was_updated": True,
                "merge_state": "created",
            }
        else:
            resolved_id = str(existing["candidate_id"])
            merged_source_kind = _stronger_ranked_value(
                str(existing["source_kind"] or ""),
                source_kind,
                _SOURCE_KIND_RANKS,
            )
            merged_confidence = _stronger_ranked_value(
                str(existing["confidence"] or ""),
                confidence,
                _CONFIDENCE_RANKS,
            )
            merged_evidence_class = _stronger_ranked_value(
                str(existing["evidence_class"] or ""),
                evidence_class,
                _EVIDENCE_CLASS_RANKS,
            )
            merged_evidence_summary = _merge_text_fragments(
                str(existing["evidence_summary"] or ""),
                evidence_summary,
            )
            merged_support_summary = _merge_text_fragments(
                str(existing["support_summary"] or ""),
                support_summary,
            )
            merged_status_reason = _merge_text_fragments(
                str(existing["status_reason"] or ""),
                status_reason,
            )
            merged_support_count, merged_session_count = _accumulated_counts(
                existing,
                support_count=support_count,
                session_count=session_count,
                session_id=session_id,
            )
            merged_summary = summary
            merged_reason = reason
            if _rank_for(_EVIDENCE_CLASS_RANKS, evidence_class) < _rank_for(
                _EVIDENCE_CLASS_RANKS,
                str(existing["evidence_class"] or ""),
            ):
                merged_summary = str(existing["summary"] or "")
                merged_reason = str(existing["reason"] or "")
            merged_status = (
                str(existing["status"] or "")
                if str(existing["status"] or "") == "approved"
                else status
            )
            same_payload = (
                merged_status == str(existing["status"] or "")
                and merged_source_kind == str(existing["source_kind"] or "")
                and source_mode == str(existing["source_mode"] or "")
                and session_id == str(existing["session_id"] or "")
                and merged_summary == str(existing["summary"] or "")
                and merged_reason == str(existing["reason"] or "")
                and merged_evidence_summary == str(existing["evidence_summary"] or "")
                and merged_support_summary == str(existing["support_summary"] or "")
                and merged_status_reason == str(existing["status_reason"] or "")
                and proposed_value == str(existing["proposed_value"] or "")
                and write_section == str(existing["write_section"] or "")
                and merged_confidence == str(existing["confidence"] or "")
                and merged_evidence_class == str(existing["evidence_class"] or "")
            )
            if same_payload:
                upsert_meta = {
                    "was_created": False,
                    "was_updated": False,
                    "merge_state": "unchanged",
                }
            else:
                conn.execute(
                    """
                    UPDATE runtime_contract_candidates
                    SET
                        status = ?,
                        source_kind = ?,
                        source_mode = ?,
                        actor = ?,
                        session_id = ?,
                        run_id = ?,
                        summary = ?,
                        reason = ?,
                        evidence_summary = ?,
                        support_summary = ?,
                        status_reason = ?,
                        proposed_value = ?,
                        write_section = ?,
                        confidence = ?,
                        evidence_class = ?,
                        support_count = ?,
                        session_count = ?,
                        merge_count = COALESCE(merge_count, 0) + 1,
                        updated_at = ?
                    WHERE candidate_id = ?
                    """,
                    (
                        merged_status,
                        merged_source_kind,
                        source_mode,
                        actor,
                        session_id,
                        run_id,
                        merged_summary,
                        merged_reason,
                        merged_evidence_summary,
                        merged_support_summary,
                        merged_status_reason,
                        proposed_value,
                        write_section,
                        merged_confidence,
                        merged_evidence_class,
                        merged_support_count,
                        merged_session_count,
                        updated_at,
                        resolved_id,
                    ),
                )
                conn.commit()
                upsert_meta = {
                    "was_created": False,
                    "was_updated": True,
                    "merge_state": "merged",
                }

    candidate = get_runtime_contract_candidate(resolved_id)
    if candidate is None:
        raise RuntimeError("runtime contract candidate was not persisted")
    candidate.update(upsert_meta)
    return candidate


def list_runtime_contract_candidates(
    *,
    candidate_type: str | None = None,
    target_file: str | None = None,
    status: str | None = None,
    owner_workspace: str | None = None,
    canonical_key: str | None = None,
    limit: int = 20,
) -> list[dict[str, object]]:
    """Return runtime contract candidates newest-first, optionally filtered by
    type, file, status, workspace and key. Returns a list of row dicts
    (empty list when none match).
    """
    with connect() as conn:
        _ensure_runtime_contract_candidate_table(conn)
        clauses: list[str] = []
        params: list[object] = []
        if candidate_type:
            clauses.append("candidate_type = ?")
            params.append(candidate_type)
        if target_file:
            clauses.append("target_file = ?")
            params.append(target_file)
        if owner_workspace is not None:
            clauses.append("owner_workspace = ?")
            params.append(owner_workspace)
        if canonical_key is not None:
            clauses.append("canonical_key = ?")
            params.append(canonical_key)
        if status:
            clauses.append("status = ?")
            params.append(status)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = conn.execute(
            f"""
            SELECT
                candidate_id,
                candidate_type,
                target_file,
                status,
                source_kind,
                source_mode,
                actor,
                session_id,
                run_id,
                owner_workspace,
                canonical_key,
                summary,
                reason,
                evidence_summary,
                support_summary,
                status_reason,
                proposed_value,
                write_section,
                confidence,
                evidence_class,
                support_count,
                session_count,
                merge_count,
                created_at,
                updated_at
            FROM runtime_contract_candidates
            {where}
            ORDER BY id DESC
            LIMIT ?
            """,
            (*params, max(limit, 1)),
        ).fetchall()
    return [_runtime_contract_candidate_from_row(row) for row in rows]


def runtime_contract_candidate_status_for_key(
    *,
    candidate_type: str,
    target_file: str,
    canonical_key: str,
    owner_workspace: str = "",
) -> str | None:
    """Returnér status for den nyeste kandidat med præcis denne nøgle, ellers None.

    Findes fordi `_candidate_already_applied` i services-laget scannede de 20
    nyeste rækker af (type, fil) og derefter ledte efter nøglen *i det vindue*.
    Målt 2/10-2026 for `user-preference:reminders:assumption-caution`: den
    `applied`-række lå på id 82615, mens vinduets yngste grænse var 92229 — så
    gaten svarede «ikke applied» for evigt, og nøglen blev genskabt 680 gange.
    Et opslag direkte på nøglen er både billigere og korrekt.
    """
    if not canonical_key:
        return None
    with connect() as conn:
        _ensure_runtime_contract_candidate_table(conn)
        row = conn.execute(
            """
            SELECT status
            FROM runtime_contract_candidates
            WHERE candidate_type = ?
              AND target_file = ?
              AND canonical_key = ?
              AND owner_workspace = ?
            ORDER BY id DESC
            LIMIT 1
            """,
            (candidate_type, target_file, canonical_key, owner_workspace),
        ).fetchone()
    return str(row["status"]) if row is not None else None


def get_runtime_contract_candidate(candidate_id: str) -> dict[str, object] | None:
    """Return the contract-candidate row dict for ``candidate_id``, or None if absent."""
    with connect() as conn:
        _ensure_runtime_contract_candidate_table(conn)
        row = conn.execute(
            """
            SELECT
                candidate_id,
                candidate_type,
                target_file,
                status,
                source_kind,
                source_mode,
                actor,
                session_id,
                run_id,
                owner_workspace,
                canonical_key,
                summary,
                reason,
                evidence_summary,
                support_summary,
                status_reason,
                proposed_value,
                write_section,
                confidence,
                evidence_class,
                support_count,
                session_count,
                merge_count,
                created_at,
                updated_at
            FROM runtime_contract_candidates
            WHERE candidate_id = ?
            LIMIT 1
            """,
            (candidate_id,),
        ).fetchone()
    if row is None:
        return None
    return _runtime_contract_candidate_from_row(row)


def runtime_contract_candidate_counts() -> dict[str, int]:
    """Return per-(candidate_type, status) row counts keyed as ``"{type}:{status}"``.

    Returns an empty dict when the table has no rows.
    """
    with connect() as conn:
        _ensure_runtime_contract_candidate_table(conn)
        rows = conn.execute(
            """
            SELECT candidate_type, status, COUNT(*) AS n
            FROM runtime_contract_candidates
            GROUP BY candidate_type, status
            """
        ).fetchall()
    counts: dict[str, int] = {}
    for row in rows:
        key = f"{row['candidate_type']}:{row['status']}"
        counts[key] = int(row["n"] or 0)
    return counts


def update_runtime_contract_candidate_status(
    candidate_id: str,
    *,
    status: str,
    updated_at: str,
    status_reason: str = "",
) -> dict[str, object] | None:
    """Update status/status_reason/updated_at for one contract candidate.

    Returns the refreshed row dict, or None if ``candidate_id`` does not exist.
    """
    with connect() as conn:
        _ensure_runtime_contract_candidate_table(conn)
        row = conn.execute(
            """
            SELECT candidate_id
            FROM runtime_contract_candidates
            WHERE candidate_id = ?
            LIMIT 1
            """,
            (candidate_id,),
        ).fetchone()
        if row is None:
            return None
        conn.execute(
            """
            UPDATE runtime_contract_candidates
            SET status = ?, status_reason = ?, updated_at = ?
            WHERE candidate_id = ? AND status <> 'withdrawn'
            """,
            (status, status_reason, updated_at, candidate_id),
        )
        conn.commit()
    return get_runtime_contract_candidate(candidate_id)


def supersede_runtime_contract_candidates(
    *,
    candidate_type: str,
    target_file: str,
    canonical_key: str,
    exclude_candidate_id: str,
    updated_at: str,
    status_reason: str,
) -> int:
    """Mark all proposed/approved contract candidates matching
    (candidate_type, target_file, canonical_key) in the same workspace, except
    ``exclude_candidate_id``. No-ops (returns 0) when ``canonical_key`` is empty;
    otherwise returns the number of rows updated.
    """
    if not canonical_key:
        return 0
    with connect() as conn:
        _ensure_runtime_contract_candidate_table(conn)
        cursor = conn.execute(
            """
            UPDATE runtime_contract_candidates
            SET status = 'superseded',
                status_reason = ?,
                updated_at = ?
            WHERE candidate_type = ?
              AND target_file = ?
              AND canonical_key = ?
              AND candidate_id != ?
              AND owner_workspace = (
                  SELECT owner_workspace FROM runtime_contract_candidates WHERE candidate_id = ?
              )
              AND status IN ('proposed', 'approved')
            """,
            (
                status_reason,
                updated_at,
                candidate_type,
                target_file,
                canonical_key,
                exclude_candidate_id,
                exclude_candidate_id,
            ),
        )
        conn.commit()
        return int(cursor.rowcount or 0)


def _ensure_runtime_contract_candidate_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS runtime_contract_candidates (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            candidate_id TEXT NOT NULL UNIQUE,
            candidate_type TEXT NOT NULL,
            target_file TEXT NOT NULL,
            status TEXT NOT NULL,
            source_kind TEXT NOT NULL,
            source_mode TEXT NOT NULL,
            actor TEXT NOT NULL DEFAULT '',
            session_id TEXT NOT NULL DEFAULT '',
            run_id TEXT NOT NULL DEFAULT '',
            owner_workspace TEXT NOT NULL DEFAULT '',
            canonical_key TEXT NOT NULL DEFAULT '',
            summary TEXT NOT NULL,
            reason TEXT NOT NULL DEFAULT '',
            evidence_summary TEXT NOT NULL DEFAULT '',
            support_summary TEXT NOT NULL DEFAULT '',
            status_reason TEXT NOT NULL DEFAULT '',
            proposed_value TEXT NOT NULL DEFAULT '',
            write_section TEXT NOT NULL DEFAULT '',
            confidence TEXT NOT NULL DEFAULT '',
            evidence_class TEXT NOT NULL DEFAULT '',
            support_count INTEGER NOT NULL DEFAULT 1,
            session_count INTEGER NOT NULL DEFAULT 1,
            merge_count INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_runtime_contract_candidates_status_target
        ON runtime_contract_candidates(status, target_file, id DESC)
        """
    )
    conn.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_runtime_contract_candidates_canonical_key
        ON runtime_contract_candidates(candidate_type, target_file, canonical_key, id DESC)
        """
    )
    rows = conn.execute("PRAGMA table_info(runtime_contract_candidates)").fetchall()
    existing = {str(row["name"]) for row in rows}
    required_columns = {
        "status_reason": "TEXT NOT NULL DEFAULT ''",
        "proposed_value": "TEXT NOT NULL DEFAULT ''",
        "write_section": "TEXT NOT NULL DEFAULT ''",
        "evidence_class": "TEXT NOT NULL DEFAULT ''",
        "support_count": "INTEGER NOT NULL DEFAULT 1",
        "session_count": "INTEGER NOT NULL DEFAULT 1",
        "merge_count": "INTEGER NOT NULL DEFAULT 0",
        # 9/10-2026 (B før A): kandidaten skal kunne huske HVEM den tilhører.
        # Uden den skrev apply-vejen til den workspace der tilfældigvis var
        # aktiv — et heartbeat kører med konteksten 'bjorn', så en kandidat
        # skabt i Michelles samtale ville lande i Bjørns USER.md.
        "owner_workspace": "TEXT NOT NULL DEFAULT ''",
    }
    for name, spec in required_columns.items():
        if name in existing:
            continue
        conn.execute(
            f"ALTER TABLE runtime_contract_candidates ADD COLUMN {name} {spec}"
        )


def _runtime_contract_candidate_from_row(row: sqlite3.Row) -> dict[str, object]:
    return {
        "candidate_id": row["candidate_id"],
        "candidate_type": row["candidate_type"],
        "target_file": row["target_file"],
        "status": row["status"],
        "source_kind": row["source_kind"],
        "source_mode": row["source_mode"],
        "actor": row["actor"],
        "session_id": row["session_id"],
        "run_id": row["run_id"],
        "owner_workspace": row["owner_workspace"],
        "canonical_key": row["canonical_key"],
        "summary": row["summary"],
        "reason": row["reason"],
        "evidence_summary": row["evidence_summary"],
        "support_summary": row["support_summary"],
        "status_reason": row["status_reason"],
        "proposed_value": row["proposed_value"],
        "write_section": row["write_section"],
        "confidence": row["confidence"],
        "evidence_class": row["evidence_class"],
        "support_count": int(row["support_count"] or 0),
        "session_count": int(row["session_count"] or 0),
        "merge_count": int(row["merge_count"] or 0),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }
