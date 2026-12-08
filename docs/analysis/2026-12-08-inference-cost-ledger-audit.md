# Inference ledger audit: baseline reconciliation and attribution delta

Status: partial; side-cfdb2a0b95 remains open in failed admission state.
Kind: read-only forensic evidence, not implementation or a provider billing statement.
Exclusions: no provider calls, inference probes, policy changes, restarts or private content exports.

## Provenance and reproducibility

Cutoff: 2026-12-08T19:48:05.047916+00:00; maximum costs.id 1482194.
Repository checkout: 70261e2792ce6fa028f34ef6f4fbf8669c1cc53b. Checkout is not
proof of the revision loaded by each process. Boot ID is in the JSON evidence.
Queries used SQLite URI mode=ro, PRAGMA query_only=ON and one read transaction.
Read the existing rev.4 report, blindspot report, manifest and caller inventory
from autonomy-audit-20261207; verified their content SHA-256 against stored revisions.
References and aggregate evidence: [JSON](2026-12-08-inference-cost-ledger-audit.json).

The original lexical window and id <= 1464429 reproduce exactly 79,035 rows,
2,146,912,550 input tokens and 31,033,751 output tokens. Ledger USD is
68.0781982632, matching the old report rounded to four decimals (68.0782).
This validates the reported aggregate, not every byte of the old CSV export.

The old start boundary had no timezone. This audit separately uses December 1
00:00 Europe/Copenhagen = November 30 23:00 UTC. Trailing and preceding windows
are explicit half-open UTC intervals. Dates are compared using julianday after
an indexed date-prefix prefilter; the delta also requires id > 1464429, so the
previous cutoff row cannot be counted twice. IDs are bounded above in all queries.

## Measured windows

Amounts below are ledger USD, not verified paid or invoiced USD.

| Window | Ledger rows | Ledger USD | Nonempty attempt IDs |
|---|---:|---:|---:|
| dec1_copenhagen | 97,018 | 84.681938 | 12,486 |
| trailing_7d | 88,479 | 70.178533 | 12,486 |
| prior_7d | 75,627 | 51.958552 | 0 |
| trailing_30d | 356,549 | 187.602807 | 12,486 |
| since_previous_cutoff | 17,764 | 16.588367 | 12,486 |

## Attribution after the old cutoff

12,486 of 17,764 rows (70.3%) have attempt_id and producer. Only 7,675 have
purpose and 5,468 have run_id. All 17,764 lack request_id and provider_request_id.
There are zero repeated nonempty (provider, attempt_id) groups. This rules out
that particular duplicate signature in this population; it does not prove that
requests were unique or that no double billing occurred. Empty identities are
unknown and are never grouped as duplicate requests.

The older report's claim that the schema has no request identity columns is now
stale. The columns exist and attempt attribution is populated, but provider-level
identity is still missing in all observed rows. Newly allocated attempt IDs can
also hide repeated ledger writes if allocated at the wrong layer; writer-path
and wire-response linkage still need auditing.

## Accounting limits verified in source

core/costing/ledger.py can estimate cost through compute_cost_usd when the supplied
cost is nonpositive. costs has no explicit billed-versus-estimated, success/failure,
auth-profile or actual endpoint field. A zero cost therefore cannot establish
free inference, subscription coverage or a successful local execution.

core/services/central_cost_surface.py counts ledger rows as calls. It uses UTC
midnight for today and a moving threshold for 7d/30d. It also exposes a live provider
balance path; this audit deliberately queries SQLite directly. Its totals cannot
be compared to a Copenhagen-day report or an older cutoff without aligning windows.
The event emitted after a ledger insertion is not an additional provider request.

## Remaining acceptance

This completes bounded baseline reconciliation and a natural-data attribution
measurement, not the full A–G audit. Provider invoice reconciliation, exhaustive
caller coverage, a causal graph with proven/possible/unknown edges, actual endpoint
classification, effectiveness and hard-budget enforcement still need evidence.
The old post-run defect descriptions must be rechecked against current code before
being presented as current defects. No repair is inferred from this report.
