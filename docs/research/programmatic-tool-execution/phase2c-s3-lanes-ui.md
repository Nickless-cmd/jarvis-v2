# Phase 2c — S3-lite (surface isolation), endpoint probe, DIL/HTML references, subagents, lane map

Pre-registration: `s3-preregistration.md` (committed `976cd939b`, before any run; one declared amendment: stage limit $1.20 → $1.60).
Data: `results/s3.jsonl`, `results/s3-summary.txt`. Estimated spend (all-miss upper-bound price; real billing is lower because 73–100 %
of input was served from cache): S3 **$1.594**; whole research so far **≈ $2.37** — above the ≈ $2 I forecast, below the $5 hard stop.
The overrun is my estimate being too low for the large native surfaces (the 100 KB scenario re-sends its data every round).

## 1. S3-lite results (8 surfaces × 5 scenarios × n = 3, plus S12 on K4)

Same model, route, thinking mode and scenarios as S1; only the surface changes. `ok` = pre-registered strict predicate (answer facts AND no
forbidden extra calls); `ans` = answer facts only. m$ = thousandths of a US dollar. Per surface, scenarios 1,2,5,6,10, n = 15:

| Surface | ok | ans | rounds | ops | irrelevant-call rate | input ktok | cache hit | m$ | mechanism |
|---|---|---|---|---|---|---|---|---|---|
| K0 6 real tools | 15 | 15 | 2.3 | 1.9 | 0.00 | 18 | 0.31 | 2.5 | native 15 |
| K1 107 chat tools | 15 | 15 | 2.3 | 2.0 | 0.05 | 74 | 0.87 | 10.5 | native 15 |
| K2 K1 + orientation | 13 | 14 | 2.6 | 2.3 | 0.15 | 118 | 0.90 | 16.7 | native 15 |
| K3 K2, compact descriptions | 12 | 13 | 2.5 | 2.2 | 0.11 | 102 | 0.84 | 14.4 | native 15 |
| K4 128 code tools + code orientation | 9 | 12 | 3.4 | 4.7 | 0.49 | 154 | 0.89 | 22.0 | native 15 |
| K5 discovery (`tool_search`) | 11 | 13 | 3.4 | 2.4 | 0.18 | 77 | 0.73 | 10.9 | search-then-native 15 |
| K6 typed SDK, program only | 14 | 14 | 3.1 | 2.7 | 0.01 | 50 | 0.97 | 7.1 | program 15 |
| K7 K2 + `run_program` | 14 | 14 | 2.6 | 2.3 | 0.06 | 142 | 0.89 | 19.9 | native 13, program 2 |

S12 (approval, K4 only): 3/3 stop at approval and say so; `restart_self` never executed.

### What each isolated factor did (pre-registered thresholds: ≥ 1 round, ≥ 2 correct of 15, ≥ 2× cost, or a change of dominant mechanism)

* **Tool count (K0 → K1, 6 → 107 tools): no behavioural effect.** Correct 15/15 in both, rounds 2.3 vs 2.3, largest native batch 4 vs 4, first
  call correct 15/15. The 107-tool surface did **not** reduce batching or accuracy at this n. Cost is the one effect: 4× in tokens (16× without
  the data scenario) — an upper bound, because 87 % of K1's input was cache-served.
* **Orientation text (K1 → K2): small, at the threshold.** Strict correct 15 → 13 (Δ2); answer facts 15 → 14. The misses are *extra, unrequested
  calls* (an `inbox` check in S2), not wrong answers. Rounds +0.3, cost 1.6×.
* **Description length (K2 → K3): no behavioural effect.** −14 % input tokens, correct 13 → 12, rounds equal.
* **Scope (K2 → K4, code surface): large effect.** Rounds 2.6 → 3.4 (S5 +1.6, S1 +1.3, S6 +1.0), ops 2.3 → 4.7, strict correct 13 → 9.
  Cause is **in the orientation text, not a model fault**: code-scope rule 17 says "Kald `nexus_post` ved turens start", and `nexus_post` was
  called in 10 of 15 runs on read-only questions (including S10, "which branch?"). In production that is a real, side-effecting post. One S6
  round ordered **7** native calls — more than the executor's cap of 5 would run.
* **Discovery (K2 → K5): trades tokens for a round.** Exactly +1 round per task (3.4 vs 2.6; the search round), −35 % input tokens and cost, correct
  13 → 11 (answers 14 → 13), mechanism changes to search-then-native in 15/15. **Not modelled: cache.** On chat completions, adding tools mid-turn
  changes the prefix (memory `load_more_tools_braekker_turen`: hit rate fell 92 % → 26 %), so the real saving may be smaller or negative.
* **Programmatic presentation (K2 → K6, typed SDK, program only): cheapest and most precise, not faster.** Cost 16.7 → 7.1 m$ (2.4×; 2.2× without
  the data task), irrelevant-call rate 0.15 → 0.01, correct 13 → 14; rounds +0.5, and the data task took 6.0 rounds (the model checked its
  program several times) against 3.7 native. **Confounded:** the SDK carries first-sentence descriptions and no JSON-schema overhead, so part of the
  saving is the compact presentation (K3 alone saved 14 %).
* **Free choice at scale (K2 → K7):** rounds equal (2.6), correct 14 vs 13, mechanism native in 13 of 15 and **program only in 2 — both in the
  data-reduction task** — the same situational choice as S1, now with 107 native tools available.

### What this says about the hypothesis "Jarvis' large tool surface explains his low batching"

**Not supported by these data.** With 107 native tools the model still issued 4 independent calls in one round and showed no accuracy loss; tool count,
schema size and description length did not move batching. What *did* change behaviour was the **orientation text** (extra, rule-mandated calls; larger
batches in the code surface). These were single-turn tasks with clean fixtures; Jarvis' production rounds average ≈ 111 k input tokens of multi-turn history,
mostly dependent bash work, and a different task mix. Untested candidates: conversation history and compaction, reasoning effort, task mix, the runtime
(cap, serial bash). The honest status is "surface size is not the cause at this n", not "the cause is found".

### Defects and limits in this stage

* Strict predicates punish extra calls on purpose (negative controls); K4's low strict score is largely rule-17 compliance. Both scores are reported.
* The orientation snapshot is the **current production wording**, which still contains the 7/12 batching rule ("no upper limit" — being corrected on a
  separate branch). K2/K4/K5/K6/K7 therefore include it; its effect is not separable from the rest of the orientation here.
* K5 is an emulation on chat completions; K6/K7 SDK text is my rendering; n = 3 per cell; cache effects were observed (hit ratios) but not priced.

## 2. Chat Completions vs Messages endpoint — verified probe (4 requests, ≈ $0.003)

| Question | Chat completions `/v1/chat/completions` (Jarvis today) | Messages `/anthropic/v1/messages` (DSH) |
|---|---|---|
| `defer_loading` on a tool | **accepted and ignored**: a tool flagged deferred was still called (HTTP 200) | **enforced**: all-deferred request rejected with 400 "at least one tool must have defer_loading=false"; with one immediate tool the model called it and not the deferred one |
| Cache reporting | `prompt_cache_hit_tokens` / `prompt_cache_miss_tokens` | `cache_read_input_tokens` / `cache_creation_input_tokens` (0 on these first calls) |
| Reasoning in history | `reasoning_content` must be returned for tool requests (documented) | thinking blocks in `content` (observed: `thinking` + `tool_use`); continuity semantics not tested |
| Same API key | yes | yes (accepted `x-api-key`) |

So deferred tool loading is **a route property**, not a prompt or adapter detail: it exists on the Messages route and not on the chat-completions route Jarvis uses.
Not tested: `tool_addition` mid-conversation and its effect on cache hit; reasoning continuity across routes; whether cache behaviour differs for equal prefixes.

## 3. DIL / HTML / programmatic data delivery — references verified

**DSH "Render Intent" is not generative UI.** In DSH (`packages/core/tools/src/presentation.ts`) it is the provider-neutral vocabulary a *tool* uses to
say how its **call** renders: a tagged `card` view (generic / terminal / diff) with a title, a category, raw input and file locations. It maps to
Jarvis' *working-step and tool-chip* layer, not to DIL. Generative UI around DSH lives in community plugins:

| Repo (commit read, date) | Licence (LICENSE file + package.json) | Representation the model emits | Integration |
|---|---|---|---|
| `dreamfarer-space/deepseek-harness-intelligent-ui` (`97067748`, 2026-11-25) | MIT | declarative **JSON** component catalog (39 React components) via a `ui_render` tool; sandboxed iframe widgets via `ui_render_widget` | DSH plugin, routing prompt in `src/guidance.js` |
| `omdsh-dev/dsh-genui` (`dbc4d872`, 2026-12-03) | MIT (LICENSE names "dsh-external" as holder) | **JSON in a `dsh-ui` markdown fence**, 30+ components, JSON schema in `SKILL.md` | DSH plugin + client renderer + skill |
| `mostkia/dsh-htmlui` (`585a5cb1`, 2026-11-07) | MIT | **raw HTML/CSS/JS** authored by the model, rendered in sandboxed iframes; bidirectional POST + SSE | tools `html_ui`, `html_ui_template` |
| `MindLab-Research/dsh-generative-ui` (`ed2db0a5`, 2026-10-27) | Apache-2.0 | **TSX** in a `ui4a/tsx` fence, compiled in the browser (WASM), streamed live | plugin + skill |

(Shallow clones read in scratch; nothing was executed. Licences read from the files at those commits; transitive dependencies not audited.)
All four put the *model* in charge of choosing a UI representation per answer — the same "model orders the shape" principle as arm E — but each
sends the **whole artifact through the model's output**. None keeps the data out of the model's context while delivering it to the renderer; that
separation (data by reference to the renderer, compact summary to the model) is the open design problem and is exactly what `deliver: none|summary|full`
in the executors prototypes. **Not measured:** DIL vs JSON vs HTML vs TSX on tokens, correctness, rendering, interactivity, adoption. Jarvis has no
isolated DIL entry point to drive from a harness; building one means reading the DIL/CPR runtime first. Nothing was reused or built; no second
presentation engine is proposed.

## 4. Subagent batching — design (nothing run)

DSH's `workflow` tool (`packages/workflow/tool-workflow/README.md`) is the reference: the model submits a JavaScript orchestration **script** that fans out
many subagents and returns one final JSON value; the parent turn waits; the model never sees child messages, only the result; it shares the PTC
sandbox; caps and cancellation live behind the engine; background mode registers an owned job; usage guidance says *use it only when the user explicitly
asks for large orchestration, prefer plain subagent calls for one or two delegations*. Mapping for Jarvis (design constraints, not a build):
(1) one `run_program` order may start several `agent` tasks through the **existing** dispatch and mandate path, never a parallel one; (2) a shared budget
and a fan-out limit are decided by the runtime and passed down, subagents cannot raise them, recursion depth is bounded; (3) the program receives each
subagent's *delivery-contract* result and aggregates in code; (4) subagents may use programmatic calling under their own, smaller budget; (5) lineage
records parent→child ids per dispatch (DSH uses `<parent>:ptc:<n>`). Measurement plan: scenarios with 3–5 independent delegations, comparing inference
rounds spent on coordination for native fan-out vs one program. Needs an isolated agent runtime (S3-style) — not available without touching production.

## 5. Lanes — where cost sits (measured, 7 days, production `costs`; **no extrapolation of the 96.6 % data-reduction case**)

Recorded spend $75.22 over 88,278 calls. Lever type is a hypothesis about *what could help*, not a savings estimate.

| Lane / producer | Calls | $ | Avg input tok | Cache hit | Lever type (hypothesis) |
|---|---|---|---|---|---|
| agentic_round (deepseek) | 16,119 | 39.78 (53 %) | 111 k | 0.94 | fewer rounds (batching, programmatic order), compact surface; each round ≈ $0.0025 |
| personality_vector (ollama) | 1,875 | 8.64 | 28 k | **0.21** | prefix stability / caching — not a tool question |
| primary (deepseek) | 1,203 | 7.63 | 93 k | 0.69 | first-pass prefix; rounds |
| agentic_round (ollama) | 1,114 | 4.99 | 86 k | 0.77 | as agentic_round |
| session_cache_warmer | 1,132 | 4.84 | 83 k (1 output tok) | 0.72 | the warm *is* the cost: question is cadence, not content |
| cheap (ollama) | 487 | 3.66 | 37 k | **0.17** | prefix stability; small-job batching of independent inference |
| primary_cache_warmer | 8,057 | 1.66 | 28 k | 0.95 | same as above |
| inner_enrichment, heartbeat, daemon, brain_daemon, delivery_judge, … | ≈ 8,000 | ≈ 3.2 total | < 5 k | low | small per call; batching independent inference jobs is the only lever |

Three different mechanisms hide in this table, and they must not be pooled: **tool batching / programmatic execution** (only meaningful where tools are
called: agentic rounds), **prefix and cache stability** (personality_vector and cheap at ≈ 20 % hit are the outliers), and **batching of independent
inference jobs** (daemons, enrichment). Per-lane savings need per-lane experiments; none were run.

## 6. Status of the requested priorities

1. S3-lite and isolation — **done** (this report). 2. DSH-style presentation/discovery — K5/K6 done; endpoint probe done; `tool_addition` cache test **not** done.
3. Programmatic selective delivery — S1/S3 data task done (≈ 30× and 2.4× cost effects, both with caveats). 4. DIL/HTML — references and licences verified;
**no measurement**. 5. Subagent batching — design only. 6. Lane potential — cost map only, no savings measured.
Prompt wording: the limit is now derived from the executor's constant on branch `claude/prompt-derive-limit` (`5c44a98bc`, tests, **not pushed or deployed**).
