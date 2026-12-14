from core.tools.computer_consent_wrapper import _med_samtykke


def test_consent_failure_does_not_execute(monkeypatch):
    from core.services import computer_use_samtykke as cs
    called = []
    def unavailable(sid):
        raise RuntimeError('unavailable')
    monkeypatch.setattr(cs, 'har_samtykke', unavailable)
    result = _med_samtykke('operator_mouse_click', lambda args: called.append(args))({'_runtime_session_id': 's'})
    assert result['status'] == 'error'
    assert called == []
