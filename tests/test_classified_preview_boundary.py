import pytest


@pytest.mark.parametrize('flag', ['tool_client_projection_pilot', 'routine_classified_source_pilot'])
def test_preview_write_and_legacy_read_do_not_expose_unclassified_source_data(isolated_runtime, flag):
    from core.runtime import db_core
    from core.services import visible_preview_crypto as previews
    db_core.set_runtime_state_value('tool_client_projection_pilot', False)
    db_core.set_runtime_state_value('routine_classified_source_pilot', False)
    secret = 'DERIVED_PREVIEW_SENTINEL'
    assert previews.preview_til_skrivning(secret, lambda value: value) == secret
    assert previews.laesbaar_preview(secret, session_id='session') == secret
    db_core.set_runtime_state_value(flag, True)
    assert secret not in str(previews.preview_til_skrivning(secret, lambda value: value))
    assert secret not in str(previews.laesbaar_preview(secret, session_id='session'))
    db_core.set_runtime_state_value(flag, False)
    assert previews.laesbaar_preview(secret, session_id='session') == secret


def test_outcome_persistence_does_not_store_or_dispatch_sensitive_error(isolated_runtime, monkeypatch):
    from types import SimpleNamespace
    from core.runtime import db_core
    from core.services import visible_runs_outcomes as outcomes
    db_core.set_runtime_state_value('tool_client_projection_pilot', True)
    run = SimpleNamespace(run_id='classified-outcome', session_id='session', user_id='',
                          user_message='user', lane='visible', provider='test', model='test', autonomous=False)
    monkeypatch.setattr(outcomes._vr, 'get_visible_run_controller', lambda rid: None)
    monkeypatch.setattr(outcomes._vr, '_get_visible_run_control', lambda rid: {})
    monkeypatch.setattr(outcomes, 'write_private_terminal_layers', lambda **kwargs: None)
    cognitive = []
    monkeypatch.setattr(outcomes._vr, '_update_cognitive_systems_async', lambda **kwargs: cognitive.append(kwargs))
    outcomes._persist_visible_run_outcome(run, status='failed', finished_at='2026-12-15T00:00:00Z',
        error='ERROR_DERIVED_SENTINEL')
    with db_core.connect() as conn:
        row = conn.execute('SELECT error FROM visible_runs WHERE run_id=?', (run.run_id,)).fetchone()
        assert row and 'ERROR_DERIVED_SENTINEL' not in str(row[0])
    assert 'ERROR_DERIVED_SENTINEL' not in repr(cognitive)


def test_live_outcome_does_not_publish_sensitive_error(isolated_runtime, monkeypatch):
    from types import SimpleNamespace
    from core.runtime import db_core
    from core.services import visible_runs_outcomes as outcomes
    db_core.set_runtime_state_value('tool_client_projection_pilot', True)
    run = SimpleNamespace(run_id='classified-live', session_id='session', user_id='',
                          user_message='user', lane='visible', provider='test', model='test')
    terminal = []
    monkeypatch.setattr(outcomes, '_stemple_afslutning_synkront', lambda *args, **kwargs: terminal.append(kwargs))
    monkeypatch.setattr('threading.Thread.start', lambda self: None)
    outcomes.set_last_visible_run_outcome(run, status='failed', error='LIVE_ERROR_SENTINEL')
    assert 'LIVE_ERROR_SENTINEL' not in repr(outcomes._vr._LAST_VISIBLE_RUN_OUTCOME)
    assert 'LIVE_ERROR_SENTINEL' not in repr(terminal)
