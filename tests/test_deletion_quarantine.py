"""Only durable intents may initiate or resume a move."""
import sqlite3

import pytest

from core.services import deletion_quarantine as journal, deletion_undo


def test_storage_failure_leaves_original_in_place(tmp_path, monkeypatch):
    path = tmp_path / "MEMORY.md"
    path.write_bytes(b"untouched")

    def unavailable():
        raise sqlite3.OperationalError("test storage unavailable")

    monkeypatch.setattr(journal, "connect", unavailable)
    with pytest.raises(sqlite3.OperationalError):
        journal.remove("test-owner", path, deletion_undo.file_fingerprint(path), final=False)
    assert list(tmp_path.iterdir()) == [path]
    assert path.read_bytes() == b"untouched"


def test_unarchived_file_is_kept(tmp_path):
    path = tmp_path / "USER.md"
    path.write_bytes(b"new")
    assert journal.remove("owner", path, None, final=False) == "kept"
    assert path.read_bytes() == b"new"
