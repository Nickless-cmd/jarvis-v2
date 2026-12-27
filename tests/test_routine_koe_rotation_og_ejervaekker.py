"""Køen må ikke sulte bag evigt-pending kørsler, og vækkeren må dække alle ejere.
"""
from __future__ import annotations


def _rutine(db_routines, navn: str) -> dict:
    return db_routines.create_routine(
        owner_user_id="u1",
        access_scope="user_private",
        name=navn,
        instruction=b"x",
        capability_scope="chat",
        trigger_kind="manual",
        trigger_config={},
        permission_policy={},
        delivery_policy={},
        inbox_policy={},
        retention_policy={},
        failure_policy={},
    )


def test_ny_koersel_kommer_foer_ti_pending_koersler(isolated_runtime, monkeypatch):
    """Ti nyligt-forsøgte kørsler må ikke fylde vinduet for de øvrige."""
    import core.services.keyring_store as keyring_store
    from core.runtime import db_routine_activation, db_routines

    monkeypatch.setattr(keyring_store, "get_user_key", lambda _owner: b"x" * 32)
    r = _rutine(db_routines, "A")
    runs = [
        db_routines.create_run(routine_id=r["routine_id"], idempotency_key=f"k{i}")
        for i in range(11)
    ]
    for run in runs[:10]:
        db_routine_activation.record_activation(
            run["run_id"],
            state="waiting_presence",
            reason_code="awaiting_inbox_admission",
            execution_context="in_session",
            session_policy="persisted_exact_home",
        )

    valgt = db_routines.next_queued_run()
    assert valgt is not None
    assert valgt["run_id"] == runs[10]["run_id"], (
        "den nyeste kørsel blev aldrig forsøgt — ti evigt-pending fyldte vinduet"
    )


def test_vaekkeren_daekker_alle_ejere_med_aabne_bundne_poster(
    isolated_runtime, monkeypatch,
):
    """Vækkeren må ikke kun se standard-workspacets ejer."""
    from core.runtime import db_inbox
    from core.services import inbox_idle_waker

    monkeypatch.setattr(db_inbox, "_skema_klar", False)
    monkeypatch.setattr(inbox_idle_waker, "_poll_nexus", lambda: None)
    with db_inbox.connect() as conn:
        db_inbox._ensure_skema(conn)
        for owner, kid in (("u1", "k1"), ("u2", "k2")):
            conn.execute(
                "INSERT INTO inbox_items (bruger_id,kildetype,kilde_id,created_at,beskrivelse,"
                "session_id,verificeret_ejer,origin,task_id,permission_session,tool_scope,"
                "max_tool_calls,max_seconds,importance,binding_json,binding_version,"
                "payload_hash,admission_state,admission_reason,expires_at) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    owner, "vaekning", kid, "2026-12-27T00:00:00+00:00", "t",
                    f"s-{owner}", "jarvis", "routine", f"run-{owner}", f"s-{owner}",
                    "chat", 0, 0.0, "normal", "{}", 1, "h", "bound", "authorized", "",
                ),
            )
        conn.commit()

    monkeypatch.setattr("core.services.runtime_guard.laes_anon_bytes", lambda: 0)
    monkeypatch.setattr("core.services.in_flight_runs.levende_koersler", lambda: [])
    kaldt: list[str] = []
    monkeypatch.setattr(
        inbox_idle_waker,
        "vaek_paa_aabne_poster",
        lambda *, bruger_id, _nexus_checked, _budget: (kaldt.append(bruger_id), {"status": "ok", "vaekket": 0})[1],
    )
    inbox_idle_waker.vaek_alle_ejere()
    assert set(kaldt) == {"u1", "u2"}, "vækkeren dækkede ikke alle ejere med åbne poster"

    with db_inbox.connect() as conn:
        conn.execute("UPDATE inbox_items SET admission_state='needs_reconcile' WHERE bruger_id='u1'")
        conn.execute("UPDATE inbox_items SET admission_state='accepted' WHERE bruger_id='u2'")
        conn.commit()
    kaldt.clear()
    inbox_idle_waker.vaek_alle_ejere()
    assert sorted(kaldt) == ["u1", "u2"]
    budgets = []
    def record(*, _budget, **kwargs):
        budgets.append(_budget)
        return {"vaekket": _budget}
    monkeypatch.setattr(inbox_idle_waker, "vaek_paa_aabne_poster", record)
    assert inbox_idle_waker.vaek_alle_ejere()["vaekket"] == inbox_idle_waker.MAKS_PR_RUNDE
    assert budgets == [inbox_idle_waker.MAKS_PR_RUNDE, 0]
    monkeypatch.setattr("core.services.in_flight_runs.levende_koersler", lambda: [{"kind": "autonomous"}])
    assert inbox_idle_waker.vaek_alle_ejere()["vaekket"] == inbox_idle_waker.MAKS_PR_RUNDE - 1
    monkeypatch.setattr("core.services.runtime_guard.laes_anon_bytes", lambda: 5 * 1024**3)
    assert inbox_idle_waker.vaek_alle_ejere()["vaekket"] == 0
    assert budgets[-2:] == [0, 0]


def test_nexus_poll_once_even_without_bound_items(isolated_runtime, monkeypatch):
    from core.services import inbox_idle_waker, nexus_inbox_routine, nexus_response_gate

    from core.runtime import db_inbox

    monkeypatch.setattr(db_inbox, "_skema_klar", False)
    calls = []
    monkeypatch.setattr(nexus_response_gate, "reconcile", lambda: calls.append("gate"))
    monkeypatch.setattr(nexus_inbox_routine, "_ejer_bruger", lambda: "primary")
    monkeypatch.setattr(nexus_inbox_routine, "behandl_ventende",
                        lambda **kw: calls.append(kw["bruger_id"]))
    assert inbox_idle_waker.vaek_alle_ejere()["vaekket"] == 0
    assert calls == ["gate", "primary"]
