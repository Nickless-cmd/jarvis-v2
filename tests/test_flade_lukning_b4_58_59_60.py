"""Lukning af B-scenarier 58, 59, 60 (Intelligent UI vNext, acceptmatrix).

58 stale action revision rejected
59 revoked mandate between render and click denied
60 AI delegation not owner approval

Kun målrettede tests mod en midlertidig DB. Ingen produktionskode ændres.
`_revalidate_authority` er her IKKE stubbet (det er den i test_flade_action_manifest.py):
pointen med 59 er at bevise den rigtige genvalidering mellem render (resolve) og klik.
"""
from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace

import pytest
from fastapi import HTTPException


def _req(role='owner', principal='owner'):
    r = SimpleNamespace(state=SimpleNamespace(
        jarvis_user_id=principal, jarvis_role=role,
        jarvis_token_metadata={'status': 'verified', 'principal': principal}))
    r.headers = {'authorization': 'Bearer example'}
    return r


@pytest.fixture
def surface(tmp_path, monkeypatch):
    """Ægte genvalidering (users + runtime_state_kv + session-ejer), syntetisk token."""
    from apps.api.jarvis_api.routes import flade_deferred_turn as route
    from core.identity import user_db
    from core.runtime import db, db_core, jarvisx_auth
    from core.services import flade_action_manifest as manifest
    from core.services import flade_action_receipt as receipts
    from core.services import routine_migration

    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-manifest-test-key-' * 3)
    monkeypatch.setattr(db_core, 'DB_PATH', tmp_path / 'b4.db')
    monkeypatch.setattr(manifest, 'enabled', lambda: True)
    monkeypatch.setattr(db, 'get_user_row', lambda uid: {'user_id': uid})
    monkeypatch.setattr(routine_migration, 'resolve_canonical_identity', lambda uid: uid)
    monkeypatch.setattr(jarvisx_auth, 'verify_token',
                        lambda _t: {'sub': 'owner', 'role': 'owner', 'jti': 'j1'})
    monkeypatch.setattr(route, '_current_user_id', lambda: 'owner')
    monkeypatch.setattr(route, '_current_workspace', lambda: 'workspace')
    monkeypatch.setattr(route, '_kraev_adgang', lambda _: None)
    dispatched: list = []
    monkeypatch.setattr(route, '_execute_chat_tool',
                        lambda *a: (dispatched.append(a) or {'status': 'ok', 'side_tasks': []},
                                    {'list_side_tasks'}))
    with db_core.connect() as conn:
        conn.execute('CREATE TABLE users (user_id TEXT PRIMARY KEY, role TEXT, workspace TEXT, deleted_at TEXT)')
        conn.execute("INSERT INTO users VALUES ('owner','owner','workspace',NULL)")
        conn.execute('CREATE TABLE runtime_state_kv (key TEXT PRIMARY KEY, value_json TEXT)')
        conn.execute('CREATE TABLE chat_sessions (session_id TEXT PRIMARY KEY, owner_user_id TEXT)')
        conn.execute('CREATE TABLE chat_messages (message_id TEXT PRIMARY KEY, session_id TEXT, role TEXT, content TEXT, user_id TEXT, workspace_name TEXT)')
        conn.execute("INSERT INTO chat_sessions VALUES ('c1','owner')")
        content = '```jarvis-ui\n' + json.dumps({'type': 'tool', 'tool': 'list_side_tasks', 'arguments': {}, 'label': 'Vis'}) + '\n```'
        conn.execute("INSERT INTO chat_messages VALUES ('m1','c1','assistant',?,'owner','workspace')", (content,))
    receipts.migrate()
    # RENDER: serveren udsteder handlingsidentiteten mens mandatet er gyldigt.
    identity = manifest.resolve(_req(), 'workspace', 'c1', 'm1')['id']

    def body(key='intent', revision=0):
        return route.DeferredToolTurnBody(actionId=key, address={
            'conversationId': 'c1', 'sourceMessageId': 'm1', 'widgetInstanceId': identity,
            'contentRevision': revision}, tool='list_side_tasks', arguments={})

    def click(key='intent', revision=0):
        return asyncio.run(route.flade_deferred_tool_turn(body(key, revision), _req()))

    return SimpleNamespace(db=db_core, click=click, dispatched=dispatched, identity=identity,
                           revoked_key=user_db._REVOKED_KEY, route=route, body=body)


# ───────────────────────── 58 ─────────────────────────

def test_58_stale_revision_rejected_without_dispatch_and_names_current_revision_on_same_surface(surface):
    """Kriterium 58: en handling mod en forældet revision afvises, udfører intet, og svaret
    peger på SAMME flade (samme instans-id) med den aktuelle revision, så UI kan opdatere."""
    first = surface.click('intent-one', 0)
    assert first['status'] == 'delivered' and first['address']['contentRevision'] == 1
    assert len(surface.dispatched) == 1
    stale = surface.click('intent-two', 0)  # klienten viser stadig revision 0
    assert (stale['status'], stale['code'], stale['retryable']) == ('failed', 'stale_revision', False)
    assert stale['address']['contentRevision'] == 1
    assert stale['address']['widgetInstanceId'] == surface.identity
    assert 'forældet' in stale['message']
    assert len(surface.dispatched) == 1, 'forældet revision blev udført'


def test_58_future_revision_is_also_rejected(surface):
    r = surface.click('intent-future', 9)
    assert r['code'] == 'stale_revision' and r['address']['contentRevision'] == 0
    assert surface.dispatched == []


def test_58_content_changed_after_render_is_rejected_before_dispatch(surface):
    with surface.db.connect() as conn:
        conn.execute("UPDATE chat_messages SET content = content || ' ' WHERE message_id='m1'")
    with pytest.raises(HTTPException) as exc:
        surface.click('intent-changed')
    assert exc.value.status_code == 409
    assert surface.dispatched == []


# ───────────────────────── 59 ─────────────────────────

def _revoke_jti(s):
    with s.db.connect() as conn:
        conn.execute('INSERT OR REPLACE INTO runtime_state_kv VALUES (?,?)', (s.revoked_key, '["j1"]'))


def _downgrade_role(s):
    with s.db.connect() as conn:
        conn.execute("UPDATE users SET role='member' WHERE user_id='owner'")


def _delete_account(s):
    with s.db.connect() as conn:
        conn.execute("UPDATE users SET deleted_at='2026-12-18T00:00:00Z' WHERE user_id='owner'")


def _move_workspace(s):
    with s.db.connect() as conn:
        conn.execute("UPDATE users SET workspace='other' WHERE user_id='owner'")


def _transfer_session(s):
    with s.db.connect() as conn:
        conn.execute("UPDATE chat_sessions SET owner_user_id='other' WHERE session_id='c1'")


@pytest.mark.parametrize('withdraw', [_revoke_jti, _downgrade_role, _delete_account, _move_workspace, _transfer_session],
                         ids=lambda f: f.__name__.strip('_'))
def test_59_mandate_withdrawn_between_render_and_click_is_denied_without_dispatch(surface, withdraw):
    """Kriterium 59: mandatet (token-jti, ejer-rolle, konto, workspace, session-ejerskab) er
    gyldigt ved render og trækkes tilbage FØR klik; klikket afvises og intet kaldes."""
    withdraw(surface)
    try:
        result = surface.click('intent-after-withdrawal')
    except HTTPException as exc:
        assert exc.status_code in {403, 409}
    else:
        assert result['status'] == 'failed' and result['code'] == 'component_unavailable'
    assert surface.dispatched == [], 'handling udført trods tilbagekaldt mandat'


def test_59_control_unrevoked_mandate_delivers(surface):
    """Negativ kontrol: uden tilbagekaldelse leveres klikket (testen kan altså fejle)."""
    assert surface.click('intent-ok')['status'] == 'delivered'
    assert len(surface.dispatched) == 1


# ───────────────────────── 60 ─────────────────────────

EJER = 'bjorn'


@pytest.fixture
def approvals(isolated_runtime, monkeypatch):
    import core.identity.workspace_context as wc
    import core.runtime.db_agent_approvals as appr
    import core.runtime.db_agent_contract as c
    import core.services.agent_contract_service as svc
    from core.runtime.db_agent_runtime import create_agent_registry_entry

    monkeypatch.setattr('core.identity.owner_resolver.owner_user_id', lambda: 'platform-ejer')
    monkeypatch.setattr(svc, '_run_in_background', lambda fn: None)

    def som(uid):
        monkeypatch.setattr(wc, 'current_user_id', lambda: uid)

    create_agent_registry_entry(agent_id='a1', role='executor', goal='g')
    c.bind_agent_owner(agent_id='a1', owner_user_id=EJER, owner_session_id='s1')
    acc = c.accept_assignment(agent_id='a1', owner_user_id=EJER, origin_session_id='s1', goal='g',
                              parent_agent_id='jarvis', parent_run_id='pr')
    r = appr.request(owner_user_id=EJER, origin_session_id='s1', assignment_id=acc['assignment_id'],
                     tool_name='bash', arguments={'command': 'ls'})
    return SimpleNamespace(appr=appr, r=r, som=som)


@pytest.mark.parametrize('principal', ['agent:a1', 'a1', 'jarvis', 'delegate:a1>a2'])
def test_60_agent_or_delegated_principal_cannot_decide_owner_approval_via_route(approvals, principal):
    """Kriterium 60 (route-niveau): /agents/approvals/{id}/decision med agent-/delegeret principal
    afvises 403 og kortet forbliver pending - uanset at ruten selv sætter actor_kind=human."""
    from apps.api.jarvis_api.routes import agent_approvals as R
    approvals.som(principal)
    for decision in ('approve', 'deny'):
        body = R.DecisionRequest(decision=decision, digest=approvals.r['args_digest'], session='s1')
        with pytest.raises(HTTPException) as exc:
            asyncio.run(R.decide(approvals.r['approval_id'], body))
        assert exc.value.status_code == 403
    assert approvals.appr.get(approval_id=approvals.r['approval_id'])['status'] == 'pending'


def test_60_control_owner_can_decide(approvals):
    from apps.api.jarvis_api.routes import agent_approvals as R
    approvals.som(EJER)
    body = R.DecisionRequest(decision='approve', digest=approvals.r['args_digest'], session='s1')
    asyncio.run(R.decide(approvals.r['approval_id'], body))
    assert approvals.appr.get(approval_id=approvals.r['approval_id'])['status'] == 'approved'


@pytest.fixture
def chat_card(isolated_runtime, monkeypatch):
    import core.identity.workspace_context as wc
    import core.services.visible_runs as vr
    from datetime import UTC, datetime
    from core.tools import simple_tools

    executed: list = []
    monkeypatch.setattr(simple_tools, 'execute_tool_force',
                        lambda name, args, **kw: executed.append((name, kw)) or {'status': 'ok'})
    monkeypatch.setattr(simple_tools, 'format_tool_result_for_model', lambda *_: 'ok')
    monkeypatch.setattr(vr, 'append_chat_message', lambda **kw: {'id': 'm'})
    monkeypatch.setattr('core.services.tool_client_projection._enabled', lambda: False)
    vr._set_visible_approval_state('card-1', {
        'approval_id': 'card-1', 'status': 'pending', 'tool_name': 'bash',
        'arguments': {'command': 'ls'}, 'run_id': 'r1', 'session_id': 's1',
        'owner_user_id': EJER, 'created_at': datetime.now(UTC).isoformat()})
    vr.saet_godkendelse('card-1', {'approval_id': 'card-1', 'status': 'pending', 'tool_name': 'bash',
        'arguments': {'command': 'ls'}, 'run_id': 'r1', 'session_id': 's1',
        'owner_user_id': EJER, 'created_at': datetime.now(UTC).isoformat()})
    return SimpleNamespace(executed=executed, wc=wc, vr=vr, mp=monkeypatch)


@pytest.mark.parametrize('principal', ['agent:a1', 'jarvis', 'delegate:a1>a2'])
def test_60_chat_approval_card_cannot_be_approved_by_agent_principal(chat_card, principal):
    """Kriterium 60 (UI-kortet): /chat/approvals/{id}/approve med anden principal end kortets ejer
    afvises, værktøjet køres ikke og kortet er ikke forbrugt."""
    from apps.api.jarvis_api.routes import chat
    chat_card.mp.setattr(chat_card.wc, 'current_user_id', lambda: principal)
    with pytest.raises(HTTPException) as exc:
        asyncio.run(chat.chat_approve_tool('card-1'))
    assert exc.value.status_code == 404
    assert chat_card.executed == []
    state = chat_card.vr._get_visible_approval_state('card-1')
    assert str(state.get('status')) in {'pending', 'resolving'}


def test_60_chat_approval_control_owner_runs_tool(chat_card):
    from apps.api.jarvis_api.routes import chat
    chat_card.mp.setattr(chat_card.wc, 'current_user_id', lambda: EJER)
    result = asyncio.run(chat.chat_approve_tool('card-1'))
    assert result['status'] == 'ok'
    assert [e[0] for e in chat_card.executed] == ['bash']


@pytest.mark.xfail(strict=True, reason=(
    'Reelt hul (rapporteret, ikke rettet): visible_runs_approvals.resolve_pending_approval springer '
    'ejertjekket over når answered_by er tom (`if _ejer and _svarer and _ejer != _svarer`), og '
    'chat_approve_tool sender None ved tom current_user_id. Afbødes kun hvis auth-middleware altid '
    'afviser/binder en principal (jarvisx_user_routing: uden token og auth_required()=false falder den '
    'tilbage til legacy-kontekst).'))
def test_60_chat_approval_with_unresolved_principal_must_not_approve(chat_card):
    """Kriterium 60, kant: en kalder uden verificerbar principal må ikke kunne godkende et ejet kort.
    Koden springer tjekket over når svarer er tom (`_ejer and _svarer and ...`)."""
    from apps.api.jarvis_api.routes import chat
    chat_card.mp.setattr(chat_card.wc, 'current_user_id', lambda: '')
    try:
        asyncio.run(chat.chat_approve_tool('card-1'))
    except HTTPException:
        pass
    assert chat_card.executed == [], 'tom principal godkendte et ejet approval-kort'
