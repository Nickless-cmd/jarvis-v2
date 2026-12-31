"""One physical lookup, independent live consumers; no network or private fixtures."""
import contextvars
import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

import pytest

from core.identity import workspace_context as wc
from core.runtime import db_core, db_fts
from core.services import prompt_assembly_runtime as runtime, recall, scoped_recall_policy as policy
from core.services.prompt_sections import central_prompt_recall as central, central_recall_versions as versions


@pytest.fixture
def bound(tmp_path, monkeypatch):
    path = tmp_path / "memory.db"
    monkeypatch.setattr(db_core, "DB_PATH", path)
    monkeypatch.setattr(db_core, "close_pooled_connection", lambda: None)

    def connect():
        db = sqlite3.connect(path)
        db.row_factory = sqlite3.Row
        return db

    monkeypatch.setattr(db_core, "connect", connect)
    monkeypatch.setattr(db_fts, "connect", connect)
    monkeypatch.setattr(db_fts, "_equivalent_principals", lambda conn, uid: (uid,))
    monkeypatch.setattr(policy, "require_private_scope", lambda *a: wc.current_user_id())
    monkeypatch.setattr(recall, "require_private_scope", policy.require_private_scope)
    monkeypatch.setattr(recall, "recall_enabled", lambda: True)
    monkeypatch.setattr(runtime, "latest_user_msg_id", lambda session: 8)
    monkeypatch.setattr(runtime, "owner_prompt_cache_epoch", lambda uid: "e")
    monkeypatch.setattr("core.services.agentic_checkpoints._classified_source_restricted", lambda: False)
    monkeypatch.setattr(runtime, "visible_prompt_assembly_active", lambda: True)
    monkeypatch.delenv("JARVIS_CENTRAL_PROMPT_RECALL", raising=False)
    monkeypatch.setattr(recall, "_default_sources_for_query", lambda q: ["session_summary"])
    monkeypatch.setattr("core.services.recall_observability.emit_recall_outcome", lambda **kw: None)
    monkeypatch.setattr("core.services.memory_recall_telemetry.emit_recall_empty", lambda **kw: None)
    db = connect()
    db.executescript("""
        CREATE TABLE session_summaries(id INTEGER PRIMARY KEY, session_id, run_id, summary,
            key_topics, decisions_made, created_at);
        CREATE TABLE chat_messages(id INTEGER PRIMARY KEY, session_id, user_id, role, content, created_at);
        CREATE TABLE recall_ownership_quarantine(source_kind, source_id_hash);
        CREATE TABLE cognitive_chronicle_entries(id INTEGER PRIMARY KEY);
        CREATE TABLE noise(n);
        INSERT INTO chat_messages VALUES(8,'s','u','user','havn','2026');
    """)
    assert 'session_summaries_fts' in db_fts.ensure_fts_tables(db, force=True)
    db.execute("INSERT INTO session_summaries VALUES (1,'s','r','havn privat','x','x','2026')")
    db.commit()
    assert versions.install(db)
    calls = []
    real = db_fts.search_session_summaries

    def counted(query, *, limit):
        calls.append((query, limit, wc.current_user_id()))
        return real(query, limit=limit)

    monkeypatch.setattr(db_fts, "search_session_summaries", counted)
    token = wc.set_context(workspace_name="w", session_id="s", role="owner", user_id="u")
    try:
        yield db, calls
    finally:
        wc.reset_context(token)
        db.close()


def read(limit=5, q="havn", sid="s"):
    return central.lookup(q, limit=limit, session_id=sid)


def assembly():
    return central.assembly("havn", "s", 8)


def test_one_lookup_three_independent_selections_including_copied_context(bound, monkeypatch):
    db, calls = bound
    emissions = []
    monkeypatch.setattr("core.services.recall_observability.emit_recall_outcome",
                        lambda **kw: emissions.append(kw))
    with ThreadPoolExecutor(1) as pool, assembly():
        ctx = contextvars.copy_context()
        expected = pool.submit(ctx.run, read).result()
        assert "havn privat" in expected["results"][0]["text"]
        db.execute("INSERT INTO noise VALUES(1)")
        db.commit()
        changed = read()
        changed["results"][0]["text"] = "consumer-only"
        assert read() == expected
        assert calls == [("havn", 15, "u")]
        assert len(emissions) == 3
        assert all(m["delivery_status"] == "delivered" for m in emissions)
        # Explicit tool use is independent even if called while composing the prompt.
        assert recall.recall("havn", limit=5, session_id="s") == expected
    assert ctx.run(read) == expected
    with assembly():
        assert read() == expected
    assert len(calls) == 4


@pytest.mark.parametrize("sql", [
    "UPDATE session_summaries SET summary='havn rettet'",
    "DELETE FROM session_summaries",
    "UPDATE chat_messages SET user_id='other'",
    "INSERT INTO chat_messages VALUES (9,'s','other','user','x','x')",
    "INSERT INTO recall_ownership_quarantine VALUES ('chat_session','HASH')",
])
def test_other_connection_edits_and_revocation_win(bound, sql):
    import hashlib
    db, calls = bound
    with assembly():
        before = read()
        assert before["count"] == 1
        with closing(sqlite3.connect(db_core.DB_PATH)) as writer:
            writer.execute(sql.replace("HASH", hashlib.sha256(b"s").hexdigest()))
            writer.commit()
        after = read()
        assert after == recall.recall("havn", session_id="s", limit=5)
        assert "privat" not in after["text"]
        assert len(calls) == 3


def test_compact_is_not_slice_of_larger_pool_including_foreign_hits(bound):
    db, calls = bound
    db.execute("DELETE FROM session_summaries")
    db.executemany("INSERT INTO session_summaries VALUES (?,?,'r','havn','x','x','2026')",
                   [(n, "foreign" if n <= 210 else "s") for n in range(1, 216)])
    db.execute("INSERT INTO chat_messages VALUES(9,'foreign','other','user','x','2026')")
    db.commit()
    ordinary = [recall.recall("havn", limit=lim, session_id="s") for lim in (3, 5)]
    assert [r["count"] for r in ordinary] == [0, 1]
    calls.clear()
    with assembly():
        assert [read(3), read(), read()] == [ordinary[0], ordinary[1], ordinary[1]]
    assert [c[1] for c in calls] == [10, 15]


def test_scope_and_version_proof_required(bound, monkeypatch):
    db, calls = bound
    with assembly():
        baseline = read()
        token = wc.set_context(workspace_name="w", session_id="s", user_id="foreign", role="member")
        try:
            assert read()["count"] == 0
        finally:
            wc.reset_context(token)
        monkeypatch.setattr(runtime, "owner_prompt_cache_epoch", lambda uid: "changed")
        assert read() == baseline
        monkeypatch.setattr(runtime, "latest_user_msg_id", lambda session: 9)
        read()
        assert len(calls) == 4
    monkeypatch.setattr(runtime, "latest_user_msg_id", lambda session: 8)
    with assembly():
        read()
        name = db.execute("SELECT name FROM sqlite_master WHERE type='trigger' "
                          "AND name LIKE 'central_recall_%' AND tbl_name='chat_messages'").fetchone()[0]
        db.execute('DROP TRIGGER "' + name + '"')
        db.commit()
        read()
        read()
    assert len(calls) == 7


def test_disabled_and_unknown_generation_keep_live_path(bound, monkeypatch):
    _, calls = bound
    monkeypatch.setenv("JARVIS_CENTRAL_PROMPT_RECALL", "0")
    with assembly():
        assert read() == read()
    monkeypatch.delenv("JARVIS_CENTRAL_PROMPT_RECALL")
    monkeypatch.setattr(runtime, "owner_prompt_cache_epoch", lambda uid: None)
    with assembly():
        assert read() == read()
    assert len(calls) == 4


def test_private_search_reuses_only_math_and_rechecks_index_owner_status_and_text(bound, monkeypatch):
    import numpy as np
    from core.services import semantic_memory as sm, semantic_vector_index as vi
    from core.runtime import db_embeddings

    monkeypatch.setattr(recall, "_default_sources_for_query", lambda q: ["private_brain"])
    monkeypatch.setattr(sm, "_default_sources_registered", lambda: None)
    monkeypatch.setattr(sm, "_memory_model_version", lambda: "v")
    monkeypatch.setattr(vi, "enabled", lambda: True)
    idx = vi.SemanticVectorIndex(version="v", dim=2)
    monkeypatch.setattr(vi, "get", lambda v: idx)
    vec = np.array([1., 0.], dtype=np.float32)
    monkeypatch.setattr(sm, "_memory_embed_text", lambda q: vec)
    monkeypatch.setattr(db_embeddings, "_scope_ids", lambda u: (u,))
    monkeypatch.setattr("core.runtime.db.connect", db_core.connect)
    db, _ = bound
    db.execute("CREATE TABLE private_brain_records(record_id, user_id, status, summary)")
    db.execute("INSERT INTO private_brain_records VALUES('p','u','active','havn privat')")
    db.commit()

    def resolve(key):
        with closing(db_core.connect()) as conn:
            return dict(conn.execute("SELECT * FROM private_brain_records WHERE record_id=?", (key,)).fetchone())

    table = "private_brain_records"
    monkeypatch.setitem(sm._RESOLVERS, table, resolve)
    original, searches = idx.search, []

    def search(*args, **kw):
        searches.append(kw["keep"])
        return original(*args, **kw)

    monkeypatch.setattr(idx, "search", search)
    idx.apply([(table, "p", "text", "v1", vec, "u")])
    with assembly():
        assert "havn privat" in read()["text"]
        for field, value, seen in [("summary", "havn ændret", True), ("status", "archived", False),
                                   ("status", "active", True), ("user_id", "other", False),
                                   ("user_id", "u", True)]:
            db.execute(f"UPDATE private_brain_records SET {field}=?", (value,))
            db.commit()
            assert ("havn ændret" in read()["text"]) == seen
        assert searches == [100]
        idx.apply([(table, "p", "text", "v2", -vec, "u")])
        assert read()["count"] == 0
        assert searches == [100, 100]


def test_brain_files_rechecked_and_time_scores_recomputed(bound, tmp_path, monkeypatch):
    from types import SimpleNamespace
    from core.services import jarvis_brain as jb

    monkeypatch.setattr(recall, "_default_sources_for_query", lambda q: ["brain"])
    monkeypatch.setattr("core.identity.owner_resolver.owner_user_id", lambda: "u")
    index = tmp_path / "brain.sqlite"
    with closing(sqlite3.connect(index)) as conn:
        conn.executescript("CREATE TABLE brain_index(id,path,visibility);"
                           "INSERT INTO brain_index VALUES ('b','memo.md','personal');")
    path = tmp_path / "memo.md"
    path.write_text("havn A")
    calls, searches = [], []

    def search(**kwargs):
        searches.append(kwargs["visibility_ceiling"])
        return [(0.8 - 0.02 * len(searches), "b")]

    def entry(eid):
        calls.append(eid)
        return SimpleNamespace(title="note", content=path.read_text())

    monkeypatch.setattr(jb, "index_db_path", lambda: index)
    monkeypatch.setattr(jb, "_workspace_root", lambda: tmp_path)
    monkeypatch.setattr(jb, "search_brain_scored", search)
    monkeypatch.setattr(jb, "read_entry", entry)
    with assembly():
        assert read()["results"][0]["score"] != read()["results"][0]["score"]
        assert calls == ["b"]
        path.write_text("havn B ændret")
        assert "ændret" in read()["text"]
        path.unlink()
        assert read()["count"] == 0
    assert len(searches) == 4 and len(calls) == 3


def test_workspace_live_filters_and_changed_query_vector(bound, monkeypatch):
    import numpy as np
    from core.services.prompt_sections import central_recall_candidates as raw

    matrix = np.eye(2)
    matrix.setflags(write=False)
    q = np.array([1., 0.])
    calls = []

    def compute():
        calls.append(1)
        return matrix @ q

    def source(query, limit):
        scores = raw.workspace_scores(matrix, q, compute)
        score = scores[0]
        scores[0] = 0.
        return [{"source": "workspace", "score": score, "text": "havn", "ref": "a"}]

    monkeypatch.setattr(recall, "_default_sources_for_query", lambda q: ["workspace"])
    monkeypatch.setitem(recall.SOURCE_FUNCS, "workspace", source)
    with assembly():
        assert read() == read()
        assert len(calls) == 1
        q[0] = 0.7
        read()
        assert len(calls) == 2


@pytest.mark.parametrize("compact", [False, True])
def test_three_prompt_sections_match_direct_render_and_side_effects(bound, monkeypatch, capsys, compact):
    import json
    from core.services import contextual_resolution as cr, contextual_resolution_chat as chat
    from core.services import contextual_resolution_code as code, contextual_resolution_continuity as kont
    from core.services import frame_timing
    from core.services.prompt_sections import memory_recall as bundle

    _, calls = bound
    effects = []
    for module in (chat, code):
        monkeypatch.setattr(module, "contextual_resolution_enabled", lambda: True)
    monkeypatch.setattr(code, "_in_code_scope", lambda: True)
    for name in ("_milestone_candidates", "_open_loop_candidates", "_thread_candidates"):
        monkeypatch.setattr(cr, name, lambda *args, **kw: [])
    monkeypatch.setattr(cr, "_aktuelt_besked_id", lambda sid: "8")
    monkeypatch.setattr(kont, "current_message_id", lambda sid: "8")
    monkeypatch.setattr(kont, "prior_for", lambda **kw: None)
    monkeypatch.setattr(kont, "record_selection", lambda **kw: effects.append(("selection", kw)))
    monkeypatch.setattr(kont, "record_injection", lambda **kw: effects.append(("injection", kw)))
    monkeypatch.setattr("core.services.prompt_protected_sections.register",
                        lambda *args: effects.append(("protected", args)))
    monkeypatch.setattr(bundle, "_recent_tool_recall_lines", lambda *args, **kw: ["tool result"])

    def associate(user_message, results, *, limit):
        effects.append(("associate", limit))
        return "association " + results[0]["text"], [results[0]]

    monkeypatch.setattr("core.services.associative_recall.build_same_turn_association_section", associate)

    def render():
        effects.clear()
        main = bundle._visible_memory_recall_bundle_section(session_id="s", user_message="havn", compact=compact)
        return (main, chat.build_chat_mode_contract_section("havn", "s"),
                code.build_code_mode_contract_section("havn", "s"), effects.copy())

    ordinary = render()
    assert len(calls) == 3
    assert ordinary[0].count("havn privat") == 1 and "tool result" in ordinary[0]
    assert "CHAT-KONTRAKT" in ordinary[1] and "CODE-KONTRAKT" in ordinary[2]
    assert [k for k, _ in effects] == ["associate", "selection", "injection", "protected", "protected"]
    calls.clear()
    with frame_timing.assembly("post_tool"), assembly():
        assert render() == ordinary
    assert [row[1] for row in calls] == ([10, 15] if compact else [15])
    events = [json.loads(line.split(" ", 1)[1]) for line in capsys.readouterr().err.splitlines()
              if line.startswith("prompt-central-recall ")]
    assert len(events) == 3 and all(e["phase"] == "post_tool" and "havn" not in str(e) for e in events)
    assert sum("session_summary" in e["shared"] for e in events) == (1 if compact else 2)


def test_partial_exception_timeout_and_late_worker_cannot_supply_next_call(bound, monkeypatch):
    _, calls = bound
    release, finished = threading.Event(), threading.Event()
    real = recall.recall
    monkeypatch.setattr(recall, "_default_sources_for_query", lambda q: ["session_summary", "brain"])

    def fail(*args):
        raise RuntimeError("source failed")

    def late(*args):
        try:
            assert release.wait(5)
            return central.collect("brain", lambda: 1, lambda: [{"text": "old"}])
        finally:
            finished.set()

    monkeypatch.setitem(recall.SOURCE_FUNCS, "brain", fail)
    with assembly():
        assert read()["errors"] == {"brain": "source failed"}
        monkeypatch.setitem(recall.SOURCE_FUNCS, "brain", late)
        monkeypatch.setattr(recall, "recall", lambda *a, **kw: real(*a, deadline_s=0.15, **kw))
        try:
            assert read()["delivery_status"] == "partial"
            monkeypatch.setattr(recall, "_default_sources_for_query", lambda q: ["brain"])
            assert read()["delivery_status"] == "timeout"
        finally:
            release.set()
        assert finished.wait(2)
        monkeypatch.setattr(recall, "recall", real)
        monkeypatch.setattr(recall, "_default_sources_for_query", lambda q: ["session_summary", "brain"])
        monkeypatch.setitem(recall.SOURCE_FUNCS, "brain", lambda *a: central.collect("brain", lambda: 1, list))
        normal = read()
        assert normal["delivery_status"] == "delivered" and normal["count"] == 1
        assert read() == normal
        assert len(calls) == 3


def test_chronicle_change_and_tied_duplicate_prefix_keep_each_fusion(bound, monkeypatch):
    from core.services import chronicle_engine as chron
    db, _ = bound
    calls = []
    db.execute("ALTER TABLE cognitive_chronicle_entries ADD COLUMN narrative")
    prefix = "havn " * 22
    db.execute("INSERT INTO cognitive_chronicle_entries VALUES (1,?)", (prefix + "old",))
    db.execute("INSERT INTO cognitive_chronicle_entries VALUES (2,?)", (prefix + "duplicate",))
    db.execute("INSERT INTO cognitive_chronicle_entries VALUES (3,'havn other')")
    db.commit()

    def recent(*, limit):
        calls.append(limit)
        with closing(db_core.connect()) as conn:
            return [dict(row) for row in conn.execute("SELECT * FROM cognitive_chronicle_entries ORDER BY id")]

    monkeypatch.setattr(chron, "list_cognitive_chronicle_entries", recent)
    monkeypatch.setattr(recall, "_default_sources_for_query", lambda q: ["chronicle"])
    baseline = read()
    assert baseline["count"] == 2 and "old" in baseline["text"] and "duplicate" not in baseline["text"]
    with assembly():
        assert read() == read() == baseline
        db.execute("UPDATE cognitive_chronicle_entries SET narrative='havn new' WHERE id=1")
        db.commit()
        assert "new" in read()["text"]
    assert calls == [20] * 3


def test_disabled_and_denied_consumer_skip_work_and_never_see_previous_text(bound, monkeypatch):
    from core.services.prompt_sections import memory_recall as bundle
    _, calls = bound

    def denied(*a):
        raise policy.MissingRecallScope()

    with assembly():
        assert read()["count"] == 1
        monkeypatch.setattr("core.services.agentic_checkpoints._classified_source_restricted", lambda: True)
        assert bundle._visible_memory_recall_bundle_section(session_id="s", user_message="havn", compact=False) is None
        monkeypatch.setattr(recall, "require_private_scope", denied)
        assert read()["delivery_status"] == "error"
        monkeypatch.setattr(recall, "recall_enabled", lambda: False)
        assert read()["status"] == "disabled"
    assert len(calls) == 1


def test_real_private_resolver_one_live_batch_per_consumer_in_index_order(bound, monkeypatch):
    import numpy as np
    from core.runtime import db_private_brain as pb
    from core.services import semantic_memory as sm, semantic_vector_index as vi

    db, _ = bound
    pb._ensure_private_brain_records_table(db)
    keys = ["Z", "M", "A"]
    db.executemany("INSERT INTO private_brain_records(record_id,summary,user_id,created_at,updated_at) "
                   "VALUES(?,?,?,'1','1')", [(k, "havn " + k, "u") for k in keys] + [("X", "havn X", "other")])
    db.commit()
    queries = []

    def counted():
        conn = db_core.connect()
        conn.set_trace_callback(lambda s: queries.append(s) if "SELECT * FROM private_brain_records" in s else None)
        return conn

    monkeypatch.setattr(pb, "connect", counted)
    monkeypatch.setattr("core.runtime.db.connect", db_core.connect)
    monkeypatch.setattr("core.runtime.db_embeddings._scope_ids", lambda u: (u,))
    monkeypatch.setattr(recall, "_default_sources_for_query", lambda q: ["private_brain"])
    monkeypatch.setattr(sm, "_RESOLVERS", {})
    monkeypatch.setattr(sm, "_LISTERS", {})
    monkeypatch.setattr(sm, "_memory_model_version", lambda: "v")
    monkeypatch.setattr(vi, "enabled", lambda: True)
    idx = vi.SemanticVectorIndex(version="v", dim=2)
    monkeypatch.setattr(vi, "get", lambda v: idx)
    monkeypatch.setattr(sm, "_memory_embed_text", lambda q: np.array([1., 0.], dtype=np.float32))
    idx.apply([("private_brain_records", k, "text", "v1", np.array([1., i / 10], dtype=np.float32), "u")
               for i, k in enumerate(keys + ["X"])])
    expected = read()
    assert [r["ref"] for r in expected["results"]] == keys and len(queries) == 3
    queries.clear()
    with assembly():
        assert read() == expected
        db.execute("UPDATE private_brain_records SET status='archived' WHERE record_id='M'")
        db.commit()
        assert [r["ref"] for r in read()["results"]] == ["Z", "A"]
    assert len(queries) == 2 and all("user_id =" in sql for sql in queries)


def test_revision_install_only_by_idle_api_and_transactional_rollback(bound, monkeypatch):
    from core.services import assembly_prewarm, visible_stream_gate
    db, calls = bound
    db.execute("DROP TRIGGER central_recall_chat_messages_update")
    db.commit()
    assert versions.stamp("session_summary") is None
    monkeypatch.setattr(assembly_prewarm, "assembly_prewarm_enabled", lambda: True)
    monkeypatch.setenv("JARVIS_ENABLE_RUNTIME_SERVICES", "1")
    monkeypatch.setattr(visible_stream_gate, "visible_streaming", lambda: False)
    assert not versions.prepare()
    monkeypatch.setenv("JARVIS_ENABLE_RUNTIME_SERVICES", "0")
    monkeypatch.setattr(visible_stream_gate, "visible_streaming", lambda: True)
    assert not versions.prepare()
    monkeypatch.setattr(visible_stream_gate, "visible_streaming", lambda: False)
    assert versions.prepare()
    before = versions.stamp("session_summary")
    assert before and versions.prepare() and versions.stamp("session_summary") == before
    with assembly():
        expected = read()
        db.execute("DELETE FROM session_summaries")
        db.rollback()
        assert expected == read() and len(calls) == 1
        assert versions.stamp("session_summary") == before
