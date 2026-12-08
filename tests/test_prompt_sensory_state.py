from __future__ import annotations

from datetime import UTC, datetime, timedelta
import copy
import pytest
from core.services import prompt_sensory_state as senses

NOW = datetime(2026, 12, 8, 18, 0, tzinfo=UTC)


def test_fresh_state_never_translates_mood_into_motion_or_room_facts():
    visual = {'captured_at': NOW.isoformat(), 'description': 'Tung, støvet stilhed med en massiv hvid figur.'}
    audio = {'last_sample_at': NOW.isoformat(), 'last_category': 'silence', 'last_description': 'Melankolsk mørke'}
    before = copy.deepcopy((visual, audio))
    result = senses.render_sensory_state(visual=visual, audio=audio, now=NOW)
    assert 'ændring ukendt' in result
    assert 'lydklasse: silence' in result and '(amplitude)' in result
    for unsupported in ('støvet', 'hvid figur', 'Melankolsk', 'ingen bevægelse'):
        assert unsupported not in result
    assert (visual, audio) == before


def test_only_explicit_no_change_report_is_kept():
    result = senses.render_sensory_state(
        visual={'captured_at': NOW.isoformat(), 'description': 'Intet mærkbart ændret.'},
        audio=None, now=NOW,
    )
    assert 'uændret rapporteret' in result
    assert 'lydklasse: ukendt' in result


@pytest.mark.parametrize('stamp', [None, 'invalid', '2026-12-08T17:00:00',
    (NOW - timedelta(hours=13)).isoformat(), (NOW + timedelta(minutes=1)).isoformat()])
def test_missing_invalid_stale_and_future_observations_are_not_current(stamp):
    result = senses.render_sensory_state(
        visual={'captured_at': stamp, 'description': 'Intet mærkbart ændret.'},
        audio={'last_sample_at': stamp, 'last_category': 'talk'}, now=NOW,
    )
    assert 'syn: ukendt' in result and 'lydklasse: ukendt' in result
    assert 'uændret rapporteret' not in result and 'lydklasse: talk' not in result


def test_collector_reuses_sources_without_capturing(monkeypatch):
    from core.services import visual_memory, ambient_sound_daemon
    calls = []
    monkeypatch.setattr(visual_memory, '_enabled', lambda: True)
    monkeypatch.setattr(visual_memory, '_load_records', lambda: [{'captured_at': NOW.isoformat(), 'description': 'x'}])
    monkeypatch.setattr(ambient_sound_daemon, '_experiment_enabled', lambda: True)
    monkeypatch.setattr(ambient_sound_daemon, '_state', lambda: {'last_category': 'silence'})
    monkeypatch.setattr(senses, 'render_sensory_state', lambda **kwargs: calls.append(kwargs) or 'state')
    assert senses.build_sensory_state() == 'state'
    assert calls[0]['visual']['description'] == 'x'
    assert calls[0]['audio']['last_category'] == 'silence'


def test_shared_renderers_are_chat_only_and_restore_exact_legacy(isolated_runtime, monkeypatch):
    from core.services import continuity, central_switches
    from core.services.prompt_sections import private_layer_sections as sections
    monkeypatch.setattr(senses, 'build_sensory_state', lambda: 'syn: ukendt; lydklasse: silence')
    monkeypatch.setattr('core.services.visual_memory.get_latest_visual_memory_for_prompt', lambda: 'VISUAL_MOOD')
    monkeypatch.setattr('core.services.ambient_sound_daemon.get_latest_ambient_sound_for_prompt', lambda: 'AUDIO_MOOD')
    capsule = {'somatic': {'last_visual': 'VISUAL_MOOD', 'last_audio': 'AUDIO_MOOD', 'atmosphere': 'MOOD'}}
    old_senses = sections._visible_visual_memory_section()
    old_wake = continuity.build_wake_up_block(capsule)
    for mode in ('code', 'heartbeat', 'agent', ''):
        assert sections._visible_visual_memory_section(mode=mode) == old_senses
        assert continuity.build_wake_up_block(capsule, mode=mode) == old_wake
    slim_senses = sections._visible_visual_memory_section(mode='chat')
    slim_wake = continuity.build_wake_up_block(capsule, mode='chat')
    for text in (slim_senses, slim_wake):
        assert 'syn: ukendt; lydklasse: silence' in text
        assert 'VISUAL_MOOD' not in text and 'AUDIO_MOOD' not in text
    central_switches.set_enabled('prompt_chat', 'senses', True)
    assert sections._visible_visual_memory_section(mode='chat') == old_senses
    assert continuity.build_wake_up_block(capsule, mode='chat') == old_wake
    central_switches.set_enabled('prompt_chat', 'senses', False)
    central_switches.set_enabled('prompt_chat', 'slim', False)
    assert sections._visible_visual_memory_section(mode='chat') == old_senses
    assert continuity.build_wake_up_block(capsule, mode='chat') == old_wake


def test_extracted_orchestrator_calls_existing_producer_with_mode(monkeypatch):
    from core.services.prompt_sections import private_layer_sections as sections
    modes, added = [], []
    def produce(*, mode):
        modes.append(mode)
        return 'existing sensory content'
    monkeypatch.setattr(sections, '_visible_visual_memory_section', produce)
    senses.append_sensory_context(mode='chat', add=lambda *args: added.append(args),
                                  on_error=lambda *args: pytest.fail(str(args)))
    assert modes == ['chat']
    assert added == [('senses and continuity', 'existing sensory content')]
