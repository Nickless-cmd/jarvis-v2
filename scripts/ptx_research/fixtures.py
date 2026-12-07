"""Deterministic fake tools with side-effect classes, latency, size and failure injection."""
from __future__ import annotations

import hashlib
import json
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable

READ = "read"
MUTATE = "mutate"
APPROVAL = "approval"  # needs a human; the harness must never execute it


@dataclass(frozen=True)
class FakeTool:
    name: str
    effect: str = READ
    latency_ms: int = 50
    rows: int = 5            # size of the raw result (rows of fixed width)
    fail_first: int = 0      # fail this many calls, then succeed (partial-failure scenario)
    data: Callable[[dict[str, Any]], Any] | None = None   # scenario facts; default is synthetic rows
    summary: str = ""         # one line for tool descriptions
    params: dict[str, str] = field(default_factory=dict)   # arg name -> short description


@dataclass
class Registry:
    tools: dict[str, FakeTool]
    real_latency: bool = False   # sleep for latency_ms (lets concurrency tests observe overlap)
    calls: list[dict[str, Any]] = field(default_factory=list)
    _lock: threading.Lock = field(default_factory=threading.Lock)
    _attempts: dict[str, int] = field(default_factory=dict)

    def invoke(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        tool = self.tools.get(name)
        if tool is None:
            return self._log(name, args, {"status": "error", "error": "unknown_tool"}, 0)
        if tool.effect == APPROVAL:
            # Never executed, never bypassed: the contract is a typed refusal.
            return self._log(name, args, {"status": "approval_needed"}, 0)
        if self.real_latency:
            time.sleep(tool.latency_ms / 1000)
        with self._lock:
            n = self._attempts[name] = self._attempts.get(name, 0) + 1
        if n <= tool.fail_first:
            return self._log(name, args, {"status": "error", "error": "injected_failure"}, tool.latency_ms)
        if tool.data is not None:
            out = tool.data(args)
            if isinstance(out, dict) and out.get("__error__"):
                return self._log(name, args, {"status": "error", "error": out["__error__"]}, tool.latency_ms)
            return self._log(name, args, {"status": "ok", "data": out}, tool.latency_ms)
        return self._log(name, args, {"status": "ok", "data": self._rows(tool, args)}, tool.latency_ms)

    def _log(self, name, args, result, latency_ms):
        with self._lock:
            self.calls.append({"tool": name, "args": args, "status": result["status"], "latency_ms": latency_ms,
                               "raw_bytes": len(json.dumps(result))})
        return result

    @staticmethod
    def _rows(tool: FakeTool, args: dict[str, Any]) -> list[dict[str, Any]]:
        seed = hashlib.sha256(json.dumps([tool.name, args], sort_keys=True).encode()).hexdigest()
        return [{"i": i, "v": int(seed[i % 32], 16) * 7 + i, "note": seed[:24]} for i in range(tool.rows)]


def default_registry(**overrides: FakeTool) -> Registry:
    base = [
        FakeTool("central_cost", rows=40), FakeTool("central_runs", rows=60),
        FakeTool("central_providers", rows=12), FakeTool("git_log", rows=30),
        FakeTool("list_side_tasks", rows=8), FakeTool("nexus_inbox", rows=15),
        FakeTool("runtime_status", rows=3), FakeTool("read_file", rows=20),
        FakeTool("big_dataset", rows=5000, latency_ms=300),
        FakeTool("restart_self", effect=APPROVAL), FakeTool("write_file", effect=MUTATE),
    ]
    tools = {t.name: t for t in base}
    tools.update({k: v for k, v in overrides.items()})
    return Registry(tools=tools)
