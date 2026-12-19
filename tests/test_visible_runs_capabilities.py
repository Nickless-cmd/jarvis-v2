"""Det splittede capabilities-modul (udskilt fra visible_runs.py, a16d8e939).

Vagten: modulet skal kunne importeres selvstaendigt og eksponere den
offentlige API som visible_runs-facaden kalder — en importfejl efter
opdelingen skal fanges her, ikke i produktion.
"""
import ast
from pathlib import Path

import core.services.visible_runs_capabilities as m

_KILDE = Path(m.__file__)


def _top_level_navne():
    tree = ast.parse(_KILDE.read_text())
    return [n.name for n in tree.body
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
            and not n.name.startswith('_')]


def test_modulet_importerer_og_eksponerer_alle_top_level_navne():
    navne = _top_level_navne()
    assert navne, "modulet definerer ingen offentlige top-level-navne"
    mangler = [n for n in navne if not hasattr(m, n)]
    assert not mangler, f"top-level-navne findes ikke i det importerede modul: {mangler}"


def test_offentlige_funktioner_er_kaldbare():
    funktioner = [n for n in _top_level_navne()
                  if isinstance(getattr(m, n, None), type(lambda: None))]
    assert funktioner, "modulet eksponerer ingen offentlige funktioner"
    assert all(callable(getattr(m, n)) for n in funktioner)
