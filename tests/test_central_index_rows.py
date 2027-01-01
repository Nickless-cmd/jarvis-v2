"""Owner-only raw Brain index preparation with real SQLite commits."""
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from datetime import datetime, timezone
from types import SimpleNamespace

import numpy as np
import pytest

from core.identity import users, workspace_context as wc
from core.services import assembly_prewarm, brain_vector_cache, jarvis_brain as brain, recall
from core.services.brain_search import index_rows as rows
from core.services.prompt_sections import central_prompt_recall as central


@pytest.fixture
def index(tmp_path, monkeypatch, isolated_runtime):
    from core.services.brain_search import central_index_rows as stage
    monkeypatch.setattr(brain, "_state_root", lambda: tmp_path)
    monkeypatch.setattr(users, "get_owner", lambda: SimpleNamespace(discord_id="u", workspace="w"))
    monkeypatch.setattr(assembly_prewarm, "brain_index_prewarm_enabled", lambda: True)
    monkeypatch.setattr("core.services.visible_stream_gate.visible_streaming", lambda: False)
    monkeypatch.setattr(central, "_binding", lambda sid: (8, "principal", "epoch", sid))
    token = wc.set_context(workspace_name="w", session_id="s", role="owner", user_id="u")
    conn = brain.connect_index()
    try:
        conn.executemany("""INSERT INTO brain_index
            (id,path,kind,visibility,domain,title,created_at,updated_at,file_hash,embedding,embedding_dim,indexed_at)
            VALUES(?,?,'fakta',?,'test',?,'2026-01-01T00:00:00Z','t','h',X'00',1,'t')""",
            [('a','p','personal','en havn'), ('b','q','public_safe','et skib')])
        conn.commit()
        yield conn, stage
    finally:
        stage.clear()
        conn.close()
        wc.reset_context(token)


def test_facts_use_only_their_own_bound_sql_order_and_recheck_after_edits(index, monkeypatch):
    db, stage = index
    db.execute("UPDATE brain_index SET visibility='intimate' WHERE id='a'")
    db.execute("INSERT INTO brain_index "
               "(id,path,kind,visibility,domain,title,created_at,updated_at,file_hash,embedding,embedding_dim,indexed_at) "
               "VALUES('c','r','regel','public_safe','test','andet','t','t','h',X'00',1,'t')")
    db.commit()
    expected = read("intimate", ["fakta"])
    assert stage.prepare()

    def facts(message="havn", **kw):
        with rows.assembly_index_reads(), central.assembly("havn", "s", 8):
            with central.index_only(message, "s", facts=True):
                return read("intimate", ["fakta"], **kw)

    assert list(facts()) == expected and [r[0] for r in expected] == ["a", "b"]
    assert isinstance(facts(), tuple)
    assert isinstance(facts("ændret"), list)
    assert isinstance(facts(domain="test"), list)
    assert isinstance(facts(archived=True), list)
    with monkeypatch.context() as m:
        m.setattr(central, "_binding", lambda sid: None)
        assert isinstance(facts(), list)
    with monkeypatch.context() as m:
        m.setenv("JARVIS_CENTRAL_BRAIN_ROWS", "0")
        assert isinstance(facts(), list)
    db.execute("UPDATE brain_index SET status='archived' WHERE id='a'")
    db.commit()
    assert facts() == read("intimate", ["fakta"])
    assert [r[0] for r in facts()] == ["b"]


def test_prompt_facts_still_rank_and_filter_with_a_central_source(index, monkeypatch, capsys):
    import json
    from core.services import frame_timing
    from core.services.prompt_sections import jarvis_brain_facts as facts
    db, stage = index
    monkeypatch.setattr(brain, "_brain_embed_text", lambda text: np.ones(1))
    monkeypatch.setattr(brain_vector_cache, "cosinus", lambda keys, _: np.ones(len(keys)))
    monkeypatch.setattr(brain, "_compute_search_temporal_boost", lambda ids: {})
    monkeypatch.setattr(facts, "_ceiling_from_session_id", lambda sid: "public_safe")
    monkeypatch.setattr(brain, "read_entry", lambda eid: SimpleNamespace(id=eid, title=eid, content="linje"))
    def render():
        return facts.build_brain_facts_section(user_message="havn", session_id="s")

    expected = render()
    assert "**b**" in expected and "**a**" not in expected
    assert stage.prepare()
    monkeypatch.setattr(rows, "_fresh", lambda *a: pytest.fail("unexpected facts scan"))
    with frame_timing.assembly("initial"), rows.assembly_index_reads(), central.assembly("havn", "s", 8):
        assert render() == expected
    raw = [line for line in capsys.readouterr().err.splitlines() if line.startswith("prompt-facts-timing ")]
    assert len(raw) == 1 and "havn" not in raw[0] and "linje" not in raw[0]
    assert json.loads(raw[0].split(" ", 1)[1])["index"] == "central_facts"


def read(ceiling="personal", kinds=None, domain=None, archived=False):
    return rows.read_index_rows(brain.connect_index, brain.index_db_path, ceiling, kinds, domain, archived)


def lookup(monkeypatch, action=read):
    monkeypatch.setattr(recall, "recall", lambda *a, **kw: {"value": action()})
    with rows.assembly_index_reads(), central.assembly("havn", "s", 8):
        return central.lookup("havn", limit=5, session_id="s")["value"]


def test_identical_order_scores_and_filters_across_threads(index, monkeypatch):
    db, stage = index
    expected = read()
    monkeypatch.setattr(brain, "_brain_embed_text", lambda _: np.ones(1))
    monkeypatch.setattr(brain_vector_cache, "cosinus", lambda keys, _: np.ones(len(keys)))
    monkeypatch.setattr(brain, "_compute_search_temporal_boost", lambda ids: {"b": .03})

    def scores():
        return brain.search_brain_scored(query_text="havn", visibility_ceiling="personal",
                                         now=datetime(2026, 12, 1, tzinfo=timezone.utc))

    original = scores()
    assert original and stage.prepare()
    assert list(lookup(monkeypatch)) == expected
    assert isinstance(read(), list)  # No scoped assembly.
    for kwargs in (dict(ceiling="intimate"), dict(kinds=["fakta"]), dict(domain="test"), dict(archived=True)):
        assert isinstance(lookup(monkeypatch, lambda: read(**kwargs)), list)
    monkeypatch.setattr(rows, "_fresh", lambda *a: pytest.fail("unexpected SQL scan"))
    with ThreadPoolExecutor(1) as pool:
        assert lookup(monkeypatch, lambda: pool.submit(copy_context().run, scores).result()) == original
    def public():
        return brain.search_brain_scored(query_text="havn", visibility_ceiling="public_safe",
                                         now=datetime(2026, 12, 1, tzinfo=timezone.utc))
    assert [eid for _, eid in lookup(monkeypatch, public)] == ["b"]
    frozen = lookup(monkeypatch)
    with pytest.raises(TypeError):
        frozen[0][0] = "changed"


def test_revalidate_owner_session_version_and_opt_out(index, monkeypatch):
    db, stage = index
    assert stage.prepare()
    assert isinstance(lookup(monkeypatch), tuple)
    with monkeypatch.context() as m:
        m.setenv("JARVIS_CENTRAL_BRAIN_ROWS", "0")
        assert isinstance(lookup(monkeypatch), list)
    with monkeypatch.context() as m:
        m.setattr(central, "_binding", lambda sid: None)
        assert isinstance(lookup(monkeypatch), list)
    for change in (dict(role="member"), dict(user_id="other"), dict(workspace_name="other")):
        token = wc.set_context(**{**dict(workspace_name="w", session_id="s", role="owner", user_id="u"), **change})
        try:
            assert isinstance(lookup(monkeypatch), list)
        finally:
            wc.reset_context(token)
    from core.services.prompt_owner_cache_epoch import bump_owner_prompt_cache_epoch
    bump_owner_prompt_cache_epoch("u")
    assert isinstance(lookup(monkeypatch), list)
    assert stage.prepare()
    db.execute("UPDATE brain_index SET title='new', visibility='public_safe' WHERE id='a'")
    db.commit()
    assert lookup(monkeypatch) == read()
    assert stage.prepare()
    db.execute("UPDATE brain_index SET status='archived' WHERE id='b'")
    db.commit()
    assert len(lookup(monkeypatch)) == 1
    db.execute("DELETE FROM brain_index")
    db.commit()
    assert lookup(monkeypatch) == []


def test_unchanged_does_not_scan_busy_or_late_reader_falls_back(index, monkeypatch):
    db, stage = index
    assert stage.prepare()
    with monkeypatch.context() as m:
        m.setattr(stage, "_scan", lambda *a: pytest.fail("unexpected rebuild"))
        assert stage.prepare()
    retained = lookup(monkeypatch, copy_context)
    assert isinstance(retained.run(read), list)
    db.execute("DELETE FROM brain_index WHERE id='a'")
    db.commit()
    with monkeypatch.context() as m:
        m.setattr("core.services.visible_stream_gate.visible_streaming", lambda: True)
        assert not stage.prepare()
    scan = stage._scan

    def concurrent(*args):
        data = scan(*args)
        db.execute("UPDATE brain_index SET title='changed' WHERE id='b'")
        db.commit()
        return data

    monkeypatch.setattr(stage, "_scan", concurrent)
    assert not stage.prepare()
    assert lookup(monkeypatch)[0][-1] == "changed"


def test_changed_file_disabled_prewarm_and_uncertain_version(index, monkeypatch, tmp_path):
    import sqlite3
    db, stage = index
    assert stage.prepare()
    with monkeypatch.context() as m:
        m.setattr(rows, "_version", lambda conn: None)
        assert lookup(monkeypatch) == read()
    new = tmp_path / "next.sqlite"
    conn = sqlite3.connect(new)
    try:
        db.backup(conn)
        conn.execute("DELETE FROM brain_index")
        conn.commit()
    finally:
        conn.close()
    with monkeypatch.context() as m:
        m.setattr(brain, "index_db_path", lambda: new)
        assert lookup(monkeypatch) == []
    monkeypatch.setattr(assembly_prewarm, "brain_index_prewarm_enabled", lambda: False)
    assert not stage.prepare()
    assert stage._ready is None


def test_change_between_offer_and_consumption_rejected(index, monkeypatch):
    db, stage = index
    assert stage.prepare()
    original = stage.current

    def racing_offer(*args):
        data = original(*args)
        assert data
        db.execute("DELETE FROM brain_index")
        db.commit()
        return data

    monkeypatch.setattr(stage, "current", racing_offer)
    assert lookup(monkeypatch) == []


def test_worker_opt_out_and_idle_background_loop(index, monkeypatch):
    db, stage = index
    for name in ("central_inbox_sources", "prompt_sections.central_recall_versions",
                 "prompt_sections.central_wakeup_source", "prompt_sections.central_memory_source",
                 "prompt_sections.central_workspace_recall"):
        monkeypatch.setattr("core.services." + name + ".prepare", lambda: None)
    assembly_prewarm._wait_and_prepare_inbox(0)
    assert isinstance(lookup(monkeypatch), tuple)
    monkeypatch.setenv("JARVIS_CENTRAL_PROMPT_RECALL", "0")
    assert not stage.prepare()
    assert stage._ready is None


def test_wal_commit_during_active_scan_prevents_publication(index, monkeypatch):
    db, stage = index
    assert db.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    db.executemany("""INSERT INTO brain_index
        (id,path,kind,visibility,domain,title,created_at,updated_at,file_hash,embedding,embedding_dim,indexed_at)
        VALUES(?,?,'fakta','public_safe','test','skib','2026-01-01T00:00:00Z','t','h',X'00',1,'t')""",
        [(str(i), f"note-{i}") for i in range(1023)])
    db.commit()
    observed = []

    def streaming():
        # prepare checks once before the scan, then after each fetchmany(512).
        observed.append(True)
        if len(observed) == 2:
            db.execute("UPDATE brain_index SET status='archived' WHERE id='1022'")
            db.commit()
        return False

    monkeypatch.setattr("core.services.visible_stream_gate.visible_streaming", streaming)
    assert not stage.prepare()
    assert len(observed) >= 4
    assert stage._ready is None
    assert stage.prepare()
    result = lookup(monkeypatch)
    assert len(result) == 1024 and all(row[0] != "1022" for row in result)


def test_idle_worker_catches_edge_prune_before_initial_and_post_tool(index, monkeypatch):
    """The ten-second cadence used to miss a prune two seconds after readiness."""
    from core.services import central_inbox_sources
    from core.services.prompt_sections import (
        central_memory_source, central_recall_versions, central_self_source,
        central_wakeup_source, central_workspace_recall,
    )

    db, stage = index
    db.execute("INSERT INTO brain_temporal_edges VALUES ('a','b','combined',0.01,'t')")
    db.commit()
    expected = read()
    ticks, scans = [], []
    for source in (central_memory_source, central_recall_versions, central_self_source,
                   central_wakeup_source, central_workspace_recall):
        monkeypatch.setattr(source, "prepare", lambda: None)
    monkeypatch.setattr(central_inbox_sources, "prepare", lambda: ticks.append(clock.now))
    scan = stage._scan

    def observe(conn):
        scans.append(clock.now)
        return scan(conn)

    class Clock:
        now = 0

        def sleep(self, seconds):
            self.now += seconds
            if self.now - seconds < 2 <= self.now:
                assert brain.prune_unreadable_edges() == 1

    clock = Clock()
    monkeypatch.setattr(assembly_prewarm, "time", SimpleNamespace(
        monotonic=lambda: clock.now, sleep=clock.sleep))
    monkeypatch.setattr(stage, "_scan", observe)
    assembly_prewarm._wait_and_prepare_inbox(8)
    assert ticks == [0] and clock.now == 8
    for _ in range(2):
        result = lookup(monkeypatch)
        assert isinstance(result, tuple) and list(result) == expected
    assert len(scans) == 2 and scans[0] == 0 and 2 <= scans[1] < 8


def test_verified_foreground_scan_repairs_next_build_without_worker_tick(index, monkeypatch):
    db, stage = index
    assert stage.prepare()
    db.execute("UPDATE brain_index SET visibility='public_safe', title='rettet' WHERE id='a'")
    db.commit()
    expected = read()
    monkeypatch.setattr("core.services.visible_stream_gate.visible_streaming", lambda: True)
    assert lookup(monkeypatch) == expected
    assert not stage.prepare()
    with monkeypatch.context() as m:
        m.setattr(rows, "_fresh", lambda *a: pytest.fail("post-tool repeated the same scan"))
        assert lookup(m) == tuple(expected)
    db.execute("DELETE FROM brain_index WHERE id='b'")
    db.commit()
    assert lookup(monkeypatch) == read()
    assert lookup(monkeypatch) == tuple(read())


def test_foreground_refresh_never_publishes_rows_raced_by_a_commit(index, monkeypatch):
    db, stage = index
    assert stage.prepare()
    db.execute("UPDATE brain_index SET title='intermediate' WHERE id='a'")
    db.commit()
    fresh = rows._fresh

    def racing_scan(*args):
        data = fresh(*args)
        db.execute("UPDATE brain_index SET status='archived' WHERE id='a'")
        db.commit()
        return data

    with monkeypatch.context() as m:
        m.setattr(rows, "_fresh", racing_scan)
        lookup(m)
    expected = read()
    assert [r[0] for r in expected] == ['b']
    assert list(lookup(monkeypatch)) == expected
    assert lookup(monkeypatch) == tuple(expected)


def test_turn_interrupting_idle_repair_can_still_refresh_for_post_tool(index, monkeypatch):
    db, stage = index
    assert stage.prepare()
    db.execute("UPDATE brain_index SET title='nyt' WHERE id='b'")
    db.commit()
    streaming = iter((False, False, True))
    monkeypatch.setattr("core.services.visible_stream_gate.visible_streaming",
                        lambda: next(streaming, True))
    stage.refresh_if_changed()
    expected = read()
    assert lookup(monkeypatch) == expected
    assert lookup(monkeypatch) == tuple(expected)


def test_wrong_owner_and_oversize_scan_cannot_repair_snapshot(index, monkeypatch):
    db, stage = index
    assert stage.prepare()
    db.execute("UPDATE brain_index SET title='nyt'")
    db.commit()
    expected = read()
    for name in ("_MAX_ROWS", "_MAX_TEXT"):
        with monkeypatch.context() as m:
            m.setattr(stage, name, 1)
            assert lookup(m) == expected
    token = wc.set_context(workspace_name="w", session_id="s", role="member", user_id="u")
    try:
        assert lookup(monkeypatch) == expected
    finally:
        wc.reset_context(token)
    assert lookup(monkeypatch) == expected
    assert lookup(monkeypatch) == tuple(expected)


def test_idle_probe_does_not_repeat_an_oversized_scan_each_second(index, monkeypatch):
    db, stage = index
    assert stage.prepare()
    db.execute("UPDATE brain_index SET title='larger' WHERE id='b'")
    db.commit()
    monkeypatch.setattr(stage, "_MAX_ROWS", 1)
    stage.refresh_if_changed()
    monkeypatch.setattr(stage, "_scan", lambda c: pytest.fail("unbounded retry"))
    stage.refresh_if_changed()
    assert lookup(monkeypatch) == read()


def test_version_change_during_repair_cannot_certify_superseded_rows(index, monkeypatch):
    db, stage = index
    assert stage.prepare()
    db.execute("UPDATE brain_index SET title='intermediate' WHERE id='a'")
    db.commit()
    original = stage._generation
    samples = []

    def competing_writer(conn, path):
        samples.append(True)
        if len(samples) == 2:
            db.execute("DELETE FROM brain_index WHERE id='a'")
            db.commit()
        return original(conn, path)

    with monkeypatch.context() as m:
        m.setattr(stage, "_generation", competing_writer)
        lookup(m)
    expected = read()
    assert [r[0] for r in expected] == ['b']
    assert list(lookup(monkeypatch)) == expected


def test_peer_finishing_version_check_does_not_force_a_second_scan(index, monkeypatch):
    from threading import Event
    from core.services import central_injection_registry as registry

    _, stage = index
    assert stage.prepare()
    expected = read()
    checking = Event()
    owner = registry._owner_binding

    def signal_reader(*, reader):
        value = owner(reader=reader)
        if reader:
            checking.set()
        return value

    monkeypatch.setattr(registry, "_owner_binding", signal_reader)
    with ThreadPoolExecutor(1) as pool:
        with stage._guard:
            task = pool.submit(copy_context().run, lookup, monkeypatch)
            assert checking.wait(2)
        assert task.result(timeout=2) == tuple(expected)
        # A stuck peer must still fall back to a live, independent SELECT.
        with stage._guard:
            task = pool.submit(copy_context().run, lookup, monkeypatch)
            assert task.result(timeout=2) == expected


def test_prepared_vector_does_not_freeze_permissions_or_facts(index, monkeypatch, capsys):
    import json
    from core.runtime import settings
    from core.services import brain_embeddings as emb, frame_timing
    from core.services.prompt_sections import jarvis_brain_facts as facts

    db, stage = index
    assert stage.prepare()
    calls = []

    def provider(texts):
        calls.append(texts)
        return [np.array([1.0], dtype=np.float32)]

    monkeypatch.setattr(emb, "_BRAIN_EMBED_CACHE", {})
    monkeypatch.setattr(emb, "_brain_embed_provider", lambda: "openai")
    monkeypatch.setattr(emb, "_persist_enabled", lambda: False)
    monkeypatch.setattr(emb, "_openai_embed_texts", provider)
    monkeypatch.setattr(settings, "load_settings", lambda: SimpleNamespace(jarvis_brain_enabled=True))
    monkeypatch.setattr(brain_vector_cache, "cosinus", lambda keys, vector: np.full(len(keys), vector[0]))
    monkeypatch.setattr(brain, "_compute_search_temporal_boost", lambda ids: {})
    monkeypatch.setattr(brain, "read_entry", lambda eid: SimpleNamespace(id=eid, title=eid, content="facts"))
    monkeypatch.setattr(facts, "_ceiling_from_session_id", lambda sid: "intimate")

    def render():
        return facts.build_brain_facts_section(user_message="havn", session_id="s")

    with (ThreadPoolExecutor(max_workers=1) as pool, frame_timing.assembly("initial"),
          rows.assembly_index_reads(), central.assembly("havn", "s", 8, initial=True)):
        def submit(name, fn):
            return pool.submit(copy_context().run, fn)
        central.start_fact_vector(submit, "havn", "s")
        pool.submit(lambda: None).result(timeout=3)
        assert calls == [["havn"]]
        db.execute("UPDATE brain_index SET visibility='personal' WHERE id='b'")
        db.execute("UPDATE brain_index SET visibility='public_safe' WHERE id='a'")
        db.commit()
        monkeypatch.setattr(facts, "_ceiling_from_session_id", lambda sid: "public_safe")
        observed = render()
    assert observed == render()
    assert "**a**" in observed and "**b**" not in observed
    assert calls == [["havn"]]
    data = [json.loads(line.split(" ", 1)[1]) for line in capsys.readouterr().err.splitlines()
            if line.startswith("prompt-facts-timing ")]
    assert [r["source"] for r in data] == ["fact_vector", "prompt_facts"]
    assert data[-1]["vector_wait_ms"] >= 0
    assert "havn" not in repr(data)
