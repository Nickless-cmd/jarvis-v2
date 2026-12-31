"""Preserve the visible builder's full input even without the turn wrapper."""
import pytest

from core.services import affirmation_anchor, model_context
from core.services.prompt_sections.assembly_inputs import anchored_query, compact_model


@pytest.mark.parametrize("provider,model,window,compact", [
    ("ollama", "local", 8192, True),
    ("ollama", "local", 200_000, False),
    ("ollama", "remote:CLOUD", 8192, False),
    ("deepseek", "deepseek-flash", 8192, False),
    ("ollama", "unknown", 0, False),
])
def test_keep_cloud_and_large_context_models_complete(monkeypatch, provider, model, window, compact):
    monkeypatch.setattr(model_context, "model_context_window", lambda p, m: window)
    result, elapsed = compact_model(provider, model)
    assert result is compact and elapsed >= 0


def test_history_is_specific_to_this_session_and_fails_back_to_exact_reply(monkeypatch):
    def messages(sid, limit):
        if sid == "unavailable":
            raise OSError("history unavailable")
        return [dict(role="assistant", content="Tjek " + sid)]

    monkeypatch.setattr(affirmation_anchor, "recent_chat_session_messages", messages)
    assert "Tjek her" in anchored_query("Kør!", "her")[0]
    assert "Tjek der" in anchored_query("Kør!", "der")[0]
    assert anchored_query("Kør!", "unavailable")[0] == "Kør!"
    assert anchored_query("Kør!", None)[0] == "Kør!"
