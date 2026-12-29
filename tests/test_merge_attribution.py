"""Remote merges require the same six fields as a local attributed commit."""
from dataclasses import replace
from pathlib import Path
import subprocess

import pytest

from core.services.commit_attribution import validate_commit_message
from scripts import commit_with_attribution as writer
from scripts import validate_commit_attribution as check


def test_merge_body_is_complete_and_does_not_commit(monkeypatch, capsys):
    monkeypatch.setattr(writer, "commit_with_attribution", lambda **kw: pytest.fail("unexpected commit"))
    args = ["--actor", "codex", "--origin", "interactive", "--approved-by", "bjorn",
            "--message", "Reviewed PR changes", "--merge-body"]
    assert writer.main(args) == 0
    body = capsys.readouterr().out
    assert "Reviewed PR changes" in body
    assert validate_commit_message("Merge pull request #1\n\n" + body) == ()
    with pytest.raises(SystemExit):
        writer.main([*args, "--path", "file"])
    with pytest.raises(SystemExit):
        writer.main([*args, "--origin", "invalid"])


def test_merge_supplement_never_waives_the_six_fields(monkeypatch, tmp_path):
    sha, = [oid for oid in check.MERGE_CORRECTIONS if oid.startswith("6a7e00f7d")]
    record = check.MERGE_CORRECTIONS[sha]
    message = "Merge pull request #68\n"
    def show(repo, *args):
        return subprocess.CompletedProcess(args, 0, message if args[-2] == "--format=%B" else record.parents)
    monkeypatch.setattr(check, "_git", show)
    assert not check.validate_range(tmp_path, [sha])
    assert check.validate_range(tmp_path, ["1" * 40])
    for changed in (replace(record, parents="different"), replace(record, evidence=""),
                    replace(record, fields=replace(record.fields, actor_type="human"))):
        monkeypatch.setitem(check.MERGE_CORRECTIONS, sha, changed)
        assert check.validate_range(tmp_path, [sha])
    file = tmp_path / "COMMIT_EDITMSG"
    file.write_text(message)
    assert len(check.validate_message_file(file)) == 6


def test_original_objects_are_still_invalid_without_corrections():
    repo = Path(__file__).resolve().parents[1]
    revisions = tuple(check.MERGE_CORRECTIONS)
    if not (repo / ".git").exists() or any(
        subprocess.run(["git", "-C", str(repo), "cat-file", "-e", rev]).returncode for rev in revisions
    ):
        pytest.skip("needs full Git history")
    if subprocess.check_output(["git", "-C", str(repo), "rev-parse", "--is-shallow-repository"], text=True).strip() == "true":
        pytest.skip("needs complete parents")
    assert len(revisions) == 7
    for rev in revisions:
        body = subprocess.check_output(["git", "-C", str(repo), "show", "-s", "--format=%B", rev], text=True)
        assert validate_commit_message(body)
    assert check.validate_range(repo, revisions) == {}
