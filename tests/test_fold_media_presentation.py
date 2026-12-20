from core.services.visible_outcome_blocks import _monter_paa_plads


def test_author_media_slot_persists_delivery_even_before_first_answer_word():
    answer = {'type': 'text', 'text': '⟦flade:pic⟧Resultat.', 'code_answer_start': True}
    image = {'type': 'image', 'attachment_id': 'pic', 'delivery': 'published'}
    out, remaining = _monter_paa_plads([answer], [image])
    assert out[0] == {**image, 'delivery': 'terminal'}
    assert out[1]['text'] == 'Resultat.'
    assert remaining == []
    assert image['delivery'] == 'published'


def test_work_reference_cannot_consume_the_answer_media_slot():
    early = {'type': 'text', 'text': 'Undersøger ⟦flade:pic⟧.', 'code_answer_protocol': 1}
    answer = {'type': 'text', 'text': '⟦flade:pic⟧Resultat.', 'code_answer_start': True}
    video = {'type': 'video', 'attachment_id': 'pic', 'delivery': 'published'}
    out, remaining = _monter_paa_plads([early, answer], [video])
    assert out[0] == early
    assert out[1] == {**video, 'delivery': 'terminal'}
    assert remaining == []


def test_round_metadata_disables_legacy_phase_before_author_boundary():
    early = {'type': 'text', 'text': 'Arbejder ⟦flade:pic⟧', 'phase': 'final_answer', 'roundKey': 'r1'}
    tool = {'type': 'tool_use', 'id': 't1'}
    final = {'type': 'text', 'text': 'Resultat.', 'roundKey': 'r2'}
    image = {'type': 'image', 'attachment_id': 'pic', 'delivery': 'published'}
    out, remaining = _monter_paa_plads([early, tool, final], [image])
    assert out == [early, tool, final]
    assert remaining == [image]
