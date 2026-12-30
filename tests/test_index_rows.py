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


def test_only_the_same_matrix_and_same_authority_can_share_work(source, monkeypatch):
    import numpy as np
    from core.services import prompt_owner_cache_epoch as epoch
    from core.tools.tool_scoping import tool_scope

    products = []

    class Matrix(np.ndarray):
        def __matmul__(self, vector):
            products.append(self.shape)
            return np.asarray(self) @ vector

    base = np.array([[1., 0.], [0., 1.], [2., 3.]], np.float32).view(Matrix)
    base.flags.writeable = False
    q = np.array([3., 1.], np.float32)

    def get(x=base, n=3):
        return rows.matrix_product("semantic", x, n, q)

    with rows.assembly_index_reads(), tool_scope("code"):
        np.testing.assert_array_equal(get(), [3., 1., 9.])
        np.testing.assert_array_equal(get(), [3., 1., 9.])
        assert len(products) == 1
        q[:] = [1., 4.]
        np.testing.assert_array_equal(get(), [1., 4., 14.])
        np.testing.assert_array_equal(get(n=2), [1., 4.])
        assert len(products) == 3
        new = base.copy()
        new[0, 0] = 9.
        new.flags.writeable = False
        np.testing.assert_array_equal(get(new), [9., 4., 14.])
        with tool_scope("chat"):
            get(new)
        assert len(products) == 5
        for change in (dict(session_id="two"), dict(user_id="z"), dict(role="user"), dict(workspace_name="w2")):
            token = wc.set_context(**dict(dict(workspace_name="w", session_id="s", role="owner", user_id="u"), **change))
            try:
                get(new)
            finally:
                wc.reset_context(token)
        assert len(products) == 9
        get(new)
        epoch.bump_owner_prompt_cache_epoch("u")
        get(new)
        monkeypatch.setattr(epoch, "owner_prompt_cache_epoch", lambda uid: None)
        get(new)
        get(new)
        assert len(products) == 13
        late = copy_context()
    late.run(get)
    get()
    assert len(products) == 15


def test_writable_data_and_updated_permissions_are_always_checked(source):
    import numpy as np
    from core.services import semantic_vector_index as vi
    idx = vi.SemanticVectorIndex(version="test", dim=2)
    table = "private_brain_records"
    idx.tables = {table: 0}
    idx.owners = {"u": 0, "other": 1}
    vectors = np.eye(2, dtype=np.float32)
    idx.base = vi._Segment(vectors, [(table, "a"), (table, "b")], np.zeros(2, np.int16),
                           np.array([0, 0]), np.zeros(2, np.int16), ["t", "t"], np.zeros(2, bool), 2)
    def hits():
        return [(h[2], h[0]) for h in idx.search(np.array([1., 0.]), owner_ids=["u"],
                                                source_tables=[table], modalities=None, keep=2)]

    with rows.assembly_index_reads():
        assert hits() == [("a", 1.), ("b", 0.)]
        vectors[0, 0] = .25
        assert hits() == [("a", .25), ("b", 0.)]
        vectors.flags.writeable = False
        assert hits() == [("a", .25), ("b", 0.)]
        idx.base.owner[0] = 1
        assert hits() == [("b", 0.)]
        idx.base.dead[1] = True
        assert hits() == []


def test_mapped_base_version_and_query_layout_must_match(source, tmp_path):
    import numpy as np

    path = tmp_path / "vectors.npy"
    np.save(path, np.eye(2, dtype=np.float32))
    matrix = np.load(path, mmap_mode="r")
    flat = np.ones(2, dtype=np.float32)
    strided = np.ones(4, dtype=np.float32)[::2]
    with rows.assembly_index_reads():
        first = rows.matrix_product("semantic", matrix, 2, flat)
        assert rows.matrix_product("semantic", matrix, 2, flat) is first
        other = rows.matrix_product("semantic", matrix, 2, strided)
        assert other is not first
        np.testing.assert_array_equal(other, first)
        path.rename(tmp_path / "old.npy")
        # A detached mapping can still be read but cannot prove freshness.
        assert rows.matrix_product("semantic", matrix, 2, strided) is not other
        np.save(path, np.array([[0., 2.], [1., 3.]], np.float32))
        current = np.load(path, mmap_mode="r")
        np.testing.assert_array_equal(rows.matrix_product("semantic", current, 2, flat), [2., 4.])
