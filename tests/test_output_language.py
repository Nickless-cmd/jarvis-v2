"""General language is persisted for legacy owner accounts as well as members."""
import asyncio
import pytest
from apps.api.jarvis_api.routes import account

@pytest.fixture
def language_store(monkeypatch):
 from core.runtime import db_core, db_users
 values = {}
 monkeypatch.setattr(db_users, 'get_user_row_by_workspace', lambda room: None)
 monkeypatch.setattr(db_core, 'get_runtime_state_value', lambda key, default=None: values.get(key, default))
 monkeypatch.setattr(db_core, 'set_runtime_state_value', lambda key, value: values.__setitem__(key, value))
 monkeypatch.setattr(account, 'current_context_snapshot', lambda: {'user_id':'', 'workspace':'owner-room'})
 monkeypatch.setattr(account.user_db, 'has_google_link', lambda uid: False)
 monkeypatch.setattr(account.quota_store, 'get_tier', lambda uid: 'owner')
 monkeypatch.setattr(account, '_identity_name', lambda uid: 'Owner')
 return values

@pytest.mark.parametrize('language', ['da', 'en', 'auto'])
def test_legacy_owner_language_roundtrips_and_is_workspace_scoped(language_store, language):
 from core.context.output_language import language_for_workspace
 result = asyncio.run(account.account_set_language({'language':language}))
 assert result == {'status':'ok', 'language':language}
 assert asyncio.run(account.account_me())['language'] == language
 assert language_for_workspace('owner-room') == language
 assert language_for_workspace('other-room') == 'da'
 assert len(language_store) == 1

@pytest.mark.parametrize('mode', ['chat', 'code'])
def test_saved_owner_language_reaches_next_turn_without_reminder(language_store, monkeypatch, mode):
 from core.context import output_style
 from core.services import visible_chat_pragmatics as vp
 from core.tools.tool_scoping import tool_scope
 monkeypatch.setattr(output_style, 'rum_for_tur', lambda sid: 'owner-room')
 monkeypatch.setattr(output_style, 'hint_for_bruger', lambda room: '')
 monkeypatch.setattr(output_style, 'hent_chat_style', lambda room: dict(output_style.CHAT_STYLE_DEFAULTS))
 asyncio.run(account.account_set_language({'language':'en'}))
 with tool_scope(mode):
  first = vp.build_chat_mode_dynamic_tail('', message='Continue', session_id='session')
 assert 'Reply in English' in first
 asyncio.run(account.account_set_language({'language':'da'}))
 with tool_scope(mode):
  changed = vp.build_chat_mode_dynamic_tail('', message='Continue', session_id='session')
 assert 'Svar på Dansk' in changed and 'Reply in English' not in changed

def test_invalid_language_never_persists(language_store):
 assert asyncio.run(account.account_set_language({'language':'invalid'}))['status'] == 'error'
 assert language_store == {}

def test_existing_account_row_remains_authoritative(language_store, monkeypatch):
 from core.context.output_language import language_for_workspace, set_workspace_language
 from core.runtime import db_users
 row = {'user_id':'canonical-owner', 'language':'da'}
 monkeypatch.setattr(db_users, 'get_user_row_by_workspace', lambda room: row)
 writes = []
 monkeypatch.setattr(account.user_db, 'set_language', lambda uid, lang: writes.append((uid,lang)) or row.update(language=lang) or True)
 set_workspace_language('owner-room', 'en')
 assert writes == [('canonical-owner','en')]
 assert language_for_workspace('owner-room') == 'en'
 assert language_store == {}

def test_legacy_named_principal_uses_only_authenticated_workspace(language_store, monkeypatch):
 monkeypatch.setattr(account, 'current_context_snapshot', lambda: {'user_id':'legacy-owner', 'workspace':'owner-room'})
 monkeypatch.setattr(account.user_db, 'set_language', lambda uid, lang: False)
 assert asyncio.run(account.account_set_language({'language':'en', 'workspace':'other-room'}))['status'] == 'ok'
 assert language_store == {'account_language:owner-room':'en'}

def test_missing_workspace_cannot_claim_language_was_saved(language_store, monkeypatch):
 from fastapi import HTTPException
 monkeypatch.setattr(account, 'current_context_snapshot', lambda: {'user_id':'', 'workspace':''})
 with pytest.raises(HTTPException) as exc:
  asyncio.run(account.account_set_language({'language':'en'}))
 assert exc.value.status_code == 409
 assert language_store == {}

def test_registered_principal_writes_existing_user_only(language_store, monkeypatch):
 monkeypatch.setattr(account, 'current_context_snapshot', lambda: {'user_id':'member', 'workspace':'member-room'})
 writes=[]
 monkeypatch.setattr(account.user_db, 'set_language', lambda uid, lang: writes.append((uid,lang)) or True)
 assert asyncio.run(account.account_set_language({'language':'en'}))['status'] == 'ok'
 assert writes == [('member','en')]
 assert language_store == {}
