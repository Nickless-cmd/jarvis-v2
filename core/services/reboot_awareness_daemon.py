"""Reboot Awareness Daemon — proprioception: "I feel when I restart".

Mekanisme (hærdet efter GPT's review af PR #30, 15/12-2026):
- Kun heartbeat-processen (jarvis-runtime) skriver sin egen service-state;
  jarvis-api læser den. Hver service har sin egen markørfil, så en
  API-genstart aldrig kan overskrive runtime-historikken (R01). Den
  faktiske writer-callgraph er målt i koden: eneste produktionskalder af
  ``tick()`` er ``heartbeat_daemon_ticks.tik_indre_daemoner`` (runtime);
  API-siden kalder kun surface/prompt/get_last_boot_event.
- Enhver read-modify-write serialiseres med trådlås + interproces-flock,
  unik tmp-fil og fsync af fil og mappe (R02). Signal-handleren tager
  ALDRIG den lås: den skriver sin shutdown-evidens i en separat fil med
  atomisk rename, så den ikke kan deadlocke eller overskrive et tik.
- En genstarts-overgang og dens pending incident persistéres i SAMME
  transaktion, før DB-skrivningen. Incidenten kvitteres først, når
  ``record_central_incident`` returnerer et row-id; ellers bliver den
  liggende som pending og genforsøges ved næste tik — også efter
  yderligere genstarter. Stabilt ``event_id`` gør replay idempotent (R03).
- Procesidentitet er service + boot_id + pid + start-ticks (+ systemd
  INVOCATION_ID når den findes), ikke pid alene (R04). Evidensdimensioner
  holdes adskilt: en SIGTERM-markør beviser shutdown-evidens og ren
  afslutning, aldrig intentionen "planned" (R05/R06). Ukendt årsag
  forbliver ukendt.
- Korrupt eller utilgængelig markør er ikke first_boot; korrupt evidens
  bevares i en sidefil (R09). Heartbeat-gab er en øvre grænse, ikke målt
  nedetid (R10), og fremtidige/naive tidsstempler håndteres eksplicit
  (R11).
"""
from __future__ import annotations

import contextlib
import fcntl
import hashlib
import json
import logging
import os
import signal
import socket
import threading
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Callable

from core.runtime.workspace_paths import shared_dir

logger = logging.getLogger(__name__)

_UNCLEAN_GAP_MINUTES = 30  # historisk tærskel; klassifikation bruger evidens, ikke gab
_DETECTION_RUN = False
_EVENT_RESULT: dict[str, Any] | None = None
_GENERATION: int | None = None
_HANDLER_STATUS: dict[str, Any] = {"installed": False, "previous": {}}
_THREAD_LOCK = threading.RLock()
_DETECT_LOCK = threading.Lock()
#: Tolerance for kronologi-validering (klokkeopløsning/skew + et tik der
#: når at skrive last_seen efter shutdown-markøren, før processen dør).
_CHRONOLOGY_TOLERANCE_S = 120.0
#: Pending-listen droppes aldrig tavst; over dette tal meldes degraded.
_PENDING_SOFT_CAP = 50


# ── Identitet og stier ───────────────────────────────────────────────────

def _service_id() -> str:
    """Denne proces' service. Runtime tikker; API læser.

    ``JARVIS_SERVICE_ID`` vinder hvis sat; ellers afgør den samme env-var
    som resten af systemet bruger til at skille de to processer.
    """
    explicit = str(os.getenv("JARVIS_SERVICE_ID") or "").strip()
    if explicit:
        return explicit
    raw = str(os.getenv("JARVIS_ENABLE_RUNTIME_SERVICES", "1")).strip().lower()
    return "jarvis-api" if raw in {"0", "false", "no", "off"} else "jarvis-runtime"


def _boot_id() -> str:
    try:
        return Path("/proc/sys/kernel/random/boot_id").read_text(
            encoding="utf-8").strip()
    except Exception:
        logger.debug("reboot_awareness: boot id unavailable", exc_info=True)
        return ""


def _start_ticks(pid: int | None = None) -> str:
    try:
        stat = Path(f"/proc/{pid or os.getpid()}/stat").read_text(encoding="utf-8")
        return stat[stat.rindex(")") + 2:].split()[19]  # felt 22
    except Exception:
        logger.debug("reboot_awareness: process start ticks unavailable", exc_info=True)
        return ""


def _identity() -> dict[str, Any]:
    pid = os.getpid()
    ticks = _start_ticks(pid)
    return {
        "service_id": _service_id(),
        "boot_id": _boot_id(),
        "pid": pid,
        "start_ticks": ticks,
        "invocation_id": str(os.getenv("INVOCATION_ID") or ""),
        "host": socket.gethostname(),
        # Samme form som process_identity.denne_proces(), så mærker kan
        # sammenholdes på tværs af moduler.
        "process_mark": f"{socket.gethostname()}:{pid}:{ticks or '0'}",
    }


def _identity_key(identity: Any) -> str:
    if not isinstance(identity, dict):
        return ""
    return "|".join(str(identity.get(k) or "") for k in
                    ("service_id", "boot_id", "host", "pid", "start_ticks"))


def _storage_dir() -> Path:
    return shared_dir() / "runtime"


def _storage_path(service_id: str | None = None) -> Path:
    return _storage_dir() / f"reboot_markers_{service_id or _service_id()}.json"


def _legacy_storage_path() -> Path:
    return _storage_dir() / "reboot_markers.json"


def _shutdown_path(service_id: str | None = None) -> Path:
    return _storage_dir() / f"reboot_shutdown_{service_id or _service_id()}.json"


# ── Holdbar, låst persistens ─────────────────────────────────────────────

def _fsync_dir(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _atomic_write_json(path: Path, data: dict[str, Any]) -> None:
    """Unik tmp i samme mappe + fsync + rename + fsync af mappe."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(
        f"{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    try:
        with tmp.open("w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        tmp.replace(path)
        _fsync_dir(path.parent)
    finally:
        with contextlib.suppress(OSError):
            tmp.unlink(missing_ok=True)


def _load_state(path: Path | None = None) -> tuple[str, dict[str, Any]]:
    """(status, data). Status: missing|valid|corrupt|unavailable (R09)."""
    path = path or _storage_path()
    try:
        raw = path.read_text(encoding="utf-8")
    except FileNotFoundError:  # En manglende markør er en særskilt tilstand.
        return "missing", {}
    except OSError as exc:
        logger.warning("reboot_awareness: marker unavailable: %s", exc)
        return "unavailable", {}
    try:
        data = json.loads(raw)
    except ValueError as exc:
        logger.warning("reboot_awareness: marker corrupt: %s", exc)
        return "corrupt", {}
    if not isinstance(data, dict):
        logger.warning("reboot_awareness: marker corrupt: not an object")
        return "corrupt", {}
    return "valid", data


def _load() -> dict[str, Any]:
    """Bagudkompatibel læser (mortality_awareness m.fl.).

    Læser runtime-state; falder tilbage til den gamle fælles fil, så en
    læser i API-processen ser det samme som før migreringen.
    """
    status, data = _load_state(_storage_path("jarvis-runtime"))
    if status == "valid":
        return data
    status, data = _load_state(_legacy_storage_path())
    return data if status == "valid" else {}


def _save(data: dict[str, Any]) -> None:
    """Bagudkompatibel skriver til egen service-fil. Fejl meldes, sluges ikke tavst."""
    try:
        _atomic_write_json(_storage_path(), data)
    except Exception as exc:
        logger.warning("reboot_awareness: save failed: %s", exc)


@contextlib.contextmanager
def _marker_lock():
    """Serialisér hele read-modify-write på tværs af tråde og processer."""
    lock_path = _storage_path().with_suffix(".lock")
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with _THREAD_LOCK:
        with lock_path.open("a+") as handle:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def _transact(mutator: Callable[[str, dict[str, Any]], Any]) -> Any:
    """Læs, mutér og gem under lås. Mutatoren returnerer transaktionens svar.

    Returnerer (status, svar). Ved skrivefejl propageres fejlen, så
    kalderen aldrig melder falsk succes (R02/R03).
    """
    with _marker_lock():
        status, data = _load_state()
        if status == "missing" and _service_id() == "jarvis-runtime":
            # Migrering: den gamle fælles fil var runtime-ejet i praksis
            # (kun heartbeat-tikket skrev den). Læs den som udgangspunkt,
            # men skriv fremover kun til service-filen.
            legacy_status, legacy = _load_state(_legacy_storage_path())
            if legacy_status == "valid":
                status, data = "valid", legacy
        result = mutator(status, data)
        _atomic_write_json(_storage_path(), data)
        return status, result


def _preserve_corrupt(path: Path) -> str | None:
    """Bevar korrupt evidens i en sidefil i stedet for at overskrive den."""
    try:
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S")
        dest = path.with_name(f"{path.name}.corrupt-{stamp}")
        if not dest.exists():
            dest.write_bytes(path.read_bytes())
            _fsync_dir(path.parent)
        return str(dest)
    except OSError as exc:
        logger.warning("reboot_awareness: could not preserve corrupt marker: %s", exc)
        return None


# ── Tid ──────────────────────────────────────────────────────────────────

def _parse_ts(value: Any) -> datetime | None:
    parsed, _quality = _parse_ts_quality(value)
    return parsed


def _parse_ts_quality(value: Any) -> tuple[datetime | None, str]:
    """(tid, kvalitet). Naive tider tolkes som UTC men markeres som naive."""
    if not value:
        return None, "missing"
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except Exception:
        logger.debug("reboot_awareness: invalid timestamp", exc_info=True)
        return None, "invalid"
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC), "naive_assumed_utc"
    return parsed.astimezone(UTC), "aware"


def _process_start_at() -> datetime | None:
    """Denne proces' faktiske starttid fra /proc — ikke detektionstiden.

    /proc/self/stat felt 22 (starttime i clock ticks siden boot) + btime
    fra /proc/stat. Det er et estimat med tik-opløsning, ikke en præcis
    måling af service-tilgængelighed (R11). Ukendt på ikke-Linux.
    """
    try:
        ticks = int(_start_ticks())
        ticks_per_second = os.sysconf("SC_CLK_TCK")
        btime = None
        for line in Path("/proc/stat").read_text(encoding="utf-8").splitlines():
            if line.startswith("btime "):
                btime = int(line.split()[1])
                break
        if btime is None or ticks_per_second <= 0:
            return None
        return datetime.fromtimestamp(btime + ticks / ticks_per_second, tz=UTC)
    except Exception:
        logger.debug("reboot_awareness: process start unavailable", exc_info=True)
        return None


def _btime() -> int | None:
    try:
        for line in Path("/proc/stat").read_text(encoding="utf-8").splitlines():
            if line.startswith("btime "):
                return int(line.split()[1])
    except Exception:
        logger.debug("reboot_awareness: btime unavailable", exc_info=True)
    return None


def _process_start_from_identity(identity: Any) -> datetime | None:
    """Starttid for en gemt identitet — kun gyldig i samme boot.

    En forgænger kan være startet og dræbt mellem to tik; dens identitet
    bærer start_ticks, så starttiden kan udledes efter processen er væk.
    En anden boot gør tikkene meningsløse.
    """
    if not isinstance(identity, dict):
        return None
    if str(identity.get("boot_id") or "") != _boot_id():
        return None
    try:
        ticks = int(identity.get("start_ticks") or 0)
    except (TypeError, ValueError):  # korrupt identitet: ingen starttid at udlede
        return None
    ticks_per_second = os.sysconf("SC_CLK_TCK")
    btime = _btime()
    if ticks <= 0 or btime is None or ticks_per_second <= 0:
        return None
    return datetime.fromtimestamp(btime + ticks / ticks_per_second, tz=UTC)


# ── Shutdown-evidens (signal-handleren rører aldrig hovedlåsen) ─────────

def _graceful_shutdown_marker() -> None:
    """Skriv shutdown-evidens i separat fil. Ingen lås, ingen RMW (R02/R07)."""
    try:
        identity = _identity()
        _atomic_write_json(_shutdown_path(), {
            "shutdown_at": datetime.now(UTC).isoformat(),
            "shutdown_type": "graceful",
            "evidence": "signal",
            "identity": identity,
            "pid": identity["pid"],
        })
    except Exception as exc:
        logger.warning("reboot_awareness: shutdown marker failed: %s", exc)


def _signal_handler(signum: int, _frame: Any) -> None:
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
    # Bevar en tidligere custom handler ved at kalde den; ellers default.
    previous = _HANDLER_STATUS.get("previous_handlers", {}).get(signum)
    if callable(previous):
        try:
            previous(signum, _frame)
            return
        except Exception:
            pass
    signal.signal(signum, signal.SIG_DFL)
    os.kill(os.getpid(), signum)


def _install_signal_handlers() -> dict[str, Any]:
    """Installér tidligt, mål faktisk status, bevar eksisterende handlers."""
    global _HANDLER_STATUS
    # Retry må ikke slette tidligere gemte handlers (Codex P2, PR #36):
    # er vores handler allerede installeret, er den gemte previous stadig
    # den, der skal kaldes ved shutdown.
    previous: dict[int, Any] = dict(
        _HANDLER_STATUS.get("previous_handlers") or {})
    status: dict[str, Any] = {"installed": False, "previous": {}, "errors": {}}
    for signum in (signal.SIGTERM, signal.SIGINT):
        try:
            old = signal.getsignal(signum)
            if old is _signal_handler:
                status["previous"][int(signum)] = "already_installed"
                continue
            previous[signum] = old
            status["previous"][int(signum)] = (
                "default" if old == signal.SIG_DFL else
                "ignore" if old == signal.SIG_IGN else "custom")
            signal.signal(signum, _signal_handler)
        except Exception as exc:  # fx ikke-hovedtråd: mål det, slug det ikke
            status["errors"][int(signum)] = type(exc).__name__
    status["installed"] = not status["errors"]
    status["previous_handlers"] = previous
    _HANDLER_STATUS = status
    return status


# ── Klassifikation: evidensdimensioner, aldrig falsk planned ────────────

def _shutdown_evidence(data: dict[str, Any]) -> dict[str, Any]:
    """Saml shutdown-evidens fra separat fil eller legacy-felter."""
    status, evidence = _load_state(_shutdown_path())
    if status == "valid" and evidence:
        return evidence
    if str(data.get("last_shutdown_type") or "") == "graceful":
        return {
            "shutdown_at": data.get("last_shutdown_at"),
            "shutdown_type": "graceful",
            "evidence": "legacy_marker",
            "pid": data.get("last_shutdown_pid"),
            "identity": data.get("last_shutdown_identity"),
        }
    return {}


def _classify_restart(data: dict[str, Any], prev_identity: Any,
                      prev_seen: datetime | None,
                      prev_started: datetime | None,
                      new_started: datetime | None) -> dict[str, Any]:
    """Adskilte evidensdimensioner (R05/R06).

    SIGTERM-evidens kan give outcome=clean, men intention forbliver
    unknown: en watchdog bruger også SIGTERM. Kun autoritativ
    deployment-evidens (som denne daemon ikke har) kan give planned.
    """
    evidence = _shutdown_evidence(data)
    base = {
        "shutdown_evidence": "missing",
        "outcome": "unknown",
        "intention": "unknown",
        "cause": "unknown",
        "evidence_source": "none",
        "classification": "unexpected",
        "graceful": False,
        "shutdown_at": None,
    }
    if not evidence:
        return base
    base["shutdown_at"] = evidence.get("shutdown_at")
    base["evidence_source"] = str(evidence.get("evidence") or "marker")

    # Identitet: evidensen skal tilhøre den proces, der tikkede sidst — eller
    # en forgænger der startede og døde mellem to tik (dens markør bærer
    # dens egen identitet, mens tilstanden husker den sidst tikkende).
    ev_identity = evidence.get("identity")
    if isinstance(ev_identity, dict) and isinstance(prev_identity, dict):
        if _identity_key(ev_identity) != _identity_key(prev_identity):
            tol = timedelta(seconds=_CHRONOLOGY_TOLERANCE_S)
            ev_started = _process_start_from_identity(ev_identity)
            ev_shutdown, _q = _parse_ts_quality(evidence.get("shutdown_at"))
            if not (ev_started is not None and prev_seen is not None
                    and ev_shutdown is not None
                    and ev_started >= prev_seen - tol
                    and ev_started <= ev_shutdown + tol):
                base["shutdown_evidence"] = "invalid"
                return base
    else:
        ev_pid = evidence.get("pid")
        prev_pid = (prev_identity or {}).get("pid") if isinstance(
            prev_identity, dict) else data.get("last_seen_pid")
        try:
            if ev_pid is None or prev_pid is None or int(ev_pid) != int(prev_pid):
                base["shutdown_evidence"] = "invalid"
                return base
        except (TypeError, ValueError):
            base["shutdown_evidence"] = "invalid"
            return base

    shutdown_at, quality = _parse_ts_quality(evidence.get("shutdown_at"))
    if shutdown_at is None:
        base["shutdown_evidence"] = "invalid"
        return base
    base["shutdown_time_quality"] = quality

    # Kronologi: prev_start <= last_seen <= shutdown <= new_start (±tolerance).
    tol = timedelta(seconds=_CHRONOLOGY_TOLERANCE_S)
    if prev_started is not None and shutdown_at < prev_started - tol:
        base["shutdown_evidence"] = "invalid"
        return base
    if prev_seen is not None and shutdown_at < prev_seen - tol:
        base["shutdown_evidence"] = "invalid"
        return base
    if new_started is not None and shutdown_at > new_started + tol:
        base["shutdown_evidence"] = "invalid"
        return base

    base.update({
        "shutdown_evidence": "observed",
        "outcome": "clean",
        "classification": "clean_shutdown",
        "graceful": True,
    })
    return base


def _stable_event_id(service_id: str, prev_identity: Any,
                     new_identity: dict[str, Any]) -> str:
    """Uændret ved replay af samme overgang; forskellig for hver genstart."""
    raw = "|".join([
        service_id,
        _identity_key(prev_identity) or "unknown-prev",
        _identity_key(new_identity),
    ])
    return "restart-" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


# ── Incident-levering: pending først, kvittering efter commit ───────────

def _incident_fields(result: dict[str, Any]) -> dict[str, Any]:
    classification = str(result.get("classification") or "unknown")
    clean = classification == "clean_shutdown"
    kind = "restart_clean" if clean else (
        "restart_unknown" if classification == "unknown"
        else "restart_unexpected")
    cause = (
        "ren afslutning observeret (shutdown-evidens); intention ukendt"
        if clean else
        "ingen gyldig shutdown-evidens — årsag ukendt "
        "(nedbrud, OOM/kill, watchdog eller tabt markør kan ikke skelnes her)")
    message = (
        f"Genstart registreret: {cause}. "
        f"Service: {result.get('service_id')}; "
        f"processtart: {result.get('process_started_at') or 'ukendt'}; "
        f"opdaget: {result.get('detected_at')}; "
        f"sidste tik før: {result.get('prev_seen_at') or 'ukendt'}; "
        f"shutdown-evidens: {result.get('shutdown_evidence')} "
        f"({result.get('shutdown_at') or 'ingen'}); "
        f"heartbeat-gab: {result.get('heartbeat_gap_seconds')}s "
        f"(øvre grænse for nedetid, ikke målt nedetid); "
        f"pid {result.get('prev_pid')} -> {result.get('current_pid')}; "
        f"event_id {result.get('event_id')}."
    )
    return {
        "cluster": "runtime", "nerve": "reboot", "kind": kind,
        "severity": "info" if clean else "error", "message": message,
        "ts": result.get("process_started_at") or result.get("at"),
        "event_id": result.get("event_id") or "",
    }


def _deliver_pending() -> dict[str, Any]:
    """Forsøg at levere alle pending incidents; kvittér kun efter row-id.

    Kaldes ved detektion og hvert tik (bounded retry uden at blokere
    opstart ud over selve DB-kaldet). Fejl lader posten stå — aldrig
    tavs drop, heller ikke over soft cap (så meldes degraded).
    """
    _status, pending = _transact(
        lambda _s, data: list(data.get("pending_incidents") or []))
    delivered: list[str] = []
    for entry in pending:
        result = entry.get("result") or {}
        try:
            from core.runtime.db_central_incidents import record_central_incident
            row_id = record_central_incident(**_incident_fields(result))
        except Exception as exc:
            logger.warning("reboot_awareness: incident delivery failed: %s", exc)
            row_id = None
        if row_id is not None:
            delivered.append(str(entry.get("event_id") or ""))
    if delivered:
        def _ack(_s: str, data: dict[str, Any]) -> None:
            data["pending_incidents"] = [
                e for e in (data.get("pending_incidents") or [])
                if str(e.get("event_id") or "") not in delivered]
        _transact(_ack)
    remaining = len(pending) - len(delivered)
    return {"pending": remaining, "delivered": len(delivered),
            "degraded": remaining > _PENDING_SOFT_CAP}


# ── Detektion ────────────────────────────────────────────────────────────

def detect_reboot() -> dict[str, Any] | None:
    """Registrér procesovergangen holdbart, lever pending, publicér event.

    Kører én gang pr. proces. Overgang + pending incident skrives i én
    transaktion FØR incident-levering, eventbus og repository-check, så
    et crash undervejs ikke kan tabe registreringen (R03).
    """
    # Én detektion ad gangen: samtidige kald må ikke levere pending to
    # gange eller skrive to overgange (krav 06).
    with _DETECT_LOCK:
        return _detect_reboot_locked()


def _detect_reboot_locked() -> dict[str, Any] | None:
    global _DETECTION_RUN, _EVENT_RESULT, _GENERATION
    if _DETECTION_RUN:
        return _EVENT_RESULT

    _install_signal_handlers()
    now = datetime.now(UTC)
    identity = _identity()
    process_started = _process_start_at()

    def _transition(status: str, data: dict[str, Any]) -> dict[str, Any] | None:
        global _GENERATION
        prev_identity = data.get("identity")
        prev_seen, seen_quality = _parse_ts_quality(data.get("last_seen_at"))
        prev_started = _parse_ts(data.get("process_started_at")
                                 or data.get("last_boot_at"))
        same_identity = (
            isinstance(prev_identity, dict)
            and _identity_key(prev_identity) == _identity_key(identity))
        legacy_same_pid = (
            not isinstance(prev_identity, dict)
            and data.get("last_seen_pid") == identity["pid"]
            and prev_seen is not None
            and (process_started is None or prev_seen >= process_started))
        if status == "valid" and (same_identity or legacy_same_pid):
            _GENERATION = int(data.get("generation") or 0)
            return None  # samme proces; startup-hook kaldt midt i processen

        generation = int(data.get("generation") or 0) + 1
        _GENERATION = generation
        event_id = _stable_event_id(identity["service_id"], prev_identity, identity)

        if status == "missing":
            classification = {
                "shutdown_evidence": "missing", "outcome": "unknown",
                "intention": "unknown", "cause": "unknown",
                "evidence_source": "none", "classification": "first_boot",
                "graceful": False, "shutdown_at": None}
            kind = "reboot.first_boot"
        elif status in {"corrupt", "unavailable"}:
            if status == "corrupt":
                _preserve_corrupt(_storage_path())
            classification = {
                "shutdown_evidence": "invalid", "outcome": "unknown",
                "intention": "unknown", "cause": "unknown",
                "evidence_source": f"marker_{status}",
                "classification": "unknown", "graceful": False,
                "shutdown_at": None}
            kind = "reboot.unknown"
        else:
            classification = _classify_restart(
                data, prev_identity, prev_seen, prev_started, process_started)
            kind = ("reboot.completed" if classification["graceful"]
                    else "reboot.unexpected")

        gap = None
        if prev_seen is not None and process_started is not None:
            gap = int((process_started - prev_seen).total_seconds())
            gap = gap if gap >= 0 else None  # forkert tidsorden = ukendt, ikke 0
        result: dict[str, Any] = {
            "kind": kind,
            "event_id": event_id,
            "service_id": identity["service_id"],
            "generation": generation,
            "identity": identity,
            "prev_identity": prev_identity,
            "current_pid": identity["pid"],
            "prev_pid": (prev_identity or {}).get("pid")
            if isinstance(prev_identity, dict) else data.get("last_seen_pid"),
            "at": (process_started or now).isoformat(),
            "detected_at": now.isoformat(),
            "process_started_at": (
                process_started.isoformat() if process_started else None),
            "process_start_quality": (
                "proc_estimate" if process_started else "unknown"),
            "prev_seen_at": data.get("last_seen_at"),
            "prev_seen_quality": seen_quality,
            "marker_status": status,
            # Gab er en øvre grænse; målt nedetid kendes ikke (R10).
            "heartbeat_gap_seconds": gap,
            "downtime_upper_bound_seconds": gap,
            "observed_downtime_seconds": None,
            "downtime_seconds": gap,  # bagudkompatibel alias = øvre grænse
            **classification,
        }

        pending = list(data.get("pending_incidents") or [])
        if kind != "reboot.first_boot" and not any(
                e.get("event_id") == event_id for e in pending):
            pending.append({"event_id": event_id, "result": result,
                            "queued_at": now.isoformat()})
        data.update({
            "identity": identity,
            "generation": generation,
            "service_id": identity["service_id"],
            "process_started_at": result["process_started_at"],
            "last_seen_at": now.isoformat(),
            "last_seen_pid": identity["pid"],
            "last_boot_at": result["at"],
            "last_boot_event": result,
            "pending_incidents": pending,
            "handler_status": {k: v for k, v in _HANDLER_STATUS.items()
                               if k != "previous_handlers"},
        })
        # Forbrugt shutdown-evidens ryddes i legacy-felterne; den separate
        # fil overskrives ved næste shutdown og valideres på identitet.
        data["last_shutdown_type"] = None
        return result

    try:
        _status, result = _transact(_transition)
    except Exception as exc:
        # Persistensfejl må aldrig meldes som succes eller vælte boot;
        # detektionen genforsøges ved næste tik.
        logger.warning("reboot_awareness: transition persist failed: %s", exc)
        return None

    _DETECTION_RUN = True
    _EVENT_RESULT = dict(result) if result else None
    if result is None:
        _deliver_pending_quietly()
        return None

    _deliver_pending_quietly()
    try:
        from core.eventbus.bus import event_bus
        event_bus.publish(result["kind"], result)
    except Exception:
        pass
    try:
        from core.services.reboot_repository_check import schedule_check
        schedule_check(result)
    except Exception:
        pass
    return result


def _deliver_pending_quietly() -> None:
    try:
        outcome = _deliver_pending()
        if outcome["pending"]:
            logger.warning(
                "reboot_awareness: %s pending restart incident(s) undelivered",
                outcome["pending"])
    except Exception as exc:
        logger.warning("reboot_awareness: pending delivery failed: %s", exc)


def _update_last_seen(pid: int) -> bool:
    """Heartbeat under lås. En forældet proces må ikke overskrive en nyere."""
    identity = _identity()

    def _mutate(_status: str, data: dict[str, Any]) -> bool:
        stored_identity = data.get("identity")
        stored_generation = int(data.get("generation") or 0)
        if _GENERATION is not None and stored_generation > _GENERATION:
            return False  # stale generation: nyere proces ejer state nu
        data["last_seen_at"] = datetime.now(UTC).isoformat()
        data["last_seen_pid"] = int(pid)
        if not isinstance(stored_identity, dict) and _DETECTION_RUN:
            # Kun efter holdbart persistéret detektion må heartbeat
            # fremrykke identiteten; ellers kan en forbigående
            # transition-fejl tabe genstarten permanent (Codex P1, PR #36).
            data["identity"] = identity
        return True

    try:
        _status, ok = _transact(_mutate)
        return bool(ok)
    except Exception as exc:
        logger.warning("reboot_awareness: heartbeat persist failed: %s", exc)
        return False


def tick(_seconds: float = 0.0) -> dict[str, Any]:
    """Heartbeat hook: første kald detekterer, derefter last_seen + retry."""
    if not _DETECTION_RUN:
        detect_reboot()
    if not _DETECTION_RUN:
        # Transitionen er ikke holdbart persistéret endnu: rør ikke
        # markøren, så næste tik genopdager overgangen i stedet for at
        # tage same_identity-grenen og tabe incidenten (Codex P1, PR #36).
        return {"ok": False}
    ok = _update_last_seen(os.getpid())
    _deliver_pending_quietly()
    return {"ok": ok}


def get_last_boot_event() -> dict[str, Any] | None:
    return _load().get("last_boot_event")


# ── Overflader ───────────────────────────────────────────────────────────

_LEVENDE_VINDUE_S = 1800.0


def _tikket_for_nylig(last_seen: Any, now: datetime) -> bool:
    """Levendetegn inden for vinduet. Fremtidige tider er ikke liveness."""
    seen, _quality = _parse_ts_quality(last_seen)
    if seen is None:
        return False
    age = (now - seen).total_seconds()
    return -_CHRONOLOGY_TOLERANCE_S <= age <= _LEVENDE_VINDUE_S


def build_reboot_awareness_surface() -> dict[str, Any]:
    data = _load()
    last_event = data.get("last_boot_event") or {}
    last_seen = data.get("last_seen_at")
    now = datetime.now(UTC)
    uptime_seconds: int | None = None
    boot_at, _q = _parse_ts_quality(data.get("last_boot_at"))
    if boot_at is not None:
        age = (now - boot_at).total_seconds()
        uptime_seconds = int(age) if age >= 0 else None
    pending = data.get("pending_incidents") or []
    return {
        # `active` er disk-sandhed, ikke et modul-flag: overfladen bygges
        # i jarvis-api, mens jarvis-runtime tikker (25/9-2026).
        "active": bool(last_event) and _tikket_for_nylig(last_seen, now),
        "last_boot_event": last_event,
        "uptime_seconds": uptime_seconds,
        "last_seen_at": last_seen,
        "current_pid": os.getpid(),
        "service_id": data.get("service_id"),
        "generation": data.get("generation"),
        "identity": data.get("identity"),
        "pending_incidents": len(pending),
        "pending_oldest_at": pending[0].get("queued_at") if pending else None,
        "pending_degraded": len(pending) > _PENDING_SOFT_CAP,
        "handler_status": data.get("handler_status"),
        "summary": _surface_summary(last_event, uptime_seconds),
    }


def _gap_text(event: dict[str, Any]) -> str:
    gap = event.get("heartbeat_gap_seconds", event.get("downtime_seconds"))
    if gap is None:
        return "nedetid ukendt"
    return f"heartbeat-gab højst {int(gap)}s, målt nedetid ukendt"


def _surface_summary(event: dict[str, Any], uptime: int | None) -> str:
    if not event:
        return "Ingen reboot-data endnu"
    kind = str(event.get("kind") or "")
    uptime_str = ""
    if uptime is not None:
        hours, minutes = uptime // 3600, (uptime % 3600) // 60
        uptime_str = f" (oppe {hours}h{minutes}m)" if hours else f" (oppe {minutes}m)"
    if kind == "reboot.first_boot":
        return f"Første boot{uptime_str}"
    if kind == "reboot.completed":
        return f"Genstartet efter ren afslutning ({_gap_text(event)}){uptime_str}"
    if kind == "reboot.unexpected":
        return f"Genstartet uventet ({_gap_text(event)}){uptime_str}"
    if kind == "reboot.unknown":
        return f"Genstart med ukendt evidens ({_gap_text(event)}){uptime_str}"
    return f"{kind}{uptime_str}"


def build_reboot_awareness_prompt_section() -> str | None:
    """Announce recent reboot once; stays silent after first ~10 min."""
    data = _load()
    last_event = data.get("last_boot_event") or {}
    if not last_event:
        return None
    boot_at, _q = _parse_ts_quality(data.get("last_boot_at"))
    if boot_at is None:
        return None
    age = datetime.now(UTC) - boot_at
    if age < timedelta(0) or age > timedelta(minutes=15):
        return None
    kind = str(last_event.get("kind") or "")
    if kind == "reboot.first_boot":
        return "Jeg er nystartet — første boot."
    if kind == "reboot.completed":
        return f"Jeg er vågnet igen efter ren afslutning ({_gap_text(last_event)})."
    if kind == "reboot.unexpected":
        return (f"Jeg er genstartet uventet ({_gap_text(last_event)}) "
                "— noget afbrød mig, årsagen er ukendt.")
    if kind == "reboot.unknown":
        return f"Jeg er genstartet, men evidensen er ukendt ({_gap_text(last_event)})."
    return None
