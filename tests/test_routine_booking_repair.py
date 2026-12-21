"""Explicit repair binder legacy baggrundsrutiner til en rigtig session.

Målt 21/12-2026: alle 6 aktive user_private rutiner stod med
``execution_mode: background`` og ingen booking. Rev3 tillader ikke background
for brugere, og ``preserve_booking_on_update`` afviser normal redigering —
derfor denne eksplicitte repair-vej.
"""
from __future__ import annotations

import pytest

from core.services.routine_types import AccessScope


@pytest.fixture(autouse=True)
def deterministic_user_keys(monkeypatch):
    import core.services.keyring_store as keyring_store

    monkeypatch.setattr(
        keyring_store, "get_user_key",
        lambda owner: (owner.encode("utf-8") + b"x" * 32)[:32],
    )


def _owner(role: str = "owner", workspace: str = "bjorn") -> str:
    from core.runtime import db

    uid = f"owner-{role}-1"
    if db.get_user_row(uid) is None:
        db.insert_user_row(
            user_id=uid, email_hash=uid, email_enc=b"", name=uid, role=role,
            workspace=workspace, password_hash="x", discord_id_enc=b"",
            totp_seed_enc=b"", created_at="2026-12-21T00:00:00+00:00",
            updated_at="2026-12-21T00:00:00+00:00",
        )
    return uid


def _session(owner: str, *, kind: str = "chat") -> str:
    from core.identity import workspace_context as ctx
    from core.runtime import db
    from core.services import chat_sessions

    user = db.get_user_row(owner)
    token = ctx.set_context(
        workspace_name=user["workspace"], user_id=owner, role=user["role"], channel="desk",
    )
    try:
        return str(chat_sessions.create_chat_session(
            kind=kind,
            workspace_kind="container" if kind == "code" else None,
            workspace_root="/fixture/X" if kind == "code" else None,
        )["id"])
    finally:
        ctx.reset_context(token)


def _legacy_routine(owner: str, *, capability_scope: str = "chat") -> str:
    from core.runtime import db_routines

    row = db_routines.create_routine(
        owner_user_id=owner,
        access_scope=AccessScope.USER_PRIVATE.value,
        name="Legacy baggrundsrutine",
        instruction=b"Undersoeg og udfoer opgaven",
        capability_scope=capability_scope,
        trigger_kind="interval",
        trigger_config={"minutes": 1440},
        permission_policy={},
        delivery_policy={"classification": {"execution_mode": "background"}},
        inbox_policy={},
        retention_policy={},
        failure_policy={},
        status="active",
    )
    return str(row["routine_id"])


def test_repair_binds_legacy_routine_to_exact_session(isolated_runtime):
    from core.runtime import db_routines
    from core.services.routine_booking_repair import repair_routine_home

    owner = _owner()
    session_id = _session(owner)
    routine_id = _legacy_routine(owner)

    result = repair_routine_home(
        routine_id, owner_user_id=owner, origin_session_id=session_id, apply=True,
    )
    assert result["status"] == "repaired", result
    assert result["admitted"] is True, result
    assert result["version_after"] == result["version_before"] + 1

    stored = db_routines.get_routine(routine_id, decrypt_for=owner)
    policy = stored["delivery_policy"]
    assert policy["classification"]["execution_mode"] == "session"
    assert policy["booking"]["scope"]["session_id"] == session_id
    assert policy["booking"]["home_choice"] == "CURRENT_SESSION"
    assert stored["workspace"]["name"] == "bjorn"


def test_repair_is_idempotent(isolated_runtime):
    from core.services.routine_booking_repair import repair_routine_home

    owner = _owner()
    session_id = _session(owner)
    routine_id = _legacy_routine(owner)

    first = repair_routine_home(
        routine_id, owner_user_id=owner, origin_session_id=session_id, apply=True,
    )
    assert first["status"] == "repaired"
    second = repair_routine_home(
        routine_id, owner_user_id=owner, origin_session_id=session_id, apply=True,
    )
    assert second["status"] == "already_bound", second
    assert second["admitted"] is True


def test_dry_run_writes_nothing(isolated_runtime):
    from core.runtime import db_routines
    from core.services.routine_booking_repair import repair_routine_home

    owner = _owner()
    session_id = _session(owner)
    routine_id = _legacy_routine(owner)
    before = int(db_routines.get_routine(routine_id)["version"])

    result = repair_routine_home(
        routine_id, owner_user_id=owner, origin_session_id=session_id, apply=False,
    )
    assert result["status"] == "dry_run", result
    assert int(db_routines.get_routine(routine_id)["version"]) == before


def test_repair_refuses_unowned_or_wrong_domain_session(isolated_runtime):
    from core.services.routine_booking_repair import repair_routine_home

    owner = _owner()
    other = _owner(role="member", workspace="mikkel")
    routine_id = _legacy_routine(owner, capability_scope="chat")

    foreign = _session(other)
    assert repair_routine_home(
        routine_id, owner_user_id=owner, origin_session_id=foreign, apply=True,
    )["reason"] == "invalid_origin_session"

    code_session = _session(owner, kind="code")
    assert repair_routine_home(
        routine_id, owner_user_id=owner, origin_session_id=code_session, apply=True,
    )["reason"] == "domain_mismatch"


def test_partner_role_is_admitted(isolated_runtime):
    """partner er husstandsrolle (rang over member) og skal kunne bookes som member."""
    from core.runtime import db_routines
    from core.services.routine_booking_repair import repair_routine_home

    owner = _owner(role="partner", workspace="michelle")
    session_id = _session(owner)
    routine_id = _legacy_routine(owner)

    result = repair_routine_home(
        routine_id, owner_user_id=owner, origin_session_id=session_id, apply=True,
    )
    assert result["status"] == "repaired", result
    assert result["admitted"] is True, result

    stored = db_routines.get_routine(routine_id, decrypt_for=owner)
    assert stored["delivery_policy"]["classification"]["execution_mode"] == "session"
    assert stored["delivery_policy"]["booking"]["booked_role"] == "partner"
    assert stored["delivery_policy"]["booking"]["scope"]["session_id"] == session_id


def _repaired_routine(owner: str) -> tuple[str, str]:
    from core.services.routine_booking_repair import repair_routine_home

    session_id = _session(owner)
    routine_id = _legacy_routine(owner)
    result = repair_routine_home(
        routine_id, owner_user_id=owner, origin_session_id=session_id, apply=True,
    )
    assert result["status"] == "repaired", result
    return routine_id, session_id


def test_rebind_moves_routine_to_own_dedicated_session(isolated_runtime):
    from core.runtime import db_routines
    from core.services.routine_booking_repair import rebind_routine_to_dedicated_home
    from core.services.routine_session import routine_session_id

    owner = _owner()
    routine_id, origin_session = _repaired_routine(owner)

    result = rebind_routine_to_dedicated_home(routine_id, owner_user_id=owner, apply=True)
    assert result["status"] == "rebound", result
    assert result["admitted"] is True, result
    dedicated = routine_session_id(routine_id)
    assert result["session_id"] == dedicated
    assert result["origin_session_id"] == origin_session
    assert result["revision_before"] == 1

    stored = db_routines.get_routine(routine_id, decrypt_for=owner)
    booking = stored["delivery_policy"]["booking"]
    assert booking["home_choice"] == "NEW_DEDICATED_SESSION"
    assert booking["scope"]["session_id"] == dedicated
    assert booking["origin_scope"]["session_id"] == origin_session
    assert booking["revision"] == 2
    assert booking["lineage"] == f"authenticated-session:{origin_session}"

    from core.runtime.db_core import connect

    with connect() as conn:
        row = conn.execute(
            "SELECT owner_user_id, kind, workspace_kind, workspace_root, archived "
            "FROM chat_sessions WHERE session_id=?", (dedicated,),
        ).fetchone()
    assert row is not None and row["owner_user_id"] == owner
    assert row["kind"] == "chat" and int(row["archived"] or 0) == 0


def test_rebind_is_idempotent(isolated_runtime):
    from core.services.routine_booking_repair import rebind_routine_to_dedicated_home

    owner = _owner()
    routine_id, _ = _repaired_routine(owner)
    first = rebind_routine_to_dedicated_home(routine_id, owner_user_id=owner, apply=True)
    assert first["status"] == "rebound", first
    second = rebind_routine_to_dedicated_home(routine_id, owner_user_id=owner, apply=True)
    assert second["status"] == "already_bound", second
    assert second["admitted"] is True


def test_rebind_dry_run_writes_nothing(isolated_runtime):
    from core.runtime import db_routines
    from core.services.routine_booking_repair import rebind_routine_to_dedicated_home

    owner = _owner()
    routine_id, _ = _repaired_routine(owner)
    before = int(db_routines.get_routine(routine_id)["version"])

    result = rebind_routine_to_dedicated_home(routine_id, owner_user_id=owner, apply=False)
    assert result["status"] == "dry_run", result
    assert int(db_routines.get_routine(routine_id)["version"]) == before
    assert db_routines.get_routine(routine_id, decrypt_for=owner)["delivery_policy"]["booking"]["home_choice"] == "CURRENT_SESSION"


def test_rebind_refuses_foreign_dedicated_session(isolated_runtime):
    from core.runtime.db_core import connect
    from core.services.routine_booking_repair import rebind_routine_to_dedicated_home
    from core.services.routine_session import routine_session_id

    owner = _owner()
    other = _owner(role="member", workspace="mikkel")
    routine_id, _ = _repaired_routine(owner)
    with connect() as conn:
        conn.execute(
            "INSERT INTO chat_sessions (session_id,title,created_at,updated_at,kind,"
            "owner_user_id,archived) VALUES (?,?,?,?,?,?,0)",
            (routine_session_id(routine_id), "fremmed", "2026-12-21T00:00:00+00:00",
             "2026-12-21T00:00:00+00:00", "chat", other),
        )
        conn.commit()

    result = rebind_routine_to_dedicated_home(routine_id, owner_user_id=owner, apply=True)
    assert result["status"] == "refused", result
    assert result["reason"] == "dedicated_session_owned_by_other"
