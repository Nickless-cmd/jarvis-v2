import pytest


@pytest.mark.parametrize('flag', ['tool_client_projection_pilot', 'routine_classified_source_pilot'])
def test_legacy_recall_and_prepared_associations_not_in_model_prompt(isolated_runtime, monkeypatch, flag):
    from core.runtime import db_core
    from core.services import recall, associative_recall, prompt_memory_recall
    from core.services.prompt_sections import memory_recall
    db_core.set_runtime_state_value('tool_client_projection_pilot', False)
    db_core.set_runtime_state_value('routine_classified_source_pilot', False)
    monkeypatch.setattr(recall, 'recall', lambda *args, **kwargs: {
        'delivery_status': 'delivered', 'results': [{'source': 'brain', 'ref': 'legacy',
                                                     'text': 'OLD_MEMORY_SENTINEL'}]})
    monkeypatch.setattr(associative_recall, 'build_same_turn_association_section', lambda *args, **kwargs: ('', []))
    monkeypatch.setattr(associative_recall, 'build_recall_prompt_section', lambda query: 'OLD_ASSOCIATION_SENTINEL')
    monkeypatch.setattr(memory_recall, '_recent_tool_recall_lines', lambda *args, **kwargs: [])
    assert 'OLD_MEMORY_SENTINEL' in memory_recall._visible_memory_recall_bundle_section(
        session_id='session', user_message='question', compact=False)
    before = []
    prompt_memory_recall.append_background_recall('question', 'session', before, [], lambda *args: None)
    assert 'OLD_ASSOCIATION_SENTINEL' in repr(before)
    db_core.set_runtime_state_value(flag, True)
    assert 'OLD_MEMORY_SENTINEL' not in str(memory_recall._visible_memory_recall_bundle_section(
        session_id='session', user_message='question', compact=False))
    after = []
    prompt_memory_recall.append_background_recall('question', 'session', after, [], lambda *args: None)
    assert 'OLD_ASSOCIATION_SENTINEL' not in repr(after)


@pytest.mark.parametrize('flag', ['tool_client_projection_pilot', 'routine_classified_source_pilot'])
def test_legacy_brain_and_daily_memory_have_no_implicit_source_authority(isolated_runtime, monkeypatch, tmp_path, flag):
    from types import SimpleNamespace
    from core.runtime import db_core
    from core.services import jarvis_brain
    from core.services.prompt_sections import jarvis_brain as brain_summary, jarvis_brain_facts, memory_selection
    db_core.set_runtime_state_value('tool_client_projection_pilot', False)
    db_core.set_runtime_state_value('routine_classified_source_pilot', False)
    (tmp_path / 'jarvis_brain_summary.md').write_text('OLD_BRAIN_SENTINEL')
    monkeypatch.setattr(jarvis_brain, '_state_root', lambda: tmp_path)
    monkeypatch.setattr(jarvis_brain, 'search_brain', lambda **kwargs: [
        SimpleNamespace(content='OLD_FACT_SENTINEL', title='fact', id='entry-id')])
    monkeypatch.setattr(memory_selection, 'read_recent_daily_memory_lines', lambda **kwargs: ['OLD_DAILY_SENTINEL'])
    assert 'OLD_BRAIN_SENTINEL' in brain_summary.build_jarvis_brain_section()
    assert 'OLD_FACT_SENTINEL' in jarvis_brain_facts.build_brain_facts_section(user_message='Hvad skete der?', session_id='session')
    assert 'OLD_DAILY_SENTINEL' in repr(memory_selection._recent_daily_memory_lines())
    db_core.set_runtime_state_value(flag, True)
    assert 'OLD_BRAIN_SENTINEL' not in brain_summary.build_jarvis_brain_section()
    assert 'OLD_FACT_SENTINEL' not in jarvis_brain_facts.build_brain_facts_section(user_message='Hvad skete der?', session_id='session')
    assert 'OLD_DAILY_SENTINEL' not in repr(memory_selection._recent_daily_memory_lines())
