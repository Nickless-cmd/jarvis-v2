# Codex: owner isolation before deletion (synthetic evidence)

Base: `b8896927f81e2189f2217badda8fd53e4bac9dc0`; branch:
`codex/owner-isolation`. All probes used local isolated test databases and
synthetic owners. No production data was inspected, no external model request
was completed, and no deployment or deletion was performed.

## Before

The existing isolated two-owner baseline test in
`tests/test_p1_deletion_verification_opus.py` passed on the base revision. It
showed that owner A's `private_brain_records.summary` and raw chat event text
entered owner B's `PromptAssembly.text`, while `transcript_messages` was clean.
Tracing the actual prompt sections identified:

- `[ INDRE LIV ]`: `_continuity_line()` selected the latest `*carry*` brain
  record without a `user_id` predicate.
- Affect substrate: `compute_affect_substrate()` selected recent event payloads
  without an owner predicate, and selected `chat_messages` by workspace only.
- Cognitive frame: a process-global 180-second string cache in
  `prompt_sections/attention_frame.py` reused owner A's frame in owner B's
  prompt. A new synthetic test reproduced this after the direct readers were
  scoped.
- Turn assembly: the cache key included session and message ID, but not the
  authenticated principal or workspace. A synthetic same-session owner switch
  returned the previous owner's cached assembly.

The cross-process SQLite cache in `cognitive_state_assembly.py` used only
`visible_full` or `visible_compact` as its key. Its source builders can include
user mood and mental model data. That was a read-path risk found in code; the
initial synthetic prompt markers did not prove a specific leak through it.

## Changes

- Private carry reads now require an owner predicate. Visible prompt reads
  require an explicit user; the separate owner-gated somatic snapshot keeps
  its autonomous owner fallback.
- Affect event reads require a persisted message binding for chat events, or
  an explicit matching principal for other event kinds. Unknown/unattributed
  events are omitted. Synthesized message rows require both user and workspace,
  are decrypted through the existing chat reader, and unreadable ciphertext is
  omitted.
- Retained support reads require a `run_id` that resolves to exactly one
  `user_id` through `visible_runs` or `private_brain_records`. Missing or
  conflicting owner links are omitted. A present `work_id` must match
  `visible-work:<run_id>`; it is never an owner fallback. Both visible prompt
  builders share this owner-scoped reader.
- Cognitive frame and turn caches are keyed by user and workspace. A missing
  user cannot reuse either cache. The cognitive frame cache has a 128-entry
  cap.
- Shared cognitive state keys include a digest of user and workspace. Old
  mode-only entries remain available to autonomous, non-visible readers but
  cannot be read by a scoped visible prompt. An unscoped visible prompt omits
  cognitive state.
- `prompt_assembly_runtime.invalidate_owner_prompt_caches(user_id)` bumps one
  persistent owner epoch after deletion or undo. Turn, frame and shared
  cognitive caches then miss across workers for that owner; other owners keep
  their entries. A failed epoch read disables private cache reuse. Jarvis calls
  this handle from his P1 deletion paths; the Codex branch does not delete data.
  Cognitive builds retain their starting epoch through storage and skip the
  write if invalidation happened while they were building.

## After and limits

`tests/test_owner_prompt_isolation_codex.py` covers two synthetic owners in
both directions, own-content positive controls, missing owner, cold and warm
full prompts (`text` and `transcript_messages` separately), a locally assembled
model request, same-session turn-cache owner switching, old SQLite keys, and
two local processes sharing one isolated test database. It makes no external
model call. Existing tests for the touched readers and caches were run alongside
it: **124 passed, 2 deselected** in the focused non-integration run. The test
runner's network guard rejected incidental connection attempts from unrelated
prompt enrichment paths.
`tests/test_retained_owner_reader.py` separately covers both prompt paths,
both owner directions, own-content controls, missing owners, conflicting
run/work ids and disagreement between the two run-owner sources.

These tests establish the stated boundaries for the exercised paths. They do
not establish that every derived memory layer is owner-scoped, or that a
production leak occurred. Jarvis owns P1 deletion, undo and invalidation;
this branch contains no changes to those paths. The old Opus pre-deletion
known-gap assertion expects the leak and must be revised by its owner during
integration, after the new behavior is reviewed.

In the isolated P1 `a4c07a162` + Codex `d4caad1de` + Opus review
`423f481eb` combination, 41 tests passed, 9 P1 target tests xfailed, and
three Opus `known_gap` tests still expected the now-removed leak. The
follow-up epoch tests passed locally (20 focused tests, including a second
process observing the new owner key). No combined branch was integrated.
