from datetime import UTC, datetime, timedelta

from core.services import background_attention as attention
from core.tools import daemon_alert_tools as daemon_alert


def test_short_cadence_alarm_and_recovery(monkeypatch):
    now = datetime(2026, 12, 14, 12, tzinfo=UTC)
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls.current

    Clock.current = now
    state = {"last_alerted": {}}
    daemon = {"name": "rapid", "enabled": True, "effective_cadence_minutes": 3,
              "hours_since_last_run": 0.25, "last_run_at": (now - timedelta(minutes=15)).isoformat()}
    reports, recoveries = [], []
    monkeypatch.setattr(daemon_alert, "datetime", Clock)
    monkeypatch.setattr(daemon_alert, "_process_start_time", lambda: None)
    monkeypatch.setattr(daemon_alert, "_load_alert_state", lambda: state)
    monkeypatch.setattr(daemon_alert, "_save_alert_state", lambda _: None)
    monkeypatch.setattr("core.services.daemon_manager.get_all_daemon_states", lambda: [daemon])
    monkeypatch.setattr(attention, "report_background_outcome", lambda **kw: reports.append(kw))
    monkeypatch.setattr(attention, "report_background_recovered",
                        lambda **kw: recoveries.append(kw) or {"status": "ok"})

    assert daemon_alert._exec_daemon_health_alert({"notify": False})["overdue_count"] == 0
    daemon.update(hours_since_last_run=1.5, last_run_at=(now - timedelta(minutes=90)).isoformat())
    assert daemon_alert._exec_daemon_health_alert({"notify": False})["overdue_count"] == 1
    assert reports[0]["source_id"] == "rapid"
    # A healthy-looking old observation cannot close an incident.
    daemon.update(hours_since_last_run=0.25)
    daemon_alert._exec_daemon_health_alert({"notify": False})
    assert not recoveries
    Clock.current = now + timedelta(minutes=5)
    daemon.update(hours_since_last_run=0.0, last_run_at=Clock.current.isoformat())
    monkeypatch.setattr(attention, "report_background_recovered", lambda **kw: {"status": "error"})
    daemon_alert._exec_daemon_health_alert({"notify": False})
    assert "rapid" in state["last_alerted"]  # retry a failed inbox update
    monkeypatch.setattr(attention, "report_background_recovered",
                        lambda **kw: recoveries.append(kw) or {"status": "ok"})
    daemon_alert._exec_daemon_health_alert({"notify": False})
    assert recoveries == [{"source_kind": "daemon-watch", "source_id": "rapid"}]
    assert "rapid" not in state["last_alerted"]


def test_daemon_watch_reports_to_inbox_even_when_push_is_disabled(monkeypatch):
    monkeypatch.setattr(
        "core.services.daemon_manager.get_all_daemon_states",
        lambda: [{
            "name": "mail", "enabled": True, "effective_cadence_minutes": 10,
            "hours_since_last_run": 2.0, "description": "mail watcher",
        }],
    )
    monkeypatch.setattr(daemon_alert, "_load_alert_state", lambda: {"last_alerted": {}})
    monkeypatch.setattr(daemon_alert, "_save_alert_state", lambda _state: None)
    reported = []
    monkeypatch.setattr(
        attention, "report_background_outcome",
        lambda **kwargs: reported.append(kwargs) or {"status": "recorded"},
    )

    result = daemon_alert._exec_daemon_health_alert({"notify": False})

    assert result["overdue_count"] == 1
    assert reported[0]["source_id"] == "mail"
    assert reported[0]["create_side_task"] is True


def test_restart_overdue_maaler_mod_daemonens_egen_kadence(monkeypatch):
    """En daglig daemon 2t efter sidste kørsel er ikke forsinket; den gamle faste
    30-min-tærskel genstartede den. En 5-min-daemon 2t efter ER forsinket."""
    monkeypatch.setattr(
        "core.services.daemon_manager.get_all_daemon_states",
        lambda: [
            {"name": "daglig", "enabled": True, "effective_cadence_minutes": 1440,
             "hours_since_last_run": 2.0},
            {"name": "hurtig", "enabled": True, "effective_cadence_minutes": 5,
             "hours_since_last_run": 2.0},
        ],
    )
    result = daemon_alert._exec_restart_overdue_daemons({"dry_run": True})
    assert result["restarted"] == ["hurtig"]
