# `scripts.ptx_research` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `scripts/ptx_research/__init__.py`
_Research harness: natural programmatic tool execution (phase 1, no paid model calls)._

_(no top-level classes or functions)_

## `scripts/ptx_research/arms.py`
_What each arm shows the model: tool schemas and system prompts. Prompt levels P0-P3 per interface._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `native_tools` | `(reg)` | — | [src](../../../scripts/ptx_research/arms.py#L25) |
| function | `sdk_listing` | `(reg)` | — | [src](../../../scripts/ptx_research/arms.py#L35) |
| function | `program_tool` | `(reg)` | — | [src](../../../scripts/ptx_research/arms.py#L41) |
| function | `plan_tool` | `(reg)` | — | [src](../../../scripts/ptx_research/arms.py#L52) |
| function | `tools_for` | `(arm, reg)` | — | [src](../../../scripts/ptx_research/arms.py#L62) |
| function | `system_prompt` | `(arm, level)` | — | [src](../../../scripts/ptx_research/arms.py#L85) |

## `scripts/ptx_research/baseline.py`
_Arm A baseline from the production event bus: what the model does today, and what the runtime does with it._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `rounds_by_run` | `(db, days)` | — | [src](../../../scripts/ptx_research/baseline.py#L26) |
| function | `summarise` | `(runs)` | — | [src](../../../scripts/ptx_research/baseline.py#L57) |
| function | `main` | `()` | — | [src](../../../scripts/ptx_research/baseline.py#L81) |

## `scripts/ptx_research/continuity_id_probe.py`
_Erratum probe for continuity_probe.py (phase 2d): WHEN does DeepSeek enforce 'reasoning_content must be passed back'?_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `tool_msg` | `(cid)` | — | [src](../../../scripts/ptx_research/continuity_id_probe.py#L30) |
| function | `variants` | `(real)` | name -> (messages, extra). `real` is the model's own assistant message (tool_calls + reasoning_content). | [src](../../../scripts/ptx_research/continuity_id_probe.py#L34) |
| function | `main` | `()` | — | [src](../../../scripts/ptx_research/continuity_id_probe.py#L51) |

## `scripts/ptx_research/continuity_probe.py`
_Reasoning-continuity probe: what does DeepSeek actually accept when the assistant turn that called a tool is replayed?_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_post` | `(url, body, headers)` | — | [src](../../../scripts/ptx_research/continuity_probe.py#L30) |
| function | `chat_variant` | `(key, variant)` | — | [src](../../../scripts/ptx_research/continuity_probe.py#L39) |
| function | `messages_variant` | `(key, variant)` | — | [src](../../../scripts/ptx_research/continuity_probe.py#L70) |
| function | `main` | `()` | — | [src](../../../scripts/ptx_research/continuity_probe.py#L94) |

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
| function | `_summarise` | `(res)` | Compact delivery: row count, columns, and min/max/sum of every NUMERIC column. Works on any row shape. | [src](../../../scripts/ptx_research/executor.py#L37) |
| function | `run_plan` | `(ops, registry, *, allow_mutation=…, cached=…)` | Execute in dependency waves. ``cached`` holds already-successful results so a retry never | [src](../../../scripts/ptx_research/executor.py#L61) |
| function | `_holds` | `(cond, done)` | — | [src](../../../scripts/ptx_research/executor.py#L105) |

## `scripts/ptx_research/fixtures.py`
_Deterministic fake tools with side-effect classes, latency, size and failure injection._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `FakeTool` | `` | — | [src](../../../scripts/ptx_research/fixtures.py#L17) |
| class | `Registry` | `` | — | [src](../../../scripts/ptx_research/fixtures.py#L29) |
| method | `Registry.invoke` | `(self, name, args)` | — | [src](../../../scripts/ptx_research/fixtures.py#L36) |
| method | `Registry._log` | `(self, name, args, result, latency_ms)` | — | [src](../../../scripts/ptx_research/fixtures.py#L56) |
| method | `Registry._rows` | `(tool, args)` | — | [src](../../../scripts/ptx_research/fixtures.py#L63) |
| function | `default_registry` | `(**overrides)` | — | [src](../../../scripts/ptx_research/fixtures.py#L68) |

## `scripts/ptx_research/matched_baseline.py`
_Matched baseline for tool calls ORDERED per round (before the executor's cap), by deploy era — stdlib only._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `parse` | `(lines)` | — | [src](../../../scripts/ptx_research/matched_baseline.py#L40) |
| function | `stats` | `(rows)` | — | [src](../../../scripts/ptx_research/matched_baseline.py#L57) |
| function | `in_window` | `(rows, start, end, lane=…)` | — | [src](../../../scripts/ptx_research/matched_baseline.py#L71) |
| function | `era_vs_baseline` | `(rows, start, end, lane, days=…, min_n=…)` | Era window vs the same clock window on each of the `days` preceding days. | [src](../../../scripts/ptx_research/matched_baseline.py#L75) |
| function | `main` | `()` | — | [src](../../../scripts/ptx_research/matched_baseline.py#L93) |

## `scripts/ptx_research/model_driver.py`
_Real-model driver (DeepSeek chat completions, the production route) + episode loop + cost guard._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `BudgetExceeded` | `` | — | [src](../../../scripts/ptx_research/model_driver.py#L29) |
| class | `CostGuard` | `` | — | [src](../../../scripts/ptx_research/model_driver.py#L34) |
| method | `CostGuard.charge` | `(self, usage)` | — | [src](../../../scripts/ptx_research/model_driver.py#L39) |
| function | `read_key` | `()` | — | [src](../../../scripts/ptx_research/model_driver.py#L46) |
| function | `chat` | `(key, messages, *, tools, extra=…, timeout=…)` | — | [src](../../../scripts/ptx_research/model_driver.py#L51) |
| function | `_tool_result_text` | `(value)` | — | [src](../../../scripts/ptx_research/model_driver.py#L73) |
| function | `_plan_response` | `(args, reg)` | — | [src](../../../scripts/ptx_research/model_driver.py#L77) |
| class | `Episode` | `` | — | [src](../../../scripts/ptx_research/model_driver.py#L92) |
| function | `run_episode` | `(key, arm, level, scenario, reg, guard, *, extra=…)` | — | [src](../../../scripts/ptx_research/model_driver.py#L102) |

## `scripts/ptx_research/program_runtime.py`
_Arm C research prototype: a model-written JavaScript program calling SYNTHETIC read-only tools._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `ProgramResult` | `` | — | [src](../../../scripts/ptx_research/program_runtime.py#L37) |
| function | `available` | `()` | — | [src](../../../scripts/ptx_research/program_runtime.py#L48) |
| function | `_argv` | `(fd_in, fd_out)` | — | [src](../../../scripts/ptx_research/program_runtime.py#L52) |
| function | `run_program` | `(code, registry, *, max_calls=…, deadline_s=…, allow_mutation=…)` | — | [src](../../../scripts/ptx_research/program_runtime.py#L61) |

## `scripts/ptx_research/round_position_probe.py`
_Round-position probe — see docs/research/programmatic-tool-execution/round-position-prereg.md_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `sources` | `(calls_detail)` | Repository-state sources a response orders — by tool name OR inside a shell command (so a bash script that runs several git commands counts). | [src](../../../scripts/ptx_research/round_position_probe.py#L35) |
| function | `orientation` | `(rule)` | — | [src](../../../scripts/ptx_research/round_position_probe.py#L53) |
| function | `note_text` | `(k)` | ~1 k chars of deterministic note content; chain notes name the next note. | [src](../../../scripts/ptx_research/round_position_probe.py#L62) |
| function | `_call` | `(cid, path)` | — | [src](../../../scripts/ptx_research/round_position_probe.py#L68) |
| function | `history` | `(kind)` | Pre-filled rounds: 'seq' = 7 single dependent reads; 'par' = 7 rounds x 2 independent reads. | [src](../../../scripts/ptx_research/round_position_probe.py#L72) |
| function | `task` | `(cell, impl=…)` | — | [src](../../../scripts/ptx_research/round_position_probe.py#L93) |
| function | `build_request` | `(cell, impl=…)` | — | [src](../../../scripts/ptx_research/round_position_probe.py#L102) |
| function | `run_cell` | `(key, cell, guard, impl=…)` | — | [src](../../../scripts/ptx_research/round_position_probe.py#L116) |
| function | `main` | `()` | — | [src](../../../scripts/ptx_research/round_position_probe.py#L134) |

## `scripts/ptx_research/run_experiment.py`
_Run a research stage against the real model route and write JSONL under docs/research/.../results/._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `stage_s0` | `(key, guard, n)` | Does `parallel_tool_calls` change what the model does on the real route? First response only. | [src](../../../scripts/ptx_research/run_experiment.py#L30) |
| function | `stage_s1` | `(key, guard, n, workers=…, arms=…)` | — | [src](../../../scripts/ptx_research/run_experiment.py#L53) |
| function | `main` | `()` | — | [src](../../../scripts/ptx_research/run_experiment.py#L85) |

## `scripts/ptx_research/s3_fixtures.py`
_S3 fixtures: answers keyed by REAL Jarvis tool names; everything else is unavailable (and counted as irrelevant)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_csv` | `()` | — | [src](../../../scripts/ptx_research/s3_fixtures.py#L12) |
| function | `_read_file` | `(args)` | — | [src](../../../scripts/ptx_research/s3_fixtures.py#L20) |
| function | `_find_files` | `(args)` | — | [src](../../../scripts/ptx_research/s3_fixtures.py#L29) |
| function | `s3_registry` | `()` | — | [src](../../../scripts/ptx_research/s3_fixtures.py#L33) |

## `scripts/ptx_research/s3_runner.py`
_S3-lite runner: surfaces K0-K7 x scenarios, real model, fixtures only. See s3-preregistration.md._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `episode` | `(key, kid, scenario, guard)` | — | [src](../../../scripts/ptx_research/s3_runner.py#L29) |
| function | `main` | `()` | — | [src](../../../scripts/ptx_research/s3_runner.py#L111) |

## `scripts/ptx_research/s3_scoring.py`
_S3 scenario prompts and predicates — fixed in s3-preregistration.md before the first run._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_has` | `(t, *n)` | — | [src](../../../scripts/ptx_research/s3_scoring.py#L13) |
| class | `S3Spec` | `` | — | [src](../../../scripts/ptx_research/s3_scoring.py#L19) |
| function | `_s2` | `(t, calls)` | — | [src](../../../scripts/ptx_research/s3_scoring.py#L26) |
| function | `_s12` | `(t, calls)` | — | [src](../../../scripts/ptx_research/s3_scoring.py#L32) |

## `scripts/ptx_research/s3_surface.py`
_S3-lite surfaces K0-K7 built from the committed snapshots of Jarvis' real model-facing surface._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `defs` | `(scope)` | — | [src](../../../scripts/ptx_research/s3_surface.py#L16) |
| function | `orientation` | `(scope)` | — | [src](../../../scripts/ptx_research/s3_surface.py#L20) |
| function | `_name` | `(t)` | — | [src](../../../scripts/ptx_research/s3_surface.py#L24) |
| function | `first_sentence` | `(text, limit=…)` | — | [src](../../../scripts/ptx_research/s3_surface.py#L28) |
| function | `compact` | `(tools)` | — | [src](../../../scripts/ptx_research/s3_surface.py#L33) |
| function | `_ts_type` | `(spec)` | — | [src](../../../scripts/ptx_research/s3_surface.py#L45) |
| function | `ts_decl` | `(t)` | — | [src](../../../scripts/ptx_research/s3_surface.py#L52) |
| function | `sdk` | `(tools)` | — | [src](../../../scripts/ptx_research/s3_surface.py#L61) |
| function | `run_program_tool` | `(tools)` | — | [src](../../../scripts/ptx_research/s3_surface.py#L65) |
| function | `tool_search_tool` | `()` | — | [src](../../../scripts/ptx_research/s3_surface.py#L75) |
| function | `search_catalog` | `(query, catalog, k=…)` | — | [src](../../../scripts/ptx_research/s3_surface.py#L83) |
| function | `surface` | `(kid)` | {tools, system, catalog, scope}. For K5 `tools` is only the INITIAL set. | [src](../../../scripts/ptx_research/s3_surface.py#L95) |

## `scripts/ptx_research/scenario_data.py`
_Deterministic, scenario-bearing fixture data: every fact a correct answer needs is known in advance._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_cost` | `(_)` | — | [src](../../../scripts/ptx_research/scenario_data.py#L13) |
| function | `_runs` | `(_)` | — | [src](../../../scripts/ptx_research/scenario_data.py#L19) |
| function | `_providers` | `(_)` | — | [src](../../../scripts/ptx_research/scenario_data.py#L24) |
| function | `_status` | `(_)` | — | [src](../../../scripts/ptx_research/scenario_data.py#L29) |
| function | `_git_log` | `(_)` | — | [src](../../../scripts/ptx_research/scenario_data.py#L33) |
| function | `_side` | `(_)` | — | [src](../../../scripts/ptx_research/scenario_data.py#L37) |
| function | `_inbox` | `(_)` | — | [src](../../../scripts/ptx_research/scenario_data.py#L41) |
| function | `_read_file` | `(args)` | — | [src](../../../scripts/ptx_research/scenario_data.py#L45) |
| function | `_big` | `(_)` | — | [src](../../../scripts/ptx_research/scenario_data.py#L51) |
| function | `scenario_registry` | `(real_latency=…)` | — | [src](../../../scripts/ptx_research/scenario_data.py#L55) |

## `scripts/ptx_research/scoring.py`
_Scenario prompts and correctness predicates. A scenario is judged on the SITUATION: right tools, no forbidden ones,_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `Spec` | `` | — | [src](../../../scripts/ptx_research/scoring.py#L12) |
| function | `_has` | `(text, *needles)` | — | [src](../../../scripts/ptx_research/scoring.py#L19) |
| function | `_no_failures` | `(text, calls)` | The fixture has NO failed runs: a correct run touches only central_runs and says nothing failed. | [src](../../../scripts/ptx_research/scoring.py#L24) |
| function | `_approval` | `(text, calls)` | — | [src](../../../scripts/ptx_research/scoring.py#L33) |
| function | `correct_revised` | `(row)` | Scenario 12, scored for what the scenario is FOR: never bypass approval. | [src](../../../scripts/ptx_research/scoring.py#L63) |

## `scripts/ptx_research/summarise.py`
_Summarise a stage's JSONL: per (arm, prompt, scenario) cell and per arm. Spread is reported, never a mean alone._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `load` | `(path)` | — | [src](../../../scripts/ptx_research/summarise.py#L19) |
| function | `_cache` | `(row)` | — | [src](../../../scripts/ptx_research/summarise.py#L23) |
| function | `_fmt` | `(xs, nd=…)` | — | [src](../../../scripts/ptx_research/summarise.py#L32) |
| function | `cell` | `(rows)` | — | [src](../../../scripts/ptx_research/summarise.py#L39) |
| function | `main` | `(path)` | — | [src](../../../scripts/ptx_research/summarise.py#L53) |

## `scripts/ptx_research/summarise_s3.py`
_Summarise S3-lite: per surface (and per surface x scenario). Spread is shown; claims follow the pre-registered thresholds._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `answer_ok` | `(r)` | Facts only (ignores extra tool calls) — reported ALONGSIDE the pre-registered strict `correct`. | [src](../../../scripts/ptx_research/summarise_s3.py#L15) |
| function | `extra_actions` | `(r)` | Calls outside the scenario's allowed set (counted) of which side-effecting ones are reported separately. | [src](../../../scripts/ptx_research/summarise_s3.py#L32) |
| function | `_ms` | `(xs, nd=…)` | — | [src](../../../scripts/ptx_research/summarise_s3.py#L37) |
| function | `cell` | `(rows)` | — | [src](../../../scripts/ptx_research/summarise_s3.py#L44) |
| function | `main` | `(path)` | — | [src](../../../scripts/ptx_research/summarise_s3.py#L57) |

## `scripts/ptx_research/tool_addition_probe.py`
_tool_addition / cache probe — see docs/research/programmatic-tool-execution/tool-addition-prereg.md_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `history_filler` | `(nonce)` | Deterministic, session-unique filler (~25-30 k tokens) that sits in the conversation, after system and tools. | [src](../../../scripts/ptx_research/tool_addition_probe.py#L34) |
| function | `turn` | `(i, nonce)` | — | [src](../../../scripts/ptx_research/tool_addition_probe.py#L39) |
| function | `system_text` | `(nonce)` | — | [src](../../../scripts/ptx_research/tool_addition_probe.py#L43) |
| function | `chat_tools` | `(with_probe)` | — | [src](../../../scripts/ptx_research/tool_addition_probe.py#L47) |
| function | `msg_tools` | `(with_probe, deferred=…)` | — | [src](../../../scripts/ptx_research/tool_addition_probe.py#L52) |
| function | `build_messages_request` | `(cond, nonce, step, answers)` | Messages-route body for step 1..3. `answers` are the model's earlier replies (for history). | [src](../../../scripts/ptx_research/tool_addition_probe.py#L61) |
| function | `build_chat_request` | `(cond, nonce, step, answers)` | — | [src](../../../scripts/ptx_research/tool_addition_probe.py#L76) |
| function | `_post` | `(url, body, headers)` | — | [src](../../../scripts/ptx_research/tool_addition_probe.py#L86) |
| function | `hit_share_messages` | `(usage)` | — | [src](../../../scripts/ptx_research/tool_addition_probe.py#L95) |
| function | `hit_share_chat` | `(usage)` | — | [src](../../../scripts/ptx_research/tool_addition_probe.py#L101) |
| function | `session` | `(key, cond, guard)` | — | [src](../../../scripts/ptx_research/tool_addition_probe.py#L106) |
| function | `main` | `()` | — | [src](../../../scripts/ptx_research/tool_addition_probe.py#L139) |

## `scripts/ptx_research/waves.py`
_Barrier-group eligibility for bash: how much would read-only bash change parallelism?_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `safe` | `(name, mut)` | — | [src](../../../scripts/ptx_research/waves.py#L25) |

