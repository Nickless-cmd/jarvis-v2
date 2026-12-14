"""Discovery must not advertise external-only pool operations to Jarvis."""
import pytest
from core.services import nexus_operations as ops, external_agent_pool as pool

CAPS = frozenset({'nexus.pool.read', 'nexus.pool.delegate'})


def test_internal_principal_does_not_count_or_discover_external_pool():
    assert ops.domains(CAPS, principal_id='jarvis')['domains'] == []
    assert ops.search('pool', CAPS, principal_id='jarvis')['results'] == []
    assert ops.catalogue(CAPS, principal_id='jarvis')['operations'] == []
    assert ops.describe('pool.capacity', CAPS, principal_id='jarvis')['code'] == 'UNKNOWN_OPERATION'
    view = ops.self_view({'principal_id': 'jarvis', 'capabilities': CAPS})
    assert view['operations_reachable'] == view['operations_implemented'] == 0
    assert view['domains'] == []
    with pytest.raises(pool.PoolError) as err:
        pool._principal({'principal_id': 'jarvis', 'capabilities': CAPS}, 'nexus.pool.read')
    assert err.value.code == 'NOT_EXTERNAL'


def test_external_discovery_keeps_pool_and_explains_boundary():
    view = ops.self_view({'principal_id': 'external:muse', 'capabilities': CAPS})
    assert view['operations_reachable'] == view['operations_implemented'] == 8
    contract = ops.describe('pool.capacity', CAPS, principal_id='external:muse')['operation']
    assert contract['principal_scope'] == 'external'
    assert len(ops.search('pool', CAPS, principal_id='external:muse')['results']) == 8
    assert len(ops.catalogue(CAPS)['operations']) == 8  # generic capability-only callers preserved


def test_principal_scope_never_substitutes_for_capability():
    assert ops.describe('pool.capacity', frozenset(), principal_id='external:muse')['code'] == 'UNKNOWN_OPERATION'


def test_real_mcp_discovery_passes_verified_internal_principal(monkeypatch):
    import json
    from apps.api.jarvis_api import nexus_surface
    from tests.test_nexus_surface import run, _session_step, _tool_text
    # Isolate the already separately tested JIT transport gate; exercise the
    # real MCP handlers with the middleware-provided internal identity.
    monkeypatch.setattr(nexus_surface.ExternalPrincipalOnly, '_is_internal_jit', staticmethod(lambda scope, uid: uid == 'jarvis'))
    (_init, domain, search, describe), = run([_session_step([
        ('tools/call', {'name': 'nexus_discover', 'arguments': {'domain': 'pool'}}),
        ('tools/call', {'name': 'nexus_discover', 'arguments': {'query': 'pool'}}),
        ('tools/call', {'name': 'nexus_discover', 'arguments': {'operation': 'pool.capacity'}}),
    ])], uid='jarvis', role='owner')
    assert json.loads(_tool_text(domain))['operations'] == []
    assert not any(row['id'].startswith('pool.') for row in json.loads(_tool_text(search))['results'])
    assert json.loads(_tool_text(describe))['code'] == 'UNKNOWN_OPERATION'
