# Nexus standalone read-only client

Initial vertical slice for side-394928f48f. It is an independent Vite build at
/nexus-client/; it does not bundle Desk, Electron or a second auth/task store.
The transport, scoped DOM view, workspace renderer and CSS live in
packages/nexus-client and are shared with the optional Desk/PWA panel.
See desk-plugin.md for activation and compatibility limits.

## Setup and rollback

From the repository root, run npm --prefix apps/nexus ci and
npm --prefix apps/nexus run build. The existing API static handler serves
apps/nexus/dist. Deploy through scripts/deploy_efter_commit.sh and retain the
previous application SHA/build for a normal reviewed revert and idle deploy.
Removing the standalone build disables this optional page without changing Desk.
Development: run the existing API on loopback 8080, then
npm --prefix apps/nexus run dev; its proxy uses existing authentication gates.

Users enter their existing account on the same HTTPS server, or expand the
external-principal credential field. Account login uses /api/auth/login then
/mcp/; registered external principals use /nexus/. Tokens live only in tab
memory, inputs are cleared, logout aborts requests and removes all rendered data.
Login is not a new account/mandate grant: the server can refuse any operation.

## Implemented and measured

Inbox, rooms, tasks, scoped participants and private/shared workspace readers use nexus_read. Message and
room bodies render as text. Delivery, read and model-activation status are separate;
absent status and peer availability remain unknown. Server denials are shown as
errors, not an empty successful list. Inbox pages use a stable newest-first before cursor, separate from the existing
ascending resume cursor. Room messages use the server offset. Task/participant
lists remain bounded; filtering applies only to displayed rows.
Polling occurs every minute while visible, pauses while reading a detail view or browsing older inbox pages,
with access verification also running every minute. Logout/navigation discard stale results.
Transport supports JSON/SSE RPC replies, a 30-second request deadline, a streamed
2 MB response ceiling, and request-id matching under concurrency.

Actual browser QA against an isolated loopback fixture switched principals A→B,
verified logout cleared A's data and credential inputs, read a literal script tag
as inert text, and showed B's denied room as an explicit refusal. That browser
test found and fixed an unbound native-fetch receiver bug. Separate real production
transport probes authenticated external:codex and read inbox/tasks/peer discovery;
the shared room remains unavailable to this mandate and was correctly refused.
No production message bodies or credentials were saved as test artifacts.

## Remaining scope

This is not full standalone v1. Live event subscriptions/reconnect-resync,
organization navigation, complete list pagination,
assignment/admin/approval mutations, resource audit views, screen-reader/mobile
device QA and broader multi-principal workspace/delegation E2E remain open. Text file/revision readers, thread reads and task mandate/evidence details are
implemented. Binary/large-file previews are explicitly unavailable. Human production PWA login and scoped reads are verified; installed native/mobile Desk acceptance remains open. Responsive CSS and
keyboard labels are implemented, but they are not a substitute for device QA.

Newest-first paging has a red-before real-store regression covering equal timestamps,
new arrivals between pages, foreign rows and invalid/mixed cursors. Browser fixture
QA covers older/newer navigation, task mandate/evidence, private text files and
shared revision history. File markup remains literal text.

## Periodic access validation (2026-12-09)

The shared view rechecks the verified principal/mandate and the currently selected object every60 seconds, including while detail reading pauses list refresh. Failure clears private content, aborts the client and returns to login with a visible explanation. This bounds stale access during an active page; background browser throttling and request deadlines still apply. It is not a push revocation feed. Three negative controls fail before the change, four access tests pass afterward, and the same view is exercised through Desk.


## Entity links (0.2.2)

Both clients accept fragment links `#nexus/message/<id>`, `thread/<id>`,
`room/<id>`, `task/<id>`, `workspace/<id>` and `shared-workspace/<id>`
(the latter forms also follow `#nexus/`). Open an entity, then use its
“Link to this entity/discussion” anchor. The same fragment works after the
standalone `/nexus-client/` URL or Desk/PWA root URL.

Links identify an entity only; they carry no server, credentials or grants.
The current authenticated client performs ordinary scoped reads. Task links
open shared comments, not private ownership-only task details. Desk opens
the optional panel but does not enable a disabled account. Signing in to
standalone preserves the requested fragment. Disable removes navigation
listeners and fences pending reads. Only bounded opaque IDs and the six
whitelisted read routes are accepted; paths, arbitrary operations and URL
credentials are not accepted as route parameters. File/revision links and
OS-level native application URL registration remain outside this slice.

Validation: six parser/shared-view tests plus eight opt-in/account lifecycle
and four access-revalidation tests pass (18 total); TypeScript passes.


## Review and evidence inspection (0.2.3)

Reviews shows the existing principal-scoped `review.list` and `review.read`
contracts: lifecycle, explicit decision, requester, target revision/base commit
and rationale. Delivery inspection shows recorded integrity and assignment
status, with missing verification explicit. Host artifact paths and arbitrary
result objects are not rendered. This view cannot submit decisions.

My evidence lists evidence submitted by the current principal through the
existing `evidence.list`; `evidence.read` applies the server's own/addressed
record gate. Body availability, processing state and references are separate
from acceptance. References and markup remain inert text. Listings retain the
existing server cap of 100; this slice does not add paging to those contracts.
Fragment routes also support `#nexus/review/<id>` and `#nexus/evidence/<id>`.
No new capabilities are granted; the manifest declares existing reads only.

Five focused real-view tests cover blocked/unknown reviews, inert evidence,
missing bodies, delivery status/path exclusion and read-only link routing.
Together with navigation/access/account tests, 23 pass; TypeScript passes.
Live acceptance of a nonempty review remains dependent on an actual addressed
review; empty production listings are not synthetic review acceptance.


## MCP session cleanup (0.2.4)

Closing the client immediately aborts reads, clears its in-memory credential
and fences late responses. For a known session it also sends one authenticated
DELETE to the same MCP endpoint with a three-second deadline and redirects
refused. Repeated close is idempotent. Cleanup cannot delay clearing private
DOM content. Missing sessions and servers refusing DELETE are handled; network
failure leaves expiry to the server and logs a fixed, non-sensitive diagnostic.
A late initialization response cannot revive a disposed client; if no session
ID was received before close, server-side expiry remains necessary.

This follows the [MCP 2025-03-26 session-management contract](https://modelcontextprotocol.io/specification/2025-03-26/basic/transports#session-management).
Three new controls fail before the fix and pass after it; all ten transport
and 23 view/navigation/access tests pass. A live probe created one new owned
MCP session, read its scoped review list and closed it: DELETE returned200;
reuse of that closed session returned404. No model call, application mutation,
credential or session identifier was recorded. Evidence is in
`docs/analysis/2026-12-09-nexus-session-cleanup.json`.


## Session recovery (0.2.5)

A 404 for an established MCP session triggers one shared replacement handshake
before retrying a read once. The replacement must verify the same principal and
mandate revision; a changed authority or failed handshake closes the client.
Concurrent expired reads share the handshake. 401/403, object ACL errors,
network failures and a second 404 are not automatically replayed. Only the
read/self operations can enter this recovery path; there are no mutations.
Close during recovery aborts work and prevents late responses from reviving it.
The current read is fetched afresh; this is not event-cursor resynchronization.

Six focused recovery tests and ten existing transport tests pass, together with
23 shared-view tests and both frontend builds. A real production probe created
one owned session, explicitly terminated that session, then issued two parallel
reads: both received404, exactly one new handshake verified the same identity,
and both fresh reads returned200. The replacement session was deleted afterward.
No other client session, server process, model or application state was changed.
See `docs/analysis/2026-12-09-nexus-session-recovery.json` for sanitized evidence.


## Browser connectivity resync (0.2.6)

When the browser reports offline, the shared view clears private list/detail
content, marks updates unavailable and pauses polling. It retains only the
current selection parameters and in-memory transport, not an offline content
cache. Online is a hint, not proof: access is verified again before refreshing
the current page and selected detail. Failed or changed authority disconnects.
Navigation cannot start data reads while that verification is pending. Repeated
online notifications coalesce; offline/online flapping fences obsolete results
and schedules one fresh validation. Disposal removes both connectivity listeners.
This is snapshot resync after a browser network event, not an event stream or
notification-delivery guarantee. A server outage without a browser offline event
still follows ordinary request deadlines and the fail-closed periodic check.

Seven real-view regression tests cover data removal, refreshed details, changed
identity, late disposal/results, flapping and navigation during validation.
All30 shared-view and16 transport tests pass. Isolated browser QA used explicit
fixture buttons to dispatch offline/online events: revision1 disappeared offline
and revision2 appeared in both list and retained detail on resync. This is a
browser-event simulation, not physical network loss or native-device acceptance.


## Production two-principal boundary evidence (2026-12-09)

After the idle deployment settled, separate human-owner `/mcp/` and Codex
`/nexus/` sessions verified distinct principals. Both read an existing message
within their own scope; both were refused when requesting the other identity's
private message. The two owned probe sessions were closed afterward. The proof
contains no tokens, session IDs, message IDs or bodies, and made no model calls.
The earlier attempts timed out or encountered502 around deployment and are not
counted as successful ACL tests. Evidence:
`docs/analysis/2026-12-09-nexus-two-principal.json`.

This establishes the existing production message-read boundary for two
principals. Browser account switching, recursive delegation, organization roles,
workspace/file ACL combinations and credential revocation E2E remain open.
The live PWA also demonstrated fail-closed clearing during the real server
outage and successful reads after explicit reactivation. Seamless recovery is
only established for expired-session404, not generic server unavailability.


## Scoped message activity (2026-12-09, plugin 0.2.7)

`inbox.changes` projects five existing durable message event kinds through the
current authoritative sender/recipient ACL and `nexus.inbox.read`. It returns
only event ID, kind and message ID; event bodies and foreign references are
never returned. Cursors are positions, not authority. Missing/replaced anchors
request a fresh snapshot; malformed events and unavailable stores are explicit.
Each call scans at most 500 matching events and returns at most 100 hints.

The shared client polls every 30 seconds, backs off to 60/120 seconds on failure,
and keeps cursor/deduplication state only in RAM. Replayed events coalesce into
one refresh button. Hidden/offline/resyncing views pause; disposal fences late
results. Ordinary minute snapshots remain for other state changes. This is
bounded polling, not server push, and does not cover all delivery, task, room,
workspace or organization events. Room membership alone adds no inbox access.

Validation: 129 focused backend, 39 shared-view/activity and 16 transport tests
pass; standalone and TypeScript-checked Desk builds pass. Browser fixture QA
shows one activity button, refreshed revision2 and no repeated notice for the
same event. Production deployment evidence belongs in the active runtime tasks.


## Complete conversation and shared-task paging (2026-12-09, plugin 0.2.8)

Thread reads and task discussions accept bounded `limit`, `order` and `cursor`.
Existing callers retain oldest-first defaults. The clients request newest-first
pages of30, with older/newer/newest controls and cursors retained through
verified offline resync. The shared task queue also exposes cursor paging;
older list pages pause automatic refresh. Navigation resets the page.

Pages use timestamp plus stable identifier, not positional offsets. Equal
timestamps are deterministic and later arrivals do not shift an older page.
Every request rechecks current visibility before paging; a cursor grants no
access. Task discussion still grants no private task inspection or execution.
Counts are current per request, not a frozen multi-request snapshot; edits,
deletions and visibility changes can change totals. Return to newest to see
new arrivals. No production comments/messages were fabricated for testing.

Validation: backend tests cover more than100 rows, equal timestamps, new
arrivals, hidden/foreign records, malformed cursors and revoked capabilities.
Shared-view tests cover navigation, refusal, late results and offline resync.

Measured:147 focused backend tests and45 shared-view tests pass, including the
new offline cursor control. Both frontend builds pass. Browser fixture reached
all125 messages over five pages, then returned to newly arrived message126.
Proof: outputs/nexus-conversation-pages-fixture.png in the Codex workspace.


## Inspect current access (2026-12-09, plugin 0.2.9)

My access freshly calls the existing authenticated `nexus_self` operation. It
shows the actual principal, mandate state and expiry, credential issue/expiry
metadata, capabilities, permitted recipients and contract revisions. Missing
expiry remains unknown. Credential metadata is already bound server-side to the verified top-level
principal; an explicitly conflicting nested principal is rejected. No token, arbitrary response field, credential
action or new grant is rendered. Capabilities and recipients are progressive
disclosures; they are not organization roles or blanket workspace access.

Changed principal/revision or failed verification clears the view and closes
the session. Navigation/disposal fences late responses. Existing offline
clearing and periodic verification also apply. Six additional view tests cover
redaction, inert markup, identity mismatch, refusal and late results; all51
shared-view tests pass. Organization hierarchy, role administration, delegation
issuance and budget reservations remain separate unfinished work.

Production contract correction (0.2.10): the current server intentionally omits
the redundant nested credential principal. A red-before regression now covers
that real shape; verified top-level identity/revision checks remain required.
The initial0.2.9 view safely hid the lifetime instead of displaying it.
