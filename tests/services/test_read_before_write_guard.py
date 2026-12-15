"""Tests for read_before_write_guard — cross-worker + bash overwrite detection."""
from __future__ import annotations

from pathlib import Path

import pytest

from core.services import read_before_write_guard as rbw
from core.services import shared_cache as sc


@pytest.fixture(autouse=True)
def _clean_state():
    sc.invalidate_prefix(rbw._CACHE_KEY_PREFIX)
    yield
    sc.invalidate_prefix(rbw._CACHE_KEY_PREFIX)


@pytest.fixture
def protected_file(tmp_path):
    """Create a SOUL.md file with content to be protected."""
    f = tmp_path / "SOUL.md"
    f.write_text("# SOUL\n\noriginal content\n", encoding="utf-8")
    return f


# ── write_file guard ─────────────────────────────────────────


def test_write_unprotected_file_always_allowed(tmp_path):
    f = tmp_path / "notes.txt"
    f.write_text("hello", encoding="utf-8")
    allowed, reason = rbw.check_read_before_write(str(f), session_id="s1")
    assert allowed is True
    assert reason is None


def test_write_new_protected_file_allowed(tmp_path):
    """If the protected file doesn't exist yet, allow — no data to lose."""
    target = tmp_path / "SOUL.md"
    allowed, reason = rbw.check_read_before_write(str(target), session_id="s1")
    assert allowed is True


def test_write_existing_protected_without_read_blocked(protected_file):
    allowed, reason = rbw.check_read_before_write(str(protected_file), session_id="s1")
    assert allowed is False
    assert "READ-BEFORE-WRITE GUARD" in reason
    assert "SOUL.md" in reason


def test_write_after_read_allowed(protected_file):
    rbw.record_read(str(protected_file), session_id="s1")
    allowed, reason = rbw.check_read_before_write(str(protected_file), session_id="s1")
    assert allowed is True


def test_read_in_other_session_does_not_help(protected_file):
    rbw.record_read(str(protected_file), session_id="s2")
    allowed, _ = rbw.check_read_before_write(str(protected_file), session_id="s1")
    assert allowed is False


def test_default_session_read_satisfies_any_session(protected_file):
    """Many callers pass session_id='default'. A read under 'default' should
    also satisfy a write check from any session — fallback path."""
    rbw.record_read(str(protected_file), session_id="default")
    allowed, _ = rbw.check_read_before_write(str(protected_file), session_id="custom")
    assert allowed is True


# ── bash command guard ──────────────────────────────────────


def test_bash_safe_command_allowed():
    allowed, _ = rbw.check_bash_command_safe("ls -la /tmp")
    assert allowed is True


def test_bash_safe_grep_with_filename_in_match_allowed():
    """grep'ing for a string that contains 'SOUL.md' should NOT trigger the
    overwrite-pattern detector — only cp/mv/>/tee/sed do."""
    allowed, _ = rbw.check_bash_command_safe("grep SOUL.md /some/file.txt")
    assert allowed is True


def test_bash_cp_to_protected_file_blocked(protected_file, tmp_path):
    """cp source.txt SOUL.md without prior read → block."""
    src = tmp_path / "new.md"
    src.write_text("new", encoding="utf-8")
    cmd = f"cp {src} {protected_file}"
    allowed, reason = rbw.check_bash_command_safe(cmd)
    assert allowed is False
    assert "SOUL.md" in reason


def test_bash_cp_to_protected_file_allowed_after_read(protected_file, tmp_path):
    src = tmp_path / "new.md"
    src.write_text("new", encoding="utf-8")
    rbw.record_read(str(protected_file))
    cmd = f"cp {src} {protected_file}"
    allowed, _ = rbw.check_bash_command_safe(cmd)
    assert allowed is True


def test_bash_cp_to_directory_containing_protected_blocked(protected_file, tmp_path):
    """cp source.md /target/dir/ where dir contains SOUL.md → block."""
    src = tmp_path / "new_SOUL.md"
    src.write_text("new soul", encoding="utf-8")
    target_dir = protected_file.parent
    # Simulate Jarvis' bug: cp src/SOUL.md /target/dir/  → lands as dir/SOUL.md
    src.rename(target_dir.parent / "src_SOUL.md")
    src = target_dir.parent / "src_SOUL.md"
    cmd = f"cp {src.parent}/SOUL.md {target_dir}/"
    allowed, reason = rbw.check_bash_command_safe(cmd)
    # The detector should flag protected_file as target. SOUL.md is in cmd
    # and protected_file exists in target_dir.
    assert allowed is False
    assert "SOUL.md" in reason


def test_bash_redirect_to_protected_blocked(protected_file):
    cmd = f"echo 'new content' > {protected_file}"
    allowed, reason = rbw.check_bash_command_safe(cmd)
    assert allowed is False


def test_bash_append_redirect_to_protected_blocked(protected_file):
    cmd = f"echo 'append' >> {protected_file}"
    allowed, reason = rbw.check_bash_command_safe(cmd)
    assert allowed is False


def test_bash_tee_to_protected_blocked(protected_file):
    cmd = f"echo 'new' | tee {protected_file}"
    allowed, reason = rbw.check_bash_command_safe(cmd)
    assert allowed is False


def test_bash_mv_to_protected_blocked(protected_file, tmp_path):
    src = tmp_path / "new.md"
    src.write_text("new", encoding="utf-8")
    cmd = f"mv {src} {protected_file}"
    allowed, reason = rbw.check_bash_command_safe(cmd)
    assert allowed is False


def test_bash_command_without_protected_pathname_allowed():
    cmd = "cp /tmp/foo.txt /tmp/bar.txt"
    allowed, _ = rbw.check_bash_command_safe(cmd)
    assert allowed is True


def test_record_read_persists_to_shared_cache(protected_file):
    rbw.record_read(str(protected_file), session_id="test-session")
    reads = rbw.get_session_reads("test-session")
    assert str(protected_file.resolve()) in reads


def test_clear_session(protected_file):
    rbw.record_read(str(protected_file), session_id="to-clear")
    assert len(rbw.get_session_reads("to-clear")) > 0
    rbw.clear_session("to-clear")
    assert rbw.get_session_reads("to-clear") == set()


def test_is_protected():
    assert rbw.is_protected("/path/SOUL.md") is True
    assert rbw.is_protected("/path/IDENTITY.md") is True
    assert rbw.is_protected("/path/random.md") is False
    assert rbw.is_protected("/path/SOUL.md.bak") is False


# ── batch: flere read_file i samme runde, derefter edit af alle (side-e96261db71) ──


def test_batch_reads_then_edit_all_files_allowed(tmp_path):
    """To (og flere) filer laest PARALLELT i samme runde skal alle kunne redigeres.

    Moenster fra side-e96261db71: pricing.py + inventory.py laest i én batch;
    kun inventory.py kunne redigeres bagefter.
    """
    import threading

    from core.tools import file_tools_exec as fx

    files = []
    for name in ("pricing.py", "inventory.py", "a.py", "b.py", "c.py", "d.py"):
        p = tmp_path / name
        p.write_text("x = 1\n", encoding="utf-8")
        files.append(p)
    sess = {"_runtime_session_id": "batch-sess"}
    threads = [
        threading.Thread(target=fx._exec_read_file, args=({"path": str(p), **sess},))
        for p in files
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    for p in files:
        res = fx._exec_edit_file(
            {"path": str(p), "old_text": "x = 1", "new_text": "x = 2", **sess}
        )
        assert res.get("status") == "ok", f"{p.name}: {res}"
        assert p.read_text(encoding="utf-8").startswith("x = 2")


def test_batch_reads_then_write_all_files_allowed(tmp_path):
    from core.tools import file_tools_exec as fx

    files = [tmp_path / "pricing.py", tmp_path / "inventory.py"]
    sess = {"_runtime_session_id": "batch-sess-w"}
    for p in files:
        p.write_text("x = 1\n", encoding="utf-8")
        fx._exec_read_file({"path": str(p), **sess})
    for p in files:
        res = fx._exec_write_file({"path": str(p), "content": "x = 3\n", **sess})
        assert res.get("status") == "ok", f"{p.name}: {res}"


def test_read_under_session_edit_without_session_is_blocked(tmp_path):
    """Dokumenterer den ENE reelle noegle-asymmetri: laest under session S,
    men edit uden session-stempel (-> "default") giver guard_blocked."""
    from core.tools import file_tools_exec as fx

    p = tmp_path / "pricing.py"
    p.write_text("x = 1\n", encoding="utf-8")
    fx._exec_read_file({"path": str(p), "_runtime_session_id": "S"})
    res = fx._exec_edit_file({"path": str(p), "old_text": "x = 1", "new_text": "x = 2"})
    assert res.get("status") == "guard_blocked"
