# Phase 2d — tool_addition cache probe, reasoning continuity, id pairing defect, DSH dependency licences

Spend (all-miss upper-bound price; real billing lower because the probes are cache-heavy): tool_addition v1 ≈ $0.22, v2 ≈ $0.61, continuity ≈ $0.02.
**Research total ≈ $3.2 of the $5 hard stop** (S0/S1 $0.69, S3 $1.59 + smoke $0.08, probes ≈ $0.03, this phase ≈ $0.85). My earlier ≈ $2 forecast was too low.

## 1. tool_addition + cache — v1 inconclusive by design, v2 conclusive

**Pre-registration:** `tool-addition-prereg.md`. **Process slip to disclose:** the v1 run was chained to a commit that a hook rejected, so v1 ran with the pre-registration
on disk but **not yet committed** (file written 20:42:25, results 20:42:58; committed afterwards, `559012f07`). The v2 design amendment and code were committed
(`c4b4db9e9`) and verified **before** v2 was started.

**v1 (15 sessions, `results/tool_addition_v1.jsonl`): cache-hit 0.99 in all five conditions — including appending a tool to the array on both routes. This was a design
artefact:** only ≈ 35 tokens of conversation followed the tool definitions, so an invalidated history could not show. v1 is reported as *inconclusive*, not "no effect".

**v2 (`results/tool_addition_v2.jsonl`): the first user turn carries a unique ≈ 85 k-character filler, so ≈ 60 k tokens of conversation sit after the tool definitions.**
R1 cold → R2 warm baseline → R3 the change. Hit share = cached ÷ total input tokens; "R3/R2" per the pre-registered thresholds (preserved ≥ 0.9, broken < 0.5):

| | Route | R3 change | n | R2 hit | R3 hit | R3/R2 | uncached tokens in R3 | `probe_tool` callable in R3 |
|---|---|---|---|---|---|---|---|---|
| A | Messages | `probe_tool` declared `defer_loading`, activated by a `tool_addition` system block | 3 | 1.00 | **1.00** | 1.00 → **preserved** | **185** | 3 / 3 |
| B | Messages | tool appended to the `tools` array | 2* | 1.00 | **0.37** | 0.37 → **broken** | 59,216 | 2 / 2 |
| C | Messages | control | 3 | 1.00 | 1.00 | 1.00 | 216 | 0 / 3 |
| D | chat completions (Jarvis today) | tool appended to `tools` (= `load_more_tools`) | 3 | 1.00 | **0.36** | 0.36 → **broken** | 62,417 | 3 / 3 |
| E | chat completions | control | 3 | 1.00 | 1.00 | 1.00 | 175 | 0 / 3 |

\* the stage stopped at the $0.60 guard (estimated at the all-miss price) with one B session unfinished; B has n = 2.

**What this establishes [meas]:** (1) on both routes, changing the `tools` array invalidates everything after it — only system + tools (34,944 tokens) stayed cached and
the conversation behind it was re-billed in full; (2) on the Messages route, `defer_loading` + `tool_addition` activates a new tool **without** touching the prefix: 185 uncached
tokens against ≈ 60 k, i.e. ≈ 320× fewer, and the model could call the added tool in 3 of 3 sessions; (3) this reproduces Jarvis' earlier `load_more_tools` finding (92 % → 26 %) in a controlled
setting, so that finding is not a measurement artefact.
**What it does not establish:** n = 3 (B: 2), one prompt shape, thinking disabled, cache is best-effort and showed 1.00 on warm requests here but may lag under load; the
`system`-role-inside-`messages` form is DeepSeek-specific (read from DSH's serialiser); the cost of switching Jarvis to the Messages route (adapter, streaming, reasoning
blocks, cost accounting, every other lane) was not assessed; removal of tools (`tool_removal`) and a *changed* definition were not tested (DSH documents both as baseline-rebuilding).

> **ERRATUM (7/12, found by the round-position probe; see `phase2f-round-position.md`).** The conclusion of this section — "the documented 400 was **not reproduced**; nothing was rejected" — is **wrong as a general statement**.
> That probe replayed assistant turns whose tool-call ids the **server had itself generated**; DeepSeek evidently recalls their reasoning server-side and does not require it back. For tool-call ids the server did **not**
> generate (fabricated or restored histories) the documented rule **is enforced**: HTTP 400 "The `reasoning_content` in the thinking mode must be passed back to the API" (18/18 as predicted, `results/continuity_ids.jsonl`):
> real id without reasoning → 200 (also with altered visible text); fabricated id without reasoning → **400**; fabricated id with `""`, with Jarvis' placeholder, or with thinking disabled → 200. So Jarvis' placeholder is
> **required** (not merely accepted) for any history DeepSeek did not generate in this form — e.g. persisted legacy turns, a compacted or restored session, or a failover across a store that lost the ids.
> Not tested: how long the server keeps its own reasoning (TTL), and whether recall survives the flash→pro failover with the *same* ids beyond the 3 runs below (which passed, with real ids).

## 2. Reasoning continuity — what the API accepts (24 runs, n = 3 per variant, `results/continuity.jsonl`)

Two-request tool conversation with thinking enabled; request 2 replays the assistant turn that called the tool in different forms.

| Route | Variant of the replayed assistant turn | HTTP | Answer correct |
|---|---|---|---|
| chat | full `reasoning_content` | 200 ×3 | 3/3 |
| chat | `reasoning_content` **omitted** | 200 ×3 | 3/3 |
| chat | Jarvis' legacy **placeholder** | 200 ×3 | 3/3 |
| chat | truncated to 80 characters | 200 ×3 | 3/3 |
| chat | full, but request 2 sent to `deepseek-v4-pro` (failover) | 200 ×3 | 3/3 |
| messages | full content blocks | 200 ×3 | 3/3 |
| messages | thinking block dropped | 200 ×3 | 3/3 |
| messages | thinking text altered (signature no longer matches) | 200 ×3 | 3/3 |

**Reading (superseded by the erratum above):** the documented rule "reasoning_content must be passed back for requests with tools, otherwise 400" was **not reproduced** in this setup — because every replayed id was server-generated — nothing was rejected, including the
omitted case where the model had produced reasoning (2 of 3). This is acceptance only: the effect of lost or placeholder reasoning on later *reasoning quality* was not measured (trivial
task, one tool round), the model produced no reasoning at all in some runs although thinking was enabled, and only one tool round was tested — not retries, compaction of long histories, or interrupted
streams. So Jarvis' placeholder approach is **accepted**, and "continuity formally satisfied, not preserved" (phase 2a) stands as the right description; whether it matters is open.

## 3. Id-pairing defect for nameless calls — confirmed and fixed on a separate branch

`tests/test_ptx_call_cap.py::test_a_nameless_call_in_the_middle_breaks_the_positional_pairing` (real executor + real pairing): a call without a name produced no result and, because
results are paired by position, **the next call's result was bound to the nameless call's id while that next call was told "not executed"** — every id answered, the wrong ones.
Fix on `claude/nameless-call-terminal-result` (`c88d44a12`, based on `origin/main` 17a757be2+): the nameless call gets a terminal `invalid_tool_call` error in its own slot; test in
`tests/test_simple_tool_executor.py`, mutation (restore the skip) turns it red. **Not pushed, not deployed.** Also open from 2a: whether `run_tool_batch` shows chips for calls 6+ — main now
contains Jarvis' own measurement `f8a6aa35d` ("13 rounds / 35 calls cut"), which supersedes my "0.07 %" figure for *ordered* counts; I did not reconcile the two methods.

## 4. DSH dependency licences (`THIRD_PARTY_NOTICES.md` at `da0d984`)

254 direct-dependency rows with a licence cell: MIT 199, Apache-2.0 25, BSD-3-Clause 10, ISC 8, BSD-2-Clause 5, MPL-2.0 2, one dual (MPL-2.0 OR Apache-2.0: dompurify), CC0-1.0 1,
BlueOak-1.0.0 1, **LGPL-3.0-only 1** (`eslint-plugin-sonarjs`, dev tooling only per the file), Apache-2.0 OR BSD-3-Clause 1. Non-permissive entries: `@deepseek-ai/libreoffice-kit` (MPL-2.0, DSH's own
LibreOffice WASM kit), `lightningcss` (MPL-2.0, dev), `eslint-plugin-sonarjs` (LGPL, dev). The transitive closure is in `pnpm-lock.yaml` and was **not** audited. Consequence: ideas and designs
can be taken freely; copying code from DSH is MIT-clean for DSH's own packages but needs a per-package check for anything bundled.

## 5. What is still open (honest list)

* Arm M (DSH Minimal / bash-only) was not run — needs a faithful shell shim. * DIL vs JSON/HTML/TSX measurement — no isolated DIL entry point. * Subagent orchestration — design only; needs an
isolated agent runtime. * Per-lane savings — only a cost map exists. * Reasoning *quality* under replay variants; retries/compaction/interrupts. * The Messages-route adoption cost for Jarvis.
* Whether the per-turn 5-call cap should become three separate limits (order / concurrency / budget) — design only.
