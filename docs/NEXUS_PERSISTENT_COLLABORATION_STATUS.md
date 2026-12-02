# Nexus persistent collaboration — Phase A survey and gap map (2/12-2026)

Specification: `docs/superpowers/plans/2026-12-02-nexus-persistent-external-collaboration.md`
(Bjørn's text, verbatim; the copy in side task `side-5fdee63d5b` is truncated at 12,000 characters, mid-section 16).

Words used below mean different things and are kept apart: **implemented** (code exists),
**statically verified** (read, not run), **tested** (a test runs it), **observed in operation** (seen on CT105).

## 1. What exists today

| Piece | State | Evidence |
|---|---|---|
| `apps/nexus_sandbox/server.py` | implemented, **observed in operation** | A stdio MCP child with two tools (`sandbox_get_nonce`, `sandbox_append_note`); imports nothing from `core`; writes one directory and `calls.jsonl`. |
| `tunnel-client.service` | implemented, **observed in operation** since 22:02 CET | Hardened unit: `DynamicUser`, `LoadCredential`, `NoNewPrivileges`, empty capability set, `ProtectSystem=strict`, `ProtectHome=read-only`, `PrivateTmp`, `MemoryDenyWriteExecute`. The sandbox is a stdio child with a scrubbed environment (`nexus-sandbox-run`). Health on `127.0.0.1:8099`. |
| `core/services/nexus_collaboration.py` (942 lines) | implemented, tested | `EXTERNAL_PRINCIPALS` register (one entry, `external:chatgpt`), `resolve_external` (fail-closed, no role fallback), runtime `revoke_principal`, hash-bound proposals, `nexus_hand_over` owner-only. |
| MCP tools on the house surface | 6 implemented | `nexus_proposal_submit`, `nexus_proposal_edit`, `nexus_proposals`, `nexus_proposal_read`, `nexus_task_status`, `nexus_hand_over` (owner-only). |
| `tests/test_mcp_real_transport_a1.py` | tested | Real FastMCP transport + real middleware; external principal reaches the surface. |

The tunnel today forwards to the **sandbox**, not to the house MCP surface. That is the intended Phase A boundary.

## 2. Phase A findings

1. **The sandbox audit trail is verifiable from our side.** `/var/lib/private/tunnel-client/nexus-sandbox/calls.jsonl`
   (9 lines at survey time). At 21:17Z a fresh `sandbox_get_nonce` (`7ec2cef6446f26e2`) was followed at 21:17:41Z by a
   `sandbox_append_note` whose `kobling` equals that correlation id — the §17 "fresh read, correlated write" shape — and the
   client journal (`journalctl -u tunnel-client`) shows the matching forwarded commands. **Observed once, by a client acting through
   ChatGPT; not yet repeated as an automated scheduled run.**
2. **The HTTP 409 could not be reproduced from our side.** There is no `409`/`conflict` line in the `tunnel-client` journal for this
   unit. One unrelated finding in the same journal: a pydantic validation error for an MCP method `server/discover` the sandbox's
   FastMCP does not know. It is a client probe, not a security event, and is harmless to the isolation.
3. **Credential duplication.** The runtime API key exists in three places: `/etc/tunnel-client/control-plane.key` (root 0600, the unit's
   source), `~/.jarvis-v2/config/runtime.json` (`openai_api_key`), and the conversation in which it was shared. The first two hash
   identically. **Rotation (§23) is therefore not a single-file change** and is an operator action at the OpenAI platform; after it,
   both copies must be replaced. Nothing here rotates it.
4. **Same tunnel id, one client only.** A second `tunnel-client` bound to `tunnel_6b10…` would collide with the unit (same health port
   `8099`, same tunnel). A second profile was created and removed during this survey without ever being started.
5. **Isolation limits are written down, not hidden.** The unit's own comments state that sandbox and client share a uid and network
   namespace (defence in depth, not an OS boundary), and that a future revision needing a real boundary must give the sandbox its own
   unit reached over a socket. That is the correct basis for §13/§14 (test execution) and must not be forgotten there.

## 3. Capabilities: declared versus implemented

`EXTERNAL_CAPABILITIES` is a closed set of 13. Six tools exist; most read capabilities are declared only.

| Capability | Declared | Has a tool | Needed for spec § |
|---|---|---|---|
| `proposal.submit`, `proposal.edit_own` | yes | yes | 4 (own tasks), 15 |
| `collaboration.read` | yes | yes (`nexus_proposals`, `nexus_proposal_read`, `nexus_task_status`) | 4, 16 |
| `central.read` | yes | **no** | 8 |
| `runtime.read` | yes | **no** | 9 |
| `evidence.read` | yes | **no** | 7, 11, 12 |
| `workforce.read` | yes | **no** | 7 |
| `decisions.read` | yes | **no** | 8, 19 |
| `tasks.read` | yes | **no** | 4 |
| `outbox.read`, `results.read` | yes | **no** | 5, 6, 12 |
| `message.propose`, `review.propose` | yes | **no** | 5, 6, 19 |
| repository read, test run, workspace, patch proposal, review contract, inbox | **no** | no | 10, 13, 14, 15, 19 |

## 4. Reusable read surfaces (Phase B inputs)

`apps/api/jarvis_api/routes/central.py` (prefix `/central`) has 20 GET surfaces and 4 mutations.

* **Read, candidates for reuse:** `central-state`, `realtime`, `timeseries`, `diagnostics`, `providers`, `cost`, `agents`, `agents/work`,
  `council`, `shadow-review`, `mind`, `nerve/{nerve}`, `tool-infra`, `memory-state`, `infra-state`, `inner-state`, `relation-state`,
  `self-state`, `daemon-state`, `stream`.
* **Must NOT be exposed (spec §2):** `POST /central/command` (the general dispatcher), `POST /central/nerve/{nerve}/toggle`,
  `POST /central/agents/{id}/cancel`, `POST /central/agents/{id}/pause`.

Reuse means calling the underlying service functions behind a read-only wrapper with the Nexus capability gate and per-object scoping,
not forwarding the HTTP route with an owner token.

## 5. Spec section → status

| § | Topic | Status |
|---|---|---|
| 3 | Persistent principal | partly implemented: one register entry; no per-client credentials, no client attribution beyond the token |
| 4 | Side tasks | submit/edit own proposals implemented; read-all, search, history, relations, delete (dismissed) **not** |
| 5, 6 | Inbox, dedicated Nexus inbox | not started; the existing `inbox` / session-inbox is to be reused |
| 7, 8, 9 | Agent Pool, Central, Runtime reads | not started (capabilities declared) |
| 10, 11, 12 | Repository, session/run, artifact inspectors | not started |
| 13, 14, 15 | Test execution, workspace, patch proposals | not started; needs a real isolation boundary (see finding 5) |
| 16 | Persistent collaboration context | not started |
| 17 | Automatic communication | sandbox read+correlated write observed once; scheduled-run feasibility **not** established |
| 18 | Urgent triggers | not investigated |
| 19 | External review contract | not started |
| 20 | Capability discovery | not started |
| 22–24 | Resource awareness, security, observability | partial: fail-closed principal and revocation exist; observability, kill switch surface, rate limits, idempotency not verified |

## 6. Open decisions for the owner (not assumed)

1. Which approval governs pointing the tunnel at the **house** MCP surface instead of the sandbox (`docs/NEXUS_CLIENT_CONNECTION.md`
   says internet exposure needs separate written approval).
2. How ChatGPT authenticates to the house surface through the tunnel: the tunnel client's default profile expects OAuth/DCR metadata,
   the house surface uses per-identity bearer tokens.
3. Credential rotation, as an operator action at the OpenAI platform.

## 7. MCP Events addition (2/12-2026)

Specification read: <https://developers.openai.com/plugins/build/mcp-events> and the reference server
<https://github.com/hookdeck/mcp-events-outpost-demo>. Summary of what a server must do: declare `capabilities.events`,
answer `events/list`, `events/subscribe`, `events/unsubscribe`, persist subscriptions, verify the callback with a signed
challenge, then POST signed Standard Webhooks to the callback (HTTPS only, no redirects, 10 s, 256 KiB, blocked private/CGNAT
ranges, dial the validated IP while verifying the hostname). The SDK has no MCP Events support; the demo registers custom handlers.

### 7.1 Is the private tunnel transport able to carry events? (measured, not assumed)

| Question | Result | How |
|---|---|---|
| Does the current server advertise `events`? | **No.** `initialize` returns tools/prompts/resources/logging/experimental only. | Local stdio probe of `/opt/nexus-sandbox/server.py` (FastMCP 3.2.2, mcp 1.30.0), protocol `2025-06-18`. |
| Does it answer `events/list|subscribe|unsubscribe`? | **No.** All three, and `server/discover`, return `-32602 Invalid request parameters` (the SDK's request union rejects unknown methods before any handler). | Same probe. |
| Does `tunnel-client` know events? | **No trace.** No `events/*`, `webhook`, `subscribe` in its help topics or binary strings. It forwards MCP commands generically and understands MCP `2026-07-28` (stateless, `server/discover`). | `strings` + `help` on `/opt/nexus-sandbox/bin/tunnel-client` v0.0.21. |
| Will OpenAI's control plane route `events/*` through a private tunnel? | **Unverified.** The specification does not mention private tunnels. Needs one real round trip from ChatGPT Work to a server that advertises `events`. | Not testable from our side. |
| Where do webhooks travel? | **Not through the tunnel.** Our server POSTs directly to ChatGPT's HTTPS callback; the tunnel is only the MCP request path. | Specification. |

Consequence: event support is entirely the server's job and today the sandbox is not that server (and must not become one: it
imports nothing from `core` by design). The event surface belongs on the house MCP surface, behind the principal gate.

### 7.2 Built (tested, not yet connected to a transport)

`core/services/nexus_events/`: `signing` (byte-identical to the official `standardwebhooks` 1.4.1 library on a pinned vector),
`callback_guard`, `catalog` (the six requested types), `subscriptions`, `outbox`, `emit`. A new capability `events.subscribe`
is added to the closed set and to `external:chatgpt` — a deliberate mandate change for the owner to confirm.
Tests: 125 across six module files, with 26 mutations each turning at least one red. **Not connected:** no JSON-RPC handling of `events/*`, no
`capabilities.events` announcement, no dispatcher thread, no producer calling `emit`, no inbox fallback.
