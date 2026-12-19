"""Lukning d5: acceptrækkerne 55, 56, 59, 60, 61, 67 gennem PRODUKTIONSVEJEN.

Alle tests kalder de rigtige route-funktioner (flade_deferred_tool_turn, chat_approve_tool,
agents/approvals.decide) med ægte manifest, kvitteringsvagt og genvalidering mod en midlertidig DB.
Kun selve værktøjsudførelsen (_execute_chat_tool / execute_tool_force) er optaget, så
«dispatch» kan tælles. Ingen live-DB.
"""
from __future__ import annotations

import asyncio

import pytest
from fastapi import HTTPException

from tests.test_flade_lukning_b4_58_59_60 import (  # noqa: F401  (fixtures genbruges)
    EJER, _req, approvals, chat_card, surface,
)


def _body(s, **over):
    b = s.body('intent-d5', 0)
    for k, v in over.items():
        setattr(b, k, v)
    return b


def _post(s, body):
    return asyncio.run(s.route.flade_deferred_tool_turn(body, _req()))


# ── 55: gesten er scoped til mandatet (manifestets tool + argumenter + instans) ──

@pytest.mark.parametrize('over', [
    {'tool': 'bash'},
    {'tool': 'list_my_routines'},
    {'arguments': {'limit': 1000}},
    {'arguments': {'path': '/etc/passwd'}},
])
def test_55_gesture_outside_server_manifest_is_refused_without_dispatch(surface, over):
    with pytest.raises(HTTPException) as exc:
        _post(surface, _body(surface, **over))
    assert exc.value.status_code == 409
    assert surface.dispatched == []


def test_55_forged_widget_instance_is_refused_without_dispatch(surface):
    b = _body(surface)
    b.address = b.address.model_copy(update={'widgetInstanceId': 'f' * 64})
    with pytest.raises(HTTPException) as exc:
        _post(surface, b)
    assert exc.value.status_code in {400, 409}
    assert surface.dispatched == []


def test_55_scoped_gesture_dispatches_exactly_the_manifest_action(surface):
    r = _post(surface, _body(surface))
    assert r['status'] == 'delivered'
    assert [(a[0], a[1]) for a in surface.dispatched] == [('list_side_tasks', {})]


def test_55_other_principal_cannot_use_the_owners_manifest(surface, monkeypatch):
    """Samme instans-id, men en anden bruger: manifestet er bundet til sessionens ejer."""
    monkeypatch.setattr(surface.route, '_current_user_id', lambda: 'other')
    with surface.db.connect() as conn:
        conn.execute("UPDATE chat_sessions SET owner_user_id='owner' WHERE session_id='c1'")
        conn.execute("INSERT INTO users VALUES ('other','member','workspace',NULL)")
    from types import SimpleNamespace
    req = SimpleNamespace(state=SimpleNamespace(jarvis_user_id='other', jarvis_role='member',
                          jarvis_token_metadata={'status': 'verified', 'principal': 'other'}),
                          headers={'authorization': 'Bearer example'})
    try:
        r = asyncio.run(surface.route.flade_deferred_tool_turn(_body(surface), req))
    except HTTPException as exc:
        assert exc.status_code in {401, 403, 404, 409}
    else:
        assert r['status'] == 'failed'
    assert surface.dispatched == []


# ── 56: dobbeltklik = én mutation ──

def test_56_same_action_id_twice_dispatches_once_and_replays_receipt(surface):
    a = _post(surface, _body(surface))
    b = _post(surface, _body(surface))
    assert a['status'] == 'delivered' and b['status'] == 'recorded'  # genafspilning, ikke nyt kald
    assert len(surface.dispatched) == 1


def test_56_concurrent_double_click_dispatches_once(surface):
    async def both():
        return await asyncio.gather(
            surface.route.flade_deferred_tool_turn(_body(surface), _req()),
            surface.route.flade_deferred_tool_turn(_body(surface), _req()),
            return_exceptions=True)
    res = asyncio.run(both())
    assert len(surface.dispatched) == 1, 'dobbeltklik udførte mere end én mutation'
    assert any(isinstance(r, dict) and r['status'] == 'delivered' for r in res)


def test_56_second_click_with_fresh_id_same_revision_does_not_redispatch(surface):
    _post(surface, surface.body('click-1', 0))
    second = _post(surface, surface.body('click-2', 0))
    assert second['code'] == 'stale_revision'
    assert len(surface.dispatched) == 1


# ── 59: mandat trukket tilbage mellem render og klik (efter claim, før dispatch) ──

def test_59_revocation_after_claim_before_dispatch_is_denied(surface, monkeypatch):
    calls = {'n': 0}
    real = surface.route._revalidate_token

    def revoke_on_second(request, principal):
        calls['n'] += 1
        with surface.db.connect() as conn:
            conn.execute('INSERT OR REPLACE INTO runtime_state_kv VALUES (?,?)',
                         (surface.revoked_key, '["j1"]'))
        return real(request, principal)
    monkeypatch.setattr(surface.route, '_revalidate_token', revoke_on_second)
    r = _post(surface, _body(surface))
    assert r['status'] == 'failed' and r['code'] == 'component_unavailable'
    assert calls['n'] == 1 and surface.dispatched == []


# ── 60: tom principal må ikke godkende et ejet kort ──

@pytest.mark.parametrize('route_name', ['chat_approve_tool', 'chat_deny_tool'])
def test_60_unresolved_principal_rejected_401_when_auth_required(chat_card, monkeypatch, route_name):
    from apps.api.jarvis_api.routes import chat
    monkeypatch.setenv('JARVISX_AUTH_REQUIRED', '1')
    chat_card.mp.setattr(chat_card.wc, 'current_user_id', lambda: '')
    with pytest.raises(HTTPException) as exc:
        asyncio.run(getattr(chat, route_name)('card-1'))
    assert exc.value.status_code == 401
    assert chat_card.executed == []
    assert str(chat_card.vr._get_visible_approval_state('card-1').get('status')) == 'pending'


def test_60_control_auth_off_keeps_legacy_single_user_behaviour(chat_card, monkeypatch):
    from apps.api.jarvis_api.routes import chat
    monkeypatch.setenv('JARVISX_AUTH_REQUIRED', '0')
    chat_card.mp.setattr(chat_card.wc, 'current_user_id', lambda: '')
    assert asyncio.run(chat.chat_approve_tool('card-1'))['status'] == 'ok'


# ── 61: ændret nyttelast ugyldiggør godkendelsen — via de rigtige ruter ──

def test_61_agents_route_rejects_stale_digest_and_keeps_card_pending(approvals):
    from apps.api.jarvis_api.routes import agent_approvals as R
    approvals.som(EJER)
    body = R.DecisionRequest(decision='approve', digest='0' * 64, session='s1')
    with pytest.raises(HTTPException) as exc:
        asyncio.run(R.decide(approvals.r['approval_id'], body))
    assert exc.value.status_code >= 400
    assert approvals.appr.get(approval_id=approvals.r['approval_id'])['status'] == 'pending'


def test_61_chat_route_rejects_card_whose_arguments_changed_after_display(chat_card):
    from apps.api.jarvis_api.routes import chat
    from core.services import approval_runtime as AR
    from types import SimpleNamespace
    vr = chat_card.vr
    run = SimpleNamespace(run_id='r1', session_id='s1', user_id=EJER, autonomous=False)
    kort = AR.build_request(tool_name='bash', arguments={'command': 'ls'},
                            result={'status': 'approval_needed'}, run=run)
    kort['owner_user_id'] = EJER
    vr.saet_godkendelse('card-61', kort)
    delt = dict(vr.fjern_godkendelse('card-61'))
    delt['arguments'] = {'command': 'rm -rf /tmp/x'}
    vr.saet_godkendelse('card-61', delt)
    chat_card.mp.setattr(chat_card.wc, 'current_user_id', lambda: EJER)
    with pytest.raises(HTTPException) as exc:
        asyncio.run(chat.chat_approve_tool('card-61'))
    assert exc.value.status_code == 404
    assert chat_card.executed == []


# ── 67: typet fejl lander på den oprindelige flade (server-siden af bindingen) ──

@pytest.mark.parametrize('raw', [{'status': 'error', 'error': 'x'}, {'status': 'blocked'}])
def test_67_server_failure_is_typed_and_addressed_to_originating_widget(surface, monkeypatch, raw):
    monkeypatch.setattr(surface.route, '_execute_chat_tool',
                        lambda *a: (surface.dispatched.append(a) or raw, {'list_side_tasks'}))
    r = _post(surface, _body(surface))
    assert r['status'] == 'failed' and r['code'] in {'tool_failed', 'invalid_tool_result'}
    assert r['address']['widgetInstanceId'] == surface.identity
    assert r['address']['conversationId'] == 'c1' and r['address']['sourceMessageId'] == 'm1'
    assert r['retryable'] is False
    assert 'x' not in r['message'] or r['message'] == 'Handlingen kunne ikke gennemføres.'
