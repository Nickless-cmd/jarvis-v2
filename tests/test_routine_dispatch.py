"""Acceptance flows for Routine policy/presence routing."""
from __future__ import annotations

import pytest

from core.services.agentic_execution import AgenticTurn
from core.services.routine_types import RoutineCreate, RoutinePrincipal


@pytest.fixture(autouse=True)
def deterministic_user_keys(monkeypatch):
    import core.services.keyring_store as keyring_store

    monkeypatch.setattr(
        keyring_store,
        "get_user_key",
        lambda owner: (owner.encode("utf-8") + b"x" * 32)[:32],
    )


@pytest.fixture(autouse=True)
def frisk_indbakke(isolated_runtime):
    """`db_inbox` skal pege på den ISOLEREDE base, ikke den forrige tests.

    `db_inbox` binder `connect` ved import (`from core.runtime.db_core import
    connect`), så `isolated_runtime`s reload af `db_core` når ikke ind i den.
    Uden denne reload skriver rutine-dispatchen sin vækning i en base der ikke
    har `inbox_items` — og fejlen ser ud som en produktionsfejl («no such
    table») selv om det er fixturet der er stale.
    """
    import importlib

    import core.runtime.db_inbox as db_inbox

    importlib.reload(db_inbox)
    yield


def _run(isolated_runtime, *, owner="bjorn", mode="session", importance="normal"):
    from core.services.routine_service import RoutineService

    service = RoutineService(RoutinePrincipal(owner, role="member"))
    routine = service.create_and_activate(RoutineCreate(
        name="Rutine",
        instruction=b"Undersoeg og udfoer opgaven",
        capability_scope="chat",
        trigger_kind="schedule",
        execution_mode=mode,
        importance=importance,
        delivery_policy={"channel": "desk"},
    ))
    return service, routine, service.enqueue_run(
        routine.id, trigger_key="schedule:2026-10-26T08:00:00+00:00",
    )


def _forbid_background(monkeypatch, runner):
    monkeypatch.setattr(
        runner, "run_once", lambda _run_id: pytest.fail("fell back to background"),
    )


@pytest.mark.parametrize("session,presence,state,reason_code", [
    (("chat-bjorn", "valid"), ("busy", "active-run"), "waiting_presence", "busy"),
    (("chat-bjorn", "valid"), ("unknown", "x"), "waiting_presence", "unknown"),
    (("", "offline"), ("idle", ""), "waiting_session", "no_unique_verified_target"),
    (("", "unknown-owner"), ("idle", ""), "waiting_owner", "unknown_owner"),
])
def test_a_blocked_session_run_waits_visibly_without_fallback(
    isolated_runtime, monkeypatch, session, presence, state, reason_code,
):
    from core.runtime import db_inbox, db_routines
    from core.services import routine_dispatch
    from core.services.routine_runner import RoutineRunner

    service, _routine, run = _run(isolated_runtime)
    monkeypatch.setattr(routine_dispatch, "resolve_owner_session", lambda _o: session)
    monkeypatch.setattr(routine_dispatch, "runtime_presence", lambda _s: presence)
    runner = RoutineRunner()
    _forbid_background(monkeypatch, runner)

    assert runner.run_next().path == "pending"
    first = service.get_run_activation(run.run_id)
    assert (first["state"], first["reason_code"]) == (state, reason_code)
    assert first["execution_context"] == "in_session"
    assert first["session_policy"] == "latest_verified_owner_session"
    assert first["next_check_at"] > first["last_checked_at"]
    assert db_routines.get_run(run.run_id)["status"] == "queued"
    assert db_inbox.hent(bruger_id="bjorn", kilde_id="vaek-" + run.run_id) is None

    runner.run_next()
    second = service.get_run_activation(run.run_id)
    assert second["since"] == first["since"]
    assert second["last_checked_at"] > first["last_checked_at"]


def test_adaptive_never_picks_a_context(isolated_runtime, monkeypatch):
    from core.services import routine_dispatch
    from core.services.routine_runner import RoutineRunner

    service, _routine, run = _run(isolated_runtime, mode="adaptive")
    monkeypatch.setattr(
        routine_dispatch, "resolve_owner_session",
        lambda _o: pytest.fail("adaptive resolved a session"),
    )
    runner = RoutineRunner()
    _forbid_background(monkeypatch, runner)

    assert runner.run_next().reason == "adaptive-requires-choice"
    activation = service.get_run_activation(run.run_id)
    assert activation["state"] == "waiting_configuration"
    assert activation["reason_code"] == "adaptive_requires_choice"


def test_session_changing_before_claim_starts_nothing(isolated_runtime, monkeypatch):
    from core.runtime import db_inbox, db_routines
    from core.services import routine_dispatch
    from core.services.routine_runner import RoutineRunner

    service, _routine, run = _run(isolated_runtime)
    answers = iter([("chat-bjorn", "valid"), ("", "offline")])
    monkeypatch.setattr(
        routine_dispatch, "resolve_owner_session", lambda _o: next(answers),
    )
    monkeypatch.setattr(routine_dispatch, "runtime_presence", lambda _s: ("idle", ""))

    assert RoutineRunner().run_next().reason == "session-verification-changed"
    assert service.get_run_activation(run.run_id)["reason_code"] == "verification_changed"
    assert db_routines.get_run(run.run_id)["status"] == "queued"
    assert db_inbox.hent(bruger_id="bjorn", kilde_id="vaek-" + run.run_id) is None


def test_activation_state_is_owner_scoped_and_erased_with_the_routine(
    isolated_runtime, monkeypatch,
):
    from core.runtime import db_routine_activation, db_routines
    from core.services import routine_dispatch
    from core.services.routine_authorization import RoutineForbidden
    from core.services.routine_runner import RoutineRunner
    from core.services.routine_service import RoutineService

    _service, routine, run = _run(isolated_runtime)
    monkeypatch.setattr(
        routine_dispatch, "resolve_owner_session", lambda _o: ("", "offline"),
    )
    RoutineRunner().run_next()

    other = RoutineService(RoutinePrincipal("michelle", role="member"))
    with pytest.raises(RoutineForbidden):
        other.get_run_activation(run.run_id)
    assert db_routines.delete_routine_content(routine.id) is True
    assert db_routine_activation.get_activation(run.run_id) is None


def test_b_idle_jarvis_executes_in_verified_session_once(
    isolated_runtime, monkeypatch,
):
    from core.runtime import db_inbox, db_routines
    from core.services import routine_dispatch
    from core.services.routine_runner import RoutineRunner

    service, routine, run = _run(isolated_runtime)
    monkeypatch.setattr(
        routine_dispatch, "resolve_owner_session", lambda _owner: ("chat-bjorn", "valid"),
    )
    monkeypatch.setattr(
        routine_dispatch, "runtime_presence", lambda _sid: ("idle", ""),
    )
    runner = RoutineRunner()
    monkeypatch.setattr(
        runner, "run_once", lambda _run_id: pytest.fail("unnecessary background run"),
    )

    outcome = runner.run_next()
    assert outcome.path == "session"
    # VÆKNINGEN LANDER I INDBakken (11/11-2026) — rutinen starter ikke selv
    # runnet. Posten bærer opgavens id, så afregningen kan finde tilbage.
    post = db_inbox.hent(bruger_id="bjorn", kilde_id="vaek-" + run.run_id)
    assert post is not None, "vækningen blev ikke lagt i indbakken"
    assert post["task_id"] == run.run_id
    assert post["session_id"] == "chat-bjorn"
    assert post["origin"] == "routine"
    assert "ROUTINE WAKEUP" in post["beskrivelse"]
    # Sessionen er gemt på rækken, så reconcileren kan skrive evidence-JSON.
    raekke = db_routines.get_run(run.run_id, decrypt_for="bjorn")
    assert raekke["session_id"] == "chat-bjorn"
    activation = service.get_run_activation(run.run_id)
    assert activation["state"] == "activation_claimed"
    assert activation["next_check_at"] == ""
    # The occurrence is already leased, so a second worker cannot execute it.
    assert runner.run_next() is None
    assert service.list_runs(routine.id)[0].run_id == run.run_id


def test_c_offline_member_never_uses_another_users_session(
    isolated_runtime, monkeypatch,
):
    from core.services import routine_dispatch
    from core.services.routine_runner import RoutineRunner

    _service, _routine, _queued = _run(isolated_runtime, owner="michelle")
    asked = []
    monkeypatch.setattr(
        routine_dispatch, "resolve_owner_session",
        lambda owner: asked.append(owner) or ("", "offline"),
    )
    runner = RoutineRunner()
    _forbid_background(monkeypatch, runner)

    assert runner.run_next().reason == "no-valid-session"
    assert asked == ["michelle"]


class _SuccessDriver:
    def complete(self, _request):
        return AgenticTurn(text="kritisk evidens")


def test_d_critical_background_result_is_durable_and_escalated(
    isolated_runtime, monkeypatch,
):
    from core.runtime import db_routines
    from core.services.routine_runner import RoutineRunner

    _service, _routine, run = _run(
        isolated_runtime, mode="background", importance="critical",
    )
    inbox = []
    monkeypatch.setattr(
        "core.services.inbox_state.registrer_kilde",
        lambda **kwargs: inbox.append(kwargs) or {"status": "ok"},
    )

    result = RoutineRunner(driver=_SuccessDriver()).run_next()
    stored = db_routines.get_run(run.run_id, decrypt_for="bjorn")
    assert result.status == "succeeded"
    assert stored["status"] == "succeeded"
    assert stored["result"] == b"kritisk evidens"
    assert inbox[-1]["bloker"] is True
    assert run.run_id in inbox[-1]["beskrivelse"]


def test_unknown_presence_or_owner_never_opens_execution(
    isolated_runtime, monkeypatch,
):
    from core.services import routine_dispatch
    from core.services.routine_runner import RoutineRunner

    _service, _routine, run = _run(isolated_runtime)
    runner = RoutineRunner()
    monkeypatch.setattr(
        runner, "run_once", lambda _run_id: pytest.fail("fail-closed route executed"),
    )
    monkeypatch.setattr(
        routine_dispatch, "resolve_owner_session", lambda _owner: ("", "unknown-owner"),
    )
    assert runner.run_next().reason == "unknown-owner"

    monkeypatch.setattr(
        routine_dispatch, "resolve_owner_session", lambda _owner: ("chat-bjorn", "valid"),
    )
    monkeypatch.setattr(
        routine_dispatch, "runtime_presence", lambda _sid: ("unknown", "sensor-failed"),
    )
    outcome = runner.run_next()
    assert outcome.run_id == run.run_id
    assert outcome.reason == "sensor-failed"


def test_schedule_occurrence_idempotency_is_shared_by_both_paths(isolated_runtime):
    service, routine, run = _run(isolated_runtime)
    replay = service.enqueue_run(
        routine.id, trigger_key="schedule:2026-10-26T08:00:00+00:00",
    )
    assert replay.run_id == run.run_id
    assert len(service.list_runs(routine.id)) == 1


def test_presence_er_sessions_lokal_ikke_global(monkeypatch):
    """En kørsel i ÉN session må ikke gøre en ANDEN sessions rutine «busy».

    Målt 29/10-2026: vagten spurgte ``levende_koersler()`` — som svarer sandt
    for enhver kørsel i processen. En almindelig samtale kl. 05:00 gjorde
    Michelles og Mikkels morgenbriefe «busy», og de lå i kø i seks dage mens
    deres fire ugentlige briefs så sunde ud i basen.
    """
    from core.services import in_flight_runs, wakeup_dispatcher
    from core.services import routine_dispatch

    monkeypatch.setattr(
        in_flight_runs, "levende_koersler",
        lambda: [{"run_id": "visible-x", "session_id": "chat-A"}],
    )
    monkeypatch.setattr(wakeup_dispatcher, "_active_turn_blocks", lambda _sid: "")

    assert routine_dispatch.runtime_presence("chat-A") == ("busy", "active-run")
    assert routine_dispatch.runtime_presence("chat-B") == ("idle", "")


def test_presence_unknown_naar_sensor_fejler(monkeypatch):
    """Kan presence ikke måles, er svaret «ved ikke» — aldrig «ledig»."""
    from core.services import in_flight_runs
    from core.services import routine_dispatch

    def _braek():
        raise RuntimeError("sensor nede")

    monkeypatch.setattr(in_flight_runs, "levende_koersler", _braek)
    assert routine_dispatch.runtime_presence("chat-A") == ("unknown", "presence-unavailable")


def test_configuration_waits_do_not_starve_the_queue(isolated_runtime, monkeypatch):
    from core.services import routine_runner

    monkeypatch.setattr(routine_runner, "_ROUTE_CANDIDATES_PER_TICK", 1)
    _service, _routine, blocked = _run(isolated_runtime, mode="adaptive")
    _service, _routine, healthy = _run(isolated_runtime, mode="background")
    runner = routine_runner.RoutineRunner()
    executed = []
    monkeypatch.setattr(runner, "run_once", lambda run_id: executed.append(run_id) or "done")

    assert runner.run_next().run_id == blocked.run_id
    assert runner.run_next() == "done"
    assert executed == [healthy.run_id]
