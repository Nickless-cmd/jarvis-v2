"""Wave-local observations of PTC handlers. Only display-safe previews cross this boundary."""
from __future__ import annotations

import logging
import re
import time
from contextvars import Context, ContextVar
from queue import Empty, SimpleQueue
from typing import Iterator

logger = logging.getLogger(__name__)


class ObservedResults(list):
    """Runtime-only sidecar. JSON, tool payloads and list(results) in the model path never carry it."""

    def __init__(self, values, run: str, session: str, round_key: str, children: dict[str, list[dict]]):
        super().__init__(values)
        self.run = run
        self.session = session
        self.round_key = round_key
        self.children = children

    def for_followup(self, results: list, run: str, session: str) -> list:
        if not run or not session or (run, session) != (self.run, self.session):
            return results
        return ObservedResults(results, run, session, self.round_key, self.children)

    def for_history(self, round_key: str, parent: str) -> list[dict]:
        if not round_key or round_key != self.round_key or parent not in self.children:
            return []
        from core.services.agentic_checkpoints import _unclassified_checkpoint_restricted

        if _unclassified_checkpoint_restricted():
            return []
        return sorted(self.children[parent], key=lambda row: row["seq"])


class PtcWave:
    """Bound to the copied worker context only. Late events die with their wave."""

    def __init__(self, worker: Context, run: str, session: str, round_key: str, parents: set[str], *, native_run=None):
        self.run = run
        self.session = session
        self.round_key = round_key
        self.parents = parents
        self.native_run = native_run
        self.approvals: SimpleQueue[str] = SimpleQueue()
        self.completed: dict[str, list[dict]] = {}
        self.events: SimpleQueue[dict] = SimpleQueue()
        worker.run(_wave.set, self)

    def frames(self, sse) -> Iterator[str]:
        for event in self.drain():
            yield sse("ptc_subcall", event)
        while True:
            try:
                yield self.approvals.get_nowait()
            except Empty:  # No pending UI frames on this iteration.
                return

    def drain(self) -> Iterator[dict]:
        while True:
            try:
                event = self.events.get_nowait()
            except Empty:  # Normal end of a non-blocking drain between tool events.
                return
            if event["status"] in ("done", "error", "unknown") and 1 <= event["seq"] <= 64:
                rows = self.completed.setdefault(event["parent_tool_use_id"], [])
                if not any(r["seq"] == event["seq"] or r["tool_use_id"] == event["tool_use_id"] for r in rows):
                    rows.append({k: event[k] for k in (
                        "tool_use_id", "seq", "tool", "detail", "status", "duration_ms", "failure_reason",
                        "command_preview", "output_preview", "exit_code", "preview_truncated",
                    ) if k in event})
            yield event


class _Child:
    def __init__(self, wave: PtcWave, parent: str, child: str, seq: int, tool: str):
        from core.services.visible_tool_labels import _tool_label

        self.wave = wave
        self.events = wave.events
        self.closed = False
        self.started: float | None = None
        self.identity = {
            "run_id": wave.run, "round_key": wave.round_key, "parent_tool_use_id": parent,
            "tool_use_id": child, "seq": seq, "tool": tool, "detail": _tool_label(tool, {}),
        }

    def finish(self, outcome: str, *, failure_reason: str | None = None, result=None) -> None:
        if self.closed:
            return
        self.closed = True
        if self.started is None:
            return
        try:
            status = {"ok": "done", "unknown_outcome": "unknown"}.get(outcome, "error")
            elapsed = int((time.monotonic() - self.started) * 1000)
            event = {**self.identity, "status": status, "duration_ms": elapsed}
            if (self.identity["tool"] == "bash" and outcome == "error"
                    and failure_reason in ("denied", "cancelled")):
                event["failure_reason"] = failure_reason
            if "command_preview" in event and status != "unknown" and not failure_reason:
                try:
                    from core.services.ptc_display import result_preview
                    event.update(result_preview(event["tool"], result))
                    if event.get("exit_code", 0) != 0:
                        event["status"] = "error"
                except Exception:
                    logger.warning("Skipped PTC result preview")
            self.events.put(event)
        except Exception:
            logger.warning("Skipped PTC completion observation")


_wave: ContextVar[PtcWave | None] = ContextVar("visible_ptc_wave", default=None)
_child: ContextVar[_Child | None] = ContextVar("visible_ptc_child", default=None)


def bind_child(worker: Context, ctx, child: str, seq: int, name: str, args=None) -> _Child | None:
    """Require the actual enclosing executor binding, independently of dispatch arguments."""
    wave = worker.get(_wave)
    if wave is None:
        return None
    try:
        from core.services.tool_execution_trace import current_execution_scope

        parent = ctx.parent_call_id
        # The dedicated PTC accounting round may differ from the visible
        # wrapper round. Only the wave owns the latter.
        if (not wave.run or not wave.session or not wave.round_key
                or ctx.round_key not in (wave.round_key, f"{wave.run}:round:ptc")
                or parent not in wave.parents or ctx.run_id != wave.run or ctx.session_id != wave.session
                or worker.run(current_execution_scope) != (wave.run, wave.session, parent, "run_code")
                or not re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_]{0,95}", name)):
            return None
        observation = _Child(wave, parent, child, seq, name)
        try:
            from core.services.ptc_display import start_preview
            observation.identity.update(worker.run(start_preview, ctx, wave.native_run, name, args))
        except Exception:
            logger.warning("Skipped PTC command preview")
        worker.run(_child.set, observation)
        return observation
    except Exception:
        logger.warning("Skipped invalid PTC observation")
        return None


def is_native_child(call_id: str) -> bool:
    child = _child.get()
    return bool(child and not child.closed and child.identity["tool"] == "bash"
                and child.identity["tool_use_id"] == call_id and child.wave.native_run)


def handler_started(name: str) -> None:
    """Only mark_dispatched reaches this point, after the last gateway check."""
    child = _child.get()
    if child is None or child.closed or child.started is not None or child.identity["tool"] != name:
        return
    try:
        child.started = time.monotonic()
        child.events.put({**child.identity, "status": "running"})
    except Exception:
        child.closed = True
        logger.warning("Skipped PTC start observation")
