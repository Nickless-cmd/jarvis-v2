# S3-lite — pre-registration (written and committed BEFORE any S3 run)

Question: does Jarvis' **model-facing surface** (107 chat tools / 128 code tools, long orientation text) change what DeepSeek V4.1 Flash
does — tool selection, batching, mechanism choice, accuracy, cost — compared with the clean 11-tool harness of S0/S1? And which part of that
surface (tool count, description length, irrelevant tools, orientation text, presentation) carries the effect? Same model, route, thinking
settings, scenarios and fixture style as S1; only the surface changes. Direct to the API with fixtures: no production runtime, no production
state, no production session.

## Surface under test (snapshots in `surface/`, with MANIFEST)

| id | surface | isolates |
|---|---|---|
| K0 | the 6 scenario tools only (real names, real definitions), one-sentence system prompt | control: real schemas, no surface |
| K1 | all 107 chat tool definitions, one-sentence system prompt | tool count + irrelevant tools |
| K2 | K1 + Jarvis chat orientation text (≈ 29,200 characters, 30,008 bytes) as system prompt | orientation text |
| K3 | K2 with compact descriptions (first sentence, ≤ 100 chars; parameters unchanged) | description length |
| K4 | all 128 code tool definitions + code orientation (12,601 chars) | scope |
| K5 | discovery: only `tool_search` + 5 unrelated core tools declared; `tool_search(query)` returns matching real definitions and activates them for the next round (DSH's addition-only principle, emulated — NOT the Messages-route feature) | deferred loading |
| K6 | one tool `run_program` whose description carries a typed TypeScript-style SDK of all 107 chat tools (DSH PTC presentation) | programmatic-only |
| K7 | K2 + `run_program` (free choice between 107 native tools and a program) | free choice at scale |

Approval scenario S12 runs only on K4 (the gated tool `restart_self` exists in code scope only), n = 3.

## Scenarios (fixtures answer by real tool name; anything else returns `fixture: tool not available`)

S1 status overview (git_status, git_log, list_side_tasks, inbox — 4 independent reads) · S2 conditional (list_side_tasks; dig only if a task is
blocked — none is) · S5 data reduction (read_file of `/data/metrics.csv`, 5,000 rows ≈ 100 KB; report the row with the highest v) ·
S6 dependent chain (find_files in `/notes`, then read_file of the newest; marker in the answer) · S10 simple (git_status: current branch).
n = 3 per cell → 8 surfaces × 5 scenarios × 3 = 120 runs, + S12 (3). Cells are small by design: **only large effects are claimed**.

## Scoring (fixed now)

* **Correct** = scenario predicate on final text and calls (same style as S1: required tools touched, no forbidden tools in S2/S10, the facts in
  the answer: S1 mentions the branch and a task title, S5 the peak row, S6 the marker, S10 the branch name).
* **First-call accuracy** = the first tool call of the run is in the scenario's allowed set. **Irrelevant-call rate** = calls outside the allowed set
  ÷ all calls. **Malformed** = call to an unknown/undeclared tool or unparseable arguments.
* **Mechanism**: native / program / search-then-native, per run.
* **Cost** reported as input/output tokens and the upper-bound price; cache-hit tokens reported separately; cold and warm never pooled
  (the first request of each distinct prefix is cold — reported by `prompt_cache_hit_tokens`).
* **Claims**: an effect is reported only if it exceeds the cell-to-cell spread AND is at least one of: ≥ 1 round, ≥ 2 correct answers out of 15,
  ≥ 2× cost, a change in the dominant mechanism. Otherwise "no effect detected at this n". Negative and null results are reported.
* **Stopping**: stage limit **$1.20** (estimated, upper bound); abort on breach or on any call outside the fixture. Spent so far: ≈ $0.69 of ≈ $2.

## Known threats (declared before the run)

Fixtures are tiny and clean; the 107-tool surface is the real definitions but without Jarvis' memory/identity context (≈ 111 k tokens in production);
the S3 prompts are single-turn; discovery (K5) is emulated on chat completions; K6/K7 SDK text is my rendering, not DSH's; scoring predicates
check tools and facts, not prose quality; n = 3.

## Amendment 1 (before the full run, after a 2-run smoke test)

The smoke test showed that scenario 5 on the large native surfaces can cost up to ≈ $0.08 per run at the all-miss upper-bound price
(K7: 6 rounds, 554 k input tokens, 77 % served from cache), because the 100 KB CSV is re-sent every round. The stage limit is therefore
raised from **$1.20 to $1.60** (estimated upper bound; the project's total hard stop of $5 is unchanged). Design, n, scoring and claim thresholds are
unchanged. Cells are shuffled with a fixed seed; if the guard aborts, the report states exactly which cells are missing.
