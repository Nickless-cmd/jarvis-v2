"""The adapter extraction retains both public import paths."""
def test_codex_adapter_reexport():
    from core.services.visible_followup_adapters import CodexFollowupAdapter
    from core.services.visible_followup_codex import CodexFollowupAdapter as extracted
    from core.services.visible_followup import CodexFollowupAdapter as facade
    assert CodexFollowupAdapter is extracted is facade
