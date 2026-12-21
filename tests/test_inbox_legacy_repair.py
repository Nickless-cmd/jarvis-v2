"""Repair af åbne inbox-poster uden binding: bind kun det der kan bevises, ellers synlig grund."""
from __future__ import annotations

import pytest

from tests.inbox_admission_support import world  # noqa: F401


@pytest.fixture(autouse=True)
def _ren_users(isolated_runtime):
    """`world` indsætter 'owner'/'other' én gang; flere tests i samme session
    deler tmp-DB, og insert_user_row er ikke idempotent (UNIQUE email_hash).
    Ryd users-tabellen før hver test så fixturen kan indsætte igen."""
    from core.runtime import db
    with db.connect() as conn:
        conn.execute("DELETE FROM users")
        conn.commit()


def _park(source, occurrence, text='legacy'):
    from core.services.wake_gateway import anmod_om_vaekning
    return anmod_om_vaekning(kilde='nexus', sag='x', tekst=text, bruger_id='owner',
                             source_kind='nexus', source_id=source,
                             occurrence_id=occurrence)['post']


def _journal(source, occurrence):
    from core.services import in_flight_runs as ifr

    def change(records):
        records[f'j-{source}-{occurrence}'] = {
            'task_id': f'j-{source}-{occurrence}', 'force_user_id': 'owner',
            'source_kind': 'nexus', 'source_id': source, 'occurrence_id': occurrence,
            'status': 'parked'}
    ifr._mutate(change)


def _row(kilde_id):
    from core.runtime import db_inbox
    with db_inbox.connect() as conn:
        return dict(conn.execute('SELECT * FROM inbox_items WHERE kilde_id=?', (kilde_id,)).fetchone())


def test_binds_verifiable_and_marks_rest_idempotently(world, monkeypatch):
    from core.services import background_start_reservation
    from core.services.inbox_legacy_repair import repair_legacy_unbound
    monkeypatch.setattr(background_start_reservation, '_active_reason', lambda _: '')
    add = world[-1]
    good = _park('src-good', '1')
    nojournal = _park('src-orphan', '1')
    unresolved = _park('src-dead', '1')
    assert good['binding_version'] == 0
    _journal('src-good', '1')
    _journal('src-dead', '1')
    add(source='src-good', occurrence='1')   # resolver kender kun denne

    first = repair_legacy_unbound(owner='owner')
    assert first['status'] == 'ok' and first['bound'] == 1 and first['marked'] == 2
    row = _row(good['kilde_id'])
    assert row['binding_version'] == 1 and row['admission_state'] == 'bound'
    assert _row(nojournal['kilde_id'])['admission_reason'] == 'legacy_unbound:no_durable_source'
    assert _row(unresolved['kilde_id'])['admission_reason'] == 'legacy_unbound:unbound'
    assert _row(unresolved['kilde_id'])['binding_version'] == 0

    second = repair_legacy_unbound(owner='owner')
    assert second['bound'] == 0 and second['marked'] == 0 and second['unchanged'] == 2
    assert _row(good['kilde_id'])['binding_version'] == 1


def test_reason_is_not_terminal_source_appearing_later_binds(world, monkeypatch):
    from core.services import background_start_reservation
    from core.services.inbox_legacy_repair import repair_legacy_unbound
    monkeypatch.setattr(background_start_reservation, '_active_reason', lambda _: '')
    post = _park('src-late', '1')
    _journal('src-late', '1')
    assert repair_legacy_unbound(owner='owner')['bound'] == 0
    world[-1](source='src-late', occurrence='1')
    assert repair_legacy_unbound(owner='owner')['bound'] == 1
    assert _row(post['kilde_id'])['binding_version'] == 1


def test_dry_run_and_foreign_owner_change_nothing(world, monkeypatch):
    from core.services import background_start_reservation
    from core.services.inbox_legacy_repair import repair_legacy_unbound
    monkeypatch.setattr(background_start_reservation, '_active_reason', lambda _: '')
    post = _park('src-dry', '1')
    _journal('src-dry', '1')
    world[-1](source='src-dry', occurrence='1')
    dry = repair_legacy_unbound(owner='owner', dry_run=True)
    assert dry['bound'] == 1 and dry['reasons'].get('would_bind') == 1
    assert _row(post['kilde_id'])['binding_version'] == 0
    other = repair_legacy_unbound(owner='other')
    assert other['bound'] == 0 and _row(post['kilde_id'])['binding_version'] == 0
