from types import SimpleNamespace


def test_session_route_order_and_late_bound_facade(monkeypatch):
    from apps.api.jarvis_api.routes import chat
    paths = [(route.path, tuple(sorted(route.methods or ()))) for route in chat.router.routes]
    search = paths.index(('/chat/sessions/search', ('GET',)))
    history = paths.index(('/chat/sessions/{session_id}', ('GET',)))
    stream = paths.index(('/chat/stream', ('POST',)))
    assert search < history < stream
    seen = []
    monkeypatch.setattr(chat, 'list_chat_sessions', lambda **kwargs: seen.append(kwargs) or ['fixture'])
    response = chat.chat_sessions(SimpleNamespace(headers={'x-jarvis-klient': 'desk'}))
    assert response == {'items': ['fixture']}
    assert seen and seen[0]['kun_delte'] is False


def test_provider_terminal_order_and_late_bound_facade(monkeypatch):
    import asyncio
    from apps.api.jarvis_api.routes import chat
    from core.identity import workspace_context

    paths = [(route.path, tuple(sorted(route.methods or ()))) for route in chat.router.routes]
    ollama = paths.index(('/chat/ollama-models', ('GET',)))
    terminal = paths.index(('/chat/terminal/run', ('POST',)))
    providers = paths.index(('/chat/visible-providers', ('GET',)))
    sessions = paths.index(('/chat/sessions', ('GET',)))
    assert ollama < terminal < providers < sessions
    monkeypatch.setattr(workspace_context, 'current_user_id', lambda: None)
    monkeypatch.setattr(chat, '_list_ollama_models_sync', lambda: ['fixture'])
    monkeypatch.setattr(chat, '_list_visible_providers_sync', lambda: [{'id': 'fixture'}])
    monkeypatch.setattr(chat, '_terminal_run_sync', lambda command, cwd: {'command': command, 'cwd': cwd})
    assert asyncio.run(chat.chat_ollama_models()) == {'models': ['fixture']}
    assert asyncio.run(chat.chat_visible_providers()) == {'providers': [{'id': 'fixture'}]}
    assert asyncio.run(chat.chat_terminal_run(chat._TerminalRunBody(command='fixture', cwd='core'))) == {
        'command': 'fixture', 'cwd': 'core'
    }
