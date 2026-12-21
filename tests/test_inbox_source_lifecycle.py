from types import SimpleNamespace
from tests.inbox_admission_support import world, register
from core.services.inbox_source_adapters import source_event as real_source_event


def accepted(world):
    from core.runtime import db_inbox_admission as claims
    claim = claims.claim_item(register(world, world[-1]())['post'])['claim']
    assert claims.start_claim(claim)
    assert claims.accept_claim(claim, run_id='allocated-run', session_id=claim['session_id'])
    return claim


def test_missing_adapter_retains_reconciliation_reason(world, monkeypatch):
    from core.runtime import db_inbox_source_lifecycle as life
    from core.services import inbox_source_adapters as adapters
    claim = accepted(world)
    monkeypatch.setattr(adapters, 'source_event', real_source_event)
    monkeypatch.setattr(adapters, 'BUILTINS', {})
    assert not life.deliver(claim, run_id='allocated-run', event='accepted')
    row = world[1].hent(bruger_id='owner', kilde_id=claim['kilde_id'])
    assert row['source_accepted_ack'] == 0
    assert row['source_callback_error'] == 'accepted:LookupError'


def test_fixed_bootstrap_after_registry_restart(world, monkeypatch):
    from core.services import inbox_source_adapters as adapters
    binding = world[2]
    auth = world[-1]()
    monkeypatch.setattr(binding, '_resolvers', {})
    monkeypatch.setattr(adapters, 'BUILTINS', {'nexus': 'fixture.reviewed_adapter'})
    monkeypatch.setattr(adapters, 'import_module', lambda name: SimpleNamespace(resolve_authority=lambda s, o: auth))
    assert binding.evaluate_authority('nexus', auth.source_id, auth.occurrence_id).allowed


def test_stale_callback_never_touches_source(world, monkeypatch):
    from core.runtime import db_inbox_source_lifecycle as life
    from core.services import inbox_source_adapters as adapters
    claim = accepted(world)
    seen = []
    monkeypatch.setattr(adapters, 'source_event', lambda *args: seen.append(args) or True)
    assert not life.deliver({**claim, 'claim_epoch': claim['claim_epoch'] - 1}, run_id='allocated-run', event='accepted')
    assert not life.deliver(claim, run_id='different-run', event='accepted')
    assert seen == []
    assert life.deliver(claim, run_id='allocated-run', event='accepted')
    assert life.deliver(claim, run_id='allocated-run', event='accepted')
    assert len(seen) == 1


def test_source_success_db_ack_failure_reconciles_idempotently(world, monkeypatch):
    from core.runtime import db_inbox_source_lifecycle as life
    from core.services import inbox_source_adapters as adapters
    claim = accepted(world)
    receipts, calls = set(), []
    def effect(post, event):
        calls.append(event)
        receipts.add((post['claim_token'], post['claim_epoch'], post['admitted_run_id'], event))
        return True
    monkeypatch.setattr(adapters, 'source_event', effect)
    ack = life._ack
    monkeypatch.setattr(life, '_ack', lambda *_: (_ for _ in ()).throw(RuntimeError('fixture storage fault')))
    assert not life.deliver(claim, run_id='allocated-run', event='accepted')
    fresh = world[1].hent(bruger_id='owner', kilde_id=claim['kilde_id'])
    assert fresh['admission_state'] == 'accepted' and fresh['source_accepted_ack'] == 0
    monkeypatch.setattr(life, '_ack', ack)
    life.reconcile('owner')
    assert len(calls) == 2 and len(receipts) == 1
    assert world[1].hent(bruger_id='owner', kilde_id=claim['kilde_id'])['source_accepted_ack'] == 1


def test_terminal_source_failure_does_not_consume_or_reopen(world, monkeypatch):
    from core.runtime import db_inbox_source_lifecycle as life, db_inbox_admission as claims
    from core.services import inbox_source_adapters as adapters
    claim = accepted(world)
    monkeypatch.setattr(adapters, 'source_event', lambda post, event: event == 'accepted')
    assert life.deliver(claim, run_id='allocated-run', event='accepted')
    assert claims.settle_claim(claim, run_id='allocated-run', outcome='completed')
    assert not life.deliver(claim, run_id='allocated-run', event='terminal')
    row = world[1].hent(bruger_id='owner', kilde_id=claim['kilde_id'])
    assert row['admission_state'] == 'terminal' and row['source_terminal_ack'] == 0
    assert claims.claim_item(row)['status'] == 'denied'
