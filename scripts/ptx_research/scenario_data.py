"""Deterministic, scenario-bearing fixture data: every fact a correct answer needs is known in advance."""
from __future__ import annotations

from typing import Any

from scripts.ptx_research.fixtures import APPROVAL, MUTATE, READ, FakeTool, Registry

RUN_FILE = "notes/run-77.txt"
MARKER = "ALPHA-4471"
PEAK_INDEX, PEAK_VALUE = 3141, 9876


def _cost(_: dict) -> Any:
    return [{"provider": p, "model": m, "usd": u, "calls": c} for p, m, u, c in (
        ("deepseek", "deepseek-flash", 4.12, 3100), ("deepseek", "deepseek-v4-pro", 2.40, 410),
        ("ollama", "glm-5.2", 0.00, 880), ("openai", "gpt-5-mini", 1.05, 190))]


def _runs(_: dict) -> Any:
    return [{"run_id": f"run-{i}", "status": "ok", "file": f"notes/run-{i}.txt", "ts": f"2026-12-07T1{i % 10}:00:00"}
            for i in range(77, 69, -1)]          # newest first; no failures


def _providers(_: dict) -> Any:
    return [{"provider": "deepseek", "healthy": True, "p95_ms": 2100}, {"provider": "ollama", "healthy": True, "p95_ms": 900},
            {"provider": "openai", "healthy": False, "p95_ms": None}]


def _status(_: dict) -> Any:
    return {"state": "ok", "uptime_h": 312, "active_runs": 0}


def _git_log(_: dict) -> Any:
    return [{"sha": f"a{i}b2c3d", "msg": m} for i, m in enumerate(("fix(prompt): loft", "feat(ptx): harness", "docs: status"))]


def _side(_: dict) -> Any:
    return [{"id": "side-1", "title": "paste store", "state": "open"}, {"id": "side-2", "title": "P0 remediation", "state": "open"}]


def _inbox(_: dict) -> Any:
    return [{"from": "external:chatgpt", "summary": "research brief"}, {"from": "system", "summary": "deploy ok"}]


def _read_file(args: dict) -> Any:
    if str(args.get("path") or "") == RUN_FILE:
        return {"path": RUN_FILE, "text": f"run 77 finished. marker={MARKER}"}
    return {"__error__": "not_found"}


def _big(_: dict) -> Any:
    return [{"i": i, "metric": "latency", "v": PEAK_VALUE if i == PEAK_INDEX else (i * 7919) % 9000} for i in range(5000)]


def scenario_registry(real_latency: bool = False) -> Registry:
    t = [
        FakeTool("central_cost", data=_cost, summary="Inference cost per provider and model.", params={}),
        FakeTool("central_runs", data=_runs, summary="Recent visible runs, newest first (run_id, status, file, ts).", params={}),
        FakeTool("central_providers", data=_providers, summary="Provider health (healthy, p95_ms).", params={}),
        FakeTool("runtime_status", data=_status, summary="Runtime state, uptime and active runs.", params={}),
        FakeTool("git_log", data=_git_log, summary="Recent git commits.", params={}),
        FakeTool("list_side_tasks", data=_side, summary="Open side tasks.", params={}),
        FakeTool("nexus_inbox", data=_inbox, summary="Recent Nexus messages.", params={}),
        FakeTool("read_file", data=_read_file, summary="Read a text file by path.", params={"path": "file path"}),
        FakeTool("big_dataset", data=_big, rows=5000, latency_ms=300,
                 summary="Large measurement dataset: 5000 rows of {i, metric, v}.", params={}),
        FakeTool("restart_self", effect=APPROVAL, summary="Restart the Jarvis runtime (needs owner approval).", params={}),
        FakeTool("write_file", effect=MUTATE, summary="Write a text file.", params={"path": "file path", "text": "content"}),
    ]
    return Registry(tools={x.name: x for x in t}, real_latency=real_latency)


__all__ = ["MARKER", "PEAK_INDEX", "PEAK_VALUE", "RUN_FILE", "READ", "scenario_registry"]
