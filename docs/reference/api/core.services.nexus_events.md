# `core.services.nexus_events` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `core/services/nexus_events/__init__.py`
_Nexus MCP Events: signed, durable, principal-scoped webhook wake-ups for external collaborators._

_(no top-level classes or functions)_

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

## `core/services/nexus_events/emit.py`
_Emit a Nexus event: validate it, find the live subscriptions, enqueue deliveries, leave a lineage trace._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `event_id_for` | `(dedupe_key)` | — | [src](../../../core/services/nexus_events/emit.py#L36) |
| function | `_recent` | `(principal_id, name, window, now)` | How many events of this kind were enqueued for this principal inside the window (from the outbox). | [src](../../../core/services/nexus_events/emit.py#L40) |
| function | `_publish` | `(kind, payload)` | — | [src](../../../core/services/nexus_events/emit.py#L54) |
| function | `emit` | `(name, principal_id, data, *, dedupe_key=…, now=…)` | Queue an event for one principal. Returns what happened; never raises for a delivery-side problem. | [src](../../../core/services/nexus_events/emit.py#L65) |

## `core/services/nexus_events/outbox.py`
_The durable Nexus event outbox: at-least-once webhook delivery with retry and de-duplication._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_load` | `()` | — | [src](../../../core/services/nexus_events/outbox.py#L35) |
| function | `_save` | `(data)` | — | [src](../../../core/services/nexus_events/outbox.py#L40) |
| function | `record_key` | `(event_id, sub_id)` | — | [src](../../../core/services/nexus_events/outbox.py#L48) |
| function | `enqueue` | `(*, event_id, subscription_id, principal_id, body, now=…)` | Add a delivery. Returns False when it was already there (de-duplicated) or too large. | [src](../../../core/services/nexus_events/outbox.py#L52) |
| function | `due` | `(now=…, limit=…)` | — | [src](../../../core/services/nexus_events/outbox.py#L71) |
| function | `_finish` | `(key, **fields)` | — | [src](../../../core/services/nexus_events/outbox.py#L77) |
| function | `_record_failure` | `(row, ts, status, error)` | — | [src](../../../core/services/nexus_events/outbox.py#L85) |
| function | `deliver_one` | `(row, *, post=…, resolver=…, now=…)` | Attempt one delivery. Returns delivered | retry | dead | dropped. | [src](../../../core/services/nexus_events/outbox.py#L95) |
| function | `dispatch_due` | `(*, post=…, resolver=…, now=…, limit=…)` | Attempt every due delivery once. Safe to call from any process; each record is attempted under its own state. | [src](../../../core/services/nexus_events/outbox.py#L138) |
| function | `snapshot` | `()` | Counts for observability (Central / Central-CLI). Never includes bodies or secrets. | [src](../../../core/services/nexus_events/outbox.py#L147) |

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
| class | `RpcError` | `` | A JSON-RPC error to return to the caller. ``data`` never contains a secret. | [src](../../../core/services/nexus_events/subscriptions.py#L49) |
| method | `RpcError.__init__` | `(self, code, message, data=…)` | — | [src](../../../core/services/nexus_events/subscriptions.py#L52) |
| method | `RpcError.as_error` | `(self)` | — | [src](../../../core/services/nexus_events/subscriptions.py#L56) |
| function | `_now` | `()` | — | [src](../../../core/services/nexus_events/subscriptions.py#L60) |
| function | `_iso` | `(moment)` | — | [src](../../../core/services/nexus_events/subscriptions.py#L64) |
| function | `subscription_id` | `(principal_id, url, name, arguments)` | — | [src](../../../core/services/nexus_events/subscriptions.py#L68) |
| function | `_load` | `()` | — | [src](../../../core/services/nexus_events/subscriptions.py#L73) |
| function | `_save` | `(data)` | — | [src](../../../core/services/nexus_events/subscriptions.py#L78) |
| function | `_authorize` | `(mandate, defn)` | — | [src](../../../core/services/nexus_events/subscriptions.py#L86) |
| function | `_ttl` | `(value)` | — | [src](../../../core/services/nexus_events/subscriptions.py#L94) |
| function | `_challenge` | `(target, secret, sub_id, post)` | — | [src](../../../core/services/nexus_events/subscriptions.py#L102) |
| function | `subscribe` | `(mandate, params, *, post=…, resolver=…)` | ``events/subscribe``. Returns ``{id, refreshBefore, cursor, truncated}``. | [src](../../../core/services/nexus_events/subscriptions.py#L124) |
| function | `unsubscribe` | `(mandate, params)` | ``events/unsubscribe``. Idempotent; the id embeds the principal, so only the caller's own record can match. | [src](../../../core/services/nexus_events/subscriptions.py#L180) |
| function | `remove` | `(sub_id)` | Drop a record outright (used by delivery when the subscriber answered 410). | [src](../../../core/services/nexus_events/subscriptions.py#L201) |
| function | `get` | `(sub_id)` | — | [src](../../../core/services/nexus_events/subscriptions.py#L209) |
| function | `active_for` | `(principal_id, name, *, now=…)` | The live subscriptions of one principal for one event, expired ones excluded. | [src](../../../core/services/nexus_events/subscriptions.py#L213) |
| function | `matches` | `(subscription, data)` | Server-side filtering: every filter argument must equal the corresponding payload field. | [src](../../../core/services/nexus_events/subscriptions.py#L221) |

