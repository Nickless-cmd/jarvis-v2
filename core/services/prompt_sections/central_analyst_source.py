"""Prepare only the numeric inputs of Matrix's observer-effect calculation.

Re-read both complete, authorized windows at use. No conversation text,
signature phrases, verdict, or voice survives preparation.
"""
from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass

from core.identity import workspace_context as wc
from core.identity.samtale_scope import aktuel_samtale_workspace

_log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class _Sample:
    digest: bytes
    mean: float
    deviation: float
    question: float
    ellipsis: float

    def metrics(self):
        return {"avg_sentence_len_exact": self.mean, "sentence_len_std_exact": self.deviation,
                "markers_per_1k": {"question": self.question, "ellipsis": self.ellipsis}}


@dataclass(frozen=True, slots=True)
class _Index:
    binding: bytes
    visible: _Sample
    autonomous: _Sample


_ready: _Index | None = None


def _binding(*, background=False):
    from core.identity import users
    from core.services import assembly_prewarm

    if not assembly_prewarm.brain_index_prewarm_enabled():
        return None
    owner = users.get_owner()
    workspace = aktuel_samtale_workspace()
    if not owner or not owner.discord_id or not workspace or workspace != owner.workspace:
        return None
    # The idle worker normally has an implicit owner workspace, without a
    # session. Never elevate or switch a bound request to read another source.
    if not (background and not wc.current_user_id() and not wc.current_role()
            and not wc.current_session_id()):
        if wc.current_user_id() != owner.discord_id or wc.current_role() != "owner":
            return None
    return hashlib.sha256(repr((workspace, owner.discord_id)).encode()).digest()


def _digest(rows):
    h = hashlib.sha256()
    for row in rows:
        raw = row.encode("utf-8")
        h.update(len(raw).to_bytes(8, "big"))
        h.update(raw)
    return h.digest()


def _sample(rows, previous):
    from core.services.central_ghost import analyze

    digest = _digest(rows)
    if previous and previous.digest == digest:
        return previous
    profile = analyze(rows)
    if not profile:
        return None
    markers = profile["markers_per_1k"]
    return _Sample(digest, profile["avg_sentence_len_exact"], profile["sentence_len_std_exact"],
                   markers["question"], markers["ellipsis"])


def prepare() -> bool:
    """Called at idle. Neither measure_observer_effect nor its side effects run here."""
    global _ready
    try:
        from core.services.central_analyst import _texts
        from core.services.visible_stream_gate import visible_streaming

        if visible_streaming():
            return False
        binding = _binding(background=True)
        if not binding:
            _ready = None
            return False
        old = _ready
        if old is not None and old.binding != binding:
            old = None
        visible = _sample(_texts(autonomous=False), old.visible if old else None)
        if not visible or visible_streaming():
            return False
        autonomous = _sample(_texts(autonomous=True), old.autonomous if old else None)
        if not autonomous or visible_streaming() or binding != _binding(background=True):
            return False
        if not old or old.visible is not visible or old.autonomous is not autonomous:
            _ready = _Index(binding, visible, autonomous)
            _log.info("central-analyst numeric inputs ready")
        return True
    except Exception as exc:
        _ready = None
        _log.debug("central-analyst skipped (%s)", type(exc).__name__)
        return False


def verified(visible, autonomous):
    """Reuse a pair only after both live text windows match in full and in order."""
    ready = _ready
    if not ready or not visible or not autonomous:
        return None
    try:
        from core.services.prompt_assembly_runtime import visible_prompt_assembly_active
        if (visible_prompt_assembly_active() and _binding() == ready.binding
                and _digest(visible) == ready.visible.digest
                and _digest(autonomous) == ready.autonomous.digest
                and _ready is ready):
            _log.info("central-analyst numeric inputs verified")
            return ready.visible.metrics(), ready.autonomous.metrics()
    except Exception as exc:
        _log.debug("central-analyst full analysis (%s)", type(exc).__name__)
    return None
