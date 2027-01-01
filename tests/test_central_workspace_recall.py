"""Full workspace lookup and the two prepared paths, with no live model."""
import logging
import pickle
import threading
from types import SimpleNamespace

import numpy as np
import pytest

from core.identity import users, workspace_bootstrap, workspace_context as wc
from core.services import assembly_prewarm, central_xproc, memory_search as ms, prompt_assembly_runtime
from core.services import recall, visible_stream_gate


@pytest.fixture
def workspace(tmp_path, monkeypatch, isolated_runtime):
    from sklearn.feature_extraction.text import TfidfVectorizer
    root = tmp_path / "desk"
    cache = ms._cache_path(root)
    cache.parent.mkdir(parents=True)
    data = {"chunks": [ms.Chunk(text, "MEMORY.md", "memo") for text in
            ["blå morgenkaffe", "grøn agurk", "[QUARANTINED] kaffe", "[CANDIDATE→] blå kaffe"]],
            "embeddings": np.array([[1., 0.1], [0.2, 1.], [1., 0.], [0.92, 0.08]], dtype=np.float32),
            "mtimes": {}, "model": "m"}
    cache.write_bytes(pickle.dumps(data))
    monkeypatch.setattr(ms, "_MEM_INDEX", {})
    monkeypatch.setattr(ms, "_model_tag", lambda: "m")
    monkeypatch.setattr(ms, "_workspace_dir", lambda: root)
    monkeypatch.setattr(workspace_bootstrap, "WORKSPACES_DIR", tmp_path)
    monkeypatch.setattr(users, "get_owner", lambda: SimpleNamespace(discord_id="uid", workspace="desk"))
    monkeypatch.setattr(central_xproc, "process_role", lambda: "api")
    monkeypatch.setattr(assembly_prewarm, "assembly_prewarm_enabled", lambda: True)
    monkeypatch.setattr(visible_stream_gate, "visible_streaming", lambda: False)
    monkeypatch.setattr(prompt_assembly_runtime, "visible_prompt_assembly_active", lambda: True)
    monkeypatch.delenv("JARVIS_CENTRAL_WORKSPACE_RECALL", raising=False)
    ms._TFIDF_CACHE.clear()
    fits, scans = [], []
    fit = TfidfVectorizer.fit_transform
    cosine = ms._cosine_sim

    def counted(self, texts, *a, **k):
        fits.append(len(texts))
        return fit(self, texts, *a, **k)

    def scanned(query, matrix):
        scans.append(len(matrix))
        return cosine(query, matrix)

    monkeypatch.setattr(TfidfVectorizer, "fit_transform", counted)
    monkeypatch.setattr(ms, "_cosine_sim", scanned)
    monkeypatch.setattr(ms, "_embed_single", lambda q: np.array([1., 0.], dtype=np.float32))
    token = wc.set_context(workspace_name="desk", user_id="uid", role="owner")
    try:
        yield cache, fits, scans
    finally:
        wc.reset_context(token)
        ms._TFIDF_CACHE.clear()


def test_idle_worker_prepares_both_searches_without_changing_ranking(workspace, monkeypatch):
    cache, fits, scans = workspace
    baseline = ms.search_memory("blå")
    assert baseline and scans == [4]
    assert all("QUARANTINED" not in hit["text"] for hit in baseline)
    assembly_prewarm._wait_and_prepare_inbox(0)
    assert fits == [4]
    assert ms.search_memory("blå") == baseline and scans == [4]
    monkeypatch.setattr(ms, "_embed_single", lambda q: None)
    prepared = ms.search_memory("blå")
    assert prepared and fits == [4] and prepared[0]["method"] == "tfidf"
    assert all("QUARANTINED" not in hit["text"] for hit in prepared)
    monkeypatch.setenv("JARVIS_CENTRAL_WORKSPACE_RECALL", "0")
    ms._TFIDF_CACHE.clear()
    assert ms.search_memory("blå") == prepared and fits == [4, 4]


def test_prepared_penalties_require_the_same_ordered_texts(workspace, monkeypatch):
    from core.services.prompt_sections import central_workspace_recall as central

    cache, _, _ = workspace
    expected = ms.search_memory("blå")
    assert [r["text"] for r in expected] == [
        "blå morgenkaffe", "[CANDIDATE→] blå kaffe", "grøn agurk",
    ]
    assert [r["candidate_penalty"] for r in expected] == [False, True, False]
    assert central.prepare()
    checked = []
    classify = ms._candidate_er_primaer

    def observe(text):
        checked.append(text)
        return classify(text)

    monkeypatch.setattr(ms, "_candidate_er_primaer", observe)
    assert ms.search_memory("blå") == expected
    assert len(checked) <= len(expected)  # No full corpus scan on the visible path.
    loaded = ms._MEM_INDEX[str(cache)]["data"]["chunks"]
    loaded[0], loaded[3] = loaded[3], loaded[0]
    loaded[3] = ms.Chunk("[QUARANTINED] ny", "MEMORY.md", "memo")
    changed = ms.search_memory("blå")
    assert [r["text"] for r in changed] == ["[CANDIDATE→] blå kaffe", "grøn agurk"]
    assert [r["candidate_penalty"] for r in changed] == [True, False]
    monkeypatch.setenv("JARVIS_CENTRAL_WORKSPACE_RECALL", "0")
    assert ms.search_memory("blå") == changed


def test_busy_index_falls_back_to_live_marker_check(workspace):
    from concurrent.futures import ThreadPoolExecutor
    from core.services.prompt_sections import central_workspace_recall as central

    cache, _, _ = workspace
    ms.search_memory("blå")
    assert central.prepare()
    chunks = ms._MEM_INDEX[str(cache)]["data"]["chunks"]
    rows = central._ready.normalized
    assert central.penalty_indices(cache.parent.parent, rows, chunks) == (3,)
    with ThreadPoolExecutor(1) as pool, ms._INDEX_LOCK:
        future = pool.submit(central.penalty_indices, cache.parent.parent, rows, chunks)
        assert future.result(timeout=1) is None


def test_freshness_identity_and_role_are_checked_on_read(workspace, monkeypatch):
    cache, fits, scans = workspace
    before = ms.search_memory("blå")
    assembly_prewarm._wait_and_prepare_inbox(0)
    assert ms.search_memory("blå") == before and scans == [4]
    for uid, role in [("someone", "owner"), ("uid", "member")]:
        token = wc.set_context(workspace_name="desk", user_id=uid, role=role)
        try:
            assert ms.search_memory("blå") == before
        finally:
            wc.reset_context(token)
    assert scans == [4, 4, 4]
    loaded = ms._MEM_INDEX[str(cache)]["data"]
    loaded["embeddings"][0] = [0., 1.]
    assert ms.search_memory("blå") != before and len(scans) == 4
    loaded["chunks"][0] = ms.Chunk("nye bønner", "MEMORY.md", "memo")
    monkeypatch.setattr(ms, "_embed_single", lambda q: None)
    assert ms.search_memory("bønner")[0]["text"] == "nye bønner"
    assert fits == [4, 4]


def test_generation_change_and_active_turn_do_not_take_background_lock(workspace, monkeypatch):
    cache, fits, scans = workspace
    ms.search_memory("blå")
    monkeypatch.setattr(visible_stream_gate, "visible_streaming", lambda: True)
    assembly_prewarm._wait_and_prepare_inbox(0)
    assert not fits
    monkeypatch.setattr(visible_stream_gate, "visible_streaming", lambda: False)
    assembly_prewarm._wait_and_prepare_inbox(0)
    assert fits == [4]
    updated = pickle.loads(cache.read_bytes())
    updated["embeddings"][0] = [0., 1.]
    updated["chunks"][1] = ms.Chunk("friske noter", "MEMORY.md", "memo")
    replacement = cache.with_suffix(".tmp")
    replacement.write_bytes(pickle.dumps(updated))
    replacement.replace(cache)
    assert any(hit["text"] == "friske noter" for hit in ms.search_memory("blå"))
    assert scans == [4, 4]


def test_timeout_identifies_only_the_source_and_preserves_partial_result(monkeypatch, caplog):
    release = threading.Event()
    monkeypatch.setattr(recall, "recall_enabled", lambda: True)
    monkeypatch.setattr(recall, "require_private_scope", lambda session_id: "uid")
    monkeypatch.setattr(prompt_assembly_runtime, "visible_prompt_assembly_active", lambda: True)
    monkeypatch.setattr(recall, "SOURCE_FUNCS", {
        "brain": lambda q, n: [{"source": "brain", "text": "PRIVATE42", "ref": "r", "score": 1.}],
        "workspace": lambda q, n: release.wait(2) and []})
    try:
        with caplog.at_level(logging.INFO):
            result = recall.recall("PRIVATE42", sources=["brain", "workspace"], deadline_s=0.1)
    finally:
        release.set()
    assert result["delivery_status"] == "partial" and result["results"][0]["ref"] == "r"
    stats = [r.getMessage() for r in caplog.records if "prompt-recall-sources" in r.getMessage()]
    assert len(stats) == 1 and "workspace=timeout" in stats[0] and "brain=" in stats[0]
    assert "PRIVATE42" not in stats[0]


def test_foreground_never_waits_for_a_fit_and_late_work_cannot_publish(workspace, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from core.services.prompt_sections import central_workspace_recall as central
    cache, fits, scans = workspace
    monkeypatch.setattr(central, "_ready", None)
    baseline = ms.search_memory("blå")
    started, release = threading.Event(), threading.Event()
    real = ms._fit_tfidf

    def slow(texts):
        started.set()
        assert release.wait(5)
        return real(texts)

    monkeypatch.setattr(ms, "_fit_tfidf", slow)
    with ThreadPoolExecutor(1) as pool:
        future = pool.submit(central.prepare)
        try:
            assert started.wait(5)
            assert ms.search_memory("blå") == baseline
            cache.touch()
        finally:
            release.set()
        assert not future.result()
    assert central.lexical_model(None, [c.text for c in ms._MEM_INDEX[str(cache)]["data"]["chunks"]]) is None


def _rebuild_workspace(cache, monkeypatch):
    root = cache.parent.parent
    note = root / "MEMORY.md"
    note.write_text("# Ny note\n\nFriske bønner er nu den aktuelle aftale for huset.\n")
    monkeypatch.setattr(ms, "_embed_corpus", lambda texts: np.array(
        [[1., 0.]] * len(texts), dtype=np.float32))
    ms._build_and_cache_index([note], {str(note): note.stat().st_mtime}, root)


def test_owner_rebuild_is_ready_at_replace_without_foreground_reload(workspace, monkeypatch):
    from core.services.prompt_sections import central_workspace_recall as central

    cache, fits, scans = workspace
    old = ms.search_memory("blå")
    assert central.prepare()
    monkeypatch.setattr(visible_stream_gate, "visible_streaming", lambda: True)
    _rebuild_workspace(cache, monkeypatch)
    disk = pickle.loads(cache.read_bytes())
    assert len(disk["chunks"]) == 1
    assert ms._MEM_INDEX[str(cache)]["data"]["built_at"] == disk["built_at"]
    fresh = ms.search_memory("blå")
    assert fresh != old and "Friske bønner" in fresh[0]["text"]
    assert fits == [4] and scans == [4]
    monkeypatch.setenv("JARVIS_CENTRAL_WORKSPACE_RECALL", "0")
    assert ms.search_memory("blå") == fresh and scans == [4, 1]


def test_foreign_replacement_is_normalized_once_in_verified_prompt(workspace, monkeypatch):
    from core.services.prompt_sections import central_prompt_recall as reads
    from core.services.prompt_sections import central_workspace_recall as central

    cache, _, scans = workspace
    before = ms.search_memory("blå")
    assert central.prepare()
    data = pickle.loads(cache.read_bytes())
    data["chunks"][1] = ms.Chunk("fra anden proces", "MEMORY.md", "memo")
    data["embeddings"][0] = [0., 1.]
    tmp = cache.with_suffix(".new")
    tmp.write_bytes(pickle.dumps(data))
    tmp.replace(cache)
    monkeypatch.setattr(reads, "_binding", lambda sid: (12, "uid", sid))
    with reads.assembly("blå", "s", 12), reads.decision_index("blå", "s"):
        first = ms.search_memory("blå")
        assert first != before and any(r["text"] == "fra anden proces" for r in first)
        assert ms.search_memory("blå") == first
        assert scans == [4]
    monkeypatch.setenv("JARVIS_CENTRAL_WORKSPACE_RECALL", "0")
    assert ms.search_memory("blå") == first


def test_slow_old_fit_cannot_clear_new_semantic_generation(workspace, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from core.services.prompt_sections import central_workspace_recall as central

    cache, _, scans = workspace
    ms.search_memory("blå")
    started, release = threading.Event(), threading.Event()

    def delayed_failure(texts):
        started.set()
        assert release.wait(5)
        raise ValueError("late fit")

    monkeypatch.setattr(ms, "_fit_tfidf", delayed_failure)
    with ThreadPoolExecutor(1) as pool:
        future = pool.submit(central.prepare)
        try:
            assert started.wait(5)
            _rebuild_workspace(cache, monkeypatch)
        finally:
            release.set()
        assert not future.result()
    assert "Friske bønner" in ms.search_memory("blå")[0]["text"]
    assert scans == [4]


def test_staging_failure_still_publishes_new_searchable_file(workspace, monkeypatch):
    from core.services.prompt_sections import central_workspace_recall as central
    cache, _, _ = workspace
    old = ms.search_memory("blå")
    assert central.prepare()
    normal = ms._normalized_rows
    with monkeypatch.context() as patch:
        def fail(matrix):
            raise MemoryError("no room for staged vectors")
        patch.setattr(ms, "_normalized_rows", fail)
        _rebuild_workspace(cache, patch)
    assert ms._normalized_rows is normal
    fresh = ms.search_memory("blå")
    assert fresh != old and "Friske bønner" in fresh[0]["text"]
    assert not list(cache.parent.glob("*.tmp-*"))


def test_replacement_same_mtime_changes_workspace_results(workspace):
    import os
    cache, fits, scans = workspace
    before = ms.search_memory("blå")
    assembly_prewarm._wait_and_prepare_inbox(0)
    stamp = cache.stat()
    data = pickle.loads(cache.read_bytes())
    data["chunks"][0] = ms.Chunk("helt ny kilde", "MEMORY.md", "memo")
    replacement = cache.with_suffix(".other")
    replacement.write_bytes(pickle.dumps(data))
    os.utime(replacement, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
    replacement.replace(cache)
    assert before[0]["text"] == "blå morgenkaffe"
    assert ms.search_memory("blå")[0]["text"] == "helt ny kilde"
