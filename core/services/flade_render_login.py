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
    # Existing credentials retain the external subject. Check both records.
    from core.services.user_erasure_jobs import account_blocked
    if account_blocked(linked) or account_blocked(uid):
        raise ValueError("linked account unavailable")
    account = user_db.get_user(uid)
    link = user_db.find_user_by_google_email(email)
    if (not account or account.get("deleted_at") or account.get("role") != role
            or not link or link.get("user_id") != linked or link.get("role") != role
            or active_generation(uid) != generation or selection() != chosen
            or not same_account(uid, linked)):
        raise ValueError("render login binding changed")
    return chosen


def verified_render_account(claims: dict) -> tuple[str, int] | None:
    """Revalidate a reserved, render-only claim after normal bearer verification.

    Never infer a generation from a legacy subject. The signed pair must match
    the current pin, both account identities and a live owner row.
    """
    proof = claims.get("render_account_v1")
    if (not isinstance(proof, dict) or set(proof) != {"user_id", "generation"}
            or claims.get("role") != "owner" or "canonical_generation" in claims
            or "service_principal" in claims):
        return None
    uid, generation = proof["user_id"], proof["generation"]
    if not isinstance(uid, str) or not uid or type(generation) is not int or generation <= 0:
        return None
    from core.services.user_erasure_jobs import account_blocked
    from core.runtime import db_core
    from core.runtime.readonly_shared import shared_readonly
    try:
        if selection() != (uid, generation) or not same_account(uid, claims.get("sub")):
            return None
        if account_blocked(uid) or account_blocked(claims["sub"]):
            return None
        conn = shared_readonly(db_core.DB_PATH)
        try:
            active = conn.execute(
                "SELECT 1 FROM users WHERE user_id=? AND id=? AND role='owner' AND deleted_at IS NULL",
                (uid, generation)).fetchone()
        finally:
            conn.close()
        return (uid, generation) if active else None
    except Exception as exc:
        logger.warning("Render account verification unavailable (%s)", type(exc).__name__)
        return None


def render_generation(claims: dict, principal: str):
    """Only for ACK handlers. All ordinary token consumers keep the original sub."""
    if "render_account_v1" not in claims:
        return claims.get("canonical_generation")
    pair = verified_render_account(claims)
    return pair[1] if pair and pair[0] == principal else None


def request_matches(request, uid: str, bound_user: str) -> bool:
    """Keep the original request/workspace equality and reject legacy offers."""
    if not uid or uid != bound_user:
        return False
    if hasattr(request.state, "jarvis_render_generation"):
        gen = request.state.jarvis_render_generation
        if type(gen) is int and gen > 0:
            from core.services.canonical_token_authority import writer_enabled
            try:
                selected = selection()
                return selected is None or writer_enabled() or (
                    getattr(request.state, "jarvis_role", None) == "owner" and selected == (uid, gen))
            except Exception as exc:
                logger.warning("Render pilot flag unavailable (%s)", type(exc).__name__)
                return False
        proof = getattr(request.state, "jarvis_render_account", None)
        if proof is None:
            return False
        return verified_render_account({
            "sub": uid, "role": getattr(request.state, "jarvis_role", None),
            "render_account_v1": proof,
        }) is not None
    return selection() is None
