"""Owner-scoped routine inbox preferences."""
from __future__ import annotations
from typing import Mapping
from core.runtime import db_routines as _facade

def set_inbox_preference(
    owner_user_id: str, *, routine_id: str = "", policy: Mapping[str, object],
) -> dict[str, object]:
    owner = str(owner_user_id or "").strip()
    if not owner:
        raise ValueError("owner_user_id is required")
    now = _facade._now()
    with _facade.connect() as conn:
        _facade._ensure_tables(conn)
        conn.execute(
            "INSERT INTO routine_inbox_preferences "
            "(owner_user_id,routine_id,policy_enc,created_at,updated_at) VALUES (?,?,?,?,?) "
            "ON CONFLICT(owner_user_id,routine_id) DO UPDATE SET "
            "policy_enc=excluded.policy_enc,updated_at=excluded.updated_at",
            (owner, routine_id, _facade.seal(owner, _facade._json_bytes(policy)), now, now),
        )
    return dict(policy)


def get_inbox_preference(owner_user_id: str, *, routine_id: str = "") -> dict[str, object]:
    owner = str(owner_user_id or "").strip()
    if not owner:
        return {}
    with _facade.connect() as conn:
        _facade._ensure_tables(conn)
        row = conn.execute(
            "SELECT policy_enc FROM routine_inbox_preferences "
            "WHERE owner_user_id=? AND routine_id=?", (owner, routine_id),
        ).fetchone()
    return {} if row is None else dict(_facade._open_json(owner, row[0]))
