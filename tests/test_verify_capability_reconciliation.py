"""Tester vagten verify_capability_reconciliation mod et midlertidigt git-repo."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "verify_capability_reconciliation.py"


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)


def _repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    (repo / "core/tools").mkdir(parents=True)
    (repo / "core/services/prompt_sections").mkdir(parents=True)
    _git(repo, "init", "-q")
    (repo / "core/services/prompt_sections/rules.py").write_text(
        'RULE = "brug frobnicate_widget før svar"\n')
    (repo / "README.md").write_text("x\n")
    _git(repo, "add", ".")
    _git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")
    return repo


def _kør(repo: Path, besked: str | None):
    args = [sys.executable, str(SCRIPT)]
    if besked is not None:
        msg = repo.parent / "MSG"
        msg.write_text(besked, encoding="utf-8")
        args.append(str(msg))
    return subprocess.run(args, cwd=repo, capture_output=True, text=True)


def _stage_tool(repo: Path, navn: str) -> None:
    (repo / "core/tools/x.py").write_text(f'TOOL = {{"name": "{navn}"}}\n')
    _git(repo, "add", "core/tools/x.py")


def test_ingen_kontrakt_ændret_giver_0(tmp_path):
    repo = _repo(tmp_path)
    (repo / "README.md").write_text("y\n")
    _git(repo, "add", "README.md")
    res = _kør(repo, "docs\n")
    assert res.returncode == 0, res.stdout + res.stderr


def test_kontrakt_ændret_med_capability_linje_giver_0(tmp_path):
    repo = _repo(tmp_path)
    _stage_tool(repo, "frobnicate_widget")
    res = _kør(repo, "feat\n\nCapability: ingen promptpåvirkning\n")
    assert res.returncode == 0, res.stdout + res.stderr


def test_kontrakt_ændret_uden_capability_linje_afvises(tmp_path):
    repo = _repo(tmp_path)
    _stage_tool(repo, "frobnicate_widget")
    res = _kør(repo, "feat\n")
    assert res.returncode == 1, res.stdout + res.stderr
    assert "frobnicate_widget" in res.stdout
    assert "rules.py" in res.stdout


def test_værktøj_ikke_i_prompt_er_ikke_en_fejl(tmp_path):
    repo = _repo(tmp_path)
    _stage_tool(repo, "helt_ukendt_vaerktoej")
    assert _kør(repo, "feat\n").returncode == 0


def test_manglende_argv_og_ikke_git_crasher_ikke(tmp_path):
    res = subprocess.run([sys.executable, str(SCRIPT)], cwd=tmp_path,
                         capture_output=True, text=True)
    assert res.returncode == 0 and "Traceback" not in res.stderr
    msg = tmp_path / "M"
    msg.write_text("x")
    res = subprocess.run([sys.executable, str(SCRIPT), str(msg)], cwd=tmp_path,
                         capture_output=True, text=True,
                         env={"PATH": "/usr/bin:/bin", "GIT_CEILING_DIRECTORIES": str(tmp_path.parent)})
    assert res.returncode == 0 and "Traceback" not in res.stderr
