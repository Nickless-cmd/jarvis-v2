"""One host lock for the service pair. A request is never proof of a restart."""
from __future__ import annotations

import fcntl
import json
import logging
import os
import re
import subprocess
import time
from contextlib import contextmanager
from http.client import HTTPConnection, HTTPException
from pathlib import Path

from core.runtime.config import JARVIS_HOME

STATE = Path(JARVIS_HOME) / "state"
PORTS = {"jarvis-api": 8080, "jarvis-runtime": 8011}
# Cold runtime startup has taken 40–45 seconds even after systemd
# reports active. Extend observation only, never issue a second restart.
HEALTH_WINDOW_S = 75
TRIES = HEALTH_WINDOW_S + 1
logger = logging.getLogger(__name__)


class Deferred(Exception):
    """No new service command was dispatched."""


@contextmanager
def _exclusive():
    STATE.mkdir(parents=True, exist_ok=True)
    with (STATE / "deploy.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def waiting(request: str) -> Path:
    """Only a random request ID may select a confirmation within state/."""
    if not re.fullmatch("[0-9a-f]{32}", request):
        raise ValueError("Ugyldigt genstarts-id")
    return STATE / f"restart-{request}.waiting"


def _write(path, data):
    tmp = path.with_suffix(".tmp-" + os.urandom(8).hex())
    with tmp.open("x") as f:
        json.dump(data, f)
        f.flush()
        os.fsync(f.fileno())
    tmp.replace(path)


def unresolved(request):
    """Keep only the receipt owned by an indeterminate action."""
    path = STATE / "deploy-inflight.json"
    try:
        return json.loads(path.read_text())["request"] == request
    except FileNotFoundError:  # Uden journal er der intet igangværende forsøg.
        return False
    except (OSError, KeyError, TypeError, ValueError):  # Ukendt tilstand kræver at kvitteringen bevares.
        return True


def _ready(request, message="", restarted=None):
    if not request:
        return
    path = waiting(request)
    if path.exists():
        if message or restarted:
            data = json.loads(path.read_text())
            if message:
                data["custom_message"] = message
            if restarted:
                data["services"] = restarted
            _write(path, data)
        path.replace(path.with_suffix(".ready"))


def _version(service):
    conn = HTTPConnection("127.0.0.1", PORTS[service], timeout=2)
    try:
        conn.request("GET", "/health")
        response = conn.getresponse()
        if response.status == 200:
            info = json.loads(response.read(65536))
            if isinstance(info, dict) and info.get("ok") is True:
                sha = str(info.get("commit_full"))
                if re.fullmatch("[0-9a-f]{40}", sha):
                    return sha
    except (OSError, HTTPException, ValueError) as exc:
        logger.debug("Health %s: %s", service, exc)
    finally:
        conn.close()
    return ""


def _invocation(service):
    result = subprocess.run(["systemctl", "show", service, "-p", "InvocationID", "--value"],
                            capture_output=True, text=True, timeout=5, check=True)
    value = result.stdout.strip()
    if not re.fullmatch("[0-9a-f]{32}", value):
        raise Deferred("Kunne ikke måle systemd-instans")
    return value


def _settle(intent, *, attempts):
    if not intent.exists():
        return True
    try:
        record = json.loads(intent.read_text())
        target, services = record["target"], record["services"]
        previous, issued = record["previous"], record["issued"]
        if (not re.fullmatch("[a-f0-9]{40}", target) or not services
                or not set(services) <= PORTS.keys() or not isinstance(previous, dict)
                or not issued or not set(issued) <= set(services) or not set(previous) <= set(issued)):
            return False
        deadline = time.monotonic() + HEALTH_WINDOW_S
        for attempt in range(attempts):
            if attempt:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                time.sleep(min(1.0, remaining))
            if (all(_version(svc) == target for svc in issued)
                    and all(_invocation(svc) != old for svc, old in previous.items())):
                if set(issued) != set(record["needed"]):
                    # Only the dispatched prefix was confirmed. A new deploy can
                    # now pick up the rest. Never report success for this request.
                    if record["request"]:
                        waiting(record["request"]).unlink(missing_ok=True)
                    intent.unlink()
                    return True
                if any(_version(svc) != target for svc in services if svc not in issued):
                    continue
                _ready(record["request"], restarted=issued)
                intent.unlink()
                return True
    except (KeyError, ValueError, TypeError, OSError, subprocess.SubprocessError, Deferred) as exc:
        logger.warning("Uafklaret genstart: %s", exc)
    return False


def recover():
    """Called off the startup thread. Observe only, never dispatch a restart."""
    with _exclusive():
        if not _settle(STATE / "deploy-inflight.json", attempts=TRIES):
            logger.warning("Tidligere genstart er stadig uafklaret")


def _restart(service):
    result = subprocess.run(["sudo", "systemctl", "restart", service],
                            capture_output=True, text=True, timeout=90)
    if result.returncode:
        raise RuntimeError(f"{service}: {result.stderr.strip()[:200]}")


def dispatch(services, *, target, request, maintenance, checkout, busy):
    """Serialize both callers from the last idle/checkout checks through health."""
    if not services or not set(services) <= PORTS.keys():
        raise Deferred("Ukendt tjeneste")
    with _exclusive():
        problem = checkout()
        if problem:
            raise Deferred(problem)
        intent = STATE / "deploy-inflight.json"
        if not _settle(intent, attempts=1):
            raise Deferred("Tidligere genstart er uafklaret, kontrollér begge tjenester")
        if request and not waiting(request).exists():
            raise Deferred("Genstartsbestilling mangler eller er allerede udført")
        # A standalone operator invocation with no deploy target is maintenance.
        if not target:
            for service in services:
                if busy():
                    raise Deferred("Ny tur før vedligeholdelse")
                _restart(service)
            return "genstartede " + ", ".join(services)
        versions = {svc: _version(svc) for svc in services}
        if not maintenance and not all(versions.values()):
            raise Deferred("Kan ikke måle den kørende version")
        # Runtime may own the child process. Restart that unit last.
        needed = [svc for svc in PORTS if svc in services and (maintenance or versions[svc] != target)]
        previous = {svc: _invocation(svc) for svc in needed if versions[svc] == target}
        problem = checkout()
        if problem:
            raise Deferred(problem)
        if not needed:
            message = f"{target[:9]} kører allerede på {', '.join(services)}. Ingen ny genstart."
            _ready(request, message)
            return message
        if busy():
            raise Deferred("Ny tur eller ukendt aktivitet efter ventetid")
        issued = []
        try:
            for svc in needed:
                if issued and (checkout() or busy()):
                    raise RuntimeError("Delvis genstart stoppet ved ny aktivitet eller versionsskift")
                issued.append(svc)
                _write(intent, dict(target=target, request=request, services=services,
                                    previous={s: previous[s] for s in issued if s in previous},
                                    needed=needed, issued=issued))
                _restart(svc)
        except (RuntimeError, FileNotFoundError, PermissionError):
            # A definite negative result is different from a lost reply.
            intent.unlink()
            raise
        if not _settle(intent, attempts=TRIES):
            raise RuntimeError("Genstart sendt, men den kørende version er ikke verificeret")
        return "genstartede " + ", ".join(needed) + " og verificerede " + target
