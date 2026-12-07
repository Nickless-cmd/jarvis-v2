# Phase 2e — matched baseline for tool calls ORDERED per round (read-only, no model calls)

Request (owner + GPT review 7/12): "do not claim causality before a pre-truncation matched baseline and the exact diff". Script `scripts/ptx_research/matched_baseline.py`
(stdlib only, 4 tests), raw output `results/matched_baseline_output.txt`, run on CT105 against 9 days of journal (18,460 `agentic-tools-execute-start` lines, 2026-11-28 → 12-07, both units).

**Metric.** `tool_count` = the model's full order for the round, logged *before* the executor slices to the cap. (It is logged after the reasoning-interceptor hold, and
`17a757be2` "admission before announcement" touched this area at 20:34 CET, so the figure is "ordered" only up to that caveat; Jarvis' `c40a92058`/`tool.batch_truncated`
instruments the exact pre-truncation count from 20:19 CET onward — too little data yet to use.)
**Design.** Each deploy era's clock window is compared with the *same clock window on each of the 6–7 preceding days* (this absorbs the day/night mix); "outside noise" means beyond the
min–max of those days. Lanes split by run-id prefix; in all windows analysed only the `visible` lane had rounds (autonomous work does not run in these afternoon hours).

## Result (visible lane; n = rounds, runs = distinct runs)

| Era (UTC) | What was live | n / runs | mean ordered / round | share ≥ 2 | ≥ 4 | **> 5** | matched baseline (mean; ≥ 2) | outside the 6-day range? |
|---|---|---|---|---|---|---|---|---|
| E1 T1→T4 16:35–19:39 | my rule 14 / "no upper limit" / bash-chain wording | 517 / 45 | **1.54** | **0.445** | 0.015 | **0.000** | 1.38–1.45 ; 0.34–0.40 | yes, mean and ≥ 2 |
| E1c T3→T6 16:59–19:19 | same + compact chat rule; Jarvis' Fase 4 deploys | 420 / 37 | 1.55 | 0.452 | 0.012 | 0.000 | 1.38–1.52 ; 0.30–0.447 | **only by 0.03 / 0.005** — at the edge |
| E1d T6→T4 19:19–19:39 | + Jarvis removes the **output word cap** (`5f52a31ad`) | 44 / 4 | 1.61 | 0.545 | 0.000 | 0.000 | 1.30–1.95 ; 0.27–0.70 | no |
| E2 T4→now 19:39–19:59 | derived limit + soft rule 17 | 93 / 4 | 1.40 | 0.301 | 0.022 | 0.000 | 1.28–1.58 ; 0.24–0.51 | no (≥ 4 is 2 rounds) |
| E1a, E1b (17 and 7 minutes) | rule 14 only; + no-limit | 27 / 2, 26 / 2 | 1.19, 1.69 | — | — | 0.000 | — | too small |

## What this supports — and what it does not

* **The direction matches the owner's observation, the size is small:** about **+0.1 calls per round (+7 %)** and **+5 to +8 points** in the share of rounds with 2+ calls, during the 3-hour era in which
  the batching wording was live. That sits just beyond the range of six comparable afternoons, and only marginally so in the longest sub-era (E1c, 420 rounds): this is a **weak signal**, not a clear one.
* **No attribution to the prompt.** The same window contains: Jarvis' own **removal of the word cap** (`5f52a31ad`, live from 20:19 CET), his Fase 4 budget/consumption deploys (**13 restarts of
  `jarvis-api` between 17:35 and 20:39 CET**), P0 admission/announcement changes (from 20:34 CET), and whatever tasks and instructions Bjørn gave in those sessions — none of which this measure can separate.
  An era with one afternoon, 45 runs and a 6-day baseline cannot isolate a +7 % effect from the task mix.
* **The "no upper limit" wording did not produce over-cap orders.** Rounds ordering **more than 5 calls: 0 of 517** in E1 (baseline days: 0–0.26 %). Batches of 4+ did not rise either (1.5 % vs 0.2–2.1 %).
  So the wording did not push the model into the executor's cap in practice — it did *not* make the cap bind more.
* **E2 (after the derived limit and the soft rule 17) is not yet measurable:** 19 minutes, 93 rounds, 4 runs.
* **Earlier figures to reconcile:** my 0.07 % "ordered > 5" (journal, 11 of 14,898 rounds, 11-30 → 12-07) and Jarvis' `f8a6aa35d` (13 rounds / 35 calls cut, from `tool_round_label` / `chat_messages`) use different
  sources and windows; both agree the cap binds rarely. They were not reconciled round by round.

**To make this decisive:** repeat in 2–3 days with ≥ 1,000 rounds in the post-change era, use `tool.batch_truncated` for the exact pre-truncation count, and compare per tool mix (bash-only rounds vs mixed). No model calls needed.
