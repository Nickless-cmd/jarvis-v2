# Unified Inbox closure candidate: evidence and remaining work

26 December 2026. This is a separate, inactive candidate. It has not been
merged, deployed, or run against CT105's production database. No flag, live
guard, stored owner, source record, or inbox status was changed.

## Fresh read-only CT105 count

At about 22:15 CET on 26 December, a direct SQLite `mode=ro` / `query_only`
read found **604** open rows. The two owner groups identified in the earlier
K/L inventory now contain K=209 (207 wake, 2 digest) and L=382 (238 Nexus,
92 digest and other sources), for **K+L=591**; 13 open rows have other or
unresolved owners. The raw criterion-8 threshold of 400 remains breached.
No open row has `kraever_handling=1`; that flag alone never proves treatment or
closure eligibility. The count was taken without running this candidate's
planner against the live database. It is an aggregate measurement, not a
row-level closure decision.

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
  receipts do not prove treatment or permit closure. Historical Nexus and
  digest rows now have source-specific negative assessments. Nexus identifies
  the row's message ID but requires a fenced snapshot of its separate message
  and response-gate stores. Digest checks `referat-<run_id>` against the
  row's stored producing-run ID but requires an owner-review retention decision.
  Neither assessment proposes closure from delivery, view or expiry. Other
  source classes remain review or retain until their own rules exist.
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

## Source-specific treatment boundary

| Source | Durable facts already available | Preserved obligation / missing proof | Current disposition |
|---|---|---|---|
| Historical `agentwake-*` (`vaekning`) | `agent_wait_contracts` identifies the exact fired contract and assignments; `agent_assignments`, `agent_result_outbox` and `agent_feed_refs` can prove scoped terminal results and both delivery acknowledgements. The read-only assessor fingerprints those facts. | The acknowledgements do not identify a treated wake run or prove its follow-up. Historical inbox rows have no M1 binding or session; a K/L owner alias also needs fresh two-way proof. A later source-specific join must connect the exact wake occurrence to an admitted run, terminal outcome and represented follow-up before any positive proposal. | `review`, including when every result has both acknowledgements. |
| Historical `nexus` | `nexus_messages` is a separate private JSON store. Its `delivery_status`, `read_status`, `model_activation_status`, `processing_status`, `response_refs` and `inbox_turn_outcome` represent different facts. `nexus_response_gate` also keeps work and reply lifecycles separately. The read-only assessor records the row's `nxm_` ID and reports the missing cross-store fence. | A shown or delivered inbox row does not prove message treatment. Even `processing_status=processed` must be checked against the exact message ID, reply/explicit treatment evidence, applicable response-gate obligation, owner and home. The SQLite-only offline planner has no atomic snapshot of the JSON store or its gate; it cannot infer these facts from the row or from a shared thread. Closed-side-task archival already has its own source path and must not be repeated by a cleanup. | `review` for unbound rows; no positive Nexus rule yet. |
| Historical `digest` | `autonomous_run_digest` registers `referat-<run_id>` with the originating run/session and a seven-day expiry. The read-only assessor checks that identifier against the row's stored producing-run ID; it does not confirm the run record. The UI presents it as orientation, not a blocking request. | The source has no separate treatment or acknowledgement ledger. `vist_at`, `leveret_at`, a terminal run and `expires_at` prove presentation, delivery, run outcome and age respectively; none alone says whether the owner still needs the report. A positive retention/closure policy and exact owner/home rule require an owner decision. | `review` for unbound rows; expiry never authorizes cleanup. |

These are source-specific evidence requirements, not inferred permissions to
close rows. The next implementation step is a read-only, synchronized source
snapshot for Nexus and a durable treatment/follow-up link for wakes; any
positive transition still needs the serialized receipt and tests listed below.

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
