"""Reboot Awareness Daemon — proprioception: "I feel when I restart".

Jarvis' plan #2 (PLAN_PROPRIOCEPTION.md, 2026-04-20): detect restart
events — both graceful (SIGTERM) and unclean (OOM, kill -9, crash).

Mechanism:
- On every tick: write `last_seen_at` timestamp + pid to markers file
- On startup: read previous markers. If gap > threshold → emit event
  with direction (graceful | unclean) based on last shutdown marker.
- On SIGTERM/SIGINT: register handler that writes a graceful-shutdown
  marker before exit.

The detection runs once per process lifetime (idempotent via flag).
"""
from __future__ import annotations

import json
import logging
import os
import signal
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from core.runtime.workspace_paths import shared_dir

logger = logging.getLogger(__name__)

_UNCLEAN_GAP_MINUTES = 30  # if last_seen older than 30 min → assume crashed
_DETECTION_RUN = False
_EVENT_RESULT: dict[str, Any] | None = None


def _storage_path() -> Path:
    return shared_dir() / "runtime" / "reboot_markers.json"


def _load() -> dict[str, Any]:
    path = _storage_path()
    if not path.exists():
        return {}
    try:
        with path.open("r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            return data
    except Exception as exc:
        logger.warning("reboot_awareness: load failed: %s", exc)
    return {}


def _save(data: dict[str, Any]) -> None:
    path = _storage_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        with tmp.open("w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        tmp.replace(path)
    except Exception as exc:
        logger.warning("reboot_awareness: save failed: %s", exc)


def _update_last_seen(pid: int) -> None:
    data = _load()
    data["last_seen_at"] = datetime.now(UTC).isoformat()
    data["last_seen_pid"] = int(pid)
    _save(data)


def _graceful_shutdown_marker() -> None:
    """Called via signal handler. Writes a clean shutdown marker."""
    try:
        data = _load()
        data["last_shutdown_at"] = datetime.now(UTC).isoformat()
        data["last_shutdown_type"] = "graceful"
        data["last_shutdown_pid"] = os.getpid()
        _save(data)
    except Exception:
        pass


def _signal_handler(signum: int, _frame: Any) -> None:
    """Write graceful-shutdown marker then re-raise to default handler."""
    _graceful_shutdown_marker()
    try:
        from core.eventbus.bus import event_bus
        event_bus.publish("reboot.imminent", {
            "signal": signum,
            "graceful": True,
            "at": datetime.now(UTC).isoformat(),
        })
    except Exception:
        pass
    # Re-raise default for the signal (exit cleanly)
    signal.signal(signum, signal.SIG_DFL)
    os.kill(os.getpid(), signum)


def _install_signal_handlers() -> None:
    try:
        signal.signal(signal.SIGTERM, _signal_handler)
    except Exception:
        pass
    try:
        signal.signal(signal.SIGINT, _signal_handler)
    except Exception:
        pass


def _parse_ts(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except Exception:  # ikke et læsbart tidsstempel
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def _process_start_at() -> datetime | None:
    """Denne proces' faktiske starttid fra /proc — ikke detektionstiden.

    Detektionen kører først ved første heartbeat-tik efter boot, og
    heartbeat-intervallet er ~15 min (målt i journalen 11/12-2026).
    Bruges detektionstiden som genstartstid, forskydes alle genstarter
    11-12 minutter, som det skete 10-11/12-2026. /proc/self/stat felt 22
    (starttime i clock ticks siden boot) + btime fra /proc/stat giver
    procestens reelle start. Ukendt på ikke-Linux eller ved læsefejl —
    så returneres None, og kalderen markerer tiden som detektionstid.
    """
    try:
        stat = Path("/proc/self/stat").read_text(encoding="utf-8")
        # comm (felt 2) kan indeholde mellemrum/paranteser; felterne efter
        # sidste ')' starter ved felt 3, så starttime (felt 22) er index 19.
        fields = stat[stat.rindex(")") + 2:].split()
        start_ticks = int(fields[19])
        ticks_per_second = os.sysconf("SC_CLK_TCK")
        btime = None
        for line in Path("/proc/stat").read_text(encoding="utf-8").splitlines():
            if line.startswith("btime "):
                btime = int(line.split()[1])
                break
        if btime is None or ticks_per_second <= 0:
            return None
        return datetime.fromtimestamp(
            btime + start_ticks / ticks_per_second, tz=UTC)
    except Exception:  # ikke-Linux eller læsefejl — tidspunktet er ukendt
        return None


def _classify_restart(data: dict[str, Any], prev_pid: Any) -> tuple[str, bool]:
    """Klassificér genstarten: planlagt (graceful) eller uventet.

    En graceful-markør tæller kun, når den tilhører den proces, der
    tikkede sidst (last_shutdown_pid == last_seen_pid), og har et
    læseligt tidsstempel. Markørfilen er delt mellem jarvis-api og
    jarvis-runtime, og den gamle kode kontrollerede hverken pid eller
    tid — en forældet eller fremmed markør kunne klassificere en
    OOM-genstart som ren, og en tabt markør gjorde planlagte
    systemctl-restarts "uventede" (10/12-2026). Uden gyldig markør er
    årsagen ukendt, ikke bevist et nedbrud; det siges i incidenten.
    """
    if str(data.get("last_shutdown_type") or "") != "graceful":
        return "unexpected", False
    shutdown_pid = data.get("last_shutdown_pid")
    if shutdown_pid is None or prev_pid is None:
        return "unexpected", False
    try:
        if int(shutdown_pid) != int(prev_pid):
            return "unexpected", False
    except (TypeError, ValueError):  # pid er ikke numerisk — kan ikke bekræftes
        return "unexpected", False
    if _parse_ts(data.get("last_shutdown_at")) is None:
        return "unexpected", False
    return "planned", True


def _record_restart_incident(result: dict[str, Any]) -> None:
    """Skriv genstarten som Central-incident, så diagnostics ser den.

    Før denne rettelse publicerede detect_reboot() kun et event-bus-event
    og startede et repository-tjek — ingen incident blev nogensinde
    skrevet, så diagnostics var blind for alle genstarter (målt
    10-14/12-2026: tre genstarter og fire hangs, nul incidents).
    runtime_guard dækker kun guard-initierede hang-restarts fra
    14/12-2026 (9090793bc), ikke OOM, systemd-restarts eller planlagte
    genstarter. Selv-sikker: en incident-fejl må aldrig vælte boot.
    """
    try:
        from core.runtime.db_central_incidents import record_central_incident

        classification = str(result.get("classification") or "unknown")
        planned = classification == "planned"
        kind = "restart_planned" if planned else "restart_unexpected"
        severity = "info" if planned else "error"
        event_at = result.get("process_started_at") or result.get("at")
        cause = (
            "planlagt/rent shutdown (graceful-markør fra forrige proces)"
            if planned else
            "ingen gyldig graceful-markør — årsag ukendt "
            "(nedbrud, OOM/kill eller tabt markør kan ikke skelnes her)"
        )
        message = (
            f"Genstart registreret: {cause}. "
            f"Processtart: {result.get('process_started_at') or 'ukendt'}; "
            f"opdaget: {result.get('detected_at')}; "
            f"sidste tik før: {result.get('prev_seen_at') or 'ukendt'}; "
            f"shutdown-markør: {result.get('shutdown_at') or 'ingen'}; "
            f"gab siden sidste tik: {result.get('downtime_seconds')}s "
            f"(tik-kvantiseret, ikke målt nedetid); "
            f"pid {result.get('prev_pid')} -> {result.get('current_pid')}."
        )
        record_central_incident(
            cluster="runtime", nerve="reboot", kind=kind,
            severity=severity, message=message, ts=event_at,
        )
    except Exception as exc:
        logger.warning("reboot_awareness: incident fejlede: %s", exc)


def detect_reboot() -> dict[str, Any] | None:
    """Compare previous last_seen to now; emit an event if this is a fresh boot.

    Runs once per process via _DETECTION_RUN flag. Subsequent calls no-op.
    """
    global _DETECTION_RUN, _EVENT_RESULT
    if _DETECTION_RUN:
        return _EVENT_RESULT
    _DETECTION_RUN = True

    data = _load()
    now = datetime.now(UTC)
    prev_seen_str = data.get("last_seen_at")
    prev_pid = data.get("last_seen_pid")
    current_pid = os.getpid()
    process_started = _process_start_at()

    if not prev_seen_str:
        # First ever boot — no prior marker
        result = {
            "kind": "reboot.first_boot",
            "classification": "first_boot",
            "current_pid": current_pid,
            "at": (process_started or now).isoformat(),
            "detected_at": now.isoformat(),
            "process_started_at": (
                process_started.isoformat() if process_started else None),
        }
    else:
        try:
            prev_seen = datetime.fromisoformat(str(prev_seen_str).replace("Z", "+00:00"))
            gap_seconds = max(0, int((now - prev_seen).total_seconds()))
        except Exception:
            prev_seen = None
            gap_seconds = 0

        if prev_pid == current_pid:
            # Same process — not actually a reboot, just startup hook called mid-process
            _EVENT_RESULT = None
            return None

        classification, graceful = _classify_restart(data, prev_pid)
        direction = "completed" if graceful else "unexpected"
        # Gabbet måles til procestens faktiske start, når den kendes —
        # ikke til detektionstikket, som kan ligge ~15 min senere.
        # prev_seen er stadig sidste tik før døden, så gabbet er en øvre
        # grænse for nedetiden, ikke nedetiden selv.
        if prev_seen is not None and process_started is not None:
            gap_seconds = max(
                0, int((process_started - prev_seen).total_seconds()))
        result = {
            "kind": f"reboot.{direction}",
            "classification": classification,
            "downtime_seconds": gap_seconds,
            "graceful": graceful,
            "prev_pid": prev_pid,
            "current_pid": current_pid,
            "at": (process_started or now).isoformat(),
            "detected_at": now.isoformat(),
            "process_started_at": (
                process_started.isoformat() if process_started else None),
            "prev_seen_at": prev_seen_str,
            "shutdown_at": data.get("last_shutdown_at"),
        }

    _EVENT_RESULT = dict(result)

    # Clear the shutdown_type marker (start of new process)
    data["last_shutdown_type"] = None
    data["last_seen_at"] = now.isoformat()
    data["last_seen_pid"] = current_pid
    # last_boot_at er genstartens tid, ikke detektionens. Uptime og
    # morgen-diagnosen læser dette felt; med detektionstiden lå alle
    # genstarter 11-12 min for sent (10-11/12-2026).
    data["last_boot_at"] = (process_started or now).isoformat()
    data["last_boot_event"] = result
    _save(data)

    if result["kind"] != "reboot.first_boot":
        _record_restart_incident(result)

    # Publish event
    try:
        from core.eventbus.bus import event_bus
        event_bus.publish(result["kind"], result)
    except Exception:
        pass

    from core.services.reboot_repository_check import schedule_check
    schedule_check(result)

    # Install signal handlers for graceful shutdown detection
    _install_signal_handlers()

    return result


def tick(_seconds: float = 0.0) -> dict[str, Any]:
    """Heartbeat hook: first call triggers detect_reboot(), thereafter
    updates last_seen timestamp."""
    if not _DETECTION_RUN:
        detect_reboot()
    _update_last_seen(os.getpid())
    return {"ok": True}


def get_last_boot_event() -> dict[str, Any] | None:
    return _load().get("last_boot_event")


#: Hvor laenge efter sidste tik systemet stadig regnes som levende.
#:
#: `tick()` kaldes fra hjerteslaget. Vinduet skal vaere rundhaandet nok til at
#: et langsomt tik ikke slukker lampen, og kort nok til at et doedt hjerteslag
#: bliver synligt. Et hjerteslag der har staaet stille i en halv time er ikke
#: «lidt forsinket».
_LEVENDE_VINDUE_S = 1800.0


def _tikket_for_nylig(last_seen: Any, now: datetime) -> bool:
    """Har nogen proces tikket inden for vinduet? Ukendt tid regnes som nej."""
    if not last_seen:
        return False
    try:
        set_dt = datetime.fromisoformat(str(last_seen).replace("Z", "+00:00"))
    except Exception:  # et ulaeseligt tidsstempel siger intet om liv, og et
        return False   # gaet paa «levende» ville taende lampen paa ingenting

    return (now - set_dt).total_seconds() <= _LEVENDE_VINDUE_S


def build_reboot_awareness_surface() -> dict[str, Any]:
    data = _load()
    last_event = data.get("last_boot_event") or {}
    last_seen = data.get("last_seen_at")
    now = datetime.now(UTC)
    uptime_seconds: int | None = None
    boot_at = data.get("last_boot_at")
    if boot_at:
        try:
            boot_dt = datetime.fromisoformat(str(boot_at).replace("Z", "+00:00"))
            uptime_seconds = max(0, int((now - boot_dt).total_seconds()))
        except Exception:
            pass
    return {
        # `active` maa IKKE vaere `_DETECTION_RUN`.
        #
        # Det er et modul-flag pr. proces, sat naar detektionen koerer. Bygges
        # overfladen i en anden proces end den der tikker — og det goer den:
        # `jarvis-api` serverer flader, `jarvis-runtime` tikker — er flaget
        # falsk selv om alt virker. Maalt 25/9-2026 stod systemet «active:
        # false» med summary «Genstartet uventet efter 42890s nede»: data'en
        # var aegte, flaget var det ikke.
        #
        # Samme fejlklasse som `_PENDING_APPROVALS` samme morgen — en
        # modul-variabel brugt som delt tilstand mellem to processer.
        #
        # Sandheden ligger paa disken: der ER et bod-event, og NOGEN har tikket
        # for nylig. Begge dele kan enhver proces laese.
        "active": bool(last_event) and _tikket_for_nylig(last_seen, now),
        "last_boot_event": last_event,
        "uptime_seconds": uptime_seconds,
        "last_seen_at": last_seen,
        "current_pid": os.getpid(),
        "summary": _surface_summary(last_event, uptime_seconds),
    }


def _surface_summary(event: dict[str, Any], uptime: int | None) -> str:
    if not event:
        return "Ingen reboot-data endnu"
    kind = str(event.get("kind") or "")
    uptime_str = ""
    if uptime is not None:
        hours = uptime // 3600
        minutes = (uptime % 3600) // 60
        if hours > 0:
            uptime_str = f" (oppe {hours}h{minutes}m)"
        else:
            uptime_str = f" (oppe {minutes}m)"
    if kind == "reboot.first_boot":
        return f"Første boot{uptime_str}"
    if kind == "reboot.completed":
        downtime = int(event.get("downtime_seconds") or 0)
        return f"Genstartet rent efter {downtime}s nede{uptime_str}"
    if kind == "reboot.unexpected":
        downtime = int(event.get("downtime_seconds") or 0)
        return f"Genstartet uventet efter {downtime}s nede{uptime_str}"
    return f"{kind}{uptime_str}"


def build_reboot_awareness_prompt_section() -> str | None:
    """Announce recent reboot once; stays silent after first ~10 min."""
    data = _load()
    last_event = data.get("last_boot_event") or {}
    if not last_event:
        return None
    boot_at = data.get("last_boot_at")
    if not boot_at:
        return None
    try:
        boot_dt = datetime.fromisoformat(str(boot_at).replace("Z", "+00:00"))
    except Exception:
        return None
    if (datetime.now(UTC) - boot_dt) > timedelta(minutes=15):
        return None
    kind = str(last_event.get("kind") or "")
    if kind == "reboot.first_boot":
        return "Jeg er nystartet — første boot."
    if kind == "reboot.completed":
        downtime = int(last_event.get("downtime_seconds") or 0)
        return f"Jeg er vågnet igen efter rent shutdown ({downtime}s nede)."
    if kind == "reboot.unexpected":
        downtime = int(last_event.get("downtime_seconds") or 0)
        return f"Jeg er genstartet uventet efter {downtime}s nede — noget afbrød mig."
    return None
