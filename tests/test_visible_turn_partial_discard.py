"""C11: et retry kasserer det fejlede forsøgs partielle tekst — også i turens blokke (10/12-2026).

``del _all_followup_parts[snapshot:]`` kasserede kun den tekst der persisteres som ren tekst.
``WorkContentProjection`` (blokkene) beholdt den, så recover-svaret stod efter den partielle tekst
— og efter bekræftet levering blev det den kanoniske tekst.
"""
from core.services.visible_turn_accumulator import TurnAccumulator


def turn() -> TurnAccumulator:
    t = TurnAccumulator(content_protocol=True)
    t.begin_round('r:round:0')
    return t


def texts(t: TurnAccumulator) -> list[str]:
    return [b['text'] for b in t.build_blocks('') if b.get('type') == 'text']


def test_the_failed_attempts_partial_text_is_discarded_everywhere():
    t = turn()
    t.mark_round_partial()
    t.add_text('partial-')
    t.add_text('svar-før-drop')
    t.discard_round_partial()
    t.add_text('DET-ÆGTE-SVAR')
    assert texts(t) == ['DET-ÆGTE-SVAR']
    assert t.text_segments == ['DET-ÆGTE-SVAR']


def test_an_earlier_rounds_text_and_tools_survive_a_later_rounds_discard():
    t = turn()
    t.add_text('Første rundes tekst.')
    t.add_tools([{'id': 'k0', 'function': {'name': 'bash', 'arguments': '{}'}}], [])
    t.begin_round('r:round:1')
    t.mark_round_partial()
    t.add_text('halv sætning der dropper')
    t.discard_round_partial()
    t.add_text('Anden rundes rigtige tekst.')
    assert texts(t) == ['Første rundes tekst.', 'Anden rundes rigtige tekst.']
    assert [b['id'] for b in t.build_blocks('') if b.get('type') == 'tool_use'] == ['k0']


def test_the_discarded_partial_cannot_become_the_confirmed_closing_answer():
    t = turn()
    t.mark_round_partial()
    t.add_text('[[jarvis:answer]]\nHalvt svar der dr')
    t.discard_round_partial()
    t.add_text('[[jarvis:answer]]\nDet hele svar.')
    assert t.declared_closing_answer() == 'Det hele svar.'


def test_discard_without_a_mark_changes_nothing():
    t = turn()
    t.add_text('Urørt.')
    t.discard_round_partial()
    assert texts(t) == ['Urørt.']
