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
UGYLDIG_RAEKKE = ('```jarvis-ui\n{"type":"table","title":"Tal",'
                   '"columns":["Navn","Antal"],"rows":[["a"]]}\n```')
BRUDT_SYNTAX = GYLDIG.replace('[["a","1"],["b","2"]]', '[["a","1"],["b","2"]')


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
async def test_tabel_uden_type_repareres_deterministisk_uden_modelkald(runtime, monkeypatch):
    frames, reparationer = await _koer(monkeypatch, svar=f'Her er tallene.\n{UDEN_TYPE}\nSlut.',
                                       reparation=GYLDIG)
    assert reparationer == []
    tekst, blokke = runtime[-1][0], _tekstblokke(runtime)
    assert '"type":"table"' in tekst.replace(' ', '') and _DEGRADERET not in tekst
    samlet = ''.join(b['text'] for b in blokke)
    assert samlet.count('```jarvis-ui') == 1 and _DEGRADERET not in samlet
    assert 'Her er tallene.' in samlet and 'Slut.' in samlet
    # Ingen ekstra svarblok og ingen sekundær svargrænse.
    assert len(blokke) == 2
    assert len([b for b in blokke if b.get('delivery') == 'terminal']) == 1
    rettelser = [d for k, d in frames if k == 'scan_correction']
    assert rettelser and rettelser[-1]['surface_id'] and rettelser[-1]['revision'] == 1
    assert rettelser[-1]['corrected'] == GYLDIG


@pytest.mark.asyncio
@pytest.mark.parametrize('reparation', [None, UDEN_TYPE, 'jeg kan ikke'])
async def test_fejlet_reparation_beholder_markoeren_uden_nyt_forsoeg(runtime, monkeypatch, reparation):
    frames, reparationer = await _koer(monkeypatch, svar=f'Her.\n{UGYLDIG_RAEKKE}\nSlut.',
                                       reparation=reparation)
    assert len(reparationer) == 1
    samlet = ''.join(b['text'] for b in _tekstblokke(runtime))
    assert _DEGRADERET in samlet and '```jarvis-ui' not in samlet and 'Slut.' in samlet
    assert not [d for k, d in frames if k == 'scan_correction' and '```jarvis-ui' in d['corrected']]


@pytest.mark.asyncio
async def test_strukturel_syntaksreparation_bruger_hoejst_et_modelkald(runtime, monkeypatch):
    _, reparationer = await _koer(
        monkeypatch, svar=f'Her.\n{BRUDT_SYNTAX}\nSlut.', reparation=GYLDIG)
    assert len(reparationer) == 1
    samlet = ''.join(b['text'] for b in _tekstblokke(runtime))
    assert GYLDIG in samlet and _DEGRADERET not in samlet


@pytest.mark.asyncio
async def test_to_brudte_blokke_giver_stadig_kun_et_kald(runtime, monkeypatch):
    anden = GYLDIG.replace('"Tal"', '"Mere"')
    _, reparationer = await _koer(
        monkeypatch, svar=f'A.\n{UDEN_TYPE}\nB.\n{UDEN_TYPE.replace("Tal", "Mere")}\nC.',
        reparation=f'{GYLDIG}\n\n{anden}')
    assert reparationer == []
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
    assert len(frames) == 1 and frames[0][0] == 'scan_correction'
    assert frames[0][1]['surface_id'] and frames[0][1]['revision'] == 1
    assert frames[0][1]['previous'] == _DEGRADERET
    assert frames[0][1]['corrected'] == GYLDIG


def test_certificering_afviser_flyttede_eller_opdigtede_vaerdier():
    from core.services.flade_runde_repair import _certificér

    flyttet = GYLDIG.replace('[["a","1"],["b","2"]]', '[["b","2"],["a","1"]]')
    opdigtet = GYLDIG.replace('[["a","1"],["b","2"]]', '[["a","1"],["b","999"]]')
    assert _certificér(GYLDIG, [UDEN_TYPE], 'r') == [GYLDIG]
    assert _certificér(flyttet, [UDEN_TYPE], 'r') == [None]
    assert _certificér(opdigtet, [UDEN_TYPE], 'r') == [None]


def test_certificering_tillader_kun_strukturel_syntaksreparation():
    from core.services.flade_runde_repair import _certificér

    brudt = GYLDIG.replace('[["a","1"],["b","2"]]', '[["a","1"],["b","2"]')
    assert _certificér(GYLDIG, [brudt], 'r') == [GYLDIG]
    assert _certificér(GYLDIG.replace('"2"', '"3"'), [brudt], 'r') == [None]


def test_identitetsbaseret_indsaettelse_bevarer_prosa_byteidentisk():
    from core.services.flade_runde_repair import _indsaet
    from core.services.flade_stream_gate import FladeFejl

    foer = b'Prosa f\xc3\xb8r.\n'.decode() + _DEGRADERET + b'\nProsa efter.'.decode()
    start = foer.index(_DEGRADERET)
    fejl = FladeFejl(UDEN_TYPE, "mangler 'type'", 'surface-1', 1,
                     start, start + len(_DEGRADERET))
    efter = _indsaet([foer, 'senere tekst'], {fejl.surface_id: (fejl, GYLDIG)})
    assert efter == [b'Prosa f\xc3\xb8r.\n'.decode() + GYLDIG + b'\nProsa efter.'.decode(),
                     'senere tekst']
    assert efter[0][:start].encode() == foer[:start].encode()
    assert efter[0][start + len(GYLDIG):].encode() == foer[start + len(_DEGRADERET):].encode()


@pytest.mark.asyncio
async def test_repareret_ikke_sidste_blok_faar_maalrettet_live_korrektion(
    runtime, monkeypatch,
):
    from core.services import flade_render_ack_state as ack
    from core.services.visible_runs_sse_v2 import translate_to_v2

    monkeypatch.setattr(ack, 'enabled', lambda: True)

    def first_pass(**kw):
        yield VisibleModelDelta('Prosa før.\n' + UDEN_TYPE + '\nProsa efter.')
        yield VisibleModelToolCalls([{'id':'tool-1', 'type':'function',
            'function':{'name':'read_file', 'arguments':'{"path":"x"}'}}])
        yield VisibleModelStreamDone(VisibleModelResult('', 10, 5, 0))

    def followup(**kw):
        text = 'Slutsvar efter værktøjet.' if kw.get('round_index') == 903 else 'Senere syntese.'
        yield FollowupDelta(text)
        yield FollowupDone(text)

    monkeypatch.setattr(vr, 'stream_visible_model', first_pass)
    monkeypatch.setattr(vf, 'stream_visible_followup', followup)
    run = vr.VisibleRun(run_id='visible-' + 'd' * 32, session_id='s-live-repair',
                        lane='primary', provider='deepseek', model='visible-model',
                        user_message='task')
    frames = [parse(frame) async for frame in translate_to_v2(
        vr._stream_visible_run(run), run_id=run.run_id, session_id=run.session_id)]
    corrections = [d['payload'] for k, d in frames
                   if k == 'system_event' and d.get('kind') == 'scan_correction']
    assert len(corrections) == 1
    target = corrections[0]
    text_indexes = [d['index'] for k, d in frames if k == 'content_block_start'
                    and d['content_block']['type'] == 'text']
    assert target['surface_id'] and target['revision'] == 1
    assert target['block_index'] == text_indexes[0] < text_indexes[-1]
    assert target['previous'] == _DEGRADERET and target['corrected'] == GYLDIG
