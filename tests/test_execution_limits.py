"""execution_limits: the wording follows the executor's constant and never invents a number."""
from __future__ import annotations

from core.services import execution_limits as el
from core.services import visible_runs


def test_limit_is_read_from_the_executors_constant(monkeypatch):
    assert el.max_calls_per_round() == visible_runs._MAX_CAPABILITIES_PER_TURN
    monkeypatch.setattr(visible_runs, "_MAX_CAPABILITIES_PER_TURN", 8)
    assert el.max_calls_per_round() == 8
    assert "højst 8 kald" in el.round_limit_sentence() and "nr. 9" in el.round_limit_sentence()
    assert el.round_limit_short() == "Højst 8 kald pr. runde."


def test_a_non_positive_or_unreadable_limit_names_no_number(monkeypatch):
    monkeypatch.setattr(visible_runs, "_MAX_CAPABILITIES_PER_TURN", 0)
    assert el.max_calls_per_round() is None
    for text in (el.round_limit_sentence(), el.round_limit_short()):
        assert not any(ch.isdigit() for ch in text)
    monkeypatch.setattr(visible_runs, "_MAX_CAPABILITIES_PER_TURN", "not-a-number")
    assert el.max_calls_per_round() is None
