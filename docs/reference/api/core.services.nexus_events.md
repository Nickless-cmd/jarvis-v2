# `core.services.nexus_events` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `core/services/nexus_events/__init__.py`
_Nexus MCP Events: signed, durable, principal-scoped webhook wake-ups for external collaborators._

_(no top-level classes or functions)_

## `core/services/nexus_events/asgi.py`
_The MCP Events entry layer: an ASGI wrapper placed IN FRONT of the FastMCP app._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_json_response` | `(status, payload)` | — | [src](../../../core/services/nexus_events/asgi.py#L37) |
| function | `_patch_initialize` | `(obj)` | Add ``events`` to an ``initialize`` result in place. Returns True when it was one. | [src](../../../core/services/nexus_events/asgi.py#L44) |
| function | `_patch_sse_event` | `(event)` | Patch the ``data:`` JSON of one SSE event if it is an ``initialize`` result; everything else is untouched. | [src](../../../core/services/nexus_events/asgi.py#L57) |
| class | `EventsLayer` | `` | — | [src](../../../core/services/nexus_events/asgi.py#L77) |
| method | `EventsLayer.__init__` | `(self, app, *, post=…, resolver=…, discover=…, log_methods=…)` | — | [src](../../../core/services/nexus_events/asgi.py#L78) |
| method | `EventsLayer.__getattr__` | `(self, name)` | — | [src](../../../core/services/nexus_events/asgi.py#L85) |
| method | `EventsLayer._principal` | `(scope)` | — | [src](../../../core/services/nexus_events/asgi.py#L90) |
| method | `EventsLayer._mandate` | `(uid)` | — | [src](../../../core/services/nexus_events/asgi.py#L96) |
| method | `EventsLayer._read_body` | `(receive)` | — | [src](../../../core/services/nexus_events/asgi.py#L102) |
| method | `EventsLayer._replay` | `(body, original)` | Hand the already-read body to the wrapped app once, then defer to the REAL ``receive``. | [src](../../../core/services/nexus_events/asgi.py#L116) |
| method | `EventsLayer.__call__` | `(self, scope, receive, send)` | — | [src](../../../core/services/nexus_events/asgi.py#L135) |
| method | `EventsLayer._events` | `(self, scope, message, send)` | — | [src](../../../core/services/nexus_events/asgi.py#L161) |
| method | `EventsLayer._run` | `(self, uid, role, method, params)` | — | [src](../../../core/services/nexus_events/asgi.py#L174) |
| method | `EventsLayer._audit` | `(method, decision, extra)` | — | [src](../../../core/services/nexus_events/asgi.py#L194) |
| method | `EventsLayer._log_method` | `(self, scope, message, method)` | One line per JSON-RPC request on the narrow surface: WHICH method, from WHOM. For ``tools/call`` the tool NAME only. | [src](../../../core/services/nexus_events/asgi.py#L202) |
| method | `EventsLayer._log_discover` | `(message)` | Record what the client asked, so a refused discovery can be diagnosed from evidence and not guessed at. | [src](../../../core/services/nexus_events/asgi.py#L214) |
| method | `EventsLayer._discover` | `(self, scope, message, send)` | Answer MCP 2026-07-28 ``server/discover``, as little as the contract requires and nothing untrue. | [src](../../../core/services/nexus_events/asgi.py#L226) |
| method | `EventsLayer._patching` | `(send)` | Wrap ``send`` so an ``initialize`` response (JSON or SSE) carries ``capabilities.events``. | [src](../../../core/services/nexus_events/asgi.py#L256) |

## `core/services/nexus_events/callback_guard.py`
_Outbound callback safety for Nexus MCP Events._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `CallbackRefused` | `` | The URL or its resolved addresses are not an acceptable public HTTPS callback. ``reason`` is stable. | [src](../../../core/services/nexus_events/callback_guard.py#L39) |
| method | `CallbackRefused.__init__` | `(self, reason, detail=…)` | — | [src](../../../core/services/nexus_events/callback_guard.py#L42) |
| class | `Target` | `` | A callback that has been decided on: dial ``ip``, speak TLS to ``host``. | [src](../../../core/services/nexus_events/callback_guard.py#L48) |
| function | `is_public` | `(ip)` | False for anything that is not a globally routable unicast address. | [src](../../../core/services/nexus_events/callback_guard.py#L57) |
| function | `validate_callback` | `(url, *, resolver=…)` | Parse and check a callback URL; return the Target to dial. Raises ``CallbackRefused`` otherwise. | [src](../../../core/services/nexus_events/callback_guard.py#L71) |
| function | `post_pinned` | `(target, headers, body, *, ssl_context=…, timeout=…)` | POST to the already-validated address. Returns (status, response bytes). Never follows a redirect. | [src](../../../core/services/nexus_events/callback_guard.py#L107) |

## `core/services/nexus_events/catalog.py`
_The Nexus event catalogue: what a subscriber can ask to be woken for, and what the payload may contain._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `EventDef` | `` | — | [src](../../../core/services/nexus_events/catalog.py#L29) |
| method | `EventDef.as_listing` | `(self)` | — | [src](../../../core/services/nexus_events/catalog.py#L36) |
| function | `_obj` | `(props, required)` | — | [src](../../../core/services/nexus_events/catalog.py#L41) |
| class | `SchemaError` | `` | A value does not fit the catalogue schema. ``path`` names where. | [src](../../../core/services/nexus_events/catalog.py#L78) |
| function | `_check` | `(schema, value, path)` | — | [src](../../../core/services/nexus_events/catalog.py#L82) |
| function | `canonical` | `(arguments)` | — | [src](../../../core/services/nexus_events/catalog.py#L108) |
| function | `definition` | `(name)` | — | [src](../../../core/services/nexus_events/catalog.py#L112) |
| function | `list_events` | `(mandate)` | Only the events this principal may know about (the specification requires server-side filtering). | [src](../../../core/services/nexus_events/catalog.py#L116) |
| function | `validate_arguments` | `(defn, arguments)` | — | [src](../../../core/services/nexus_events/catalog.py#L122) |
| function | `validate_payload` | `(defn, data)` | — | [src](../../../core/services/nexus_events/catalog.py#L128) |

## `core/services/nexus_events/control.py`
_The owner's pause switch for Nexus event DELIVERY: reversible, durable, and visible._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_load` | `()` | — | [src](../../../core/services/nexus_events/control.py#L18) |
| function | `is_paused` | `()` | — | [src](../../../core/services/nexus_events/control.py#L23) |
| function | `state` | `()` | — | [src](../../../core/services/nexus_events/control.py#L27) |
| function | `set_paused` | `(paused, reason=…, *, now=…)` | — | [src](../../../core/services/nexus_events/control.py#L32) |

## `core/services/nexus_events/dispatcher.py`
_The Nexus events dispatcher thread: turns queued events into signed webhook deliveries._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_anything_due` | `(now)` | A lock-free, possibly stale look. A false positive costs one locked claim; a false negative waits one poll. | [src](../../../core/services/nexus_events/dispatcher.py#L26) |
| function | `tick` | `(now=…)` | — | [src](../../../core/services/nexus_events/dispatcher.py#L32) |
| function | `_worker` | `()` | — | [src](../../../core/services/nexus_events/dispatcher.py#L44) |
| function | `start_dispatcher` | `()` | Start the thread once per process. Returns False when it was already running. | [src](../../../core/services/nexus_events/dispatcher.py#L55) |

## `core/services/nexus_events/emit.py`
_Emit a Nexus event: validate it, find the live subscriptions, enqueue deliveries, leave a lineage trace._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `event_id_for` | `(dedupe_key, principal_id=…)` | The event id is PER RECIPIENT: the same logical event addressed to two principals is two events. | [src](../../../core/services/nexus_events/emit.py#L35) |
| function | `_publish` | `(kind, payload)` | — | [src](../../../core/services/nexus_events/emit.py#L47) |
| function | `emit` | `(name, principal_id, data, *, dedupe_key=…, now=…)` | Queue an event for one principal. Returns what happened; never raises for a delivery-side problem. | [src](../../../core/services/nexus_events/emit.py#L58) |

## `core/services/nexus_events/outbox.py`
_The durable Nexus event outbox: at-least-once webhook delivery with retry, de-duplication and leases._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_load` | `()` | — | [src](../../../core/services/nexus_events/outbox.py#L52) |
| function | `_save` | `(data)` | — | [src](../../../core/services/nexus_events/outbox.py#L57) |
| function | `record_key` | `(event_id, sub_id)` | — | [src](../../../core/services/nexus_events/outbox.py#L61) |
| function | `new_owner` | `()` | A claim identity unique to this dispatcher call: process and a random part. | [src](../../../core/services/nexus_events/outbox.py#L65) |
| function | `enqueue_event` | `(*, event_id, event_name, principal_id, subscription_ids, body, rate_limit, rate_window, now=…)` | De-duplicate, rate-limit and insert one event for every matching subscription, ATOMICALLY. | [src](../../../core/services/nexus_events/outbox.py#L71) |
| function | `claim_due` | `(*, owner, now=…, limit=…, lease_seconds=…)` | Take up to ``limit`` due rows under a lease. A row another dispatcher holds a live lease on is skipped. | [src](../../../core/services/nexus_events/outbox.py#L104) |
| function | `_finish` | `(row, owner, **fields)` | Record an outcome, but only if this dispatcher still holds the row. Returns whether it was applied. | [src](../../../core/services/nexus_events/outbox.py#L124) |
| function | `_append_log` | `(row, fields, *, at=…, note=…)` | One entry per recorded outcome, so every attempt, delay, error and redelivery stays visible in the row itself. | [src](../../../core/services/nexus_events/outbox.py#L142) |
| function | `request_redelivery` | `(event_id, *, now=…)` | Deliver an ALREADY ACCEPTED event again: same ``event_id``, same body, a fresh timestamp and signature. | [src](../../../core/services/nexus_events/outbox.py#L152) |
| function | `rows_for_event` | `(event_id)` | Every row of one event with its full attempt log. Never the body's secrets: the outbox holds payloads, not signing keys. | [src](../../../core/services/nexus_events/outbox.py#L178) |
| function | `_outcome` | `(applied, verdict)` | An outcome this dispatcher no longer owns is ``superseded`` and must never be counted as ``verdict``. | [src](../../../core/services/nexus_events/outbox.py#L183) |
| function | `_fail` | `(row, owner, ts, status, error)` | — | [src](../../../core/services/nexus_events/outbox.py#L193) |
| function | `deliver_claimed` | `(row, owner, *, post=…, resolver=…, now=…)` | Attempt one delivery of a row this dispatcher has claimed. | [src](../../../core/services/nexus_events/outbox.py#L201) |
| function | `dispatch_due` | `(*, post=…, resolver=…, now=…, limit=…, owner=…, clock=…)` | Attempt up to ``limit`` due deliveries, claiming ONE row at a time, just before it is delivered. | [src](../../../core/services/nexus_events/outbox.py#L242) |
| function | `snapshot` | `()` | Counts for observability (Central / Central-CLI). Never includes bodies or secrets. | [src](../../../core/services/nexus_events/outbox.py#L264) |

## `core/services/nexus_events/probe_series.py`
_A sequential series of event probes through ONE standing subscription, measured and reported without hiding failures._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `plan` | `(count, *, prefix=…, stamp=…)` | Unique correlation ids, fixed before anything is sent. | [src](../../../core/services/nexus_events/probe_series.py#L27) |
| function | `observe` | `(correlation_id, *, outbox_rows, messages, inbox_lookup, can_dispatch)` | Everything known about ONE correlation id right now, from the durable stores only. | [src](../../../core/services/nexus_events/probe_series.py#L33) |
| function | `_correlation` | `(row, json_module)` | — | [src](../../../core/services/nexus_events/probe_series.py#L66) |
| function | `run_series` | `(*, correlation_ids, emit_probe, observe_probe, active_subscriptions, go, timeout_s=…, poll_s=…, wait_for_go_s=…, sleep=…, clock=…, log=…)` | Run the series. Never raises for a probe-side failure: every outcome is a row in the report. | [src](../../../core/services/nexus_events/probe_series.py#L73) |
| function | `_safe` | `(fn, cid)` | — | [src](../../../core/services/nexus_events/probe_series.py#L122) |

## `core/services/nexus_events/rpc.py`
_The three MCP Events methods as pure functions: ``events/list``, ``events/subscribe``, ``events/unsubscribe``._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `advertises_events` | `(mandate)` | Should ``initialize`` tell THIS principal that the server speaks MCP Events? | [src](../../../core/services/nexus_events/rpc.py#L18) |
| function | `handle` | `(method, params, mandate, *, post=…, resolver=…)` | Run one events method. Raises ``RpcError`` for every refusal; the caller turns it into a JSON-RPC error. | [src](../../../core/services/nexus_events/rpc.py#L23) |

## `core/services/nexus_events/signing.py`
_Standard Webhooks signing and verification for Nexus MCP Events._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `SigningError` | `` | The secret or the signature material is malformed. Never carries the secret itself. | [src](../../../core/services/nexus_events/signing.py#L30) |
| function | `decode_secret` | `(secret)` | ``whsec_<base64>`` -> raw key bytes; rejects anything outside the specification's 24-64 byte range. | [src](../../../core/services/nexus_events/signing.py#L34) |
| function | `sign` | `(secret, webhook_id, timestamp, body)` | The ``webhook-signature`` header value for one delivery attempt. | [src](../../../core/services/nexus_events/signing.py#L47) |
| function | `headers_for` | `(secret, webhook_id, body, *, subscription_id=…, now=…)` | The headers of one delivery. Call again for every retry: the timestamp and signature must be fresh. | [src](../../../core/services/nexus_events/signing.py#L55) |
| function | `verify` | `(secret, headers, body, *, now=…, tolerance=…)` | True only when a signature in the header matches AND the timestamp is fresh. Fails closed on any defect. | [src](../../../core/services/nexus_events/signing.py#L70) |

## `core/services/nexus_events/subscriptions.py`
_Durable MCP Events subscriptions: subscribe, refresh, unsubscribe, and the callback handshake._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `RpcError` | `` | A JSON-RPC error to return to the caller. ``data`` never contains a secret. | [src](../../../core/services/nexus_events/subscriptions.py#L50) |
| method | `RpcError.__init__` | `(self, code, message, data=…)` | — | [src](../../../core/services/nexus_events/subscriptions.py#L53) |
| method | `RpcError.as_error` | `(self)` | — | [src](../../../core/services/nexus_events/subscriptions.py#L57) |
| function | `_now` | `()` | — | [src](../../../core/services/nexus_events/subscriptions.py#L61) |
| function | `_iso` | `(moment)` | — | [src](../../../core/services/nexus_events/subscriptions.py#L65) |
| function | `subscription_id` | `(principal_id, url, name, arguments)` | — | [src](../../../core/services/nexus_events/subscriptions.py#L69) |
| function | `_load` | `()` | — | [src](../../../core/services/nexus_events/subscriptions.py#L74) |
| function | `_save` | `(data)` | — | [src](../../../core/services/nexus_events/subscriptions.py#L79) |
| function | `_authorize` | `(mandate, defn)` | — | [src](../../../core/services/nexus_events/subscriptions.py#L83) |
| function | `_ttl` | `(value)` | — | [src](../../../core/services/nexus_events/subscriptions.py#L91) |
| function | `_challenge` | `(target, secret, sub_id, post)` | — | [src](../../../core/services/nexus_events/subscriptions.py#L99) |
| function | `_journal` | `(sub_id, kind, *, principal=…, refresh_before=…, detail=…, at=…)` | Append one lifecycle entry (created, refreshed, unsubscribed, removed, expired). Never holds a secret or a callback path. | [src](../../../core/services/nexus_events/subscriptions.py#L121) |
| function | `lifecycle` | `(sub_id=…, *, limit=…)` | — | [src](../../../core/services/nexus_events/subscriptions.py#L136) |
| function | `record_expiries` | `(*, now=…)` | Journal each subscription that has passed ``refresh_before`` without a refresh, once. The record itself is kept. | [src](../../../core/services/nexus_events/subscriptions.py#L144) |
| function | `subscribe` | `(mandate, params, *, post=…, resolver=…)` | ``events/subscribe``. Returns ``{id, refreshBefore, cursor, truncated}``. | [src](../../../core/services/nexus_events/subscriptions.py#L158) |
| function | `unsubscribe` | `(mandate, params)` | ``events/unsubscribe``. Idempotent; the id embeds the principal, so only the caller's own record can match. | [src](../../../core/services/nexus_events/subscriptions.py#L216) |
| function | `remove` | `(sub_id)` | Drop a record outright (used by delivery when the subscriber answered 410). | [src](../../../core/services/nexus_events/subscriptions.py#L238) |
| function | `get` | `(sub_id)` | — | [src](../../../core/services/nexus_events/subscriptions.py#L247) |
| function | `active_for` | `(principal_id, name, *, now=…)` | The live subscriptions of one principal for one event, expired ones excluded. | [src](../../../core/services/nexus_events/subscriptions.py#L251) |
| function | `matches` | `(subscription, data)` | Server-side filtering: every filter argument must equal the corresponding payload field. | [src](../../../core/services/nexus_events/subscriptions.py#L259) |
| function | `summary` | `(now=…)` | Observability view of the subscriptions. NEVER includes a secret, and shows only the host of a callback (its path is a bearer-like token). | [src](../../../core/services/nexus_events/subscriptions.py#L264) |

## `core/services/nexus_events/trace.py`
_Follow one correlation id across the chain, and say honestly which stages we can and cannot observe._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_correlation` | `(row)` | — | [src](../../../core/services/nexus_events/trace.py#L23) |
| function | `trace` | `(correlation_id)` | — | [src](../../../core/services/nexus_events/trace.py#L30) |

