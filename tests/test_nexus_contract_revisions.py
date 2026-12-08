"""Revision comparisons distinguish authority changes from registry changes."""
from dataclasses import replace
from core.services import nexus_operations as ops
from core.services.nexus_contract_revisions import contract_revisions


def test_order_and_non_authority_fields_do_not_change_revision():
    mandate = {'principal_id': 'external:muse', 'capabilities': ['b', 'a'], 'allowed_recipients': ['jarvis', 'external:claude']}
    first = contract_revisions(mandate, ops.OPERATIONS)
    reordered = {**mandate, 'capabilities': frozenset(['a', 'b']), 'allowed_recipients': ['external:claude', 'jarvis'], 'display_name': 'New label', 'token': 'not-part-of-fingerprint'}
    assert contract_revisions(reordered, dict(reversed(list(ops.OPERATIONS.items())))) == first


def test_authority_and_registry_change_on_separate_axes():
    mandate = {'principal_id': 'external:muse', 'capabilities': ['nexus.self']}
    before = contract_revisions(mandate, ops.OPERATIONS)
    after = contract_revisions({**mandate, 'capabilities': ['nexus.self', 'nexus.peer.read']}, ops.OPERATIONS)
    assert before['mandate_revision'] != after['mandate_revision']
    assert before['registry_revision'] == after['registry_revision']
    registry = dict(ops.OPERATIONS)
    registry['room.read'] = replace(registry['room.read'], version='future')
    updated = contract_revisions(mandate, registry)
    assert updated['registry_revision'] != before['registry_revision']
    assert updated['mandate_revision'] == before['mandate_revision']


def test_self_reports_revisions_only_for_active_mandate():
    assert 'registry_revision' not in ops.self_view(None)
    one = ops.self_view({'principal_id': 'external:muse', 'capabilities': ['nexus.self']})
    two = ops.self_view({'principal_id': 'jarvis', 'capabilities': ['nexus.self', 'nexus.pool.read']})
    assert one['registry_revision'] == two['registry_revision']
    assert one['mandate_revision'] != two['mandate_revision']
