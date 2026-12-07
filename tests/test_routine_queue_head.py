"""Køen må ikke gå i stå bag én blokeret kørsel.

MÅLT 7/12-2026 (Fase A-audit): ``route_next`` returnerer ``pending`` når en
kørsel ikke kan routes endnu — ingen gyldig session, ukendt ejer, optaget
samtale — men den rører ikke rækkens status. ``next_queued_run`` tog den
ældste ``queued`` række med ``ORDER BY created_at LIMIT 1``, så hvert forsøg
fik den SAMME række, og alle andre kø-kørsler ventede bag den. Det rammer
alle brugere, ikke kun ejeren.

Mekanismen er bevidst IKKE en varig udsættelse: den blokerede kørsel bliver
stående som ``queued`` og forsøges igen ved næste tick. En midlertidig
blokering må ikke fryse en rutine — det blev målt, da en 30-sekunders
udsættelse brød ``test_unknown_presence_or_owner_never_opens_execution``.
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


def _to_koersler(db_routines):
    a = _rutine(db_routines, "A")
    b = _rutine(db_routines, "B")
    ra = db_routines.create_run(routine_id=a["routine_id"], idempotency_key="k1")
    rb = db_routines.create_run(routine_id=b["routine_id"], idempotency_key="k2")
    return ra, rb


def test_blokeret_koersel_springes_over_i_samme_tick(isolated_runtime, monkeypatch):
    import core.services.keyring_store as keyring_store
    from core.runtime import db_routines

    monkeypatch.setattr(keyring_store, "get_user_key", lambda _owner: b"x" * 32)
    ra, rb = _to_koersler(db_routines)

    # Den ældste er A. Uden overspringning ville den blive valgt hver gang.
    assert db_routines.next_queued_run()["run_id"] == ra["run_id"]

    naeste = db_routines.next_queued_run(exclude={ra["run_id"]})
    assert naeste is not None, "køen gik i stå bag en blokeret kørsel"
    assert naeste["run_id"] == rb["run_id"], (
        "en blokeret kørsel spærrede køen — den samme række kom igen, "
        "og ingen andre brugere kom til"
    )


def test_blokeret_koersel_bliver_staaende_som_queued(isolated_runtime, monkeypatch):
    """Overspringning må ikke ændre rækken: næste tick skal prøve den igen."""
    import core.services.keyring_store as keyring_store
    from core.runtime import db_routines

    monkeypatch.setattr(keyring_store, "get_user_key", lambda _owner: b"x" * 32)
    ra, _rb = _to_koersler(db_routines)

    db_routines.next_queued_run(exclude={ra["run_id"]})

    with db_routines.connect() as conn:
        row = conn.execute(
            "SELECT status FROM routine_runs WHERE run_id=?", (ra["run_id"],)
        ).fetchone()
    assert row["status"] == "queued", "en midlertidig blokering frøs rutinen"

    # Uden udelukkelse er den tilbage som den ældste — den er ikke forsvundet.
    assert db_routines.next_queued_run()["run_id"] == ra["run_id"]


def test_udelukkelse_af_ukendt_koersel_er_uaarlig(isolated_runtime, monkeypatch):
    import core.services.keyring_store as keyring_store
    from core.runtime import db_routines

    monkeypatch.setattr(keyring_store, "get_user_key", lambda _owner: b"x" * 32)
    ra, _rb = _to_koersler(db_routines)

    assert db_routines.next_queued_run(exclude={"findes-ikke"})["run_id"] == ra["run_id"]
    assert db_routines.next_queued_run(exclude=set())["run_id"] == ra["run_id"]
    assert db_routines.next_queued_run(exclude=None)["run_id"] == ra["run_id"]
