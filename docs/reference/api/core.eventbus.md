# `core.eventbus` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `core/eventbus/__init__.py`

_(no top-level classes or functions)_

## `core/eventbus/bus.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_skalar` | `(v)` | — | [src](../../../core/eventbus/bus.py#L62) |
| function | `minimize_event_payload` | `(kind, payload)` | Minimal historik for events der bærer beskedindhold (beslutning 3). | [src](../../../core/eventbus/bus.py#L66) |
| function | `_persisted_payload_json` | `(item)` | — | [src](../../../core/eventbus/bus.py#L82) |
| class | `EventBus` | `` | Thread-safe event bus with async SQLite writes. | [src](../../../core/eventbus/bus.py#L89) |
| method | `EventBus.__init__` | `(self)` | — | [src](../../../core/eventbus/bus.py#L107) |
| method | `EventBus.publish` | `(self, kind, payload=…, *, caused_by=…, edge_kind=…)` | Publish an event.  Returns immediately — the actual write is async. | [src](../../../core/eventbus/bus.py#L163) |
| method | `EventBus.pending_count` | `(self)` | Antal events der er accepteret, men endnu ikke afgjort af writer-tråden. | [src](../../../core/eventbus/bus.py#L271) |
| method | `EventBus.flush` | `(self, timeout=…)` | Block until the writer has RESOLVED every event accepted so far. | [src](../../../core/eventbus/bus.py#L287) |
| method | `EventBus.stop` | `(self)` | Graceful shutdown: drain the writer thread. | [src](../../../core/eventbus/bus.py#L321) |
| method | `EventBus.recent` | `(self, limit=…)` | — | [src](../../../core/eventbus/bus.py#L329) |
| method | `EventBus.recent_by_kind` | `(self, kind, *, limit=…)` | Seneste events af PRÆCIS én kind. | [src](../../../core/eventbus/bus.py#L350) |
| method | `EventBus.by_kind_since` | `(self, kind, *, since)` | Alle events af én kind fra en tidsgrænse, uden et skjult antalsloft. | [src](../../../core/eventbus/bus.py#L385) |
| method | `EventBus.recent_by_family` | `(self, family, *, limit=…)` | — | [src](../../../core/eventbus/bus.py#L400) |
| method | `EventBus.recent_since_id` | `(self, after_id, *, limit=…)` | — | [src](../../../core/eventbus/bus.py#L425) |
| method | `EventBus.subscribe` | `(self)` | — | [src](../../../core/eventbus/bus.py#L447) |
| method | `EventBus.unsubscribe` | `(self, subscriber)` | — | [src](../../../core/eventbus/bus.py#L455) |
| method | `EventBus._writer_loop` | `(self)` | Dedicated thread: pull items from queue, write to SQLite, notify. | [src](../../../core/eventbus/bus.py#L477) |
| method | `EventBus._dead_letter_path` | `(self)` | Stien til spill-filen. Læses lazy, så DB_PATH kan omdirigeres i tests. | [src](../../../core/eventbus/bus.py#L546) |
| method | `EventBus.dead_letter_path` | `(self)` | Offentlig sti til dead-letter-filen. | [src](../../../core/eventbus/bus.py#L552) |
| method | `EventBus._spill_batch` | `(self, batch, exc)` | Skriv en batch der ikke kunne committes til dead-letter-filen. | [src](../../../core/eventbus/bus.py#L562) |
| method | `EventBus._drain_dead_letter` | `(self)` | Genindlæs spillede events. Returnerer antal skrevet tilbage til DB'en. | [src](../../../core/eventbus/bus.py#L608) |
| method | `EventBus._maaske_drain` | `(self)` | Forsøg genindlæsning — kun når køen er tom, og højst hvert minut. | [src](../../../core/eventbus/bus.py#L705) |
| method | `EventBus.dead_letter_stats` | `(self)` | Tællere + filstørrelse — så «taber vi events?» er et tal, ikke en eftersøgning. | [src](../../../core/eventbus/bus.py#L726) |
| method | `EventBus._write_event` | `(self, item)` | Backward-compat single-event wrapper (tests/callers). | [src](../../../core/eventbus/bus.py#L755) |
| method | `EventBus._write_events_batch` | `(self, batch)` | Write a FIFO batch of events in ONE transaction (single commit), then | [src](../../../core/eventbus/bus.py#L759) |
| method | `EventBus._noter_egen` | `(self, event_id)` | — | [src](../../../core/eventbus/bus.py#L818) |
| method | `EventBus.er_egen` | `(self, event_id)` | Skrev denne proces eventet? (Så har lokale abonnenter allerede fået det.) | [src](../../../core/eventbus/bus.py#L825) |
| method | `EventBus._notify_subscribers` | `(self, item)` | — | [src](../../../core/eventbus/bus.py#L832) |
| method | `EventBus._note_subscriber_overflow` | `(self, subscriber, item)` | — | [src](../../../core/eventbus/bus.py#L844) |
| method | `EventBus._serialize_event` | `(self, *, event_id, event_kind, event_payload, created_at)` | — | [src](../../../core/eventbus/bus.py#L862) |
| method | `EventBus._deserialize_row` | `(self, *, event_id, kind, payload_json, created_at)` | — | [src](../../../core/eventbus/bus.py#L881) |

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

