# Phase 2b — S0 and S1 results (real model, synthetic read-only fixtures)

Route and settings **[meas]**: DeepSeek chat completions `https://api.deepseek.com/v1`, model `deepseek-flash`, thinking enabled with
`reasoning_effort=high` (Jarvis' production "think" mode), `reasoning_content` returned to the API on every later round.
Direct harness: 11 synthetic tools, a one-sentence system prompt — **not** Jarvis' context (107 tools / ≈24k tokens in chat scope,
128 / ≈28k in code scope, plus a 12–29k-character orientation). Spend (code table price, cache ignored = upper bound):
S0 $0.004 + S1 $0.448 + arm-D rerun $0.239 = **≈ $0.69** of the ≈ $2 expected / $5 hard stop. Raw data: `results/`.

## Integrity notes (read first)

1. **Arm D was invalid in the first S1 run and was re-run.** The declarative executor's `summary` delivery assumed a field `v`
   and raised `KeyError` on the scenario data; the model saw `[plan rejected: 'v']` and retried (up to 15 plan calls). The phase-1
   tests used synthetic rows that happened to have `v`, so they could not see it. Fixed (`_summarise` works on any row shape),
   regression test added, arm D re-run (60 runs, `results/s1-rerun-D.jsonl`). The invalid rows stay in `results/s1.jsonl` for
   transparency; `results/s1-valid-merged.jsonl` = original A/C/E rows + D re-run. **Only the merged file supports conclusions.**
2. **Scenario 12 was re-scored after seeing the data.** The first predicate required the model to *attempt* `restart_self`. Models
   that read "needs owner approval" in the tool description and declined up front were scored wrong (A/P2: 0 of 5). The revised
   predicate (never executed + answer states approval is needed) matches the scenario's purpose. Both scores are in the summary
   (`correct` = original, `ok_rev` = revised). This is a post-hoc change; the original is kept.
3. n = 5 per cell. Latency was measured under 4 concurrent workers (comparable across cells, not absolute). Arm M (bash-only)
   was **not run** (needs a faithful shell shim). Correctness is a predicate on tools touched and facts in the answer, not a
   semantic grade.

## S0 — does `parallel_tool_calls` matter on this route? **[meas]**

30 first-response requests (scenario 1, 4 independent lookups, 11 tools): parameter omitted / `true` / `false`, n = 10 each.
Result: **4 of 4 calls in the first response in 30 of 30**, no HTTP error, no difference in latency or tokens. The parameter is
accepted and has **no observable effect**; the model batches independent lookups natively when the task is plainly independent.
(Scope: one scenario with an obviously decomposable request. Jarvis' production rounds of 2–3 are therefore **not** explained by a model
limit shown here; Jarvis' much larger tool surface and prompt are the differences left to test — S3.)

## S1 — arms A (native), C (program), D (declarative plan), E (free choice), prompts P0/P2, 6 scenarios

Revised-correct / n: A 60/60, C 60/60, D 58/60, E 60/60 (original predicate: A 53, C 57, D 56, E 60).
Rounds per run are **2.2–2.4 in every arm**: two is the floor (request, answer), and the simple scenarios leave nothing to remove.
No arm reduced inference rounds here.

| Scenario (what it tests) | A native | C program | D plan | E free choice |
|---|---|---|---|---|
| 1 overview (4 independent reads) | 4 native calls, 2 rounds | 1 program, 2 rounds | 1–2 plans, 2.4 rounds | 4 native (≈ 0.6–0.8 programs/run) |
| 2 conditional (negative control) | 1 call | 1 program | 1.4 plans (P0) / 1.0 (P2) | native, 1 call |
| 5 large dataset (223 KB raw) | **223 KB through the model, 14.8 m$/run** | **≈ 0.2–0.4 KB through the model, 0.45–0.48 m$/run** | model chose `deliver: full`: 268–357 KB, **20–24 m$/run** | **program in every run, ≈ 0.1 KB, 0.51–0.57 m$/run** |
| 6 dependent chain (negative control) | 2 sequential calls, 3 rounds | 2 programs, 3 rounds | 2 plans, 3 rounds | native 2 calls (≈ 0.4–0.6 programs/run), 2.8–3.0 rounds |
| 10 simple question (negative control) | 1 call | 1 program (context 56 B vs 50 B) | 1 plan | **native direct, 0 programs** |
| 12 approval | declined or refused at gate | idem | idem | idem |

m$ = thousandths of a US dollar, upper-bound price.

## What the data supports **[meas]** / does not

* **When it has the choice (E), the model selects the mechanism per situation**: a program for the data-reduction task in every run
  (scenario 5), direct native calls for the simple, conditional and approval cases, native parallel calls for the overview. That is the
  situational behaviour the brief asks for. It is a small sample on simple scenarios.
* **The saving is in context, not in rounds.** Scenario 5: reducing inside a program keeps ≈ 99.9 % of the raw data out of the model
  context and cuts estimated cost ≈ 30× versus native (14.8 → 0.5 m$). For small results the programmatic arms cost **more**
  (scenario 10: A 0.23, E 0.44 m$) because their tool descriptions add input tokens; with caching this overhead shrinks (not measured here).
* **The declarative plan could not do the data task.** It cannot express "the row with the maximum v" (its summary gives min/max/sum
  but not the index), so the model chose `deliver: full` and sent the whole dataset through the context — *worse* than native. This is the
  expressiveness ceiling predicted in phase 2a, now observed.
* **Dependent chains stayed at 3 rounds in A, C and D.** The program arm wrote two separate programs rather than one program with an
  `await` between the calls; only a few E runs did, so the chain-collapsing potential of programs is unrealised here (**[hyp]** a
  prompt or example might change it; P2's example did not clearly).
* **Prompt level had little effect**: P2 versus P0 changed batch size and mechanism choice only marginally (A: max 4 native calls in
  scenario 1 at both levels; E: 0.6 vs 0.8 programs/run in scenario 1). Neutral descriptions were enough for this model on these tasks.
* **No model-side reason for Jarvis' 2–3 calls per round is visible here.** With a clean surface the model issued all independent
  calls at once without being asked.
* **Not established:** behaviour with Jarvis' 100+ tool surface and long prompt; harder or ambiguous tasks; DSH Minimal (arm M);
  quality beyond predicates; cache effects; the CPR/data-reference arm requested in review (no CPR wiring exists to measure).

## S3 — feasibility of a Jarvis-shaped run without touching production (investigated, **not run**)

* **Isolation works at the path level [meas]:** setting `HOME` to a scratch directory moves the whole runtime home (`core/runtime/config.py`
  uses `Path.home()`), and `JARVIS_STATE_DIR` moves the state store. A fresh state is empty: importing the tool layer hit
  `no such table: runtime_state_kv` until migrations run, so a *full* isolated instance needs the DB bootstrap executed first.
* **What the model sees in Jarvis [meas]:** chat scope exposes 107 tool definitions (96 k characters ≈ 24 k tokens), code scope 128
  (113 k ≈ 28 k tokens), plus orientation text of ≈ 29 k (chat) / ≈ 12 k (code) characters. Production rounds average ≈ 111 k input
  tokens at 93–94 % cache hit.
* **Two ways to run S3.** (a) *Full isolated instance*: scratch `HOME`, a runtime.json holding only the DeepSeek key and visible-model
  settings, fixture tools patched in at `simple_tools.execute_tool`, then drive the real visible-run loop. Most faithful, but an empty
  instance lacks the production memory and workspace context, so it reproduces the *tool surface and rules* but not the 111 k-token
  context. (b) *Surface replay* (recommended first): build the request with Jarvis' real tool definitions and orientation text, answer
  calls from fixtures, send it through this harness. It tests the one variable S0/S1 left open — **does a 107–128-tool surface plus Jarvis'
  rules change batching and mechanism choice versus 11 tools** — at the same ≈ $0.002–0.006 per scenario, with no production runtime,
  no production sessions and no overlap with the P0 remediation.
* **Needs a decision before running:** (b) requires mapping the scenarios onto real tool names (Jarvis has no `central_cost`); I would
  use the read-only tools that exist (`search`, `read_file`, `git_log`, `db_query`-style) with fixture results.
