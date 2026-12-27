"""Opt one account generation into render ACK on its next verified Google login.

The global writer pilot, token floor and existing credentials are untouched.
A rollout pin is a selector only. It never authenticates an alias or supplies
a role. The ordinary Google callback, token verification, session check and
the transaction in flade_ack_authority remain authoritative.
"""
from __future__ import annotations

import json
import logging

logger = logging.getLogger(__name__)
STATE_KEY = "flade_render_login_account_v1"


def selection() -> tuple[str, int] | None:
    """Read fresh, strict selection. Missing or invalid data disables the pilot."""
    from core.runtime import db_core
    from core.runtime.readonly_shared import shared_readonly
    from core.services.flade_render_ack_state import _read_flag
    try:
        if _read_flag() is not True:
            return None
        conn = shared_readonly(db_core.DB_PATH)
        try:
            row = conn.execute("SELECT value_json FROM runtime_state_kv WHERE key=?", (STATE_KEY,)).fetchone()
        finally:
            conn.close()
        if not row:
            return None
        data = json.loads(row[0])
        if not isinstance(data, dict) or set(data) != {"user_id", "generation"}:
            return None
        uid, gen = data["user_id"], data["generation"]
        if isinstance(uid, str) and uid and uid == uid.strip() and type(gen) is int and gen > 0:
            from core.services.canonical_token_authority import require_generation
            require_generation(uid, gen)
            return uid, gen
    except Exception as exc:
        logger.warning("Render login selection unavailable (%s)", type(exc).__name__)
    return None


def same_account(uid: str, external: str) -> bool:
    """An external workspace identity needs both directions, without a cache."""
    from core.services.routine_migration import canonical_identity_aliases, resolve_canonical_identity
    return bool(uid and external and external in canonical_identity_aliases(uid)
                and resolve_canonical_identity(external) == uid)


def google_subject(email: str, linked: str, role: str) -> tuple[str, int] | None:
    """Only the verified Google callback can request a new generation claim."""
    from core.identity import user_db
    from core.services.canonical_token_authority import active_generation
    chosen = selection()
    if not chosen or role != "owner":
        return None
    uid, generation = chosen
    if not same_account(uid, linked):
        return None
    # Changing the subject must preserve erasure checks on the linked identity.
    # issue_token checks the canonical account independently.
    from core.services.user_erasure_jobs import account_blocked
    if account_blocked(linked):
        raise ValueError("linked account unavailable")
    account = user_db.get_user(uid)
    link = user_db.find_user_by_google_email(email)
    if (not account or account.get("deleted_at") or account.get("role") != role
            or not link or link.get("user_id") != linked or link.get("role") != role
            or active_generation(uid) != generation or selection() != chosen
            or not same_account(uid, linked)):
        raise ValueError("render login binding changed")
    return chosen


def request_matches(request, uid: str, bound_user: str) -> bool:
    """Apply the extra offer gate to the selected account, even on reconnect."""
    # The routing middleware stores only the claim from the verified token.
    # An existing legacy bearer remains valid for chat, never for a new offer.
    if hasattr(request.state, "jarvis_render_generation"):
        gen = request.state.jarvis_render_generation
        if type(gen) is not int or gen <= 0:
            return False
    chosen = selection()
    if chosen is None:
        return bound_user == uid
    from core.services.canonical_token_authority import writer_enabled
    try:
        if writer_enabled():
            return bound_user == uid
        gen = getattr(request.state, "jarvis_render_generation", None)
        return (type(gen) is int and (uid, gen) == chosen
                and getattr(request.state, "jarvis_role", None) == "owner"
                and same_account(uid, bound_user))
    except Exception as exc:
        logger.warning("Render request selection unavailable (%s)", type(exc).__name__)
        return False
