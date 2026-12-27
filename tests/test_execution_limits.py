"""Native wave sizes come from the execution budget, not the legacy Ollama slice."""
from types import SimpleNamespace

import pytest

from core.services import execution_budget as budget, execution_limits as el


@pytest.mark.parametrize("configured", [0, 8])
def test_wave_size_follows_the_executor(monkeypatch, configured):
    monkeypatch.setattr(budget, "haarde_graenser", lambda: budget.Graenser(max_concurrent=configured))
    n = configured or budget.DEFAULT_MAX_CONCURRENT
    assert el.max_calls_per_wave() == n
    assert f"{n} native calls per wave" in el.round_limit_sentence()
    assert f"{n} kald pr. bølge" in el.round_limit_short()


@pytest.mark.parametrize("size, unavailable", [(1, True), (-1, False), ("invalid", False)])
def test_unreadable_budget_never_invents_a_number(monkeypatch, size, unavailable):
    monkeypatch.setattr(budget, "haarde_graenser",
                        lambda: SimpleNamespace(utilgaengelig=unavailable, max_concurrent=size))
    assert el.max_calls_per_wave() is None
    for text in (el.round_limit_sentence(), el.round_limit_short()):
        assert not any(ch.isdigit() for ch in text)
