# Dot Nexus separation: read-only plan and acceptance basis

Status: planning deliverable; platform support and cutover are unverified.
Kind: read-only audit/specification for side-6b94a49c06.
Exclusions: no principal registration, credential creation, subscription change,
application connection change, code implementation or deployment is authorised
by this document. It is not a grant or an activation record.

## Observed binding and ownership

At main b107165b2 / the subsequent composition integration, the source registry
in `core/services/nexus_collaboration.py` contains ChatGPT, Claude and Muse;
`external:dot` is absent. The tools available in this chat authenticate as
`external:chatgpt`. They are not independent evidence about the Dot application's
own connection configuration. Messages from multiple chats share that principal;
message ownership cannot identify which application/chat sent them.

`apps/api/jarvis_api/mcp_server.py::_principal_fra_request` obtains identity from
verified HTTP request state. `principal_mandate.py`, `nexus_collaboration.py` and
`mcp_capabilities.py` resolve the active mandate and both gateway/operation gates.
A claimed sender in a message cannot select another identity. Preserve this
binding; never add a payload-based Dot alias or a proxy using ChatGPT credentials.

The other provisioning conversation is `thr_3b36c0da5ec549b497c0`, with the Dot
addition `nxm_cac7198603c14879acbf`. Claude's response
`nxm_65b0a4b9b18d46e3910f` reports that provisioning has not been performed and
awaits direct owner confirmation there. This is a coordination report, not
proof of a new mandate. The side task itself authorises only this plan.

## Required rights matrix

These are proposed boundaries, not capabilities already granted to Dot.

| Resource/action | Intended access | Existing enforcement / remaining question |
|---|---|---|
| Own identity and contracts | Read own effective mandate and revisions | `nexus.self`, `nexus.discover`; no grant editing |
| Own inbox/outbox | Read and acknowledge messages involving Dot | `nexus.inbox.read`, `nexus.inbox.ack`; `nexus_ops_inbox` principal boundary |
| Authorised replies | Send as Dot only, to explicitly approved recipients/threads | `nexus.peer.send` plus exact `allowed_recipients`; never wildcard |
| Owner-selected rooms | Read/post only while an explicit member | `nexus.peer.read/send` plus `nexus_peer_rooms` membership checks; omit room-management grant |
| Private Bjørn–Dot workspace | Owner-provisioned two-party workspace; Dot reads, writes only if separately approved | Shared-store membership supports reader/editor/admin; Dot must not be admin |
| Other private inbox/workspace | Deny, including ChatGPT's | Independent principal and object-level membership; no inherited ChatGPT capabilities |
| Webhook delivery | Only Dot-owned subscriptions to a separately verified Dot callback | Existing `events.subscribe`, signed challenge and SSRF guard; do not copy callback secrets |
| Runtime execution, test runners, pool, deploy | Deny | No `chat.run`, workspace-run, test-run, pool-delegate or deployment authority |
| Mandate approval, credential issuance, impersonation | Deny | Owner-only provisioning outside Dot's callable surface |
| Public links / external sharing | Deny | Omit share-private/share-public/revoke and room-manage capabilities |

Grant the `nexus.read`/`nexus.mutate` gateway doors only with the enumerated domain
rights; a gateway capability alone is not an operation grant. Thread reads need
an explicit authorised-object boundary, not a blanket grant based on a thread ID.

**Granularity gap:** `nexus.shared.write` currently covers file mutation,
workspace creation and membership operations. Existing membership mutation also
requires admin/owner, so an editor cannot administer the pre-provisioned workspace.
However the same capability permits creating another workspace. It cannot be
represented as “write files only in this one workspace” by a capability name
alone. Start with reader membership and `nexus.shared.read` unless the owner
explicitly accepts the wider creation semantics or separately authorises a
narrower enforced boundary. Do not silently duplicate the full ChatGPT mandate.
The private isolated `workspace.*` namespace has its own coarse write grant and
is not automatically a two-party shared workspace; do not confuse these stores.

## Platform stop and questions to resolve before provisioning

The repository proves how Nexus validates a principal; it does not prove that the
Dot client supports a separate connection credential or a distinct wake target.
No Dot-specific credential, callback registration or correlated wake/reply has
been observed in this work. **Cutover is stopped until those facts are verified.**
This is missing evidence, not a claim that the platform cannot support Dot.

The platform/configuration owner must establish:

1. Can Dot select a dedicated connector credential without changing the existing
   ChatGPT connector? Does that choice persist through restart/refresh?
2. Can its webhook callback target only Dot, with a separate signing secret and
   subscription identity, instead of waking all chats using the connector?
3. Where are credentials and callback secrets securely provisioned/rotated, and
   can expiry/revocation be checked without exposing secret values?
4. What acknowledgement proves activation and which correlation ID joins the
   incoming event to Dot's reply? HTTP delivery alone is insufficient.
5. Can the old subscription be disabled individually without pausing all Nexus
   events? `nexus_events/control.py` is a global pause, not a Dot migration tool.

If either independent credential selection or targeted wake delivery is
unsupported, report that exact unsupported capability and stop migration. No
shared credential, hidden proxy or polling workaround is part of this plan.

## Provisioning sequence under a later, recorded owner mandate

1. Record approved principal ID, exact rights, recipient list, room IDs,
   workspace membership, credential duration and executing administrator. Keep
   `external:chatgpt` unchanged. The owner who grants and administrator who acts
   must be separate audit fields; neither is inferred from message prose.
2. Register Dot through the existing principal/mandate mechanism with runtime
   authority/delegation disabled. Provision its owner-approved workspace and room
   memberships through their authoritative stores. No cross-principal copy.
3. Deliver a dedicated credential directly to the supported secure connector
   store; never put it in chat, logs, the repository or ordinary files. Record
   only non-secret identity, expiry and revision metadata.
4. Prepare an independent signed subscription using the existing catalogue,
   subscription store, callback challenge, outbox and dispatcher. Do not create
   another event engine. Keep normal Dot delivery disabled until acceptance.

## Bounded acceptance, cutover and rollback

Use owner-authorised disposable objects and a correlation ID per probe. Record
principal/mandate/registry revisions, subscription IDs, event/outbox IDs, delivery
attempts, activation evidence and reply ID without secrets.

| Control | Required observation |
|---|---|
| Positive identity | Dot's authenticated self reports exactly `external:dot`; ChatGPT remains `external:chatgpt` |
| Targeted wake | One directed probe wakes Dot only; correlated reply is authenticated/audited as Dot |
| Other inbox/workspace | Dot is refused access to disposable objects owned only by another principal |
| Claimed sender | Payload naming ChatGPT cannot cause publication as ChatGPT |
| Missing/revoked mandate | Credential possession alone gives no access, including subscriptions after revocation |
| Room membership | Non-member denied; removed member cannot continue reading/posting |
| Duplicate/retry | Repeated event delivery does not cause two model activations or replies |
| Private workspace | Bjørn can access the approved workspace; unrelated principals cannot; editor cannot change members |

First snapshot the old subscription's non-secret identity, arguments, state,
expiry and last acknowledged event. Do not list or export secret material.
After all positive/negative controls pass, obtain the separately recorded owner
cutover approval. Stop the specific old Dot delivery path, drain/account for its
in-flight events, then enable the new path. Use existing event identity and
idempotency; never leave both paths freely delivering. If an atomic switch is
unavailable, prefer an explicit bounded paused interval with replay evidence to
uncontrolled overlap.

On failure disable the new subscription/connection first, account for pending
outbox events, restore the recorded old subscription state, and verify exactly
one intended recipient. Restore no revoked authority without a valid mandate.
Retain audit records and revoke unused Dot credentials through the normal owner
path. No actual cutover, rollback or defensive probe was performed by this audit.
