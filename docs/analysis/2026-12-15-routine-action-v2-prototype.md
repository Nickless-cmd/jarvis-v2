# Routine action v2 prototype: integration and migration limits

The archive manifest, producer and decision transaction are disconnected from
tool registration, HTTP, UI and workers. Both existing security pilots remain
off by default. This is not a deployable migration or a completed approval flow.

The prototype has a distinct versioned schema and domain-separated MACs; it
does not reinterpret or migrate pause v1 records. Installation and every producer
or decision must acquire `BEGIN IMMEDIATE` themselves. The manifest module's
`in_transaction` assertion detects a missing transaction, not its lock mode.
Installing it in an empty namespace does not attest that old processes stopped.
Immutable SQL triggers prevent ordinary update, delete and replacement while
installed, but privileged tooling can drop triggers and old binaries can write
the underlying routine table. An offline, verified worker-stop and rollback
barrier is required before activation, including restore from older backups.

The narrow decision transaction checks the original source, authenticated owner,
workspace, session generation, routine generation, expiry and keyed manifest;
its archive change, decision proof and outbox row commit together. The outbox
is currently private to the prototype and has no reconciliation or delivery
contract. It must not be interpreted as a routine event or delivery receipt.
Legacy storage and an existing headless owner key are currently required.
Session deletion, owner deletion, key rotation, retention and erasure of these
immutable records still need an explicit design. Unknown outcomes must never
be automatically retried as new intentions.

Tests cover concurrent identical decisions, denied decisions without mutation,
conflicting retry, stale generation, changed source, rollback on token expiry,
SQL replacement and exact schema. They do not prove gateway policy, HTTP or
browser behavior, real recovery, cross-version operation, external effects or
scenario 88's end-to-end replay requirement.
