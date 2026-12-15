# Routine pause pilot: migration and recovery limits

The pause approval and client projection flags default to OFF. The pilot has not
been approved for deployment. Its normal producer currently requires an owner,
a verified HTTP bearer, an existing headless user key and legacy chat storage.

Installation of the generation and pause schema must occur with every old API,
worker and maintenance process stopped, including processes with open SQLite
transactions. The installer refuses to attach the new writer fence to nonempty
pre-fence pause stores or to adopt unsigned outbox rows. Existing data therefore
requires a separately designed and reviewed migration. The connection-local
SQLite writer function and schema triggers fence ordinary old writers only while
the triggers remain installed. They do not prevent a privileged process from
registering that function or dropping triggers, and they are not an attestation
that all old workers have stopped. The new code checks the exact trigger schema
before each operation. Rolling back to code or tooling that removes the fence,
restoring an older database backup, or restarting an old binary without an
operational stop barrier can destroy the guarantee; do not enable the pilot or
perform such rollback without a separately verified deployment sequence.

A decision, routine CAS, outbox event and versioned HMAC are committed in one
SQLite transaction. A denial instead commits its own domain-separated HMAC with
no routine mutation or pause event. Each HMAC binds its outcome to the immutable intent and uses the
owner's existing headless key; it is not portable across key rotation. Missing or
changed keys, source, authority or signature leave events unprocessed. The
bounded recovery cursor rechecks both flags, the current owner/workspace, session
generation, source message and event MAC before atomically inserting an inbox
projection and receipt. Invalid events are skipped without logging their data.
A cursor is process-local and a later pass restarts at the beginning.

The immutable rows and writer-fenced deletes have no complete retention,
person-erasure or key-rotation migration. Deleting a session or owner can leave
an unprojectable event; it must not be reinterpreted as delivered to an inbox.
Erasure and retention require an explicit coordinated design before activation.
The independent generic action receipt's mixed-version and backup limitations
are not resolved by this pilot. The browser fixture and 100-request mutation
fixture are partial evidence, not acceptance of scenario 88 across production
workers, reconnects and external side effects.
