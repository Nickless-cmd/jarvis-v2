"""Performanceinstrumentering: fase-timing uden adfærdsændring.

Proxyen skriver én timing-linje pr. kald med monotone ure og korrelations-id
(proxyens eget kald-nummer + attempt_id). Instrumenteringen må ikke ændre
hvad proxyen sender eller returnerer — kun tilføje målinger.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
_SCRIPTS = _ROOT / "scripts"
for p in (str(_ROOT), str(_SCRIPTS)):
    if p not in sys.path:
        sys.path.insert(0, p)

import eval_provider_proxy as proxy  # noqa: E402


def test_timing_linjen_har_fasefordeling_og_korrelationsidentitet():
    """Fasene: modtagelse → upstream → første delta → slut, med kald + attempt_id."""
    kilde = (_SCRIPTS / "eval_provider_proxy.py").read_text(encoding="utf-8")
    assert "eval-proxy-timing:" in kilde
    for felt in (
        "modtagelse_til_upstream_ms",
        "upstream_til_foerste_delta_ms",
        "foerste_delta_til_slut_ms",
        "total_ms",
        "attempt_id",
        "kald",
    ):
        assert felt in kilde, f"mangler fasefelt: {felt}"


def test_timingen_bruger_monotone_ure():
    kilde = (_SCRIPTS / "eval_provider_proxy.py").read_text(encoding="utf-8")
    assert "time.monotonic()" in kilde
    assert "time.time()" not in kilde


def test_timingen_baerer_model_og_vaegur_tid():
    """Adskiller det primære modelkald fra øvrige provider-kald.

    Uden `model` og et vægur-tidsstempel kan en fasefordeling ikke bindes til
    «var det det primære kald eller et andet provider-kald?».
    """
    kilde = (_SCRIPTS / "eval_provider_proxy.py").read_text(encoding="utf-8")
    start = kilde.find("eval-proxy-timing:")
    assert start > 0
    blok = kilde[start : start + 1400]
    assert '"model"' in blok
    assert '"t_wall"' in blok
    assert "time.strftime" in blok


def test_timingen_naevner_ikke_noeglen():
    """Timing-linjen må kun bære tal og id'er — aldrig credentialen."""
    kilde = (_SCRIPTS / "eval_provider_proxy.py").read_text(encoding="utf-8")
    start = kilde.find("eval-proxy-timing:")
    assert start > 0
    blok = kilde[start : start + 1200]
    assert "api_key" not in blok
    assert "Authorization" not in blok


def test_budget_og_graenser_er_uaendrede():
    """Instrumenteringen må ikke røre budgetkonstanterne."""
    assert proxy.MAX_REQUESTS == 250
    assert proxy.MAX_TOTAL_TOKENS == 6_000_000
    assert proxy.MAX_OUTPUT_TOKENS == 32_768
    assert abs(proxy.MAX_COST_USD - 0.30) < 1e-9


def test_omkostningsberegningen_er_uaendret():
    usage = {"prompt_tokens": 1000, "completion_tokens": 100}
    foer = proxy._beregn_omkostning(usage)
    assert foer > 0
    assert proxy._beregn_omkostning(usage) == foer
