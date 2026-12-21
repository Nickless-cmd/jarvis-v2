"""Baggrundsrutiner skal kunne routes igen efter rev3.

Målt 21/12-2026: rev3 (4352c412e) fjernede background-vejen i
``routine_dispatch.route_next`` og parkerede ALLE user_private
background-rutiner i ``waiting_configuration`` med
``legacy_background_requires_repair``. 86 af 88 rutiner i recurring_tasks er
background, og de migrerede rutiner i routines-tabellen stod stille.

Vejen tilbage kræver de samme fail-closed kontroller som system-ruten:
rutinen skal være aktiv, ejet af owner og principalen skal have RUN-tilladelse.
"""
from __future__ import annotations

import pytest

from core.services.routine_types import AccessScope, RoutinePrincipal


@pytest.fixture(autouse=True)
def _ryd_koeen(isolated_runtime):
    """Hver test skal se sin EGEN kø — isolated_runtime deler DB i denne fil."""
    from core.runtime.db_core import connect

    with connect() as conn:
        if conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='routine_runs'"
        ).fetchone():
            conn.execute("UPDATE routine_runs SET status='cancelled' WHERE status='queued'")
    yield


@pytest.fixture(autouse=True)
def deterministic_user_keys(monkeypatch):
    import core.services.keyring_store as keyring_store

    monkeypatch.setattr(
        keyring_store,
        "get_user_key",
        lambda owner: (owner.encode("utf-8") + b"x" * 32)[:32],
    )


def _background_routine(owner: str, *, status: str = "active") -> str:
    from core.runtime import db_routines

    row = db_routines.create_routine(
        owner_user_id=owner,
        access_scope=AccessScope.USER_PRIVATE.value,
        name="Natlig baggrundsroutine",
        instruction=b"Undersoeg og udfoer opgaven",
        capability_scope="chat",
        trigger_kind="interval",
        trigger_config={"minutes": 60},
        permission_policy={},
        delivery_policy={"classification": {"execution_mode": "background"}},
        inbox_policy={},
        retention_policy={},
        failure_policy={},
        status=status,
    )
    return str(row["routine_id"])


def _run(routine_id: str) -> str:
    from core.runtime import db_routines

    row = db_routines.create_run(
        routine_id=routine_id,
        idempotency_key=f"interval:{routine_id}:2026-12-21T18:00:00+00:00",
    )
    return str(row["run_id"])


def _owner(isolated_runtime) -> str:
    from core.runtime import db

    uid = "owner-bg-1"
    if db.get_user_row(uid) is None:
        db.insert_user_row(
            user_id=uid, email_hash=uid, email_enc=b"", name=uid,
            role="owner", workspace="bjorn", password_hash="x",
            discord_id_enc=b"", totp_seed_enc=b"",
            created_at="2026-12-21T00:00:00+00:00",
            updated_at="2026-12-21T00:00:00+00:00",
        )
    return uid


def test_background_routine_runs_isolated_again(isolated_runtime, monkeypatch):
    from core.services import routine_dispatch
    from core.services.routine_runner import RoutineRunner

    owner = _owner(isolated_runtime)
    routine_id = _background_routine(owner)
    run_id = _run(routine_id)

    runner = RoutineRunner()
    executed: list[str] = []
    monkeypatch.setattr(
        runner, "run_once",
        lambda rid, **kw: executed.append((rid, kw)) or "done",
    )

    outcome = routine_dispatch.route_next(runner)
    assert executed == [(run_id, {"allow_user_private": True})]
    assert outcome == "done"


def test_inactive_background_routine_waits_without_running(
    isolated_runtime, monkeypatch,
):
    from core.services import routine_dispatch
    from core.services.routine_runner import RoutineRunner

    owner = _owner(isolated_runtime)
    routine_id = _background_routine(owner, status="paused")
    _run(routine_id)

    runner = RoutineRunner()
    monkeypatch.setattr(
        runner, "run_once",
        lambda _rid, **kw: pytest.fail("inaktiv rutine maa ikke koere"),
    )

    outcome = routine_dispatch.route_next(runner)
    assert outcome.path == "pending"
    assert outcome.reason == "background-routine-unauthorized"


def test_run_once_still_refuses_user_private_without_the_flag(
    isolated_runtime, monkeypatch,
):
    """Flaget er den eneste vej ind: uden det afvises user_private som før."""
    from core.services.routine_authorization import RoutineForbidden
    from core.services.routine_runner import RoutineRunner

    owner = _owner(isolated_runtime)
    routine_id = _background_routine(owner)
    run_id = _run(routine_id)

    runner = RoutineRunner()
    monkeypatch.setattr(
        runner, "repository", type(
            "Repo", (), {"claim": lambda *_a, **_kw: None},
        )(),
    )

    with pytest.raises(RoutineForbidden):
        runner.run_once(run_id)

    # Med flaget slipper den forbi autorisationschecken (og fejler først på
    # at lease er optaget — ikke på RoutineForbidden).
    from core.services.routine_runner import StaleRoutineLease

    with pytest.raises(StaleRoutineLease):
        runner.run_once(run_id, allow_user_private=True)


def test_background_routine_without_authorized_owner_never_runs(
    isolated_runtime, monkeypatch,
):
    from core.services import routine_dispatch
    from core.services.routine_runner import RoutineRunner

    owner = _owner(isolated_runtime)
    routine_id = _background_routine(owner)
    _run(routine_id)

    runner = RoutineRunner()
    monkeypatch.setattr(
        runner, "run_once",
        lambda _rid, **kw: pytest.fail("uautoriseret rutine maa ikke koere"),
    )
    import core.services.routine_identity as identity

    monkeypatch.setattr(
        identity,
        "resolve_principal",
        lambda _owner: RoutinePrincipal("other-user", role="member", actor_kind="user"),
    )

    outcome = routine_dispatch.route_next(runner)
    assert outcome.path == "pending"
    assert outcome.reason == "background-owner-revoked"
