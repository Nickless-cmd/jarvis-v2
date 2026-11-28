import pytest

from core.services.visible_content_phases import ContentPhaseStream, project_work_blocks


@pytest.mark.parametrize('split', range(18))
def test_partial_answer_marker_is_content_only_and_chunk_independent(split):
    raw = 'Working.\n[[jarvis:answer]]Answer A.\n[[jarvis:commentary]]Continuing.'
    parser = ContentPhaseStream()
    parts = parser.feed(raw[:split]) + parser.feed(raw[split:]) + parser.flush()
    assert ''.join(text for _, text in parts) == 'Working.\nAnswer A.\nContinuing.'
    assert ''.join(text for phase, text in parts if phase == 'final_answer') == 'Answer A.\n'
    assert all(phase in {'commentary', 'final_answer'} for phase, _ in parts)


def test_quoted_and_fenced_markers_stay_literal():
    raw = '> [[jarvis:answer]]quoted\n```txt\n[[jarvis:answer]]example\n```\nWorking.'
    parser = ContentPhaseStream()
    parts = parser.feed(raw) + parser.flush()
    assert parts == [('commentary', raw)]


def test_persisted_partial_answer_keeps_its_position_before_later_tools():
    blocks = [{'type': 'text', 'text': 'Work\n[[jarvis:answer]]Answer A.'},
              {'type': 'tool_use', 'id': 'b', 'name': 'bash'},
              {'type': 'text', 'text': 'More work.'}]
    result = project_work_blocks(blocks)
    assert [(b.get('text'), b.get('phase')) for b in result if b['type'] == 'text'] == [
        ('Work\n', 'commentary'), ('Answer A.', 'final_answer'), ('More work.', 'commentary')]
    assert result[2]['id'] == 'b'
    assert not any(b.get('delivery') for b in result)


def test_runtime_invocation_boundary_resets_content_role_without_moving_partial_answer():
    from core.services.visible_content_phases import WorkContentProjection
    content = WorkContentProjection()
    content.add_text('[[jarvis:answer]]Answer A.')
    content.start_round()
    content.add_text('Next synthesis.')
    content.announce_tool({'id':'b', 'function':{'name':'bash', 'arguments':'{}'}})
    content.add_text('[[jarvis:answer]]Answer B.')
    blocks = content.snapshot()
    assert [(b.get('text'), b.get('phase')) for b in blocks if b['type'] == 'text'] == [
        ('Answer A.', 'final_answer'), ('Next synthesis.', 'commentary'), ('Answer B.', 'final_answer')]
    assert blocks[2]['id'] == 'b'
