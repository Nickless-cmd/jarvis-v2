"""Nested real authority reads must not release an inbox writer reservation."""
from concurrent.futures import ThreadPoolExecutor
from threading import Event, current_thread
import pytest
from tests.inbox_admission_support import world, register


def test_authority_read_cannot_release_writer_and_overwrite_an_accepted_claim(world, monkeypatch):
    from core.runtime import db_core, db_inbox_admission as claims
    binding = world[2]
    # Production default pooling is essential to reproduce this regression.
    monkeypatch.setattr(db_core, '_POOL_DISABLED', False)
    post = register(world, world[-1]())['post']
    first_checked, release_first, second_done = Event(), Event(), Event()
    real_decision = binding.decision_for_item
    paused = False

    def decision(post, **kw):
        nonlocal paused
        result = real_decision(post, **kw)  # real canonical user/session DB reads
        if current_thread().name.startswith('first-claim') and not paused:
            paused = True
            first_checked.set()
            assert release_first.wait(3)
        return result

    monkeypatch.setattr(binding, 'decision_for_item', decision)

    def admit():
        result = claims.claim_item(post)
        if result['status'] != 'ok':
            return None
        claim = result['claim']
        assert claims.start_claim(claim)
        run = 'run-' + claim['claim_token']
        assert claims.accept_claim(claim, run_id=run, session_id=claim['session_id'])
        return run

    def second():
        try:
            return admit()
        finally:
            second_done.set()

    with ThreadPoolExecutor(max_workers=1, thread_name_prefix='first-claim') as first_pool:
        with ThreadPoolExecutor(max_workers=1, thread_name_prefix='second-claim') as second_pool:
            first = first_pool.submit(admit)
            try:
                assert first_checked.wait(3)
                other = second_pool.submit(second)
                # Broken code permits the second claim to be accepted here;
                # the fix holds its SQLite reservation until release_first.
                second_done.wait(.2)
            finally:
                release_first.set()
            runs = [first.result(timeout=3), other.result(timeout=3)]
    winners = [run for run in runs if run]
    assert len(winners) == 1, runs
    row = world[1].hent(bruger_id='owner', kilde_id=post['kilde_id'])
    assert row['admission_state'] == 'accepted'
    assert row['admitted_run_id'] == winners[0] and row['claim_epoch'] == 1


@pytest.mark.parametrize('operation', ['claim', 'start', 'accept'])
def test_authority_validation_does_not_share_the_writer_connection(world, monkeypatch, operation):
    from core.runtime import db_core, db_inbox_admission as claims
    binding = world[2]
    monkeypatch.setattr(db_core, '_POOL_DISABLED', False)
    post = register(world, world[-1]())['post']
    claim = claims.claim_item(post)['claim'] if operation != 'claim' else None
    if operation == 'accept':
        assert claims.start_claim(claim)
    real_decision = binding.decision_for_item
    observations = []

    def decision(post, **kw):
        # A resolver's normal read connection must not be the connection
        # owning BEGIN IMMEDIATE; connect() resets pooled transactions.
        pooled = getattr(db_core._conn_pool, 'conn', None)
        observations.append(bool(pooled and pooled.in_transaction))
        return real_decision(post, **kw)

    monkeypatch.setattr(binding, 'decision_for_item', decision)
    if operation == 'claim':
        assert claims.claim_item(post)['status'] == 'ok'
    elif operation == 'start':
        assert claims.start_claim(claim)
    else:
        assert claims.accept_claim(claim, run_id='allocated', session_id=claim['session_id'])
    assert observations == [False]
