# Round-position probe, repository-anchored variant (v3) — pre-registration (committed before the run)

Why: the implicit probe (v2) was informative at round 1 but at **floor** at round 8 (0/9 in every cell): after the notes chain the model read "safe to deploy / where the project stands" as being about the notes, ran one `bash` call and never touched the status
tools — an interpretation shift my metric could not separate from lost batching; and call arguments were not stored, so batching *inside* a `bash` script was invisible. v3 fixes both.

**Change 1 — anchor.** The request is tied to the repository: R1 "tell me whether the repository is safe to deploy", R2 "catch me up on where the repository stands", R3 "tell me what needs my attention in the repository". It still names no tool and no item
(a test bans git/status/commit/branch/diff/log/side-task/inbox/overview). **Change 2 — measurement.** Call arguments are stored. **Repository-state sources** = {status, log, diff}; a source counts if the response orders the tool (`git_status`, `git_log`, `git_diff`)
**or** a shell command (`bash`, `operator_bash`, …) whose text runs `git status` / `git log` / `git diff`. Everything else (model, route, thinking, surface = 128 code tools + BASE + current code orientation from `origin/main b54ab6b96`, cells, prefilled history with neutral reasoning,
fixtures) is unchanged.
**Primary metric: batched = the first response orders ≥ 2 distinct repository-state sources** (in any mix of tools and shell scripts). Secondary: distinct sources (0–3), whether sources arrive via tools, via a single shell script, or both; responses ordering none and what they did instead; unrelated calls.
**Cells:** the six cells × R1–R3 × n = 3 → **n = 9 per cell, 54 requests.** Stop at **$0.40** estimated (all-miss upper bound; spent ≈ $3.8 of the $5 hard stop).
**Comparisons and thresholds (fixed now):** rule at round 1; rule at round 8; position (P1-rule vs P8seq-rule); inertia (P8par-rule vs P8seq-rule); runtime note (P8seq-note vs P8seq-rule). Claim = difference ≥ 3 of 9 in batched count; otherwise "no effect detected at n = 9". Cells at ≥ 8/9 (ceiling) or ≤ 1/9 (floor) are flagged;
comparisons that involve a flagged cell are **not claimed**. **If the P8 cells again sit at the floor, the position question is reported as unanswerable by this design.**
**Known limits (declared now):** prefilled history; orientation + base only; "repository" anchoring may still compete with the notes context; whether {status, log, diff} is the right "expected" set is my judgement; a shell script that batches *other* checks (not git) is not counted; three phrasings; n = 9.
