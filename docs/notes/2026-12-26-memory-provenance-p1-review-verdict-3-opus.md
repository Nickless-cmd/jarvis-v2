# P1 — Opus' review verdict 3 on Codex' integration candidate `cfba5a695` (= Jarvis `bb4db3cba` + Codex `91f66a86e`), 26/12-2026

Isolated, synthetic, **no production reading**, no model, no flag, no deploy, no merge to `main`. Opus changed only its own test files and notes. Codex is the integration owner (`codex/p1-owner-candidate`); Jarvis wires the invalidation handle.

## 1. Test SHA to use
**`opus/p1-tests-cfba5a695` = `d3db3e97f`** (two files: `tests/test_p1_deletion_verification_opus.py`, `tests/test_p1_deletion_review_opus.py`), based exactly on `cfba5a695`. It supersedes `499c65591` and everything older. No `tests/__init__.py` needed (the review file loads its sibling by path).

## 2. Result on exactly `cfba5a695`
* **147 passed, 10 xfailed, both orders** (my two files + P0 guards, Jarvis H8/H9/P1 coverage/data-erasure, Codex owner-isolation, turn-cache, retained-owner-reader, prompt-support-signals, visible-model-prompt).
* The six failures Codex reported with the older Opus SHAs are resolved in the new files: four were **my fixture's fault** (retained rows carried `run_id = session id` and a non-empty `work_id`, which do not prove an owner under the new reader — the reader correctly omitted them); one was an obsolete known-gap that P1 closes; one was a strict-xfail that now XPASSes (retained cross-leak closed).
* **Fixture corrected and extended:** retained/growth rows now carry the owner proof the code documents (`private_brain_records.run_id`, `work_id` empty); a **negative control** — the *newest* retained row with no proven owner — must show for nobody; edges are seeded in **the producer's real form** (`evidence` = free label `memory.md::<heading>`, owner in `owner_user_id`). My earlier «linked» test seeded `evidence = record_id`, a shape the producer never writes, and was green on a dead path — the same mistake Jarvis found in his own test (`f198a7b29`).

## 3. Verdict on Codex `91f66a86e` (retained support scoped to a proven run owner)
**Accepted.** Verified both directions, own proven row shown (positive control), newest unproven row shown to nobody (negative control), both prompt paths (Codex' own test) and `a.text`/`transcript_messages` separately. **Mutation:** reverting `prompt_support_signals.py` and `visible_model_prompt.py` to the pre-fix versions → my invariant fails; restored → passes.
Note the reader's rule is stricter than Jarvis' deleter (see §5).

## 4. Restore route, key failure, ids (actual route, real token middleware, synthetic registered users)
| Check | Result |
|---|---|
| `DELETE /account/data/all` → `POST /account/restore` by the owner | 200; base layers back; archive consumed |
| restore without a token | rejected (401/403) |
| another registered user calls restore | 200 but `restored = {}`; the owner's archive untouched |
| key backend down at restore | **5xx**, nothing restored, **archive kept**; retry with the key back succeeds |
| mutation (route restores for a fixed id) | both route tests fail |
| canonical vs external id forms | **still not tested with real alias tables**; `restore_user` finds only archives stored under the same id string (measured earlier); the route takes the id from the session context in both delete and restore, so a mismatch arises only if the two requests authenticate under different id forms |
Doc defect: the delete route's docstring still says «Uigenkaldeligt» — wrong after P1; any client confirmation text should be checked.

## 5. Coverage percentages — reconciling denominators and rules (no production read)
The numbers quoted so far are **not comparable** and should not be cited side by side:
| Figure | Layer | Rule used | Denominator |
|---|---|---|---|
| ~70 % (Opus, earlier metadata count) | retained | `run_id` equals a brain record's non-empty `run_id` | all retained rows |
| ~52 % (Opus) | write queue | `payload.user_id` present | all queue rows |
| «0 of 18,569 edges match» (Jarvis `f198a7b29`) | graph edges | old rule `evidence IN (record_id/run_id/session_id)` | all edges |
| 3 differing rules in code | retained | **reader** (Codex): `run_id != ''` ∧ `work_id ∈ {'', 'visible-work:'‖run_id}` ∧ exactly **one** distinct owner over `visible_runs ∪ brain` for that run · **deleter** (Jarvis `_own_runs_sql`): `run_id` **or `work_id`** ∈ owned runs, no uniqueness test · **Opus' 70 %**: brain only, no work_id check, no uniqueness |
**Design issue found by reading both predicates:** the deleter treats `work_id` as an independent owner link and has no «exactly one owner» requirement; the reader forbids both. The deleter can therefore delete rows the reader would never show (and, in an ambiguous run, rows another owner could also claim). **One shared predicate should serve read and delete** — the reader's (stricter, safe) rule is the natural choice, which will lower deletion coverage; the trade-off should be a decision, not an accident.
**To compare like with like** the owner of the production DB can run one read-only count with a single rule per layer and the same denominator (rows in the table): `retained`: total / attributable-by-reader-rule / attributable-by-deleter-rule / differing; `queue`: total / `payload.user_id` present; `edges`: total / `owner_user_id <> ''` / legacy label form. **Opus has not run it** (no production reading under this mandate); a draft query is deliberately left out of the repo to avoid being executed unreviewed — available on request.

## 6. Residual findings on the candidate (xfail targets = the 10)
Still strict-xfail: events content; event-queue race (both paths); dead-letter drain; late publication; derived survivors in unlinked fixture rows; user-mood layer (no owner binding); deleted owner's own warm prompt (handle not yet called) ; conductor frame cache not covered by the handle; silent missing-undo on key-backend failure. These are the same blockers as verdict 2 minus **retained**, which is now closed, plus the confirmed one-predicate issue in §5.
**Not verified by Opus:** the isolated schema proof on CT105, Chroma/FTS-over-summaries, out-of-process caches, `POST /account/restore` through the real client, owner sign-off for «erase data, then report the key stop».

## 7. Verdict
`cfba5a695` is **a sound base but not yet acceptable for integration**: (1) mood layer, (2) Jarvis' deletion must call `invalidate_owner_prompt_caches` **and** the conductor frame cache must be covered by the handle, (3) event race / dead-letter / late publication, (4) silent missing-undo on key failure, (5) one shared owner predicate for retained read and delete (§5), (6) CT105 schema proof, (7) known-backend test and owner sign-off. Opus re-runs both orders on the next SHA; the test SHA to rebase on is the one in §1.
