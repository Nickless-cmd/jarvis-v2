"""commit_attributed — beskeden må ikke fortolkes af en shell.

Målt 30/10-2026: ``bash "git commit -m '<besked>'"`` skar ``running`` ud af
en commit-besked, fordi bash udførte backticks som kommando-substitution FØR
git så beskeden. Reglen om at bruge en quoted heredoc stod i prompten den
tur. Værnet her er ikke en påmindelse — det er en anden handlingsvej:
beskeden er et JSON-argument og skrives til en temp-fil som ``git commit -F``
læser. Denne suite holder på at den vej ikke fortolker noget.
"""

from __future__ import annotations

import subprocess

import pytest

from core.tools.commit_attributed_tool import (
    COMMIT_ATTRIBUTED_TOOL_DEFINITIONS,
    COMMIT_ATTRIBUTED_TOOL_HANDLERS,
    _exec_commit_attributed,
)


def _git(repo, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        timeout=30,
    )


@pytest.fixture()
def repo(tmp_path):
    r = tmp_path / "repo"
    r.mkdir()
    _git(r, "init", "-q", "-b", "main")
    _git(r, "config", "user.name", "Test")
    _git(r, "config", "user.email", "t@t.dk")
    (r / "a.txt").write_text("x\n", encoding="utf-8")
    return r


def test_backticks_og_variabler_overlever_i_beskeden(repo):
    """Det konkrete tab: ordet inde i backticks forsvandt ud af beskeden."""
    besked = 'fix(turn): `running` er ikke terminalt — $HOME og "citation"'
    result = _exec_commit_attributed(
        {"message": besked, "files": ["a.txt"], "repo": str(repo)}
    )

    assert result["status"] == "ok", result
    gemt = _git(repo, "log", "-1", "--format=%B").stdout
    assert "`running`" in gemt
    assert "$HOME" in gemt
    assert '"citation"' in gemt


def test_attribution_er_jarvis_ikke_bjorn(repo):
    """Actor-feltet afgør hvem commit'en tilskrives — det må ikke arve Bjørns."""
    result = _exec_commit_attributed(
        {"message": "chore: test", "files": ["a.txt"], "repo": str(repo)}
    )
    assert result["status"] == "ok", result

    gemt = _git(repo, "log", "-1", "--format=%B").stdout
    assert "Actor: jarvis" in gemt
    assert "Actor-Type: agent" in gemt
    assert "Approved-By: bjorn" in gemt
    assert "Actor: bjorn" not in gemt


def test_tom_besked_afvises(repo):
    result = _exec_commit_attributed(
        {"message": "   ", "files": ["a.txt"], "repo": str(repo)}
    )
    assert result["status"] == "error"
    assert "message" in result["error"]


def test_ingen_aendringer_giver_nochange(repo):
    (repo / "a.txt").write_text("x\n", encoding="utf-8")
    first = _exec_commit_attributed(
        {"message": "chore: første", "files": ["a.txt"], "repo": str(repo)}
    )
    assert first["status"] == "ok", first

    result = _exec_commit_attributed(
        {"message": "chore: anden", "files": ["a.txt"], "repo": str(repo)}
    )
    assert result["status"] == "nochange", result


def test_kun_valgte_filer_committes(repo):
    (repo / "a.txt").write_text("a\n", encoding="utf-8")
    (repo / "b.txt").write_text("b\n", encoding="utf-8")

    result = _exec_commit_attributed(
        {"message": "feat: kun a", "files": ["a.txt"], "repo": str(repo)}
    )
    assert result["status"] == "ok", result

    filer = _git(repo, "show", "--name-only", "--format=", "HEAD").stdout.split()
    assert "a.txt" in filer
    assert "b.txt" not in filer


def test_vaerktoejet_er_registreret():
    """Et værktøj der ikke kan kaldes er teater — navnet skal stå begge steder."""
    navne = [
        d.get("function", {}).get("name")
        for d in COMMIT_ATTRIBUTED_TOOL_DEFINITIONS
    ]
    assert navne == ["commit_attributed"]
    assert "commit_attributed" in COMMIT_ATTRIBUTED_TOOL_HANDLERS

    from core.tools.simple_tools import TOOL_DEFINITIONS, _TOOL_HANDLERS

    katalog = [d.get("function", {}).get("name") for d in TOOL_DEFINITIONS]
    assert katalog.count("commit_attributed") == 1
    assert "commit_attributed" in _TOOL_HANDLERS

    params = COMMIT_ATTRIBUTED_TOOL_DEFINITIONS[0]["function"]["parameters"]
    assert "files" in params["required"]


# ── Commit-ejerskab i delt arbejdstræ (ec0b71186, 2/12-2026) ────────────────


def _init_committed_repo(tmp_path):
    r = tmp_path / "shared"
    r.mkdir()
    _git(r, "init", "-q", "-b", "main")
    _git(r, "config", "user.name", "Test")
    _git(r, "config", "user.email", "t@t.dk")
    (r / "DEVLOG.md").write_text("base devlog\n", encoding="utf-8")
    (r / "mcp_capabilities.py").write_text("base cap\n", encoding="utf-8")
    (r / "mcp_server.py").write_text("base srv\n", encoding="utf-8")
    _git(r, "add", "DEVLOG.md", "mcp_capabilities.py", "mcp_server.py")
    _git(r, "commit", "-qm", "base")
    return r


def test_ec0b71186_implicit_git_add_all_afvises_og_roerer_ikke_andens_fil(tmp_path):
    """Før fixet tog `commit_attributed` uden `files` en anden sessions ucommitterede
    MCP-filer med via implicit `git add -A`. Nu afvises kaldet, HEAD flytter sig
    ikke, og den fremmede fil forbliver urørt i arbejdstræet."""
    r = _init_committed_repo(tmp_path)
    head_before = _git(r, "rev-parse", "HEAD").stdout.strip()

    # Session A redigerer DEVLOG.md; Session B har ucommitterede MCP-ændringer.
    (r / "DEVLOG.md").write_text("session A update\n", encoding="utf-8")
    (r / "mcp_capabilities.py").write_text("session B unfinished\n", encoding="utf-8")

    # Uden `files` (tidligere `git add -A`) → skal afvises.
    res = _exec_commit_attributed({"message": "docs(DEVLOG): split", "repo": str(r)})
    assert res["status"] == "error", res
    assert _git(r, "rev-parse", "HEAD").stdout.strip() == head_before
    assert _git(r, "diff", "--cached", "--name-only").stdout.strip() == ""
    assert "mcp_capabilities.py" in res.get("dirty_files", [])

    # Forklædt `git add -A` via `.`, `*` eller `-A` → skal også afvises.
    for blanket in (["."], ["./"], ["*"], ["-A"], ["--all"]):
        bad = _exec_commit_attributed(
            {"message": "docs(DEVLOG): split", "files": blanket, "repo": str(r)}
        )
        assert bad["status"] == "error", f"{blanket!r} skulle afvises: {bad}"
        assert _git(r, "rev-parse", "HEAD").stdout.strip() == head_before


def test_andens_sessions_baade_unstaged_og_staged_fil_bliver_ikke_committet(tmp_path):
    """Selv når Session B allerede har STAGED sin fil i indekset og har en anden
    fil unstaged i arbejdstræet, må Session A's eksplicitte commit KUN tage
    Session A's egen fil — og skal advare om den fremmede staged fil."""
    r = _init_committed_repo(tmp_path)

    # Session B har én fil staged i indekset og én fil unstaged i working tree.
    (r / "mcp_server.py").write_text("session B staged\n", encoding="utf-8")
    _git(r, "add", "mcp_server.py")
    (r / "mcp_capabilities.py").write_text("session B unstaged\n", encoding="utf-8")

    # Session A ændrer kun DEVLOG.md og committer med eksplicit `files`.
    (r / "DEVLOG.md").write_text("session A update\n", encoding="utf-8")
    res = _exec_commit_attributed(
        {
            "message": "docs(DEVLOG): mandatgraensen splittet",
            "files": ["DEVLOG.md"],
            "repo": str(r),
        }
    )

    assert res["status"] == "ok", res
    committed = _git(r, "show", "--name-only", "--format=", "HEAD").stdout.split()
    assert committed == ["DEVLOG.md"], f"fremmed fil kom med i commit: {committed}"

    # Session B's filer er stadig i deres præcise tilstand (urørte).
    assert _git(r, "diff", "--cached", "--name-only").stdout.split() == ["mcp_server.py"]
    status_lines = _git(r, "status", "--short").stdout.splitlines()
    assert any("mcp_capabilities.py" in line for line in status_lines)
    # Advarsel skal være synlig i både struktureret resultat og tekst.
    assert "mcp_server.py" in res.get("foreign_staged", [])
    assert "ADVARSEL" in res.get("text", "")
    assert "mcp_server.py" in res.get("text", "")


def test_advarsel_naar_valgte_filer_ikke_matcher_sessionens_egne_aendringer(tmp_path, monkeypatch):
    """Hvis sessionen kun har redigeret DEVLOG.md men eksplicit forsøger at
    committe en anden sessions fil, skal commit-svaret advare tydeligt."""
    r = _init_committed_repo(tmp_path)
    (r / "DEVLOG.md").write_text("session A\n", encoding="utf-8")
    (r / "mcp_capabilities.py").write_text("session B\n", encoding="utf-8")

    monkeypatch.setattr(
        "core.tools.simple_tools_enforcement.get_session_touched_paths",
        lambda sid: ["DEVLOG.md"],
    )
    monkeypatch.setattr(
        "core.tools.simple_tools_enforcement.record_session_commit",
        lambda sid, paths=(): None,
    )

    res = _exec_commit_attributed(
        {
            "message": "docs(DEVLOG): uheldigt valg",
            "files": ["DEVLOG.md", "mcp_capabilities.py"],
            "repo": str(r),
            "_runtime_session_id": "sess-A",
        }
    )

    assert res["status"] == "ok", res
    assert res.get("unmatched_session_paths") == ["mcp_capabilities.py"]
    assert any("mcp_capabilities.py" in w for w in res.get("warnings", []))
    assert "ADVARSEL" in res.get("text", "")


def test_mappe_pathspec_og_git_magic_afvises_foer_git_add_saa_andens_fil_ikke_stages(tmp_path):
    """En mappesti som `sub` eller git pathspec-magic (`:(top)...`) må afvises
    FØR `git add`, ellers stager `git add -- sub` en anden sessions ucommitterede
    filer i mappen som sideeffekt i det delte indeks."""
    r = _init_committed_repo(tmp_path)
    sub = r / "sub"
    sub.mkdir()
    (sub / "mine.py").write_text("base\n", encoding="utf-8")
    (sub / "other_session.py").write_text("base\n", encoding="utf-8")
    _git(r, "add", "sub/mine.py", "sub/other_session.py")
    _git(r, "commit", "-qm", "add sub files")
    head_before = _git(r, "rev-parse", "HEAD").stdout.strip()

    # Session A redigerer sub/mine.py; Session B redigerer sub/other_session.py.
    (sub / "mine.py").write_text("session A\n", encoding="utf-8")
    (sub / "other_session.py").write_text("session B unfinished\n", encoding="utf-8")

    # Mappe-pathspec må afvises FØR staging — indekset skal forblive helt tomt.
    for bad_spec in (["sub"], ["sub/"], [":(top)sub/mine.py"]):
        res = _exec_commit_attributed(
            {"message": "fix: only mine", "files": bad_spec, "repo": str(r)}
        )
        assert res["status"] == "error", f"{bad_spec!r} skulle afvises: {res}"
        assert _git(r, "rev-parse", "HEAD").stdout.strip() == head_before
        assert _git(r, "diff", "--cached", "--name-only").stdout.strip() == "", (
            f"{bad_spec!r} forurenede indekset med staged filer!"
        )

