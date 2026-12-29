from __future__ import annotations

import pytest
from core.services import central_switches as switches
from core.services.prompt_chat_slim import use_slim_block


def test_live_switches_default_and_rollback(isolated_runtime):
    assert use_slim_block('curated_index', mode='chat')
    switches.set_enabled('prompt_chat', 'curated_index', True)
    assert not use_slim_block('curated_index', mode='chat')
    switches.set_enabled('prompt_chat', 'curated_index', False)
    assert use_slim_block('curated_index', mode='chat')
    switches.set_enabled('prompt_chat', 'slim', False)
    assert not use_slim_block('curated_index', mode='chat')
    switches.set_enabled('prompt_chat', 'slim', True)
    assert use_slim_block('curated_index', mode='chat')


@pytest.mark.parametrize('mode', ['code', 'heartbeat', 'agent', '', 'visible_chat'])
def test_other_modes_never_read_switches(monkeypatch, mode):
    def forbidden(*args):
        raise AssertionError('other lanes must not depend on chat switches')
    monkeypatch.setattr(switches, 'is_enabled', forbidden)
    assert not use_slim_block('curated_index', mode=mode)


@pytest.mark.parametrize('label,name', [
    ('agent smith', 'agent_smith'),
    ('central self-generated hypotheses (Lag 3)', 'central_hypotheses'),
    ('room entities', 'room_entities'),
    ('chronicle', 'chronicle'),
])
def test_each_legacy_block_can_be_restored(isolated_runtime, label, name):
    from core.services.prompt_chat_slim import section_visible
    assert not section_visible(label, mode='chat')
    assert section_visible(label, mode='code')
    assert section_visible(label, mode='heartbeat')
    switches.set_enabled('prompt_chat', name, True)
    assert section_visible(label, mode='chat')
    switches.set_enabled('prompt_chat', name, False)
    switches.set_enabled('prompt_chat', 'slim', False)
    assert section_visible(label, mode='chat')


def test_operational_and_identity_sections_are_never_gated(isolated_runtime):
    from core.services.prompt_chat_slim import section_visible
    for label in ('pinned identity context', 'side tasks', 'decision adherence gate', 'tools'):
        assert section_visible(label, mode='chat')


def test_real_visible_builder_gates_and_restores_producer_output(isolated_runtime, monkeypatch):
    from core.services import prompt_contract as pc
    from core.services import central_agent_smith as smith
    from core.services import central_hypothesis_generator as hypotheses
    from core.services import spatial_entity_ledger as rooms
    from core.services import prompt_observer, central_prompt_composer
    from core.tools.tool_scoping import tool_scope

    from core.services import self_model_predictive as predictive
    from core.services import agent_self_evaluation as evaluation
    from core.services import prompt_meta_learning, meta_learning_hypotheses
    monkeypatch.setattr(prompt_meta_learning, 'actionable_hypotheses', lambda: 'ACTIONABLE_META_SENTINEL')
    monkeypatch.setattr(meta_learning_hypotheses, 'format_active_hypotheses_for_awareness', lambda: 'LEGACY_META_SENTINEL')
    evaluation_calls = []
    from core.services import prompt_sensory_state
    monkeypatch.setattr(prompt_sensory_state, 'build_sensory_state', lambda: 'SENSORY_STATE_SENTINEL')
    monkeypatch.setattr('core.services.visual_memory.get_latest_visual_memory_for_prompt', lambda: 'LEGACY_VISUAL_SENTINEL')
    monkeypatch.setattr('core.services.ambient_sound_daemon.get_latest_ambient_sound_for_prompt', lambda: 'LEGACY_AUDIO_SENTINEL')
    monkeypatch.setattr(predictive, 'build_predictive_self_model', lambda **kwargs: {
        'adherence': {'total': 18, 'reviewed': 4, 'unreviewed': 14, 'adherence_rate': '83%'},
        'tick_quality': {'avg': 52, 'samples': 40, 'trend': 'degrading', 'last_5_avg': 20},
    })
    monkeypatch.setattr(evaluation, 'self_evaluation_section', lambda: evaluation_calls.append(True))
    markers = ('SMITH_SENTINEL', 'HYPOTHESIS_SENTINEL', 'ROOM_SENTINEL', 'CHRONICLE_SENTINEL')
    monkeypatch.setattr(smith, 'agent_smith_prompt_section', lambda: markers[0])
    monkeypatch.setattr(hypotheses, 'format_governed_hypotheses_for_awareness', lambda: markers[1])
    monkeypatch.setattr(rooms, 'room_entities_section', lambda: markers[2])
    monkeypatch.setattr(pc, '_visible_chronicle_context_section', lambda: markers[3])
    monkeypatch.setattr(prompt_observer, 'section_enabled', lambda *a, **k: True)
    monkeypatch.setattr(central_prompt_composer, 'should_include', lambda *a: True)
    monkeypatch.setattr(central_prompt_composer, 'should_include_tail', lambda *a: True)

    # Fixed clock producer: only policy changes between matched assemblies.
    monkeypatch.setattr(pc, '_time_pin_section', lambda **kwargs: 'FIXED_TIME')
    # Exercise the real lifecycle + selection for every prompt, with a
    # stable source and an empty ledger so the tick is always due.
    from core.services import central_matrix_ensemble as matrix
    matrix_calls = []

    def observation():
        matrix_calls.append(True)
        return {"active": True, "ready_to_surface": [{"hyp_id": "test"}], "felt": "FIXED_MATRIX"}

    monkeypatch.setattr(matrix, "_SURFACE_BUILDERS", {"seraph": observation})
    monkeypatch.setattr(matrix, "_load_unaddressed", dict)
    monkeypatch.setattr(matrix, "_load_lifecycle", dict)
    monkeypatch.setattr(matrix, "_save_lifecycle", lambda data: None)
    monkeypatch.setattr(pc, '_safe_build_cognitive_state_for_prompt', lambda **kwargs: None)
    from core.services import prompt_assembly_telemetri as telemetry
    captured = []
    monkeypatch.setattr(telemetry, 'rapporter_assembly',
                        lambda parts, **kwargs: captured.append(list(parts)))

    def build(mode):
        matrix_calls.clear()
        with tool_scope(mode):
            text = pc._build_visible_chat_prompt_assembly_impl(
                provider='deepseek', model='deepseek-v4-flash', user_message='hej',
                session_id='slim-integration',
            ).text

        assert len(matrix_calls) == 1
        assert 'FIXED_MATRIX' in text
        return text

    # Prime one-time runtime registrations before the paired measurement.
    build('chat')
    captured.clear()
    evaluation_calls.clear()
    slim = build('chat')
    assert 'Self-signals: Decision adherence: 83% (reviewet 4/18).' in slim
    assert 'Who you *empirically* are' not in slim
    assert 'ACTIONABLE_META_SENTINEL' in slim and 'LEGACY_META_SENTINEL' not in slim
    assert 'SENSORY_STATE_SENTINEL' in slim
    assert 'LEGACY_VISUAL_SENTINEL' not in slim
    assert 'LEGACY_AUDIO_SENTINEL' not in slim
    assert all(marker not in slim for marker in markers)
    switches.set_enabled('prompt_chat', 'slim', False)
    restored = build('chat')
    assert 'Who you *empirically* are' in restored
    assert all(marker in restored for marker in markers)
    assert 'LEGACY_META_SENTINEL' in restored and 'ACTIONABLE_META_SENTINEL' not in restored
    assert 'SENSORY_STATE_SENTINEL' not in restored
    assert 'LEGACY_VISUAL_SENTINEL' in restored and 'LEGACY_AUDIO_SENTINEL' in restored
    switches.set_enabled('prompt_chat', 'slim', True)
    code = build('code')
    assert 'Who you *empirically* are' in code
    assert len(evaluation_calls) == 3
    assert 'LEGACY_META_SENTINEL' in code and 'ACTIONABLE_META_SENTINEL' not in code
    assert 'SENSORY_STATE_SENTINEL' not in code
    assert 'LEGACY_VISUAL_SENTINEL' in code and 'LEGACY_AUDIO_SENTINEL' in code
    assert all(marker in code for marker in markers)
    switches.set_enabled('prompt_chat', 'slim', False)
    code_restored = build('code')
    assert code_restored == code
    restored_again = build('chat')
    assert restored_again == restored
    assert len(evaluation_calls) == 5

    # Full assembled prompt and each section measured from the real builder.
    # This fixture measures construction, not production behavior or causality.
    import json
    from collections import Counter
    def sizes(parts):
        totals = Counter()
        for part in parts:
            totals[telemetry.label_of(part)] += len(part)
        return totals
    before, after = sizes(captured[1]), sizes(captured[0])
    measurement = {
        'kind': 'matched controlled fixture; inference/network blocked by test guard',
        'before_chars': len(restored), 'after_chars': len(slim),
        'delta_chars': len(slim) - len(restored),
        'sections': {key: {'before': before[key], 'after': after[key],
                           'delta': after[key] - before[key]}
                     for key in sorted(before.keys() | after.keys())},
    }
    assert 'FIXED_MATRIX' in slim and 'FIXED_MATRIX' in restored
    assert len(slim) < len(restored)
    print('MATCHED_PROMPT_MEASUREMENT=' + json.dumps(measurement, ensure_ascii=False))


def test_heartbeat_prompt_is_byte_identical_across_switches(isolated_runtime, monkeypatch):
    from core.services import prompt_contract as pc
    from core.tools.tool_scoping import tool_scope
    # Keep external runtime state fixed; compare the actual heartbeat builder.
    monkeypatch.setattr(pc, '_heartbeat_runtime_truth_instruction', lambda context: 'fixed runtime')
    monkeypatch.setattr(pc, '_recent_daily_memory_lines', lambda **kwargs: [])
    monkeypatch.setattr(pc, '_workspace_memory_section', lambda *args, **kwargs: None)
    with tool_scope('heartbeat'):
        switches.set_enabled('prompt_chat', 'slim', False)
        before = pc.build_heartbeat_prompt_assembly().text
        switches.set_enabled('prompt_chat', 'slim', True)
        after = pc.build_heartbeat_prompt_assembly().text
    assert before == after


def test_unknown_scope_retains_legacy(monkeypatch):
    from core.services.prompt_chat_slim import current_mode
    from core.tools import tool_scoping
    def unavailable():
        raise RuntimeError('unavailable')
    monkeypatch.setattr(tool_scoping, 'current_tool_scope', unavailable)
    assert current_mode() == ''
