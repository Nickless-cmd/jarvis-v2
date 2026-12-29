"""An external requester never substitutes for the verified recurring owner."""
from uuid import uuid4

import pytest

from tests.test_routine_fence_reconcile import park_world  # noqa: F401
from tests.test_routine_session_fence import _check_competing_claims, _check_idle_poll, _check_single_start, _pair

_ALIAS = "4242424242"


def _linked(world, monkeypatch, outcome="completed"):
    from core.identity import user_db
    from core.runtime import db
    from core.services.routine_migration import resolve_canonical_identity

    monkeypatch.setenv("JARVIS_ROUTINES_CUTOVER", "recurring:rec-test")
    uid = world[0]["user_id"]
    assert db.update_user_row(uid, {"discord_id_enc": user_db._enc(uid, _ALIAS)})
    assert resolve_canonical_identity(_ALIAS) == uid
    from core.services.routine_reconciler import RoutineReconciler
    from core.runtime import db_routines
    pair = _pair(world, outcome, migrated=True, requester=_ALIAS)
    rid, old, fresh = pair
    for _ in range(2):
        assert RoutineReconciler().reconcile_once() == 1
        assert db_routines.get_run(rid)["status"] == "running"
        assert db_routines.find_inbox_post_readonly(uid, old["kilde_id"]) == old
    print("old", old["admission_state"], old["admission_reason"], "run", db_routines.get_run(rid)["status"], "new", fresh["admission_state"])
    return pair


@pytest.mark.parametrize("outcome", ["completed", "interrupted"])
def test_unique_active_requester_can_start_only_the_new_occurrence(park_world, monkeypatch, outcome):  # noqa: F811
    _check_single_start(_linked(park_world, monkeypatch, outcome), outcome)


@pytest.mark.parametrize("outcome", ["completed", "interrupted"])
def test_unique_alias_allows_one_idle_start(park_world, monkeypatch, outcome):  # noqa: F811
    _check_idle_poll(_linked(park_world, monkeypatch, outcome), monkeypatch)


@pytest.mark.parametrize("outcome", ["completed", "interrupted"])
def test_competing_alias_claims_have_one_winner(park_world, monkeypatch, outcome):  # noqa: F811
    _check_competing_claims(_linked(park_world, monkeypatch, outcome))


@pytest.mark.parametrize("damage", [
    "duplicate", "unreadable", "missing_key", "canonical_collision", "other_account", "cutover",
    "UPDATE users SET deleted_at='2026-01-01'",
    "UPDATE users SET discord_id_enc=x'01'",
    "UPDATE recurring_tasks SET verified_owner_user_id='other'",
    "UPDATE recurring_tasks SET session_id='other'",
    "UPDATE recurring_tasks SET user_id='4444444444'",
    "UPDATE recurring_tasks SET status='cancelled'",
    "UPDATE recurring_tasks SET last_fired_at=''",
    "UPDATE recurring_tasks SET next_fire_at=last_fired_at",
    "UPDATE visible_runs SET status='running',finished_at=''",
    "UPDATE routine_tool_effects SET status='dispatching'",
    "UPDATE routine_runs SET finished_at=updated_at WHERE status='queued'",
])
def test_requester_does_not_replace_active_unique_owner_or_occurrence_proof(park_world, monkeypatch, damage):  # noqa: F811
    from core.identity import user_db
    from core.runtime import db, db_core, db_inbox_admission as adm, db_routines

    rid, old, fresh = _linked(park_world, monkeypatch)
    if damage.startswith("UPDATE"):
        with db_core.connect() as conn:
            assert conn.execute(damage).rowcount > 0
    elif damage == "cutover":
        monkeypatch.setenv("JARVIS_ROUTINES_CUTOVER", "")
    else:
        other = user_db.create_user(email="other@example.test", name="Other", password=uuid4().hex)
        uid = other["user_id"]
        alias = _ALIAS if damage == "duplicate" else "4343434343"
        blob = b"invalid" if damage == "unreadable" else user_db._enc(uid, alias)
        assert db.update_user_row(uid, {"discord_id_enc": blob})
        with db_core.connect() as conn:
            if damage == "canonical_collision":
                assert conn.execute("UPDATE users SET user_id=? WHERE user_id=?", (_ALIAS, uid)).rowcount == 1
            if damage == "missing_key":
                assert conn.execute("DELETE FROM runtime_state_kv WHERE key=?", ("user_dek:" + uid,)).rowcount == 1
            if damage == "other_account":
                assert conn.execute("UPDATE recurring_tasks SET user_id=?", (alias,)).rowcount == 1
    before = db_routines.get_run(rid)
    reason = "unbound" if damage.startswith("UPDATE users SET deleted_at=") else "session_claimed"
    assert adm.claim_item(fresh) == {"status": "denied", "reason": reason}
    assert db_routines.get_run(rid) == before
    if reason == "unbound":
        fresh = {**fresh, "admission_reason": reason}
    for post in (old, fresh):
        assert db_routines.find_inbox_post_readonly(post["bruger_id"], post["kilde_id"]) == post
    if damage == "missing_key":
        with db_core.connect() as conn:
            assert not conn.execute("SELECT 1 FROM runtime_state_kv WHERE key=?", ("user_dek:" + uid,)).fetchone()


def test_lookup_uses_only_existing_data_and_refuses_partial_registry(park_world, monkeypatch):  # noqa: F811
    from core.identity import user_db
    from core.runtime import db_core
    from core.runtime.db_routine_inbox import _verified_recurring_alias
    from core.services import keyring_store

    uid = park_world[0]["user_id"]
    _linked(park_world, monkeypatch)
    other = user_db.create_user(email="other@example.test", name="Other", password=uuid4().hex)
    other_id = other["user_id"]
    ciphertext = user_db._enc(other_id, "4343434343")
    monkeypatch.setattr(keyring_store, "_keyring", lambda: pytest.fail("No OS keyring probe during a claim"))
    with db_core.connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            assert conn.execute("UPDATE users SET discord_id_enc=? WHERE user_id=?", (ciphertext, other_id)).rowcount == 1
            before = conn.total_changes
            assert _verified_recurring_alias(conn, uid, _ALIAS)
            assert not _verified_recurring_alias(conn, uid, "4343434343")
            assert not _verified_recurring_alias(conn, uid, "")
            assert not _verified_recurring_alias(conn, uid, " " + _ALIAS)
            assert conn.total_changes == before
            conn.executemany(
                "INSERT INTO users(user_id,email_hash,email_enc,name,workspace,created_at,updated_at) "
                "VALUES(?,?,x'','fixture','fixture','','')",
                [(f"fixture-{i}", f"fixture-{i}") for i in range(129)],
            )
            assert not _verified_recurring_alias(conn, uid, _ALIAS)
            assert conn.in_transaction
        finally:
            conn.rollback()
