"""Conflicts must preserve changes made after a staged edit was prepared."""

import pytest

from core.services import staged_edits


@pytest.fixture(autouse=True)
def isolated_staging(tmp_path, monkeypatch):
    monkeypatch.setattr(staged_edits, "_STAGED_DIR", tmp_path / "state")
    from core.services import self_mutation_lineage
    monkeypatch.setattr(self_mutation_lineage, "record_self_mutation", lambda **kwargs: None)


def stage(path, content):
    assert staged_edits.stage_write(session_id="test", path=str(path), content=content)["status"] == "staged"


def test_created_after_staging_is_not_overwritten(tmp_path):
    path = tmp_path / "new.txt"
    stage(path, "staged")
    path.write_text("someone else's work")
    assert staged_edits.commit_staged("test")["status"] == "failed"
    assert path.read_text() == "someone else's work"
    assert staged_edits.list_staged("test")["count"] == 1


def test_deleted_after_staging_is_not_recreated(tmp_path):
    path = tmp_path / "existing.txt"
    path.write_text("original")
    stage(path, "staged")
    path.unlink()
    assert staged_edits.commit_staged("test")["status"] == "failed"
    assert not path.exists()


def test_symlink_replacement_does_not_overwrite_target(tmp_path):
    path = tmp_path / "existing.txt"
    target = tmp_path / "other.txt"
    path.write_text("original")
    target.write_text("original")
    stage(path, "staged")
    path.unlink()
    path.symlink_to(target)
    assert staged_edits.commit_staged("test")["status"] == "failed"
    assert target.read_text() == "original"


def test_rollback_preserves_later_change(tmp_path, monkeypatch):
    first = tmp_path / "first.txt"
    second = tmp_path / "second.txt"
    first.write_text("original")
    second.write_text("original")
    stage(first, "staged")
    stage(second, "staged")
    real_replace = staged_edits._replace_existing

    def concurrent_change(path, expected, replacement):
        if path == second:
            first.write_text("later work")
            raise RuntimeError("conflict")
        return real_replace(path, expected, replacement)

    monkeypatch.setattr(staged_edits, "_replace_existing", concurrent_change)
    result = staged_edits.commit_staged("test")
    assert result["status"] == "failed"
    assert result["rollback"][0]["status"] == "rollback-failed"
    assert first.read_text() == "later work"


def test_unchanged_files_commit_and_failed_batch_rolls_back(tmp_path):
    first = tmp_path / "first.txt"
    second = tmp_path / "second.txt"
    first.write_text("original")
    stage(first, "staged")
    stage(second, "created")
    second.write_text("conflict")
    result = staged_edits.commit_staged("test")
    assert result["status"] == "failed"
    assert first.read_text() == "original"
    second.unlink()
    result = staged_edits.commit_staged("test")
    assert result["status"] == "ok"
    assert first.read_text() == "staged"
    assert second.read_text() == "created"
