"""Revalidate a verified alias on the exact connection writing an integration request."""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass

from core.runtime.db_agent_contract import ContractError, _require

_MAX_ACCOUNTS = 128


def _invalid() -> ContractError:
    return ContractError("INVALID_SCOPE", "agentens ejer eller session kunne ikke bekraeftes")


@dataclass(frozen=True, repr=False)
class IntegrationAlias:
    """Short-lived server evidence. Never serialize it into an approval or a prompt."""

    actor: str
    registered: str
    session: str
    assignment: str
    session_row: tuple
    worktree: tuple
    accounts: tuple


def _read(conn: sqlite3.Connection, actor: str, registered: str, session: str, assignment: str) -> IntegrationAlias:
    # Keep every input to the alias decision, including account and session
    # incarnations. A new matching account must also invalidate the proof.
    s = conn.execute(
        "SELECT id, owner_user_id FROM chat_sessions WHERE session_id=? AND locked=0", (session,)
    ).fetchone()
    wt = conn.execute(
        "SELECT w.worktree_id, w.agent_id, w.repo_path, w.base_commit, w.branch, w.path, w.gitdir, w.created_at, "
        "a.parent_agent_id, a.parent_run_id, a.target, a.status, a.created_at "
        "FROM agent_worktrees w JOIN agent_assignments a ON a.assignment_id=w.assignment_id "
        "AND a.agent_id=w.agent_id AND a.owner_user_id=w.owner_user_id "
        "WHERE w.assignment_id=? AND w.owner_user_id=? AND w.status='retained' AND a.origin_session_id=?",
        (assignment, registered, session),
    ).fetchone()
    if not s or not wt or s[1] not in (actor, registered) or actor == registered:
        raise _invalid()
    rows = conn.execute(
        "SELECT u.id, u.user_id, u.role, u.workspace, u.muted, u.deleted_at, u.discord_id_enc, k.value_json "
        "FROM users u LEFT JOIN runtime_state_kv k ON k.key='user_dek:' || u.user_id "
        "WHERE (u.deleted_at IS NULL OR u.deleted_at='') OR u.user_id IN (?,?) ORDER BY u.id LIMIT ?",
        (actor, registered, _MAX_ACCOUNTS + 1),
    ).fetchall()
    if not rows or len(rows) > _MAX_ACCOUNTS:
        raise _invalid()
    return IntegrationAlias(actor, registered, session, assignment, tuple(s), tuple(wt), tuple(map(tuple, rows)))


def capture(conn: sqlite3.Connection, actor: str, wt: dict, session: str, assignment: str) -> IntegrationAlias:
    """Read one snapshot before Git. Do not create keys, resolve by workspace or accept a child lease."""
    from core.identity.workspace_context import current_session_id, current_user_id
    from core.runtime import config
    from core.runtime.db_agent_lease import current_lease, er_i_agent_koersel
    from core.services import keyring_store
    from core.services.encryption import decrypt

    try:
        registered = _require(wt["owner_user_id"], "owner_user_id")
        # Never turn the tool's fallback from an unstamped execution context
        # into authority to switch IDs. The DB session is checked separately.
        if current_user_id() != actor or current_session_id() not in ("", session):
            raise _invalid()
        if er_i_agent_koersel() or current_lease() or keyring_store._keyring() is not None or conn.in_transaction:
            raise _invalid()
        conn.execute("BEGIN")
        try:
            proof = _read(conn, actor, registered, session, assignment)
            fields = ("worktree_id", "agent_id", "repo_path", "base_commit", "branch", "path", "gitdir", "created_at")
            if proof.worktree[:len(fields)] != tuple(wt[k] for k in fields):
                raise _invalid()
            canonical = proof.session_row[1]
            alias = registered if actor == canonical else actor
            matches = []
            for _, uid, _, _, muted, deleted, encrypted, _ in proof.accounts:
                if uid == alias or (uid == canonical and (muted or deleted)):
                    raise _invalid()
                if not encrypted:
                    continue
                key = keyring_store.read_existing_headless_user_key(
                    uid, conn=conn, settings_file=config.SETTINGS_FILE)
                if not key:
                    raise _invalid()
                external = decrypt(bytes(encrypted), key).decode("utf-8")
                if external in (canonical, alias):
                    matches.append((uid, external))
            if matches != [(canonical, alias)]:
                raise _invalid()
            return proof
        finally:
            conn.rollback()
    except Exception as exc:
        raise _invalid() from exc


def registered_owner(conn: sqlite3.Connection, proof: IntegrationAlias, actor: str, session: str,
                     assignment: str) -> str:
    """Compare inside BEGIN IMMEDIATE. No nested connect(), key access or Git under the write lock."""
    try:
        if (not conn.in_transaction or type(proof) is not IntegrationAlias
                or proof != _read(conn, actor, proof.registered, session, assignment)):
            raise _invalid()
    except Exception as exc:
        raise _invalid() from exc
    return proof.registered
