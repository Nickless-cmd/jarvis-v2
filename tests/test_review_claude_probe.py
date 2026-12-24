import hashlib

from core.services import agent_council as ac


def test_claude_cli_probe_reads_stored_diff(tmp_path, monkeypatch):
    f = tmp_path / "review.diff"
    f.write_bytes(b"diff --git a b\n")
    sha = hashlib.sha256(f.read_bytes()).hexdigest()
    monkeypatch.setattr("core.services.agent_cli_backend.resolve_executable", lambda p: "/usr/bin/claude")
    assert ac._sandbox_read_probe("claude-cli", root=str(tmp_path), path=str(f), want_sha256=sha)["ok"]
    assert not ac._sandbox_read_probe("claude-cli", root=str(tmp_path), path=str(f), want_sha256="0" * 64)["ok"]


def test_ruter_uden_sandkasse_afvises_stadig(monkeypatch):
    monkeypatch.setattr("core.services.agent_cli_backend.resolve_executable", lambda p: "/bin/x")
    r = ac._sandbox_read_probe("copilot-premium", root="/", path="/x", want_sha256="0")
    assert not r["ok"] and "ingen ekstern sandkasse" in r["reason"]
