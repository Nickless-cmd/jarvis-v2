"""The native adapter retains both public import paths."""
def test_ollama_adapter_reexport():
    from core.services.visible_followup_adapters import OllamaFollowupAdapter
    from core.services.visible_followup_ollama import OllamaFollowupAdapter as extracted
    from core.services.visible_followup import OllamaFollowupAdapter as facade
    assert OllamaFollowupAdapter is extracted is facade


def test_optional_diagnostic_failure_does_not_mask_provider_rejection(monkeypatch):
    import io
    from urllib.error import HTTPError
    from core.services import visible_followup_ollama as adapter
    from core.services.visible_followup_events import FollowupFailed

    monkeypatch.setattr('core.runtime.provider_router.load_provider_router_registry', lambda: {})
    monkeypatch.setattr('core.runtime.provider_router._provider_base_url', lambda **kw: 'http://test.invalid')
    monkeypatch.setattr('core.services.ollama_model_names.resolve_model_name', lambda model: model)
    def reject(*args, **kwargs):
        raise HTTPError('http://test.invalid/api/chat', 400, 'Bad request', {},
                        io.BytesIO(b"Value looks like object, but can't find closing brace"))
    def broken_observer():
        raise RuntimeError('optional observation unavailable')
    monkeypatch.setattr(adapter.urllib_request, 'urlopen', reject)
    monkeypatch.setattr('core.services.central_core.central', broken_observer)
    events = list(adapter.OllamaFollowupAdapter().stream_followup(
        model='visible-model', base_messages=[], exchanges=[]))
    assert len(events) == 1 and isinstance(events[0], FollowupFailed)
    assert events[0].http_status == 400
    assert 'looks like object' in events[0].error
