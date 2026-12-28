"""Server-side binding mellem en Nexus-principal og et delegeret grant (fase 1).

Bindingen er den eneste kilde til hvilket grant en worker-principal må bruge.
Gatewayen slår den op server-side og accepterer aldrig et grant-id fra kaldet:
en principal uden binding afvises, og et grant-id i et kald er ikke en rettighed.

Bindingsfilen ligger i state-roden (0600, atomisk skrivning). Den oprettes og
tilbagekaldes af ejeren; en tilbagekaldt binding slettes ikke, så audit og
binding kan ses sammen bagefter.
"""
from __future__ import annotations

import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from core.services import nexus_worker_audit as audit

DEFAULT_SESSION_MAX_SECONDS = 1800
DEFAULT_IDLE_SECONDS = 600


class BindingError(Exception):
    """Fail-closed: bindingen kunne ikke oprettes eller læses."""


def _bindings_path() -> Path:
    return audit.state_dir() / "nexus-worker-bindings.json"


def _read_all() -> dict[str, Any]:
    path = _bindings_path()
    if not path.exists():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise BindingError(f"kunne ikke læse bindingerne: {exc}") from exc
    if not isinstance(raw, dict):
        raise BindingError("bindingsfilen skal indeholde et objekt")
    return raw


def _write_all(data: dict[str, Any]) -> None:
    path = _bindings_path()
    tmp = path.with_suffix(".json.tmp")
    payload = json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    except OSError as exc:
        raise BindingError(f"kunne ikke skrive bindingsfilen: {exc}") from exc
    try:
        os.write(fd, payload.encode("utf-8"))
        os.fsync(fd)
    except OSError as exc:
        raise BindingError(f"kunne ikke skrive bindingsfilen: {exc}") from exc
    finally:
        try:
            os.close(fd)
        except OSError:  # fd kan allerede være lukket; skrivningen er afgjort ovenfor
            pass
    try:
        os.replace(str(tmp), str(path))
    except OSError as exc:
        raise BindingError(f"kunne ikke afslutte bindingsskrivningen: {exc}") from exc


def bind_grant(
    *,
    principal: str,
    grant_id: str,
    host: str,
    workspace_root: str,
    allowed_operations: list[str] | tuple[str, ...],
    created_by: str,
    session_max_seconds: int = DEFAULT_SESSION_MAX_SECONDS,
    idle_seconds: int = DEFAULT_IDLE_SECONDS,
) -> dict[str, Any]:
    """Bind én principal til ét grant. Kun ejeren kalder denne."""
    subj = str(principal or "").strip()
    gid = str(grant_id or "").strip()
    hst = str(host or "").strip()
    root = str(workspace_root or "").strip()
    ops = [str(o).strip() for o in (allowed_operations or ()) if str(o).strip()]
    actor = str(created_by or "").strip()
    if not subj or not gid or not hst or not root or not ops or not actor:
        raise BindingError(
            "principal, grant_id, host, workspace_root, allowed_operations og created_by er obligatoriske"
        )
    if int(session_max_seconds) < 1 or int(idle_seconds) < 1:
        raise BindingError("session_max_seconds og idle_seconds skal være positive")
    record = {
        "principal": subj,
        "grant_id": gid,
        "host": hst,
        "workspace_root": root,
        "allowed_operations": ops,
        "session_max_seconds": int(session_max_seconds),
        "idle_seconds": int(idle_seconds),
        "created_by": actor,
        "created_at": datetime.now(UTC).isoformat(),
        "revoked_at": "",
        "revoke_reason": "",
    }
    data = _read_all()
    data[subj] = record
    _write_all(data)
    return record


def get_binding(principal: str) -> dict[str, Any] | None:
    """Slå principalens binding op — eller ``None``. Aldrig gættet fra et kald."""
    subj = str(principal or "").strip()
    if not subj:
        return None
    return _read_all().get(subj)


def list_bindings() -> list[dict[str, Any]]:
    return sorted(_read_all().values(), key=lambda r: str(r.get("principal", "")))


def revoke_binding(principal: str, *, reason: str = "") -> dict[str, Any]:
    """Tilbagekald bindingen. Den slettes ikke — tidspunktet og grunden gemmes."""
    subj = str(principal or "").strip()
    data = _read_all()
    record = data.get(subj)
    if record is None:
        raise BindingError(f"ingen binding for {subj!r}")
    record["revoked_at"] = datetime.now(UTC).isoformat()
    record["revoke_reason"] = str(reason or "").strip()[:200]
    data[subj] = record
    _write_all(data)
    return record
