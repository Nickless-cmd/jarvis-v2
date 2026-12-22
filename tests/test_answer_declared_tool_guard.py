"""Vagt mod værktøjskald efter svarmarkøren (22/12-2026).

Selve opfølgnings-løkken er én lang generator der ikke kan instantieres i en
unit-test uden en hel model-lane (se tests/test_loop_stop_reasons.py). Denne
test læser kilden og hævder kontrakten: efter svargrænsen afvises
værktøjskald, og løkken afsluttes uden flere runder.
"""
from __future__ import annotations

import inspect

from core.services import visible_runs


def _source() -> str:
    return inspect.getsource(visible_runs)


def test_tool_calls_after_answer_declaration_are_refused():
    src = _source()
    marker = "_svar_erklæret and _a_tool_calls"
    assert marker in src, "svargrænse-vagten mangler i visible_runs"
    block = src[src.index(marker): src.index(marker) + 900]
    assert "_a_tool_calls = []" in block
    assert '_agentic_loop_exit_reason = "answer-declared-tool-call"' in block
    assert "break" in block


def test_the_guard_reads_the_declaration_before_tool_execution():
    src = _source()
    assert '_erklarer_svar("".join(_a_parts))' in src
    # Vagten skal ligge FØR værktøjsudførelsen, ellers er kaldet allerede
    # kørt når den fyrer.
    guard_at = src.index("_svar_erklæret and _a_tool_calls")
    exec_at = src.index("run_tool_batch(\n                        _a_tool_calls")
    assert guard_at < exec_at


def test_a_declared_answer_is_not_reopened_by_continuing_gates():
    src = _source()
    anker = "# Tvungen synthese-pause: tools var fjernet"
    tail = src[:src.index(anker)][-600:]
    assert "if _svar_erklæret:" in tail
    assert "break" in tail


def test_first_pass_text_counts_as_a_declaration():
    src = _source()
    assert "_erklarer_svar(_fp_text.text)" in src
