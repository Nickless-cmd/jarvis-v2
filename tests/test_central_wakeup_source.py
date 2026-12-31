"""Fresh canonical wakeup resolution, including races with the API prewarm loop."""
import json
import os

import pytest

from core.identity import workspace_context as wc
from core.runtime import state_store
from core.services import (
    assembly_prewarm, central_xproc, inbox_view_scope, prompt_assembly_runtime,
    self_wakeup as wakeups, self_wakeup_inbox_adapter as adapter, visible_stream_gate,
)
from tests.inbox_admission_support import world  # noqa: F401


@pytest.fixture
def prepared(world, monkeypatch):
    monkeypatch.setattr(central_xproc, "process_role", lambda: "api")
    monkeypatch.setattr(assembly_prewarm, "assembly_prewarm_enabled", lambda: True)
    monkeypatch.setattr(visible_stream_gate, "visible_streaming", lambda: False)
    monkeypatch.delenv("JARVIS_CENTRAL_INBOX_INDEX", raising=False)
    monkeypatch.setattr(prompt_assembly_runtime, "visible_prompt_assembly_active", lambda: True)
    token = wc.set_session_id(world[3])
    try:
        row = wakeups.schedule_self_wakeup(delay_seconds=300, prompt="Ærlig test 🔔", reason="ci")["wakeup"]
        rows = [None, {"other": "Æ🎯 ] }"}, row, dict(row, status="cancelled")]
        path = state_store._path("self_wakeups")
        path.write_bytes(json.dumps(rows, ensure_ascii=False, indent=2).replace("\n", "\r\n").encode())
        assembly_prewarm._wait_and_prepare_inbox(0)
        yield row, path
    finally:
        wc.reset_context(token)


def test_scoped_projection_keeps_live_decisions_without_reparsing_per_item(prepared, monkeypatch):
    row, path = prepared
    scope = adapter.capture_current_scope_strict()
    current = adapter.resolve(row["wakeup_id"], row["occurrence_id"])
    assert current.active and current.scope == scope
    monkeypatch.setenv("JARVIS_CENTRAL_INBOX_INDEX", "0")
    expected = inbox_view_scope._read_vaekninger(scope, None)
    assert expected.authorized and row["wakeup_id"] in expected.pending_wakeup_ids
    monkeypatch.delenv("JARVIS_CENTRAL_INBOX_INDEX")
    original = wakeups._load
    scans = []

    def measured_load():
        scans.append(1)
        return original()

    monkeypatch.setattr(wakeups, "_load", measured_load)
    actual = inbox_view_scope._read_vaekninger(scope, None)
    assert actual == expected
    assert len(scans) == 1  # list_wakeups only, no full reload for each resolution
    monkeypatch.setattr(adapter, "_durable_user_role", lambda owner: None)
    assert not adapter.resolve(row["wakeup_id"], row["occurrence_id"]).active


def test_key_rotation_and_corrupt_file_use_current_source(prepared):
    row, path = prepared
    key = row["wakeup_id"], row["occurrence_id"]
    assert adapter.resolve(*key).active
    old = path.stat()
    new = path.with_suffix(".next")
    raw = path.read_bytes()
    # Both variants are seven bytes. Identical size and mtime must not hide a change.
    new.write_bytes(raw.replace(b'"pending"', b'"expired"'))
    os.utime(new, ns=(old.st_atime_ns, old.st_mtime_ns))
    new.replace(path)
    assert not adapter.resolve(*key).active
    path.write_bytes(b"[{")
    assert adapter.resolve(*key) is None
    path.unlink()
    assert adapter.resolve(*key) is None


def test_index_is_prompt_only_and_contains_no_user_text(prepared, monkeypatch):
    from core.services.prompt_sections import central_wakeup_source as index

    row, path = prepared
    key = row["wakeup_id"], row["occurrence_id"]
    assert index.read_row(*key) == row
    assert row["wakeup_id"] not in repr(index._ready)
    assert "Ærlig test" not in repr(index._ready)
    assert index.read_row(key[0], "other") is None
    monkeypatch.setattr(prompt_assembly_runtime, "visible_prompt_assembly_active", lambda: False)
    assert index.read_row(*key) is None
    monkeypatch.setattr(prompt_assembly_runtime, "visible_prompt_assembly_active", lambda: True)
    monkeypatch.setenv("JARVIS_CENTRAL_INBOX_INDEX", "0")
    assert index.read_row(*key) is None
    monkeypatch.delenv("JARVIS_CENTRAL_INBOX_INDEX")
    monkeypatch.setattr(central_xproc, "process_role", lambda: "runtime")
    assert index.read_row(*key) is None


def test_live_replacement_during_read_rechecks_generation(prepared, monkeypatch):
    from core.services.prompt_sections import central_wakeup_source as index

    row, path = prepared
    original = json.loads
    changed = False

    def replace(src, *args, **kwargs):
        nonlocal changed
        result = original(src, *args, **kwargs)
        if isinstance(result, dict) and result.get("wakeup_id") == row["wakeup_id"] and not changed:
            changed = True
            wakeups._save([dict(row, status="cancelled")])
        return result

    monkeypatch.setattr(index.json, "loads", replace)
    assert not adapter.resolve(row["wakeup_id"], row["occurrence_id"]).active
    assert changed


def test_changed_generation_waits_for_idle_and_never_uses_stale_data(prepared, monkeypatch):
    from core.services.prompt_sections import central_wakeup_source as index

    row, path = prepared
    key = row["wakeup_id"], row["occurrence_id"]
    assert index.read_row(*key) == row
    monkeypatch.setattr(visible_stream_gate, "visible_streaming", lambda: True)
    wakeups._save([dict(row, status="consumed")])
    assert not index.prepare() and index.read_row(*key) is None
    assert not adapter.resolve(*key).active
    monkeypatch.setattr(visible_stream_gate, "visible_streaming", lambda: False)
    assert index.prepare()
    assert index.read_row(*key)["status"] == "consumed"
    path.write_bytes(b'[{"wakeup_id":"abc"},')
    assert not index.prepare()
    assert index.read_row("abc", "abc") is None


def test_mixed_wakeup_lifecycle_preserves_first_duplicate_and_offsets(prepared, monkeypatch):
    from core.services.prompt_sections import central_wakeup_source as index

    row, path = prepared
    key = row["wakeup_id"], row["occurrence_id"]
    terminal = [dict(row, wakeup_id=f"wake-{s}", occurrence_id=f"occ-{s}", status=s)
                for s in ("fired", "consumed", "cancelled", "interrupted")]
    rows = [*terminal, row, dict(row, status="consumed")]
    path.write_bytes(json.dumps(rows, ensure_ascii=False, indent=2).replace("\n", "\r\n").encode())
    assert index.prepare()
    assert index.read_row(*key) == row
    for item in terminal:
        assert index.read_row(item["wakeup_id"], item["occurrence_id"]) == item
    monkeypatch.setattr(wakeups, "_load", lambda: pytest.fail("unexpected full scan"))
    assert adapter.resolve(*key).active
    state_store.save_json_strict("self_wakeups", [dict(row, status="consumed"), *terminal])
    assert index.read_row(*key) is None
    assert index.prepare() and not adapter.resolve(*key).active
