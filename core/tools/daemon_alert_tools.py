"""Daemon health alert — detects inactive/crashed daemons and sends notifications."""
from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

_ALERT_STATE_PATH = Path.home() / ".jarvis-v2" / "state" / "daemon_alerts.json"
_DEFAULT_THRESHOLD = 2.5  # alert if hours_since_last_run > threshold * cadence_hours
_ALERT_COOLDOWN_HOURS = 2.0  # don't re-alert for same daemon within this window
_MIN_ALERT_HOURS = 1.0  # short cadences must tolerate ordinary heartbeat gaps


def _load_alert_state() -> dict:
    try:
        return json.loads(_ALERT_STATE_PATH.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {"last_alerted": {}}


def _save_alert_state(data: dict) -> None:
    _ALERT_STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    _ALERT_STATE_PATH.write_text(json.dumps(data, indent=2), encoding="utf-8")


def _hours_since(iso_str: str) -> float | None:
    if not iso_str:
        return None
    try:
        dt = datetime.fromisoformat(iso_str)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=UTC)
        return (datetime.now(UTC) - dt).total_seconds() / 3600
    except (ValueError, TypeError):
        return None


_BOOT_GRACE_CADENCES = 2.0  # grace after boot, in multiples of the daemon's own cadence


def _process_start_time() -> datetime | None:
    """Actual start time of this process (psutil create_time), tz-aware UTC."""
    try:
        import os

        import psutil

        return datetime.fromtimestamp(psutil.Process(os.getpid()).create_time(), UTC)
    except Exception:
        return None  # unknown boot -> no suppression (fail towards alerting)


def _parse_dt(iso_str: Any) -> datetime | None:
    if not iso_str:
        return None
    try:
        dt = datetime.fromisoformat(str(iso_str))
    except (ValueError, TypeError):
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def _in_boot_grace(
    last_run_at: Any, cadence_min: int, boot: datetime | None, now: datetime,
) -> bool:
    """True if the daemon's last run predates this process AND we are still
    within 2x cadence after boot. Tied to last_run_at vs boot, not a fixed
    window: a daemon that ran after boot, or any daemon past its grace, alerts."""
    if boot is None:
        return False
    last_run = _parse_dt(last_run_at)
    if last_run is None or last_run >= boot:
        return False
    return (now - boot).total_seconds() < _BOOT_GRACE_CADENCES * cadence_min * 60


def _exec_daemon_health_alert(args: dict[str, Any]) -> dict[str, Any]:
    threshold_multiplier = float(args.get("threshold_multiplier") or _DEFAULT_THRESHOLD)
    notify = bool(args["notify"]) if "notify" in args else True
    channels = args.get("channels") or ["ntfy"]

    try:
        from core.services.daemon_manager import get_all_daemon_states
        daemons = get_all_daemon_states()
    except Exception as e:
        try:
            from core.services.background_attention import report_background_outcome
            report_background_outcome(
                source_kind="daemon-watch", source_id="state-read",
                status="failed", severity="high",
                summary=f"Daemon-vagten kunne ikke læse daemon-tilstand ({type(e).__name__}).",
                suggested_next_step="Kontrollér daemon-managerens tilstand og log.",
                requires_attention=True, safe_to_continue=False,
            )
        except Exception:  # durable attention is retried by later daemon checks
            pass
        return {"status": "error", "error": f"Could not get daemon states: {e}"}

    alert_state = _load_alert_state()
    now = datetime.now(UTC)
    now_iso = now.isoformat()

    boot = _process_start_time()
    overdue = []
    state_changed = False
    for d in daemons:
        if not d.get("enabled"):
            continue
        cadence_min = int(d.get("effective_cadence_minutes") or 0)
        if cadence_min <= 0:
            continue
        if _in_boot_grace(d.get("last_run_at"), cadence_min, boot, now):
            continue  # last ran before this process started; daemons don't run while down
        hours_since = d.get("hours_since_last_run")
        if hours_since is None:
            continue  # never run — not an alert condition (daemon may not have fired yet)

        cadence_hours = cadence_min / 60
        threshold_hours = max(_MIN_ALERT_HOURS, threshold_multiplier * cadence_hours)

        # A fresh execution after the alert is evidence of recovery; merely
        # entering boot grace or changing a threshold is not.
        name = str(d["name"])
        last_alert = _parse_dt(alert_state["last_alerted"].get(name))
        last_run = _parse_dt(d.get("last_run_at"))
        if hours_since <= threshold_hours and last_alert and last_run and last_run > last_alert:
            try:
                from core.services.background_attention import report_background_recovered
                recovered = report_background_recovered(source_kind="daemon-watch", source_id=name)
                if recovered.get("status") == "ok":
                    del alert_state["last_alerted"][name]
                    state_changed = True
            except Exception:  # retain the marker so the next check retries recovery
                pass

        if hours_since > threshold_hours:
            last_alerted_iso = alert_state["last_alerted"].get(name, "")
            last_alerted_hours = _hours_since(last_alerted_iso)

            # Skip if we already alerted within cooldown window
            if last_alerted_hours is not None and last_alerted_hours < _ALERT_COOLDOWN_HOURS:
                continue

            overdue.append({
                "name": name,
                "hours_since_last_run": round(hours_since, 1),
                "cadence_hours": round(cadence_hours, 2),
                "threshold_hours": round(threshold_hours, 2),
                "description": d.get("description", ""),
            })

    if overdue:
        if notify:
            names = ", ".join(d["name"] for d in overdue)
            message = f"⚠️ Inaktive daemons: {names}\n" + "\n".join(
                f"  • {d['name']}: {d['hours_since_last_run']}h siden sidst (forventet <{d['threshold_hours']:.1f}h)"
                for d in overdue
            )
            try:
                from core.tools.notify_out_tools import _exec_notify_out
                _exec_notify_out({
                    "message": message,
                    "title": "Jarvis Daemon Alert",
                    "priority": "high",
                    "channels": channels,
                })
            except Exception as e:
                # Best-effort notification remains non-fatal, but the delivery
                # failure itself must no longer disappear in a swallowed except.
                try:
                    from core.services.background_attention import report_background_outcome
                    report_background_outcome(
                        source_kind="daemon-watch", source_id="notification-delivery",
                        status="failed", severity="high",
                        summary=f"Daemon-alarmen kunne ikke leveres ({type(e).__name__}).",
                        suggested_next_step="Kontrollér notifikationskanalen; selve daemon-fundene står i indbakken.",
                        requires_attention=True, safe_to_continue=True,
                    )
                except Exception:  # notification failure reporting is best-effort
                    pass

        # The inbox is the durable control surface; ntfy is only immediate
        # delivery.  Stable source ids update one item per daemon instead of
        # producing a fresh alert every poll.
        try:
            from core.services.background_attention import report_background_outcome
            for daemon in overdue:
                report_background_outcome(
                    source_kind="daemon-watch", source_id=str(daemon["name"]),
                    status="blocked", severity="high",
                    summary=(
                        f"Daemon {daemon['name']} er forsinket: "
                        f"{daemon['hours_since_last_run']} timer siden sidst."
                    ),
                    suggested_next_step="Undersøg daemonens health/log før en eventuel genstart.",
                    requires_attention=True, create_side_task=True,
                    autonomy_mode="inspect", safe_to_continue=True,
                )
        except Exception:  # durable attention is retried by later daemon checks
            pass

        # Record alert times
        for d in overdue:
            alert_state["last_alerted"][d["name"]] = now_iso
        state_changed = True
    if state_changed:
        _save_alert_state(alert_state)

    return {
        "status": "ok",
        "overdue_daemons": overdue,
        "overdue_count": len(overdue),
        "threshold_multiplier": threshold_multiplier,
        "text": (
            f"{len(overdue)} daemon(s) overdue: {', '.join(d['name'] for d in overdue)}"
            if overdue else "All enabled daemons are running on schedule."
        ),
    }


def _exec_daemon_alert_status(args: dict[str, Any]) -> dict[str, Any]:
    """Show when each daemon was last alerted."""
    state = _load_alert_state()
    entries = [
        {
            "daemon": name,
            "last_alerted_at": ts,
            "hours_ago": round(_hours_since(ts) or 0, 1),
        }
        for name, ts in state["last_alerted"].items()
    ]
    entries.sort(key=lambda x: x.get("last_alerted_at", ""), reverse=True)
    return {"status": "ok", "alerts": entries, "count": len(entries)}


def _exec_restart_overdue_daemons(args: dict[str, Any]) -> dict[str, Any]:
    """Restart daemons that are overdue relative to THEIR OWN registered cadence.

    Tærsklen er ``max(threshold_minutes, multiplier × effective_cadence)``.
    ``threshold_minutes`` er kun et gulv: før var det en fast tærskel for alle,
    så en daemon registreret på 1440 min blev genstartet 30 min efter sidste
    kørsel — samme kadence-gæt som vagten (`daemon_health_alert`) ikke laver.
    """
    threshold_minutes = float(args.get("threshold_minutes") or 30)
    multiplier = float(args.get("threshold_multiplier") or _DEFAULT_THRESHOLD)
    dry_run = bool(args.get("dry_run", False))

    try:
        from core.services.daemon_manager import get_all_daemon_states, control_daemon
        daemons = get_all_daemon_states()
    except Exception as e:
        return {"status": "error", "error": f"Could not get daemon states: {e}"}

    overdue = []
    for d in daemons:
        if not d.get("enabled"):
            continue
        hours_since = d.get("hours_since_last_run")
        if hours_since is None:
            continue
        cadence_min = int(d.get("effective_cadence_minutes") or 0)
        limit_hours = max(threshold_minutes, multiplier * cadence_min) / 60
        if hours_since >= limit_hours:
            overdue.append({"name": d["name"], "hours_since_last_run": round(hours_since, 1)})

    if not overdue:
        return {
            "status": "ok",
            "restarted": [],
            "text": f"No daemons overdue by more than {threshold_minutes} minutes.",
        }

    restarted = []
    errors = []
    for d in overdue:
        name = d["name"]
        if dry_run:
            restarted.append(name)
            continue
        try:
            control_daemon(name=name, action="restart")
            restarted.append(name)
        except Exception as e:
            errors.append(f"{name}: {e}")

    prefix = "[DRY RUN] Would restart" if dry_run else "Restarted"
    return {
        "status": "ok",
        "restarted": restarted,
        "errors": errors or None,
        "dry_run": dry_run,
        "threshold_minutes": threshold_minutes,
        "text": f"{prefix}: {', '.join(restarted)}" + (f". Errors: {errors}" if errors else ""),
    }


DAEMON_ALERT_TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "daemon_health_alert",
            "description": (
                "Check all enabled daemons for inactivity. Sends a notification if any daemon "
                "has not run in more than threshold_multiplier × its normal cadence. "
                "Respects a 2-hour cooldown to avoid notification spam."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "threshold_multiplier": {
                        "type": "number",
                        "description": "Alert if hours_since_last_run > multiplier × cadence_hours. Default 2.5.",
                    },
                    "notify": {
                        "type": "boolean",
                        "description": "Send notification for overdue daemons (default true).",
                    },
                    "channels": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Notification channels to use (default ['ntfy']).",
                    },
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "daemon_alert_status",
            "description": "Show when each daemon was last alerted for inactivity.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "restart_overdue_daemons",
            "description": (
                "Automatically restart enabled daemons that have been overdue "
                "for more than threshold_minutes. Use dry_run=true to preview "
                "without actually restarting."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "threshold_minutes": {
                        "type": "number",
                        "description": "Minimum inactivity floor in minutes (default 30); daemons with a longer registered cadence get a proportionally longer limit.",
                    },
                    "threshold_multiplier": {
                        "type": "number",
                        "description": "Per-daemon limit is max(threshold_minutes, multiplier × its registered cadence). Default 2.5.",
                    },
                    "dry_run": {
                        "type": "boolean",
                        "description": "Preview which daemons would be restarted without acting (default false).",
                    },
                },
                "required": [],
            },
        },
    },
]
