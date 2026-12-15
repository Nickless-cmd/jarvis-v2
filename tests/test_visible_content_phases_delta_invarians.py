"""Rolletildelingen må ikke afhænge af hvordan teksten blev delt i deltaer (side-d92fb2d1ba)."""
import random

import pytest

from core.services.visible_content_phases import WorkContentProjection

TEKST = ('[[jarvis:answer]]Æblet er rødt.\n[[jarvis:commentary]]Så tjekker jeg ø.'
         '[[jarvis:answer]]Og se her: **fed**.')


def _roller(deltaer):
    p = WorkContentProjection()
    for d in deltaer:
        p.add_text(d)
    return [(b['phase'], b['text']) for b in p.snapshot() if b['type'] == 'text']


def test_ét_delta_giver_samme_roller_som_tegnvis():
    reference = _roller(list(TEKST))
    assert reference == _roller([TEKST])
    assert [r for r, _ in reference] == ['final_answer', 'commentary']


@pytest.mark.parametrize('i', range(1, len(TEKST)))
def test_alle_todelinger(i):
    assert _roller([TEKST[:i], TEKST[i:]]) == _roller([TEKST])


def test_tilfældige_partitioner():
    rng = random.Random(7)
    reference = _roller([TEKST])
    for _ in range(1000):
        cuts = sorted(rng.sample(range(1, len(TEKST)), rng.randint(1, 8)))
        dele = [TEKST[a:b] for a, b in zip([0] + cuts, cuts + [len(TEKST)])]
        assert _roller(dele) == reference, dele


def test_senere_markør_efter_ny_runde_er_syntese_og_flytter_ikke_grænsen():
    p = WorkContentProjection()
    p.add_text('[[jarvis:answer]]Første.')
    p.start_round()
    p.add_text('[[jarvis:answer]]Syntese.')
    blokke = [(b['phase'], b['text']) for b in p.snapshot() if b['type'] == 'text']
    assert blokke == [('final_answer', 'Første.'), ('commentary', 'Syntese.')]
    assert p.declared_closing_answer() == 'Første.'


def test_gentagne_deklarationer_uden_tekst_giver_én_blok():
    assert _roller(['[[jarvis:answer]][[jarvis:answer]]A']) == [('final_answer', 'A')]


def test_hult_svar_afvises_før_terminal():
    p = WorkContentProjection()
    p.add_text('[[jarvis:answer]]Færdig.')
    assert p.declared_closing_answer(lambda t: True) == ''
    assert p.declared_closing_answer() == 'Færdig.'


def test_afvist_løfte_før_tvunget_runde_er_ikke_svar():
    p = WorkContentProjection()
    p.add_text('[[jarvis:answer]]Det gør jeg nu.')
    p.mark_forced_round()
    assert p.declared_closing_answer() == ''


def test_retry_ruller_tekst_appendet_til_eksisterende_blok_tilbage():
    p = WorkContentProjection()
    p.add_text('Arbejde ')
    m = p.mark()
    p.add_text('partielt retry-svar')
    p.discard_since(m)
    assert [b['text'] for b in p.snapshot() if b['type'] == 'text'] == ['Arbejde ']
