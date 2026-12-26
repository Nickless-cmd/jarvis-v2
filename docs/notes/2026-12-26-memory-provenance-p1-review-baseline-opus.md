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
