"""Followup-deltas skal gennem den SAMME flade-gate som first-pass (2/12-2026).

MÅLT: gaten oprettes ved visible_runs.py:1599, men blev kun brugt i
first-pass-vejen (feed 1784, flush 1827-1828). Followup-grenen sendte sine
deltaer direkte til SSE gennem ``StroemSkrubber`` alene, mens persistensen
normaliserede den samme tekst. To projektioner af samme svar kunne derfor vise
to forskellige ting indtil en genindlæsning — præcis den divergens gaten blev
bygget til at fjerne.

To ting værnes her:

1. FUNKTIONELT: den ægte brudte ``comparison``-fixture (``values``-arrayet
   mangler sin lukkende ``]``) må ikke slippe rå JSON ud gennem gatens vej.
2. STRUKTURELT: kaldet skal faktisk stå i followup-grenen. En grøn
   funktionstest af gaten alene kan ikke se om nogen kalder den — det er den
   fejlform der lod guarden være død kode (se test_visible_runs_flade_guard.py).
"""

from __future__ import annotations

import ast
import pathlib

from core.services.flade_stream_gate import _DEGRADERET, FladeReleaseGate

# Den ægte brudte blok fra besked 332067: `values` i rækken «Rollover» mangler
# sin lukkende `]` før `}`. Samme fixture som test_flade_stream_gate.py bruger.
BRUDT = (
    '```jarvis-ui\n{"type":"comparison","title":"Pro-kreditten",'
    '"columns":["A","B"],"rows":[{"label":"Rollover","values":["$100","—"}'
    "]}\n```"
)


# ── 1. Funktionelt: rå JSON slipper ikke ud gennem gatens vej ───────────────

def test_brudt_comparison_naar_ikke_frem_gennem_gaten():
    """Followup-vejen bruger denne gate; en brudt blok må degraderes, ikke rå ud."""
    gate = FladeReleaseGate(run_id="test-followup")
    ud = gate.feed(BRUDT)
    assert "values" not in ud, "rå JSON må ikke nå skærmen på followup-vejen"
    assert ud.strip() == _DEGRADERET
    assert gate.degraderet == 1


def test_prosa_i_followup_frigives_straks():
    """Gaten må kun holde fences — followup-prosa skal flyde uhindret."""
    gate = FladeReleaseGate(run_id="test-followup")
    assert gate.feed("Her er svaret. ") == "Her er svaret. "
    assert gate.feed("Og mere.") == "Og mere."
    assert gate.flush() == ""
    assert gate.degraderet == 0


# ── 2. Strukturelt: kaldet står i followup-grenen ──────────────────────────

def _generatoren() -> ast.AsyncFunctionDef:
    kilde = pathlib.Path("core/services/visible_runs.py").read_text()
    for n in ast.walk(ast.parse(kilde)):
        if isinstance(n, ast.AsyncFunctionDef) and n.name == "_stream_visible_run":
            return n
    raise AssertionError("_stream_visible_run findes ikke længere")


def _feed_kald_paa_flade_gate(node: ast.AST) -> list[ast.Call]:
    """Alle ``_flade_gate.feed(...)`` / ``.flush(...)``-kald under ``node``."""
    ud: list[ast.Call] = []
    for n in ast.walk(node):
        if not isinstance(n, ast.Call):
            continue
        f = n.func
        if (isinstance(f, ast.Attribute) and f.attr in ("feed", "flush")
                and isinstance(f.value, ast.Name) and f.value.id == "_flade_gate"):
            ud.append(n)
    return ud


def test_followup_grenen_kalder_gaten():
    """Kilden skal vise at followup-grenen bruger ``_flade_gate``.

    First-pass-kaldene ligger ved linje ~1784 og ~1827; followup-kaldene ved
    ~3420 og ~3499-3504. Vi kræver mindst to feed/flush-kald EFTER den første
    ``FollowupDelta``-reference, så en fjernelse af followup-koblingen gør
    testen rød uden at first-pass-kaldene kan dække over den.
    """
    gen = _generatoren()
    kald = _feed_kald_paa_flade_gate(gen)
    assert len(kald) >= 4, (
        f"kun {len(kald)} _flade_gate-kald i _stream_visible_run — "
        "followup-grenen er ikke koblet på"
    )
    # Followup-grenen ligger efter first-pass. Find dens omtrentlige position.
    # Item-typerne nås som ``_vf.FollowupDelta`` — et Attribute, ikke et Name.
    followup_linjer = [
        n.lineno for n in ast.walk(gen)
        if isinstance(n, ast.Attribute) and n.attr in ("FollowupDelta", "FollowupDone")
    ]
    assert followup_linjer, "followup-grenen blev ikke fundet i kilden"
    foerste_followup = min(followup_linjer)
    efter = [k for k in kald if k.lineno > foerste_followup]
    assert len(efter) >= 2, (
        f"kun {len(efter)} gate-kald efter followup-grenen starter "
        f"(linje {foerste_followup}) — followup-deltaer går uden om gaten"
    )
