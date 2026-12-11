"""System-siloer maa arve den kanoniske ejer — almindelige sessioner maa ikke.

11/12-2026, maalt i drift: 392 af 392 ``auto-*``-sessioner havde tom
``owner_user_id``, fordi ``get_or_create_named_session`` indsaetter UDEN ejer.
``_ejer_fra_session`` slog derfor tomt op i hver eneste vaekning, og alle fire
agent-vaerktoejer (Task, review_agent_work, integrate_agent_work, wait_agents)
svarede ``INVALID_SCOPE: ejer og session mangler``. Arbejdet kunne bygges og
verificeres i en vaekning, men aldrig integreres.

Guarden havde ret: vaerdien den slog op fandtes ikke. Rettelsen er derfor ikke
at slaa haardere, men at give system-siloen den ejer den faktisk har — og kun
den. En vilkaarlig session med tomt stempel skal fortsat blive tom, ellers
arver et ukendt id ejerens autoritet.
"""
from __future__ import annotations

KANONISK = "ejer-42"


def _session(session_id: str, ejer: str) -> None:
    """En chat-session som den SER UD i drift: titel/tidsstempler sat."""
    from datetime import UTC, datetime

    from core.runtime.db import connect
    from core.services.chat_sessions import _sikr_flag_kolonner

    now = datetime.now(UTC).isoformat()
    with connect() as conn:
        _sikr_flag_kolonner(conn)
        conn.execute(
            "INSERT OR REPLACE INTO chat_sessions "
            "(session_id, title, created_at, updated_at, owner_user_id) VALUES (?,?,?,?,?)",
            (session_id, "silo", now, now, ejer),
        )


def _principal_for(monkeypatch, session_id: str) -> str:
    """Ejer som agent-vaerktoejerne ser den — uden HTTP-brugerkontekst."""
    from core.tools import agent_contract_tools as t

    monkeypatch.setattr(t, "_scoped_parent", lambda args: None)
    monkeypatch.setattr(
        "core.identity.workspace_context.current_user_id", lambda: ""
    )
    owner, _, _ = t._principal({"_runtime_session_id": session_id})
    return owner


def test_system_silo_arver_kanonisk_ejer(isolated_runtime, monkeypatch) -> None:
    """En auto-silo uden stempel skal give den kanoniske ejer, ikke tom."""
    monkeypatch.setattr(
        "core.identity.owner_resolver.owner_user_id", lambda: KANONISK
    )
    _session("auto-heartbeat-20261211", "")

    assert _principal_for(monkeypatch, "auto-heartbeat-20261211") == KANONISK


def test_almindelig_session_arver_ikke(isolated_runtime, monkeypatch) -> None:
    """En samtale-session med tomt stempel er «ingen ejer» — ikke en manglende vaerdi."""
    monkeypatch.setattr(
        "core.identity.owner_resolver.owner_user_id", lambda: KANONISK
    )
    _session("chat-uden-ejer", "")

    assert _principal_for(monkeypatch, "chat-uden-ejer") == ""


def test_stemplet_ejer_vinder_over_resolver(isolated_runtime, monkeypatch) -> None:
    """Det registrerede stempel er den autentificerede sandhed og slaar fald-til-bage."""
    monkeypatch.setattr(
        "core.identity.owner_resolver.owner_user_id", lambda: KANONISK
    )
    _session("auto-heartbeat-20261211", "stemplet-ejer")

    assert _principal_for(monkeypatch, "auto-heartbeat-20261211") == "stemplet-ejer"
