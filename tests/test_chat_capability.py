"""Chat Mode B+: kapabilitetssætningen AFledes af det faktiske Chat-katalog."""
from __future__ import annotations


def test_sentence_claims_no_shell_when_catalog_has_none(monkeypatch):
    from core.services.prompt_sections import chat_capability as cc

    monkeypatch.setattr(cc, "chat_catalog_names", lambda: frozenset({"read_file", "search"}))
    sentence = cc.chat_capability_sentence_da()
    assert "read-only" in sentence
    assert "shell" in sentence  # nævnt som fraværende


def test_sentence_reflects_shell_when_present(monkeypatch):
    """Modsiger kataloget: har det shell, må sætningen ikke påstå det modsatte."""
    from core.services.prompt_sections import chat_capability as cc

    monkeypatch.setattr(cc, "chat_catalog_names", lambda: frozenset({"read_file", "operator_bash"}))
    assert cc.chat_capability_facts()["shell"] is True
    assert "Ingen shell" not in cc.chat_capability_sentence_da()


def test_sentence_falls_back_when_catalog_unknown(monkeypatch):
    from core.services.prompt_sections import chat_capability as cc

    def _braek():
        raise RuntimeError("katalog utilgængeligt")

    monkeypatch.setattr(cc, "chat_catalog_names", _braek)
    assert cc.chat_capability_facts()["ok"] is False
    assert "antag ikke" in cc.chat_capability_sentence_da()


def test_lines_en_derived_from_catalog(monkeypatch):
    from core.services.prompt_sections import chat_capability as cc

    monkeypatch.setattr(cc, "chat_catalog_names", lambda: frozenset({"read_file", "web_search"}))
    lines = cc.chat_capability_lines_en()
    assert any("CHAT MODE tools" in line for line in lines)
