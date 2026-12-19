"""Private quarantine and migrated-source lookups."""
from __future__ import annotations
import hashlib
from typing import Any, Mapping
from core.runtime import db_routines as _facade

def put_quarantine(
    *, source_kind: str, source_id_hash: str, source_reference: Mapping[str, object],
    classifier_evidence: Mapping[str, object], reason_code: str,
    sealed_for: str = "__migration_quarantine__",
) -> dict[str, Any]:
    with _facade.connect() as conn:
        _facade._ensure_tables(conn)
        existing = conn.execute(
            "SELECT * FROM routine_migration_quarantine WHERE source_kind=? AND source_id_hash=?",
            (source_kind, source_id_hash),
        ).fetchone()
        if existing is not None:
            return dict(existing)
        quarantine_id = _facade._id("quarantine")
        conn.execute(
            "INSERT INTO routine_migration_quarantine (quarantine_id,source_kind,source_id_hash,"
            "sealed_for,source_ref_enc,evidence_enc,reason_code,created_at) VALUES (?,?,?,?,?,?,?,?)",
            (quarantine_id, source_kind, source_id_hash, sealed_for,
             _facade.seal(sealed_for, _facade._json_bytes(source_reference)),
             _facade.seal(sealed_for, _facade._json_bytes(classifier_evidence)), reason_code, _facade._now()),
        )
        return dict(conn.execute(
            "SELECT * FROM routine_migration_quarantine WHERE quarantine_id=?", (quarantine_id,),
        ).fetchone())


def get_legacy_routine_id(*, source_kind: str, source_id: str) -> str | None:
    with _facade.connect() as conn:
        _facade._ensure_tables(conn)
        row = conn.execute(
            "SELECT routine_id FROM routine_legacy_links WHERE source_kind=? AND source_id=?",
            (source_kind, source_id),
        ).fetchone()
    return None if row is None or not row[0] else str(row[0])


def hidden_migrated_source_ids(
    *, source_kind: str, source_ids: list[str] | tuple[str, ...],
) -> set[str]:
    """Return only legacy rows covered by applied migration artifacts.

    Assigned rows have an exact legacy link. Quarantined rows remain sealed;
    their one-way source hash is enough to remove the corresponding legacy
    session from ordinary navigation without opening its private reference.
    """
    candidates = tuple(dict.fromkeys(str(value) for value in source_ids if value))
    if not candidates:
        return set()
    placeholders = ",".join("?" for _ in candidates)
    with _facade.connect() as conn:
        _facade._ensure_tables(conn)
        linked = conn.execute(
            f"SELECT source_id FROM routine_legacy_links "
            f"WHERE source_kind=? AND source_id IN ({placeholders})",
            (source_kind, *candidates),
        ).fetchall()
        hashes = {
            hashlib.sha256(f"{source_kind}:{source_id}".encode("utf-8")).hexdigest(): source_id
            for source_id in candidates
        }
        quarantined = conn.execute(
            f"SELECT source_id_hash FROM routine_migration_quarantine "
            f"WHERE source_kind=? AND status='quarantined' "
            f"AND source_id_hash IN ({placeholders})",
            (source_kind, *hashes),
        ).fetchall()
    hidden = {str(row[0]) for row in linked}
    hidden.update(hashes[str(row[0])] for row in quarantined if str(row[0]) in hashes)
    return hidden

