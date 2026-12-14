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

### 7.2 Built and connected (tested; NOT yet deployed or observed against OpenAI)

`core/services/nexus_events/`: `signing` (byte-identical to the official `standardwebhooks` 1.4.1 library on a pinned vector),
`callback_guard`, `catalog` (the six requested types), `subscriptions`, `outbox`, `emit`, `rpc`, `asgi`, `dispatcher`.
Connected: `/mcp` is mounted as `EventsLayer(mcp_app)` (verified on the real app); the dispatcher thread starts inside the
`runtime_services_enabled` block. A new capability `events.subscribe` is in the closed set and on `external:chatgpt`
(approved by the owner 3/12-2026).

**The entry layer** answers `events/list|subscribe|unsubscribe` itself (the SDK rejects them with `-32602` before any handler),
judging only from the principal the auth layer set on `scope["state"]`; advertises `capabilities.events` in `initialize` only to a
principal holding `events.subscribe`; and forwards everything else untouched. It was tested in front of a REAL FastMCP app, which found a
defect in its first version: answering `http.disconnect` right after the body made Starlette cut every SSE response short, for principals the layer
does not even touch. Fixed (the real `receive` is deferred to) and locked by a byte-identity test. `server/discover` (MCP `2026-07-28`) is deliberately
not implemented: the SDK does not know it and the client falls back to `initialize`, as it does against the sandbox today.

### 7.3 Not yet done for the first vertical slice

* Deployment, and pointing the private tunnel at the house surface. **The tunnel still forwards to the isolated sandbox.**
* The first authentic `events/subscribe` from OpenAI through the private transport (the milestone; cannot be started from our side).
* A Jarvis-side producer that calls `emit` (an owner-only MCP tool or a Jarvis tool; the latter changes his prompt surface and needs a decision).
* The correlated reply through Nexus, and the state machine produced / queued / delivered / accepted / woken / processed / answered (today we
  can prove queued and delivered-to-a-callback; "woken" and "answered" need the real client).

## 8. GPT's review of `188587ae8`: verified against code and runtime, then fixed

All three were **reproduced** before any change (reproduction script kept at `docs/audits/data/2026-12-03-nexus-events/repro_nx.py`).

| Finding | Reproduction (before) | Fix | After |
|---|---|---|---|
| 1. Secrets not private from creation | The temp file is created `0644` just before `os.replace`; `~/.jarvis-v2` and `state/` are `0775` on CT105, so other users could read it in that window. A `chmod` failure was only a warning. | `state_store.save_json_private`: temp created `0600` with `O_EXCL|O_NOFOLLOW`, `fsync`, replace, **fails closed** (`PrivateStoreError`), temp removed in `finally`; `load_json_private` tightens or refuses a loose file. No backups are made; leftovers are the `.lock` (no content). | temp `0600`; a planted symlink at the temp name is not written through |
| 2. Rate limit race | 8 processes x 10 events, limit 30: **37 queued** | `outbox.enqueue_event` does de-duplication, rate limit and insert in ONE cross-process critical section | exactly 30 |
| 3. Dispatcher concurrency | 4 concurrent dispatchers: **148 deliveries of 37 events (111 duplicates)** | Rows are claimed under a lease (`claim_due`); a finisher whose lease was taken over is discarded; the attempt is counted at claim time so a crash loop ends `dead`. Safe with several dispatchers; the single start is tidiness. | 30 deliveries of 30 events, 0 duplicates |

Semantics kept: **at-least-once**, stable `eventId` and identical body across retries and across recovery after a dispatcher crash, fresh
timestamp and signature each attempt. We do not claim exactly-once: a crash between the subscriber accepting a delivery and us recording it redelivers.
Tests: real multi-process tests (the race window is widened so a missing lock always shows; two earlier mutants that removed the lock initially
survived, which is why), crash-mid-delivery, lease expiry, stale finisher, attempts exhaustion. Observation to keep: `~/.jarvis-v2` and `state/` being `0775`
on CT105 is a house-wide condition; this work does not change it.

## 9. ChatGPT -> Jarvis' inbox (3/12-2026, owner request: "make sure GPT can send to his inbox")

`core/services/nexus_inbox.py` + MCP tools `nexus_inbox_post` and `nexus_inbox_status` (capabilities `message.propose` / `collaboration.read`, declared).
The post goes through the EXISTING `inbox_state.registrer_kilde`: owner `ukendt`, never `kraever_handling`, never able to start a run, kind `nexus`
deliberately NOT in `IKKE_GATENDE_KILDETYPER` (that set is re-opened by its source; an external sender must not re-open what Jarvis dismissed).
The row carries only a labelled, bounded summary; the full text is a `0600` file referenced by `output_sti`. Priority is a label and is capped at
`normal` for inbox importance. Idempotent per principal+key (same key, different content is refused), rate limited, capped when unprocessed,
and a registration failure is kept as `delivery_failed` and completed by the retry. 30 tests against a real sqlite inbox, 12 mutations.
**Deviation from "reuse the existing inbox" for the dedicated Nexus inbox (Jarvis -> ChatGPT):** the existing inbox is a user-keyed provenance
ledger and cannot address an external principal; that direction stays a Phase C item.

## 10. Central gateway built (3/12-2026; deployment not measured here)

`central_discover`, `central_read` and `central_message` are additive tools on the narrow `/nexus` FastMCP surface. The gateway has a
closed catalog of 31 named areas backed by the existing Central/Mission-Control projection builders; it performs no HTTP forwarding,
accepts no caller-selected module/function/URL/arguments, and never exposes `/central/command` or an owner token. Unknown areas fail
closed and publish `nexus.central_denied`. Projection output is recursively reduced before return: credentials, secrets, bearer/API
tokens, callback/network locations, filesystem paths and user-identifying/private-content fields are removed.

The capability names are `nexus.central.read` and `nexus.central.message`. The old broad `central.read` grant was removed from external
mandates and is explicitly forbidden there, so an external token cannot bypass the gateway through the house MCP Central tools.
Household-role tests cover every role; only owner's wildcard and an active Nexus principal mandate can reach the new tools.

`central_message` delegates to the existing `nexus_inbox.post_to_jarvis` path. It therefore keeps verified principal, provenance,
lineage, idempotency, rate limits and private body storage, remains `kildetype=nexus`, never carries `kraever_handling`, and cannot
dispatch/start a run. Focused Nexus/MCP verification at implementation time: 169 passed. A live all-projection smoke was not valid in
the isolated worktree because existing projection builders attempted maintenance/audit writes to the read-only runtime state; real
deployment projection execution remains to be measured.

## 11. GPT's second review (`a577d1f66`): four static observations, MEASURED first, then fixed (3/12-2026)

The three earlier fixes were confirmed present. The four new observations were reproduced before any change (`maal_fire` run, numbers below).

| Observation | Measured (before) | Fix | After |
|---|---|---|---|
| Slow callbacks vs. the 120 s lease (20 rows claimed at once, delivered one by one) | at 10 s per delivery a second dispatcher could take **8 of the 20 rows** before the first reached them | `dispatch_due` claims ONE row at a time, just before delivering it | a lease starts when its delivery does; no row delivered twice with a run that outlasts the lease |
| `deliver_claimed` returned `delivered` after `_finish` had discarded the result | the tally counted a result the store never accepted | the outcome is `superseded` and is counted separately | tally shows `superseded`, never `delivered` |
| Event de-duplication global on `event_id` | the same logical event to two principals: first `queued`, second **`duplicate`** | the event id is scoped by recipient | both are queued; a retry for the same recipient is still `duplicate` |
| Crash consistency between body file, index and the SQLite inbox | crash after the SQLite registration and before the index save: the retry made **a second message (2 files, 2 inbox rows)** | write-ahead: the message is reserved in the index first (`registering`), then the file, then the inbox row, then `pending`; every step is repeatable | a crash at any of four points is finished by the retry as exactly one message, one file, one inbox row |

A finding made while building the owner tools: reusing the capability name `events.read` would have let a household `member` and `partner` read the Nexus subscription and
outbox metadata, because those roles already hold that name for the house event stream. The tools use `nexus.events.read` and `nexus.events.emit`, which only the owner role holds
(a test over every role asserts it).

## 12. The narrow surface, the tunnel switch and the rollback (built; deployed and observed per the notes in section 13)

* **`/nexus`** (`apps/api/jarvis_api/nexus_surface.py`) is a SEPARATE FastMCP instance with only the seven external Nexus tools (`nexus_proposals`, `nexus_proposal_read`,
  `nexus_proposal_submit`, `nexus_proposal_edit`, `nexus_task_status`, `nexus_inbox_post`, `nexus_inbox_status`). Not `nexus_hand_over`, nothing `jarvis_*`. A guard refuses (403) every
  principal that is not a registered, active external Nexus principal, **the owner's token included**. The same `CapabilityGate` still judges every call.
* **Principal binding.** `tunnel-client` injects `Authorization: Bearer <token>` from a root-owned credential file into every forwarded request. The token is revocable
  (`nexus_collaboration.revoke_principal`, effective on the next request) and expires. The house surface `/mcp` is unchanged and is NOT what the tunnel points at.
* **Discovery (`server/discover`)**, only on `/nexus`: lists only the protocol versions the SDK speaks (it does not speak 2026-07-28), advertises `events` only to a principal holding `events.subscribe`,
  `cacheScope: private`. Minimal on purpose: a client that reads it proceeds with the classic `initialize` handshake, which is the fallback it already uses.
* **Rollback.** `scripts/nexus_tunnel_target.sh` (installed as `/opt/nexus-sandbox/bin/nexus-tunnel-target`): `status`, `house`, `sandbox`. `house` adds one drop-in, runs a PREFLIGHT (the surface must accept the very
  token first), switches, waits for the unit's health and **rolls back by itself** if it is not healthy. `sandbox` removes the drop-in and restores the original target. The sandbox
  installation, the original unit and the control-plane key are not modified.
* **Owner tools** (house MCP, owner role only): `nexus_events_emit_probe` (the first event producer: a harmless `nexus.message.created` probe whose payload carries facts only) and
  `nexus_events_status` (outbox, dead letters, subscriptions without secrets or callback paths, and a stage-by-stage `trace`).
* **The trace separates** produced / queued / delivered (the callback answered 2xx) / **woken (reported as unknown, never inferred from a 200)** / answered (a Nexus message with the same
  correlation id arrived: the only evidence of a wake).

## 13. First authentic OpenAI contact through the private tunnel (3/12-2026, observed)

**Observed in the server log, with discovery OFF on `/nexus`.** Per attempt, in this order: `server/discover` -> HTTP 400 (the SDK's own refusal, "Missing session ID") -> `initialize` 200 ->
`notifications/initialized` 202 -> `tools/call sandbox_get_nonce` -> refused by the capability gate (`ukendt værktøj … ingen deklareret autorisationskontrakt`, audited, fail-closed) -> 200 with the error result.
So the client **does fall back to `initialize` over HTTP**, and the surface's gate behaves as designed. It never called `tools/list`: it used its cached tool list (the isolated sandbox's two tools), which is why
the Work conversation still shows only `sandbox_get_nonce` and `sandbox_append_note`. The cached list must be refreshed in the ChatGPT client; nothing on our side can do that.

**What OpenAI's client sent in `server/discover`** (logged `_meta`, 3/12 06:09:48):
`protocolVersion: 2026-07-28`; `clientInfo: {name: "openai-mcp (Codex)", version: "1.0.0"}`; `clientCapabilities: {experimental: {"openai/visibility": {enabled: true}}, elicitation: {form: {}, url: {}},
extensions: {"io.modelcontextprotocol/ui": {mimeTypes: ["text/html;profile=mcp-app"]}, "openai/elicitation": {userVerification: {}}}}`. **It declares no `events` client capability.** Whether that matters for
`events/subscribe` is unknown; it is recorded because it is the first hard fact about the client, and a reason not to assume the events feature rides on the same handshake.

**The earlier refusal.** With our own `server/discover` answer enabled, the same client called it "inconsistent" and stopped. Untested hypotheses: serverInfo version `1` versus `3.2.2` in the tunnel client's own `initialize`;
capabilities `{tools, events}` versus the richer `initialize` capabilities; `supportedVersions` without the requested `2026-07-28`.

**Still unproven:** that a Work conversation can create a subscription through `events/subscribe`, that the callback handshake completes, and that a webhook wakes the conversation.

## 14. After the owner refreshed the connector (3/12-2026, observed 06:54 CET)

The audit trail (`nexus.events_call`) shows **`events/list` called by OpenAI's client and ALLOWED** (05:54:04Z): the client has seen the event capability through the private tunnel (announced in the classic `initialize`, discovery being
off) and asked for the list. This is the first proof that the transport carries `events/*` from OpenAI. In the same attempt the client no longer called the stale sandbox tool (no gate refusal), so its tool list was refreshed.
**Still no `events/subscribe`**: no subscription exists. Whether Work will subscribe, and with what callback, is decided by the conversation, not by us. The surface now logs one line per request (method, id, principal, and for `tools/call`
the tool name only; never arguments), because the HTTP access log could not show what a client did between requests.

## 15. The first real subscription and the first delivered probe (3/12-2026, observed; CET)

| time | what | stage |
|---|---|---|
| 07:02:35-37 | OpenAI (Dot / Work) `initialize` + **`events/subscribe`** for `nexus.message.created` through the private tunnel; our handshake to `connectors.api.openai.com` completed; subscription stored, valid 24 h | subscribed, **callback verified** |
| 07:03:53 | owner tool `nexus_events_emit_probe` (correlation `probe-foerste-vaekning-20261203-070353`), through `/mcp` with a short-lived owner token | produced, queued |
| 07:03:54 | dispatcher (runtime process) delivered the signed webhook; the callback answered **HTTP 200** (0.79 s after production) | delivered / **accepted** |
| 07:04:16 | OpenAI sent **`events/unsubscribe`** (22 s after the accepted delivery); the subscription is gone | **not explained** |
| — | no `tools/call`, no `nexus_inbox_post`, no correlated reply | **answered: no** |

**RESOLVED by the owner's report (3/12-2026, same day).** Dot (the Work conversation) **was woken and answered in the chat**: it received `nexus.message.created` at 07:03:55 CET, the run started at 07:04:05, and it replied
about the same probe (`probe-foerste-vaekning-20261203-070353`, event `evt_b263e92a1b3855b76d60cff5`). The owner himself **paused the test at 07:04:14** (it had been set up for one probe), and that is what produced the `events/unsubscribe` at
07:04:16. So the unsubscribe is explained by the owner's own cleanup, not by the platform dropping the subscription, and hypotheses (a)-(c) above are moot.

**Proven now:** Jarvis -> Nexus event -> durable outbox -> signed webhook -> OpenAI (accepted, 200) -> an existing Work conversation woken, without polling. Timings: produced 07:03:53, accepted 07:03:54, received 07:03:55, run started 07:04:05
(about 12 s from production to a running conversation).
**Evidence class:** the wake is confirmed by the OWNER observing his conversation, not by our own system; `trace` still (correctly) reports `woken: unknown`, because nothing on our side can observe it.
**Still NOT proven:** the return path Dot -> Nexus (the reply went to the chat, not through `nexus_inbox_post`), so no correlated message reached Jarvis' inbox and `answered` is still false; and whether a subscription survives several probes (this one was paused after one on purpose).

## 16. Test 1 and 2 (autonomous response under a standing mandate, and persistence): the series runner

`core/services/nexus_events/probe_series.py` + `scripts/nexus_probe_series.py`. Three probes with separate correlation ids go through ONE subscription, strictly one at a time: the next is emitted only when the previous was answered
or has reached its documented timeout (300 s by default). The runner never talks to the conversation, resets, retries or hides anything, and never touches the subscription; it starts only when a live subscription exists AND the owner has opened the gate file
(`~/.jarvis-v2/nexus/probe-series.go`, "the conversation confirmed the subscription"). It records per probe: event id, subscription id, emit time, accepted-webhook time and HTTP status, delivery attempts, each receipt (message id, received time,
`reply_to`, the idempotency key the sender really used, thread), the receipt count (a second receipt is flagged as a duplicate), the inbox row's authority (owner, demands-action, importance) and whether its kind can start a run, and the latencies.

**What this acceptance does and does not show.** It shows *automatic response under a standing mandate*: a subscription the owner's Work conversation holds, a probe produced by an owner tool, and a receipt sent under the conversation's standing instruction.
It does NOT show *independent initiative from the Central* (Jarvis deciding by himself to send a message); that is tested separately. The probe producer here is still an owner tool.

### 16.1 Result (3/12-2026, 12:30-12:32 CET; raw reports and log in `docs/audits/data/2026-12-03-nexus-events/`)

Three probes through ONE standing subscription (`sub_8874ad7a6b19...`, verified 09:25 CET, valid 24 h), strictly one at a time, **no help to the conversation between emission and receipt**.

| probe | event | delivery | emitted -> accepted | accepted -> receipt | emitted -> receipt | receipts | idempotency key used | inbox row |
|---|---|---|---|---|---|---|---|---|
| ...-1 | `evt_b406de5b...` | 1 attempt, 200 | 1.9 s | 14.4 s | **16.3 s** | 1 | `kvittering-<correlation id>` | owner unknown, no demand, cannot start a run |
| ...-2 | `evt_dcb8589d...` | 1 attempt, 200 | 2.5 s | 47.9 s | **50.5 s** | 1 | `kvittering-<correlation id>` | same |
| ...-3 | `evt_084e3248...` | 1 attempt, 200 | 3.0 s | 11.9 s | **14.9 s** | 1 | `kvittering-<correlation id>` | same |

**Observed:** 3 of 3 answered, each with exactly one receipt (no duplicate), `reply_to` = the probe's message id, the idempotency key exactly as instructed, sender `external:chatgpt`, type `answer`. The runner was strictly
sequential, and the same subscription id was live at the start and at the end (it survived). Every inbox row is `nexus` / owner `ukendt` / `kraever_handling: False` / importance `normal` / kind cannot start a run.
**Report kept in full, including the failed first run:** the first runner (started 07:40) waited for the gate and timed out at the end of its wait with no probe sent (`probe-series-20261203-074033.json`, gate: timeout). It is not deleted.

**What was NOT observed and must not be inferred:**
* **Dot's stated limit of two runs per hour did not show up**: three runs happened within about two minutes. Either the limit is not what was stated or it counts something else; the per-probe timeout (3900 s, chosen to cover a possible wait for a free run) turned out unnecessary. This says nothing about sustained traffic.
* **Persistence over time**: the subscription survived three probes inside two minutes. Its 24 h expiry (`refreshBefore`) and whether OpenAI refreshes it before then have not been observed.
* **Idempotency of redelivery** (the same `eventId` delivered twice) and **recovery after a controlled drop** were not part of this run.
* **Independent initiative from the Central** was not tested: every probe was produced by an owner tool. This is automatic response under a standing mandate.

## 17. Groundwork for Tests 3-5: redelivery, a reversible delivery pause, the lifecycle journal (implemented and tested; not yet observed in operation)

Approved by the owner: Test 3 (idempotency on redelivery), Test 4 (recovery after a controlled, reversible interruption), Test 5 (does the subscription renew itself before its 24 h expiry, WITHOUT creating a replacement).
What had to exist before those could be run honestly, all additive:

* **Per-attempt log in every outbox row** (`log`, bounded to 40): state, attempt number, HTTP status, error, time, redelivery count. No delay or error exists only in a log file.
* **`outbox.request_redelivery(event_id)`**: flips a *delivered* row back to pending with the SAME event id and body (fresh signature timestamp), counts `redeliveries`, keeps the earlier log. Owner tool `nexus_events_redeliver`.
* **`control.py` delivery pause** (owner tool `nexus_events_control`: pause / resume / status). While paused events are still accepted and queued; the dispatcher sends nothing; resume delivers what waited, unchanged. Durable (`nexus_events_control`), visible as `delivery_paused` in the outbox snapshot. It is a transport interruption, not a revocation of a principal or a credential.
* **Lifecycle journal** (`nexus_event_lifecycle`, append-only, bounded, no secrets, no callback path): created / refreshed / unsubscribed / removed / expired, with the id and `refresh_before` each time. The dispatcher tick notes an expiry once. "Did it renew, did the id change" is therefore answered from the journal. Test 5 uses ONLY this passive record: no subscription is created or replaced by us.
* `nexus_events_status(event_id=...)` returns the full per-attempt rows of one event.

**Tested:** `tests/test_redelivery_control_lifecycle.py` (7 tests) and the 386-test Nexus/MCP set; six mutations (ignore the pause, redelivery that does not re-queue, redelivery counter, expiry journaled every tick, refresh logged as create, no attempt log) each turned a test red.
**Layers the Test 3 report must keep apart:** (1) transport idempotency: OpenAI's HTTP answer to the same `eventId`; (2) client processing: whether Dot was activated again (the owner observes this; we cannot); (3) Nexus idempotency: repeated `nexus_inbox_post` calls and the number of persisted receipts before and after.

## 18. The operation registry and the gateway tools (3/12-2026; built, tested, NOT yet observed in operation)

The consolidated contract's §2-§4, built in commit `ee51f3a87`.

* **One authoritative registry** (`core/services/nexus_operations.py`): 67 operations in a closed table written in
  source, looked up by exact id, fail-closed on anything unknown. **35 have a handler; 32 are declared with a full
  contract and no handler** and answer `NOT_IMPLEMENTED` — the whole functional scope from the mapping is visible from
  day one without a single new MCP tool being invented for it.
* **Authorisation stays in one file.** `mcp_capabilities.OPERATION_CAPABILITIES` is the only source of *who may what*;
  the registry carries the *contract* (schema, object boundary, side-effect class, approval requirement, limits,
  authoritative service, evidence contract, status). `tests/test_nexus_operations.py` binds the two sets **exactly** in
  both directions: an operation without a gate entry fails, and so does a gate entry without an operation. That is the
  only mechanism that stops one of them from silently becoming the weaker gate.
* **Four new surfaces:** `nexus_discover`, `nexus_self`, `nexus_read`, `nexus_act` — fourteen MCP tools in total.
  **Two gates, both required:** the tool's own capability (`nexus.read` / `nexus.mutate`) AND the operation's own
  capability. Holding `nexus_read` is therefore not holding any read surface. `nexus_act` refuses an operation with
  `approval="owner"` unconditionally.
* **One decision core.** `authorize_tool` and `authorize_operation` now share `_afgoer`. Two copies would be two
  truths about who may do what — the same failure shape already paid for on 2/12.
* **Measured:** 20 registry tests, 92 gateway tests, 102 Nexus-suite tests, 58 transport tests — all green. A test
  caught a real defect before commit: the registry read raw capability membership while the gate understands `*` as a
  wildcard, so an owner mandate would have seen **zero** operations in discovery while the gate allowed all of them.

**What this section does NOT claim.** No operation is *observed in operation*. The 35 implemented ones are `tested`;
the 32 declared ones are `declared` and unreachable. Nothing here has run against a deployed, writable runtime state.
Agent work filling in the declared domains (inbox/thread/task, repository/git, runtime/economy) is in progress and
each module lands through its own review, not by assuming it works.

## 19. Owner-only inbox routine with idle wakeup (4/12-2026; built, tested on fixtures, NOT yet observed in operation)

Implemented in `core/services/nexus_inbox_routine.py` as a layer over the existing poller, session inbox, `inbox_idle_waker` guards and `nexus_attention`; it is not a scheduler.

- **Two triggers, one function.** `behandl_ventende` serves the event poll (`kilde="event"`, only what `nexus_attention` says deserves a look) and `periodisk_kontrol` (`kilde="periodisk"`, four local slots 01:20 / 07:20 / 13:20 / 19:20, also sweeping normal-priority questions and followups). A slot is consumed only once actually checked and found empty or processed.
- **Detection never activates a model.** `registrer_ventende` is read-only. Processing needs: verified owner inbox (unknown => fail closed), an EXISTING proven owner app session (never created; none => messages stay queued), inactivity >= `idle_minutes` (runtime state `nexus_inbox_routine_config`, default 15), no live run in the target session, cooldown (30 min) and daily cap (6) kept in runtime state (survive restart), an atomic per-post claim and the existing cross-process start lease. A refused or failed start rolls the claim back.
- **One batched run, external content is data.** The directive lists labelled descriptions only (never bodies) and states that it grants no mandate. `reply_to` is carried.
- **Four axes.** Delivered (`delivery_status`), read (`noter_laest`, `unproven`), activated (the run), processed (`processing_status`). Terminal only through `afslut_forpligtelsesfrie(haandterede={id: evidence})`, and only with evidence (a reply in the thread). A run that ends without a reply leaves the message `pending`.
- **Traceability.** Eventbus `nexus.inbox_routine_{started,queued,deferred,completed,periodic_check}`.
- **Limits, stated rather than guessed.** Not run on CT105 with a real sender. "No streaming/tool call" relies on the live-run guard `_active_turn_blocks`. The slots are ticked by the `scheduled_tasks` poller, not by a `recurring_tasks` row (those launch model runs). A message handled without a reply has no explicit close tool yet. Nexus no longer wakes in `chat-nexus-peer` (it was created on demand).
