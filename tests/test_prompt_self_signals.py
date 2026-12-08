from __future__ import annotations

import pytest
from core.services import self_model_predictive as predictive
from core.services import agent_self_evaluation as evaluation
from core.services import central_switches as switches
from core.services.prompt_self_signals import build_self_signals


@pytest.fixture
def measured(monkeypatch, isolated_runtime):
    calls = []
    model = {
        'tick_quality': {'avg': 52, 'samples': 40, 'trend': 'degrading', 'last_5_avg': 20},
        'adherence': {'total': 18, 'reviewed': 4, 'unreviewed': 14, 'adherence_rate': '83%'},
        'self_prediction': {'n': 4, 'accuracy': .5, 'brier': .3},
        'crisis_frequency_30d': {'count': 2, 'per_week': .5},
    }
    def produce(days=14):
        calls.append('model')
        return model
    monkeypatch.setattr(predictive, 'build_predictive_self_model', produce)
    monkeypatch.setattr(evaluation, 'self_evaluation_section', lambda: calls.append('evaluation'))
    return model, calls


def test_chat_compacts_to_measured_adherence_without_false_trend(measured):
    model, calls = measured
    text = build_self_signals(mode='chat')
    assert text == 'Self-signals: Decision adherence: 83% (reviewet 4/18).'
    assert calls == ['model', 'evaluation']
    assert 'trend' not in text and 'Brier' not in text and 'Tick quality' not in text


@pytest.mark.parametrize('mode', ['code', 'heartbeat', 'agent', ''])
def test_other_modes_keep_exact_legacy_section(measured, mode):
    model, calls = measured
    legacy = predictive.predictive_self_model_section()
    expected = ('🧭 Self-signals (background telemetry — data about you, not who '
                "you are; note it, don't dwell on it):\n" +
                '\n'.join(line for line in legacy.splitlines() if 'Crises last 30 days' not in line))
    assert build_self_signals(mode=mode) == expected


def test_master_and_individual_override_restore_legacy_bytes(measured):
    legacy = build_self_signals(mode='code')
    switches.set_enabled('prompt_chat', 'slim', False)
    assert build_self_signals(mode='chat') == legacy
    switches.set_enabled('prompt_chat', 'slim', True)
    switches.set_enabled('prompt_chat', 'self_signals', True)
    assert build_self_signals(mode='chat') == legacy


def test_missing_reviews_are_unknown_not_zero_or_success(measured):
    model, _ = measured
    model['adherence'] = {'total': 18, 'unreviewed': 18}
    text = build_self_signals(mode='chat')
    assert 'ukendt' in text and '18 beslutninger' in text
    assert '%' not in text and 'None' not in text


def test_no_adherence_does_not_disable_evaluation(measured):
    model, calls = measured
    model['adherence'] = {}
    assert build_self_signals(mode='chat') == ''
    assert calls == ['model', 'evaluation']


def test_failed_predictive_producer_does_not_disable_evaluation(measured, monkeypatch):
    _, calls = measured
    def fail(**kwargs):
        raise RuntimeError('unavailable telemetry')
    monkeypatch.setattr(predictive, 'predictive_self_model_section', fail)
    assert build_self_signals(mode='chat') == ''
    assert calls == ['evaluation']
