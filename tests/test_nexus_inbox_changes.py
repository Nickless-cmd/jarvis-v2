"""Real durable replay with current ACL negative controls; no production writes."""
import json
import sqlite3

import pytest

from core.runtime import db_core
from core.services import nexus_inbox, nexus_inbox_changes as feed, nexus_operations as ops


@pytest.fixture
def store(tmp_path, monkeypatch):
    path = tmp_path / 'events.db'
    with sqlite3.connect(path) as c:
        c.execute('CREATE TABLE events (id INTEGER PRIMARY KEY, kind TEXT, created_at TEXT, payload_json TEXT)')
    monkeypatch.setattr(db_core, 'DB_PATH', path)
    records = {}
    monkeypatch.setattr(nexus_inbox, '_load', lambda: records)
    return path, records


def event(store, mid='m1', kind='nexus.message_received', raw=None):
    with sqlite3.connect(store[0]) as c:
        return c.execute('INSERT INTO events(kind,created_at,payload_json) VALUES(?,?,?)',
                         (kind, '2026-12-09T08:00:00Z', raw if raw is not None else json.dumps({
                             'message_id': mid, 'sender_principal': 'forged', 'body': 'private-sentinel',
                             'token': 'not-a-credential'}))).lastrowid


def mandate(principal='human-a', **kwargs):
    return {'principal_id': principal, 'capabilities': ['nexus.inbox.read'], 'state': 'active', **kwargs}


def start():
    return feed.read_changes(mandate(), {})['cursor']


def test_bootstrap_is_only_a_position_and_requires_snapshot(store):
    event(store)
    out = feed.read_changes(mandate(), {})
    assert out['changes'] == [] and out['resync_required']
    assert out['reason'] == 'initial_snapshot'
    assert 'private-sentinel' not in json.dumps(out)


def test_replay_reads_current_acl_not_forged_event_identity_and_deduplicates_by_position(store):
    cursor = start()
    store[1].update(m1={'sender_principal': 'human-a'}, m2={'sender_principal': 'human-b'})
    a = event(store, 'm1'); event(store, 'm2')
    out = feed.read_changes(mandate(), {'cursor': cursor})
    assert out['changes'] == [{'event_id': str(a), 'kind': 'nexus.message_received', 'message_id': 'm1'}]
    assert 'm2' not in json.dumps(out) and 'private-sentinel' not in json.dumps(out)
    assert feed.read_changes(mandate(), {'cursor': out['cursor']})['changes'] == []
    assert feed.read_changes(mandate('human-b'), {'cursor': cursor})['changes'][0]['message_id'] == 'm2'


def test_replay_rechecks_membership_after_cursor_issued(store):
    cursor = start(); store[1]['m1'] = {'recipient_principals': ['human-a']}; event(store)
    assert len(feed.read_changes(mandate(), {'cursor': cursor})['changes']) == 1
    store[1]['m1']['recipient_principals'] = ['human-b']
    assert feed.read_changes(mandate(), {'cursor': cursor})['changes'] == []
    del store[1]['m1']
    assert feed.read_changes(mandate(), {'cursor': cursor})['changes'] == []


def test_limited_pages_replay_equal_timestamp_events_without_loss(store):
    cursor = start(); store[1]['m1'] = {'recipient_principal': 'human-a'}
    ids = [str(event(store, kind=k)) for k in feed.KINDS]
    seen = []
    for _ in range(10):
        out = feed.read_changes(mandate(), {'cursor': cursor, 'limit': 2})
        seen.extend(x['event_id'] for x in out['changes']); cursor = out['cursor']
        if not out['has_more']:
            break
    assert seen == ids and len(set(seen)) == len(ids)


def test_hidden_rows_advance_bounded_scan_without_exposing_references(store, monkeypatch):
    monkeypatch.setattr(feed, 'MAX_SCAN', 3)
    cursor = start()
    for _ in range(5): event(store, 'private-other')
    first = feed.read_changes(mandate(), {'cursor': cursor})
    assert first['changes'] == [] and first['has_more'] and first['cursor'] != cursor
    last = feed.read_changes(mandate(), {'cursor': first['cursor']})
    assert last['changes'] == [] and not last['has_more']
    assert 'private-other' not in json.dumps(first)


def test_retained_anchor_loss_requires_snapshot_instead_of_silent_gap(store):
    event(store); cursor = start()
    with sqlite3.connect(store[0]) as c: c.execute('DELETE FROM events')
    out = feed.read_changes(mandate(), {'cursor': cursor})
    assert out['resync_required'] and out['reason'] == 'history_gap'
    assert out['changes'] == []


def test_replaced_anchor_requires_snapshot(store):
    event(store); cursor = start()
    with sqlite3.connect(store[0]) as c: c.execute("UPDATE events SET created_at='different'")
    assert feed.read_changes(mandate(), {'cursor': cursor})['reason'] == 'history_gap'


@pytest.mark.parametrize('bad', [True, -1, 0, 101, '10', None])
def test_bad_limits_refused(store, bad):
    assert feed.read_changes(mandate(), {'limit': bad})['code'] == 'INVALID_PARAMS'


@pytest.mark.parametrize('bad', ['', '1', 'v1:-1:empty', 'v1:9999999999999999999:empty', {}, True])
def test_bad_cursors_refused(store, bad):
    assert feed.read_changes(mandate(), {'cursor': bad})['code'] == 'INVALID_PARAMS'


@pytest.mark.parametrize('bad', [None, {}, mandate(state='revoked'), mandate(capabilities=[]), mandate(principal='')])
def test_missing_or_revoked_authority_fails_closed_before_store_read(store, monkeypatch, bad):
    monkeypatch.setattr(nexus_inbox, '_load', lambda: pytest.fail('must not read source'))
    assert feed.read_changes(bad, {})['status'] == 'error'


def test_non_message_events_and_malformed_payloads_do_not_leak(store):
    cursor = start(); store[1]['m1'] = {'sender_principal': 'human-a'}
    event(store, kind='private.internal'); event(store, raw='invalid-json')
    event(store, raw='x' * (feed.MAX_PAYLOAD + 1)); event(store, raw='[]'); event(store, raw='{"message_id":"../bad"}')
    out = feed.read_changes(mandate(), {'cursor': cursor})
    assert out['changes'] == [] and out['resync_required']
    assert out['reason'] == 'unreadable_event'


def test_missing_database_is_not_created_and_does_not_report_success(store):
    store[0].unlink()
    out = feed.read_changes(mandate(), {})
    assert out['code'] == 'SOURCE_UNAVAILABLE' and not store[0].exists()


def test_registry_requires_operation_capability_even_for_owner_role(store):
    out = ops.read(mandate(capabilities=['nexus.read']), 'owner', 'human-a', 'inbox.changes', {})
    assert out['status'] == 'error'
    out = ops.read(mandate(), 'owner', 'human-a', 'inbox.changes', {})
    assert out['result']['reason'] == 'initial_snapshot'
    assert ops.act(mandate(), 'owner', 'human-a', 'inbox.changes', {})['code'] == 'WRONG_GATE'


def test_principal_override_and_unknown_params_refused(store):
    assert feed.read_changes(mandate(), {'principal_id':'human-b'})['code'] == 'INVALID_PARAMS'
