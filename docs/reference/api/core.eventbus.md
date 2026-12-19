# `core.eventbus` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `core/eventbus/__init__.py`

_(no top-level classes or functions)_

## `core/eventbus/bus.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `EventBus` | `` | Thread-safe event bus with async SQLite writes. | [src](../../../core/eventbus/bus.py#L53) |
| method | `EventBus.__init__` | `(self)` | — | [src](../../../core/eventbus/bus.py#L71) |
| method | `EventBus.publish` | `(self, kind, payload=…, *, caused_by=…, edge_kind=…)` | Publish an event.  Returns immediately — the actual write is async. | [src](../../../core/eventbus/bus.py#L127) |
| method | `EventBus.pending_count` | `(self)` | Antal events der er accepteret, men endnu ikke afgjort af writer-tråden. | [src](../../../core/eventbus/bus.py#L235) |
| method | `EventBus.flush` | `(self, timeout=…)` | Block until the writer has RESOLVED every event accepted so far. | [src](../../../core/eventbus/bus.py#L251) |
| method | `EventBus.stop` | `(self)` | Graceful shutdown: drain the writer thread. | [src](../../../core/eventbus/bus.py#L285) |
| method | `EventBus.recent` | `(self, limit=…)` | — | [src](../../../core/eventbus/bus.py#L293) |
| method | `EventBus.recent_by_kind` | `(self, kind, *, limit=…)` | Seneste events af PRÆCIS én kind. | [src](../../../core/eventbus/bus.py#L314) |
| method | `EventBus.by_kind_since` | `(self, kind, *, since)` | Alle events af én kind fra en tidsgrænse, uden et skjult antalsloft. | [src](../../../core/eventbus/bus.py#L349) |
| method | `EventBus.recent_by_family` | `(self, family, *, limit=…)` | — | [src](../../../core/eventbus/bus.py#L364) |
| method | `EventBus.recent_since_id` | `(self, after_id, *, limit=…)` | — | [src](../../../core/eventbus/bus.py#L389) |
| method | `EventBus.subscribe` | `(self)` | — | [src](../../../core/eventbus/bus.py#L411) |
| method | `EventBus.unsubscribe` | `(self, subscriber)` | — | [src](../../../core/eventbus/bus.py#L419) |
| method | `EventBus._writer_loop` | `(self)` | Dedicated thread: pull items from queue, write to SQLite, notify. | [src](../../../core/eventbus/bus.py#L441) |
| method | `EventBus._dead_letter_path` | `(self)` | Stien til spill-filen. Læses lazy, så DB_PATH kan omdirigeres i tests. | [src](../../../core/eventbus/bus.py#L510) |
| method | `EventBus.dead_letter_path` | `(self)` | Offentlig sti til dead-letter-filen. | [src](../../../core/eventbus/bus.py#L516) |
| method | `EventBus._spill_batch` | `(self, batch, exc)` | Skriv en batch der ikke kunne committes til dead-letter-filen. | [src](../../../core/eventbus/bus.py#L526) |
| method | `EventBus._drain_dead_letter` | `(self)` | Genindlæs spillede events. Returnerer antal skrevet tilbage til DB'en. | [src](../../../core/eventbus/bus.py#L567) |
| method | `EventBus._maaske_drain` | `(self)` | Forsøg genindlæsning — kun når køen er tom, og højst hvert minut. | [src](../../../core/eventbus/bus.py#L655) |
| method | `EventBus.dead_letter_stats` | `(self)` | Tællere + filstørrelse — så «taber vi events?» er et tal, ikke en eftersøgning. | [src](../../../core/eventbus/bus.py#L676) |
| method | `EventBus._write_event` | `(self, item)` | Backward-compat single-event wrapper (tests/callers). | [src](../../../core/eventbus/bus.py#L705) |
| method | `EventBus._write_events_batch` | `(self, batch)` | Write a FIFO batch of events in ONE transaction (single commit), then | [src](../../../core/eventbus/bus.py#L709) |
| method | `EventBus._noter_egen` | `(self, event_id)` | — | [src](../../../core/eventbus/bus.py#L768) |
| method | `EventBus.er_egen` | `(self, event_id)` | Skrev denne proces eventet? (Så har lokale abonnenter allerede fået det.) | [src](../../../core/eventbus/bus.py#L775) |
| method | `EventBus._notify_subscribers` | `(self, item)` | — | [src](../../../core/eventbus/bus.py#L782) |
| method | `EventBus._note_subscriber_overflow` | `(self, subscriber, item)` | — | [src](../../../core/eventbus/bus.py#L794) |
| method | `EventBus._serialize_event` | `(self, *, event_id, event_kind, event_payload, created_at)` | — | [src](../../../core/eventbus/bus.py#L812) |
| method | `EventBus._deserialize_row` | `(self, *, event_id, kind, payload_json, created_at)` | — | [src](../../../core/eventbus/bus.py#L831) |

## `core/eventbus/context.py`
_EventContext — ContextVar holding the current parent event_id._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `set_current_event` | `(event_id)` | Set parent-event-id for the current dispatch scope. | [src](../../../core/eventbus/context.py#L22) |
| function | `get_current_event` | `()` | Return current parent-event-id, or None if none active. | [src](../../../core/eventbus/context.py#L31) |
| function | `with_event_context` | `(event_id)` | Context manager that sets and reliably resets EventContext. | [src](../../../core/eventbus/context.py#L37) |
| function | `get_actor` | `()` | Den verificerede aktør for det aktuelle dispatch-scope, eller None. | [src](../../../core/eventbus/context.py#L73) |
| function | `with_actor_context` | `(actor)` | Sæt aktøren for dette scope. Kun transport-grænsen må kalde denne. | [src](../../../core/eventbus/context.py#L79) |

## `core/eventbus/events.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `Event` | `` | — | [src](../../../core/eventbus/events.py#L389) |
| method | `Event.family` | `(self)` | — | [src](../../../core/eventbus/events.py#L395) |
| method | `Event.create` | `(cls, kind, payload=…)` | — | [src](../../../core/eventbus/events.py#L399) |
| method | `Event.from_record` | `(cls, *, kind, payload, created_at)` | — | [src](../../../core/eventbus/events.py#L405) |
| method | `Event.validate` | `(self)` | — | [src](../../../core/eventbus/events.py#L416) |

## `core/eventbus/krydsproces.py`
_Krydsproces-relæ: events fra den ANDEN proces når de lokale abonnenter._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `relae_en_gang` | `(bus, sidste_id, *, limit=…)` | Én poll. Returnerer (ny sidste_id, antal leveret). | [src](../../../core/eventbus/krydsproces.py#L54) |
| function | `_nyeste_id` | `(bus)` | — | [src](../../../core/eventbus/krydsproces.py#L67) |
| function | `_loop` | `(bus)` | — | [src](../../../core/eventbus/krydsproces.py#L72) |
| function | `relae_stats` | `()` | «Tabte relæet noget ved opstart?» som et tal, ikke en eftersøgning. | [src](../../../core/eventbus/krydsproces.py#L88) |
| function | `start_relae` | `(bus=…)` | Idempotent. Startes i den proces hvor lytterne bor (runtime). | [src](../../../core/eventbus/krydsproces.py#L103) |

## `core/eventbus/publish_scan.py`
_Find hvert publish-kald med en familie.navn-literal — statisk, uden at koere noget._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_repo_root` | `()` | — | [src](../../../core/eventbus/publish_scan.py#L42) |
| function | `scan_published_families` | `(rod=…)` | familie → liste af "sti:linje" hvor den publiceres. | [src](../../../core/eventbus/publish_scan.py#L46) |
| function | `unregistered_families` | `(rod=…)` | De publicerede familier der IKKE er tilladt → publish raiser tavst. | [src](../../../core/eventbus/publish_scan.py#L77) |
| function | `dict_form_publish_calls` | `(rod=…)` | Find hvert ``X.publish({...})``-kald — dict-formen der ALTID raiser på event_bus. | [src](../../../core/eventbus/publish_scan.py#L88) |

