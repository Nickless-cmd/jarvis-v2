"""Regression: et initiativ skal have en observerbar sluttilstand (15/12-2026)."""
from __future__ import annotations

import sqlite3

from core.services import initiative_queue


def test_eksplicit_bogfoeringskriterium_afvises(isolated_runtime) -> None:
    # init-a1ed76a459: eneste «sluttilstand» var at blive materialiseret i en task
    iid = initiative_queue.push_initiative(
        focus="Følg op på mail-sagen",
        source="jarvis-tool",
        success_criterion="Initiativet bliver materialiseret i en task",
    )
    assert iid == ""
    assert isolated_runtime.db.list_runtime_initiatives(limit=10) == []


def test_for_kort_kriterium_afvises(isolated_runtime) -> None:
    assert initiative_queue.push_initiative(
        focus="Følg op på mail-sagen", source="jarvis-tool", success_criterion="færdig",
    ) == ""


def test_fokus_der_kun_er_bogfoering_afvises_uden_kriterium(isolated_runtime) -> None:
    # fokus VAR opgaven selv: «blive materialiseret i en task»
    assert initiative_queue.push_initiative(
        focus="Lad dette blive materialiseret i en task", source="inner-voice",
    ) == ""


def test_gyldig_sluttilstand_gemmes(isolated_runtime) -> None:
    kriterium = "tests/test_initiativ_sluttilstand.py kører grønt"
    iid = initiative_queue.push_initiative(
        focus="Skriv regressionstest for initiativ-skemaet",
        source="jarvis-tool",
        success_criterion=kriterium,
    )
    assert iid
    stored = isolated_runtime.db.get_runtime_initiative(iid)
    assert stored is not None
    assert stored["success_criterion"] == kriterium


def test_ikke_inner_voice_uden_kriterium_er_bagudkompatibel(isolated_runtime) -> None:
    iid = initiative_queue.push_initiative(
        focus="Tjek kalenderen for i morgen", source="jarvis-tool",
    )
    assert iid
    assert isolated_runtime.db.get_runtime_initiative(iid)["success_criterion"] == ""


def test_migration_bevarer_eksisterende_raekker(isolated_runtime) -> None:
    from core.runtime import db_runtime_initiatives as m

    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute(
        "CREATE TABLE runtime_initiatives (id INTEGER PRIMARY KEY AUTOINCREMENT,"
        " initiative_id TEXT NOT NULL UNIQUE, focus TEXT NOT NULL,"
        " status TEXT, next_attempt_at TEXT, detected_at TEXT NOT NULL, updated_at TEXT NOT NULL)"
    )
    conn.execute(
        "INSERT INTO runtime_initiatives (initiative_id, focus, detected_at, updated_at)"
        " VALUES ('init-old','gammel','t','t')"
    )
    m._ensure_runtime_initiatives_table(conn)
    m._ensure_runtime_initiatives_table(conn)  # idempotent
    assert conn.execute(
        "SELECT success_criterion FROM runtime_initiatives"
    ).fetchone()[0] == ""
