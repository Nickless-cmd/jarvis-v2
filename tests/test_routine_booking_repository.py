"""Atomic booking identity and home creation use the same isolated SQLite transaction."""
from concurrent.futures import ThreadPoolExecutor
import pytest


@pytest.fixture
def repo(isolated_runtime, monkeypatch):
    from core.runtime import db_routines
    from core.services import keyring_store
    monkeypatch.setattr(keyring_store, 'get_user_key', lambda owner: b'x' * 32)
    return db_routines


def values():
    return dict(access_scope='user_private', name='Fixture booking', instruction=b'fixture',
                capability_scope='code', trigger_kind='interval',
                trigger_config={'interval_minutes': 60}, permission_policy={},
                delivery_policy={}, inbox_policy={}, retention_policy={}, failure_policy={})


def book(repo, callback, *, key='booking-1', fingerprint='a' * 64, **overrides):
    return repo.create_booked_routine(owner_user_id='owner', booking_key=key,
        booking_payload_hash=fingerprint, values={**values(), **overrides}, prepare_home=callback)


def test_retry_conflict_and_projection_cas(repo):
    calls = []
    def home(conn, rid):
        calls.append(rid)
        return {'booking': {'home': rid}}
    first = book(repo, home)
    second = book(repo, home)
    assert first['routine_id'] == second['routine_id']
    assert first['booking_replayed'] is False and second['booking_replayed'] is True
    assert second['delivery_policy']['booking']['home'] == first['routine_id']
    assert first['booking_projection_pending'] == 1 and len(calls) == 1
    with pytest.raises(repo.BookingConflict):
        book(repo, home, fingerprint='b' * 64)
    assert not repo.mark_booking_projected(first['routine_id'], owner_user_id='other',
        booking_key='booking-1', booking_payload_hash='a' * 64)
    assert repo.mark_booking_projected(first['routine_id'], owner_user_id='owner',
        booking_key='booking-1', booking_payload_hash='a' * 64)
    assert book(repo, home)['booking_projection_pending'] == 0
    assert len(calls) == 1


def test_callback_and_insert_failure_roll_back_home(repo):
    from core.runtime.db_core import connect
    with connect() as conn:
        conn.execute('CREATE TABLE fixture_homes (id TEXT PRIMARY KEY)')
    def home(conn, rid):
        conn.execute('INSERT INTO fixture_homes VALUES (?)', (rid,))
        return {'booking': {'home': rid}}
    with pytest.raises(Exception):
        book(repo, home, capability_scope='invalid')
    with connect() as conn:
        assert conn.execute('SELECT count(*) FROM fixture_homes').fetchone()[0] == 0
        assert conn.execute('SELECT count(*) FROM routines').fetchone()[0] == 0
    def broken(conn, rid):
        home(conn, rid)
        raise RuntimeError('fixture failure')
    with pytest.raises(RuntimeError):
        book(repo, broken)
    with connect() as conn:
        assert conn.execute('SELECT count(*) FROM fixture_homes').fetchone()[0] == 0


def test_two_bookers_one_home(repo):
    from core.runtime.db_core import connect
    with connect() as conn:
        repo._ensure_tables(conn)
        conn.execute('CREATE TABLE fixture_homes (id TEXT PRIMARY KEY)')
    def home(conn, rid):
        conn.execute('INSERT INTO fixture_homes VALUES (?)', (rid,))
        return {'booking': {'home': rid}}
    with ThreadPoolExecutor(max_workers=2) as pool:
        rows = list(pool.map(lambda _: book(repo, home), range(2)))
    assert rows[0]['routine_id'] == rows[1]['routine_id']
    with connect() as conn:
        assert conn.execute('SELECT count(*) FROM fixture_homes').fetchone()[0] == 1
        assert conn.execute('SELECT count(*) FROM routine_versions').fetchone()[0] == 1


def test_retry_does_not_resurrect_stopped_booking(repo):
    first = book(repo, lambda conn, rid: {'booking': {'home': rid}})
    repo.stop_routine(first['routine_id'])
    again = book(repo, lambda *_: pytest.fail('must not create another home'))
    assert again['status'] == 'stopped'


def test_legacy_create_has_no_booking_identity(repo):
    row = repo.create_routine(owner_user_id='owner', **values())
    assert row['booking_key'] == '' and row['booking_projection_pending'] == 0
