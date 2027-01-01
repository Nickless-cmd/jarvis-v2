"""Embeddings store — unified vector index across all memory surfaces.

Stores a single embedding per (source_table, source_id). On re-embed,
the row is overwritten. Embedding payload is stored as raw float32 bytes
so numpy can parse it back cheaply.

Used by core.services.semantic_memory for cross-surface recall.
"""
from __future__ import annotations

import logging
import sqlite3
from datetime import UTC, datetime
from typing import Any

from core.runtime.db import connect

logger = logging.getLogger(__name__)


def _ensure_memory_embeddings_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS memory_embeddings (
            source_table TEXT NOT NULL,
            source_id TEXT NOT NULL,
            modality TEXT NOT NULL,
            content_hash TEXT NOT NULL,
            embedding BLOB NOT NULL,
            model_version TEXT NOT NULL,
            indexed_at TEXT NOT NULL,
            PRIMARY KEY (source_table, source_id)
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_memory_embeddings_modality "
        "ON memory_embeddings (modality, indexed_at DESC)"
    )
    # Baggrundsopdateringen henter kun ændringer og tæller gyldige vektorer.
    # Selve vektoren er ikke med i dette indeks.
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_memory_embeddings_refresh "
        "ON memory_embeddings (model_version, indexed_at, length(embedding))"
    )


def upsert_embedding(
    *,
    source_table: str,
    source_id: str,
    modality: str,
    content_hash: str,
    embedding_bytes: bytes,
    model_version: str,
) -> None:
    """Insert or overwrite the embedding for a given source row."""
    now_iso = datetime.now(UTC).isoformat()
    with connect() as conn:
        _ensure_memory_embeddings_table(conn)
        conn.execute(
            """
            INSERT INTO memory_embeddings (
                source_table, source_id, modality, content_hash,
                embedding, model_version, indexed_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(source_table, source_id) DO UPDATE SET
                modality = excluded.modality,
                content_hash = excluded.content_hash,
                embedding = excluded.embedding,
                model_version = excluded.model_version,
                indexed_at = excluded.indexed_at
            """,
            (
                source_table,
                source_id,
                modality,
                content_hash,
                embedding_bytes,
                model_version,
                now_iso,
            ),
        )
        conn.commit()


def get_embedding(
    source_table: str, source_id: str
) -> dict[str, Any] | None:
    with connect() as conn:
        _ensure_memory_embeddings_table(conn)
        row = conn.execute(
            "SELECT * FROM memory_embeddings "
            "WHERE source_table = ? AND source_id = ?",
            (source_table, source_id),
        ).fetchone()
    if row is None:
        return None
    return dict(row)


def delete_embedding(source_table: str, source_id: str) -> None:
    with connect() as conn:
        _ensure_memory_embeddings_table(conn)
        conn.execute(
            "DELETE FROM memory_embeddings "
            "WHERE source_table = ? AND source_id = ?",
            (source_table, source_id),
        )
        conn.commit()


def _scope_ids(user_id: str) -> tuple[str, ...]:
    """Alle lagrede principaler for én konto — kanonisk id OG dets eksterne login.

    Maalt 22/12-2026: `require_private_scope()` returnerer det kanoniske id
    (cec46ec0…) mens 368.618 raekker i private_brain_records stadig staar paa
    Discord-id'et (1246415163603816499). Filtret matchede derfor nul raekker.
    Samme moenster som db_sensory._scope_ids: resolve foerst, derefter aliases
    paa det kanoniske — en ulæselig kaede maa aldrig gøre soegningen bredere
    end den ene identitet vi faktisk har.
    """
    try:
        from core.services.routine_migration import (
            canonical_identity_aliases,
            resolve_canonical_identity,
        )

        canonical = resolve_canonical_identity(user_id) or user_id
        return canonical_identity_aliases(canonical) or (canonical,)
    except Exception:
        logger.debug("db_embeddings: alias-opslag fejlede for user_id", exc_info=True)
        return (user_id,)


def _embedding_filter(
    *,
    modalities: list[str] | None,
    source_tables: list[str] | None,
    user_id: str | None,
    private_statuses: tuple[str, ...] | None,
) -> tuple[str, list[Any]]:
    """WHERE-klausul + parametre. Delt af list_embeddings og iter_embedding_batches,
    saa begge afgraenser PRAECIS ens (privat scope maa ikke kunne afvige)."""
    where: list[str] = []
    params: list[Any] = []
    if modalities:
        placeholders = ",".join("?" for _ in modalities)
        where.append(f"modality IN ({placeholders})")
        params.extend(modalities)
    if source_tables:
        placeholders = ",".join("?" for _ in source_tables)
        where.append(f"source_table IN ({placeholders})")
        params.extend(source_tables)
    if user_id:
        ids = _scope_ids(user_id)
        id_placeholders = ",".join("?" for _ in ids)
        requested = set(source_tables or ())
        scoped: list[str] = []
        if "private_brain_records" in requested:
            statuses = private_statuses or ("active", "settling", "fading", "completed")
            placeholders = ",".join("?" for _ in statuses)
            scoped.append(
                "(source_table='private_brain_records' AND EXISTS ("
                "SELECT 1 FROM private_brain_records p "
                "WHERE p.record_id=memory_embeddings.source_id "
                f"AND p.user_id IN ({id_placeholders}) AND p.status IN ({placeholders})))"
            )
            params.extend([*ids, *statuses])
        if "sensory_memories" in requested:
            scoped.append(
                "(source_table='sensory_memories' AND EXISTS ("
                "SELECT 1 FROM sensory_memories s "
                f"WHERE s.id=memory_embeddings.source_id AND s.user_id IN ({id_placeholders})))"
            )
            params.extend(ids)
        # A scoped private query never admits an unregistered source by accident.
        where.append(f"({' OR '.join(scoped)})" if scoped else "0")
    return (f"WHERE {' AND '.join(where)}" if where else ""), params


def list_embeddings(
    *,
    modalities: list[str] | None = None,
    source_tables: list[str] | None = None,
    limit: int | None = None,
    user_id: str | None = None,
    private_statuses: tuple[str, ...] | None = None,
) -> list[dict[str, Any]]:
    """Return raw embedding rows (including blobs). Caller decodes.

    Henter ALLE matchende raekker i hukommelsen og sorterer dem — brug
    ``iter_embedding_batches`` til en soegning over en stor tabel."""
    clause, params = _embedding_filter(
        modalities=modalities, source_tables=source_tables,
        user_id=user_id, private_statuses=private_statuses,
    )
    limit_clause = f"LIMIT {int(limit)}" if limit else ""
    query = (
        f"SELECT * FROM memory_embeddings {clause} "
        f"ORDER BY indexed_at DESC {limit_clause}"
    )
    with connect() as conn:
        _ensure_memory_embeddings_table(conn)
        rows = conn.execute(query, params).fetchall()
    return [dict(r) for r in rows]


def _scan_query(
    *,
    modalities: list[str] | None = None,
    source_tables: list[str] | None = None,
    user_id: str | None = None,
    private_statuses: tuple[str, ...] | None = None,
) -> tuple[str, list[Any]]:
    """SQL til en blob-scanning. BEVIDST uden ORDER BY.

    MAALT 21/12-2026 paa CT105 (109.549 raekker, 321 MB): ``SELECT * … ORDER BY
    indexed_at`` tog 26,7 s, fordi SQLite sorterer alle raekker INKLUSIVE blobs i et
    midlertidigt B-trae; samme forespoergsel uden ORDER BY tog 0,94 s. En top-k-soegning
    behoever ingen raekkefoelge."""
    clause, params = _embedding_filter(
        modalities=modalities, source_tables=source_tables,
        user_id=user_id, private_statuses=private_statuses,
    )
    return f"SELECT * FROM memory_embeddings {clause}", params


def iter_embedding_batches(
    *,
    modalities: list[str] | None = None,
    source_tables: list[str] | None = None,
    user_id: str | None = None,
    private_statuses: tuple[str, ...] | None = None,
    batch_size: int = 2048,
):
    """Generator af blokke (lister af raekke-dicts) — aldrig hele tabellen paa een gang.

    Forbindelsen holdes aaben mens generatoren er i gang; kalderen maa ikke slaa op i
    databasen UNDER iterationen (resolv hits bagefter)."""
    sql, params = _scan_query(
        modalities=modalities, source_tables=source_tables,
        user_id=user_id, private_statuses=private_statuses,
    )
    size = max(1, int(batch_size))
    with connect() as conn:
        _ensure_memory_embeddings_table(conn)
        cur = conn.execute(sql, params)
        while True:
            rows = cur.fetchmany(size)
            if not rows:
                break
            yield [dict(r) for r in rows]


def count_embeddings(
    *,
    modality: str | None = None,
    source_table: str | None = None,
) -> int:
    where: list[str] = []
    params: list[Any] = []
    if modality:
        where.append("modality = ?")
        params.append(modality)
    if source_table:
        where.append("source_table = ?")
        params.append(source_table)
    clause = f"WHERE {' AND '.join(where)}" if where else ""
    with connect() as conn:
        _ensure_memory_embeddings_table(conn)
        row = conn.execute(
            f"SELECT COUNT(*) AS c FROM memory_embeddings {clause}",
            params,
        ).fetchone()
    return int(row["c"] if row else 0)


def list_indexed_source_ids(source_table: str) -> set[str]:
    """Return the set of source_ids already indexed for a given table."""
    with connect() as conn:
        _ensure_memory_embeddings_table(conn)
        rows = conn.execute(
            "SELECT source_id FROM memory_embeddings WHERE source_table = ?",
            (source_table,),
        ).fetchall()
    return {str(r["source_id"]) for r in rows}
