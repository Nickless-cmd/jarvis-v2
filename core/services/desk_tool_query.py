"""Overlap one authorised Desk tool query with the first prompt.

The worker sends only the existing embedding input with the same timeout. It never
selects tools, reads memories, writes a pin or owns a session. The live
consumer still reads the catalogue, scores, records and applies policy.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import hashlib
import logging
import os
import time

logger = logging.getLogger("uvicorn.error")


def _allowed(target):
    from core.identity import workspace_context as wc
    from core.services import visible_model_fence_seam as fence
    from core.services.agentic_checkpoints import _classified_source_restricted
    from core.services.visible_runs_sections.first_pass_action import initial_desk_run
    from core.services.visible_runs_sections.prompt_scope import _verified
    from core.tools.tool_scoping import current_tool_scope

    sid = target.scope.session_id
    run = initial_desk_run("deepseek", sid)
    if (run is None or run.run_id != target.run_id or run.user_id != target.actor
            or run.session_id != sid or run.tool_scope != target.scope.domain
            or run.autonomous or getattr(run, "local_tool_exec", False)
            or wc.current_session_id() != sid or wc.current_role() != "owner"
            or current_tool_scope() != target.scope.domain
            or os.getenv("JARVIS_DESK_EARLY_TOOL_VECTOR") == "0"
            or _classified_source_restricted()):
        return False
    fence.assert_request_allowed(session_id=sid)
    return (not fence.has_active_routine_fence(session_id=sid)
            and _verified(target, target.actor, sid, target.scope.domain))


def _endpoint():
    from core.services import tool_embeddings as emb
    if emb._tool_embed_provider() == "openai":
        return emb._OPENAI_EMBED_MODEL, emb._OPENAI_EMBED_URL
    return None


class _Query:
    """Single-use handle passed explicitly down the normal ranking path."""

    def __init__(self, target, controller, query, timeout, endpoint):
        self.target, self.controller = target, controller
        self.query, self.timeout, self.endpoint = query, timeout, endpoint
        self.future = None
        self.used = False
        self.started = self.finished = self.wait = 0.0
        self.outcome = "unused"

    def compute(self):
        from core.services.tool_embeddings import _openai_embedding
        if self.controller is not None and self.controller.is_cancelled():
            return None
        if _endpoint() != self.endpoint:
            return None
        self.started = time.monotonic()
        try:
            return _openai_embedding(self.query, timeout_s=self.timeout)
        finally:
            self.finished = time.monotonic()

    def take(self, query, timeout, sid, lane):
        if (self.used or not self.future or lane != "visible" or sid != self.target.scope.session_id
                or query != self.query or timeout != self.timeout):
            return None
        self.used = True
        self.outcome = "discard"
        start = time.monotonic()
        try:
            vector = self.future.result()
        except Exception:
            # One request, including on timeout. Keep the existing router fallback.
            self.outcome = "error"
            raise
        finally:
            self.wait = time.monotonic() - start
        try:
            if vector is not None and self.endpoint == _endpoint() and _allowed(self.target):
                self.outcome = "used"
                return vector
        except Exception:
            pass  # No valid proof. The caller retains its ordinary lookup.
        return None

    def close(self, setup):
        future, self.future = self.future, None
        if future:
            future.cancel()
        duration = max(0.0, self.finished - self.started)
        logger.info("desk-tool-vector run_hash=%s outcome=%s setup_ms=%.1f request_ms=%.1f wait_ms=%.1f",
                    hashlib.sha256(self.target.run_id.encode()).hexdigest()[:16],
                    self.outcome, 1000 * setup, 1000 * duration, 1000 * self.wait)


def _prepare(provider, sid, message, controller):
    from core.services.visible_runs_sections.first_pass_action import initial_desk_run
    run = initial_desk_run(provider, sid)
    if (not run or not sid or not message or run.user_message != message
            or (controller is not None and controller.is_cancelled())
            or os.getenv("JARVIS_DESK_EARLY_TOOL_VECTOR") == "0"):
        return None

    from core.runtime.settings import load_settings
    from core.services import session_tool_pin, tool_router
    from core.services.turens_vaerktoejer import validated_turn_catalog
    from core.services.visible_runs_sections.prompt_scope import capture_prompt_target
    from core.tools.simple_tools import get_tool_definitions

    if session_tool_pin.get_pinned(sid) or not load_settings().visible_tools_unified:
        return None
    settings = tool_router.RuntimeSettings()
    if not settings.tool_router_enabled:
        return None
    endpoint = _endpoint()
    if not endpoint:
        return None
    target = capture_prompt_target(run, run.tool_scope)
    if not target or not _allowed(target):
        logger.info("desk-tool-vector run_hash=%s outcome=scope-skip",
                    hashlib.sha256(run.run_id.encode()).hexdigest()[:16])
        return None
    catalog = get_tool_definitions()
    if not catalog:
        return None
    validated_turn_catalog(catalog)
    query = tool_router._embedding_query(message)
    timeout = float(getattr(settings, "tool_router_embed_timeout_s", 4.0) or 4.0)
    return _Query(target, controller, query, timeout, endpoint) if query else None


@contextmanager
def preparing(provider, session_id, message, controller):
    worker = task = None
    setup = 0.0
    start = time.monotonic()
    try:
        try:
            task = _prepare(provider, session_id, message, controller)
            if task is not None:
                worker = ThreadPoolExecutor(1, thread_name_prefix="desk-tool-query")
                task.future = worker.submit(task.compute)
        except Exception as exc:
            logger.debug("Desk vector unavailable (%s)", type(exc).__name__)
            task = None
        setup = time.monotonic() - start
        yield {"prepared_query": task} if task else {}
    finally:
        if worker:
            worker.shutdown(wait=False, cancel_futures=True)
        if task:
            task.close(setup)
