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
| class | `Scenario` | `` | — | [src](../../../scripts/ptx_research/design.py#L29) |
| class | `RunRecord` | `` | — | [src](../../../scripts/ptx_research/design.py#L69) |
| method | `RunRecord.completeness` | `(self, sc)` | — | [src](../../../scripts/ptx_research/design.py#L88) |
| method | `RunRecord.row` | `(self)` | — | [src](../../../scripts/ptx_research/design.py#L93) |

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
| class | `FakeTool` | `` | — | [src](../../../scripts/ptx_research/fixtures.py#L17) |
| class | `Registry` | `` | — | [src](../../../scripts/ptx_research/fixtures.py#L26) |
| method | `Registry.invoke` | `(self, name, args)` | — | [src](../../../scripts/ptx_research/fixtures.py#L33) |
| method | `Registry._log` | `(self, name, args, result, latency_ms)` | — | [src](../../../scripts/ptx_research/fixtures.py#L48) |
| method | `Registry._rows` | `(tool, args)` | — | [src](../../../scripts/ptx_research/fixtures.py#L55) |
| function | `default_registry` | `(**overrides)` | — | [src](../../../scripts/ptx_research/fixtures.py#L60) |

## `scripts/ptx_research/program_runtime.py`
_Arm C research prototype: a model-written JavaScript program calling SYNTHETIC read-only tools._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `ProgramResult` | `` | — | [src](../../../scripts/ptx_research/program_runtime.py#L37) |
| function | `available` | `()` | — | [src](../../../scripts/ptx_research/program_runtime.py#L48) |
| function | `_argv` | `(fd_in, fd_out)` | — | [src](../../../scripts/ptx_research/program_runtime.py#L52) |
| function | `run_program` | `(code, registry, *, max_calls=…, deadline_s=…, allow_mutation=…)` | — | [src](../../../scripts/ptx_research/program_runtime.py#L61) |

## `scripts/ptx_research/waves.py`
_Barrier-group eligibility for bash: how much would read-only bash change parallelism?_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `safe` | `(name, mut)` | — | [src](../../../scripts/ptx_research/waves.py#L25) |

