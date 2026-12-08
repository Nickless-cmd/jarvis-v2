from core.services import meta_learning_retrospective as retrospective


def test_existing_weekly_producer_requests_metadata_without_another_model_call():
    text = retrospective._build_retrospective_prompt(
        period_start='2026-12-01', period_end='2026-12-08', aggregator_snapshot={})
    assert '**Subject:** <jarvis_behavior | model_prediction | unknown>' in text
    assert '**Correction:**' in text
    assert 'hvad Jarvis GJORDE' in text


def test_empty_observation_does_not_consume_next_field():
    parsed = retrospective._parse_memo_markdown(
        'Memo\n## Hypothesis Candidates\n### Kandidat 1: Title\n'
        '- **Observation:** \n- **Hypotese:** Next field\n'
        '- **Subject:** jarvis_behavior\n- **Correction:** \n'
        '- **Success-kriterium:** Measure\n')
    candidate = parsed['hypothesis_candidates'][0]
    assert candidate['observation'] == ''
    assert candidate['hypothesis'] == 'Next field'
    assert candidate['correction'] == ''
    assert candidate['success_criterion'] == 'Measure'
