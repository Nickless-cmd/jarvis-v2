from __future__ import annotations

import inspect


def test_embedding_listing_accepts_explicit_private_scope_filters() -> None:
    from core.runtime.db_embeddings import list_embeddings

    parameters = inspect.signature(list_embeddings).parameters
    assert "user_id" in parameters
    assert "private_statuses" in parameters


def test_scope_filter_matches_alias_owned_rows(isolated_runtime, monkeypatch) -> None:
    """Kanonisk id skal matche raekker der staar paa kontoens Discord-subject.

    Maalt 22/12-2026: require_private_scope() returnerede det kanoniske id mens
    368.618 private_brain_records-raekker stod paa Discord-id'et — soegningen
    gav nul hits. Samme alias-moenster som db_sensory._scope_ids.
    """
    from core.runtime import db
    from core.runtime.db_embeddings import list_embeddings, upsert_embedding
    from core.runtime.db_private_brain import _ensure_private_brain_records_table

    with db.connect() as conn:
        _ensure_private_brain_records_table(conn)
        conn.execute(
            "INSERT INTO private_brain_records "
            "(record_id, summary, status, created_at, updated_at, user_id) "
            "VALUES ('r1', 'r1', 'active', 't', 't', 'discord-123')"
        )
        conn.commit()
    upsert_embedding(
        source_table="private_brain_records",
        source_id="r1",
        modality="inner",
        content_hash="r1",
        embedding_bytes=b"\x00" * 8,
        model_version="test",
    )
    monkeypatch.setattr(
        "core.services.routine_migration.resolve_canonical_identity",
        lambda token: "canon-1" if token in ("discord-123", "canon-1") else None,
    )
    monkeypatch.setattr(
        "core.services.routine_migration.canonical_identity_aliases",
        lambda canonical: ("canon-1", "discord-123") if canonical == "canon-1" else (),
    )
    rows = list_embeddings(
        source_tables=["private_brain_records"], user_id="canon-1"
    )
    assert [row["source_id"] for row in rows] == ["r1"]
    assert list_embeddings(
        source_tables=["private_brain_records"], user_id="canon-2"
    ) == []
