"""Ejer-fallback i en vækning skal give samme identitetsform som assignments.

Målt 24/12-2026: ``_ejer_fra_session`` returnerede chat_sessions' kanoniske
bruger-id (``cec46ec07…``), mens ``agent_assignments`` er gemt med den eksterne
identitet (Discord-id'et) — det ``current_user_id()`` giver i en interaktiv tur.
``dispatch_review`` slog derfor tomt op og svarede «ukendt builder-assignment»
fra hver vækning, så review-vejen var død uden for en interaktiv tur.
"""
from __future__ import annotations

KANONISK = "bruger-kanonisk"
EKSTERN = "1246415163603816499"


def _session(session_id: str, ejer: str) -> None:
    from datetime import UTC, datetime

    from core.runtime.db import connect
    from core.services.chat_sessions import _sikr_flag_kolonner

    now = datetime.now(UTC).isoformat()
    with connect() as conn:
        _sikr_flag_kolonner(conn)
        conn.execute(
            "INSERT OR REPLACE INTO chat_sessions "
            "(session_id, title, created_at, updated_at, owner_user_id) VALUES (?,?,?,?,?)",
            (session_id, "samtale", now, now, ejer),
        )


def _principal_for(monkeypatch, session_id: str) -> str:
    """Ejer som agent-værktøjerne ser den — uden HTTP-brugerkontekst."""
    from core.tools import agent_contract_tools as t

    monkeypatch.setattr(t, "_scoped_parent", lambda args: None)
    monkeypatch.setattr(
        "core.identity.workspace_context.current_user_id", lambda: ""
    )
    owner, _, _ = t._principal({"_runtime_session_id": session_id})
    return owner


def test_kanonisk_ejer_giver_ekstern_identitet(isolated_runtime, monkeypatch) -> None:
    """Sessionens kanoniske ejer skal oversættes til den eksterne identitet."""
    monkeypatch.setattr(
        "core.services.routine_migration.canonical_identity_aliases",
        lambda value: (EKSTERN, KANONISK),
    )
    _session("chat-vaekning", KANONISK)

    assert _principal_for(monkeypatch, "chat-vaekning") == EKSTERN


def test_uden_ekstern_alias_beholdes_kanonisk(isolated_runtime, monkeypatch) -> None:
    """Findes ingen ekstern identitet, er det kanoniske id det sikre svar."""
    monkeypatch.setattr(
        "core.services.routine_migration.canonical_identity_aliases",
        lambda value: (KANONISK,),
    )
    _session("chat-vaekning", KANONISK)

    assert _principal_for(monkeypatch, "chat-vaekning") == KANONISK


def test_tvetydige_aliaser_giver_kanonisk(isolated_runtime, monkeypatch) -> None:
    """To eksterne identiteter er tvetydigt — så vælges ingen af dem."""
    monkeypatch.setattr(
        "core.services.routine_migration.canonical_identity_aliases",
        lambda value: ("ekstern-a", "ekstern-b", KANONISK),
    )
    _session("chat-vaekning", KANONISK)

    assert _principal_for(monkeypatch, "chat-vaekning") == KANONISK
