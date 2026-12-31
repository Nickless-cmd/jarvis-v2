"""Fresh input for the scoped inbox. No prompt text or authorization is shared."""
import json
import os
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest

from core.runtime import state_store
from core.services import (
    assembly_prewarm, central_inbox_sources as index, central_xproc, inbox_binding,
    inbox_view_scope, prompt_assembly_runtime, side_tasks,
)


@pytest.fixture
def source(tmp_path, monkeypatch):
    monkeypatch.setattr(state_store, "_STATE_DIR", tmp_path)
    monkeypatch.setattr(central_xproc, "process_role", lambda: "api")
    monkeypatch.setattr(assembly_prewarm, "assembly_prewarm_enabled", lambda: True)
    monkeypatch.setattr(prompt_assembly_runtime, "visible_prompt_assembly_active", lambda: True)
    monkeypatch.setattr(index, "_ready", None)
    monkeypatch.delenv("JARVIS_CENTRAL_INBOX_INDEX", raising=False)
    return tmp_path / "side_tasks.json"


def store(rows):
    state_store.save_json_strict("side_tasks", rows)


def test_all_open_statuses_in_order_and_no_private_text_in_index(source):
    text = 'PRIVATE-æ🙂 ]\\",'
    rows = [{"status": status, "title": text, "nested": [n, {"key": "},]"}]}
            for n, status in enumerate(("completed", "activated", "running", "queued", "paused",
                                         "failed", "blocked", "pending", "dismissed", "pending"))]
    source.write_bytes((json.dumps(rows, indent=3, ensure_ascii=False) + "\n").replace("\n", "\r\n").encode())
    expected = side_tasks.list_open()
    assert len(expected) == 8
    assert index.prepare()
    assert text not in repr(index._ready)
    assert index.open_rows() == expected
    index.open_rows()[0]["nested"].clear()
    assert index.open_rows() == expected


def test_replacement_same_size_mtime_and_removal_cannot_reuse_offsets(source):
    a = [{"status": "pending"}, {"status": "dismissed"}]
    store(a)
    assert index.prepare()
    before = source.stat()
    store(a[::-1])
    os.utime(source, ns=(before.st_atime_ns, before.st_mtime_ns))
    assert source.stat().st_size == before.st_size
    assert index.open_rows() is None
    assert index.prepare()
    assert index.open_rows() == a[:1]
    source.unlink()
    assert index.open_rows() is None


@pytest.mark.parametrize("data", ["[", "null", '[{"status":"pending"},]', '[]{}', '[1,,2]', '[null]', '[42]', '[{}]',
                                  '[{"status":"pending"},null]', '[{"status":"future"}]', '[{"status":[]}]'])
def test_bad_files_defer_to_normal_source(source, data):
    store([])
    assert index.prepare()
    assert index.open_rows() == []
    source.write_text(data)
    assert not index.prepare()
    assert index.open_rows() is None


def test_reader_does_not_wait_for_background_or_accept_replaced_file(source, monkeypatch):
    store([{"status": "running"}])
    entered, finish = Event(), Event()
    real = index._spans

    def slow(*args):
        entered.set()
        assert finish.wait(4)
        return real(*args)

    monkeypatch.setattr(index, "_spans", slow)
    with ThreadPoolExecutor(1) as pool:
        future = pool.submit(index.prepare)
        try:
            assert entered.wait(4)
            store([{"status": "completed"}])
            assert index.open_rows() is None
        finally:
            finish.set()
        assert not future.result()
    assert index.open_rows() is None


def test_only_prompt_reader_and_api_prewarm(source, monkeypatch):
    store([{"status": "blocked"}])
    assert index.prepare()
    monkeypatch.setattr(prompt_assembly_runtime, "visible_prompt_assembly_active", lambda: False)
    assert index.open_rows() is None
    monkeypatch.setattr(prompt_assembly_runtime, "visible_prompt_assembly_active", lambda: True)
    monkeypatch.setenv("JARVIS_CENTRAL_INBOX_INDEX", "0")
    assert index.open_rows() is None
    assert not index.prepare()
    monkeypatch.delenv("JARVIS_CENTRAL_INBOX_INDEX")
    monkeypatch.setattr(central_xproc, "process_role", lambda: "runtime")
    assert not index.prepare()


def test_source_index_does_not_replace_scoped_authority_or_live_status(source, monkeypatch):
    scope = inbox_binding.InboxScope("u", "code", "one", "w", "git", "/tmp/r")
    other = inbox_binding.InboxScope("v", "code", "two", "x", "git", "/tmp/t")
    store([dict(status="pending", side_task_id=sid, occurrence_id="occ", title=sid)
           for sid in ("foreign", "mine")])
    allowed = {"mine": scope, "foreign": other}

    def resolve(sid, occ):
        return inbox_binding.SourceAuthority(allowed[sid], "side_task", sid, occ, "ref", 1)

    monkeypatch.setattr(inbox_binding, "_resolvers", {"side_task": resolve})
    monkeypatch.setattr(inbox_binding, "_validate_scope", lambda s: s in (scope, other))
    def read():
        return inbox_view_scope._read_side_opgaver(scope, None)
    before = read()
    assert [r["title"] for r, _ in before.authorized] == ["mine"]
    assert index.prepare()
    calls = []
    original = state_store.load_json

    def scan(name, default):
        if name == "side_tasks":
            calls.append(1)
        return original(name, default)

    monkeypatch.setattr(state_store, "load_json", scan)
    assert read() == before
    assert not calls
    allowed["mine"] = other
    assert read().authorized == []
    assert not calls
    store([])
    assert read().authorized == []
    assert calls == [1]


def test_no_mixed_read_when_another_writer_finishes(source, monkeypatch):
    store([{"status": "pending", "title": "not-current"}])
    assert index.prepare()
    decode = json.loads
    def changed(*args, **kwargs):
        item = decode(*args, **kwargs)
        store([])
        return item
    from types import SimpleNamespace
    monkeypatch.setattr(index, "json", SimpleNamespace(loads=changed))
    assert index.open_rows() is None


def test_background_only_rebuilds_on_change_and_respects_prewarm_deadline(source, monkeypatch):
    from types import SimpleNamespace
    clock = [0]
    builds = []
    real = index._spans

    def trace(raw):
        builds.append(clock[0])
        return real(raw)

    def advance(seconds):
        clock[0] += seconds
        if clock[0] == 10:
            store([])

    store([{"status": "pending"}])
    monkeypatch.setattr(index, "_spans", trace)
    monkeypatch.setattr(assembly_prewarm, "time", SimpleNamespace(
        monotonic=lambda: clock[0], sleep=advance,
    ))
    assembly_prewarm._wait_and_prepare_inbox(35)
    assert clock == [35]
    assert builds == [0, 10]
    assert index.open_rows() == []
