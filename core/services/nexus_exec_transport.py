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

#: Den delte worker for agent-principaler (muse, finch).
MUSE_WORKER = "/srv/nexus-work/muse/nexus_exec_worker.py"
MUSE_USER = "muse"

#: Principaler der bruger den delte muse-worker. Alt andet falder tilbage på bs-workeren.
_SHARED_PRINCIPALS = frozenset({"external:muse", "external:muse2", "external:finch", "external:chatgpt"})


def _uses_shared_worker(principal: str) -> bool:
    return str(principal or "").strip() in _SHARED_PRINCIPALS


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
    """Returnér en worker der vælger bs- eller muse-workeren ud fra sessionens principal.

    Sessionen bærer principalen (sat af gatewayen ved ``open_session``), så
    valget kan ikke styres af klienten. Ukendte principaler falder tilbage på
    bs-workeren — den oprindelige adfærd.
    """
    bs_worker = make_exec_worker(
        host=host, user=NEXUS_USER, remote_script=EXEC_WORKER, python=python, timeout_s=timeout_s,
    )
    muse_worker = make_exec_worker(
        host=host, user=MUSE_USER, remote_script=MUSE_WORKER, python=python, timeout_s=timeout_s,
    )

    def worker(session: dict, operation: str, params: dict):
        principal = str(session.get("principal") or "").strip()
        if _uses_shared_worker(principal):
            return muse_worker(session, operation, params)
        return bs_worker(session, operation, params)

    return worker


__all__ = [
    "EXEC_WORKER",
    "EXEC_SSH_TIMEOUT_S",
    "MUSE_WORKER",
    "MUSE_USER",
    "SSH_TIMEOUT_S",
    "TransportError",
    "make_exec_worker",
    "make_principal_worker",
]
