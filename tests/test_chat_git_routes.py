"""Git-status-parsing og repo/vært-kontekst."""
from apps.api.jarvis_api.routes import chat  # noqa: F401  (loads the shared router first)
from apps.api.jarvis_api.routes import chat_git_routes as gitr


def test_parse_git_status_reads_branch_counts_and_numstat():
    out = gitr._parse_git_status(
        "main\n", " M a.py\n?? b.py\n", "3\t2\ta.py\n-\t-\tbin.png\n")
    assert out == {"branch": "main", "dirty": 2, "added": 3, "removed": 2}


def test_parse_git_status_handles_empty_output():
    assert gitr._parse_git_status("", "", "") == {
        "branch": "", "dirty": 0, "added": 0, "removed": 0}


def test_repo_and_host_names_the_root_basename(monkeypatch):
    monkeypatch.setattr("socket.gethostname", lambda: "CheifOne")
    assert gitr._repo_og_vaert("/media/projects/jarvis-v2") == {
        "repo": "jarvis-v2", "host": "CheifOne"}


def test_repo_and_host_is_self_safe(monkeypatch):
    monkeypatch.setattr("socket.gethostname", lambda: (_ for _ in ()).throw(OSError("x")))
    out = gitr._repo_og_vaert("")
    assert out["host"] == ""
    assert isinstance(out["repo"], str)


def test_git_none_marks_not_a_git_tree():
    assert gitr._GIT_NONE["is_git"] is False
