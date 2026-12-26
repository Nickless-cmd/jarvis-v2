# P1 — Opus' review verdict on exact SHAs (26/12-2026, task side-a16492167e)

Scope: isolated, synthetic, no production, no model, no flag, no deploy, no merge of others' branches into `main`. Nothing here is an implementation by Opus. Opus could not send in Nexus; this note is the report. File/SHA hand-over rules from cmt-e744e4e4ba714a2b were followed: Opus edited **only** its own test files and notes, in separate worktrees.

## 1. SHAs reviewed and test branches
| Item | SHA / branch |
|---|---|
| Jarvis P1 (first review) | `612aac6d6` → note `4fb1a7fb3` |
| Jarvis P1 (flips of Opus tests) | `a4c07a162` (`agent/asg-9c7384223e8145f6`) |
| Jarvis P1 (fixes for 4 review findings) | **`9dced3ebf`** (same branch) |
| Codex owner isolation | **`d4caad1de`** (`codex/owner-isolation`, base `b8896927f`) |
| Opus review tests vs `612aac6d6` | `opus/p1-review` `423f481eb` |
| **Opus review tests vs `9dced3ebf`** | **`opus/p1-review-2` `cca36c9b9`** (12 passed + 1 strict xfail) |
| **Opus verification file revised for «after Codex»** | **`opus/p1-tests-post-isolation` `ae8386aa3`** (needs `d4caad1de` underneath; written against `a4c07a162`) |

## 2. Verdict on Jarvis' `9dced3ebf` (the four earlier findings)
| Earlier finding | Fix | Verified |
|---|---|---|
| 1 pause flag didn't stop hard erasure | `erase_user` checks the flag **first**; returns `deletion_paused` | yes: nothing deleted, account not tombstoned; positive control deletes without the flag; **mutation (check removed) → test fails** |
| 2 expiry not scheduled | `run_retention_sweep` now calls `purge_expired` (heartbeat calls the sweep) | yes: an expired copy is removed, a fresh one and the other owner's copies stay; **mutation (no purge) → fails**. Precision: the sweep is self-throttled to **once per 24 h**, so a copy can outlive its 7 days by up to ~1 day plus heartbeat delay |
| 3 plaintext archive | payload `enc:v1:` AES-GCM with the owner's key | yes: marker not in clear, owner key opens it, another owner's key cannot; **mutation (plaintext) → fails** |
| 4 restore unreachable | `POST /account/restore`, self-scoped | **route not exercised by Opus** (needs the API app + auth context); restore logic itself is covered. Open: delete under one id (e.g. Discord) and restore under the canonical id would find nothing — not tested |
New observations on this commit: **(a)** if the owner's key cannot be obtained, `archive()` stores *nothing* and ordinary deletion still proceeds irreversibly with **no report** that the 7-day copy does not exist (known gap + strict-xfail target `test_target_ordinary_deletion_without_undo_copy_reports_it_honestly`). **(b)** `get_user_key()` *creates* a key when none exists, so `restore_user`/`encryption_key` for an unknown id has a write side effect (benign, but a read-looking call creates state).

## 3. Still open on `9dced3ebf`
* **P1_OPEN_GAPS** (`memory_entities`, `memory_write_queue`, `private_growth_notes`, `private_retained_memory_records`): rows **with** a documented owner relation are removed (verified with linked seeding); rows without one stay by design. Coverage in production (metadata): queue 52 %, retained 70 % attributable. The unambiguous-vs-ambiguous per-layer reporting Jarvis announced is **not yet implemented**; the name «open gap» in the test file is misleading — in my fixture the rows are unlinked.
* **Known-backend test missing**; only the unknown-backend branch is tested. How «known» is established is still undocumented. The semantic change (data erased, then `key_backend_provenance_unknown` reported) needs the owner's sign-off.
* **Strict-xfail, still unaddressed (7):** events content, event-queue race ×2 paths, deleted owner's *own* warm prompt after deletion (see §4), dead-letter drain, late publication, delete-all derived survivors for unlinked rows.
* Isolated **schema proof on CT105**: not seen. Note: `deletion_undo_archive` is created lazily.

## 4. Codex `d4caad1de` against Opus' tests; the three failures ChatGPT asked about
Reproduced in separate worktrees. Combined (Jarvis `a4c07a162` + Codex + Opus review `423f481eb`): **3 failures, all in `tests/test_p1_deletion_verification_opus.py`, all stale KNOWN_GAP expectations**:
| Test | Actual assertion that failed | Verdict |
|---|---|---|
| `test_known_gap_p1_isolation_finding_before_deletion_…` | expected the other owner's brain note + event text in the control prompt (`foreign['text'] == ['brn']`); now `[]` | **obsolete — Codex closed the pre-deletion leak** (readers `visible_inner_life`, `affect_modulation`; `attention_frame` cache; turn-cache key) |
| `test_known_gap_after_deletion_warm_cache_serves_the_stale_pre_deletion_assembly` | expected a cache hit carrying the victim's content in the control prompt; the control assembly no longer contains it | **obsolete for the control**; the cache-hit semantics still hold, but the hazard moved to the **deleted owner's own** prompt |
| `test_known_gap_after_deletion_frame_cache_keeps_…` | expected `['brn','sum']`-style content in the control prompt in three cache states | **obsolete** (after P1's summary deletion plus Codex' scoping the control prompt is clean in all three) |
**With vs without Codex (same Jarvis P1 + Opus tests):** without: 113 passed, 9 xfailed (both orders, on `a4c07a162`); with Codex (trial merge, local, generated-docs conflicts resolved «ours», nothing committed or pushed): the same suite plus Codex' tests, **126 passed, 9 xfailed, both orders** once the three stale expectations are revised (`opus/p1-tests-post-isolation`).
**Mutation test before flipping** (revert each Codex file to the pre-Codex version, one at a time, run the revised invariants):
| Reverted file | Caught by |
|---|---|
| `affect_modulation.py` | before-deletion isolation invariant + warm-hit invariant |
| `visible_inner_life.py` | three invariants |
| `prompt_sections/attention_frame.py` | new «owner A warm build → owner B, both directions» invariant and the owner-switch invariant |
| `prompt_assembly_runtime.py` (turn-cache key) | new owner-switch-on-same-session invariant (cache miss expected) |
| `cognitive_state_assembly.py` | **not caught** — its mood/mental-model data is not seeded in my fixture (Codex' tests may cover it; Opus has **not** verified) |
Both owner directions, own content as positive control, and `a.text` / `transcript_messages` separately are now in the revised file.

**New finding on the integrated candidate (both-direction test):** in the direction *control → victim*, the victim's prompt shows the **control owner's retained text** («Retained memory support signal» shows the *newest* `private_retained_memory_records` row to every owner; the layer has no owner column). The first direction hid it because the control's row happened to be the newest. Strict-xfail `test_target_retained_support_signal_does_not_show_another_owners_retained_text`. Owner: Codex (reader) with Jarvis (the layer's owner link by `run_id`).
**Direct cache invalidation at deletion** (ChatGPT asked to measure it even when isolation removes the leak): strict-xfail `test_target_deleted_owners_own_prompt_after_deletion_has_no_deleted_layer_content` — after the owner deletes *herself*, her next first prompt (new session, only the turn cache cleared) still carries her deleted brain note from an owner-keyed cache (attention-frame 180 s etc.); P1 has no invalidation hook for those caches. Jarvis asked Codex for the handle name (nxm_c11c840006114202990b); not answered in the messages I can see.

## 5. Suites
* Jarvis `a4c07a162` + Opus review `423f481eb`: **113 passed, 9 xfailed**, both orders.
* Trial integration (`a4c07a162` + `d4caad1de`) + Opus review + revised verification file: **126 passed, 9 xfailed**, both orders. Codex' own run (41 passed, 9 xfailed, 3 failed) matches the three stale expectations above. Codex needed a temporary `tests/__init__.py` because `tests.test_p1_deletion_verification_opus` resolves to a site-packages `tests`; Opus' review tests import that module — **should be made robust (relative import / conftest helper) before integration**.
* `9dced3ebf` + `opus/p1-review-2`: **12 passed, 1 xfailed**; Jarvis' 24 coverage tests pass.

## 6. Verdict
* **Not yet acceptable for integration**, blockers: (1) retained-signal cross-owner leak (new); (2) cache invalidation for the deleted owner's own prompt; (3) event-queue race, dead-letter drain and late publication (unchanged strict-xfail); (4) silent missing-undo when the key backend fails; (5) known-backend test + owner sign-off on «erase data, then report the key stop»; (6) isolated schema proof; (7) restore route and alias/canonical-id behaviour unverified.
* **Acceptable as is:** Codex' four-file isolation (mutation-verified for three of four files; `cognitive_state_assembly.py` unverified); Jarvis' pause, expiry, encryption fixes.
* **Integration plan (no one has merged):** order Jarvis P1 → Codex isolation (generated docs conflict only) → Opus revised verification file `ae8386aa3` + review tests `cca36c9b9`; one integration owner to be named; regenerate docs once; run the combined suite in both orders (done on the trial: 126 passed, 9 xfailed) and report one candidate SHA.
* Rollback unchanged: a flag stops *new* deletions; it cannot restore data already deleted; undo covers base layers for 7 days for ordinary deletion only.
