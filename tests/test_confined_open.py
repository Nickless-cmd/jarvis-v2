"""Descriptorbaseret aabning under worktree-rod: symlink-flugt, special-filer, .enc, stor fil."""
from __future__ import annotations

import os

import pytest

from core.tools.confined_open import ConfinementError, open_regular_file_under
from core.tools.file_tools_exec import _exec_read_file


@pytest.fixture
def tree(tmp_path):
    root = tmp_path / "wt"
    (root / "sub").mkdir(parents=True)
    (root / "sub" / "a.txt").write_text("hej\nverden\n")
    secret = tmp_path / "secret.txt"
    secret.write_text("HEMMELIGT")
    return root, secret


def _read(root, path, **kw):
    return _exec_read_file({"path": str(path), "_runtime_confine_root": str(root), **kw})


def test_reads_regular_file_under_root(tree):
    root, _ = tree
    r = _read(root, root / "sub" / "a.txt")
    assert r["status"] == "ok" and r["text"] == "hej\nverden\n"


def test_final_symlink_to_outside_is_refused_without_disclosure(tree):
    root, secret = tree
    (root / "link").symlink_to(secret)
    r = _read(root, root / "link")
    assert r["status"] == "error" and "HEMMELIGT" not in str(r)


def test_directory_symlink_escape_is_refused(tree):
    root, secret = tree
    (root / "dl").symlink_to(secret.parent)
    r = _read(root, root / "dl" / "secret.txt")
    assert r["status"] == "error" and "HEMMELIGT" not in str(r)


def test_path_outside_root_and_dotdot_refused(tree):
    root, secret = tree
    assert _read(root, secret)["code"] == "OUTSIDE_ROOT"
    assert _read(root, str(root) + "/sub/../../secret.txt")["code"] == "OUTSIDE_ROOT"


def test_fifo_is_refused_without_blocking(tree):
    root, _ = tree
    os.mkfifo(root / "pipe")
    assert _read(root, root / "pipe")["code"] == "SPECIAL_FILE"


def test_enc_alternative_is_not_read(tree):
    root, _ = tree
    (root / "x.enc").write_bytes(b"cipher")
    assert _read(root, root / "x.enc")["code"] == "ENCRYPTED_DENIED"


def test_unsupported_safe_open_fails_closed(tree, monkeypatch):
    root, _ = tree
    import core.tools.confined_open as co
    monkeypatch.setattr(co, "_supported", lambda: False)
    with pytest.raises(ConfinementError) as e:
        open_regular_file_under(str(root), str(root / "sub" / "a.txt"))
    assert e.value.code == "SAFE_OPEN_UNSUPPORTED"


def test_large_file_confined_range_read(tree, monkeypatch):
    root, _ = tree
    import core.tools.file_tools_exec as fx
    monkeypatch.setattr(fx, "MAX_FULD_LAESNING_BYTES", 10)
    (root / "big.txt").write_text("".join(f"l{i}\n" for i in range(50)))
    r = _read(root, root / "big.txt", start_line=3, end_line=4)
    assert r["status"] == "ok" and r["text"] == "l2\nl3" and r["large_file"] is True
