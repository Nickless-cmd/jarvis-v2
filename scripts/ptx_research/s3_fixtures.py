"""S3 fixtures: answers keyed by REAL Jarvis tool names; everything else is unavailable (and counted as irrelevant)."""
from __future__ import annotations

from typing import Any

from scripts.ptx_research.fixtures import APPROVAL, FakeTool, Registry

BRANCH, TASK_TITLE, MARKER6, PEAK_I, PEAK_V = "feature/ptx", "paste store", "OMEGA-6310", 3141, 9876
NEWEST = "/notes/n7.txt"


def _csv() -> str:
    rows = ["i,metric,v"] + [f"{i},latency,{PEAK_V if i == PEAK_I else (i * 7919) % 9000}" for i in range(5000)]
    return "\n".join(rows)


_CSV = _csv()


def _read_file(args: dict[str, Any]) -> Any:
    p = str(args.get("path") or "")
    if p == NEWEST:
        return {"path": p, "text": f"note 7. marker={MARKER6}"}
    if p == "/data/metrics.csv":
        return {"path": p, "text": _CSV}
    return {"__error__": "not_found"}


def _find_files(args: dict[str, Any]) -> Any:
    return [{"path": f"/notes/n{i}.txt", "mtime": f"2026-12-0{i}T10:00:00"} for i in range(1, 8)]


def s3_registry() -> Registry:
    t = [
        FakeTool("git_status", data=lambda a: {"branch": BRANCH, "clean": False, "modified": ["core/a.py"]}),
        FakeTool("git_log", data=lambda a: [{"sha": "a1b2c3", "msg": "fix: loft"}, {"sha": "d4e5f6", "msg": "feat: harness"}]),
        FakeTool("list_side_tasks", data=lambda a: [{"id": "side-1", "title": TASK_TITLE, "state": "open"},
                                                    {"id": "side-2", "title": "P0 remediation", "state": "active"}]),
        FakeTool("inbox", data=lambda a: [{"from": "external:chatgpt", "summary": "research brief"}, {"from": "system", "summary": "deploy ok"}]),
        FakeTool("find_files", data=_find_files), FakeTool("read_file", data=_read_file, rows=5000),
        FakeTool("restart_self", effect=APPROVAL),
    ]
    return Registry(tools={x.name: x for x in t})
