"""En side-opgave flagget fra en autonom kørsel må ikke arve siloen som adresse."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta

from core.services import side_tasks, wake_gateway
from core.services.wakeup_dispatcher import pick_wakeup_run_target


def _book(monkeypatch, session_id: str, owner: str = "chat-desk-1") -> str:
    seen: dict[str, str] = {}

    def fake_anmod(**kw):
        seen["session_id"] = kw["session_id"]
        return {"status": "queued", "kilde_id": "vaekning/x"}

    monkeypatch.setattr(wake_gateway, "anmod_om_vaekning", fake_anmod)
    monkeypatch.setattr("core.identity.owner_resolver.resolve_owner_app_session",
                        lambda: owner)
    nu = datetime.now(UTC)
    side_tasks._book_vaekning(
        {"side_task_id": "side-t", "title": "t", "session_id": session_id,
         "not_before": (nu + timedelta(minutes=10)).isoformat()}, nu=nu)
    return seen["session_id"]


def _lever(adresse: str):
    return pick_wakeup_run_target(
        channel="app", record_session=adresse, app_resolver=lambda: "",
        owner_resolver=lambda: "", is_external=lambda s: False, allow_guess=False)


def test_autonom_silo_bliver_ejerens_samtale_og_kan_leveres(monkeypatch):
    adresse = _book(monkeypatch, "auto-heartbeat-20261213")
    assert adresse == "chat-desk-1"
    assert _lever(adresse) == "chat-desk-1"  # før: None → «venter»


def test_rigtig_samtale_er_uaendret(monkeypatch):
    assert _book(monkeypatch, "chat-abc") == "chat-abc"


def test_ingen_ejer_samtale_giver_tom_adresse_ikke_silo(monkeypatch):
    assert _book(monkeypatch, "auto-heartbeat-1", owner="") == ""
