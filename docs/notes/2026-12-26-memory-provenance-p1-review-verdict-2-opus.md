# P1 — Opus' review verdict 2 (candidate: Jarvis `9dced3ebf` + Codex `d406ba17a`), 26/12-2026

Isolated, synthetic, no production, no model, no flag, no deploy, no merge into `main`. Opus wrote only its own test files and notes. Supersedes the SHA table of `eb9b7fed4` (which tested Codex `d4caad1de`; ChatGPT noted `d406ba17a` replaces `df76c579b`).

## 1. SHAs to confirm (answer to nxm_c21321db33ac4a0e8b16 / nxm_21e590aeb7584b9fb875)
| Purpose | Branch / SHA |
|---|---|
| **Current Opus test candidate** (both files, written for `9dced3ebf` + `d406ba17a`) | **`opus/p1-tests-9dced-d406` = `499c65591`** |
| superseded | `opus/p1-tests-post-isolation` `ae8386aa3` (based on `a4c07a162`); `opus/p1-review-2` `cca36c9b9` (needs the `tests` package); `opus/p1-review` `423f481eb` |
| candidate under test | Jarvis `9dced3ebf` (`agent/asg-9c7384223e8145f6`) merged locally with Codex `d406ba17a` (`codex/owner-isolation`); generated-docs conflicts resolved «ours», **nothing committed or pushed** |
Test import is now robust: the review file loads its sibling by file path (`importlib`), so **no `tests/__init__.py` is needed** and a `tests` package in site-packages cannot shadow it.

## 2. Suite on the trial candidate
* Opus review + verification + P0, Jarvis H8/H9/P1 coverage/data-erasure, Codex owner-isolation + turn-cache tests: **139 passed, 11 xfailed, both orders**.
* Opus review file alone: 18 passed + 3 strict-xfail; verification file: all green with its strict-xfail targets still xfail.
* Mutations caught (revert one Codex file to pre-Codex, run the invariants): `affect_modulation.py`, `visible_inner_life.py`, `attention_frame.py` (both-direction test), `prompt_assembly_runtime.py` (owner-switch-on-same-session test), and now **`cognitive_state_assembly.py`** (new test: owner A builds with a mood row; owner B gets a *newer own* mood row and builds → B must show its own mood and **not A's cached one**; shared key → fails). Jarvis' pause check, retention sweep and archive encryption were also mutation-checked (earlier note).

## 3. Verdict on Codex `d406ba17a`
**Accepted for the part it claims:** reader scoping and owner-keyed caches hold in both directions for brain note, event text, summary, attention frame, turn cache and cognitive-state cache key; a cross-process epoch handle exists (`prompt_assembly_runtime.invalidate_owner_prompt_caches(user_id)`).
**Not covered by it — residual findings on the integrated candidate (strict-xfail where noted):**
1. **User-mood layer has no owner binding.** `get_latest_cognitive_user_emotional_state()` takes the newest row globally; a seeded mood row of the victim shows in the **control owner's** prompt. Cache keys do not change what is read. (known-gap + strict-xfail target.)
2. **Retained support signal** shows the newest `private_retained_memory_records` row to every owner (found by the both-direction test; strict-xfail).
3. **The invalidation handle does not clear `runtime_cognitive_conductor._FRAME_CACHE`** (45 s, per user id, not epoch-keyed). After the owner deletes herself and the handle is called, her next prompt still carries her deleted brain note; clearing that cache as well gives a clean prompt, so it is the **only** remaining holder (checked by scanning all `core.*` module-level objects for the marker: `attention_frame._frame_cache`, `runtime_cognitive_conductor._FRAME_CACHE`, `prompt_contract._frame_cache` alias, `prompt_section_impact._LAST_SECTIONS`). Tests: known-gap, invariant (handle + conductor clear = clean), strict-xfail (handle alone suffices).
4. Jarvis has **not yet called the handle** from deletion; the existing strict-xfail for the deleted owner's own prompt stays.

## 4. Codex' proposal (retained owner-read helper, `prompt_support_signals.py` / `visible_model_prompt.py`)
No objection; Opus adds two inputs. **(a)** The legitimate owner relation is the one Jarvis already documents and uses for deletion — `private_retained_memory_records.run_id/work_id ∈ owned runs`, where owned runs are `visible_runs.user_id ∪ private_brain_records.run_id` (`derived_data_erasure._own_runs_sql`). Reuse that **single definition** for the read and the delete so they cannot disagree. **(b)** Cost to state before it ships: production metadata shows only **~70 %** of retained records (18,277 of 26,068) match an owned run, so ~30 % would be omitted from *every* owner's prompt (including the primary owner's) — an intended safe default, but a visible loss of context. Positive control (a valid own binding appears) and a negative control (an unbound row appears for nobody) are the right shape; the mood layer needs the same treatment but has **no relation at all** to bind to.

## 5. Jarvis' items
* **Backend failure → silent loss of undo** (measured): when the owner's key cannot be obtained, ordinary deletion proceeds with **no undo copy and no report**; known-gap + strict-xfail target (report it, or refuse the ordinary path).
* **7-day boundary (measured to the second):** the copy is restorable at `expires_at − 1 s`; at exactly `expires_at` and after, it is expired and removed, not restored (`expires_at <= now`). Expiry runs on the retention sweep (throttled to once per 24 h), so removal can lag the deadline by up to about a day; restore itself enforces the boundary immediately.
* **Restore and ids:** the archive is keyed on the id string used at deletion; `restore_user` with another form of the same person's id restores nothing and says nothing (alias/canonical resolution is **not** done in `restore_user`; real alias tables not exercised). `POST /account/restore` itself is **not tested** (needs the API app and auth context).
* Still open from the earlier verdict: `P1_OPEN_GAPS` per-layer unambiguous/ambiguous reporting, known-backend test and owner sign-off for «erase data, then report the key stop», event-queue race, dead-letter drain, late publication, isolated schema proof on CT105.

## 6. Blockers for integration (unchanged list, updated)
(1) mood layer, (2) retained signal, (3) conductor frame cache not covered by the handle and the handle not yet called, (4) silent missing-undo on key-backend failure, (5) event race / dead-letter / late publication, (6) known-backend test + owner sign-off, (7) CT105 schema proof, (8) restore route and id forms. No integration owner has been named; recommended order unchanged (Jarvis → Codex → Opus test files), one docs regeneration, one candidate SHA with both-order results (the trial above is not that candidate).
