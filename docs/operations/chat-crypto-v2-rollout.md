# Canonical chat encryption v2: activation barrier

`chat_crypto_v2_write_pilot` is default OFF. Do not enable it until every
process that reads or writes private chat content has been upgraded to a
version that understands `enc:v2:` and has been verified in its real runtime.
This includes API servers, background workers, CLI processes, scheduled jobs,
and processes that may resume after being idle. There is currently no
authoritative process inventory or automatic readiness proof, so the flag is
not a safe rollout control by itself.

The upgraded reader continues to read historical `enc:v1:` values using their
historical keys, and reads v2 values even after the write flag is turned off.
Legacy v1 data is not re-encrypted automatically. With the gate OFF, a
canonical-only member with no documented legacy key is denied new writes by
the new path; this can affect chat, previews and pastes. Do not treat this as
complete multi-channel compatibility.

Turning the flag OFF prevents new v2 writes but does **not** make an older
binary able to read existing v2 data. Do not roll back to a binary without the
v2 reader after any v2 write. A compatible reader must remain deployed until a
verified rekey/migration and drain has covered all copies, including backups
that may later be restored. No such rekey or automated fleet-readiness tool is
implemented here; until they exist and are verified, older-binary rollback is
blocked.

Known durable locations include `chat_messages` text fields, session titles,
`session_events.payload_json`, visible-run and work-note previews, and paste
files. This is a working inventory, not proof that every stored or replicated
copy has been found. Before activation, complete an inventory for the deployed
configuration and verify readers, encryption keys, authorization, retention,
recovery and old-version rollback for every location. Do not remove ciphertext
or destroy a key as a substitute for rekeying it.

For a quiesced runtime, a read-only local inventory is available:

```sh
python scripts/audit_chat_crypto_v2.py --db /path/to/jarvis.db --paste-dir /path/to/paste-store
```

It counts matching database cells by known store (and other tables) in one
SQLite read snapshot, and counts paste files, without printing their contents.
It does not change database records or paste files, so interruption does not
require data recovery. SQLite may create coordination files for a WAL database.
The paste scan is not an atomic filesystem snapshot and must run with writers
quiesced; repeated scans cannot prove the absence of concurrent writes. It
refuses to certify rollback, even when both counts are zero:
other databases, replicas, backups, logs, processes and concurrent writers are
outside its scope. It does not activate the flag or perform rekeying.

A narrower feasibility check for chat-message cells is available on an offline
copy with a quiesced runtime:

```sh
python scripts/plan_chat_crypto_rekey.py --db /copy/jarvis.db \
  --settings /copy/runtime.json --users /copy/users.json \
  --paste-dir /copy/pastes --backend headless
```

This validates existing headless keys, an active DB account, its encrypted
Discord alias, the legacy registry/workspace binding, and each eligible v2
ciphertext. The backend argument is an operator assertion; the tool cannot
prove which backend other processes used. It rejects every paste file, unknown
v2 database locations and unicode escapes in database text. It covers only
`chat_messages` fields, not titles, ledger, previews, backups or other stores.
It emits counts only and never certifies rollback. SQLite and the paste tree do
not share a snapshot, so all writers must remain drained throughout.

An internal, unconnected SQLite prototype can journal and restore those chat
cells in one transaction on a caller-supplied database. The journal retains
both ciphertext versions and deliberately blocks a second operation. Tests
cover an abrupt process exit and changed-row refusal, but do not establish
operational migration readiness. There is no production apply command: keep
v2-capable readers and do not roll back an older binary based on this prototype.

The prototype journal retains the canonical owner ID and both versions of each
ciphertext. Normal user deletion and retention cleanup do not currently cover
it, and it has no separate OS-level access boundary from the database. Do not
use its write functions on operational data until deletion, retention, access,
backup and journal-disposal lifecycles have been implemented and verified.
