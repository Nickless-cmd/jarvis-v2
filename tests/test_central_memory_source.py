"""Fresh memory, unchanged masking and selection with a numeric source index."""
import os
from dataclasses import replace
from types import SimpleNamespace

import pytest

from core.identity import users, workspace_bootstrap, workspace_context as wc
from core.services import assembly_prewarm, central_xproc, prompt_assembly_runtime, secret_redaction
from core.services.prompt_sections import memory_selection as memory


@pytest.fixture
def source(tmp_path, monkeypatch, isolated_runtime):
    from core.services.prompt_sections import central_memory_source as index

    monkeypatch.setattr(workspace_bootstrap, "WORKSPACES_DIR", tmp_path)
    monkeypatch.setattr(users, "get_owner", lambda: SimpleNamespace(discord_id="uid", workspace="desk"))
    monkeypatch.setattr(central_xproc, "process_role", lambda: "api")
    monkeypatch.setattr(assembly_prewarm, "assembly_prewarm_enabled", lambda: True)
    monkeypatch.setattr(prompt_assembly_runtime, "visible_prompt_assembly_active", lambda: True)
    monkeypatch.setattr(index, "_ready", None)
    monkeypatch.delenv("JARVIS_CENTRAL_MEMORY_INDEX", raising=False)
    path = tmp_path / "desk" / "MEMORY.md"
    path.parent.mkdir(exist_ok=True)
    path.write_text("# Basis\n" + "- Ældre privat materiale 🙂\n" * 100 +
                    "password = " + "z" * 19 + "\n- GPU er blå\n")
    token = wc.set_context(workspace_name="desk", user_id="uid", role="owner")
    try:
        yield path, index
    finally:
        wc.reset_context(token)


def test_prewarm_moves_full_scan_off_turn_but_keeps_current_mask_and_order(source, monkeypatch):
    path, index = source
    original = secret_redaction.redact
    scanned = []

    def scan(value):
        scanned.append(len(value))
        return original(value)

    monkeypatch.setattr(secret_redaction, "redact", scan)
    assembly_prewarm._wait_and_prepare_inbox(0)
    assert index._ready is not None
    assert "privat" not in repr(index._ready) and "z" * 19 not in repr(index._ready)
    scanned.clear()
    assert memory._workspace_memory_line_count(path) == 102
    rows = memory._workspace_memory_entries(path)
    assert rows == ["Ældre privat materiale 🙂"] * 100 + ["password = [hemmelighed fjernet]", "GPU er blå"]
    assert sum(scanned) < len(path.read_text()) // 4
    assert index.prepare()
    assert sum(scanned) < len(path.read_text()) // 4


def test_replacement_same_size_and_mtime_and_mask_mismatch_reread(source):
    path, index = source
    assert index.prepare()
    old = path.stat()
    raw = path.read_text()
    index._ready = replace(index._ready, spans=())
    assert index.masked_text(path, raw) is None
    assert "z" * 19 not in secret_redaction.read_for_prompt(path)
    path.write_text(raw.replace("blå", "grå").replace("z" * 19, "y" * 19))
    os.utime(path, ns=(old.st_atime_ns, old.st_mtime_ns))
    assert index.masked_text(path, path.read_text()) is None
    assert memory._workspace_memory_entries(path)[-2:] == ["password = [hemmelighed fjernet]", "GPU er grå"]
    assert index.prepare()
    assert index.masked_text(path, path.read_text()) == secret_redaction.redact(path.read_text())
    path.unlink()
    assert not index.prepare()
    assert memory._workspace_memory_entries(path) == []


@pytest.mark.parametrize("role,user,workspace", [
    ("member", "uid", "desk"), ("owner", "else", "desk"), ("owner", "uid", "else"), ("", "", "desk"),
])
def test_preparation_does_not_grant_workspace_access(source, role, user, workspace):
    path, index = source
    assert index.prepare()
    token = wc.set_context(workspace_name=workspace, user_id=user, role=role)
    try:
        assert index.masked_text(path, path.read_text()) is None
    finally:
        wc.reset_context(token)


def test_no_wait_or_reuse_during_rewrite_or_when_disabled(source, monkeypatch):
    from core.services.visible_stream_gate import visible_stream
    path, index = source
    with visible_stream():
        assert not index.prepare()
    assert index.prepare()
    assert index.masked_text(path.with_name("OTHER.md"), path.read_text()) is None
    original = secret_redaction.redact

    def change_during_scan(raw):
        path.write_text("# rewritten\n- Næste version\n")
        return original(raw)

    path.write_text(path.read_text() + "more\n")
    monkeypatch.setattr(secret_redaction, "redact", change_during_scan)
    assert not index.prepare()
    monkeypatch.setattr(secret_redaction, "redact", original)
    assert index.prepare()
    assert memory._workspace_memory_entries(path) == ["Næste version"]
    monkeypatch.setenv("JARVIS_CENTRAL_MEMORY_INDEX", "0")
    assert index.masked_text(path, path.read_text()) is None
    assert not index.prepare()


def test_short_prompt_keeps_the_same_choice_after_new_entry(source):
    path, index = source

    def select():
        return memory._workspace_memory_section(path, label="MEMORY.md", user_message="min GPU",
                                               max_lines=3, max_chars=500, workspace_dir=path.parent)

    original = select()
    assert original.lines == ["GPU er blå"]
    assert index.prepare()
    assert select() == original
    path.write_text("# next\n- GPU er grøn\n")
    assert select().lines == ["GPU er grøn"]


def test_full_file_scan_is_absent_during_visible_fallback(source, monkeypatch):
    path, index = source
    path.write_text("- linje\n" * 250)
    assembly_prewarm._wait_and_prepare_inbox(0)
    sizes = []
    original = secret_redaction.redact
    monkeypatch.setattr(secret_redaction, "redact", lambda s: sizes.append(len(s)) or original(s))
    assert memory._workspace_memory_entries(path) == ["linje"] * 250
    assert sum(sizes) == 0
    monkeypatch.setattr(prompt_assembly_runtime, "visible_prompt_assembly_active", lambda: False)
    assert index.masked_text(path, path.read_text()) is None


def test_change_in_masking_rules_forces_full_recheck(source, monkeypatch):
    import re
    path, index = source
    path.write_text("- Ældre privat materiale 🙂\n" + "- neutrale noter\n" * 100)
    assert index.prepare()
    monkeypatch.setattr(secret_redaction, "_MOENSTRE",
                        (*secret_redaction._MOENSTRE, re.compile("Ældre privat materiale")))
    rows = memory._workspace_memory_entries(path)
    assert rows[0] == "[hemmelighed fjernet] 🙂"
