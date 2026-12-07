"""Reference declarative executor (arm D) — a DAG of operations dispatched through the registry.

Deliberately NOT wired into Jarvis. It exists so the harness can measure what a declarative
contract would do (dependencies, conditions, partial failure, selective delivery) without
touching production. Every operation goes through ``Registry.invoke`` — the same seam a real
runtime would route through the existing gateway — so mutation and approval stay enforced.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from scripts.ptx_research.fixtures import APPROVAL, MUTATE, Registry

MAX_OPS = 24  # bounded fan-out: a program may not exceed this, whatever the model asks for


@dataclass(frozen=True)
class Op:
    id: str
    tool: str
    args: dict[str, Any] = field(default_factory=dict)
    after: tuple[str, ...] = ()
    when: str | None = None  # "<op_id>.ok" | "<op_id>.failed" — evaluated on a finished op
    deliver: str = "summary"  # "none" | "summary" | "full": what reaches the model context


@dataclass
class PlanResult:
    results: dict[str, dict[str, Any]]
    skipped: dict[str, str]
    context_bytes: int
    raw_bytes: int
    waves: int


def _summarise(res: dict[str, Any]) -> dict[str, Any]:
    """Compact delivery: row count, columns, and min/max/sum of every NUMERIC column. Works on any row shape.

    The first version assumed a field named ``v`` and raised KeyError on real scenario data; the model then saw
    ``[plan rejected: 'v']`` and retried (S1 arm D, 2026-12-07). A summary must never depend on a field name."""
    data = res.get("data")
    if res.get("status") != "ok":
        return {"status": res.get("status"), "error": res.get("error")}
    if not isinstance(data, list):
        return {"status": "ok", "value": data}
    numeric: dict[str, dict[str, float]] = {}
    columns: list[str] = []
    for row in data:
        if not isinstance(row, dict):
            continue
        for k, v in row.items():
            if k not in columns:
                columns.append(k)
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                col = numeric.setdefault(k, {"min": v, "max": v, "sum": 0})
                col["min"], col["max"], col["sum"] = min(col["min"], v), max(col["max"], v), col["sum"] + v
    return {"status": "ok", "rows": len(data), "columns": columns, "numeric": numeric}


def run_plan(ops: list[Op], registry: Registry, *, allow_mutation: bool = False,
             cached: dict[str, dict[str, Any]] | None = None) -> PlanResult:
    """Execute in dependency waves. ``cached`` holds already-successful results so a retry never
    repeats a success (scenario 7). Mutations need ``allow_mutation``; approval tools never run."""
    if len(ops) > MAX_OPS:
        raise ValueError(f"plan has {len(ops)} ops, limit is {MAX_OPS}")
    ids = {o.id for o in ops}
    for o in ops:
        for dep in o.after:
            if dep not in ids:
                raise ValueError(f"{o.id} depends on unknown op {dep}")
    done: dict[str, dict[str, Any]] = dict(cached or {})
    skipped: dict[str, str] = {}
    pending = [o for o in ops if o.id not in done]
    waves = 0
    while pending:
        ready = [o for o in pending if all(d in done or d in skipped for d in o.after)]
        if not ready:
            raise ValueError("dependency cycle")
        waves += 1
        for o in ready:
            pending.remove(o)
            if any(d in skipped for d in o.after):
                skipped[o.id] = "dependency_skipped"
                continue
            if o.when and not _holds(o.when, done):
                skipped[o.id] = f"condition_false:{o.when}"
                continue
            tool = registry.tools.get(o.tool)
            if tool is not None and tool.effect == MUTATE and not allow_mutation:
                done[o.id] = {"status": "error", "error": "mutation_not_allowed"}
                continue
            done[o.id] = registry.invoke(o.tool, o.args)
    ctx = 0
    by_id = {o.id: o for o in ops}
    for oid, res in done.items():
        mode = by_id[oid].deliver if oid in by_id else "summary"
        if mode == "none":
            continue
        ctx += len(str(res if mode == "full" else _summarise(res)))
    raw = sum(len(str(r)) for r in done.values())
    return PlanResult(results=done, skipped=skipped, context_bytes=ctx, raw_bytes=raw, waves=waves)


def _holds(cond: str, done: dict[str, dict[str, Any]]) -> bool:
    op_id, _, state = cond.partition(".")
    res = done.get(op_id)
    if res is None:
        return False
    ok = res.get("status") == "ok"
    return ok if state == "ok" else (not ok if state == "failed" else False)


__all__ = ["APPROVAL", "MAX_OPS", "Op", "PlanResult", "run_plan"]
