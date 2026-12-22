"""Reader-first account-generation checks for a narrow opt-in login pilot.

Legacy tokens remain accepted. Old readers do not enforce this claim, so mixed
versions are not safe to activate merely by enabling the writer flag.
"""
from __future__ import annotations

import json
import sqlite3


def _connect():
    # Delt forbindelse pr. traad (se core/runtime/readonly_shared.py): friske laesninger uden 4 ms pr. aabning.
    from core.runtime import db_core
    from core.runtime.readonly_shared import shared_readonly
    return shared_readonly(db_core.DB_PATH)


def writer_enabled() -> bool:
    conn = _connect()
    try:
        row = conn.execute("SELECT value_json FROM runtime_state_kv WHERE key='canonical_token_generation_pilot'").fetchone()
        if row is None:
            return False
        value = json.loads(row[0])
        if not isinstance(value, bool):
            raise ValueError('invalid token pilot state')
        return value
    finally:
        conn.close()


def require_generation(user_id: str, generation: object) -> None:
    if type(generation) is not int or generation <= 0:
        raise ValueError('invalid account generation')
    conn = _connect()
    try:
        row = conn.execute('SELECT id FROM users WHERE user_id=? AND deleted_at IS NULL', (user_id,)).fetchone()
        if not row or row[0] != generation:
            raise ValueError('account generation unavailable')
    finally:
        conn.close()


def active_generation(user_id: str) -> int:
    conn = _connect()
    try:
        row = conn.execute('SELECT id FROM users WHERE user_id=? AND deleted_at IS NULL', (user_id,)).fetchone()
        if not row or type(row[0]) is not int or row[0] <= 0:
            raise ValueError('account generation unavailable')
        return row[0]
    finally:
        conn.close()


def google_binding(email: str, expected_user: str) -> tuple[int, str]:
    """Resolve an existing Google link and canonical row in one DB snapshot."""
    from core.identity import user_db
    digest = user_db._email_hash(user_db._norm_email(email))
    conn = _connect()
    try:
        conn.execute('BEGIN')
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name IN ('users','google_login_links')")}
        if 'users' not in tables:
            raise ValueError('account binding unavailable')
        link = (conn.execute('SELECT user_id,role FROM google_login_links WHERE google_email_hash=?', (digest,)).fetchone()
                if 'google_login_links' in tables else None)
        if link:
            if str(link[0]) != expected_user:
                raise ValueError('account binding unavailable')
            rows = conn.execute('SELECT id,role FROM users WHERE user_id=? AND deleted_at IS NULL', (expected_user,)).fetchall()
            link_role = str(link[1])
        else:
            rows = conn.execute('SELECT id,role FROM users WHERE user_id=? AND google_email_hash=? AND deleted_at IS NULL',
                                (expected_user, digest)).fetchall()
            link_role = str(rows[0][1]) if len(rows) == 1 else ''
        if len(rows) != 1:
            raise ValueError('account binding unavailable')
        ranks = {'guest': 0, 'member': 1, 'partner': 2, 'owner': 3}
        user_role = str(rows[0][1])
        if user_role not in ranks or link_role not in ranks:
            raise ValueError('account binding unavailable')
        role = user_role if ranks[user_role] <= ranks[link_role] else link_role
        return int(rows[0][0]), role
    finally:
        conn.close()


def validate_claim(user_id: str, claims: dict) -> None:
    if 'canonical_generation' in claims:
        require_generation(user_id, claims['canonical_generation'])
