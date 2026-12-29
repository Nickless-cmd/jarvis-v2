"""GET /chat/sessions/{id}: desk poller den hvert 6. sekund.

Målt 21. aug 2026 på Bjørns session (381 beskeder): 23ms for at bygge svaret,
6,6ms serialisering og **1,75 MB JSON pr. kald** — 135 MB i kvarteret for at
vise en samtale der ikke havde ændret sig. Prisen vokser med samtalen, fordi
alle beskeder hentes hver gang.

`session_version()` koster 0,6ms og ændrer sig præcis når indholdet gør. Den
bærer både ETag'en (så browseren kan få 304 i stedet for 1,75 MB) og
cache-nøglen (så payloadet ikke bygges igen unødigt).

Den farlige fejl her er ikke langsomhed — det er at vise Bjørn en forældet
samtale. Testene går derfor mest på at versionen faktisk skifter.
"""
from __future__ import annotations

import sqlite3
from unittest.mock import patch

import pytest

from core.services import central_projection_cache as cpc


@pytest.fixture
def db(tmp_path):
    p = tmp_path / "t.db"
    con = sqlite3.connect(str(p))
    con.execute("""CREATE TABLE chat_sessions (session_id TEXT PRIMARY KEY, title TEXT,
                   created_at TEXT, updated_at TEXT, workspace_kind TEXT, workspace_root TEXT)""")
    con.execute("""CREATE TABLE chat_messages (id INTEGER PRIMARY KEY AUTOINCREMENT,
                   message_id TEXT, session_id TEXT, role TEXT, content TEXT,
                   content_json TEXT, created_at TEXT)""")
    con.execute("INSERT INTO chat_sessions VALUES ('s1','T','2026-08-21','2026-08-21','','')")
    for i in range(3):
        con.execute("INSERT INTO chat_messages (message_id,session_id,role,content,content_json,"
                    "created_at) VALUES (?,?,?,?,?,?)",
                    (f"m{i}", "s1", "user", f"besked {i}", None, "2026-08-21T10:00:00"))
    con.commit()
    return p, con


def _version(db_path, session_id="s1"):
    from core.services import chat_sessions
    import contextlib

    @contextlib.contextmanager
    def _conn():
        c = sqlite3.connect(str(db_path))
        c.row_factory = sqlite3.Row
        try:
            yield c
        finally:
            c.close()

    with patch.object(chat_sessions, "connect", _conn):
        return chat_sessions.session_version(session_id)


class TestVersion:
    def test_uaendret_session_giver_samme_version(self, db):
        p, _ = db
        assert _version(p) == _version(p)

    def test_ny_besked_bumper_versionen(self, db):
        p, con = db
        før = _version(p)
        con.execute("INSERT INTO chat_messages (message_id,session_id,role,content,content_json,"
                    "created_at) VALUES ('m9','s1','assistant','nyt svar',NULL,'2026-08-21T10:05')")
        con.commit()
        assert _version(p) != før, "en ny besked nåede ikke frem til klienten"

    def test_REDIGERET_besked_bumper_versionen(self, db):
        """Den snigende: samme antal, samme højeste id. Uden SUM(LENGTH(content))
        i nøglen ville en rettelse i en eksisterende besked aldrig blive vist."""
        p, con = db
        før = _version(p)
        con.execute("UPDATE chat_messages SET content='besked 0 RETTET' WHERE message_id='m0'")
        con.commit()
        assert _version(p) != før, "en redigeret besked så uændret ud"

    def test_aendret_content_json_bumper_versionen(self, db):
        """content_json bærer strukturerede blokke — en ændring dér er også indhold."""
        p, con = db
        før = _version(p)
        con.execute("UPDATE chat_messages SET content_json='{\"blocks\":[]}' WHERE message_id='m0'")
        con.commit()
        assert _version(p) != før

    def test_omdoebt_session_bumper_versionen(self, db):
        p, con = db
        før = _version(p)
        con.execute("UPDATE chat_sessions SET updated_at='2026-08-21T11:00' WHERE session_id='s1'")
        con.commit()
        assert _version(p) != før

    def test_slettet_besked_bumper_versionen(self, db):
        p, con = db
        før = _version(p)
        con.execute("DELETE FROM chat_messages WHERE message_id='m1'")
        con.commit()
        assert _version(p) != før

    def test_ukendt_session_giver_None(self, db):
        p, _ = db
        assert _version(p, "findes-ikke") is None

    def test_tomt_id_giver_None(self, db):
        p, _ = db
        assert _version(p, "") is None


class TestVersionsCache:
    def setup_method(self):
        cpc.invalidate()

    def test_samme_version_bygger_ikke_igen(self):
        calls = []
        prod = lambda: (calls.append(1), {"n": len(calls)})[1]
        a, hit_a = cpc.cached_by_version("k", "v1", prod)
        b, hit_b = cpc.cached_by_version("k", "v1", prod)
        assert len(calls) == 1 and a == b
        assert hit_a is False and hit_b is True

    def test_ny_version_bygger_igen(self):
        calls = []
        prod = lambda: (calls.append(1), len(calls))[1]
        cpc.cached_by_version("k", "v1", prod)
        v, hit = cpc.cached_by_version("k", "v2", prod)
        assert v == 2 and hit is False

    def test_kun_een_version_gemmes_pr_noegle(self):
        """En lang samtale må ikke ophobe ét payload pr. besked."""
        cpc.invalidate()
        for i in range(50):
            cpc.cached_by_version("k", f"v{i}", lambda: "x" * 100)
        assert cpc.stats()["keys"] == 1

    def test_invalidate_rydder_ogsaa_versionerede(self):
        cpc.cached_by_version("chat:session:s1", "v1", lambda: 1)
        assert cpc.invalidate("chat:") >= 1
        calls = []
        cpc.cached_by_version("chat:session:s1", "v1", lambda: calls.append(1))
        assert len(calls) == 1, "gammel værdi overlevede invalidate"


class TestEndpoint:
    @pytest.mark.parametrize("projection", [False, True])
    def test_real_http_revalidates_and_prewarms_on_both_paths(self, isolated_runtime, monkeypatch, projection):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        from apps.api.jarvis_api.middleware.jarvisx_user_routing import jarvisx_user_routing_middleware
        from apps.api.jarvis_api.routes import chat
        from core.identity import user_db, workspace_context
        from core.runtime import db_core
        from core.runtime.jarvisx_auth import issue_token
        from core.services import chat_sessions, keyring_store, session_prewarm

        monkeypatch.setenv('JARVISX_AUTH_REQUIRED', '1')
        monkeypatch.setenv('JARVISX_AUTH_SECRET', 'a' * 64)
        monkeypatch.setattr(keyring_store, 'get_user_key', lambda owner: (owner.encode() + b'x' * 32)[:32])
        db_core.set_runtime_state_value('chat_crypto_v2_write_pilot', True)
        user = user_db.create_user(email=f'etag-{projection}@example.test', name='A', password='password123')
        context = workspace_context.set_context(user_id=user['user_id'], workspace_name=user['workspace'], role='owner')
        try:
            sid = chat_sessions.create_chat_session()['id']
            chat_sessions.append_chat_message(session_id=sid, role='user', content='Original')
        finally:
            workspace_context.reset_context(context)
        db_core.set_runtime_state_value('tool_client_projection_pilot', projection)
        cpc.invalidate()
        builds, warmups = [], []
        get_session = chat.get_chat_session
        def counted(session):
            builds.append(session)
            return get_session(session)
        monkeypatch.setattr(chat, 'get_chat_session', counted)
        monkeypatch.setattr(session_prewarm, 'warm_session_prefix_async', lambda sid, **kwargs: warmups.append((sid, kwargs['tool_scope'])))
        app = FastAPI()
        app.middleware('http')(jarvisx_user_routing_middleware)
        app.include_router(chat.router)
        headers = {'Authorization': 'Bearer ' + issue_token(user_id=user['user_id'], role='owner')['token']}
        with TestClient(app) as client:
            first = client.get(f'/chat/sessions/{sid}', headers=headers)
            assert first.status_code == 200 and 'Original' in first.text
            assert first.headers['cache-control'] == 'no-cache'
            assert first.headers.get('etag')
            second = client.get(f'/chat/sessions/{sid}', headers={**headers, 'If-None-Match': first.headers['etag']})
            assert second.status_code == 304 and second.headers['cache-control'] == 'no-cache'
            assert builds == [sid]
            assert warmups == [(sid, 'chat'), (sid, 'code')] * 2
            context = workspace_context.set_context(user_id=user['user_id'], workspace_name=user['workspace'], role='owner')
            try:
                chat_sessions.append_chat_message(session_id=sid, role='assistant', content='Changed')
            finally:
                workspace_context.reset_context(context)
            changed = client.get(f'/chat/sessions/{sid}', headers={**headers, 'If-None-Match': first.headers['etag']})
            assert changed.status_code == 200 and 'Changed' in changed.text
            assert changed.headers['etag'] != first.headers['etag'] and len(builds) == 2

    def test_handler_blokerer_ikke_event_loopet(self):
        import inspect
        from apps.api.jarvis_api.routes import chat
        assert not inspect.iscoroutinefunction(chat.chat_session)
