"""SSH-transport mellem gatewayen (CT105) og exec-workeren på Nexus.

Samme form som ``nexus_inspect_transport``: JSON på stdin, JSON på stdout,
ingen shell på fjernsiden og ``BatchMode=yes``. Forskellen er scriptet
(exec-workeren) og timeouten — en sandkasse-kommando må tage op til 300 s.

To workere findes på Nexus:

* ``bs``-workeren (``/srv/nexus-inspect/worker/nexus_exec_worker.py``) — den
  oprindelige, som ``external:chatgpt`` bruger. Den læser bs' repo og runtime.
* ``muse``-workeren (``/srv/nexus-work/muse/nexus_exec_worker.py``) — den delte
  worker for agent-principaler (muse, finch). Den kører som Unix-brugeren
  ``muse``, har principalens eget worktree under ``/srv/nexus-work/<principal>/repo``
  og kan ikke læse bs' runtime.

Principalen vælges server-side ud fra sessionen — aldrig af klienten.
"""
from __future__ import annotations

from core.services.nexus_inspect_transport import (
    NEXUS_HOST,
    NEXUS_USER,
    REMOTE_PYTHON,
    SSH_TIMEOUT_S,
    TransportError,
    make_ssh_worker,
)

EXEC_WORKER = "/srv/nexus-inspect/worker/nexus_exec_worker.py"
EXEC_SSH_TIMEOUT_S = 330

#: Principal → (SSH-bruger, worker-script). Hver agent-principal kører som sin
#: egen Unix-bruger i sit eget worktree under /srv/nexus-work/<navn>/, så
#: uid'en på kaldet er principalens egen — ikke en andens.
_PRINCIPAL_WORKERS: dict[str, tuple[str, str]] = {
    "external:muse": ("muse", "/srv/nexus-work/muse/nexus_exec_worker.py"),
    "external:muse2": ("muse", "/srv/nexus-work/muse/nexus_exec_worker.py"),
    "external:finch": ("muse", "/srv/nexus-work/muse/nexus_exec_worker.py"),
    "external:chatgpt": ("gpt", "/srv/nexus-work/gpt/nexus_exec_worker.py"),
}


def principal_target(principal: str) -> tuple[str, str] | None:
    """Returnér (SSH-bruger, worker-script) for en agent-principal, ellers None."""
    return _PRINCIPAL_WORKERS.get(str(principal or "").strip())


def make_exec_worker(
    *,
    host: str = NEXUS_HOST,
    user: str = NEXUS_USER,
    remote_script: str = EXEC_WORKER,
    python: str = REMOTE_PYTHON,
    timeout_s: int = EXEC_SSH_TIMEOUT_S,
):
    """Returnér en gateway-worker der kalder exec-workeren på Nexus over SSH."""
    return make_ssh_worker(
        host=host,
        user=user,
        remote_script=remote_script,
        python=python,
        timeout_s=timeout_s,
    )


def make_principal_worker(
    *,
    host: str = NEXUS_HOST,
    python: str = REMOTE_PYTHON,
    timeout_s: int = EXEC_SSH_TIMEOUT_S,
):
    """Returnér en worker der vælger SSH-bruger og worker ud fra sessionens principal.

    Sessionen bærer principalen (sat af gatewayen ved ``open_session``), så
    valget kan ikke styres af klienten. En principal uden egen worker afvises —
    der faldes ikke tilbage på bs-workeren, for et kald må ikke ende i en andens
    stol.
    """
    workers: dict[tuple[str, str], object] = {}

    def worker(session: dict, operation: str, params: dict):
        principal = str(session.get("principal") or "").strip()
        target = principal_target(principal)
        if target is None:
            raise TransportError(f"UNKNOWN_PRINCIPAL: {principal or '(tom)'} har ingen worker")
        user, script = target
        if target not in workers:
            workers[target] = make_exec_worker(
                host=host, user=user, remote_script=script, python=python, timeout_s=timeout_s,
            )
        return workers[target](session, operation, params)

    return worker


__all__ = [
    "EXEC_WORKER",
    "EXEC_SSH_TIMEOUT_S",
    "SSH_TIMEOUT_S",
    "TransportError",
    "make_exec_worker",
    "make_principal_worker",
    "principal_target",
]
