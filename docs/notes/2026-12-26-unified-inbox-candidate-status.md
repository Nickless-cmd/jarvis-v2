# Unified Inbox closure candidate: evidence and remaining work

26 December 2026. This is a separate, inactive candidate. It has not been
merged, deployed, or run against CT105's production database. No flag, live
guard, stored owner, source record, or inbox status was changed.

## Implemented

- Expiry releases an expired gate but preserves the open item and its delivery
  or processing obligation in the DTO and views. The original handling flag
  remains stored, and `gate_frigivet_at` records the release separately.
  Expired source authority can be read but cannot register or wake. Generic
  age/view sweeping no longer closes items. Nexus message type alone no
  longer marks a message processed.
- `scripts/inbox_closure_plan.py --db <offline snapshot>` walks every open row
  in one read-only SQLite snapshot. It reports exact stored owner, home,
  binding/source identity, row hash, disposition, reason and source references.
  Unknown source policies and unbound legacy rows remain review. It reports
  the original criterion-8 K+L count at threshold 400 separately from all
  open rows when both owner IDs are supplied.
- The first positive source rule is for **direct agent results only**. It
  requires exact assignment/binding owner and session, terminal assignment,
  matching outbox and feed records, acknowledged outbox and feed timestamp.
  Its acknowledgement proves delivery, not treatment or follow-up. The result
  is a proposal for a future serialized transition, not a closure.
  Historical `agentwake-*` wake rows now have a read-only evidence rule: exact
  wait contract, assignment, outbox and feed records are inspected together.
  It reports incomplete result receipts, owner/home gaps and follow-up work,
  but always keeps unbound wake rows under review. Even two acknowledged
  receipts do not prove treatment or permit closure. Other source classes
  remain review or retain until their own historical evidence rules exist.
- `scripts/inbox_rollback_reachability.py` checks canonical rows, including
  viewed nongating rows and closed history, without trusting `skriv_t0`. It
  never returns automatic safe, and both unsafe and unknown exit nonzero. A
  reader inventory and serialized recheck at the flag writer remain
  prerequisites. The live guard is untouched.

## T01–T48 coverage

| State | Cases | Scope |
|---|---|---|
| Exercised in synthetic tests | T01, T04, T41, T42 | 416-row shape and 403 K+L denominator; unknown-source review; no-marker rollback hazards. |
| Partially exercised | T02, T03, T07, T24, T31, T33, T34, T38, T39, T43, T44 | Gate/view/expiry are not closure proof; read-only snapshot and full inventory over 500; exact owner/session result receipts; unavailable source; expiry visibility; raw 399/400/403 threshold; canonical rows and closed history in rollback preflight. The remaining clauses in each case still need tests. |
| Outstanding | T05, T06, T08–T23, T25–T30, T32, T35–T37, T40, T45–T48 | Historical rules for other sources; alias scope proof; durable closure reservation/receipt and crash recovery; MC/telemetry; full rollback reader and concurrency proof. |

The outstanding group includes positive worktree, scheduled, Nexus, digest,
routine, restart, run-closure and background-incident rules. A row is never
closed merely because its source is missing, a run ended, it was shown, or a
timer elapsed. No measured number of production rows is claimed eligible.

## Required before any integration or activation

1. Add historical evidence assessment to each existing source adapter; prove
   owner, occurrence, content revision, required recipients and obligations.
2. Add a serialized transition with exact row/source fences and durable
   receipt, then crash/concurrency tests. Reconcile separate-store receipts
   without rerunning a model or resending external work.
3. Validate a read-only row-level plan against a fresh offline copy of CT105
   and report eligible/retain/review/unavailable with all unexamined IDs.
4. Complete T01–T48, MC coverage/ACL and criterion-8 telemetry, plus F10
   reader-specific reachability and concurrent-write blocking.

This candidate is not a production cleanup mechanism. The raw criterion-8
alert remains at `>=400`; a lower count after unproven closure is not success.
