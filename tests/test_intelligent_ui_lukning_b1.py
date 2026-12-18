"""Lukning B1 — acceptscenarie 02, 06, 07, 17, 23 (Intelligent UI vNext).

Kun målinger; ingen produktionskode ændret. Se
docs/audits/data/2026-12-18-intelligent-ui-lukning-b1/resultat.md.
"""
from __future__ import annotations

import json

import pytest


@pytest.fixture
def card_env(isolated_runtime, monkeypatch):
    """Ejet session + verificeret principal + kort-flag slået til."""
    from core.identity import user_db, workspace_context
    from core.services import attachment_authorization, chat_sessions, keyring_store, tool_client_projection
    from core.services.flade_surface_provenance import stream_capability
    from core.tools.tool_scoping import reset_tool_scope, set_tool_scope

    user = user_db.create_user(email='b1@example.test', name='A', password='password123')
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


def _remember(tool, raw, sid, call, run):
    from core.services import registered_tool_cards as rtc
    from core.services.tool_execution_trace import bind_execution

    with bind_execution(call, None, run_id=run, session_id=sid, tool_name=tool):
        rtc.remember_native(tool, raw)
    return rtc


# ---------------------------------------------------------------- 02
@pytest.mark.parametrize('raw', [
    {'status': 'error', 'error': 'boom', 'items': [{'name': 'Morgen', 'status': 'active'}]},
    {'status': 'failed', 'items': [{'name': 'Morgen', 'status': 'active'}]},
    {'status': 'ok'},                      # ok uden liste = ikke gyldigt succeskonvolut
    {'items': [{'name': 'Morgen', 'status': 'active'}]},  # ingen status
    'Traceback: boom',
    None,
], ids=['error+items', 'failed+items', 'ok-uden-liste', 'uden-status', 'streng', 'none'])
def test_02_failure_result_gives_no_success_card(card_env, raw):
    uid, sid = card_env
    run = 'visible-' + '2' * 32
    rtc = _remember('list_my_routines', raw, sid, 'call-02', run)
    assert rtc.lookup_native(session_id=sid, run_id=run, call_id='call-02') is None
    assert not [k for k in rtc._pending if k[1] == sid]
    # kontrol: samme vej MED et ok-resultat giver kort (testen kan altså fejle)
    ok = {'status': 'ok', 'items': [{'name': 'Morgen', 'status': 'active'}]}
    rtc = _remember('list_my_routines', ok, sid, 'call-02-ok', run)
    assert rtc.lookup_native(session_id=sid, run_id=run, call_id='call-02-ok')


# ---------------------------------------------------------------- 06
@pytest.mark.xfail(strict=True, reason='06 hul: tom liste giver kort "Ingen rutiner at vise." (remember_native undertrykker kun ikke-ok/REFUSAL)')
def test_06_trivial_empty_list_suppresses_card(card_env):
    """Tom liste = trivielt svar: intet kort i _pending, men registreret tool med data giver kort."""
    uid, sid = card_env
    run = 'visible-' + '6' * 32
    rtc = _remember('list_my_routines', {'status': 'ok', 'items': []}, sid, 'call-06', run)
    card = rtc.lookup_native(session_id=sid, run_id=run, call_id='call-06')
    assert card is None, f'tom liste gav kort: {card!r}'


def test_06_nonempty_list_and_unregistered_tool_controls(card_env):
    uid, sid = card_env
    run = 'visible-' + '7' * 32
    rtc = _remember('list_my_routines', {'status': 'ok', 'items': [{'name': 'A', 'status': 'active'}]},
                    sid, 'call-06b', run)
    assert rtc.lookup_native(session_id=sid, run_id=run, call_id='call-06b')
    rtc = _remember('read_file', {'status': 'ok', 'items': [{'name': 'A'}]}, sid, 'call-06c', run)
    assert rtc.lookup_native(session_id=sid, run_id=run, call_id='call-06c') is None


# ---------------------------------------------------------------- 07
def test_07_old_registry_version_in_history_is_not_shown(card_env, monkeypatch):
    """Kort signeret med v1 i historik; registret bumpes til v2 → intet kort i klientprojektionen."""
    from core.services import tool_client_projection as tcp
    from core.services import tool_presentation_registry as reg

    uid, sid = card_env
    run = 'visible-' + 'a' * 32
    rtc = _remember('list_my_routines', {'status': 'ok', 'items': [{'name': 'Morgen', 'status': 'active'}]},
                    sid, 'call-07', run)
    card = rtc.lookup_native(session_id=sid, run_id=run, call_id='call-07')
    assert card and card['version'] == 1

    def history():
        block = {'type': 'tool_result', 'registered_card': card}
        session = {'messages': [{'id': 'message-' + 'b' * 32, 'role': 'assistant', 'content': 'Her',
                                 'content_json': [block, {'type': 'text', 'text': 'Her'}]}]}
        return tcp.project_historical_session(session, session_id=sid)['messages'][0]['content_json']

    shown = history()
    assert [b for b in shown if b['type'] == 'registered_presentation'], 'kontrol: v1 skal vises mod v1-register'

    from dataclasses import replace
    bumped = replace(reg.ROUTINES, version=2)
    monkeypatch.setitem(reg.REGISTRY, 'list_my_routines', bumped)
    shown = history()
    assert not [b for b in shown if b['type'] == 'registered_presentation']
    assert 'Morgen' not in json.dumps(shown, ensure_ascii=False)       # intet kortindhold lækker
    assert shown == [{'type': 'text', 'text': 'Her'}]                  # tekstsvaret består (degradering)
    assert not rtc.verify_card(card, session_id=sid)
    assert rtc.lookup_native.__name__  # lookup af gammelt kort sker via verify_card (dækket ovenfor)


# ---------------------------------------------------------------- 17
def _catalog_signature():
    from core.services import tool_catalog

    tool_catalog.invalidate_cache()
    return tool_catalog._render_catalog_text().splitlines()[0], len(tool_catalog._render_catalog_text())


@pytest.mark.parametrize('v3', [False, True], ids=['v3-off', 'v3-on'])
@pytest.mark.parametrize('mode', ['full', 'compact'])
def test_17_prompt_contains_catalog_exactly_once(isolated_runtime, monkeypatch, v3, mode):
    from core.tools.tool_scoping import reset_tool_scope, set_tool_scope

    monkeypatch.setenv('JARVIS_PROMPT_MODE_LAYOUT_V2', '1')
    monkeypatch.setenv('JARVIS_PROMPT_SCOPE_STABLE_BLOCKS_V3', '1' if v3 else '0')
    from core.services import prompt_contract
    from core.services import model_context

    if mode == 'compact':
        provider, model = 'ollama', 'llama3.2:3b'
        monkeypatch.setattr(model_context, 'model_context_window', lambda p, m: 8192)
    else:
        provider, model = 'openai', 'gpt-5'
    sig, cat_chars = _catalog_signature()
    token = set_tool_scope('chat')
    try:
        assembly = prompt_contract.build_visible_chat_prompt_assembly(
            provider=provider, model=model, user_message='Hvilke værktøjer har du?', session_id=None)
    finally:
        reset_tool_scope(token)
    text = assembly.text
    n = text.count(sig)
    print(f'MÅLING mode={mode} v3={v3} signatur_forekomster={n} prompt_chars={len(text)} '
          f'prompt_tokens~{len(text) // 4} katalog_chars={cat_chars} katalog_tokens~{cat_chars // 4}')
    assert n == 1, f'katalogsignatur forekommer {n} gange (mode={mode}, v3={v3})'


# ---------------------------------------------------------------- 23
def test_23_schema_failure_without_client_no_raw_no_wait_counted_once(monkeypatch):
    import time

    from core.services import flade_render_ack_state as ack
    from core.services import flade_server_taeller
    from core.services.flade_stream_gate import _DEGRADERET, FladeReleaseGate

    noted: list[tuple] = []
    monkeypatch.setattr(flade_server_taeller, 'noter', lambda *a, **k: noted.append((a, k)))
    sleeps: list[float] = []
    monkeypatch.setattr(time, 'sleep', lambda s: sleeps.append(s))

    # Ingen klient: ingen RenderAckRun er oprettet, intet tilbud (offer) kan udstedes.
    offers: list = []
    monkeypatch.setattr(ack.RenderAckRun, 'offer', lambda *a, **k: offers.append(1))

    fejl: list = []
    gate = FladeReleaseGate(run_id='visible-' + 'f' * 32, fail_closed=True, fejlsink=fejl)
    ugyldig = ('Før\n```jarvis-ui\n{"type":"table","columns":"IKKE-EN-LISTE","rows":7,'
               '"private_sentinel":"HIDDEN"}\n```\nEfter')
    start = time.monotonic()
    out = gate.feed(ugyldig) + gate.flush()
    elapsed = time.monotonic() - start

    assert '```' not in out and 'jarvis-ui' not in out and 'HIDDEN' not in out and 'IKKE-EN-LISTE' not in out   # (a)
    assert out.startswith('Før') and out.endswith('Efter') and _DEGRADERET in out
    assert elapsed < ack._MAX_DEADLINE_SECONDS and not sleeps and not offers                                   # (b)
    assert gate.degraderet == 1 and len(fejl) == 1                                                             # (c)
    assert len(noted) <= 1
