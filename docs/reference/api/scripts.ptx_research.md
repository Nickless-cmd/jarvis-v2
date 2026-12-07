# `scripts.ptx_research` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `scripts/ptx_research/__init__.py`
_Research harness: natural programmatic tool execution (phase 1, no paid model calls)._

_(no top-level classes or functions)_

## `scripts/ptx_research/baseline.py`
_Arm A baseline from the production event bus: what the model does today, and what the runtime does with it._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `rounds_by_run` | `(db, days)` | — | [src](../../../scripts/ptx_research/baseline.py#L26) |
| function | `summarise` | `(runs)` | — | [src](../../../scripts/ptx_research/baseline.py#L57) |
| function | `main` | `()` | — | [src](../../../scripts/ptx_research/baseline.py#L81) |

## `scripts/ptx_research/design.py`
_Experiment design: arms A-E, prompt levels P0-P3, the twelve scenarios, and the metric record._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `Scenario` | `` | — | [src](../../../scripts/ptx_research/design.py#L25) |
| class | `RunRecord` | `` | — | [src](../../../scripts/ptx_research/design.py#L65) |
| method | `RunRecord.completeness` | `(self, sc)` | — | [src](../../../scripts/ptx_research/design.py#L84) |
| method | `RunRecord.row` | `(self)` | — | [src](../../../scripts/ptx_research/design.py#L89) |

## `scripts/ptx_research/executor.py`
_Reference declarative executor (arm D) — a DAG of operations dispatched through the registry._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `Op` | `` | — | [src](../../../scripts/ptx_research/executor.py#L19) |
| class | `PlanResult` | `` | — | [src](../../../scripts/ptx_research/executor.py#L29) |
| function | `_summarise` | `(res)` | — | [src](../../../scripts/ptx_research/executor.py#L37) |
| function | `run_plan` | `(ops, registry, *, allow_mutation=…, cached=…)` | Execute in dependency waves. ``cached`` holds already-successful results so a retry never | [src](../../../scripts/ptx_research/executor.py#L46) |
| function | `_holds` | `(cond, done)` | — | [src](../../../scripts/ptx_research/executor.py#L90) |

## `scripts/ptx_research/fixtures.py`
_Deterministic fake tools with side-effect classes, latency, size and failure injection._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `FakeTool` | `` | — | [src](../../../scripts/ptx_research/fixtures.py#L15) |
| class | `Registry` | `` | — | [src](../../../scripts/ptx_research/fixtures.py#L24) |
| method | `Registry.invoke` | `(self, name, args)` | — | [src](../../../scripts/ptx_research/fixtures.py#L29) |
| method | `Registry._log` | `(self, name, args, result, latency_ms)` | — | [src](../../../scripts/ptx_research/fixtures.py#L41) |
| method | `Registry._rows` | `(tool, args)` | — | [src](../../../scripts/ptx_research/fixtures.py#L47) |
| function | `default_registry` | `(**overrides)` | — | [src](../../../scripts/ptx_research/fixtures.py#L52) |

