"""Køen må ikke sulte bag evigt-pending kørsler, og vækkeren må dække alle ejere.

MÅLT 27/12-2026 i live: 15 rutine-kørsler stod ``queued``. De ti ældste
(Michelle/Mikkel) havde activation ``waiting_presence/awaiting_inbox_admission``
og fyldte hele kandidatvinduet (``_ROUTE_CANDIDATES_PER_TICK=10``) ved hvert
tick, så de fem nyeste — bl.a. Bjørns tre — aldrig blev forsøgt. Årsagen til at
de ti aldrig blev admitted: ``scheduled_tasks._poller_loop`` kaldte
``vaek_paa_aabne_poster`` med ``bruger_for_workspace(current_workspace_name() or
"bjorn")``, og i poller-tråden er workspace-konteksten altid «bjorn».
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

    kaldt: list[str] = []
    monkeypatch.setattr(
        inbox_idle_waker,
        "vaek_paa_aabne_poster",
        lambda *, bruger_id: (kaldt.append(bruger_id), {"status": "ok", "vaekket": 0})[1],
    )
    inbox_idle_waker.vaek_alle_ejere()
    assert set(kaldt) == {"u1", "u2"}, "vækkeren dækkede ikke alle ejere med åbne poster"
