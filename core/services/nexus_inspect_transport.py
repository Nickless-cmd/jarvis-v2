"""SSH-transport mellem gatewayen (CT105) og inspect-workeren på Nexus.

Gatewayen tager en ``worker``-callable; denne transport er den konkrete
callable: den sender ``{session, params}`` som JSON på stdin over SSH til
nexussens inspect-worker og returnerer workerns ``result``.

Transporten har ingen shell på fjernsiden: argv'en er fast, og JSON'en sendes
på stdin. SSH kaldes med ``BatchMode=yes`` så et manglende nøglematch fejler
straks i stedet for at vente på en password-prompt.
"""
from __future__ import annotations

import json
import subprocess
from typing import Any

NEXUS_HOST = "10.0.0.155"
NEXUS_USER = "bs"
REMOTE_WORKER = "/srv/nexus-inspect/worker/nexus_inspect_worker.py"
REMOTE_PYTHON = "/usr/bin/python3"
SSH_TIMEOUT_S = 30


class TransportError(RuntimeError):
    """SSH-kaldet eller workerens svar fejlede."""


def make_ssh_worker(
    *,
    host: str = NEXUS_HOST,
    user: str = NEXUS_USER,
    remote_script: str = REMOTE_WORKER,
    python: str = REMOTE_PYTHON,
    timeout_s: int = SSH_TIMEOUT_S,
):
    """Returnér en gateway-worker der kalder inspect-workeren på Nexus over SSH."""

    def worker(session: dict[str, Any], operation: str, params: dict[str, Any]) -> dict[str, Any]:
        payload = {
            "session": {
                "workspace_root": str(session.get("workspace_root") or ""),
                "principal": str(session.get("principal") or ""),
            },
            "params": dict(params or {}),
        }
        cmd = [
            "ssh", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=accept-new",
            "-o", f"ConnectTimeout={min(timeout_s, 10)}",
            f"{user}@{host}",
            python, remote_script, "--op", operation,
        ]
        try:
            proc = subprocess.run(
                cmd, input=json.dumps(payload), capture_output=True, text=True, timeout=timeout_s,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise TransportError(type(exc).__name__) from exc
        if proc.returncode != 0 and not proc.stdout.strip():
            raise TransportError((proc.stderr or "").strip()[:300] or f"ssh exit {proc.returncode}")
        lines = [line for line in proc.stdout.strip().splitlines() if line.strip()]
        try:
            data = json.loads(lines[-1]) if lines else {}
        except ValueError as exc:
            raise TransportError("workeren svarede ikke med JSON") from exc
        if not data.get("ok"):
            err = data.get("error") or {}
            raise TransportError(f"{err.get('code', 'WORKER_ERROR')}: {err.get('reason', '')}")
        return data.get("result")

    return worker
