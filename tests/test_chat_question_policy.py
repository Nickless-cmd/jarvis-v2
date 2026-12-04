"""Chat Mode B+: ét spørgeregelsæt, og «Question gate»-rammen fjernet i Chat."""
from __future__ import annotations

from core.tools import tool_scoping as ts

_GATE_PREFIX = "Cognitive frame [clarify]: Question gate or approval gate is active"


def test_policy_has_single_question_rule():
    from core.services.chat_question_policy import CHAT_QUESTION_POLICY

    assert "Højst ét spørgsmål" in CHAT_QUESTION_POLICY
    assert "Besvar klare ønsker direkte" in CHAT_QUESTION_POLICY


def test_frame_unchanged_outside_chat():
    from core.services.chat_question_policy import filter_cognitive_frame

    section = _GATE_PREFIX + "\nresterende linje"
    with ts.tool_scope("code"):
        assert filter_cognitive_frame(section) == section


def test_frame_stripped_in_chat_without_approval(monkeypatch):
    from core.services import chat_question_policy as qp

    monkeypatch.setattr(qp, "approval_waiting", lambda: False)
    section = _GATE_PREFIX + "\nresterende linje"
    with ts.tool_scope("chat"):
        assert qp.filter_cognitive_frame(section) == "resterende linje"


def test_frame_kept_in_chat_when_approval_waits(monkeypatch):
    from core.services import chat_question_policy as qp

    monkeypatch.setattr(qp, "approval_waiting", lambda: True)
    section = _GATE_PREFIX + "\nresterende linje"
    with ts.tool_scope("chat"):
        assert qp.filter_cognitive_frame(section) == section


def test_frame_without_prefix_is_untouched_in_chat(monkeypatch):
    from core.services import chat_question_policy as qp

    monkeypatch.setattr(qp, "approval_waiting", lambda: False)
    section = "Cognitive frame: tidshorisont\nkontinuitet"
    with ts.tool_scope("chat"):
        assert qp.filter_cognitive_frame(section) == section
