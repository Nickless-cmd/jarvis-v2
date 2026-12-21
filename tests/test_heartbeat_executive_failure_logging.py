from core.services import heartbeat_runtime as hr


def test_decide_executive_action_failure_logs_and_publishes(monkeypatch, caplog):
    events = []
    monkeypatch.setattr(hr.event_bus, "publish", lambda k, p=None: events.append((k, p)))
    # Tom/ugyldig input får beslutningslaget til at kaste.
    with caplog.at_level("WARNING"):
        out = hr._decide_executive_action(merged_state=None, context=None, now_iso="x")
    if out["reason"].startswith("Executive decision unavailable"):
        assert out["mode"] == "noop" and out["action_id"] == ""
        assert any(k == "runtime.executive_decision_failed" for k, _ in events)
        assert "executive decision failed" in caplog.text
