# side-a339480c2d — session-owned, pinned agent bases

Jarvis pushed2e4ea9078 while the side-task batch was in progress. It adds early
base resolution and immutable assignment base_commit, but its resolver still
prioritized the global agent_worktree_base_ref over workspace HEAD. The changes
were merged, preserving both histories; generated API docs were regenerated.

A new real-dispatch regression creates two session checkouts on different
branches, sets the global key to the first SHA, derives each session workspace,
and dispatches two writing agents. Before the fix, BOTH assignments/worktrees
used the first SHA. The test failed on the second session's expected SHA.

The resolver now uses the explicit task base when supplied, otherwise HEAD in
the requesting session's execution workspace. It does not consult the global
key. The resolved SHA remains stored on both assignment and worktree before
execution, preserving Jarvis's new early rejection and pinned-base mechanism.

The regression also advances the source checkout after dispatch and verifies
the assignment's SHA remains unchanged. Existing worktree tests verify the
materialized agent checkout stays pinned. Explicit-base override and invalid
base rejection tests remain in the suite. No live agent/model was started.

Concurrent follow-up dbd4a21db independently fixes the same precedence bug. Its
resolver regression is retained alongside the real-dispatch regression. The
merge keeps explicit-base-or-session-HEAD resolution: a broken session HEAD
must fail closed rather than silently fall through to a global branch. Both
authors' histories are preserved.

Final integration: 186 focused agent tests passed after joining dbd4a21db.
The later telemetry commit ed29f02cd was preserved; its 49 focused tests passed.
Jarvis concurrently merged the same parents as 95ed135a3. The two resulting
source trees were byte-identical; this merge joins their histories without
dropping either author's commits.
