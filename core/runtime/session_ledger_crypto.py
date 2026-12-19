"""Protect private message payloads at the durable ledger boundary."""
from __future__ import annotations

import json
from typing import Any

from core.services import chat_crypto

_TEXT_FIELDS = ("content", "reasoning_content", "content_json")


def protect_event(session_id: str, event: dict[str, Any], *, conn=None, prepared_keys=None, expected_member=None) -> dict[str, Any]:
    if event.get("kind") != "message":
        return event
    payload = event.get("payload") or {}
    member = chat_crypto.medlem_for_raekke(
        user_id=str(payload.get("user_id") or ""),
        workspace_name=str(payload.get("workspace_name") or ""), conn=conn,
    ) or chat_crypto.medlem_for_session(session_id, conn=conn)
    if member and member.startswith(chat_crypto._CANONICAL_KEY) and not chat_crypto.canonical_v2_writes_enabled(conn):
        raise PermissionError("canonical v2 writes are disabled")
    if prepared_keys is not None and (member or "") != (expected_member or ""):
        raise RuntimeError("ledger member changed during preparation")
    if not member:
        from core.identity.workspace_context import current_role
        if current_role() in {"member", "partner", "guest"}:
            raise RuntimeError("authenticated member key could not be resolved")
        return event
    if prepared_keys is not None and member not in prepared_keys:
        raise RuntimeError("ledger member changed during preparation")
    key = prepared_keys[member] if prepared_keys is not None else None
    protected = dict(payload)
    for field in _TEXT_FIELDS:
        value = protected.get(field)
        if value:
            source = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
            protected[field] = chat_crypto.krypter(source, member, key=key, conn=conn)
    return {**event, "payload": protected}



def prepare_event_keys(session_id: str, events: list[dict[str, Any]], *, expected_member_owner: str | None = None, existing_headless_only: bool = False) -> tuple[dict[str, bytes], list[str]]:
    """Resolve keys before entering a transaction; encryption rechecks the member."""
    from core.services.keyring_store import get_user_key

    keys = {}
    members = []
    for event in events:
        if event.get("kind") != "message":
            members.append("")
            continue
        payload = event.get("payload") or {}
        member = chat_crypto.medlem_for_raekke(
            user_id=str(payload.get("user_id") or ""),
            workspace_name=str(payload.get("workspace_name") or ""),
        ) or chat_crypto.medlem_for_session(session_id)
        if expected_member_owner is not None and member not in {expected_member_owner, chat_crypto._CANONICAL_KEY + expected_member_owner}:
            raise RuntimeError('session encryption identity')
        if member and member.startswith(chat_crypto._CANONICAL_KEY) and not chat_crypto.canonical_v2_writes_enabled():
            raise PermissionError("canonical v2 writes are disabled")
        members.append(member or "")
        if member and member not in keys:
            key_id = member[len(chat_crypto._CANONICAL_KEY):] if member.startswith(chat_crypto._CANONICAL_KEY) else member
            if existing_headless_only:
                from core.runtime.config import SETTINGS_FILE
                from core.runtime.db import connect
                from core.services.keyring_store import read_existing_headless_user_key
                try:
                    with connect() as conn:
                        key = read_existing_headless_user_key(key_id, conn=conn, settings_file=SETTINGS_FILE)
                except Exception:
                    raise RuntimeError('session key unavailable') from None
                if key is None:
                    raise RuntimeError('session key unavailable')
                keys[member] = key
            else:
                keys[member] = get_user_key(key_id)
    return keys, members

def reveal_event(session_id: str, event: dict[str, Any], *, conn=None) -> dict[str, Any]:
    if event.get("kind") != "message":
        return event
    payload = event.get("payload") or {}
    if not any(chat_crypto.er_krypteret(payload.get(field)) for field in _TEXT_FIELDS):
        return event
    member = chat_crypto.medlem_for_raekke(
        user_id=str(payload.get("user_id") or ""),
        workspace_name=str(payload.get("workspace_name") or ""), conn=conn,
    ) or chat_crypto.medlem_for_session(session_id, conn=conn)
    if not member:
        return event
    revealed = dict(payload)
    for field in _TEXT_FIELDS:
        value = revealed.get(field)
        if chat_crypto.er_krypteret(value):
            key = member
            if value.startswith(chat_crypto._CANONICAL_PREFIX):
                key = chat_crypto._verified_canonical_member(
                    str(payload.get("user_id") or ""),
                    str(payload.get("workspace_name") or ""), conn=conn,
                ) or ""
            plain = chat_crypto.dekrypter(value, key)
            if field == "content_json":
                try:
                    plain = json.loads(plain)
                except (TypeError, ValueError):  # Legacy content_json may be plain text.
                    pass
            revealed[field] = plain
    return {**event, "payload": revealed}
