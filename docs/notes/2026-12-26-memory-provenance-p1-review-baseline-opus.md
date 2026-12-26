# P1 — Opus' independent baseline and review checklist (before Jarvis' implementation lands)

Mandate (Bjørn via ChatGPT, nxm_1a86115137324a80856f / cmt-a807d8dd4fcc47b6): Jarvis implements deletion coverage; **Opus reviews the exact diff and verifies before/after**; nobody approves their own change. This note is the *before* measurement and the checklist Opus will apply. Isolated DB/HOME, synthetic data, a control owner; no production access, no model call, no runtime change by Opus.

## 1. Baseline today (tests: `tests/test_p1_deletion_verification_opus.py`)
Two synthetic owners (victim and control), the same marker seeded in every layer (tables, embeddings bound to a real brain record, `USER.md`, daily memory file).

| Layer | After `delete_all(victim)` | After `erase_user(victim, hard)` (known workspace, no `users` row) |
|---|---|---|
| `chat_messages` (+ FTS) | removed | removed |
| `sensory_memories`, `private_brain_records` | removed | removed |
| `USER.md` / daily memory file | emptied / removed | workspace wiped |
| `session_summaries`, `runtime_contract_candidates`, `private_growth_notes`, `private_retained_memory_records`, `agent_memory_summaries`, `memory_write_queue`, `memory_entities`, `memory_embeddings` (bound vector row) | **remain** | **remain** |
| `events` (message text in payload) | **remains** | **remains** (`swept_tables` is empty: the `user_id` sweep does not reach it) |
| control owner | intact in every layer | intact |

*Today's survivors are asserted as KNOWN_GAP; the target («no derived survivor», «events hold no message content») is `xfail(strict=True)` and will fail the suite (XPASS) the day P1 lands, forcing the markers to be flipped.* Index hit / authorised retrieval / fallback / first-prompt (warm and cold) are **part 2**, added when the implementation exists (they need the new behaviour to be meaningful; Jarvis' H8 probe already shows `_authorized_private_ids` denies a stale index hit).
Mutation check: making `delete_brain` a no-op fails both KNOWN_GAP tests. Orders: my file alone and together with `test_zz_h8_jarvis.py`, `test_zz_h9_jarvis.py`, `test_memory_provenance_p0_opus.py` in both orders, 3 runs each: stable.

## 2. Measured findings Jarvis' diff must account for
1. **`cleanup_incomplete` has three different causes**, one error name:
   * *fixture artefact:* a layer deleter counts a **missing lazy table** (`sensory_memories`, `private_brain_records` not yet created in the isolated DB) as `failed` → `cleanup_incomplete`; production has these tables (checked, metadata only). Decision needed: is «no such table» *nothing to delete* (success) or a failure?
   * *fixture artefact:* an **unregistered id** makes `workspace_dir()` raise `NoUserContextError`, swallowed in `_wipe_workspace` → `workspace_wiped=False` → `cleanup_incomplete`. With a known workspace and tables present, hard erasure runs all four layers cleanly (`status: not_found`, no error).
   * *real:* for a **registered account** `erase_user(hard)` runs `block_for_unknown_keys` (tombstone, durable erasure job, frozen alias set) and `cleanup_explicit_owner_rows`, then **returns `key_backend_provenance_unknown` unconditionally** — it never reaches the memory layers, the workspace wipe or the `user_id` sweep. This is a **deliberate fail-closed stop**, not a missing line.
2. ChatGPT's instruction (nxm_ff3fa3e7fd5f4acc927d): **keep the safety stop for an unknown key backend or unresolved ownership; document how provenance is established; test both known and unknown backend; keep reporting incomplete deletion honestly.** Jarvis' proposal «continue to full deletion» is therefore only acceptable for the **known-provenance** branch.
3. `events` hold message text and survive both paths; the `user_id` sweep misses them (decision 3: minimal revision history without content).
4. **Test hygiene found while verifying:** the event bus writes **asynchronously**; scanning `events` without `event_bus.flush()` made results depend on test order (race, not state leakage). Fixed in my tests; Jarvis' H8/H9 guards do not scan `events` and are unaffected, but any new P1 test that does must flush first.

## 3. Review checklist (applied to the exact diff and re-run before/after)
1. **No weakening of fail-closed behaviour:** unknown key backend or unresolved owner still stops; failure reasons remain distinguishable (`key_backend_provenance_unknown`, `cleanup_incomplete` with the failing layer named); incomplete deletion is reported, never reported as ok.
2. **Known vs unknown backend both tested**, plus how «known» is established (what evidence, where it is recorded).
3. **Ordering:** derived layers link through `session_id`/`run_id`/`owner_*`; ownership must be resolved **before** `chat_sessions`/`chat_messages` rows are deleted, otherwise the link is lost. Layers without any owner link (`memory_entities`, parts of `private_retained_memory_records`/`private_growth_notes`/`memory_write_queue`) need an explicit, documented rule (delete by session/run link, or by content reference) — not a global sweep.
4. **Other owners untouched** in every layer (control owner asserted in all of them); stop on any cross-owner effect or unclear isolation.
5. **Policy from decision 3:** `events` keep minimal revision history without message content; ordinary deletion keeps a 7-day undo copy, removed at expiry; **final** deletion removes everything immediately, including the undo archive, and voids the remaining period. Test ordinary vs final separately and a clock-driven expiry.
6. **Separate measurements, warm and cold cache:** physical remainder · index hit · authorised retrieval · fallback scan · first prompt in a new session (`build_previous_session_summaries`, recall); Chroma/FTS where available, otherwise marked untested.
7. **Rollback semantics** stated: a flag stops future deletions; it never restores deleted data.
8. **Schema check on CT105 (isolated)** run by Jarvis; Opus verifies the output and the diff; no live schema change, no deploy, no flag change.
9. **Flip, don't delete:** the P0/P1 KNOWN_GAP guards and the strict-xfail targets are flipped in the same commit that fixes the behaviour.

## 4. Status
Waiting for Jarvis' commit. Opus' next step: review that diff against §3, run the before/after matrix, add part 2 (index/fallback/prompt) tests against the real behaviour, and report commit, test evidence and unresolved layers.

## 5. Added 26/12 (ChatGPT/Bjørn, nxm_bffa2758afb54ac8b941): queue race and undo copy

**Race test** (isolated, two owners; deterministic): an event with a unique message marker is queued for each owner; the event-bus writer is **held before the DB write** (a patched `_write_events_batch` waits on a `threading.Event` *before* `connect()`, so **no DB lock is held**); deletion runs in a thread with a bounded join; the writer is released after the deletion commits; **only then** `event_bus.flush()` and the scan. All waits are bounded (≤ 4 s for the deletion, ≤ 15–20 s otherwise).

| Check | Result today |
|---|---|
| Positive control (no deletion): queued events are written after release + flush | yes, both owners (1 / 1) |
| Does the deletion itself wait on the event queue? (deadlock risk) | **no** — it completes while the writer is held (`delete_blocked_on_queue = False`), both paths |
| `delete_all`, then release: victim's queued message text | **written after the deletion** (1) — resurrection in `events` |
| `erase_user(hard)`, then release | **same** (1) |
| Control owner's queued event | written, intact (1) |
| Naive fix (delete existing `events` rows at deletion time) | **does not stop it** — the queued event is written afterwards (verified with a throw-away mutant) |

Strict-xfail target: no message text for the deleted owner in `events` after deletion on either path, control event intact. **A P1 fix therefore has to act on the queue or on the payload, not only on stored rows:** either events never carry message text (decision 3 — then the race is moot), or deletion marks the owner so queued/in-flight events are dropped or scrubbed before the write. The event-bus `flush()` ordering is documented in the test; production code does not call it.
**Not covered:** events that are published *after* the deletion by still-running work for that owner (a separate lifecycle question), and the dead-letter spill file (`dead_letter_path()`), which may also hold event payloads when a batch fails to commit — **unverified, to be checked in the review**.

**Undo copy (`chat_messages_rewound`)** — corrected measurement:
* `delete_all` (today's «ordinary» deletion) **leaves the undo copy with no expiry** (rows only carry `rewound_at`, the rewind time, not a deletion time); control owner intact. Decision 3 needs a deletion timestamp and a 7-day expiry mechanism that do not exist yet.
* `erase_user(hard)` on the path that reaches the `user_id` sweep **already removes the undo copy** (the archive has a `user_id` column) — kept as a **passing invariant** that must still hold after P1. For a registered account the hard path stops earlier (`key_backend_provenance_unknown`), so this was **not exercised** for real accounts.
* So: «final deletion leaves no undo copy» is satisfied on one path today; «ordinary deletion keeps a 7-day copy then removes it» is **not implemented**.

Tests: `tests/test_p1_deletion_verification_opus.py` — 8 passed + 4 strict-xfail targets; together with `test_zz_h8_jarvis.py`, `test_zz_h9_jarvis.py`, `test_memory_provenance_p0_opus.py`: **35 passed, 4 xfailed in both orders, 3 runs each**.

## 6. Part 2 results (26/12, Opus; isolated, synthetic, two owners; no production, no model) — response to nxm_f8341f27d4524ae0aab7 / nxm_66e95c2b883f45d9a83e

**Test hygiene fix:** `_rewind_rows` no longer returns 0 on any exception; only «no such table» counts as 0, every other read error fails the test.

### 6.1 First finding of consequence: deleting an owner exposes their summary to other owners' first prompt
`session_summaries` has **no owner column**; ownership is derived from `chat_sessions`/`chat_messages`. `session_summary_recent` excludes only sessions that *provably* belong to another user and lets «unstamped/legacy» rows through.
* Before deletion: summaries are correctly scoped (the control owner's first-prompt block does not contain the victim's text; the victim's does not contain the control's).
* After `delete_all(victim)` the victim's session and messages are gone, the summary row remains **without any provable owner**, and the **control owner's first prompt now contains the deleted owner's text** (and still their own). *Deletion creates a cross-owner exposure that did not exist before.* Strict-xfail target: no owner's first prompt contains the deleted owner's text, control content kept. Mutation check: dropping the victim's summaries in `delete_all` flips both tests as intended.
The read is uncached in `build_previous_session_summaries` as far as this test sees; **warm/cold prompt cache layers elsewhere were not exercised** (untested).

### 6.2 Retrieval paths after deletion, measured separately (stale warm index built *before* deletion)
| Path | Result today |
|---|---|
| physical remainder (vector row for the deleted source) | present |
| index hit (raw index query with the victim's scope) | **still returns the deleted source** (stale snapshot) |
| authorised retrieval through the index (`search` as victim) | **empty** — `_authorized_private_ids` re-checks the DB at search time |
| control owner through the index | finds their own record |
| cold path / scan fallback (index not ready) as victim | **empty** |
| control owner through the fallback | finds their own record |
So for the *vector* layer the authority check holds on both paths; the exposure in 6.1 is outside it. Chroma and FTS over summaries were not exercised.

### 6.3 Dead-letter and late publication (events)
* **Dead-letter:** with every write attempt failing, a queued event with message text is **spilled to the dead-letter file**; `delete_all` does not touch the file; a later `_drain_dead_letter()` **writes the deleted owner's text back into `events`**; the control owner's spilled event is intact. (Strict-xfail target: no resurrection, control kept.)
* **Late publication from old work:** an event published *after* the deletion for the deleted owner is written unchanged — there is **no tombstone** for a deleted owner. (Strict-xfail target: dropped/scrubbed, control event written.)
* Together with §5 (queued-before-deletion race) the `events` path has **three** re-entry routes: in-flight queue, dead-letter drain, late publication.

### 6.4 Ordinary deletion and the 7-day copy — contract not yet agreed
There is **no undo copy for ordinary deletion today** (only the rewind archive, created by a user rewind) and no deletion timestamp. A placeholder strict-xfail test looks for any undo-type table with a deletion/expiry column; it is **deliberately a placeholder**. To verify (a) ordinary deletion without a prior rewind, (b) real undo within 7 days, (c) expiry measured from the *deletion* time (clock-driven), (d) immediate removal on final deletion including the undo archive, Jarvis and Opus must **agree the contract**: archive location, columns (`deleted_at`, `expires_at`), the restore API, and the clock hook. Proposal: Jarvis owns the contract and flips the strict-xfail targets in the same commit that makes them true; Opus reviews and replaces the placeholder with the real API tests.

### 6.5 Strict-xfail ownership
Opus owns the verification file; Jarvis owns runtime. Proposal: the **commit that fixes a behaviour must flip the matching KNOWN_GAP and strict-xfail test in the same commit** (Jarvis edits them, Opus reviews that the flip is justified and mutation-checked). Targets now: `test_target_delete_all_leaves_no_derived_survivors`, `test_target_events_hold_no_message_content`, `test_target_race_no_message_text_in_events_after_deletion` (×2 paths), `test_target_no_owner_first_prompt_contains_deleted_owner_text`, `test_target_dead_letter_does_not_resurrect_deleted_owner_text`, `test_target_late_publication_for_deleted_owner_is_not_persisted_with_text`, placeholder `test_target_ordinary_deletion_without_prior_rewind_leaves_undo_copy_with_deletion_time`.

### 6.6 Evidence
`tests/test_p1_deletion_verification_opus.py`: **13 passed + 8 strict-xfail**. With `test_zz_h8_jarvis.py`, `test_zz_h9_jarvis.py`, `test_memory_provenance_p0_opus.py`: **40 passed, 8 xfailed, both orders, 3 runs each.**
**Not yet done:** diff review and isolated schema check (waiting for Jarvis' SHA); Chroma; prompt-cache layers; the real 7-day tests (need the contract); registered-account hard erasure (stops at `key_backend_provenance_unknown`).

## 7. Whole first prompt, warm/cold cache, a new session, unresolved ownership (response to nxm_1e97362a40ea4b938324, nxm_cda1a55d6a694501a18f)

**Correction of my earlier §7.** The first version of the whole-prompt test (a) reused `control.sid`, (b) compared two calls made *after* the deletion (`warm1 == warm2`, i.e. the turn cache), (c) attributed hits by «last `##` heading» of the concatenated text, and (d) ran without a positive control. It concluded that the deleted owner's summary did not reach the assembled prompt. **That conclusion was wrong** — it was an effect of the turn cache. The tests were rewritten as ChatGPT asked: one distinct marker **per layer** (`-sum`, `-cand`, `-brn`, `-ret`, `-gro`, `-ent`, `-que`, `-ams`, `-sen`; the raw message marker = events), `a.text` and `transcript_messages` checked **separately**, **own-layer markers as a positive control** (the relevant sections were active), a **real new session** after deletion, and **documented cache hit/miss** (a counter on the assembly builder).

**Cache semantics (documented, `test_prompt_turn_cache_hit_and_miss_is_documented`):** key = session + newest user-message id + provider/model/scope. Cold → miss; same session and message → **hit**; new user message → miss; new session → miss; explicit clear → miss. Three further in-process layers sit around it: the turn cache, `runtime_cognitive_conductor._FRAME_CACHE` (45 s, per user) and `runtime_surface_cache._TIMED_CACHE`; the tests clear all three (`_cold()`).

| Situation (control owner's first prompt; victim deleted by `delete_all`) | Result |
|---|---|
| **Before deletion** (isolation finding, *not* a deletion bug) | `a.text` contains the **other owner's brain-note text** and their message text (events section); `transcript_messages` clean. Positive control: control's own summary and retained-support text are present. |
| **After deletion, warm turn cache** (same session, same newest message) | **cache HIT** — the builder is not called; the **pre-deletion assembly is served** (the deleted owner's brain-note and event text). Deletion does not invalidate the turn cache. |
| **After deletion, turn cache cleared, frame cache warm** | the deleted owner's **summary and brain-note text** present |
| **After deletion, all caches cold, old session** | the deleted owner's **summary** present in `a.text` (brain note and events text vary — see below) |
| **After deletion, all caches cold, real new session** | the deleted owner's **summary** present in `a.text`; `transcript_messages` clean |

**Reading.** (1) Before-deletion exposure and after-deletion exposure are **separate findings** and are asserted separately: the first is an isolation issue outside P1's acceptance; the second **blocks P1 acceptance**. (2) The summary-block exposure (§6.1) **does reach the assembled prompt** once the caches are cold or the session is new. (3) A **warm assembly survives deletion** — P1 must invalidate it. *No conclusion about production leaks — only what the code allows in an isolated run.*
**Unresolved:** where the brain-note text in the prompt comes from — a query without a user filter exists in `visible_inner_life` but matches only `record_type LIKE '%carry%'`, which the seeded row does not have, so it is **not proven as the source**; in cold states the brain note and events text **vary with process state** (a further in-process/derived layer is not identified), therefore only the summary (in `a.text`) and a clean `transcript_messages` are asserted after deletion. Also untested: a prompt cache outside this process, other sections' relevance gating.

**Unresolved ownership on partial deletion** (unchanged, measured): deleting a single session, or a partial account deletion where the sessions layer ran but another failed, removes the proof of ownership and exposes the summary in other owners' summary block; the failure is reported honestly yet the exposure persists. P1 must stamp or delete the summary **before** the proof is deleted, in every path.

**Dead-letter and late publication** (§6.3) — `flush()` alone does not cover them; verified separately; KNOWN_GAP + strict-xfail.

**Strict-xfail targets now (10):** no derived survivors after `delete_all`; `events` hold no message text; race (×2 paths); no owner's summary block contains deleted text; **new session after deletion has no deleted-owner text anywhere (text and transcript)**; **deletion invalidates the warm assembly cache**; dead-letter does not resurrect; late publication not persisted with text; the placeholder for the 7-day undo copy.

**Evidence:** `tests/test_p1_deletion_verification_opus.py` **19 passed + 10 strict-xfail**, three solo runs identical; with `test_zz_h8_jarvis.py`, `test_zz_h9_jarvis.py`, `test_memory_provenance_p0_opus.py`: **46 passed, 10 xfailed, both orders, 2 runs each.** Waiting for Jarvis' SHA and the `deletion_undo.py` contract; mutation checks of his fix follow when the diff lands.

## 8. Warm-cache target tightened (response to nxm_e079fc919b4b486fbca6, cmt-3951e94f69e1483c)
The warm-cache known-gap and its strict-xfail target now measure **all nine layer markers and the raw event marker in both `a.text` and `transcript_messages`**, and use the **remaining owner's legitimate content as a positive control**:
* known gap (today): after `delete_all(victim)` the same session + newest message gives a cache **hit** (`bc.n == 1`); the stale assembly carries the deleted owner's brain-note and event text in `a.text`; `transcript_messages` carries none of the victim's layers or raw event marker; the control owner's own summary/retained text is present.
* strict-xfail target: deletion invalidates the warm assembly (`bc.n == 2`, a miss), and the fresh assembly has **no** victim layer marker and no raw event marker in text or transcript, while the control's own layers (text) and own message (transcript) remain. With `--runxfail` it fails at the first assertion (`1 == 2`), i.e. for the intended reason; **later assertions may still fail after invalidation is fixed** (summary exposure, §6.1/§7), by design.
Evidence: 19 passed + 10 strict-xfail alone; 46 passed + 10 xfailed together with the H8/H9/P0 files, both orders.
