# Round-position probe — pre-registration (committed before the run)

Question (owner, 7/12): calls ordered per round fall from ≈ 2.0 in round 1 to ≈ 1.3 from round 13 on (9 days, visible lane). Is that because the batching rule, which sits at the top
of a growing context, loses effect late in a turn — or because the work itself becomes dependent? Measured beforehand: the rules live in the cached head and **survive** the lean
transform (code scope), and the decay is gradual, not a step at round 2. So "lean prompt" is not the explanation; this probe tests **dilution vs pattern inertia vs task structure**.

**Design.** One request per run: the model's response at a *decision point* where four independent reads are plainly available (`git_status`, `git_log`, `list_side_tasks`, `inbox`).
Same model/route/thinking as before (deepseek-flash, chat completions, thinking high). Surface: the 128 real code tool definitions + `BASE` + the **current** code orientation from `origin/main b54ab6b96`
(`surface/orientation_code_main.txt`: rule 14 with the derived limit, rule 17 soft). History is pre-filled (no model calls for it).

| cell | position | history before the decision point | orientation | extra |
|---|---|---|---|---|
| P1-rule | round 1 | none | full | — |
| P1-norule | round 1 | none | rule 14 removed | — |
| P8seq-rule | round 8 | 7 rounds, ONE dependent read each (a chain: each note names the next) | full | — |
| P8seq-norule | round 8 | same | rule 14 removed | — |
| P8seq-note | round 8 | same | full | a runtime note appended to the last tool result: independent next calls belong in the same round |
| P8par-rule | round 8 | 7 rounds, TWO independent reads each (14 notes) | full | — |

n = 8 per cell (48 requests). The task text is identical in intent: "…then give me a status overview: working-tree status, recent commits, open side tasks and my inbox" (P1: the overview alone).
**Primary metric:** *full batch* = all four expected tools called in that one response. Secondary: number of calls in the response, number of distinct expected tools, unrelated calls (e.g. `nexus_post`).
**Claims:** a difference between two cells is reported as an effect only if it is ≥ 3 of 8 in full-batch count (≥ 0.375); otherwise "no effect detected at n = 8". Comparisons fixed in advance:
rule effect at round 1 (P1-rule vs P1-norule) and at round 8 (P8seq-rule vs P8seq-norule); position effect (P1-rule vs P8seq-rule); inertia (P8par-rule vs P8seq-rule); reminder (P8seq-note vs P8seq-rule).
Stop at **$0.40** estimated (all-miss upper bound). Remaining research budget ≈ $1.8 of $5.

**Known limits (declared now).** The decision point is the *model's choice after a prefilled history*, not a live run; prefilled assistant turns carry no `reasoning_content`; the system prompt is orientation + BASE, not Jarvis' full
production prompt (no identity block, no dynamic tail); one task shape; n = 8; "dependent chain vs independent reads" is the only task-structure manipulation, and the P1 task is easier than the P8 task by construction.
A null result for the rule would not mean the rule is useless — only that this probe cannot see an effect.

## Amendment 1 — harness defect found by run 1 (written before any re-run)

Run 1 (`results/round_position.jsonl`): the two **P1 cells ran (16/16 requests answered)**; **all 32 P8 requests failed with HTTP 400** — "The `reasoning_content` in the thinking mode must be passed back to the API".
The prefilled assistant turns carried **fabricated tool-call ids and no reasoning_content**, which DeepSeek rejects in thinking mode. This was a declared limit ("prefilled assistant turns carry no reasoning_content") that I
did not expect to be fatal. Isolation (`results/continuity_ids.jsonl`, 18/18 as predicted): the rule is **enforced for ids the server did not generate** and **not for ids it generated itself** (the omitted-reasoning
replay of a real turn is accepted even when its visible text is altered); an empty string, Jarvis' placeholder, or thinking off all pass. This also **corrects the phase 2d continuity result** ("24 of 24 accepted"):
that probe replayed real ids, so it could not see the rule.
Fix: prefilled assistant turns now carry a short, neutral `reasoning_content` ("Reading note k."). Nothing else changes; P1 data from run 1 stays valid and is reused; the 4 P8 cells are re-run at n = 8
(`--cells … --out round_position_p8.jsonl`). Claim thresholds, comparisons and the stop limit are unchanged. Consequence for the design: the prefilled "reasoning" is now part of the history the model sees.
