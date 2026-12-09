# Optional Nexus Desk/PWA panel

The existing PluginsPanel is a channel-ruleset editor, not a general extension
loader (its source explicitly deferred that framework). This implementation adds
a bundled, opt-in Nexus manifest and lazy panel using the existing navigation and
host account. It does not introduce a second plugin registry, identity store or
notification subscription. It is an initial read-only integration, not the full
side-853b246c4e deliverable.

## Use and lifecycle

Open Nexus from Ctrl+K, or Settings → integrations → Plugins → Open Nexus.
The panel initially makes no Nexus connection. Explicit activation stores only an opt-in bit for the verified host account and server on this device. Reopening the panel reconnects only for that opted-in identity. Disable removes the preference; navigation away, unmount and host credential changes dispose the view, abort its requests and clear its DOM. A new account starts disabled unless it independently opted in. Missing identity or unavailable storage falls back to activation for this opening with an explicit notice.
A late authentication result cannot mount after disable. The host token is passed
only in memory to the existing account MCP endpoint; it is not shown or saved by
the plugin. Disconnecting Nexus does not log the user out of Desk.

The same packages/nexus-client view renders the standalone and host panel. CSS
is scoped under .nexus-client, DOM lookups are scoped to the mounted root, and
the host lazy-loads the client only after activation. Read operations continue
through authoritative capability/object gates. A manifest is a declaration,
not a new grant. No duplicate background notification system is started.

## Validation, deployment and limits

Seven transport tests and eighteen focused Desk lifecycle/navigation/account tests
pass. Lifecycle tests use the actual shared view and prove opt-in, disable,
account switch, late-login rejection and credential non-display. Standalone and
web/PWA production builds pass, including TypeScript checks.

Build both apps/nexus and apps/jarvis-desk (build:web), then use the canonical
idle deployment script. A reviewed revert plus rebuild/idle deploy restores the
prior web version. The native renderer can include the same component, but this
change alone is not evidence that an installed Electron package was upgraded.
The separate React Native mobile application does not consume this renderer.

Remaining: general third-party plugin installation, entity deep links,
event subscriptions/reconnect-resync, explicit live revocation notifications,
review/approval/admin mutations, notification deduplication acceptance, and actual
installed native/mobile QA. Polling is the bounded fallback, not an event stream.
Revocation is checked by the server on each operation. While the panel is mounted, the shared client revalidates its identity/mandate and any selected object every 60 seconds, even when reading pauses list refresh. A refusal, changed authority or unavailable validation closes the client and clears private DOM content; reconnect is explicit. Background browser timer throttling and the bounded request deadline can delay that check. This is periodic verification, not instantaneous push revocation.


## Human owner admission

The first production browser check exposed NO_MANDATE for the ordinary house
owner. A follow-up resolves the existing owner registry entry to that person's
own principal with explicit read-only Nexus capabilities. It does not borrow
Jarvis or an external peer identity. Shared revocation checks run first, and
both operation gateways enforce the effective profile before invoking a handler.
Other human accounts still need separately authorised role/mandate provisioning.
219 focused backend tests cover these boundaries; no broader owner-role fallback
can turn this read profile into a Nexus mutation profile.

Account-scoped activation follow-up (2026-12-09): seven actual shared-view tests cover persistence across remount, explicit disable, identity separation, storage failure, late authentication and credential non-display. No background connection, token storage or permission grant is introduced.

Access validation follow-up (2026-12-09): three controls fail on the prior shared view and pass after the change (revocation, selected-object ACL removal, changed mandate). A fourth proves late validation after disposal cannot revive the view or invoke logout. Eleven view/lifecycle tests and seven transport tests pass; both frontends build. Production account revocation was not induced for testing.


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
