from __future__ import annotations

import numpy as np


def test_private_candidate_checks_scale_with_ids_and_stay_live(monkeypatch):
    """A broad status scan must not run on every access check."""
    import sqlite3
    from contextlib import closing

    from core.runtime import db, db_private_brain
    from core.services import semantic_memory as semantic

    with closing(sqlite3.connect(":memory:")) as conn:
        conn.row_factory = sqlite3.Row
        db_private_brain._ensure_private_brain_records_table(conn)
        insert = ("INSERT INTO private_brain_records "
                  "(record_id,user_id,status,created_at,updated_at) VALUES (?,?,?,'t','t')")
        conn.executemany(insert, ((str(i), "me", "active") for i in range(5000)))
        conn.executemany(insert, [
            ("external", "linked", "settling"), ("done", "me", "completed"),
            ("fade", "me", "fading"), ("hidden", "me", "archived"),
            ("foreign", "other", "active"), ("unowned", None, "active"),
        ])
        conn.commit()
        monkeypatch.setattr(db, "connect", lambda: conn)
        ids = ["42", "42", "external", "done", "fade", "hidden", "foreign", "unowned"]
        ids.extend(f"absent{i}" for i in range(92))

        def allowed():
            return semantic._authorized_private_ids("private_brain_records", ids, ("me", "linked"))

        steps = []
        conn.set_progress_handler(lambda: steps.append(1), 100)
        assert allowed() == {"42", "external", "done", "fade"}
        conn.set_progress_handler(None, 0)
        assert len(steps) < 150  # 100 indexed probes, even with 5,000 active rows.
        conn.execute("UPDATE private_brain_records SET user_id='other' WHERE record_id='42'")
        conn.execute("UPDATE private_brain_records SET status='archived' WHERE record_id='done'")
        conn.execute("DELETE FROM private_brain_records WHERE record_id='external'")
        conn.commit()
        assert allowed() == {"fade"}
        assert semantic._authorized_private_ids("private_brain_records", ids, ()) == set()


def test_private_embeddings_are_scoped_before_top_k(isolated_runtime, monkeypatch):
    from core.runtime import db
    from core.runtime.db_embeddings import upsert_embedding
    from core.runtime.db_private_brain import _ensure_private_brain_records_table
    from core.services import semantic_memory as semantic

    with db.connect() as conn:
        _ensure_private_brain_records_table(conn)
        for record_id, user_id, status in (
            ("mine-active", "u1", "active"),
            ("mine-archived", "u1", "archived"),
            ("other-active", "u2", "active"),
        ):
            conn.execute(
                "INSERT INTO private_brain_records "
                "(record_id, summary, status, created_at, updated_at, user_id) "
                "VALUES (?, ?, ?, 't', 't', ?)",
                (record_id, record_id, status, user_id),
            )
        conn.commit()
    vectors = {
        "mine-active": np.array([0.8, 0.2], dtype=np.float32),
        "mine-archived": np.array([1.0, 0.0], dtype=np.float32),
        "other-active": np.array([1.0, 0.0], dtype=np.float32),
    }
    for record_id, vector in vectors.items():
        upsert_embedding(
            source_table="private_brain_records", source_id=record_id,
            modality="inner", content_hash=record_id,
            embedding_bytes=semantic._encode_vector(vector), model_version="test",
        )
    monkeypatch.setattr(semantic, "require_private_scope", lambda: "u1")
    monkeypatch.setattr(
        semantic, "_embed_ollama", lambda query: np.array([1.0, 0.0], dtype=np.float32)
    )

    hits = semantic.search(
        "query", source_tables=["private_brain_records"], limit=1, min_score=0
    )
    assert [hit["source_id"] for hit in hits] == ["mine-active"]


def test_recall_memories_omits_unresolvable_hits(monkeypatch):
    from core.tools import recall_memory_tools as tools

    monkeypatch.setattr(tools, "recall_enabled", lambda: True)
    monkeypatch.setattr(tools.semantic_memory, "search", lambda *args, **kwargs: [{
        "source_id": "opaque", "source_table": "private_brain_records",
        "record": None, "score": 1.0,
    }])
    monkeypatch.setattr(tools.semantic_memory, "get_stats", lambda: {})
    assert tools._exec_recall_memories({"query": "x"})["items"] == []
