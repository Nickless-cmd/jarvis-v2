"""Vagt om svargrænsen (22/12, omlagt 29/12-2026).

Adfærden i selve løkken dækkes i test_visible_delivery_runtime.py. Her
låses reglerne enkeltvis, plus den rækkefølge kilden skal have.
"""
from __future__ import annotations

import inspect

from core.services import visible_runs
from core.services.visible_answer_boundary import DeclaredAnswers, closes_the_turn, ends_on_promise

M = '[[jarvis:answer]]'
READ = {'id': '1', 'function': {'name': 'read_file', 'arguments': '{"path": "x"}'}}
OTHER = {'id': '2', 'function': {'name': 'read_file', 'arguments': '{"path":"y"}'}}
SUGGEST = {'id': '3', 'function': {'name': 'suggest_next_task', 'arguments': '{}'}}


def _source() -> str:
    return inspect.getsource(visible_runs)


def test_a_first_declaration_never_vetoes_a_call():
    assert not DeclaredAnswers().repeats(M + 'Svaret er tre.', [READ])
    assert not DeclaredAnswers(M + 'Svaret.', [READ]).repeats('Mere arbejde.', [OTHER])


def test_only_a_demonstrable_repetition_is_refused():
    seen = DeclaredAnswers(M + 'Svaret er tre.', [READ])
    assert seen.repeats(M + 'Svaret  er tre.', [OTHER])
    assert seen.repeats('Jeg ser igen.', [{**READ, 'id': 'ny'}])
    assert not seen.repeats('Jeg ser igen.', [{**READ, 'id': 'ny'}, OTHER])
    assert not DeclaredAnswers('Uden markør.', [READ]).repeats('Igen.', [READ])


def test_closing_calls_end_the_turn_only_after_a_real_answer():
    assert closes_the_turn(M + 'Svaret er tre.', [SUGGEST])
    assert not closes_the_turn(M + 'Svaret er tre.', [SUGGEST, READ])
    assert not closes_the_turn('Uden markør.', [SUGGEST])
    assert not closes_the_turn(M + 'Delvist. Nu henter jeg resten.', [SUGGEST])


def test_only_the_last_sentence_decides_whether_a_declared_text_is_open():
    assert ends_on_promise(M + 'Status er klar. Nu henter jeg resten.')
    assert not ends_on_promise(M + 'Lad mig se. Svaret er tre.')


def test_the_repetition_check_runs_before_tool_execution():
    src = _source()
    guard_at = src.index("_svar_huskede.repeats(")
    exec_at = src.index("run_tool_batch(\n                        _a_tool_calls")
    assert guard_at < exec_at
    assert "_a_tool_calls = []" in src[guard_at:guard_at + 900]


def test_a_declared_answer_is_not_reopened_unless_it_ends_on_a_promise():
    assert "if _svar_erklæret and not _svargraense.ends_on_promise(_runde_tekst):" in _source()


def test_first_pass_text_counts_as_a_declaration():
    assert "_erklarer_svar(_fp_text.text)" in _source()
