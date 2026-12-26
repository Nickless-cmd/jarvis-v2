"""Færdiggørelse af attachment_authorization (25/12-2026): den verificerede principal er tokenets `sub`, og alle SAMMENLIGNINGER med kontekst-id/ejer sker nu med den
autoritative resolver (samme ejer under L og K), mens fremmede/tvetydige/slettede forbliver afvist. Negative isolationstests inkluderet."""
import types
from uuid import uuid4

import pytest

pytestmark = pytest.mark.strikt_session_ejer
EKSTERN = '777888999000111'


@pytest.fixture
def w(isolated_runtime, monkeypatch):
    from core.identity import user_db, users, workspace_context as ctx
    from core.runtime import db as db_users
    from core.services import attachment_authorization, chat_sessions, keyring_store
    from core.tools import tool_scoping
    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    owner = user_db.create_user(email='att-owner@example.test', name='Owner', password=uuid4().hex, role='owner')
    andre = user_db.create_user(email='att-andre@example.test', name='Andre', password=uuid4().hex, role='member')
    db_users.update_user_row(owner['user_id'], {'discord_id_enc': user_db._enc(owner['user_id'], EKSTERN)})
    users.add_user(discord_id=EKSTERN, name='Owner', workspace=owner['workspace'], role='owner')
    token = ctx.set_context(workspace_name=owner['workspace'], user_id=EKSTERN, role='owner', channel='desk')   # KONTEKST-id = ekstern (som middlewaren binder)
    chat = chat_sessions.create_chat_session(kind='chat')['id']
    t2 = ctx.set_context(workspace_name=andre['workspace'], user_id=andre['user_id'], role='member', channel='desk')
    andres_chat = chat_sessions.create_chat_session(kind='chat')['id']
    ctx.reset_context(t2)
    monkeypatch.setattr(tool_scoping, 'current_tool_scope', lambda: 'chat')
    state = {'principal': owner['user_id']}
    monkeypatch.setattr(attachment_authorization, 'current_verified_principal', lambda: state['principal'])
    yield types.SimpleNamespace(owner=owner, andre=andre, chat=chat, andres_chat=andres_chat, state=state, ctx=ctx)
    ctx.reset_context(token)


def test_session_ejerskab_er_samme_under_l_og_k_og_nægtet_for_fremmede_slettede_og_tvetydige(w):
    from fastapi import HTTPException
    from core.runtime import db as db_users
    from core.services.attachment_authorization import require_session_owner
    K, L = w.owner['user_id'], EKSTERN
    for principal in (K, L):                                                   # ejeren under begge former
        require_session_owner(w.chat, principal)
    for forkert in (w.andre['user_id'], 'bjorn', 'tvetydigt-ukendt', '', 'external:x'):    # fremmed, workspace-navn, ukendt, tom, ekstern
        with pytest.raises(HTTPException) as e:
            require_session_owner(w.chat, forkert)
        assert e.value.status_code == 403, forkert
    with pytest.raises(HTTPException):                                         # ejeren har ingen adgang til en ANDENS session
        require_session_owner(w.andres_chat, K)
    with pytest.raises(HTTPException):
        require_session_owner(w.andres_chat, L)
    db_users.update_user_row(K, {'deleted_at': '2026-01-01T00:00:00Z'})        # slettet konto
    for principal in (K, L):
        with pytest.raises(HTTPException):
            require_session_owner(w.chat, principal)


def test_native_rutineoperation_kraever_samme_ejer_mellem_token_og_kontekst_ogsaa_naar_formerne_er_forskellige(w):
    from core.services.routine_scoped_mutation import RoutineForbidden, capture_owner_authority
    w.state['principal'] = w.owner['user_id']                                  # tokenet er kanonisk (K); konteksten er L
    t = w.ctx.set_session_id(w.chat)
    try:
        actor, scope = capture_owner_authority()
        assert actor.canonical_user_id == w.owner['user_id'] and scope.owner_id == w.owner['user_id']
        # negative: en ANDEN verificeret principal mod ejerens kontekst
        w.state['principal'] = w.andre['user_id']
        with pytest.raises(RoutineForbidden):
            capture_owner_authority()
        # negative: ukendt/tvetydig principal
        for p in ('', 'tvetydigt-ukendt', 'bjorn'):
            w.state['principal'] = p
            with pytest.raises(RoutineForbidden):
                capture_owner_authority()
    finally:
        w.ctx.reset_context(t)


def test_den_andens_kontekst_med_ejerens_token_er_stadig_afvist(w):
    """Principal = ejerens K, men konteksten er en ANDEN brugers: ingen samme-ejer → afvist."""
    from core.services.routine_scoped_mutation import RoutineForbidden, capture_owner_authority
    w.state['principal'] = w.owner['user_id']
    t = w.ctx.set_context(workspace_name=w.andre['workspace'], user_id=w.andre['user_id'], role='member', channel='desk')
    try:
        with pytest.raises(RoutineForbidden):
            capture_owner_authority()
    finally:
        w.ctx.reset_context(t)
