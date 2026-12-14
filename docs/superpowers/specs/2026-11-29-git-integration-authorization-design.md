# Git Integration Authorization Design

## Intent

Bind a human-approved agent integration to the exact commit that may enter the
protected `main` ref. Preserve Jarvis' normal attributed development workflow
and keep operational truth in the existing runtime database.

## Goals

- Classify Git commands by subcommand arguments, not name prefixes.
- Freeze `refs/heads/main` and its current OID in the integration approval.
- Reject execution with `HEAD_MOVED` when that OID changes before execution.
- Persist the approval ID, integration commit, target ref, and diff digest.
- Require persisted authorization for integration-attributed commits entering
  `main`, even when attribution rewrite bypass is enabled.
- Permit ordinary valid attributed development commits and live-verified
  `origin/main` synchronization without treating the remote as proof that an
  agent integration was authorized.

## Non-goals

- Changing GitHub branch protection or any other server-side setting.
- Making every ordinary update to `main` depend on an integration approval.
- Adding another state store outside the existing runtime SQLite database.

## Constraints

- The approval/gate diff requires human review before merge.
- The hook must fail closed for integration-attributed commits when runtime
  authorization cannot be verified.
- Existing destructive, shell trust, and commit-attribution contracts remain.
- `JARVIS_ATTRIBUTED_REWRITE=1` may bypass only the attribution rewrite check.

## Approaches

1. **Commit trailer only.** Rejected because a trailer is self-asserted and is
   not evidence of the human approval record.
2. **Remote presence only.** Rejected because a second clone can push directly;
   remote presence proves chronology, not mandate or enforcement.
3. **Runtime authorization record plus ref hook (selected).** The integration
   service records the exact generated OID in the existing DB. The ref hook
   scans commits entering `main`, requires records for integration-attributed
   commits, independently validates ordinary local development attribution,
   and uses a live remote query only as a synchronization fallback.

## Design

The approval snapshot includes `target_ref` and `target_commit`. Execution
compares the target ref to the frozen commit before constructing any integration
commit. A successful integration creates a durable row keyed by approval and
integration OID. The reference-transaction hook scans `old..new`; every commit
carrying `Approved-By: policy:integration-approved` must have a matching row for
the protected ref and repository. Other commits must either satisfy the normal
attribution contract or be reachable from the live `origin/main` OID. Remote
reachability never waives the integration-record check.

