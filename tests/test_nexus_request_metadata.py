"""Credential lifetime is not inferred from mandate lifetime or raw headers."""
from types import SimpleNamespace
import pytest
from apps.api.jarvis_api.nexus_request_metadata import verified_token_metadata, current_token_metadata


def test_projection_has_only_non_secret_verified_metadata():
    data = verified_token_metadata({'sub': 'external:muse', 'exp': 2000, 'iat': 1000, 'jti': 'private-id', 'unrelated': 'private-data'})
    assert data == {'status': 'verified', 'principal': 'external:muse', 'kind': 'jwt', 'expires_at': '1970-01-01T00:33:20+00:00', 'issued_at': '1970-01-01T00:16:40+00:00'}
    assert verified_token_metadata({'sub': 'jarvis', 'nexus_jit': True})['kind'] == 'jit'


@pytest.mark.parametrize('exp', [None, True, '2000', float('nan'), float('inf')])
def test_unknown_expiry_is_not_fabricated(exp):
    assert verified_token_metadata({'sub': 'external:muse', 'exp': exp})['expires_at'] is None


@pytest.mark.parametrize('principal', ['external:claude', '', 'external:muse'])
def test_request_metadata_is_bound_to_matching_principal(monkeypatch, principal):
    state = SimpleNamespace(jarvis_user_id='external:muse', jarvis_token_metadata=verified_token_metadata({'sub': 'external:muse', 'exp': 2000}))
    monkeypatch.setattr('fastmcp.server.dependencies.get_http_request', lambda: SimpleNamespace(state=state))
    data = current_token_metadata(principal)
    assert data['status'] == ('verified' if principal == 'external:muse' else 'unknown')
    assert 'principal' not in data


def test_missing_verified_metadata_does_not_read_headers(monkeypatch):
    monkeypatch.setattr('fastmcp.server.dependencies.get_http_request', lambda: SimpleNamespace(state=SimpleNamespace(jarvis_user_id='external:muse'), headers={'authorization': 'unverified'}))
    assert current_token_metadata('external:muse') == {'status': 'unknown'}


@pytest.mark.asyncio
async def test_auth_middleware_carries_verified_lifetime_to_request(monkeypatch):
    from unittest.mock import Mock
    from apps.api.jarvis_api.middleware import jarvisx_user_routing as routing
    from core.runtime import jarvisx_auth
    from core.identity import users
    monkeypatch.setattr(jarvisx_auth, 'verify_token', lambda token: {'sub': 'member-1', 'role': 'partner', 'iat': 1000, 'exp': 2000})
    monkeypatch.setattr(users, 'find_user_by_discord_id', lambda uid: SimpleNamespace(discord_id=uid, workspace='michelle', name='Michelle', role='partner'))
    request = Mock()
    request.method = 'POST'
    request.url = Mock(path='/chat/stream')
    request.headers = {'authorization': 'Bearer test-credential'}
    request.client = Mock(host='8.8.8.8')
    request.state = SimpleNamespace()
    async def next_handler(req):
        monkeypatch.setattr('fastmcp.server.dependencies.get_http_request', lambda: req)
        assert current_token_metadata('member-1')['expires_at'] == '1970-01-01T00:33:20+00:00'
        assert current_token_metadata('external:muse') == {'status': 'unknown'}
        return Mock(status_code=200)
    assert (await routing.jarvisx_user_routing_middleware(request, next_handler)).status_code == 200
