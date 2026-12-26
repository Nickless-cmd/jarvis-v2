"""Fase-timingen skal emitteres EFTER hale-sektionerne.

Målt i Smoke6: `prompt-assembly-timing`-linjen printes før hale-sektionerne
bygges (contextual_resolution_* og time_pin måles efter), så de faser kunne
aldrig fremgå af den — derfor manglede de i Smoke6-loggen.

Tail-linjen emitteres efter halen, bærer sessionen som korrelations-id, og
de tre oprindeligt identificerede kandidatfunktioner måles nu i samme ordbog.
"""
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
SRC = _ROOT / "core" / "services" / "prompt_contract.py"


def test_tail_timing_emitteres_efter_halen_og_baerer_de_tre_faser():
    kilde = SRC.read_text(encoding="utf-8")
    i_print = kilde.index("prompt-assembly-timing-tail")
    i_cr = kilde.index('_phase_timings["contextual_resolution_chat"]')
    i_tp = kilde.index('_phase_timings["time_pin"]')
    assert i_cr < i_print, "tail-linjen skal ligge EFTER hale-sektionerne maales"
    assert i_tp < i_print
    for fase in ("maybe_anchor_short_reply", "model_context_window",
                 "ensure_default_workspace"):
        assert f'_phase_timings["{fase}"]' in kilde, f"mangler fase: {fase}"
    assert "session=" in kilde[i_print : i_print + 400]
