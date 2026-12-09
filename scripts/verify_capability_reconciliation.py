#!/usr/bin/env python
"""commit-msg-vagt: en ændret tool-kontrakt skal vurderes mod promptlaget.

Fejlformen: værktøjer blev nævnt i prompten uden at være i værktøjssættet,
fordi ingen vurderede prompt/guidelines da kontrakten ændrede sig.

Deterministisk: ingen modelkald, intet netværk, ingen registry. Kører i
`commit-msg`-stage med commit-beskedens filsti som argv[1]. Teknisk svigt
(manglende argv, ikke-git, git mangler) blokerer ALDRIG: én linje, exit 0.
"""
from __future__ import annotations

import fnmatch
import re
import subprocess
import sys
from pathlib import Path

#: Stier der tæller som tool-kontrakt (fnmatch: `*` krydser `/`, så
#: `core/tools/*.py` dækker også undermapper).
KONTRAKT_MOENSTRE = (
    "core/tools/*.py",
    "core/tools/**/*.py",
    "core/services/tool_*.py",
    "state/tool_tags.pinned.json",
)
PROMPT_GLOBS = ("core/services/prompt_sections/*.py",)
PROMPT_FILER = ("core/services/prompt_contract.py",)
_NAVN_MOENSTRE = (
    re.compile(r'"name"\s*:\s*"([a-z0-9_]+)"'),
    re.compile(r'name\s*=\s*"([a-z0-9_]+)"'),
)
_CAPABILITY = re.compile(r"^Capability:", re.MULTILINE)


class GitUtilgaengelig(Exception):
    """git kunne ikke køre her (ikke et repo, eller git mangler)."""


def _git(*args: str) -> str:
    try:
        res = subprocess.run(["git", *args], capture_output=True, text=True,
                             timeout=30, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise GitUtilgaengelig(str(exc)) from exc
    if res.returncode != 0:
        raise GitUtilgaengelig(res.stderr.strip() or f"git {args[0]} fejlede")
    return res.stdout


def er_kontrakt(sti: str) -> bool:
    return any(fnmatch.fnmatch(sti, m) for m in KONTRAKT_MOENSTRE)


def navne_fra_diff(diff: str) -> list[str]:
    """Værktøjsnavne på tilføjede/fjernede linjer, dedupliceret, stabil orden."""
    set_: dict[str, None] = {}
    for linje in diff.splitlines():
        if linje[:1] not in "+-" or linje.startswith(("+++", "---")):
            continue
        for moenster in _NAVN_MOENSTRE:
            for navn in moenster.findall(linje[1:]):
                set_[navn] = None
    return list(set_)


def prompt_filer(rod: Path) -> list[Path]:
    ud: list[Path] = []
    for g in PROMPT_GLOBS:
        ud.extend(sorted(rod.glob(g)))
    ud.extend(rod / f for f in PROMPT_FILER if (rod / f).is_file())
    return ud


def rammer(navne: list[str], rod: Path) -> dict[str, list[str]]:
    """navn -> prompt-filer der nævner det som helt ord."""
    indhold: dict[str, str] = {}
    for p in prompt_filer(rod):
        try:
            indhold[p.relative_to(rod).as_posix()] = p.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            print(f"capability-reconciliation: kan ikke læse {p}: {exc}")
    ramt: dict[str, list[str]] = {}
    for navn in navne:
        rx = re.compile(rf"(?<![a-z0-9_]){re.escape(navn)}(?![a-z0-9_])")
        filer = [f for f, tekst in indhold.items() if rx.search(tekst)]
        if filer:
            ramt[navn] = filer
    return ramt


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print("capability-reconciliation: ingen commit-besked-sti givet — springer over")
        return 0
    try:
        rod = Path(_git("rev-parse", "--show-toplevel").strip())
        staged = [s for s in _git("diff", "--cached", "--name-only").splitlines() if s]
        kontrakt = [s for s in staged if er_kontrakt(s)]
        if not kontrakt:
            print("capability-reconciliation: ingen tool-kontrakt ændret")
            return 0
        diff = _git("diff", "--cached", "-U0", "--", *kontrakt)
    except GitUtilgaengelig as exc:
        print(f"capability-reconciliation: git utilgængelig ({exc}) — springer over")
        return 0
    navne = navne_fra_diff(diff)
    ramt = rammer(navne, rod)
    if not ramt:
        print(f"capability-reconciliation: {len(navne)} værktøj(er) ændret, "
              "ingen nævnt i promptlaget")
        return 0
    try:
        besked = Path(argv[1]).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        print(f"capability-reconciliation: kan ikke læse commit-besked ({exc}) — springer over")
        return 0
    if _CAPABILITY.search(besked):
        print("capability-reconciliation: Capability:-linje fundet")
        return 0
    print("capability-reconciliation: tool-kontrakt ændret og nævnt i promptlaget, "
          "men commit-beskeden mangler en `Capability:`-linje.")
    for navn, filer in ramt.items():
        print(f"  - {navn}: {', '.join(filer)}")
    print("Tilføj fx en linje i beskeden:")
    print("  Capability: ingen promptpåvirkning — værktøjet er ikke nævnt i en aktiv regel")
    print("  eller: Capability: opdateret output_discipline.py")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
