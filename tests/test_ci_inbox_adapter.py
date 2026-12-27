"""Only an unchanged, unaddressed CI result may be rejected."""
from contextlib import nullcontext

from core.services import ci_inbox_adapter as adapter


def test_scope_added_while_waiting_for_lock_is_preserved(monkeypatch):
    legacy = {"text": "synthetic", "scope": {}}
    now_bound = {**legacy, "scope": {"owner_id": "owner-a", "session_id": "session-a"}}
    frames = iter([{"job": legacy}, {"job": now_bound}])
    writes = []
    monkeypatch.setattr(adapter, "results", lambda: next(frames))
    monkeypatch.setattr(adapter.state_store, "med_laas", lambda key: nullcontext())
    monkeypatch.setattr(adapter.state_store, "save_json_strict", lambda *args: writes.append(args))
    adapter.deliver_pending()
    assert not writes
    assert "rejected" not in now_bound

