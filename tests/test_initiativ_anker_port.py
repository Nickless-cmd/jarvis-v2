"""Anker-porten: inner-voice-initiativer uden anker + handling er refleksioner.

MÅLT 31/12-2026 på de 200 nyeste inner-voice-initiativer: 28 havde både
anker (fil, id, kode-identifikator) og handlingsverbum, 161 kun et verbum,
11 ingen af dem. Alle seks handlede inner-voice-initiativer fra samme dag var
uden anker + handling — «Afklar hvad det løse ønske om at gå i refererer til»,
«Tjek om den seneste run faktisk svarede på git log-spørgsmålet». Hver af dem
blev et run der brugte 40.000-90.000 input-tokens på at konkludere at der
ikke var noget at lave.

Porten bor i `push_initiative` (kun inner-voice) og i heartbeat'ets
`act_on_initiative` (kun inner-voice), så en refleksion hverken kommer i køen
eller bliver materialiseret til en opgave.
"""
from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path


DAGENS_REFLEKSIONER = (
    "Afklar hvad det løse ønske om at gå i refererer til, og om Michelle har svaret",
    "Afklar hvad det afbrudte Nytårsaftensdag-ønske om at gå i ... konkret kræver",
    "Trykket mod execute-continuation mærkes, men initiativet er tøvende, så der er ikke noget reelt næste skridt at tage",
    "Tjek om den seneste run faktisk svarede på git log-spørgsmålet, eller om svaret mangler",
    "Kør git log --since=midnight --stat og se hvilke commits der ligger i dag",
    "Kør git log for i dag og bekræft, om der er commits at svare med",
)


def test_dagens_refleksioner_afvises_uden_anker_og_handling(isolated_runtime) -> None:
    from core.services.initiative_queue import push_initiative

    for fokus in DAGENS_REFLEKSIONER:
        assert push_initiative(focus=fokus, source="inner-voice") == "", (
            f"refleksionen slap i køen som en opgave: {fokus!r}"
        )


def test_anker_og_handling_slipper_gennem(isolated_runtime, monkeypatch) -> None:
    from core.services import initiative_queue

    monkeypatch.setattr(initiative_queue, "_aktiv_synlig_tur", lambda: "")
    iid = initiative_queue.push_initiative(
        focus="Undersøg hvorfor initiative_queue.py afviser initiativer",
        source="inner-voice",
    )
    assert iid, "et initiativ med anker + handling blev afvist — porten er for stram"


def test_act_on_initiative_afviser_ventende_inner_voice_uden_anker(
    isolated_runtime, monkeypatch
) -> None:
    """En ventende inner-voice-række uden anker må ikke materialiseres til en opgave."""
    from core.runtime.db import connect
    from core.services import routine_trigger_adapters

    monkeypatch.setattr(
        routine_trigger_adapters,
        "dispatch_heartbeat_initiative",
        lambda **_kwargs: {"status": "dispatched-for-test"},
    )

    now = datetime.now(UTC).isoformat()
    iid = "init-ankerloes"
    with connect() as conn:
        conn.execute(
            "INSERT INTO runtime_initiatives"
            " (initiative_id, initiative_type, focus, source, status, priority,"
            " detected_at, next_attempt_at, updated_at)"
            " VALUES (?,?,?,?,?,?,?,?,?)",
            (iid, "initiative", "Tjek om den seneste run faktisk svarede",
             "inner-voice", "pending", "medium", now, now, now),
        )

    isolated_runtime.heartbeat_runtime._execute_heartbeat_internal_action(
        action_type="act_on_initiative",
        tick_id="heartbeat-tick:test-anker",
        workspace_dir=Path("/tmp/test-workspace"),
    )

    row = isolated_runtime.db.get_runtime_initiative(iid)
    assert row is not None
    assert row["status"] == "declined", (
        f"en ankerløs inner-voice-refleksion blev materialiseret (status={row['status']})"
    )
