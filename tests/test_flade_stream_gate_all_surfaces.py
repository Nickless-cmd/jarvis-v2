"""Scenarie 19: native fladeblokke (table/stats/control/form) delt vilkårligt over SSE-deltaer.

For hver flade: ALLE to-delte split-punkter, ALLE tre-delte split-punkter,
tegn-for-tegn-strøm og 100 tilfældige fragmenteringer skal give output identisk
med den usplittede strøm. Gyldige blokke må ikke gå tabt; brudte må ikke
slippe rå JSON ud.
"""
from __future__ import annotations

import json
import random

import pytest

from core.services.flade_stream_gate import _DEGRADERET, FladeReleaseGate

_BLOKKE = {
    "table": {"type": "table", "title": "Tal", "columns": ["a", "b"], "rows": [["1", "2"], ["3", "æøå"]]},
    "stats": {"type": "stats", "items": [{"label": "Tal", "value": "42"}]},
    "control": {"type": "control", "title": "Niveau",
                "fields": [{"kind": "slider", "bind": "n", "label": "Niveau", "min": 0, "max": 10}]},
    "form": {"type": "form", "title": "Valg", "fields": [
        {"kind": "select", "bind": "s", "label": "Vælg", "options": ["x", "y"]},
        {"kind": "toggle", "bind": "t", "label": "Til"}]},
}


def _fence(d: dict) -> str:
    return "Før\n```jarvis-ui\n" + json.dumps(d, ensure_ascii=False, separators=(",", ":")) + "\n```\nEfter"


def _bare(d: dict) -> str:
    return "Før\njarvis-ui " + json.dumps(d, ensure_ascii=False, separators=(",", ":")) + "\nEfter"


def _broken(d: dict) -> str:
    # Ægte brudt blok: afsluttende `}` mangler før fencen lukkes; sentinel må ikke lække.
    raa = json.dumps(d, ensure_ascii=False, separators=(",", ":"))
    return "Før\n```jarvis-ui\n" + raa[:-1] + ',"private_sentinel":"HIDDEN"\n```\nEfter'


def _render(parts: list[str]) -> str:
    g = FladeReleaseGate()
    return "".join(g.feed(p) for p in parts) + g.flush()


CASES = [(f"{navn}-{form}", fn(d)) for navn, d in _BLOKKE.items()
         for form, fn in (("fence", _fence), ("bare", _bare), ("broken", _broken))]


@pytest.mark.parametrize("content", [c for _, c in CASES], ids=[i for i, _ in CASES])
def test_alle_split_punkter_er_identiske_med_usplittet(content):
    forventet = _render([content])
    n = len(content)
    for b in range(n + 1):
        assert _render([content[:b], content[b:]]) == forventet, ("to-delt", b)
    for a in range(1, n):
        for b in range(a, n + 1):
            assert _render([content[:a], content[a:b], content[b:]]) == forventet, ("tre-delt", a, b)
    assert _render(list(content)) == forventet, "tegn-for-tegn"
    rng = random.Random(1912)
    for _ in range(100):
        grænser = sorted(rng.sample(range(1, n), rng.randint(1, min(30, n - 1))))
        idx = [0, *grænser, n]
        assert _render([content[x:y] for x, y in zip(idx, idx[1:])]) == forventet


@pytest.mark.parametrize("navn", list(_BLOKKE))
def test_gyldig_flade_bevares_og_brudt_lækker_ikke(navn):
    gyldig = _render(list(_fence(_BLOKKE[navn])))
    assert "```jarvis-ui" in gyldig and f'"type":"{navn}"' in gyldig and _DEGRADERET not in gyldig
    assert gyldig.startswith("Før\n") and gyldig.endswith("Efter")
    brudt = _render(list(_broken(_BLOKKE[navn])))
    assert "HIDDEN" not in brudt and "private_sentinel" not in brudt
    assert _DEGRADERET in brudt and brudt.startswith("Før\n") and brudt.endswith("Efter")
