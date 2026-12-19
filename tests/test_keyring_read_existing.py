import base64
import json
import sqlite3

import pytest

from core.services import encryption, keyring_store


def test_read_existing_headless_key_is_read_only(tmp_path, monkeypatch):
    monkeypatch.delenv('JARVISX_ENCRYPTION_KEK', raising=False)
    settings = tmp_path / 'runtime.json'
    kek, dek = b'k' * 32, b'd' * 32
    settings.write_text(json.dumps({'encryption_kek': kek.hex()}))
    conn = sqlite3.connect(':memory:')
    conn.execute('CREATE TABLE runtime_state_kv (key TEXT PRIMARY KEY, value_json TEXT)')
    wrapped = base64.b64encode(encryption.encrypt(dek, kek)).decode()
    conn.execute('INSERT INTO runtime_state_kv VALUES (?, ?)', ('user_dek:member', json.dumps(wrapped)))
    before = settings.read_bytes(), list(conn.iterdump())
    assert keyring_store.read_existing_headless_user_key('member', conn=conn, settings_file=settings) == dek
    assert (settings.read_bytes(), list(conn.iterdump())) == before


def test_missing_or_corrupt_key_never_creates_anything(tmp_path, monkeypatch):
    monkeypatch.delenv('JARVISX_ENCRYPTION_KEK', raising=False)
    settings = tmp_path / 'missing.json'
    conn = sqlite3.connect(':memory:')
    conn.execute('CREATE TABLE runtime_state_kv (key TEXT PRIMARY KEY, value_json TEXT)')
    assert keyring_store.read_existing_headless_user_key('missing', conn=conn, settings_file=settings) is None
    assert not settings.exists()
    assert conn.execute('SELECT count(*) FROM runtime_state_kv').fetchone()[0] == 0
    settings.write_text(json.dumps({'encryption_kek': (b'k' * 32).hex()}))
    conn.execute('INSERT INTO runtime_state_kv VALUES (?, ?)', ('user_dek:bad', json.dumps('bad')))
    with pytest.raises(ValueError):
        keyring_store.read_existing_headless_user_key('bad', conn=conn, settings_file=settings)
