"""Enhedstests for producenten bag rutine create/edit-succeskortet.

Acceptrække 01/03/04 dækkes ende-til-ende gennem produktionskæden i
``tests/test_intelligent_ui_lukning_d1_outcome.py``. Denne fil måler modulet
selv: ``build_result`` (fail-closed enum-konvolut) og ``present_routine_change``
(read-back via RoutineService).
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from core.services.routine_change_card import TOOL, build_result, present_routine_change


def _view(**over):
    base = dict(routine_id='r-1', name='Morgenrutine', status='active', version=3)
    base.update(over)
    return SimpleNamespace(**base)


def test_build_result_requires_a_named_view():
    assert build_result(None) == {'status': 'error'}
    assert build_result(_view(name='')) == {'status': 'error'}
    assert build_result(_view(name='   ')) == {'status': 'error'}
    assert build_result(SimpleNamespace(status='active')) == {'status': 'error'}


def test_build_result_ok_without_readback_is_reported_not_verified():
    assert build_result(_view()) == {
        'status': 'ok', 'name': 'Morgenrutine', 'outcome': 'ok', 'verified': False,
    }


def test_build_result_draft_is_pending():
    assert build_result(_view(status='draft'))['outcome'] == 'pending'


def test_build_result_verified_only_when_readback_matches():
    res = build_result(_view(), readback=_view())
    assert res['verified'] is True and res['outcome'] == 'ok'


def test_build_result_mismatch_becomes_partial():
    res = build_result(_view(), readback=_view(version=99))
    assert res == {'status': 'ok', 'name': 'Morgenrutine', 'outcome': 'partial', 'verified': False}


def test_build_result_pending_mismatch_stays_pending():
    res = build_result(_view(status='draft'), readback=_view(status='draft', version=99))
    assert res['outcome'] == 'pending' and res['verified'] is False


def test_build_result_readback_not_attempted_is_never_verified():
    res = build_result(_view(), readback=_view(), read_back_attempted=False)
    assert res['verified'] is False


def test_build_result_collapses_whitespace_and_caps_name():
    res = build_result(_view(name='  Morgen\n  rutine  ' + 'x' * 300))
    assert len(res['name']) == 160
    assert '\n' not in res['name'] and '  ' not in res['name']


def test_present_routine_change_records_the_card_and_returns_result(monkeypatch):
    import core.services.registered_tool_cards as rtc

    calls = []
    monkeypatch.setattr(rtc, 'remember_native', lambda tool, res: calls.append((tool, res)))
    res = present_routine_change(_view())
    assert res == {'status': 'ok', 'name': 'Morgenrutine', 'outcome': 'ok', 'verified': False}
    assert calls == [(TOOL, res)]


def test_present_routine_change_survives_a_failing_card_store(monkeypatch):
    import core.services.registered_tool_cards as rtc

    def boom(tool, res):
        raise RuntimeError('kortlager nede')

    monkeypatch.setattr(rtc, 'remember_native', boom)
    assert present_routine_change(_view())['status'] == 'ok'


def test_present_routine_change_reads_back_when_actor_is_given(monkeypatch):
    import core.services.registered_tool_cards as rtc
    import core.services.routine_service as routine_service

    monkeypatch.setattr(rtc, 'remember_native', lambda tool, res: None)

    class Svc:
        def __init__(self, actor): pass
        def get(self, rid): return _view()

    monkeypatch.setattr(routine_service, 'RoutineService', Svc)
    assert present_routine_change(_view(), actor=object())['verified'] is True


def test_present_routine_change_readback_failure_stays_reported(monkeypatch):
    import core.services.registered_tool_cards as rtc
    import core.services.routine_service as routine_service

    monkeypatch.setattr(rtc, 'remember_native', lambda tool, res: None)

    class Svc:
        def __init__(self, actor): pass
        def get(self, rid): raise RuntimeError('db nede')

    monkeypatch.setattr(routine_service, 'RoutineService', Svc)
    res = present_routine_change(_view(), actor=object())
    assert res['verified'] is False and res['outcome'] == 'ok'


@pytest.mark.parametrize('view', [None, _view(name='')], ids=['none', 'tomt-navn'])
def test_present_routine_change_never_records_an_error_card(monkeypatch, view):
    import core.services.registered_tool_cards as rtc

    calls = []
    monkeypatch.setattr(rtc, 'remember_native', lambda tool, res: calls.append((tool, res)))
    assert present_routine_change(view) == {'status': 'error'}
    assert calls and calls[0][1] == {'status': 'error'}
