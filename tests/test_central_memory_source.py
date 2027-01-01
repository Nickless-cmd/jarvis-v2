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


def test_user_sections_read_live_text_with_independent_verified_masks(source, monkeypatch):
    from core.services.prompt_sections import learned_about_user as learned

    memory_path, index = source
    path = memory_path.with_name("USER.md")
    raw = ("## Kerne\n- Danske svar\n## Personal\n- Blå jakke\n"
           + "- password = " + "z" * 19 + "\n## People\n- Alma\n"
           + "## Lært\n- Korte forklaringer mellem værktøjskald\n" + "- Andet eksempel\n" * 300)
    path.write_text(raw)
    monkeypatch.setattr(learned, "note_selected", lambda lines: None)
    monkeypatch.setattr(index, "_profile_ready", None, raising=False)

    def render():
        return (learned.core_lines(path.parent),
                learned.build_learned_section("korte forklaringer mellem værktøjskald", workspace_dir=path.parent),
                learned.build_profile_section(workspace_dir=path.parent))
    expected = render()
    assert expected[0] and expected[1] and "Alma" in expected[2]
    assert "z" * 19 not in expected[2] and "[hemmelighed fjernet]" in expected[2]
    assembly_prewarm._wait_and_prepare_inbox(0)
    original = secret_redaction.redact
    scanned = []

    def scan(value):
        scanned.append(len(value))
        return original(value)

    monkeypatch.setattr(secret_redaction, "redact", scan)
    assert render() == expected
    assert sum(scanned) < len(raw) // 3
    assert "Alma" not in repr(index._profile_ready) and "z" * 19 not in repr(index._profile_ready)
    assert index.masked_text(memory_path, raw) is None
    assert index.line_count(memory_path, memory_path.read_text()) == 102
    index._profile_ready = replace(index._profile_ready, spans=())
    assert index.masked_text(path, raw) is None
    assert render() == expected
    assert len(raw) in scanned

    old = path.stat()
    new = raw.replace("Alma", "Else").replace("z" * 19, "y" * 19)
    path.write_text(new)
    os.utime(path, ns=(old.st_atime_ns, old.st_mtime_ns))
    assert index.masked_text(path, new) is None
    assert secret_redaction.read_for_prompt(path) == original(new)
    assert "Else" in render()[2] and "y" * 19 not in render()[2]


def test_profile_index_cannot_cross_owner_rule_file_or_version_change(source, monkeypatch):
    parent, index = source
    path = parent.with_name("USER.md")
    raw = "## Personal\n- Dansk\n"
    path.write_text(raw)
    monkeypatch.setattr(index, "_profile_ready", None, raising=False)
    assert index.prepare_profile()
    assert index.masked_text(path, raw) == raw
    for role, uid, desk in (("member", "uid", "desk"), ("owner", "other", "desk"),
                            ("owner", "uid", "other")):
        token = wc.set_context(workspace_name=desk, user_id=uid, role=role)
        try:
            assert index.masked_text(path, raw) is None
        finally:
            wc.reset_context(token)
    with monkeypatch.context() as m:
        m.setattr(secret_redaction, "_MASKE", "test-mask")
        assert index.masked_text(path, raw) is None
    with monkeypatch.context() as m:
        m.setenv("JARVIS_CENTRAL_MEMORY_INDEX", "0")
        assert index.masked_text(path, raw) is None
    old = path.stat()
    path.write_text(raw.replace("Dansk", "Norsk"))
    os.utime(path, ns=(old.st_atime_ns, old.st_mtime_ns))
    assert index.masked_text(path, raw) is None
    assert "Norsk" in secret_redaction.read_for_prompt(path)
    path.unlink()
    path.symlink_to(parent)
    assert not index.prepare_profile()
    assert index.masked_text(path, raw) is None
