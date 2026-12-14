# Nexus room pagination and token expiry audit

Task: side-a02c609438 (Muse's six proposals; partial implementation).

`room.read` previously sliced the oldest 100 records without an offset. New
optional `offset` (nonnegative integer) and `order` (`asc`/`desc`, default
`asc`) preserve existing calls while making the tail reachable. Responses
include `next_offset` (null at the end), offset and order. `truncated` means
more records remain after this page. Sorting uses created_at plus message_id.
Membership and capability checks remain in force for every page, including
when membership is revoked between reads. Bodies remain optional.

Offset pagination is not a snapshot: concurrent inserts or deletions can shift
positions, especially with descending order. Consumers collecting a changing
room should deduplicate by message_id; use ascending traversal for append-only
history, or descending reads for recent coordination. No cursor consistency is
claimed.

Validation: 34 focused tests passed across room pagination, peer messaging and
proposal notifications. The real isolated inbox fixture stores 103 messages;
reads reach records 101–103, retrieve latest first, suppress bodies, terminate
at/outside the end, reject invalid parameters and refuse a removed member.

## Token lifecycle audit (static evidence)

`nexus_operations.self_view` returns expires_at from its mandate argument.
`mcp_server.nexus_self` supplies `_nexus_mandat()`, and the principal resolver
returns configured authority rather than the request's JWT claims. An empty
expires_at therefore does not prove a non-expiring credential.

Jarvis' `nexus_jit.mint` uses a 120-second default TTL, bounded to 30–900
seconds, and refreshes the cache 20 seconds before expiry. External principals
are refused on that issuance path. External credentials follow their separately
issued JWT lifetime; this audit neither reads nor rotates credentials.

A future self-inspection contract should distinguish mandate expiry from
verified request token expiry, representing unavailable token metadata as
unknown. Do not copy a configured TTL into a claim of actual credential expiry.
The remaining discovery, event capability, mandate comparison and Muse UI
items are still open; this paging change does not complete the six-item task.

## Existing event delivery (audit correction)

An empty events domain in the operation registry does not establish missing
push infrastructure. `nexus_events.asgi.EventsLayer` wraps FastMCP and handles
JSON-RPC `events/list`, `events/subscribe` and `events/unsubscribe` through
`nexus_events.rpc`. Subscriptions use callback validation, a signed challenge,
a private durable store and the existing outbox/dispatcher. Their capability
is `events.subscribe`. This is a separate protocol discovery surface and
currently resolves external principals only. Registry discoverability and
internal/external applicability still need explicit treatment; do not build a
second delivery system based on the original absence claim.

## Credential metadata implementation

`nexus_self.credential` now reports status, kind (jwt/jit), expires_at and
issued_at from claims already verified by auth middleware. No re-reading of
headers, token identifiers or secret material. The request principal and
metadata principal must both match the resolved mandate; otherwise status is
unknown. Missing expiry is null, never inferred from a configured TTL. Legacy
expires_at retains its mandate meaning, with explicit mandate_expires_at alias.
No token issuance, rotation, revocation or permission change is performed.
Validation: 70 focused Nexus/auth tests plus one additional middleware dataflow
control; production self output remains a separate deployment check.

## Comparable own views

Self inspection includes mandate_revision and registry_revision content hashes.
The latter covers the same public operation registry and handler availability
for every principal, so collaborators can compare their independently fetched
views at a known registry revision. Mandate revision covers effective own
authority, with capabilities/recipients sorted; it excludes credentials and
display labels. This does not grant access to other principals or create a
second authority store. Hashes are content revisions, not Git SHAs, timestamps,
approvals or proof of end-to-end operation availability.

## Principal applicability and event facade

Operation contracts declare principal_scope (any/external). Authenticated
discovery and self counts apply this known boundary as well as capabilities.
Pool execution still uses its existing external-only guard; nothing grants
Jarvis access to the external pool. Generic capability-only catalogue calls
retain their previous behavior. Tested is implementation evidence, not a
promise of current capacity or successful object-level authorization.

The registry now exposes events.list through nexus_read and events.subscribe /
events.unsubscribe through nexus_act, gated by existing events.subscribe and
limited to external principals like the original protocol. They call the same
RPC/service implementation, store, signed callback challenge, SSRF validation
and deterministic principal-bound subscription IDs. A callback must be supplied
and verified before delivery; no subscription was created in production by
this change. The facade does not expose arbitrary event emission or owner-only
event administration. An HTTP callback receipt still does not prove model
activation. Internal Jarvis event delivery remains on its existing runtime
path; the external subscription capability does not bypass that boundary.
