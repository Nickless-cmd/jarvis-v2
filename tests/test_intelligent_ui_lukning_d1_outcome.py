"""Lukning D1 — acceptscenarie 01, 03, 04, 06, 07, 12 (Intelligent UI vNext).

Alle tests går gennem produktionsvejen: producent → remember_native → lookup_native →
verify_card → tool_client_projection.project_historical_session (samme kæde som SSE/historik).
"""
from __future__ import annotations

import json
from dataclasses import replace
from types import SimpleNamespace

import pytest


@pytest.fixture
def card_env(isolated_runtime, monkeypatch):
    from core.identity import user_db, workspace_context
    from core.services import attachment_authorization, chat_sessions, keyring_store, tool_client_projection
    from core.services.flade_surface_provenance import stream_capability
    from core.tools.tool_scoping import reset_tool_scope, set_tool_scope

    user = user_db.create_user(email='d1@example.test', name='A', password='password123')
    uid = user['user_id']
    monkeypatch.setattr(attachment_authorization, 'current_verified_principal', lambda: uid)
    monkeypatch.setattr(keyring_store, 'read_existing_headless_user_key', lambda *a, **k: b'k' * 32)
    monkeypatch.setattr(tool_client_projection, '_enabled', lambda: True)
    ctx = workspace_context.set_context(workspace_name=user['workspace'], user_id=uid, role='owner')
    scope = set_tool_scope('chat')
    cap = stream_capability.set(object())
    try:
        sid = chat_sessions.create_chat_session()['id']
        workspace_context.set_session_id(sid)
        yield uid, sid
    finally:
        stream_capability.reset(cap)
        reset_tool_scope(scope)
        workspace_context.reset_context(ctx)


def _run(char):
    return 'visible-' + char * 32


def _remember(tool, raw, sid, call, run):
    from core.services import registered_tool_cards as rtc
    from core.services.tool_execution_trace import bind_execution

    with bind_execution(call, None, run_id=run, session_id=sid, tool_name=tool):
        rtc.remember_native(tool, raw)
    return rtc


def _present(view, sid, call, run, actor=None):
    from core.services.routine_change_card import present_routine_change
    from core.services.tool_execution_trace import bind_execution

    with bind_execution(call, None, run_id=run, session_id=sid, tool_name='routine_change'):
        return present_routine_change(view, actor=actor)


def _view(**over):
    base = dict(routine_id='r-1', name='Morgenrutine', status='active', version=3,
                instruction=b'HEMMELIG INSTRUKTION', trigger_config={'secret': 'PRIVATE_SENTINEL'})  # pragma: allowlist secret
    base.update(over)
    return SimpleNamespace(**base)


def _history_blocks(card, sid):
    from core.services import tool_client_projection as tcp

    block = {'type': 'tool_result', 'registered_card': card}
    session = {'messages': [{'id': 'message-' + 'b' * 32, 'role': 'assistant', 'content': 'Her',
                             'content_json': [block, {'type': 'text', 'text': 'Her'}]}]}
    return tcp.project_historical_session(session, session_id=sid)['messages'][0]['content_json']


def _card(rtc, sid, run, call):
    return rtc.lookup_native(session_id=sid, run_id=run, call_id=call)


# ---------------------------------------------------------------- 01
def test_01_routine_create_edit_success_gives_safe_card_through_production_path(card_env):
    from core.services import registered_tool_cards as rtc

    uid, sid = card_env
    run = _run('1')
    result = _present(_view(), sid, 'c01', run)
    assert set(result) == {'status', 'name', 'outcome', 'verified'}          # intet andet forlader producenten
    card = _card(rtc, sid, run, 'c01')
    assert card and card['tool'] == 'routine_change' and card['text'].startswith('Morgenrutine — Udført')
    shown = _history_blocks(card, sid)
    pres = [b for b in shown if b['type'] == 'registered_presentation']
    assert pres and pres[0]['label'] == 'Rutineændring' and 'Morgenrutine' in pres[0]['result']
    dump = json.dumps(shown, ensure_ascii=False)
    assert 'HEMMELIG' not in dump and 'PRIVATE_SENTINEL' not in dump
    # sealing (samme som SSE-leveringen) virker for kortet
    assert rtc.seal_delivery(card, index=0, run_id=run)


def test_01_failure_or_missing_view_gives_no_success_card(card_env):
    from core.services import registered_tool_cards as rtc

    uid, sid = card_env
    run = _run('2')
    assert _present(None, sid, 'c01f', run) == {'status': 'error'}
    assert _card(rtc, sid, run, 'c01f') is None


# ---------------------------------------------------------------- 03
@pytest.mark.parametrize('raw,expect,absent', [
    ({'status': 'ok', 'name': 'R', 'outcome': 'pending'}, 'Afventer', 'Udført'),
    ({'status': 'ok', 'name': 'R', 'outcome': 'partial'}, 'Delvist gennemført', 'Udført'),
    ({'status': 'ok', 'name': 'R', 'outcome': 'ok'}, 'Udført', 'Afventer'),
], ids=['pending', 'partial', 'ok'])
def test_03_pending_partial_are_truthful_on_card(card_env, raw, expect, absent):
    uid, sid = card_env
    run = _run('3')
    rtc = _remember('routine_change', raw, sid, 'c03', run)
    card = _card(rtc, sid, run, 'c03')
    assert card and expect in card['text'] and absent not in card['text']
    assert expect in json.dumps(_history_blocks(card, sid), ensure_ascii=False)


@pytest.mark.parametrize('raw', [
    {'status': 'ok', 'name': 'R', 'outcome': 'failed'},
    {'status': 'ok', 'name': 'R', 'outcome': 'Succes!! alt er fint'},   # fritekst er ikke enum
    {'status': 'ok', 'name': 'R', 'outcome': {'x': 1}},
    {'status': 'error', 'name': 'R', 'outcome': 'ok'},
], ids=['failed', 'freetext', 'dict', 'error-status'])
def test_03_non_enum_or_failed_outcome_never_gets_success_card(card_env, raw):
    uid, sid = card_env
    run = _run('4')
    rtc = _remember('routine_change', raw, sid, 'c03x', run)
    assert _card(rtc, sid, run, 'c03x') is None


def test_03_producer_marks_draft_pending_and_readback_mismatch_partial(card_env, monkeypatch):
    from core.services import routine_service
    uid, sid = card_env
    assert _present(_view(status='draft'), sid, 'c03p', _run('5'))['outcome'] == 'pending'

    class Svc:
        def __init__(self, actor): pass
        def get(self, rid): return _view(version=99)          # aflæsning afviger
    monkeypatch.setattr(routine_service, 'RoutineService', Svc)
    res = _present(_view(), sid, 'c03q', _run('5'), actor=object())
    assert res['outcome'] == 'partial' and res['verified'] is False


# ---------------------------------------------------------------- 04
def test_04_verified_requires_readback_reported_otherwise(card_env, monkeypatch):
    from core.services import registered_tool_cards as rtc
    from core.services import routine_service
    uid, sid = card_env
    run = _run('6')

    class Svc:
        def __init__(self, actor): pass
        def get(self, rid): return _view()                    # aflæsning matcher
    monkeypatch.setattr(routine_service, 'RoutineService', Svc)
    assert _present(_view(), sid, 'c04v', run, actor=object())['verified'] is True
    verified = _card(rtc, sid, run, 'c04v')['text']
    assert 'bekræftet ved aflæsning' in verified and 'kun rapporteret' not in verified

    assert _present(_view(), sid, 'c04r', run)['verified'] is False       # ingen aflæsning
    reported = _card(rtc, sid, run, 'c04r')['text']
    assert 'kun rapporteret af værktøjet' in reported and 'bekræftet' not in reported
    assert verified != reported


@pytest.mark.parametrize('flag', ['true', 1, 'yes', None], ids=['str', 'int', 'yes', 'none'])
def test_04_only_boolean_true_counts_as_verified(card_env, flag):
    uid, sid = card_env
    run = _run('7')
    rtc = _remember('routine_change', {'status': 'ok', 'name': 'R', 'outcome': 'ok', 'verified': flag},
                    sid, 'c04f', run)
    assert 'kun rapporteret' in _card(rtc, sid, run, 'c04f')['text']


# ---------------------------------------------------------------- 06
def test_06_empty_list_suppresses_card_but_nonempty_does_not(card_env):
    uid, sid = card_env
    run = _run('8')
    for tool, key in (('list_my_routines', 'items'), ('list_side_tasks', 'side_tasks')):
        rtc = _remember(tool, {'status': 'ok', key: []}, sid, 'c06-' + tool, run)
        assert _card(rtc, sid, run, 'c06-' + tool) is None
        assert not [k for k in rtc._pending if k[1] == sid and k[3] == 'c06-' + tool]
    rtc = _remember('list_my_routines', {'status': 'ok', 'items': [{'name': 'A', 'status': 'active'}]},
                    sid, 'c06-ok', run)
    assert _card(rtc, sid, run, 'c06-ok')


def test_06_real_list_tool_with_no_routines_gives_no_card(card_env, monkeypatch):
    """Gennem det rigtige værktøj (list_routines), ikke kun remember_native."""
    from core.runtime import db_core
    from core.services import registered_tool_cards as rtc
    from core.services import routine_service
    from core.services.tool_execution_trace import bind_execution
    from core.tools.routine_readonly_tool import list_routines

    uid, sid = card_env
    db_core.set_runtime_state_value('routine_card_pilot', True)
    monkeypatch.setattr(routine_service.RoutineService, 'list', lambda self, *a: [])
    run = _run('9')
    with bind_execution('c06r', None, run_id=run, session_id=sid, tool_name='list_my_routines'):
        out = list_routines({})
    assert out == {'status': 'ok', 'items': [], 'more': False}
    assert _card(rtc, sid, run, 'c06r') is None


# ---------------------------------------------------------------- 07
def test_07_card_carries_schema_hash_and_contract_change_without_version_bump_invalidates(card_env, monkeypatch):
    from core.services import tool_presentation_registry as reg
    uid, sid = card_env
    run = _run('a')
    rtc = _remember('routine_change', {'status': 'ok', 'name': 'Morgen', 'outcome': 'ok'}, sid, 'c07', run)
    card = _card(rtc, sid, run, 'c07')
    assert card['schema'] == reg.schema_hash(reg.ROUTINE_CHANGE) and card['version'] == 1
    assert [b for b in _history_blocks(card, sid) if b['type'] == 'registered_presentation']

    # samme version, ændret kontrakt (nyt klassificeret felt) → hash afviger → kortet vises ikke
    changed = replace(reg.ROUTINE_CHANGE, fields=reg.ROUTINE_CHANGE.fields + ('extra',))
    monkeypatch.setitem(reg.REGISTRY, 'routine_change', changed)
    assert reg.schema_hash(changed) != card['schema']
    assert not rtc.verify_card(card, session_id=sid)
    shown = _history_blocks(card, sid)
    assert shown == [{'type': 'text', 'text': 'Her'}] and 'Morgen' not in json.dumps(shown)


def test_07_forged_or_missing_schema_is_rejected(card_env):
    uid, sid = card_env
    run = _run('b')
    rtc = _remember('routine_change', {'status': 'ok', 'name': 'Morgen', 'outcome': 'ok'}, sid, 'c07f', run)
    card = _card(rtc, sid, run, 'c07f')
    assert rtc.verify_card(card, session_id=sid)
    assert not rtc.verify_card({**card, 'schema': '0' * 32}, session_id=sid)
    legacy = {k: v for k, v in card.items() if k != 'schema'}
    assert not rtc.verify_card(legacy, session_id=sid)


# ---------------------------------------------------------------- 12
def test_12_item_with_unclassified_field_is_denied_others_shown(card_env):
    uid, sid = card_env
    run = _run('c')
    raw = {'status': 'ok', 'items': [
        {'name': 'Fin', 'status': 'active'},
        {'name': 'Lækker', 'status': 'active', 'instruction': 'PRIVATE_SENTINEL'},
    ]}
    rtc = _remember('list_my_routines', raw, sid, 'c12', run)
    card = _card(rtc, sid, run, 'c12')
    assert card and 'Fin' in card['text'] and 'Lækker' not in card['text'] and 'PRIVATE' not in card['text']


def test_12_all_unclassified_or_outcome_with_extra_field_gives_no_card(card_env):
    uid, sid = card_env
    run = _run('d')
    rtc = _remember('list_my_routines', {'status': 'ok', 'items': [{'name': 'X', 'status': 'active', 'x': 1}]},
                    sid, 'c12a', run)
    assert _card(rtc, sid, run, 'c12a') is None
    rtc = _remember('routine_change', {'status': 'ok', 'name': 'R', 'outcome': 'ok', 'secret': 'S'},
                    sid, 'c12b', run)
    assert _card(rtc, sid, run, 'c12b') is None
    # side_tasks er nu strict: et uklassificeret felt afviser rækken (deny by default)
    rtc = _remember('list_side_tasks', {'status': 'ok', 'side_tasks': [
        {'title': 'T', 'status': 'pending', 'owner_user_id': uid, 'notes': 'PRIVATE_NOTE'}]}, sid, 'c12c', run)
    assert _card(rtc, sid, run, 'c12c') is None
    # en ægte kilderække (alle kendte interne felter) afvises ikke og lækker ikke interne felter
    from core.services import tool_presentation_registry as reg
    row = {k: 'PRIVATE_INTERNAL' for k in reg.SIDE_TASK_INTERNAL_FIELDS}
    row.update({'title': 'T', 'status': 'pending', 'owner_user_id': uid})
    rtc = _remember('list_side_tasks', {'status': 'ok', 'side_tasks': [row]}, sid, 'c12d', run)
    card = _card(rtc, sid, run, 'c12d')
    assert card and 'PRIVATE_INTERNAL' not in card['text'] and 'T — pending' in card['text']


def test_12_ægte_flag_række_har_ingen_uklassificerede_felter(monkeypatch):
    """Drift-vagt: rækker fra produktionens `side_tasks.flag` (også intake/udsat) er fuldt klassificeret."""
    from core.services import side_tasks, tool_presentation_registry as reg
    state = []
    monkeypatch.setattr(side_tasks, 'load_json', lambda _k, _d: list(state))
    monkeypatch.setattr(side_tasks, 'save_json', lambda _k, items: state.__setitem__(slice(None), items))
    monkeypatch.setattr(side_tasks, '_book_vaekning', lambda *_a, **_k: None, raising=False)
    side_tasks.flag(title='A', prompt='p', owner_user_id='u1', autonomy_mode='inspect',
                    origin_session_id='s', parent_run_id='r', evidence='e', finding_key='k', source_run_id='sr')
    assert state and reg.unclassified_fields(reg.SIDE_TASKS, state[0]) == ()
    assert reg.unclassified_fields(reg.SIDE_TASKS, {'title': 'a', 'x_nyt': 1}) == ('x_nyt',)
    assert all(d.strict is True for d in reg.REGISTRY.values())
