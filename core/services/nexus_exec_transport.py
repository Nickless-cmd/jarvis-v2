"""SSH-transport mellem gatewayen (CT105) og exec-workeren på Nexus.

Samme form som ``nexus_inspect_transport``: JSON på stdin, JSON på stdout,
ingen shell på fjernsiden og ``BatchMode=yes``. Forskellen er scriptet
(exec-workeren) og timeouten — en sandkasse-kommando må tage op til 300 s.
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


__all__ = ["EXEC_WORKER", "EXEC_SSH_TIMEOUT_S", "SSH_TIMEOUT_S", "TransportError", "make_exec_worker"]
