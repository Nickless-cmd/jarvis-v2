"""Synthetic SQLite authority fixtures; transport recorders never run a model."""
import pytest

@pytest.fixture
def world(isolated_runtime, monkeypatch):
    from core.runtime import db, db_inbox
    from core.identity.workspace_context import set_context, reset_context
    from core.services import inbox_binding as binding, chat_sessions
    from core.services import inbox_source_adapters
    db_inbox._skema_klar = False
    monkeypatch.setattr(binding, '_resolvers', {})
    # M1 tests isolate source effects; adapter integration tests override this
    # explicit fixture no-op with the real fixed source dispatcher.
    monkeypatch.setattr(inbox_source_adapters, 'source_event', lambda post, event: True)
    for uid in ('owner', 'other'):
        db.insert_user_row(user_id=uid, email_hash=uid, email_enc=b'', name=uid,
                           role='owner' if uid == 'owner' else 'member', workspace=uid,
                           created_at='2026-01-01', updated_at='2026-01-01',
                           password_hash='', discord_id_enc=b'', totp_seed_enc=b'')
    token = set_context(workspace_name='owner', user_id='owner', role='owner')
    a = chat_sessions.create_chat_session(kind='code', workspace_kind='container',
                                         workspace_root='/fixture/code')['id']
    b = chat_sessions.create_chat_session(kind='chat')['id']
    state = {}
    def add(kind='nexus', sid=None, occurrence='1', source='source', **kw):
        scope = binding._session_scope('owner', sid or a)
        auth = binding.SourceAuthority(scope, kind, source, occurrence, 'booking:verified', 1,
                                       wake_allowed=True, lineage='local:origin-run', **kw)
        state[(source, occurrence)] = auth
        resolver = state.get('resolver')
        if resolver is None:
            resolver = lambda source, occurrence: state.get((source, occurrence))
            state['resolver'] = resolver
        binding.register_source_authority(kind, resolver)
        return auth
    yield db, db_inbox, binding, a, b, state, add
    reset_context(token)


def register(world, auth, **kw):
    from core.services.wake_gateway import anmod_om_vaekning
    return anmod_om_vaekning(kilde=auth.source_kind, sag=auth.source_id, tekst='read this inbox',
                            source_kind=auth.source_kind, source_id=auth.source_id,
                            occurrence_id=auth.occurrence_id, **kw)



def record_admitted_starts(monkeypatch, *, result=True):
    from core.services import inbox_idle_waker as w
    from core.runtime import db_inbox_admission as claims
    seen = []
    def start(text, **kw):
        claim = kw['admission_claim']
        assert claims.start_claim(claim)
        seen.append({'text': text, **kw})
        if result is True:
            assert claims.accept_claim(claim, run_id='recorded-' + claim['claim_token'],
                                       session_id=kw['session_id'])
        elif isinstance(result, Exception):
            raise result
        return result
    monkeypatch.setattr(w, '_start_run', start)
    monkeypatch.setattr(w, '_session_er_aktiv', lambda _: False)
    return seen
