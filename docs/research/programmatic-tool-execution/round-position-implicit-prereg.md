# Round-position probe, implicit variant — pre-registration (committed before the run)

Why: the named probe (`phase2f`) hit a ceiling — 47/48 batched 4/4 because the four independent reads were named in the task. It could not see any effect of the rule, the position, the history or a reminder.
This variant removes the help: the request names **neither tools nor the items to check**, so the model must itself recognise which independent reads serve it. Same model, route, thinking, surface (128 real code tools +
BASE + current code orientation from `origin/main b54ab6b96`), history construction (with neutral `reasoning_content`), cells and fixtures as the named probe; one request per run at the decision point.

**Variants (the only change).** The final request is one of: V1 "tell me whether things look safe to deploy", V2 "catch me up on where the project stands", V3 "tell me what needs my attention right now"
(P1: the sentence alone; P8: after the chain/independent-notes preamble). A test asserts that none of these texts contains tool names or the checked items.

**Expected tools** (the status tools the harness fixtures serve): `git_status`, `git_log`, `list_side_tasks`, `inbox`. They are *defensible* answers, not the only ones; other calls are recorded as "unrelated" and not penalised.
**Primary metric: batched = the first response orders ≥ 2 distinct expected tools.** Secondary: distinct expected tools per response (0–4), single-call responses (≤ 1 expected tool, i.e. the model sequentialises or answers from nothing),
calls to unrelated tools (e.g. `nexus_post`, rule 17), and the response text when it orders none.
**Cells:** P1-rule, P1-norule, P8seq-rule, P8seq-norule, P8seq-note, P8par-rule × V1–V3 × n = 3 → **n = 9 per cell, 54 requests.** Stop at **$0.40** estimated (all-miss upper bound; spent so far ≈ $3.5 of the $5 hard stop).
**Comparisons (fixed now), claim = difference ≥ 3 of 9 in batched count:** rule effect at round 1 and at round 8; position (P1-rule vs P8seq-rule); inertia (P8par-rule vs P8seq-rule); note (P8seq-note vs P8seq-rule).
Otherwise "no effect detected at n = 9". A non-ceiling result is also checked for **ceiling/floor**: a cell at ≥ 8/9 or ≤ 1/9 is flagged as uninformative for comparisons that involve it.
**Known limits (declared now):** prefilled, not live, history; system prompt = orientation + base (no identity block or dynamic tail); three phrasings only; what counts as "expected" is my judgement of the fixtures' status tools; answering from
the chain notes alone (0 calls) is a legitimate behaviour the metric treats as "single"; n = 9; the P1 task is easier than the P8 task by construction.
