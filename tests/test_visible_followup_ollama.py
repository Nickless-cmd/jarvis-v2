"""The native adapter retains both public import paths."""
def test_ollama_adapter_reexport():
    from core.services.visible_followup_adapters import OllamaFollowupAdapter
    from core.services.visible_followup_ollama import OllamaFollowupAdapter as extracted
    from core.services.visible_followup import OllamaFollowupAdapter as facade
    assert OllamaFollowupAdapter is extracted is facade
