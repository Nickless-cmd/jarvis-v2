# Nexus standalone read-only client

Initial vertical slice for side-394928f48f. It is an independent Vite build at
/nexus-client/; it does not bundle Desk, Electron or a second auth/task store.
The shared read transport is packages/nexus-client/client.js, available to a
later Desk plugin. That plugin is not implemented by this slice.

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

Inbox, rooms, latest tasks and scoped participants use nexus_read. Message and
room bodies render as text. Delivery, read and model-activation status are separate;
absent status and peer availability remain unknown. Server denials are shown as
errors, not an empty successful list. Lists are limited to the newest page where
the server offers that ordering; filtering applies only to displayed rows.
Polling occurs every minute while visible, pauses while reading a conversation,
and backs off to two minutes after failure. Logout/navigation discard stale results.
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

This is not full standalone v1. Pagination, event subscriptions/reconnect-resync,
thread navigation, file/revision and review panels, organization navigation,
assignment/admin/approval mutations, resource audit views, screen-reader/mobile
device QA and a real second production principal E2E remain open. No human
production login or native/mobile Desk acceptance is claimed. Responsive CSS and
keyboard labels are implemented, but they are not a substitute for device QA.
