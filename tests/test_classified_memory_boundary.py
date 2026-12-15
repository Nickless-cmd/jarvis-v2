import pytest
from types import SimpleNamespace


@pytest.mark.parametrize('flag', ['tool_client_projection_pilot', 'routine_classified_source_pilot'])
def test_source_pilots_do_not_copy_raw_runtime_output_into_memory_or_trackers(isolated_runtime, monkeypatch, flag):
    from core.runtime import db_core
    from core.services import visible_runs_memory, visible_runs_cognitive, run_finding_accounting
    db_core.set_runtime_state_value('tool_client_projection_pilot', False)
    db_core.set_runtime_state_value('routine_classified_source_pilot', False)
    seen = []
    monkeypatch.setattr(run_finding_accounting, 'audit_final_response', lambda **kw: seen.append(kw))
    monkeypatch.setattr('core.services.inbox_state._ejer_id', lambda: 'owner')
    monkeypatch.setattr(visible_runs_cognitive._vr, 'track_runtime_contract_candidates_for_visible_turn',
                        lambda **kw: seen.append(kw))
    monkeypatch.setattr(visible_runs_cognitive, '_track_step_failed', lambda: None)
    run = SimpleNamespace(run_id='run', session_id='session', user_id='owner',
                          user_message='message', autonomous=False)
    db_core.set_runtime_state_value(flag, True)
    visible_runs_memory._run_memory_postprocess(run, 'DERIVED_MEMORY_SENTINEL')
    visible_runs_cognitive._track_runtime_candidates(run, 'DERIVED_MEMORY_SENTINEL')
    assert not seen
