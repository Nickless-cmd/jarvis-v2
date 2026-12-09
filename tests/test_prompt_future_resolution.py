from concurrent.futures import Future
import time
import pytest
from core.services import prompt_section_accounting as audit
from core.services.prompt_future_resolution import resolve_future


def test_future_results_fallback_and_exception_preserved(monkeypatch):
    monkeypatch.setattr(audit, 'grant', lambda _: {'enabled': True})
    monkeypatch.setattr('core.services.central_core.central', lambda: (_ for _ in ()).throw(RuntimeError()))
    args = dict(started=time.monotonic(), phase_timeout=lambda *a, **k: 0, default='fallback')
    with audit.collect() as account:
        assert resolve_future(None, 'absent', **args) == 'fallback'
        done = Future(); done.set_result('value')
        assert resolve_future(done, 'done', **args) == 'value'
        assert resolve_future(Future(), 'late', **args) == 'fallback'
        broken = Future(); broken.set_exception(ValueError('original'))
        with pytest.raises(ValueError, match='original'):
            resolve_future(broken, 'broken', **args)
    assert [event['outcome'] for event in account.events] == ['not-built', 'available', 'timed-out', 'error']

