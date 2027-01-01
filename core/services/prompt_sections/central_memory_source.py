"""Prepare MEMORY.md line counts and owner file masking ranges on the API worker.

Only numeric metadata lives between turns. Each consumer still reads its source
through workspace_crypto. Reconstructing the masked text requires the exact input
and the exact output of the full redactor, otherwise the ordinary path runs.
"""
from __future__ import annotations

import hashlib
import logging
import os
import stat
from dataclasses import dataclass
from pathlib import Path

_log = logging.getLogger(__name__)


@dataclass(frozen=True)
class _Index:
    binding: bytes
    version: tuple[int, ...]
    rules: bytes
    source: bytes
    masked: bytes
    count: int
    spans: tuple[tuple[int, int], ...]


_ready: _Index | None = None
_profile_ready: _Index | None = None


def _digest(text: str) -> bytes:
    return hashlib.sha256(text.encode("utf-8")).digest()


def _rules() -> bytes:
    from core.services import secret_redaction as policy

    patterns = [(rule.pattern, rule.flags) for rule in policy._MOENSTRE]
    return _digest(repr((patterns, policy._MASKE)))


def _binding(path, uid, workspace):
    return _digest(repr((str(path), uid, workspace)))


def _version(path: Path):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= 16 * 1024 * 1024:
        raise ValueError("not a bounded regular source")
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def _enabled():
    from core.services import assembly_prewarm, central_xproc
    return (os.getenv("JARVIS_CENTRAL_MEMORY_INDEX", "1") != "0"
            and central_xproc.process_role() == "api"
            and assembly_prewarm.assembly_prewarm_enabled())


def _ranges(raw: str, masked: str):
    """Include adjacent lines for labels and values separated by a newline."""
    if raw == masked:
        return ()
    lines = raw.splitlines(keepends=True)
    offsets = [0]
    for line in lines:
        offsets.append(offsets[-1] + len(line))
    spans = []
    for i, (before, after) in enumerate(zip(lines, masked.splitlines(keepends=True), strict=True)):
        if before == after:
            continue
        start, end = offsets[max(i - 1, 0)], offsets[min(i + 2, len(lines))]
        if spans and start <= spans[-1][1]:
            start = spans.pop()[0]
        spans.append((start, end))
    return tuple(spans)


_BUSY = object()


def prepare() -> bool:
    """Stage MEMORY.md without invalidating the profile during a busy turn."""
    global _ready
    candidate = _prepare("MEMORY.md", _ready)
    if candidate is _BUSY:
        return False
    _ready = candidate
    return candidate is not None


def prepare_profile() -> bool:
    """Stage masking ranges only. Every consumer still opens USER.md on its own."""
    global _profile_ready
    candidate = _prepare("USER.md", _profile_ready)
    if candidate is _BUSY:
        return False
    _profile_ready = candidate
    return candidate is not None


def _prepare(filename, ready):
    from core.services.visible_stream_gate import visible_streaming

    try:
        if not _enabled():
            return None
        if visible_streaming():
            return _BUSY
        from core.identity import users, workspace_bootstrap
        from core.services import secret_redaction, workspace_crypto
        from core.services.prompt_sections.memory_selection import _count_lines

        owner = users.get_owner()
        if not owner or not owner.discord_id or not owner.workspace:
            return None
        name = owner.workspace
        if name in (".", "..") or Path(name).name != name:
            return None
        path = Path(workspace_bootstrap.WORKSPACES_DIR) / name / filename
        if path.parent.is_symlink() or workspace_crypto.member_user_id_for_path(path):
            return None
        version = _version(path)
        key = _binding(path, owner.discord_id, name)
        rules = _rules()
        if ready and ready.version == version and ready.binding == key and ready.rules == rules:
            return ready
        raw = workspace_crypto.read_text_for_path(path)
        if not raw or _version(path) != version:
            return None
        if visible_streaming():
            return _BUSY
        masked = secret_redaction.redact(raw)
        if visible_streaming():
            return _BUSY
        prepared = _Index(key, version, rules, _digest(raw), _digest(masked),
                          _count_lines(raw) if filename == "MEMORY.md" else 0,
                          _ranges(raw, masked))
        if _version(path) != version or _rules() != rules:
            return None
        _log.info("central-memory-index ready file=%s", filename)
        return prepared
    except Exception as exc:  # no background failure may change prompt delivery
        _log.debug("central-memory-index skipped (%s)", type(exc).__name__)
        return None


def _match(path, raw):
    profile = getattr(path, "name", "") == "USER.md"
    ready = _profile_ready if profile else _ready
    if ready is None:
        return None
    from core.identity import workspace_context as wc
    from core.services.prompt_assembly_runtime import visible_prompt_assembly_active

    if not visible_prompt_assembly_active() or wc.current_role() != "owner":
        return None
    if ready.binding != _binding(path, wc.current_user_id(), wc.current_workspace_name()):
        return None
    if profile:
        from core.services.workspace_crypto import member_user_id_for_path
        if path.parent.is_symlink() or member_user_id_for_path(path):
            return None
    if not _enabled() or ready.rules != _rules():
        return None
    if _version(Path(path)) != ready.version or _digest(raw) != ready.source:
        return None
    return ready


def line_count(path: Path, raw: str) -> int | None:
    """Use only the count for the current authorized source, including zero."""
    try:
        ready = _match(path, raw)
        return ready.count if ready and getattr(path, "name", "") == "MEMORY.md" else None
    except Exception:  # A missing or changing source requires normal counting.
        return None


def masked_text(path: Path, raw: str) -> str | None:
    """Reapply masking to live ranges and require full-output equivalence."""
    try:
        ready = _match(path, raw)
        if ready is None:
            return None
        from core.services.secret_redaction import redact

        pieces = []
        last = 0
        for start, end in ready.spans:
            pieces.extend((raw[last:start], redact(raw[start:end])))
            last = end
        pieces.append(raw[last:])
        result = "".join(pieces)
        if _digest(result) != ready.masked:
            return None
        if getattr(path, "name", "") == "USER.md" and _match(path, raw) is not ready:
            return None
        return result
    except Exception:  # A miss always takes the ordinary full redaction path.
        return None
