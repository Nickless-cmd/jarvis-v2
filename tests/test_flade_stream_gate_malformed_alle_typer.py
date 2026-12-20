"""Scenarie 20: ugyldig/malformed native blok viser aldrig rå JSON — for ALLE kendte typer.

Tidligere kun målt for tabel. Her køres serverens FladeReleaseGate over hver
type i flade_adoption._KENDTE_TYPER med tre malformed varianter (afkortet,
ugyldig JSON, forkert form) i fence- og bar-form. Hver variant skal være
fragmenteringsstabil (tegn-for-tegn == usplittet), må ikke lække en sentinel
eller rå JSON, og skal bevare omkringliggende prosa.
"""
from __future__ import annotations

import pytest

from core.services.flade_adoption import _KENDTE_TYPER
from core.services.flade_stream_gate import FladeReleaseGate

# `_uparsebar` er en intern markør, ikke en model-skrevet type.
TYPER = sorted(t for t in _KENDTE_TYPER if not t.startswith("_"))

VARIANTER = {
    "afkortet": lambda t: f'{{"type":"{t}","title":"T","private_sentinel":"HIDDEN","items":[{{"label":"a"',
    "ugyldig": lambda t: f'{{"type":"{t}", \'title\': \'T\', "private_sentinel":"HIDDEN",}}',
    "forkert-form": lambda t: (
        f'{{"type":"{t}","title":"T","private_sentinel":"HIDDEN","columns":5,'
        '"rows":"nej","items":{"a":1},"series":null,"fields":7}'),
}


def _render(parts: list[str]) -> str:
    g = FladeReleaseGate()
    return "".join(g.feed(p) for p in parts) + g.flush()


def _fence(blok: str) -> str:
    return "Før\n```jarvis-ui\n" + blok + "\n```\nEfter"


def _bare(blok: str) -> str:
    return "Før\njarvis-ui " + blok + "\nEfter"


@pytest.mark.parametrize("form", ["fence", "bare"])
@pytest.mark.parametrize("variant", list(VARIANTER))
@pytest.mark.parametrize("typ", TYPER)
def test_malformed_native_blok_lækker_ingen_raa_json(typ, variant, form):
    raw = VARIANTER[variant](typ)
    if typ == "emptystate" and variant == "forkert-form":
        # A nonempty title alone is valid for emptystate. Exercise an actual
        # malformed payload instead of misclassifying the valid title fixture.
        raw = '{"type":"emptystate","title":{},"body":[],"private_sentinel":"HIDDEN"}'
    indhold = (_fence if form == "fence" else _bare)(raw)
    ud = _render([indhold])
    if typ == "callout" and variant == "forkert-form":
        # Alle callout-felter er valgfrie og ukendte felter ignoreres: blokken ER
        # en gyldig callout, ikke malformed. Gaten må (og skal) slippe den igennem.
        assert '"type":"callout"' in ud
        assert _render(list(indhold)) == ud
        return
    assert "HIDDEN" not in ud and "private_sentinel" not in ud, ud
    assert f'"type":"{typ}"' not in ud and f'"type": "{typ}"' not in ud, ud
    assert ud.startswith("Før\n") and ud.endswith("Efter"), ud
    # Fragmenteringsstabilt: tegn-for-tegn og en 3-delt split giver samme output.
    assert _render(list(indhold)) == ud
    n = len(indhold)
    for a in range(1, n, 7):
        assert _render([indhold[:a], indhold[a:]]) == ud, a
