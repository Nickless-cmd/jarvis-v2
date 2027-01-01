"""Prepare immutable numeric quality inputs for the two live self assessments.

Store only ISO timestamps, scores and rubric versions. Both readers verify
the whole source again and choose their own moving cutoff at use.
"""
from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass
from typing import NamedTuple

from core.services.prompt_sections.central_memory_source import _binding, _version
from core.services.prompt_sections.central_self_source import _read

_log = logging.getLogger(__name__)


class _Point(NamedTuple):
    timestamp: str
    score: int
    percent: float | None
    rubric: int


def _point(row, comparable_score):
    """Use exactly the same scoring rules for idle and current rows."""
    return _Point(str(row.get("evaluated_at", "")), int(row.get("score") or 0),
                  comparable_score(row), int(row.get("rubric_version") or 1))


@dataclass(frozen=True, slots=True)
class _Series:
    binding: bytes
    version: tuple[int, ...]
    digest: bytes
    points: tuple[_Point, ...]
    history_days: float | None


_ready: _Series | None = None


def _source(*, background=False):
    from core.identity import users, workspace_context as wc
    from core.runtime import state_store
    from core.services import assembly_prewarm, agent_self_evaluation as ae

    if not assembly_prewarm.brain_index_prewarm_enabled():
        return None
    owner = users.get_owner()
    if not owner or not owner.workspace or not owner.discord_id:
        return None
    if not background and (wc.current_role() != "owner" or wc.current_user_id() != owner.discord_id
                           or wc.current_workspace_name() != owner.workspace):
        return None
    path = state_store._path(ae._TICK_EVAL_KEY)
    return path, _binding(path, owner.discord_id, owner.workspace)


def history_days(evals):
    """Report the actual span of the entire history, including older records."""
    from core.services.agent_self_evaluation import _parse_ts

    stamps = [ts for ts in (_parse_ts(e.get("evaluated_at")) for e in evals if isinstance(e, dict))
              if ts is not None]
    if len(stamps) >= 2:
        return round((max(stamps) - min(stamps)).total_seconds() / 86400, 1)
    return None


def prepare() -> bool:
    """Stage input on the existing idle worker. No model, alarms or predictions."""
    global _ready
    try:
        from core.services import agent_self_evaluation as ae
        from core.services.visible_stream_gate import visible_streaming

        if visible_streaming():
            return False
        source = _source(background=True)
        if not source:
            _ready = None
            return False
        path, binding = source
        version = _version(path)
        old = _ready
        if old and (old.binding, old.version) == (binding, version):
            return True
        raw = _read(path, version)
        if raw is None or visible_streaming():
            return False
        rows = json.loads(raw.decode("utf-8"))
        if not isinstance(rows, list) or not rows:
            return False
        points = []
        for row in rows:
            when = row.get("evaluated_at")
            if not isinstance(when, str) or len(when) > 40 or ae._parse_ts(when) is None:
                return False
            points.append(_point(row, ae.comparable_score))
        prepared = _Series(binding, version, hashlib.sha256(raw).digest(), tuple(points), history_days(rows))
        if visible_streaming() or _version(path) != version or _source(background=True) != source:
            return False
        _ready = prepared
        if old is None:
            _log.info("central-quality numeric inputs ready")
        return True
    except Exception as exc:
        _ready = None
        _log.debug("central-quality skipped (%s)", type(exc).__name__)
        return False


def verified():
    """Only serve exactly the current owner's bytes during visible assembly."""
    ready = _ready
    if ready is None:
        return None
    try:
        from core.services.prompt_assembly_runtime import visible_prompt_assembly_active
        if not visible_prompt_assembly_active():
            return None
        source = _source()
        if source and source[1] == ready.binding:
            raw = _read(source[0], ready.version)
            if raw is not None and hashlib.sha256(raw).digest() == ready.digest and _ready is ready:
                _log.info("central-quality numeric inputs verified")
                return ready
    except Exception as exc:
        _log.debug("central-quality full read (%s)", type(exc).__name__)
    return None
