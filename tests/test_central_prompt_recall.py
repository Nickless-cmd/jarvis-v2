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
        conn.executescript("CREATE TABLE brain_index(id,path,visibility,status);"
                           "INSERT INTO brain_index VALUES ('b','memo.md','personal','active');")
    path = tmp_path / "memo.md"
    path.write_text("havn A")
    calls, searches = [], []

    def search(**kwargs):
        searches.append(kwargs["visibility_ceiling"])
        return [(0.8 - 0.02 * len(searches), "b")]

    def entry(file):
        calls.append("b")
        return {"id": "b", "title": "note", "visibility": "personal", "status": "active"}, file.read_text()

    monkeypatch.setattr(jb, "index_db_path", lambda: index)
    monkeypatch.setattr(jb, "_workspace_root", lambda: tmp_path)
    monkeypatch.setattr(jb, "search_brain_scored", search)
    monkeypatch.setattr(jb, "parse_frontmatter", entry)
    monkeypatch.setattr(jb, "entry_from_frontmatter", lambda fm, body: SimpleNamespace(**fm, content=body))
    with assembly():
        assert read()["results"][0]["score"] != read()["results"][0]["score"]
        assert calls == ["b"]
        path.write_text("havn B ændret")
        assert "ændret" in read()["text"]
        path.unlink()
        assert read()["count"] == 0
    assert len(searches) == 4 and len(calls) == 2  # Deleted files never reach the parser.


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
def test_three_prompt_sections_match_direct_render_and_side_effects(bound, chat_search, monkeypatch, capsys, compact):
    import json
    from core.services import contextual_resolution as cr, contextual_resolution_chat as chat
    from core.services import contextual_resolution_code as code, contextual_resolution_continuity as kont
    from core.services import frame_timing
    from core.services.prompt_sections import memory_recall as bundle

    _, calls = bound
    _, queries = chat_search
    monkeypatch.setattr(recall, "_default_sources_for_query", lambda q: ["session_summary", "chat"])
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
    assert queries.count("rank") == 3
    queries.clear()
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
    assert sum("chat" in e["shared"] for e in events) == (1 if compact else 2)
    assert queries.count("rank") == (2 if compact else 1)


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


@pytest.fixture
def worker_target(bound, monkeypatch):
    from types import SimpleNamespace
    from core.runtime import db
    from core.services import inbox_binding
    from core.services.visible_runs_sections import prompt_scope as ps

    conn, calls = bound
    conn.executescript("""
        CREATE TABLE chat_sessions(session_id, owner_user_id, kind, archived, workspace_kind, workspace_root);
        INSERT INTO chat_sessions VALUES('s','account','code',0,'project','/p');
    """)
    user = dict(role="owner", workspace="w")
    monkeypatch.setattr(db, "get_user_row", lambda uid: user if uid == "account" else None)
    canonical = lambda uid: "account" if uid == "u" else uid
    monkeypatch.setattr(inbox_binding, "canonical_owner", canonical)
    monkeypatch.setattr(policy, "require_private_scope", lambda *_: canonical(wc.current_user_id()))
    monkeypatch.setattr(db_fts, "_equivalent_principals", lambda conn, uid: ("account", "u"))
    run = SimpleNamespace(run_id="r", session_id="s", user_id="u", origin="interactive",
                          surface="desk", tool_scope="code", autonomous=False, local_tool_exec=False)
    token = wc.set_context(workspace_name="w", session_id="", user_id="u", role="owner",
                           channel="desk", enhed="d", app_id="a")
    try:
        target = ps.capture_prompt_target(run, "code")
        assert target is not None
        yield target, calls, user
    finally:
        wc.reset_context(token)


def rebuild(monkeypatch, target, builder, *, scope="code", actor="u", sid="s"):
    from core.services import visible_runs
    monkeypatch.setattr(visible_runs, "_build_visible_input", lambda *a, **k: builder())
    return visible_runs._build_visible_input_with_scope(
        scope, "havn", run_user_id=actor, session_id=sid, caller_phase="post_tool",
        prompt_target=target,
    )


def test_desk_rebuild_after_sse_shares_only_in_one_assembly(worker_target, monkeypatch):
    import asyncio
    from core.services import run_autonomy_context as ctx
    from core.tools.tool_scoping import current_tool_scope
    target, calls, _ = worker_target

    def build():
        assert wc.current_session_id() == ""  # never set a live session for unrelated readers
        assert ctx.current_run_id() == "r" and current_tool_scope() == "code"
        with assembly(), ThreadPoolExecutor(1) as pool:
            selected = pool.submit(contextvars.copy_context().run, read).result()
            assert read() == selected == read()
            return selected

    async def run_two():
        a = await asyncio.to_thread(rebuild, monkeypatch, target, build)
        assert len(calls) == 1
        b = await asyncio.to_thread(rebuild, monkeypatch, target, build)
        assert a == b and len(calls) == 2

    asyncio.run(run_two())
    assert not ctx.current_run_id() and not current_tool_scope() and not wc.current_session_id()


@pytest.mark.parametrize("change", ["user_id", "session_id", "role", "workspace_name", "enhed",
                                    "app_id", "channel", "blank", "run", "tool", "actor",
                                    "sid", "message", "deleted", "owner", "archive", "root",
                                    "revoked", "local", "autonomous"])
def test_worker_conflict_never_shares(worker_target, bound, monkeypatch, change):
    from core.services import run_autonomy_context as ctx
    from core.tools.tool_scoping import set_local_exec, reset_local_exec
    target, _, user = worker_target
    conn, _ = bound
    fields = dict(user_id="u", session_id="", role="owner", workspace_name="w",
                  channel="desk", enhed="d", app_id="a")
    if change in fields:
        fields[change] = "other"
    if change == "blank":
        fields = dict(workspace_name="w")
    if change in ("owner", "archive", "root"):
        expr = {"owner": "owner_user_id='other'", "archive": "archived=1",
                "root": "workspace_root='/other'"}[change]
        conn.execute(f"UPDATE chat_sessions SET {expr}")
        conn.commit()
    if change == "revoked":
        user["role"] = "member"
    if change == "deleted":
        user["deleted_at"] = "now"
    if change == "message":
        monkeypatch.setattr(runtime, "latest_user_msg_id", lambda _: 9)
    token = wc.set_context(**fields)
    local = set_local_exec(change == "local")
    auto = ctx.set_autonomous(change == "autonomous")
    try:
        with ctx.run_identity_scope("foreign" if change == "run" else ""):
            assert rebuild(monkeypatch, target, lambda: central._binding("s"),
                           actor="v" if change == "actor" else "u",
                           scope="chat" if change == "tool" else "code",
                           sid="t" if change == "sid" else "s") is None
            assert ctx.current_run_id() == ("foreign" if change == "run" else "")
            assert wc.current_session_id() == fields.get("session_id", "")
    finally:
        ctx.reset_autonomous(auto)
        reset_local_exec(local)
        wc.reset_context(token)


def test_matching_session_still_rechecks_durable_access_during_build(worker_target, monkeypatch):
    from core.services import run_autonomy_context as ctx
    from core.tools.tool_scoping import current_tool_scope
    target, calls, user = worker_target

    def build():
        with assembly():
            assert central._binding("s")
            read()
            read()
            assert len(calls) == 1
            user["role"] = "member"
            assert central._binding("s") is None
            read()
            assert len(calls) == 2
            raise RuntimeError("cancel")

    t = wc.set_session_id("s")
    try:
        with pytest.raises(RuntimeError, match="cancel"):
            rebuild(monkeypatch, target, build)
        assert not ctx.current_run_id() and not current_tool_scope() and wc.current_session_id() == "s"
    finally:
        wc.reset_context(t)


def test_post_tool_three_real_readers_identical_to_unshared_and_fresh(worker_target, bound, monkeypatch, capsys):
    import json
    from datetime import UTC, datetime
    from core.services import contextual_resolution, frame_timing
    from core.services.prompt_sections import memory_recall

    target, calls, _ = worker_target
    conn, _ = bound
    monkeypatch.setattr(memory_recall, "_recent_tool_recall_lines", lambda *a, **k: [])
    monkeypatch.setattr("core.services.associative_recall.build_same_turn_association_section",
                        lambda *a, **k: ("", []))
    now = datetime.now(UTC)

    def build():
        with frame_timing.assembly("post_tool"), assembly():
            main = memory_recall._visible_memory_recall_bundle_section(
                user_message="havn", session_id="s", compact=False)
            chat = contextual_resolution._recall_candidates("havn", "s", now)
            code = contextual_resolution._recall_candidates("havn", "s", now)
            assert "havn" in main and chat and code
            return main, chat, code

    monkeypatch.setenv("JARVIS_CENTRAL_PROMPT_RECALL", "0")
    expected = rebuild(monkeypatch, target, build)
    assert len(calls) == 3
    monkeypatch.delenv("JARVIS_CENTRAL_PROMPT_RECALL")
    assert rebuild(monkeypatch, target, build) == expected
    assert len(calls) == 4
    lines = [json.loads(line.split(" ", 1)[1]) for line in capsys.readouterr().err.splitlines()
             if line.startswith("prompt-central-recall ")]
    assert [r["shared"] for r in lines] == [[], ["session_summary"], ["session_summary"]]
    assert all(r["phase"] == "post_tool" and r["run_hash"] for r in lines)
    assert "havn" not in str(lines)
    conn.execute("UPDATE session_summaries SET summary='havn ny oplysning'")
    conn.commit()
    assert "ny oplysning" in rebuild(monkeypatch, target, build)[0]
    assert len(calls) == 5


def test_workers_do_not_borrow_each_others_results(worker_target, monkeypatch):
    from dataclasses import replace
    from core.services import run_autonomy_context as ctx, visible_runs
    from core.services.visible_runs_sections import prompt_scope as ps
    target, calls, _ = worker_target
    barrier = threading.Barrier(2)

    def build(*args, **kwargs):
        with assembly():
            first = read()
            barrier.wait(timeout=5)
            assert read() == first
            return ctx.current_run_id()

    monkeypatch.setattr(visible_runs, "_build_visible_input", build)
    with ThreadPoolExecutor(2) as pool:
        futures = [pool.submit(contextvars.copy_context().run, ps._build_visible_input_with_scope,
                               "code", "havn", session_id="s", run_user_id="u",
                               prompt_target=replace(target, run_id=rid), caller_phase="post_tool")
                   for rid in ("a", "b")]
        assert [f.result() for f in futures] == ["a", "b"]
    assert len(calls) == 2 and not ctx.current_run_id()


def test_post_tool_matrix_needs_live_target_even_in_copied_worker(worker_target, monkeypatch):
    import numpy as np
    from core.services.brain_search import index_rows
    from core.services import prompt_owner_cache_epoch as epoch

    target, _, user = worker_target
    monkeypatch.setattr(epoch, "owner_prompt_cache_epoch", lambda uid: "e")
    m = np.eye(2)
    m.flags.writeable = False
    q = np.ones(2)

    def product():
        return index_rows.matrix_product("brain", m, 2, q)

    monkeypatch.setattr(recall, "recall", lambda *a, **k: dict(value=product()))

    def build():
        with assembly(), index_rows.assembly_index_reads(), ThreadPoolExecutor(1) as pool:
            first = read()["value"]
            assert pool.submit(contextvars.copy_context().run, read).result()["value"] is first
            assert wc.current_session_id() == ""
            assert product() is not first
            user["role"] = "member"
            assert read()["value"] is not first

    rebuild(monkeypatch, target, build)


@pytest.mark.parametrize("reply", ["Kør", "Nej tak"])
def test_short_reply_binds_all_three_reads_to_the_effective_query(worker_target, bound, monkeypatch, reply):
    """The prompt wrapper must bind the expanded query once, including on a post-tool rebuild."""
    from core.services import affirmation_anchor, prompt_contract as pc, prompt_assembly_turn_cache as cache
    target, calls, _ = worker_target
    db, _ = bound
    history_reads = []

    def history(sid, limit):
        history_reads.append((sid, limit))
        return [{"role": "assistant", "content": "Skal jeg undersøge havn?"},
                {"role": "user", "content": reply}]

    monkeypatch.setattr(affirmation_anchor, "recent_chat_session_messages", history)
    monkeypatch.setattr(pc, "_latest_user_msg_id", lambda sid: 8)
    monkeypatch.delenv("JARVIS_PROMPT_ALIAS_REUSE", raising=False)
    expanded = affirmation_anchor.maybe_anchor_short_reply(reply, "s")
    assert "undersøge havn" in expanded and reply in expanded
    history_reads.clear()
    db.execute("UPDATE session_summaries SET summary=?", (expanded,))
    db.commit()

    def consumers(*, user_message, session_id, **kwargs):
        # The real builder already anchors the input today. Exercise its three
        # consumers without executing the rest of the model-facing assembly.
        assert session_id == "s"
        q = user_message if user_message == expanded else affirmation_anchor.maybe_anchor_short_reply(user_message, session_id)
        assert q == expanded
        with ThreadPoolExecutor(1) as pool:
            selected = pool.submit(contextvars.copy_context().run, read, q=q).result()
        assert "undersøge havn" in selected["text"]
        assert read(q=" ".join(q.split())) == selected == read(q=q)
        return selected

    monkeypatch.setattr(pc, "_build_visible_chat_prompt_assembly_impl", consumers)
    cache.clear()
    try:
        for i, phase in enumerate(["initial", "post_tool"], 1):
            result = rebuild(monkeypatch, target, lambda: pc.build_visible_chat_prompt_assembly(
                provider="deepseek", model="deepseek-v4-flash" if i == 1 else "deepseek-flash",
                user_message=reply, session_id="s", caller_phase=phase))
            assert result["delivery_status"] == "delivered"
            assert history_reads == [("s", 6)] * i
            assert len(calls) == i
            assert not wc.current_session_id()
    finally:
        cache.clear()


@pytest.mark.parametrize("change", ["switch", "archive"])
def test_worker_rechecks_session_after_central_index_offer(worker_target, bound, tmp_path, monkeypatch, change):
    """Keep the original _binding, worker_scope, SQLite generation and visibility filtering."""
    from datetime import datetime, timezone
    from types import SimpleNamespace
    import numpy as np
    from core.identity import users
    from core.services import assembly_prewarm, brain_vector_cache, jarvis_brain as brain
    from core.services.brain_search import central_index_rows as stage, index_rows as rows

    db, _ = bound
    target, _, _ = worker_target
    monkeypatch.setattr(brain, "_state_root", lambda: tmp_path)
    monkeypatch.setattr(users, "get_owner", lambda: SimpleNamespace(discord_id="u", workspace="w"))
    monkeypatch.setattr(assembly_prewarm, "brain_index_prewarm_enabled", lambda: True)
    monkeypatch.setattr("core.services.visible_stream_gate.visible_streaming", lambda: False)
    monkeypatch.setattr(brain, "_brain_embed_text", lambda _: np.ones(1))
    monkeypatch.setattr(brain_vector_cache, "cosinus", lambda keys, _: np.ones(len(keys)))
    monkeypatch.setattr(brain, "_compute_search_temporal_boost", lambda ids: {})
    with closing(brain.connect_index()) as conn:
        conn.executemany("""INSERT INTO brain_index
            (id,path,kind,visibility,domain,title,created_at,updated_at,file_hash,embedding,embedding_dim,indexed_at)
            VALUES(?,?,'fakta',?,'test',?,'2026-01-01T00:00:00Z','t','h',X'00',1,'t')""",
            [('a', 'p', 'personal', 'en havn'), ('b', 'q', 'public_safe', 'et skib')])
        conn.commit()
    offers, scans = [], []
    original, fresh = stage.current, rows._fresh

    def change_after_offer(*args):
        data = original(*args)
        if data:
            offers.append(len(data))
            if change == "switch":
                wc.set_session_id("other")
            else:
                db.execute("UPDATE chat_sessions SET archived=1 WHERE session_id='s'")
                db.commit()
        return data

    def rescan(*args):
        scans.append(1)
        return fresh(*args)

    def scores(*args, **kwargs):
        assert central.verified_read_binding()
        result = brain.search_brain_scored(query_text="havn", visibility_ceiling="public_safe",
                                            now=datetime(2026, 12, 1, tzinfo=timezone.utc))
        assert not central.verified_read_binding()
        return {"value": [eid for _, eid in result]}

    monkeypatch.setattr(recall, "recall", scores)
    monkeypatch.setattr(stage, "current", change_after_offer)
    monkeypatch.setattr(rows, "_fresh", rescan)
    try:
        assert stage.prepare()
        with rows.assembly_index_reads(), assembly():
            assert contextvars.copy_context().run(rebuild, monkeypatch, target, read)["value"] == ["b"]
        assert offers == [2] and scans == [1]
    finally:
        stage.clear()


@pytest.fixture
def decision_brain(worker_target, tmp_path, monkeypatch):
    """Real lookup, file, index and worker scope. No embedding service or private data."""
    from datetime import datetime, timezone
    from types import SimpleNamespace
    import numpy as np
    from core.identity import users
    from core.services import assembly_prewarm, brain_vector_cache, jarvis_brain as brain, frame_timing
    from core.services.brain_search import central_index_rows as stage

    monkeypatch.setattr(brain, "_state_root", lambda: tmp_path)
    monkeypatch.setattr(brain, "_workspace_root", lambda: tmp_path)
    monkeypatch.setattr(users, "get_owner", lambda: SimpleNamespace(discord_id="u", workspace="w"))
    monkeypatch.setattr(assembly_prewarm, "brain_index_prewarm_enabled", lambda: True)
    monkeypatch.setattr("core.services.visible_stream_gate.visible_streaming", lambda: False)
    monkeypatch.setattr(recall, "_default_sources_for_query", lambda q: ["brain"])
    monkeypatch.setattr(brain, "_brain_embed_text", lambda _: np.ones(1))
    monkeypatch.setattr(brain_vector_cache, "cosinus", lambda keys, _: np.ones(len(keys)))
    monkeypatch.setattr(brain, "_compute_search_temporal_boost", lambda ids: {})
    monkeypatch.delenv("JARVIS_CENTRAL_BRAIN_ROWS", raising=False)
    monkeypatch.delenv("JARVIS_PROMPT_ALIAS_REUSE", raising=False)
    now = datetime.now(timezone.utc)
    entry = brain.BrainEntry("a", "fakta", "public_safe", "test", "havn", "Kaj nummer syv",
                             now, now, None, 1., 0, status="active")
    (tmp_path / "entry.md").write_text(brain.render_entry_markdown(entry))
    with closing(brain.connect_index()) as conn:
        conn.execute("""INSERT INTO brain_index
            (id,path,kind,visibility,domain,title,created_at,updated_at,file_hash,embedding,embedding_dim,indexed_at)
            VALUES('a','entry.md','fakta','public_safe','test','havn','2026-01-01T00:00:00Z','t','h',X'00',1,'t')""")
        conn.commit()
        events = []
        monkeypatch.setattr(frame_timing, "_emit", lambda fields, prefix: events.append((prefix, fields)))
        try:
            assert stage.prepare()
            yield conn, events
        finally:
            stage.clear()


def test_decision_reuses_only_rows_for_a_distinct_query(decision_brain, worker_target, monkeypatch):
    from core.services import affirmation_anchor, decision_action_gate as gate, frame_timing
    from core.services.brain_search import index_rows

    _, events = decision_brain
    target, _, _ = worker_target
    monkeypatch.setattr(affirmation_anchor, "recent_chat_session_messages", lambda *a, **k: [
        {"role": "assistant", "content": "Vi aftalte sidst at undersøge havn. " + "kaj " * 85}])
    message = affirmation_anchor.maybe_anchor_short_reply("fortsæt", "s")
    assert len(message) > 500 and "memory" in gate.opportunities(message)

    def exercise():
        with frame_timing.assembly("post_tool"), index_rows.assembly_index_reads(), central.assembly(message, "s", 8):
            with ThreadPoolExecutor(1) as pool:
                decision = pool.submit(contextvars.copy_context().run, gate.query_current_memory, message, "s").result()
            full = read(limit=3, q=message)
            assert full["delivery_status"] == "delivered"
            assert full["query"] == " ".join(message.split())
            assert "Kaj nummer syv" in full["text"]
            assert "Kaj nummer syv" in decision and decision.startswith(
                "Hukommelse for «" + " ".join(message[:500].split()) + "»")
            return decision, full

    with monkeypatch.context() as m:
        m.setenv("JARVIS_CENTRAL_PROMPT_RECALL", "0")
        expected = rebuild(m, target, exercise)
    events.clear()
    assert rebuild(monkeypatch, target, exercise) == expected
    details = [d for label, d in events if label == "prompt-recall-detail"]
    assert [d["index"] for d in details] == ["central", "assembly"]
    assert [d.get("consumer") for d in details] == ["decision_current_recall", None]
    assert len([1 for label, _ in events if label == "prompt-central-recall"]) == 1
    assert "Kaj nummer" not in repr(events) and "havn" not in repr(events)


@pytest.mark.parametrize("change", ["new_message", "different_query", "different_session", "disabled", "deleted"])
def test_decision_requires_matching_turn_and_fresh_index(
        decision_brain, worker_target, monkeypatch, change):
    from core.services import decision_action_gate as gate, frame_timing
    from core.services.brain_search import index_rows

    conn, events = decision_brain
    target, _, _ = worker_target
    message = "Hvad aftalte vi sidst om havn?"
    if change == "deleted":
        conn.execute("DELETE FROM brain_index")
        conn.commit()
    if change == "disabled":
        monkeypatch.setenv("JARVIS_CENTRAL_BRAIN_ROWS", "0")

    def exercise():
        with frame_timing.assembly("initial"), index_rows.assembly_index_reads(), central.assembly(
                message, "s", 7 if change == "new_message" else 8):
            return gate.query_current_memory(message + (" igen" if change == "different_query" else ""),
                                             "other" if change == "different_session" else "s")

    value = rebuild(monkeypatch, target, exercise)
    if change == "deleted":
        assert value.startswith("Ingen hukommelse matchede") and "Kaj nummer syv" not in value
    else:
        assert "Kaj nummer syv" in value
    details = [d for label, d in events if label == "prompt-recall-detail"]
    assert [d["index"] for d in details] == ["fresh"]
    assert details[0]["consumer"] == "decision_current_recall"


def test_decision_with_the_same_limit_never_borrows_a_candidate_or_a_reader(bound):
    from core.services import decision_action_gate as gate

    _, calls = bound
    with assembly():
        before = read(limit=3)
        assert "havn privat" in before["text"]
        assert gate.query_current_memory("havn", "s") == before["text"]
        assert read(limit=3) == before
    assert calls == [("havn", 10, "u"), ("havn", 10, "u")]


def test_decision_isolated_while_reading_and_drops_late_authority(worker_target, monkeypatch):
    from core.services.prompt_sections import recall_workers

    target, _, _ = worker_target

    def exercise():
        with assembly():
            with central.decision_index("havn", "s"):
                assert central.verified_read_binding(index=True)
                assert not central.verified_read_binding()
                assert recall_workers.acquire(["brain"]) is None
                late = contextvars.copy_context()
            assert not late.run(central.verified_read_binding, index=True)
            assert not central.verified_read_binding(index=True)
    rebuild(monkeypatch, target, exercise)


@pytest.mark.parametrize("concurrent", [False, True])
def test_decision_after_or_with_full_query_keeps_own_results(
        decision_brain, worker_target, monkeypatch, concurrent):
    from core.services import decision_action_gate as gate, frame_timing
    from core.services.brain_search import index_rows

    _, events = decision_brain
    target, _, _ = worker_target
    message = "Hvad aftalte vi sidst om havn? " + ("havnen " * 85) + "færgetider"
    barrier = threading.Barrier(2, timeout=5) if concurrent else None

    def decide():
        if barrier:
            barrier.wait()
        return gate.query_current_memory(message, "s")

    def exercise():
        with frame_timing.assembly("initial"), index_rows.assembly_index_reads(), central.assembly(message, "s", 8):
            with ThreadPoolExecutor(1) as pool:
                if barrier:
                    task = pool.submit(contextvars.copy_context().run, decide)
                    barrier.wait()
                full = read(limit=5, q=message)
                decision = task.result() if barrier else decide()
            assert "Kaj nummer syv" in full["text"] and "færgetider" in full["text"]
            assert "Kaj nummer syv" in decision and "færgetider" not in decision
            assert read(limit=5, q=message) == full
    rebuild(monkeypatch, target, exercise)
    details = [d for label, d in events if label == "prompt-recall-detail"]
    assert len(details) == 3
    assert details[-1]["index"] == "assembly"
    assert sum(d.get("consumer") == "decision_current_recall" for d in details) == 1
    if not concurrent:
        assert [d["index"] for d in details] == ["central", "assembly", "assembly"]


@pytest.mark.parametrize("archive", [True, False])
def test_desk_edge_cleanup_and_live_tool_change(decision_brain, worker_target, monkeypatch, archive):
    from core.services import decision_action_gate as gate, frame_timing, jarvis_brain as brain
    from core.services.brain_search import central_index_rows as stage, index_rows

    conn, events = decision_brain
    target, _, _ = worker_target
    message = "Hvad aftalte vi sidst om havn?"
    conn.execute("INSERT INTO brain_temporal_edges VALUES ('a','b','combined',0.01,'t')")
    conn.commit()
    assert stage.prepare()
    assert brain.prune_unreadable_edges() == 1
    stage.refresh_if_changed()

    def build(phase):
        with frame_timing.assembly(phase), index_rows.assembly_index_reads(), central.assembly(message, "s", 8):
            decision = gate.query_current_memory(message, "s")
            full = read(limit=5, q=message)
            return decision, full

    def verified_build(phase, origin):
        with monkeypatch.context() as m:
            m.setenv("JARVIS_CENTRAL_BRAIN_ROWS", "0")
            expected = rebuild(m, target, lambda: build(phase))
        events.clear()
        actual = rebuild(monkeypatch, target, lambda: build(phase))
        assert actual == expected
        details = [d for label, d in events if label == "prompt-recall-detail"]
        assert [(d.get("consumer"), d["index"]) for d in details] == [
            ("decision_current_recall", origin), (None, "assembly")]
        return actual

    first = verified_build("initial", "central")
    assert all("Kaj nummer syv" in value for value in (first[0], first[1]["text"]))
    if archive:
        conn.execute("UPDATE brain_index SET status='archived'")
        conn.commit()
    last = verified_build("post_tool", "fresh" if archive else "central")
    if archive:
        assert "Kaj nummer syv" not in repr(last)
    else:
        assert last == first


@pytest.fixture
def chat_search(bound, monkeypatch):
    """Trace real FTS5 searches. Only the test's own messages are accessible."""
    db, _ = bound
    db.executescript("""
        ALTER TABLE chat_messages ADD COLUMN message_id TEXT;
        ALTER TABLE chat_messages ADD COLUMN encrypted INTEGER DEFAULT 0;
        UPDATE chat_messages SET message_id='first' WHERE id=8;
        INSERT INTO chat_messages VALUES(9,'s','u','assistant','havn','2026','second',0);
        INSERT INTO chat_messages VALUES(10,'t','other','user','havn','2026','foreign',0);
    """)
    calls = []
    connect = db_fts.connect

    def trace(sql):
        if "chat_messages_fts MATCH" in sql:
            calls.append("rank")
        if "WHERE m.encrypted = 1" in sql:
            calls.append("encrypted")

    def traced():
        conn = connect()
        conn.set_trace_callback(trace)
        return conn

    monkeypatch.setattr(db_fts, "connect", traced)
    monkeypatch.setattr(recall, "_default_sources_for_query", lambda q: ["chat"])
    return db, calls


def test_three_chat_reads_share_only_ranks_inside_each_build(chat_search, monkeypatch):
    db, calls = chat_search
    expected = read()
    assert [r["ref"] for r in expected["results"]] == ["first", "second"]
    for _ in ("initial", "post_tool"):
        calls.clear()
        with assembly():
            for i in range(3):
                assert read() == expected
            assert calls.count("rank") == 1
            assert calls.count("encrypted") == 3
            db.execute("INSERT INTO noise VALUES(1)")
            db.commit()
            assert read() == expected
            assert calls.count("rank") == 1
            assert read(limit=3) == recall.recall("havn", limit=3, session_id="s")
            assert calls.count("rank") == 3
    with monkeypatch.context() as m:
        m.setenv("JARVIS_CENTRAL_PROMPT_RECALL", "0")
        calls.clear()
        with assembly():
            assert read() == expected == read()
        assert calls.count("rank") == 2


@pytest.mark.parametrize("sql", [
    "UPDATE chat_messages SET content='rettelse' WHERE id=8",
    "DELETE FROM chat_messages WHERE id=9",
    "INSERT INTO chat_messages VALUES(11,'s','other','user','x','2026','other',0)",
    "INSERT INTO recall_ownership_quarantine VALUES ('chat_session','HASH')",
    "DROP TRIGGER central_recall_chat_messages_update",
    "INSERT INTO chat_messages_fts(chat_messages_fts) VALUES('delete-all')",
])
def test_chat_hits_never_outlive_reindex_revocation_or_edit(chat_search, sql):
    import hashlib
    _, calls = chat_search
    with assembly():
        before = read()
        assert read() == before and calls.count("rank") == 1
        with closing(sqlite3.connect(db_core.DB_PATH)) as writer:
            writer.execute(sql.replace("HASH", hashlib.sha256(b"s").hexdigest()))
            writer.commit()
        value = read()
        assert calls.count("rank") == 2
        assert value == recall.recall("havn", limit=5, session_id="s")
        if not sql.startswith("DROP"):
            assert value["results"] != before["results"]


def test_quarantine_during_chat_reload_wins_over_ranked_ids(chat_search, monkeypatch):
    import hashlib
    from core.services.prompt_sections import central_chat_recall as chat

    original = chat._live_rows

    def revoke(*args):
        with closing(sqlite3.connect(db_core.DB_PATH)) as writer:
            writer.execute("INSERT INTO recall_ownership_quarantine VALUES ('chat_session',?)",
                           (hashlib.sha256(b"s").hexdigest(),))
            writer.commit()
        return original(*args)

    with assembly():
        assert read()["count"] == 2
        monkeypatch.setattr(chat, "_live_rows", revoke)
        assert read()["results"] == []


def test_identity_change_during_chat_reload_also_stops_encrypted_lookup(chat_search, monkeypatch):
    from core.services.prompt_sections import central_chat_recall as chat

    original = chat._live_rows

    def change(*args):
        monkeypatch.setattr(db_fts, "_equivalent_principals", lambda *_: ("other",))
        return original(*args)

    _, calls = chat_search
    with assembly():
        assert read()["count"] == 2
        monkeypatch.setattr(chat, "_live_rows", change)
        calls.clear()
        assert read()["results"] == []
        assert "encrypted" not in calls
