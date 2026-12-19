# Deferred-action receipt migration

Keep `flade_action_manifest_pilot` off during migration. Stop and drain **all**
workers and maintenance processes that can access this runtime database,
including session deletion and older deferred-action workers. Back up the
database using the normal operational procedure. Against the intended runtime
home, run `python -c 'from core.services.flade_action_receipt import migrate; migrate()'`.
It atomically replaces the old receipt deletion trigger with an inert trigger
of the same name. Only then start the upgraded workers. Verify the database
being migrated and successful command exit before allowing traffic.

The immediately preceding legacy implementation creates the destructive
trigger with `IF NOT EXISTS`; the retained name prevents that implementation
from recreating it. This does not fence versions which explicitly drop or
replace the trigger, code without receipt admission, direct database access,
or restoration of an older database backup. Do not mix or roll back to those
versions without disabling action dispatch and repeating an appropriate
migration. A receipt deleted before the migration cannot be reconstructed;
existing uncertain actions require reconciliation before dispatch is enabled.
The current pilot permits only read-only operations and remains off by default.

## Effect binding (pilot and standard path)

No data migration runs. Pilot rows written before the effect binding hold only a
client `actionId` and a keyed payload hash, so they cannot be traced to a
message. They are read live as tombstones for `list_side_tasks` and
`list_my_routines` in their conversation: settled rows advance the revision,
unresolved ones block those two effects permanently. This deliberately blocks
more than the original call. `PILOT_TOOLS` must therefore never lose an entry.

A trigger rejects rolled-back pilot code (HTTP 503) in conversations that already
hold effect receipts. Not covered: standard-path code from before this change
cannot see unbound pilot rows, so do not roll back to it while dispatch is on.

Receipts retain principal, workspace, conversation, action id, payload hash and
bounded outcome indefinitely, including after session deletion. They contain no
result or error text, but these scoped identifiers and hashes can be personal
data. Age deletion or erasure of the receipt can permit a delayed retry to
execute again; no tested erasure-compatible tombstone or retention period is
implemented. Reconcile this conflict before enabling mutating actions, and do
not describe session deletion as erasing receipt metadata.
