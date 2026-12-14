"""Vagt: ingen efterladte mutationsmarkører i ``core/``.

Hvorfor tekstbaseret: målet ER en streng i kilden (``pass  # MUTATION A``
blev committet fra en mutationsprove, 4dc9e9ccc). Adfærd kan ikke måle den —
en bar ``pass`` ændrer intet — så en tekstscan er den rigtige mekanisme her.

Fanger: kommentarer ``# MUTATION <bogstav/tal>`` og ``# MUTANT`` i ``*.py``
under ``core/``.
Fanger IKKE: markører uden kommentarform, andre mapper (tests/, scripts/),
omdøbte markører ("# PROEVE A"), eller mutationsrester uden markørtekst.
Legitim kode som ``MUTATION_TOOLS`` matcher ikke (kræver ``#`` + ord-grænse).
Undtagelser gives eksplicit i ``KENDTE_LEGITIME`` som (relativ sti, linjetekst).
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MARKOER = re.compile(r"#\s*(MUTATION\s+[A-Z0-9]\b|MUTANT\b)", re.IGNORECASE)
# (relativ sti, præcis stripped linje) — tom: ingen kendte legitime forekomster.
KENDTE_LEGITIME: set[tuple[str, str]] = set()


def _fund(kilde_dir: Path) -> list[str]:
    fund = []
    for p in sorted(kilde_dir.rglob("*.py")):
        if "__pycache__" in p.parts:
            continue
        rel = p.relative_to(kilde_dir.parent).as_posix()
        for n, linje in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
            if MARKOER.search(linje) and (rel, linje.strip()) not in KENDTE_LEGITIME:
                fund.append(f"{rel}:{n}: {linje.strip()}")
    return fund


def test_ingen_mutationsmarkoerer_i_core():
    fund = _fund(ROOT / "core")
    assert not fund, "Efterladte mutationsmarkører:\n" + "\n".join(fund)


def test_vagten_fanger_en_markoer_og_ignorerer_legitim_kode(tmp_path):
    core = tmp_path / "core"
    core.mkdir()
    (core / "a.py").write_text("x = 1\npass  # MUTATION A\n")
    (core / "b.py").write_text("y = 2  # MUTANT\n")
    (core / "c.py").write_text("MUTATION_TOOLS = {'bash'}\n# mutation gaar under radaren\n")
    fund = _fund(core)
    assert len(fund) == 2
    assert any("a.py:2" in f for f in fund) and any("b.py:1" in f for f in fund)
