"""Routine pause approval routes are gated on the client projection pilot."""
import pytest
from fastapi import HTTPException

from apps.api.jarvis_api.routes import routine_pause_approval as rpa


class _Resp:
    def __init__(self):
        self.headers = {}


def test_requires_projection(monkeypatch):
    monkeypatch.setattr("core.services.tool_client_projection._enabled", lambda: False)
    with pytest.raises(HTTPException) as exc:
        rpa._require_projection()
    assert exc.value.status_code == 404


def test_read_approval_whitelists_fields(monkeypatch):
    monkeypatch.setattr("core.services.tool_client_projection._enabled", lambda: True)
    monkeypatch.setattr(
        "core.services.routine_pause_transaction.read_surface",
        lambda approval_id, require_source=False: {
            "approval_id": "a1", "revision": 2, "name": "n", "action": "pause",
            "status": "pending", "current_paused": False, "secret": "x",
        },
    )
    resp = _Resp()
    out = rpa.read_approval("a1", resp)
    assert "secret" not in out
    assert out["approval_id"] == "a1"
    assert resp.headers["Cache-Control"] == "no-store"


def test_decide_maps_statuses(monkeypatch):
    monkeypatch.setattr("core.services.tool_client_projection._enabled", lambda: True)
    monkeypatch.setattr(
        "core.services.visible_runs_approvals.resolve_pending_approval",
        lambda aid, approved, surface_revision: {"status": "conflict"},
    )
    with pytest.raises(HTTPException) as exc:
        rpa.decide_approval("a1", rpa.Decision(approved=True, revision=1), _Resp())
    assert exc.value.status_code == 409

    monkeypatch.setattr(
        "core.services.visible_runs_approvals.resolve_pending_approval",
        lambda aid, approved, surface_revision: {"status": "delivered"},
    )
    resp = _Resp()
    out = rpa.decide_approval("a1", rpa.Decision(approved=True, revision=1), resp)
    assert out["status"] == "delivered"
    assert resp.headers["Cache-Control"] == "no-store"
