"""created_by udledes af kalderens identitet — ikke hardkodet 'visible_jarvis'."""
from __future__ import annotations

import pytest

from core.services import jarvis_brain
from core.services.child_authority import AgentIdentity, agent_identity_scope
from core.eventbus.context import with_actor_context


def _isoler(tmp_path, monkeypatch):
    monkeypatch.setattr(jarvis_brain, "_workspace_root", lambda: tmp_path / "ws")
    monkeypatch.setattr(jarvis_brain, "_state_root", lambda: tmp_path / "state")


def _skriv() -> str:
    return jarvis_brain.write_entry(
        kind="fakta", title="t", content="c", visibility="personal",
        domain="engineering", skip_temporal=True,
    )


def test_jarvis_egen_skrivning_er_visible_jarvis(tmp_path, monkeypatch):
    _isoler(tmp_path, monkeypatch)
    assert jarvis_brain.read_entry(_skriv()).created_by == "visible_jarvis"


def test_agent_session_skrivning_baerer_agentens_ejer(tmp_path, monkeypatch):
    _isoler(tmp_path, monkeypatch)
    with agent_identity_scope(AgentIdentity(agent_id="agent-xyz")):
        new_id = _skriv()
    entry = jarvis_brain.read_entry(new_id)
    assert entry.created_by == "agent:agent-xyz"
    path = next((tmp_path / "ws").rglob("*.md"))
    assert "created_by: agent:agent-xyz" in path.read_text(encoding="utf-8")


def test_fremmed_principal_markeres(tmp_path, monkeypatch):
    _isoler(tmp_path, monkeypatch)
    with with_actor_context({"principal_id": "nexus-1", "kind": "events"}):
        assert jarvis_brain.read_entry(_skriv()).created_by == "events:nexus-1"


def test_created_by_kan_ikke_spoofes_med_et_argument(tmp_path, monkeypatch):
    _isoler(tmp_path, monkeypatch)
    with agent_identity_scope(AgentIdentity(agent_id="agent-xyz")):
        with pytest.raises(TypeError, match="created_by"):
            jarvis_brain.write_entry(
                kind="fakta", title="t", content="c", visibility="personal",
                domain="engineering", skip_temporal=True,
                created_by="visible_jarvis",
            )

    assert not list((tmp_path / "ws").rglob("*.md"))
