from __future__ import annotations

import pytest

from core.services import meta_learning_hypotheses as hypotheses
from core.services import meta_learning_retrospective as retrospective
from core.services import prompt_meta_learning as prompt


def register(subject=None, correction='Stop efter ét svar.', observation='Jarvis gentog svaret.'):
    fields = f'- **Subject:** {subject}\n- **Correction:** {correction}\n' if subject else ''
    parsed = retrospective._parse_memo_markdown(
        'Memo\n## Hypothesis Candidates\n### Kandidat 1: Gentagelser\n'
        f'- **Observation:** {observation}\n- **Hypotese:** Hvis X så Y\n'
        '- **Success-kriterium:** Færre gentagelser\n- **Sample-størrelse:** 5\n' + fields)
    from uuid import uuid4
    memo_id = uuid4().hex
    retrospective._persist_memo(memo_id=memo_id, ts='2026-12-08T19:00:00+00:00',
        period_start='2026-12-01', period_end='2026-12-08', narrative='Memo',
        hypothesis_candidates=parsed['hypothesis_candidates'], aggregator_snapshot={}, model_used='fixture')
    result = hypotheses.register_hypothesis(memo_id=memo_id, candidate_idx=0)
    assert result['status'] == 'ok'
    return memo_id, result['hypothesis_id']


@pytest.fixture(autouse=True)
def fresh_schema(isolated_runtime, monkeypatch):
    monkeypatch.setattr(hypotheses, '_SCHEMA_INITIALIZED', False)
    monkeypatch.setattr(retrospective, '_SCHEMA_INITIALIZED', False)


def test_real_parser_storage_registration_and_projection():
    _, accepted = register('jarvis_behavior')
    _, predicted = register('model_prediction', observation='Sekvensmodellen blev overrasket, P=0.0032')
    _, legacy = register()
    text = prompt.actionable_hypotheses()
    assert accepted in text and 'Jarvis gentog svaret.' in text
    assert 'Stop efter ét svar.' in text
    assert predicted not in text and legacy not in text and '0.0032' not in text
    assert len(hypotheses.list_active_hypotheses()) == 3
    assert set(hypotheses.list_active_hypotheses()[0]) == {
        'hypothesis_id', 'statement', 'sample_size_needed', 'samples_so_far', 'created_at'}


@pytest.mark.parametrize('subject,correction,observation', [
    ('unknown', 'Stop.', 'Gentog svaret'), ('jarvis_behavior', '', 'Gentog svaret'),
    ('jarvis_behavior', 'Stop.', ''), ('invalid', 'Stop.', 'Gentog svaret'),
])
def test_unclassified_or_non_actionable_is_not_promoted(subject, correction, observation):
    register(subject, correction, observation)
    assert prompt.actionable_hypotheses() == ''
    assert hypotheses.format_active_hypotheses_for_awareness()


def test_changed_source_is_not_silently_reclassified():
    memo_id, _ = register('jarvis_behavior')
    from core.runtime.db import connect
    with connect() as conn:
        conn.execute('UPDATE meta_learning_hypotheses SET observation=? WHERE source_memo_id=?',
                     ('En anden observation', memo_id))
        conn.commit()
    assert prompt.actionable_hypotheses() == ''


def test_chat_switches_and_other_modes_preserve_legacy():
    from core.services import central_switches
    register('model_prediction')
    legacy = hypotheses.format_active_hypotheses_for_awareness()
    def render(mode):
        out = []
        prompt.append_meta_learning(mode=mode, add=lambda *args: out.append(args[2]),
                                    on_error=lambda *args: pytest.fail(str(args)))
        return out[0]
    assert render('chat') is None
    for mode in ('code', 'heartbeat', 'agent', ''):
        assert render(mode) == legacy
    central_switches.set_enabled('prompt_chat', 'meta_learning', True)
    assert render('chat') == legacy
    central_switches.set_enabled('prompt_chat', 'meta_learning', False)
    central_switches.set_enabled('prompt_chat', 'slim', False)
    assert render('chat') == legacy


def test_source_failure_uses_existing_section_error_path(monkeypatch):
    def fail(**kwargs):
        raise RuntimeError('source unavailable')
    monkeypatch.setattr(hypotheses, 'list_active_hypotheses', fail)
    errors = []
    prompt.append_meta_learning(mode='chat', add=lambda *args: pytest.fail(str(args)),
                                on_error=lambda *args: errors.append(args))
    assert errors[0][0] == 'active hypotheses (meta-learning)'
    assert 'source unavailable' in str(errors[0][1])
