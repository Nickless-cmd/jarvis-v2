"""Freshness and lifetime of the index scan within a single assembly."""
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context

import pytest

from core.identity import workspace_context as wc
from core.services import jarvis_brain as brain
from core.services.brain_search import index_rows as rows


@pytest.fixture
def source(tmp_path, monkeypatch, isolated_runtime):
    monkeypatch.setattr(brain, "_state_root", lambda: tmp_path)
    token = wc.set_context(workspace_name="w", user_id="u", role="owner", session_id="s")
    conn = brain.connect_index()
    try:
        conn.execute("""INSERT INTO brain_index
            (id,path,kind,visibility,domain,title,created_at,updated_at,file_hash,embedding,embedding_dim,indexed_at)
            VALUES('x','p','fakta','personal','test','first','t','t','h',X'00',1,'t')""")
        conn.commit()
        yield conn
    finally:
        conn.close()
        wc.reset_context(token)


def read(ceiling="personal", domain=None):
    return rows.read_index_rows(brain.connect_index, brain.index_db_path, ceiling, None, domain, False)


def test_same_version_in_worker_and_fresh_on_change_or_deletion(source):
    with rows.assembly_index_reads(), ThreadPoolExecutor(1) as pool:
        a = read()
        assert a[0][-1] == "first"
        assert pool.submit(copy_context().run, read).result() is a
        assert read(domain="missing") == []
        assert read("public_safe") is not a
        source.execute("UPDATE brain_index SET title='second', visibility='public_safe'")
        source.commit()
        assert read()[0][-1] == "second"
        source.execute("DELETE FROM brain_index")
        source.commit()
        assert read() == []


def test_separate_context_epoch_and_late_workers(source, monkeypatch):
    from core.services import prompt_owner_cache_epoch as epoch

    with rows.assembly_index_reads():
        a = read()
        for change in (dict(user_id="other"), dict(session_id="other"), dict(workspace_name="other"), dict(role="user")):
            token = wc.set_context(**dict(dict(workspace_name="w", user_id="u", role="owner", session_id="s"), **change))
            try:
                assert read() is not a
            finally:
                wc.reset_context(token)
        b = read()
        epoch.bump_owner_prompt_cache_epoch("u")
        assert read() is not b
        monkeypatch.setattr(epoch, "owner_prompt_cache_epoch", lambda uid: None)
        assert read() is not read()
        late = copy_context()
    assert late.run(read) is not a
    assert read() is not read()


def test_writer_mid_scan_and_unknown_version_never_publish(source, monkeypatch):
    original = rows._fresh
    changed = False

    def stale(*args):
        nonlocal changed
        result = original(*args)
        if not changed:
            source.execute("UPDATE brain_index SET title='second'")
            source.commit()
            changed = True
        return result

    monkeypatch.setattr(rows, "_fresh", stale)
    with rows.assembly_index_reads():
        read()
        assert read()[0][-1] == "second"
        monkeypatch.setattr(rows, "_version", lambda conn: None)
        assert read() is not read()


def test_changed_mode_missing_observer_or_disabled_always_read_fresh(source, monkeypatch):
    from core.tools.tool_scoping import tool_scope

    with rows.assembly_index_reads():
        with tool_scope("code"):
            first = read()
        with tool_scope("chat"):
            assert read() is not first

        def unavailable(conn):
            raise OSError("observer unavailable")

        with monkeypatch.context() as patch:
            patch.setattr(rows, "_version", unavailable)
            assert read() is not read()
    monkeypatch.setenv("JARVIS_ASSEMBLY_INDEX_READS", "0")
    with rows.assembly_index_reads():
        assert read() is not read()


def test_visibility_checked_again_even_when_scan_is_reused(source, monkeypatch):
    from datetime import datetime, timezone
    import numpy as np
    from core.services import brain_vector_cache

    monkeypatch.setattr(brain, "_brain_embed_text", lambda q: np.array([1.0]))
    monkeypatch.setattr(brain_vector_cache, "cosinus", lambda keys, qv: np.ones(len(keys)))
    source.execute("UPDATE brain_index SET created_at='2026-01-01T00:00:00Z'")
    source.commit()

    def hits(ceiling):
        return [k for _, k in brain.search_brain_scored(
            query_text="first", visibility_ceiling=ceiling, use_temporal_boost=False,
            now=datetime(2026, 12, 1, tzinfo=timezone.utc))]

    with rows.assembly_index_reads():
        assert hits("personal") == ["x"]
        assert hits("public_safe") == []
        source.execute("UPDATE brain_index SET visibility='public_safe'")
        source.commit()
        assert hits("public_safe") == ["x"]
        source.execute("UPDATE brain_index SET status='archived'")
        source.commit()
        assert hits("public_safe") == []
