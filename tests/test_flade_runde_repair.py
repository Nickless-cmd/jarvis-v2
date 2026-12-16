"""Scenarie 22 (server): en degraderet flade i den agentiske gren får ÉT reparationskald.

Kører den rigtige runtime; kun provideren er erstattet.
"""
import json

import pytest

from core.services import visible_followup as vf, visible_runs as vr
from core.services.flade_stream_gate import _DEGRADERET, FladeReleaseGate
from core.services.visible_followup_events import FollowupDelta, FollowupDone, FollowupFailed
from core.services.visible_model_types import (
    VisibleModelDelta, VisibleModelResult, VisibleModelStreamDone, VisibleModelToolCalls,
)
from tests.test_visible_delivery_runtime import parse, runtime  # noqa: F401  (fixture)

RAEKKER = '"columns":["Navn","Antal"],"rows":[["a","1"],["b","2"]]'
UDEN_TYPE = '```jarvis-ui\n{"title":"Tal",' + RAEKKER + '}\n```'
GYLDIG = '```jarvis-ui\n{"type":"table","title":"Tal",' + RAEKKER + '}\n```'


async def _koer(monkeypatch, *, svar: str, reparation):
    reparationer = []

    def first_pass(**kw):
        yield VisibleModelDelta('Kigger.')
        yield VisibleModelToolCalls([{'id': 'a', 'type': 'function',
            'function': {'name': 'read_file', 'arguments': '{"path":"x"}'}}])
        yield VisibleModelStreamDone(VisibleModelResult('Kigger.', 10, 5, 0))

    def followup(**kw):
        if kw.get('trailing_messages') and 'Ret KUN de defekte blokke' in kw['trailing_messages'][0]['content']:
            reparationer.append(kw['trailing_messages'][0]['content'])
            if reparation is None:
                yield FollowupFailed(round_index=0, error='nede', summary='nede')
                return
            yield FollowupDelta(reparation)
            yield FollowupDone(reparation)
            return
        yield FollowupDelta(svar)
        yield FollowupDone(svar)

    monkeypatch.setattr(vr, 'stream_visible_model', first_pass)
    monkeypatch.setattr(vf, 'stream_visible_followup', followup)
    run = vr.VisibleRun(run_id='r-repair', session_id='s-repair', lane='primary',
                        provider='deepseek', model='visible-model', user_message='task')
    frames = [parse(f) async for f in vr._stream_visible_run(run)]
    return frames, reparationer


def _tekstblokke(persisted):
    return [b for b in persisted[-1][1]['blocks'] if b.get('type') == 'text']


@pytest.mark.asyncio
async def test_tabel_uden_type_repareres_med_et_kald(runtime, monkeypatch):
    frames, reparationer = await _koer(monkeypatch, svar=f'Her er tallene.\n{UDEN_TYPE}\nSlut.',
                                       reparation=GYLDIG)
    assert len(reparationer) == 1
    # Fejlteksten, den rå blok og skemaet når frem til modellen.
    assert "mangler 'type'" in reparationer[0] and '"title":"Tal"' in reparationer[0]
    assert 'table {title?, columns' in reparationer[0]
    tekst, blokke = runtime[-1][0], _tekstblokke(runtime)
    assert '"type":"table"' in tekst.replace(' ', '') and _DEGRADERET not in tekst
    samlet = ''.join(b['text'] for b in blokke)
    assert samlet.count('```jarvis-ui') == 1 and _DEGRADERET not in samlet
    assert 'Her er tallene.' in samlet and 'Slut.' in samlet
    # Ingen ekstra svarblok og ingen sekundær svargrænse.
    assert len(blokke) == 2
    assert len([b for b in blokke if b.get('delivery') == 'terminal']) == 1
    rettelser = [d for k, d in frames if k == 'scan_correction']
    assert rettelser and rettelser[-1]['corrected'] == blokke[-1]['text']
    assert rettelser[-1]['replacements'] == [
        {'index': 1, 'corrected': blokke[-1]['text']},
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize('reparation', [None, UDEN_TYPE, 'jeg kan ikke'])
async def test_fejlet_reparation_beholder_markoeren_uden_nyt_forsoeg(runtime, monkeypatch, reparation):
    frames, reparationer = await _koer(monkeypatch, svar=f'Her.\n{UDEN_TYPE}\nSlut.',
                                       reparation=reparation)
    assert len(reparationer) == 1
    samlet = ''.join(b['text'] for b in _tekstblokke(runtime))
    assert _DEGRADERET in samlet and '```jarvis-ui' not in samlet and 'Slut.' in samlet
    assert not [d for k, d in frames if k == 'scan_correction' and '```jarvis-ui' in d['corrected']]


@pytest.mark.asyncio
async def test_to_brudte_blokke_giver_stadig_kun_et_kald(runtime, monkeypatch):
    anden = GYLDIG.replace('"Tal"', '"Mere"')
    _, reparationer = await _koer(
        monkeypatch, svar=f'A.\n{UDEN_TYPE}\nB.\n{UDEN_TYPE.replace("Tal", "Mere")}\nC.',
        reparation=f'{GYLDIG}\n\n{anden}')
    assert len(reparationer) == 1
    samlet = ''.join(b['text'] for b in _tekstblokke(runtime))
    assert _DEGRADERET not in samlet
    assert samlet.index('"Tal"') < samlet.index('B.') < samlet.index('"Mere"') < samlet.index('C.')


@pytest.mark.asyncio
async def test_gyldig_flade_udloeser_intet_kald(runtime, monkeypatch):
    _, reparationer = await _koer(monkeypatch, svar=f'Her.\n{GYLDIG}', reparation=GYLDIG)
    assert reparationer == []


def test_gaten_gemmer_raa_blok_og_validatorfejl():
    poster = []
    gate = FladeReleaseGate(run_id='r', fail_closed=True, fejlsink=poster)
    assert gate.feed(UDEN_TYPE) == _DEGRADERET
    assert poster[0].blok == UDEN_TYPE and "mangler 'type'" in poster[0].fejl
    # En afbrudt blok giver en tom post, så markørnummereringen holder.
    gate.feed('\n```jarvis-ui\n{"type":')
    gate.flush()
    assert len(poster) == 2 and poster[1].blok == ''


def test_tekst_rettelser_peger_paa_alle_aendrede_tekstblokke():
    from core.services.flade_runde_repair import _tekst_rettelser

    foer = [
        {"type": "text", "text": f"A {_DEGRADERET}"},
        {"type": "tool_use", "id": "t"},
        {"type": "text", "text": f"B {_DEGRADERET}"},
    ]
    efter = [
        {"type": "text", "text": f"A {GYLDIG}"},
        {"type": "tool_use", "id": "t"},
        {"type": "text", "text": f"B {GYLDIG}"},
    ]
    assert _tekst_rettelser(foer, efter) == [
        {"index": 0, "corrected": f"A {GYLDIG}"},
        {"index": 2, "corrected": f"B {GYLDIG}"},
    ]


@pytest.mark.asyncio
async def test_degraderet_flade_i_terminal_levering_repareres_paa_stedet(monkeypatch):
    """Når svaret kommer fra det separate leveringskald, ligger markøren i ``delivery_text``."""
    from types import SimpleNamespace

    from core.services.flade_runde_repair import reparer_degraderede
    from core.services.visible_turn_accumulator import TurnAccumulator

    turn = TurnAccumulator(content_protocol=True)
    turn.add_text('Arbejde.')
    gate = FladeReleaseGate(run_id='r', fail_closed=True, fejlsink=turn.flade_fejl_levering)
    turn.delivery_text = gate.feed(f'Svar.\n{UDEN_TYPE}\nSlut.') + gate.flush()
    turn.delivery_status = 'completed'
    monkeypatch.setattr(vf, 'stream_visible_followup', lambda **kw: iter([FollowupDelta(GYLDIG)]))
    run = SimpleNamespace(run_id='r', session_id='s')
    frames = [parse(f) async for f in reparer_degraderede(
        run, turn=turn, controller=SimpleNamespace(is_cancelled=lambda: False),
        base_messages=[], provider='deepseek', model='m')]
    assert '"type":"table"' in turn.delivery_text.replace(' ', '')
    assert _DEGRADERET not in turn.delivery_text and turn.delivery_text.endswith('Slut.')
    blokke = turn.build_blocks('')
    assert [b['text'] for b in blokke] == ['Arbejde.', turn.delivery_text]
    assert [(k, d['corrected']) for k, d in frames] == [('scan_correction', turn.delivery_text)]
    assert [d['replacements'] for k, d in frames if k == 'scan_correction'] == [[
        {'index': 1, 'corrected': turn.delivery_text},
    ]]
