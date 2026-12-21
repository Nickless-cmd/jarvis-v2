"""Owner-bound authenticated encryption for Routine content."""
from __future__ import annotations

import base64
import sqlite3
from typing import Any

from core.services.encryption import decrypt, encrypt


class RoutineKeyUnavailableError(RuntimeError):
    """Existing owner encryption key is missing or unreadable in read-only mode."""


def _owner_key(owner_user_id: str) -> bytes:
    owner = str(owner_user_id or "").strip()
    if not owner:
        raise ValueError("owner_user_id is required for sealed routine content")
    # Import at call time so test isolation and key lifecycle patches remain valid.
    from core.services.keyring_store import get_user_key

    return get_user_key(owner)


def seal(owner_user_id: str, payload: bytes) -> bytes:
    if not isinstance(payload, bytes):
        raise TypeError("routine payload must be bytes")
    return encrypt(payload, _owner_key(owner_user_id))


def open_sealed(owner_user_id: str, blob: bytes) -> bytes:
    if not isinstance(blob, bytes):
        blob = bytes(blob)
    return decrypt(blob, _owner_key(owner_user_id))


def _read_existing_owner_key(owner_user_id: str, *, conn: Any = None) -> bytes:
    """Read an existing owner DEK strictly read-only; never creates keys or runs DDL."""
    owner = str(owner_user_id or "").strip()
    if not owner:
        raise ValueError("owner_user_id is required for sealed routine content")
    # Import at call time so test isolation and key lifecycle patches remain valid.
    from core.services import keyring_store

    kr = keyring_store._keyring()
    if kr is not None:
        try:
            stored = kr.get_password(keyring_store._SERVICE, owner)
        except Exception as exc:  # noqa: BLE001
            raise RoutineKeyUnavailableError("native keyring read failed") from exc
        if not stored:
            raise RoutineKeyUnavailableError("routine encryption key missing")
        try:
            key = base64.b64decode(stored, validate=True)
        except Exception as exc:  # noqa: BLE001
            raise RoutineKeyUnavailableError("routine encryption key invalid") from exc
        if len(key) != keyring_store._KEY_BYTES:
            raise RoutineKeyUnavailableError("routine encryption key invalid")
        return key

    from core.runtime.config import SETTINGS_FILE

    def _read_from_conn(active_conn: Any) -> bytes | None:
        try:
            return keyring_store.read_existing_headless_user_key(
                owner, conn=active_conn, settings_file=SETTINGS_FILE,
            )
        except sqlite3.OperationalError as exc:
            if "no such table" in str(exc).lower():
                return None
            raise RoutineKeyUnavailableError("routine key store unavailable") from exc
        except ValueError as exc:
            raise RoutineKeyUnavailableError("existing headless key unavailable") from exc

    if conn is not None:
        key = _read_from_conn(conn)
    else:
        from core.runtime.db_core import connect

        with connect() as read_conn:
            key = _read_from_conn(read_conn)
    if key is None:
        raise RoutineKeyUnavailableError("routine encryption key missing")
    return key


def open_sealed_readonly(
    owner_user_id: str,
    blob: bytes,
    *,
    conn: Any = None,
    key: bytes | None = None,
) -> bytes:
    """Decrypt sealed routine content using only an existing key; never creates keys."""
    if not isinstance(blob, bytes):
        blob = bytes(blob)
    active_key = key if key is not None else _read_existing_owner_key(owner_user_id, conn=conn)
    return decrypt(blob, active_key)
