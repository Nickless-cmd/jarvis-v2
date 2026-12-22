"""Chat-ankeret skal bære de samme markør-klausuler som code-ankeret (22/12-2026).

Uden markør kender runtimen først svarets begyndelse ved `done` (TERMINAL_FALLBACK), og hovedet folder sent.
"""
from __future__ import annotations

import pytest

from core.services import prompt_mode_layout
from core.services.code_answer_boundary import ANSWER_MARKER

KLAUSULER = (
    "exactly once per turn",
    "gets no marker",
    "Do not postpone the marker",
    "IRREVOCABLE",
)


@pytest.fixture(autouse=True)
def _v2(monkeypatch):
    monkeypatch.setattr(prompt_mode_layout, "mode_layout_v2_enabled", lambda: True)


def test_chat_ankeret_bærer_markøren_og_alle_klausuler():
    anker = prompt_mode_layout.recency_anchor(scope="chat")
    assert anker is not None
    assert ANSWER_MARKER in anker
    for klausul in KLAUSULER:
        assert klausul in anker, klausul


def test_code_ankeret_er_uændret_og_bærer_samme_klausuler():
    anker = prompt_mode_layout.recency_anchor(scope="code")
    assert anker is not None
    assert "IRREVOCABLE" in anker and "exactly once per turn" in anker


def test_ankeret_er_tomt_når_layout_v2_er_slukket(monkeypatch):
    monkeypatch.setattr(prompt_mode_layout, "mode_layout_v2_enabled", lambda: False)
    assert prompt_mode_layout.recency_anchor(scope="chat") is None
