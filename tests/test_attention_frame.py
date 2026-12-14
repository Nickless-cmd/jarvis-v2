"""Attention-rammen: Chat B+-filteret er monteret på den fælles udgang."""
from __future__ import annotations


def test_cognitive_frame_delegates_to_filter(monkeypatch):
    """Rammen skal gå gennem filter_cognitive_frame — ellers er B+ ikke monteret."""
    from core.services.prompt_sections import attention_frame as af

    kaldt: list[str] = []

    def _filter(section):
        kaldt.append(section)
        return "FILTRERET"

    monkeypatch.setattr("core.services.chat_question_policy.filter_cognitive_frame", _filter)
    monkeypatch.setattr(af, "_cognitive_frame_section_cached", lambda: "ORIGINAL")

    assert af._cognitive_frame_section() == "FILTRERET"
    assert kaldt == ["ORIGINAL"]


def test_cached_builder_still_exists():
    """Den cachede bygning skal stadig findes — filteret er kun et lag ovenpå."""
    from core.services.prompt_sections import attention_frame as af

    assert callable(af._cognitive_frame_section_cached)
