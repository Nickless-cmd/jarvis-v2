from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from apps.api.jarvis_api.routes import account
from core.services import mcp_manager

@pytest.mark.parametrize('path,payload', [
    ('call', {'tool': 'mutate', 'arguments': {'private': 'synthetic-sentinel'}}),
    ('resource', {'uri': 'ui://synthetic-sentinel'}),
])
def test_bridge_http_closed_even_for_owner(monkeypatch, path, payload):
    monkeypatch.setattr(account, 'current_context_snapshot', lambda: {'user_id': 'owner'})
    monkeypatch.setattr(account, '_current_role', lambda _: 'owner')
    calls = []
    monkeypatch.setattr(mcp_manager, 'call_raw', lambda *args: calls.append(args))
    monkeypatch.setattr(mcp_manager, 'read_resource', lambda *args: calls.append(args))
    app = FastAPI()
    app.include_router(account.router)
    response = TestClient(app).post('/account/mcp/server/apps/' + path, json=payload)
    assert response.status_code == 503
    assert 'synthetic-sentinel' not in response.text
    assert not calls

@pytest.mark.parametrize('path', ['call', 'resource'])
def test_bridge_does_not_echo_malformed_body(monkeypatch, path):
    monkeypatch.setattr(account, 'current_context_snapshot', lambda: {'user_id': 'owner'})
    monkeypatch.setattr(account, '_current_role', lambda _: 'owner')
    app = FastAPI()
    app.include_router(account.router)
    response = TestClient(app).post('/account/mcp/server/apps/' + path, json='PRIVATE_SENTINEL')
    assert response.status_code == 503
    assert 'PRIVATE_SENTINEL' not in response.text
    malformed = TestClient(app).post('/account/mcp/server/apps/' + path, content='{PRIVATE_SENTINEL', headers={'content-type': 'application/json'})
    assert malformed.status_code == 503 and 'PRIVATE_SENTINEL' not in malformed.text
