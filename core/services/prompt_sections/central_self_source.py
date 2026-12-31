"""Prepare counts and decay scores at idle, never the material they describe.

The same current state file is read in the visible worker. Only the JSON decode
and arithmetic can be skipped, and only for byte-identical verified input.
"""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
import hashlib
import json
import logging
import os

from core.services.prompt_sections.central_memory_source import _binding, _version

_log = logging.getLogger("uvicorn.error")
_active = ContextVar("visible_self_awareness", default=False)


@dataclass(frozen=True, slots=True)
class _Input:
    binding: bytes
    version: tuple[int, ...]
    digest: bytes
    values: tuple[tuple[str, object], ...]


_ready: _Input | None = None


@contextmanager
def visible():
    """Limit eligibility to the current live model in its existing worker context."""
    token = _active.set(True)
    try:
        yield
    finally:
        _active.reset(token)


def _enabled():
    from core.services import assembly_prewarm, central_xproc
    from core.services.prompt_sections import central_self_report
    return (central_self_report.enabled() and central_xproc.process_role() == "api"
            and assembly_prewarm.assembly_prewarm_enabled())


def _read(path, version):
    if _version(path) != version:
        return None
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as src:
        info = os.fstat(src.fileno())
        if (info.st_dev, info.st_ino, info.st_size) != version[:3]:
            return None
        raw = src.read(info.st_size + 1)
    if len(raw) == info.st_size and _version(path) == version:
        return raw
    return None


def prepare() -> bool:
    """Refresh only on a new stable generation and outside visible streaming."""
    global _ready
    try:
        from core.services.visible_stream_gate import visible_streaming
        if not _enabled():
            _ready = None
            return False
        if visible_streaming():
            return False
        from core.identity import users
        from core.runtime import state_store
        from core.services import forgetting_curve as curve
        # Resolve the shared producers once at idle. No model or guard is run.
        from core.services import runtime_self_model, runtime_self_model_builder, self_deception_guard  # noqa: F401

        owner = users.get_owner()
        if not owner or not owner.discord_id or not owner.workspace:
            _ready = None
            return False
        path = state_store._path(curve._FIL)
        binding = _binding(path, owner.discord_id, owner.workspace)
        version = _version(path)
        if _ready and (_ready.binding, _ready.version) == (binding, version):
            return True
        raw = _read(path, version)
        if raw is None or visible_streaming():
            return False
        reg = json.loads(raw.decode("utf-8"))
        if not isinstance(reg, dict):
            return False
        values = curve._integrity_from_registry(reg)
        prepared = _Input(binding, version, hashlib.sha256(raw).digest(), tuple(values.items()))
        if visible_streaming() or _version(path) != version:
            return False
        if _ready is None:
            _log.info("central-self-source ready")
        _ready = prepared
        return True
    except Exception as exc:
        _ready = None
        _log.debug("central-self-source unavailable (%s)", type(exc).__name__)
        return False


def current() -> dict | None:
    """Revalidate the live owner's input. A miss always uses the ordinary reader."""
    ready = _ready
    if ready is None or not _active.get():
        return None
    try:
        from core.identity import workspace_context as wc
        from core.runtime import state_store
        from core.services import forgetting_curve as curve
        from core.services.prompt_assembly_runtime import visible_prompt_assembly_active
        if not visible_prompt_assembly_active() or wc.current_role() != "owner" or not _enabled():
            return None
        path = state_store._path(curve._FIL)
        if ready.binding != _binding(path, wc.current_user_id(), wc.current_workspace_name()):
            return None
        raw = _read(path, ready.version)
        if raw is None or ready.digest != hashlib.sha256(raw).digest():
            return None
        return dict(ready.values)
    except Exception:  # Source changes or missing context must use the ordinary live reader.
        return None
