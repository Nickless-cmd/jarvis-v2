"""The optional media stream must continuously recheck its real authority."""
import io
import os
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

_GRADLE_HOME = os.path.expanduser('~/.gradle/caches/modules-2/files-2.1')


@pytest.fixture
def stream_client(isolated_runtime, tmp_path, monkeypatch):
    from apps.api.jarvis_api.middleware.jarvisx_user_routing import jarvisx_user_routing_middleware
    from apps.api.jarvis_api.routes import attachments, protected_attachment_stream
    from core.identity import user_db, users
    from core.identity.workspace_context import set_context, reset_context
    from core.runtime.db import set_runtime_state_value
    from core.runtime.jarvisx_auth import issue_token
    from core.services.chat_sessions import create_chat_session
    monkeypatch.setattr(attachments, '_UPLOAD_DIR', tmp_path / 'uploads')
    set_runtime_state_value('attachment_scope_pilot', True)
    set_runtime_state_value('protected_attachment_stream_pilot', True)
    user = user_db.create_user(email='stream-owner@example.test', name='A', password='pw')
    other = user_db.create_user(email='stream-other@example.test', name='B', password='pw')
    users.add_user(discord_id=user['user_id'], name='A', workspace=user['workspace'])
    users.add_user(discord_id=other['user_id'], name='B', workspace=other['workspace'])
    ctx = set_context(workspace_name=user['workspace'], user_id=user['user_id'], role='member')
    try:
        sid = str(create_chat_session(title='stream')['id'])
    finally:
        reset_context(ctx)
    app = FastAPI()
    app.middleware('http')(jarvisx_user_routing_middleware)
    app.include_router(attachments.router)
    from core.services.canonical_token_authority import active_generation
    token = issue_token(user_id=user['user_id'], role='member', canonical_generation=active_generation(user['user_id']))['token']
    foreign = issue_token(user_id=other['user_id'], role='member')['token']
    client = TestClient(app)
    headers = {'Authorization': 'Bearer ' + token}
    data = b'a' * 70000
    response = client.post('/attachments/upload', headers=headers, data={'session_id':sid}, files={'file':('a.txt', io.BytesIO(data), 'text/plain')})
    assert response.status_code == 200
    return client, response.json()['id'], sid, token, foreign, data


def test_stream_is_off_by_default_and_requires_real_owner(stream_client):
    from core.runtime.db import set_runtime_state_value
    client, aid, _, token, foreign, data = stream_client
    set_runtime_state_value('protected_attachment_stream_pilot', False)
    assert client.get('/attachments/protected/' + aid, headers={'Authorization':'Bearer '+token}).status_code == 404
    set_runtime_state_value('protected_attachment_stream_pilot', True)
    assert client.get('/attachments/protected/' + aid).status_code in (401, 403)
    assert client.get('/attachments/protected/' + aid, headers={'Authorization':'Bearer '+foreign}).status_code == 403
    response = client.get('/attachments/protected/' + aid, headers={'Authorization':'Bearer '+token})
    assert response.status_code == 200 and response.content == data
    assert int(response.headers['content-length']) == len(data)


def test_stream_rechecks_revoked_bearer_and_session_owner_between_chunks(stream_client):
    from apps.api.jarvis_api.routes import protected_attachment_stream as stream
    from core.runtime.db import set_runtime_state_value
    from core.runtime.jarvisx_auth import verify_token
    from core.identity.user_db import _REVOKED_KEY
    from core.runtime.db_core import connect
    _, aid, sid, token, _, data = stream_client
    iterator = stream.open_checked_chunks(aid, token)
    assert next(iterator) == data[:stream.CHUNK_SIZE]
    set_runtime_state_value(_REVOKED_KEY, [verify_token(token)['jti']])
    with pytest.raises(stream.StreamAuthorityLost):
        next(iterator)
    set_runtime_state_value(_REVOKED_KEY, [])
    iterator = stream.open_checked_chunks(aid, token)
    assert next(iterator) == data[:stream.CHUNK_SIZE]
    with connect() as conn:
        conn.execute("UPDATE chat_sessions SET owner_user_id='other' WHERE session_id=?", (sid,))
    with pytest.raises(stream.StreamAuthorityLost):
        next(iterator)


def test_actual_http_stream_breaks_after_bearer_revocation(stream_client, monkeypatch):
    import socket
    import threading
    import httpx
    import uvicorn
    from apps.api.jarvis_api.routes import protected_attachment_stream as stream
    from core.identity.user_db import _REVOKED_KEY
    from core.runtime.db import set_runtime_state_value
    from core.runtime.jarvisx_auth import verify_token
    client, aid, _, token, _, data = stream_client
    entered, resume = threading.Event(), threading.Event()
    original = stream._binding
    calls = 0
    def pause_second_chunk(attachment_id, bearer):
        nonlocal calls
        calls += 1
        if calls == 3:
            entered.set()
            assert resume.wait(10)
        return original(attachment_id, bearer)
    monkeypatch.setattr(stream, '_binding', pause_second_chunk)
    sock = socket.socket()
    sock.bind(('127.0.0.1', 0))
    sock.listen(128)
    port = sock.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(client.app, log_level='critical', lifespan='off'))
    worker = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
    worker.start()
    try:
        with httpx.Client(timeout=10) as network:
            with network.stream('GET', f'http://127.0.0.1:{port}/attachments/protected/{aid}', headers={'Authorization':'Bearer '+token}) as response:
                assert response.status_code == 200
                blocks = response.iter_bytes(chunk_size=stream.CHUNK_SIZE)
                assert next(blocks) == data[:stream.CHUNK_SIZE]
                assert entered.wait(5)
                set_runtime_state_value(_REVOKED_KEY, [verify_token(token)['jti']])
                resume.set()
                with pytest.raises(httpx.RemoteProtocolError):
                    list(blocks)
    finally:
        resume.set()
        server.should_exit = True
        worker.join(timeout=10)
        sock.close()
    assert not worker.is_alive()


def test_actual_okhttp_queue_rejects_revoked_http_stream(stream_client, monkeypatch, tmp_path):
    import glob
    import os
    import shutil
    import socket
    import subprocess
    import threading
    from pathlib import Path
    import uvicorn
    from apps.api.jarvis_api.routes import protected_attachment_stream as stream
    from core.identity.user_db import _REVOKED_KEY
    from core.runtime.db import set_runtime_state_value
    from core.runtime.jarvisx_auth import verify_token
    root = _GRADLE_HOME
    patterns = ['com.squareup.okhttp3/okhttp/4.12.0/*/*.jar', 'com.squareup.okio/okio-jvm/3.4.0/*/*.jar', 'org.jetbrains.kotlin/kotlin-stdlib/1.5.31/*/*.jar']
    jars = [glob.glob(f'{root}/{p}') for p in patterns]
    if not shutil.which('javac') or not shutil.which('java') or any(not item for item in jars):
        pytest.skip('JDK or cached OkHttp runtime unavailable')
    cp = os.pathsep.join(item[0] for item in jars)
    source = Path('apps/mobile/android/app/src/main/java/dk/srvlab/jarvis/mobile/ScopedMediaQueue.java')
    harness = tmp_path / 'ActualDownload.java'
    harness.write_text('''
import java.io.*;
import java.util.concurrent.*;
import okhttp3.OkHttpClient;
import dk.srvlab.jarvis.mobile.ScopedMediaQueue;
public class ActualDownload {
  public static void main(String[] args) throws Exception {
    String token = new BufferedReader(new InputStreamReader(System.in)).readLine();
    ScopedMediaQueue q = new ScopedMediaQueue(new OkHttpClient(), new File(args[2]), 1, 2);
    CountDownLatch done = new CountDownLatch(1);
    boolean[] failed = {false};
    try {
      q.activateScope(q.beginTransition(true), args[0], token);
      q.submit(args[0], args[1], token, 100000, ".bin", new ScopedMediaQueue.Completion() {
        public void success(File f) { done.countDown(); }
        public void failure() { failed[0] = true; done.countDown(); }
      });
      if (!done.await(10, TimeUnit.SECONDS) || !failed[0]) throw new AssertionError("revoked stream accepted");
      File dir = new File(args[2]);
      if (dir.exists() && dir.list().length != 0) throw new AssertionError("partial file retained");
    } finally { q.close(); }
  }
}
''')
    subprocess.run(['javac', '-cp', cp, '-d', str(tmp_path), str(source), str(harness)], check=True, capture_output=True, timeout=30)
    client, aid, _, token, _, _ = stream_client
    entered, resume = threading.Event(), threading.Event()
    original = stream._binding
    calls = 0
    def pause_second_chunk(attachment_id, bearer):
        nonlocal calls
        calls += 1
        if calls == 3:
            entered.set()
            assert resume.wait(10)
        return original(attachment_id, bearer)
    monkeypatch.setattr(stream, '_binding', pause_second_chunk)
    sock = socket.socket()
    sock.bind(('127.0.0.1', 0))
    sock.listen(128)
    base = f'http://127.0.0.1:{sock.getsockname()[1]}/'
    server = uvicorn.Server(uvicorn.Config(client.app, log_level='critical', lifespan='off', ws='none'))
    worker = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
    worker.start()
    process = subprocess.Popen(['java', '-cp', str(tmp_path)+os.pathsep+cp, 'ActualDownload', base,
                                base+'attachments/protected/'+aid, str(tmp_path/'downloads')],
                               stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        process.stdin.write(token+'\n')
        process.stdin.flush()
        assert entered.wait(10)
        set_runtime_state_value(_REVOKED_KEY, [verify_token(token)['jti']])
        resume.set()
        stdout, stderr = process.communicate(timeout=15)
        assert process.returncode == 0, (stdout, stderr)
    finally:
        resume.set()
        if process.poll() is None:
            process.kill()
            process.wait()
        server.should_exit = True
        worker.join(timeout=10)
        sock.close()
    assert not worker.is_alive()


def test_stream_detects_same_inode_content_change_before_next_chunk(stream_client):
    from apps.api.jarvis_api.routes import protected_attachment_stream as stream
    from core.runtime.db_core import connect
    _, aid, _, token, _, data = stream_client
    iterator = stream.open_checked_chunks(aid, token)
    assert next(iterator) == data[:stream.CHUNK_SIZE]
    with connect() as conn:
        path = conn.execute('SELECT local_path FROM channel_attachments WHERE attachment_id=?', (aid,)).fetchone()[0]
    with open(path, 'r+b') as f:
        f.seek(stream.CHUNK_SIZE)
        f.write(b'changed')
    with pytest.raises(stream.StreamAuthorityLost):
        next(iterator)


def test_stream_stops_when_owner_workspace_changes(stream_client):
    from apps.api.jarvis_api.routes import protected_attachment_stream as stream
    from core.runtime.db_core import connect
    from core.runtime.jarvisx_auth import verify_token
    _, aid, _, token, _, data = stream_client
    iterator = stream.open_checked_chunks(aid, token)
    assert next(iterator) == data[:stream.CHUNK_SIZE]
    with connect() as conn:
        conn.execute("UPDATE users SET workspace='new-workspace' WHERE user_id=?", (verify_token(token)['sub'],))
    with pytest.raises(stream.StreamAuthorityLost):
        next(iterator)


def test_revoked_token_cannot_reconnect_and_flag_rollback_stops_active_stream(stream_client):
    from apps.api.jarvis_api.routes import protected_attachment_stream as stream
    from core.identity.user_db import _REVOKED_KEY
    from core.runtime.db import set_runtime_state_value
    from core.runtime.jarvisx_auth import verify_token
    client, aid, _, token, _, data = stream_client
    iterator = stream.open_checked_chunks(aid, token)
    assert next(iterator) == data[:stream.CHUNK_SIZE]
    set_runtime_state_value('protected_attachment_stream_pilot', False)
    with pytest.raises(stream.StreamAuthorityLost):
        next(iterator)
    set_runtime_state_value('protected_attachment_stream_pilot', True)
    set_runtime_state_value(_REVOKED_KEY, [verify_token(token)['jti']])
    response = client.get('/attachments/protected/' + aid, headers={'Authorization': 'Bearer '+token})
    assert response.status_code in (401, 403)


def test_stream_stops_after_session_generation_and_role_changes(stream_client):
    from apps.api.jarvis_api.routes import protected_attachment_stream as stream
    from core.runtime.db_core import connect
    from core.runtime.jarvisx_auth import verify_token
    _, aid, sid, token, _, data = stream_client
    iterator = stream.open_checked_chunks(aid, token)
    assert next(iterator) == data[:stream.CHUNK_SIZE]
    with connect() as conn:
        conn.execute('UPDATE chat_sessions SET id=id+1000000 WHERE session_id=?', (sid,))
    with pytest.raises(stream.StreamAuthorityLost):
        next(iterator)
    iterator = stream.open_checked_chunks(aid, token)
    assert next(iterator) == data[:stream.CHUNK_SIZE]
    with connect() as conn:
        conn.execute("UPDATE users SET role='guest' WHERE user_id=?", (verify_token(token)['sub'],))
    with pytest.raises(stream.StreamAuthorityLost):
        next(iterator)


def test_stream_stops_after_registered_phone_is_removed(stream_client):
    from apps.api.jarvis_api.routes import protected_attachment_stream as stream
    from core.runtime import db_devices, jarvisx_auth
    _, aid, _, token, _, data = stream_client
    uid = jarvisx_auth.verify_token(token)['sub']
    phone = db_devices.registrer_telefon(uid)
    from core.services.canonical_token_authority import active_generation
    phone_token = jarvisx_auth.issue_token(user_id=uid, role='member', canonical_generation=active_generation(uid), extra_claims={'enhed': phone['id']})['token']
    iterator = stream.open_checked_chunks(aid, phone_token)
    assert next(iterator) == data[:stream.CHUNK_SIZE]
    assert db_devices.fjern(phone['id'], uid)
    with pytest.raises(stream.StreamAuthorityLost):
        next(iterator)


def test_stream_rejects_unstamped_token(stream_client):
    from core.runtime.jarvisx_auth import issue_token, verify_token
    client, aid, _, token, _, _ = stream_client
    subject = verify_token(token)['sub']
    unstamped = issue_token(user_id=subject, role='member')['token']
    assert client.get('/attachments/protected/' + aid, headers={'Authorization': 'Bearer ' + unstamped}).status_code == 403


def test_stream_rejects_account_recreated_between_verification_and_snapshot(stream_client, monkeypatch):
    from apps.api.jarvis_api.routes import protected_attachment_stream as stream
    from core.runtime.db_core import connect
    from core.runtime.jarvisx_auth import verify_token
    _, aid, _, token, _, _ = stream_client
    uid = verify_token(token)['sub']
    original = stream._principal
    def recreate(bearer):
        principal = original(bearer)
        with connect() as conn:
            columns = [row[1] for row in conn.execute('PRAGMA table_info(users)') if row[1] != 'id']
            row = conn.execute('SELECT ' + ','.join(columns) + ' FROM users WHERE user_id=?', (uid,)).fetchone()
            conn.execute('DELETE FROM users WHERE user_id=?', (uid,))
            conn.execute('INSERT INTO users (' + ','.join(columns) + ') VALUES (' + ','.join('?' for _ in columns) + ')', tuple(row))
        return principal
    monkeypatch.setattr(stream, '_principal', recreate)
    with pytest.raises(stream.StreamAuthorityLost):
        stream.open_checked_chunks(aid, token)


@pytest.mark.parametrize('attachment_pilot', [True, False])
def test_generated_widget_html_is_served_through_all_attachment_routes(stream_client, attachment_pilot):
    """Spærren mod genererede HTML-widgets blev løftet 24/12-2026 (Bjørns beslutning):
    alle tre leveringsruter serverer nu filen i stedet for 403."""
    from core.runtime.db_core import connect
    from core.runtime.db import set_runtime_state_value
    client, aid, sid, token, _, data = stream_client
    set_runtime_state_value('attachment_scope_pilot', attachment_pilot)
    with connect() as conn:
        conn.execute("UPDATE channel_attachments SET channel_type='generated', mime_type='text/html' WHERE attachment_id=?", (aid,))
    headers = {'Authorization': 'Bearer ' + token}
    urls = [f'/attachments/media/{aid}', f'/attachments/image/{aid}', f'/attachments/{aid}?session_id={sid}']
    if attachment_pilot:
        urls.append(f'/attachments/protected/{aid}')
    for url in urls:
        response = client.get(url, headers=headers)
        if attachment_pilot:
            assert response.status_code == 200, f'{url} → {response.status_code}'
            assert response.content == data, url
        else:
            # Pilot slukket: den ældre synlighedsvej (uden bruger-kontekst i denne
            # test) afviser med «Access denied» — men widget-spærrens besked må
            # ikke længere optræde på nogen rute.
            assert 'midlertidigt utilgængelig' not in response.text, url
            assert response.status_code in (200, 403), url
