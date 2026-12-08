"""Registry and raw MCP Events share one authenticated subscription lifecycle."""
from core.services import nexus_operations as ops, nexus_ops_events as facade
from core.services.nexus_events import callback_guard, rpc, subscriptions
from tests.nexus_events_support import isolated_state, mandate, params, Receiver, INTERNAL


def test_registry_subscription_refresh_and_rpc_unsubscribe_share_store(monkeypatch, isolated_state):
    receiver = Receiver()
    monkeypatch.setattr(callback_guard, 'post_pinned', receiver)
    m = mandate()
    created = ops.act(m, 'external_peer', m['principal_id'], 'events.subscribe', params())
    sid = created['result']['id']
    assert subscriptions._load()[sid]['principal_id'] == m['principal_id']
    assert len(receiver.calls) == 1 and receiver.calls[0]['verified']
    refreshed = facade._subscribe(m, params())
    assert refreshed['id'] == sid and len(subscriptions._load()) == 1
    assert len(receiver.calls) == 1
    rpc.handle('events/unsubscribe', params(), m)
    assert sid not in subscriptions._load()


def test_unsubscribe_cannot_remove_another_principals_subscription(monkeypatch, isolated_state):
    monkeypatch.setattr(callback_guard, 'post_pinned', Receiver())
    sid = facade._subscribe(mandate(), params())['id']
    facade._unsubscribe(mandate('external:claude'), params())
    assert sid in subscriptions._load()


def test_callback_private_network_guard_is_preserved(monkeypatch, isolated_state):
    def forbidden(*args):
        raise AssertionError('private callback must never be contacted')
    monkeypatch.setattr(callback_guard, 'post_pinned', forbidden)
    real = callback_guard.validate_callback
    monkeypatch.setattr(callback_guard, 'validate_callback', lambda url: real(url, resolver=INTERNAL))
    result = facade._subscribe(mandate(), params())
    assert result['status'] == 'error'
    assert result['rpc_error']['code'] == subscriptions.CALLBACK_ENDPOINT_ERROR
    assert subscriptions._load() == {}


def test_missing_capability_and_internal_principals_are_refused(isolated_state):
    m = mandate()
    denied = facade._list({**m, 'capabilities': []}, {})
    assert denied['status'] == 'error'
    assert facade._list({'principal_id': 'jarvis', 'capabilities': ['events.subscribe']}, {})['code'] == 'NOT_EXTERNAL'
    assert ops.read(m, 'external_peer', m['principal_id'], 'events.subscribe', params())['status'] == 'error'
    assert ops.describe('events.subscribe', frozenset(m['capabilities']), principal_id='jarvis')['code'] == 'UNKNOWN_OPERATION'
    listed = ops.read(m, 'external_peer', m['principal_id'], 'events.list', {})
    assert listed['result']['events']
