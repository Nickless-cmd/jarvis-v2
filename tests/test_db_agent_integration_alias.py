"""Synthetic integration requests. No external API or Git writes."""
from contextlib import contextmanager

import pytest

from core.identity import users, workspace_context
from core.runtime import db, db_agent_approvals as approvals, db_agent_contract as contract
from core.runtime.db_agent_runtime import create_agent_registry_entry
from core.services import agent_contract_service as service, agent_integration, chat_sessions
from core.services.encryption import encrypt
from core.services.keyring_store import get_user_key
from core.tools.agent_contract_tools import _exec_integrate_agent_work, _principal


pytestmark = pytest.mark.strikt_session_ejer


def identity(uid, ext, ws, role, *, record=True):
    if ext and record:
        assert users.add_user(discord_id=ext, name=ws.title(), workspace=ws, role=role)
    db.insert_user_row(
        user_id=uid, email_hash='test-' + uid, email_enc=b'', name=ws.title(), role=role, workspace=ws,
        password_hash='', discord_id_enc=encrypt(ext.encode(), get_user_key(uid)) if ext else b'',
        totp_seed_enc=b'', created_at='t', updated_at='t',
    )


@contextmanager
def context(uid, ws, role):
    token = workspace_context.set_context(user_id=uid, workspace_name=ws, role=role)
    try:
        yield
    finally:
        workspace_context.reset_context(token)


def assign(owner, sid, name="builder"):
    create_agent_registry_entry(agent_id=name, role="executor", goal="fixture")
    contract.bind_agent_owner(agent_id=name, owner_user_id=owner, owner_session_id=sid)
    return contract.accept_assignment(
        agent_id=name, owner_user_id=owner, origin_session_id=sid, goal="fixture",
        parent_agent_id="jarvis", parent_run_id="visible-turn",
    )["assignment_id"]


@pytest.fixture
def prepared(isolated_runtime, monkeypatch):
    from core.services import agent_approval_notify

    service.set_capability(True, role="owner")
    identity("acct-owner", "external-owner", "cedar", "owner")
    identity("acct-member", "external-member", "ember", "partner")
    # Keep real SQL reads, actor selection, session checks and approval commits.
    # No actual Git worktree, notification or merge.
    monkeypatch.setattr(agent_approval_notify, "on_requested", lambda row: None)
    monkeypatch.setattr(agent_integration, "_snapshot", lambda wt: {
        "branch": wt["branch"], "files": 1, "evidence": "test", "patch_sha256": "synthetic",
    })
    monkeypatch.setattr(agent_integration.g, "resolve_commit", lambda *args: "t" * 40)

    def prepare(owner):
        with context(owner, "cedar", "owner"):
            session = chat_sessions.create_chat_session()["id"]
            visible, sid, _ = _principal({"_runtime_session_id": session})
            assert (visible, sid) == (owner, session)
            aid = assign(visible, sid)
            contract.commit_terminal_outcome(assignment_id=aid, status="completed")
        conn = contract._conn()
        conn.execute(
            "INSERT INTO agent_worktrees (worktree_id, assignment_id, agent_id, owner_user_id, target, "
            "repo_path, base_commit, branch, path, status, reserved_bytes, created_at, updated_at) "
            "VALUES ('wt',?,'builder',?,'local','fixture','base','agent/test','local','retained',0,'t','t')",
            (aid, owner),
        )
        conn.commit()
        return aid, sid

    return prepare


def request(actor, aid, *, sid="session", child=""):
    with context(actor, "cedar", "owner"):
        return _exec_integrate_agent_work({
            "_runtime_session_id": sid, "assignment_id": aid, "_runtime_agent_id": child, "target_ref": "main",
        })


@pytest.mark.parametrize("owner,wake", [
    ("external-owner", "external-owner"),
    ("external-owner", "acct-owner"),
    ("acct-owner", "external-owner"),
    ("acct-owner", "acct-owner"),
])
def test_request_after_wake_remains_pending_once(prepared, owner, wake):
    aid, sid = prepared(owner)
    result = request(wake, aid, sid=sid)
    assert result["status"] == "approval_requested", result
    key = result["approval"]["approval_id"]
    assert request(owner, aid, sid=sid)["approval"]["approval_id"] == key
    row = approvals.get(approval_id=key)
    assert (row["status"], row["owner_user_id"], row["origin_session_id"]) == ("pending", owner, sid)
    assert row["kind"] == "integration" and row["assignment_id"] == aid
    assert contract._conn().execute("SELECT COUNT(*) FROM agent_approvals").fetchone()[0] == 1


@pytest.mark.parametrize("case", ["missing", "unrelated", "deleted", "ambiguous", "wrong-session", "fenced"])
def test_invalid_scope_never_creates_approval(prepared, case):
    aid, sid = prepared("external-owner")
    actor = "acct-owner"
    if case == "missing":
        actor = "nonexistent"
    if case == "deleted":
        db.update_user_row(actor, {"deleted_at": "2026-01-01"})
    if case == "unrelated":
        actor = "acct-member"
    if case == "ambiguous":
        identity("other", "external-owner", "different", "member", record=False)
    if case == "fenced":
        from core.runtime.db_agent_lease import agent_lease_scope

        child = assign("acct-member", sid, name="child")
        with agent_lease_scope("child") as lease:
            assert lease["assignment_id"] == child
            args = {"_runtime_agent_id": "child", "_runtime_session_id": sid}
            with context("external-owner", "cedar", "owner"):
                assert _principal(args)[0] == "acct-member"
            result = request("external-owner", aid, sid=sid, child="child")
    else:
        result = request(actor, aid, sid="different" if case == "wrong-session" else sid)
    assert result["code"] == "INVALID_SCOPE", result
    assert contract._conn().execute("SELECT COUNT(*) FROM agent_approvals").fetchone()[0] == 0

@pytest.mark.parametrize("stamp", ["", "acct-member", "missing"])
def test_cross_id_requires_same_durable_session_owner(prepared, stamp):
    aid, sid = prepared("external-owner")
    with db.connect() as conn:
        conn.execute("UPDATE chat_sessions SET owner_user_id=? WHERE session_id=?", (stamp, sid))
        conn.commit()
    assert request("acct-owner", aid, sid=sid)["code"] == "INVALID_SCOPE"
    assert contract._conn().execute("SELECT COUNT(*) FROM agent_approvals").fetchone()[0] == 0


def test_recheck_after_snapshot(prepared, monkeypatch):
    aid, sid = prepared("external-owner")
    snapshot = agent_integration._snapshot

    def revoked(wt):
        db.update_user_row("acct-owner", {"deleted_at": "2026-01-01"})
        return snapshot(wt)

    monkeypatch.setattr(agent_integration, "_snapshot", revoked)
    assert request("acct-owner", aid, sid=sid)["code"] == "INVALID_SCOPE"
    assert contract._conn().execute("SELECT COUNT(*) FROM agent_approvals").fetchone()[0] == 0


def _replace_row(conn, table, selector, token):
    cols = ','.join(row[1] for row in conn.execute(f'PRAGMA table_info({table})') if row[1] != 'id')
    row = conn.execute(f'SELECT {cols} FROM {table} WHERE {selector}=?', (token,)).fetchone()
    conn.execute(f'DELETE FROM {table} WHERE {selector}=?', (token,))
    conn.execute(f'INSERT INTO {table} ({cols}) VALUES ({",".join("?" * len(row))})', tuple(row))


@pytest.mark.parametrize('case', [
    'recreated-session', 'recreated-user', 'reassigned', 'locked', 'deleted', 'muted',
    'role', 'workspace', 'missing-key', 'duplicate', 'direct-collision', 'worktree-owner', 'worktree-closed',
])
def test_after_git_before_approval_transaction(prepared, monkeypatch, case):
    aid, sid = prepared('external-owner')
    original = approvals.request

    def changed(**kwargs):
        # The slow Git read has completed. Change persisted state immediately
        # before the real approval transaction. Do not stub the authorization.
        if case == 'duplicate':
            identity('new-account', 'external-owner', 'plum', 'member', record=False)
        elif case == 'direct-collision':
            identity('external-owner', '', 'plum', 'member', record=False)
        else:
            with db.connect() as conn:
                if case == 'recreated-session':
                    _replace_row(conn, 'chat_sessions', 'session_id', sid)
                elif case == 'recreated-user':
                    _replace_row(conn, 'users', 'user_id', 'acct-owner')
                elif case == 'reassigned':
                    conn.execute("UPDATE chat_sessions SET owner_user_id='acct-member' WHERE session_id=?", (sid,))
                elif case == 'locked':
                    conn.execute("UPDATE chat_sessions SET locked=1 WHERE session_id=?", (sid,))
                elif case == 'missing-key':
                    conn.execute("DELETE FROM runtime_state_kv WHERE key='user_dek:acct-owner'")
                elif case == 'worktree-owner':
                    conn.execute("UPDATE agent_worktrees SET owner_user_id='acct-member' WHERE assignment_id=?", (aid,))
                elif case == 'worktree-closed':
                    conn.execute("UPDATE agent_worktrees SET status='decided' WHERE assignment_id=?", (aid,))
                else:
                    update = {'deleted': "deleted_at='t'", 'muted': 'muted=1',
                              'role': "role='member'", 'workspace': "workspace='plum'"}[case]
                    conn.execute(f"UPDATE users SET {update} WHERE user_id='acct-owner'")
                conn.commit()
        return original(**kwargs)

    monkeypatch.setattr(approvals, 'request', changed)
    result = request('acct-owner', aid, sid=sid)
    assert result.get('code') == 'INVALID_SCOPE', result
    assert contract._conn().execute("SELECT COUNT(*) FROM agent_approvals").fetchone()[0] == 0
    assert contract._conn().execute("SELECT COUNT(*) FROM agent_approval_audit").fetchone()[0] == 0


def test_other_writer_cannot_change_session_before_pending_insert(prepared, monkeypatch):
    import sqlite3
    from core.runtime import db_core

    aid, sid = prepared('external-owner')
    original = approvals.registered_owner
    attempts = []

    def competing_writer(conn, *args):
        registered = original(conn, *args)
        # A separate writer, after identity validation and before inserting the
        # pending approval. This must fail even in WAL mode.
        other = sqlite3.connect(str(db_core.DB_PATH), timeout=0)
        try:
            with pytest.raises(sqlite3.OperationalError, match='locked'):
                other.execute("UPDATE chat_sessions SET locked=1 WHERE session_id=?", (sid,))
            attempts.append(registered)
        finally:
            other.close()
        return registered

    monkeypatch.setattr(approvals, 'registered_owner', competing_writer)
    result = request('acct-owner', aid, sid=sid)
    assert attempts == ['external-owner']
    assert result['status'] == 'approval_requested'
    assert approvals.get(approval_id=result['approval']['approval_id'])['status'] == 'pending'
    assert contract._conn().execute("SELECT locked FROM chat_sessions WHERE session_id=?", (sid,)).fetchone()[0] == 0


def test_alias_cannot_self_approve_or_reopen_denied_request(prepared):
    aid, sid = prepared('external-owner')
    result = request('acct-owner', aid, sid=sid)
    approval = approvals.get(approval_id=result['approval']['approval_id'])
    kwargs = dict(approval_id=approval['approval_id'], digest=approval['args_digest'],
                  actor_session_id=sid, actor_user_id='external-owner')
    with pytest.raises(contract.ContractError) as err:
        approvals.decide(actor_kind='agent', decision='approve', **kwargs)
    assert err.value.code == 'POLICY_DENIED'
    assert approvals.get(approval_id=approval['approval_id'])['status'] == 'pending'
    approvals.decide(actor_kind='human', decision='deny', **kwargs)
    assert request('acct-owner', aid, sid=sid)['code'] == 'POLICY_DENIED'
    assert approvals.get(approval_id=approval['approval_id'])['status'] == 'denied'
    assert contract._conn().execute("SELECT COUNT(*) FROM agent_approvals").fetchone()[0] == 1


@pytest.mark.parametrize('case', ['locked', 'muted', 'duplicate', 'lost-key', 'agent-run'])
def test_unverifiable_binding_before_request_never_reaches_git(prepared, monkeypatch, case):
    from contextlib import nullcontext
    from core.runtime.db_agent_lease import agent_koersel_marker

    aid, sid = prepared('external-owner')
    monkeypatch.setattr(agent_integration, '_snapshot', lambda wt: pytest.fail('must not inspect Git'))
    if case == 'duplicate':
        identity('other-account', 'external-owner', 'different', 'member', record=False)
    elif case == 'muted':
        db.update_user_row('acct-owner', {'muted': 1})
    elif case == 'locked':
        with db.connect() as conn:
            conn.execute('UPDATE chat_sessions SET locked=1 WHERE session_id=?', (sid,))
            conn.commit()
    elif case == 'lost-key':
        with db.connect() as conn:
            # Even an unrelated unreadable alias could be a duplicate.
            conn.execute("DELETE FROM runtime_state_kv WHERE key='user_dek:acct-member'")
            conn.commit()
    with agent_koersel_marker() if case == 'agent-run' else nullcontext():
        assert request('acct-owner', aid, sid=sid)['code'] == 'INVALID_SCOPE'
    assert contract._conn().execute("SELECT COUNT(*) FROM agent_approvals").fetchone()[0] == 0


@pytest.mark.parametrize('context_user,context_session', [
    ('', ''), ('acct-member', ''), ('acct-owner', 'another-session'),
])
def test_unbound_or_mismatched_execution_context_cannot_switch_ids(prepared, context_user, context_session):
    aid, sid = prepared('external-owner')
    token = workspace_context.set_context(user_id=context_user, session_id=context_session, workspace_name='cedar')
    try:
        result = service.request_integration(owner_user_id='acct-owner', origin_session_id=sid,
                                             assignment_id=aid, target_ref='main')
    finally:
        workspace_context.reset_context(token)
    assert result['code'] == 'INVALID_SCOPE'
    assert contract._conn().execute("SELECT COUNT(*) FROM agent_approvals").fetchone()[0] == 0
