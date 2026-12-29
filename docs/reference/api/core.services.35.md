# `core.services.35` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `core/services/session_tool_pin.py`
_Fastlås tool-sættet pr. session, så prompt-præfikset holder (2026-09-05)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_er_chat_scope` | `(session_id)` | Er sessionen i chat-scope? Self-safe: tvivl → False (ingen garanti). | [src](../../../core/services/session_tool_pin.py#L54) |
| function | `pin_enabled` | `()` | Er låsen slået til? Fail-safe: enhver fejl → til (den nye adfærd). | [src](../../../core/services/session_tool_pin.py#L80) |
| function | `_key` | `(session_id)` | — | [src](../../../core/services/session_tool_pin.py#L89) |
| function | `_compact_epoch` | `(session_id)` | Compaction-markøren for sessionen. Skifter den, er historikken skrevet | [src](../../../core/services/session_tool_pin.py#L93) |
| function | `_state_get` | `(session_id)` | — | [src](../../../core/services/session_tool_pin.py#L103) |
| function | `_state_set` | `(session_id, payload)` | — | [src](../../../core/services/session_tool_pin.py#L112) |
| function | `get_pinned` | `(session_id)` | Det låste sæt for sessionen — tom liste når intet er låst, eller når | [src](../../../core/services/session_tool_pin.py#L120) |
| function | `pin` | `(session_id, names)` | Lås sættet for sessionen. Returnerer det låste sæt. | [src](../../../core/services/session_tool_pin.py#L135) |
| function | `extend` | `(session_id, names)` | Udvid låsen (load_more_tools). Tilføjelser holder ved til næste tur. | [src](../../../core/services/session_tool_pin.py#L145) |
| function | `clear` | `(session_id)` | — | [src](../../../core/services/session_tool_pin.py#L159) |
| function | `_med_garanterede` | `(navne, *, chat_scope=…)` | Foren med de vaerktoejer der ALTID skal kunne kaldes — og sorter. | [src](../../../core/services/session_tool_pin.py#L163) |
| function | `uleverbare_garanterede` | `(leverbare, *, chat_scope=…)` | De garanterede navne som `leverbare` (katalog + prunerens egne) IKKE har. | [src](../../../core/services/session_tool_pin.py#L222) |
| function | `_intersect_allowed` | `(names, allowed_set)` | — | [src](../../../core/services/session_tool_pin.py#L231) |
| function | `resolve` | `(session_id, selected_names, extra_required=…, *, allowed_names=…)` | Hvilke værktøjer skal denne tur sende? | [src](../../../core/services/session_tool_pin.py#L237) |
| function | `build_session_tool_pin_surface` | `(session_id=…)` | — | [src](../../../core/services/session_tool_pin.py#L333) |

## `core/services/session_tool_scope.py`
_Ét værktøjs-scope pr. SESSION — ikke ét pr. tur._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `sticky_enabled` | `()` | Er scopet fast pr. session? Fail-safe: enhver fejl → til. | [src](../../../core/services/session_tool_scope.py#L35) |
| function | `_key` | `(session_id)` | — | [src](../../../core/services/session_tool_scope.py#L44) |
| function | `_read` | `(session_id)` | Det gemte scope, eller ``None`` når sessionen ikke har en post. | [src](../../../core/services/session_tool_scope.py#L48) |
| function | `_write` | `(session_id, scope)` | — | [src](../../../core/services/session_tool_scope.py#L66) |
| function | `resolve_scope` | `(session_id, requested)` | Det scope turen skal køre med — og den værdi sessionen husker. | [src](../../../core/services/session_tool_scope.py#L74) |
| function | `prewarm_scope` | `(session_id)` | Scopet en cache-prewarm skal bygge med — sessionens FAKTISKE, ikke «chat» pr. default. | [src](../../../core/services/session_tool_scope.py#L99) |
| function | `prewarm_scopes` | `(session_id, requested=…)` | Scopes en cache-prewarm skal varme: sessionens EGET først, så det andet. | [src](../../../core/services/session_tool_scope.py#L123) |
| function | `clear` | `(session_id)` | Glem sessionens scope (tests og eksplicit nulstilling). | [src](../../../core/services/session_tool_scope.py#L140) |

## `core/services/session_topic_tracker.py`
_Session topic tracker — real-time topic extraction and accumulation._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_extract_topics_from_text` | `(text)` | Extract candidate topic labels from a user message. | [src](../../../core/services/session_topic_tracker.py#L105) |
| function | `_increment_turn` | `(session_id)` | Increment turn counter for session. Returns new count. | [src](../../../core/services/session_topic_tracker.py#L186) |
| function | `_should_extract` | `(session_id)` | Return True if it's time to extract topics for this session. | [src](../../../core/services/session_topic_tracker.py#L200) |
| function | `_accumulate_topics` | `(session_id, topics)` | Merge extracted topics into the session's topic store. | [src](../../../core/services/session_topic_tracker.py#L206) |
| function | `track_session_topics` | `(session_id, run_id, user_message)` | Call this after every visible user turn. | [src](../../../core/services/session_topic_tracker.py#L227) |
| function | `_persist_session_topics` | `(session_id)` | Write current in-memory topics to the session_topics DB table. | [src](../../../core/services/session_topic_tracker.py#L261) |
| function | `_skriv_topics` | `(session_id, snapshot)` | Skriv ét snapshot til DB'en. Kaldes ALDRIG med låsen i hånden: en | [src](../../../core/services/session_topic_tracker.py#L273) |
| function | `load_session_topics` | `(session_id)` | Load topics for a session from DB, merging with in-memory state. | [src](../../../core/services/session_topic_tracker.py#L295) |
| function | `_format_topics_for_prompt` | `(store, max_topics=…)` | Format topics sorted by mention count descending. | [src](../../../core/services/session_topic_tracker.py#L331) |
| function | `build_session_topics_prompt_section` | `(session_id=…)` | Build a compact section showing active topics for this session. | [src](../../../core/services/session_topic_tracker.py#L351) |
| function | `clear_session_topics` | `(session_id)` | Clear in-memory topics for a session. Called at session end. | [src](../../../core/services/session_topic_tracker.py#L389) |

## `core/services/session_view.py`
_Samtalens visningstilstand — Claude Desktops tre (cc-desktop-chatview.md §1)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_sikr_kolonne` | `(conn)` | — | [src](../../../core/services/session_view.py#L33) |
| function | `hent_visning` | `(session_id)` | Samtalens tilstand; `normal` for en ukendt samtale eller værdi. | [src](../../../core/services/session_view.py#L40) |
| function | `saet_visning` | `(session_id, visning)` | — | [src](../../../core/services/session_view.py#L58) |
| function | `vil_have_tanke_resume` | `(session_id)` | Skal kørslen lave tænke-resuméer for denne samtale? Kaster aldrig. | [src](../../../core/services/session_view.py#L75) |

## `core/services/session_wakeup.py`
_Eventbus → visible-prompt wake-up digest._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `WakeupManifest` | `` | Hvad ÉN forberedelse dækker, bundet til den kontekst den blev bygget i. | [src](../../../core/services/session_wakeup.py#L90) |
| method | `WakeupManifest.with_inclusion` | `(self, included)` | Den endelige request indeholdt teksten (eller ej) efter budgettering. | [src](../../../core/services/session_wakeup.py#L109) |
| function | `_is_notable` | `(kind)` | — | [src](../../../core/services/session_wakeup.py#L119) |
| function | `_event_id` | `(ev)` | — | [src](../../../core/services/session_wakeup.py#L132) |
| function | `current_binding` | `()` | (scope, ejer, workspace, rolle) i den aktuelle kontekst. | [src](../../../core/services/session_wakeup.py#L136) |
| function | `_load_marks` | `()` | — | [src](../../../core/services/session_wakeup.py#L168) |
| function | `_save_marks` | `(marks)` | — | [src](../../../core/services/session_wakeup.py#L181) |
| function | `_load_generation` | `(sid)` | — | [src](../../../core/services/session_wakeup.py#L187) |
| function | `_save_generation` | `(sid, generation)` | — | [src](../../../core/services/session_wakeup.py#L195) |
| function | `_newest_event_id` | `()` | Højeste id kilden har lige nu, eller None (tom/ulæselig kilde). | [src](../../../core/services/session_wakeup.py#L202) |
| function | `last_seen_event_id` | `(session_id)` | — | [src](../../../core/services/session_wakeup.py#L214) |
| function | `mark_seen` | `(session_id, event_id)` | — | [src](../../../core/services/session_wakeup.py#L218) |
| function | `_load_delivered` | `(sid)` | — | [src](../../../core/services/session_wakeup.py#L226) |
| function | `_save_delivered` | `(sid, ids)` | — | [src](../../../core/services/session_wakeup.py#L238) |
| function | `_format_event` | `(ev)` | — | [src](../../../core/services/session_wakeup.py#L248) |
| function | `_group_key` | `(ev)` | — | [src](../../../core/services/session_wakeup.py#L276) |
| function | `_fetch_since` | `(last_id)` | — | [src](../../../core/services/session_wakeup.py#L288) |
| function | `prepare_wakeup` | `(session_id)` | Byg digesten og dens manifest. Ingen sideeffekt på mærket. | [src](../../../core/services/session_wakeup.py#L299) |
| function | `wakeup_digest` | `(session_id)` | Digest-teksten alene. Ren forberedelse — kvitterer aldrig. | [src](../../../core/services/session_wakeup.py#L377) |
| function | `_record_delivery` | `(manifest, *, position, attempt_id, run_id, round_key)` | Afgrænset leveringslog (spec §4, «Delivery record»). Kun id'er og | [src](../../../core/services/session_wakeup.py#L383) |
| function | `confirm_delivery` | `(manifest, *, attempt_id=…, run_id=…, round_key=…)` | Kvittér for netop dette manifest, når modelforsøget der bar det er | [src](../../../core/services/session_wakeup.py#L410) |
| function | `_commit_locked` | `(manifest, *, attempt_id, run_id, round_key)` | Selve commit'en. Kaldes KUN under ``_COMMIT_LOCK``. | [src](../../../core/services/session_wakeup.py#L457) |

## `core/services/settlement_shadow.py`
_Skygge-sammenligning: er den nye afregning enig med den kørende kode?_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `taellere` | `()` | — | [src](../../../core/services/settlement_shadow.py#L60) |
| function | `_nulstil_for_tests` | `()` | — | [src](../../../core/services/settlement_shadow.py#L64) |
| function | `live` | `()` | Er skygge-sammenligningen tændt? Slukket ved enhver tvivl. | [src](../../../core/services/settlement_shadow.py#L75) |
| function | `_puls` | `()` | Gør tællerne aflæselige udefra, og sig dem højt med jævne mellemrum. | [src](../../../core/services/settlement_shadow.py#L131) |
| function | `taellere_fra_cache` | `()` | Læs tællerne UDEN at være den proces der skrev dem. | [src](../../../core/services/settlement_shadow.py#L141) |
| function | `observe` | `(*, run_id, legacy_status, legacy_error, text, emitted_prefix=…, cancelled=…, transport_error=…, tool_dispatched=…)` | Sammenlign den kørende beslutning med den nye kontrakts. Kaster aldrig. | [src](../../../core/services/settlement_shadow.py#L151) |

## `core/services/shadow_counters.py`
_Skygge-taellere der overlever en genstart._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `flet` | `(noegle, aktuelle, sidst_gemt, *, ekstra=…, ttl=…)` | Laeg dette runs tilvaekst oveni det der allerede staar i cachen. | [src](../../../core/services/shadow_counters.py#L28) |

## `core/services/shadow_experiment_registry.py`
_core/services/shadow_experiment_registry.py_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_load` | `()` | Læs hele register-dict'en fra KV. Self-safe → {} ved fejl/ugyldig form. | [src](../../../core/services/shadow_experiment_registry.py#L56) |
| function | `_save` | `(data)` | Skriv hele register-dict'en durabelt. Self-safe (best-effort). | [src](../../../core/services/shadow_experiment_registry.py#L69) |
| function | `register_experiment` | `(name, review_after_hours, note=…, started_ts=…)` | Registrér et shadow-eksperiment. Idempotent på navn: hvis det allerede er | [src](../../../core/services/shadow_experiment_registry.py#L79) |
| function | `_annotate` | `(rec, now)` | Berig én rå-record med `hours_running` + `ripe`. | [src](../../../core/services/shadow_experiment_registry.py#L114) |
| function | `list_experiments` | `(now_ts=…)` | Alle registrerede eksperimenter, beriget med `hours_running` + `ripe`. | [src](../../../core/services/shadow_experiment_registry.py#L135) |
| function | `ready_for_review` | `(now_ts=…)` | De modne (ripe), ikke-reviewede eksperimenter. Self-safe → []. | [src](../../../core/services/shadow_experiment_registry.py#L148) |
| function | `mark_reviewed` | `(name)` | Markér et eksperiment som reviewet (fjerner det fra `ripe`). Self-safe. | [src](../../../core/services/shadow_experiment_registry.py#L153) |
| function | `register_known_shadows` | `()` | Seed registeret med de bekræftede live shadows (idempotent, self-safe). | [src](../../../core/services/shadow_experiment_registry.py#L181) |
| function | `_sidste_paamindelse` | `()` | Hvornaar fyrede vi sidst? 0.0 betyder «aldrig». Self-safe. | [src](../../../core/services/shadow_experiment_registry.py#L187) |
| function | `_stempl_paamindelse` | `(now)` | Gem klokken durabelt. Self-safe (best-effort). | [src](../../../core/services/shadow_experiment_registry.py#L202) |
| function | `build_shadow_review_surface` | `(now_ts=…)` | Byg surface til Central-route/`jc shadows`. Seeder kendte shadows, | [src](../../../core/services/shadow_experiment_registry.py#L218) |
| function | `_emit_reminder` | `(ripe_names)` | Passiv Central-påmindelse: observe `central_meta/shadow_review_due`. | [src](../../../core/services/shadow_experiment_registry.py#L239) |
| function | `tick_shadow_review_reminder` | `(now_ts=…)` | Tick: byg surface, og naar noget er modent OG klokken er forfalden, | [src](../../../core/services/shadow_experiment_registry.py#L255) |
| function | `_byg_besked` | `(modne)` | Teksten Bjoern faar. Naevner de mest forfaldne ved navn og hvor laenge — | [src](../../../core/services/shadow_experiment_registry.py#L290) |
| function | `_send_paamindelse` | `(modne)` | Lever paamindelsen gennem daemon-vagten. True hvis den blev antaget. | [src](../../../core/services/shadow_experiment_registry.py#L313) |

## `core/services/shadow_ledger_writer.py`
_Skygge-skrivning — den første kobling mellem drift og ledgeren._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `taellere` | `()` | — | [src](../../../core/services/shadow_ledger_writer.py#L51) |
| function | `_nulstil_for_tests` | `()` | — | [src](../../../core/services/shadow_ledger_writer.py#L55) |
| function | `shadow_append` | `(session_id, *, message_id, role, content, created_at, user_id=…, workspace_name=…, reasoning_content=…, git_sha=…, content_json=…, run_id=…)` | Skriv beskeden i ledgeren HVIS sessionen er i skygge-tilstand. | [src](../../../core/services/shadow_ledger_writer.py#L60) |

## `core/services/shadow_scan_daemon.py`
_Shadow Scan — my blindspots as visible signals._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_storage_path` | `()` | — | [src](../../../core/services/shadow_scan_daemon.py#L34) |
| function | `_shadow_log_path` | `()` | — | [src](../../../core/services/shadow_scan_daemon.py#L38) |
| function | `_load` | `()` | — | [src](../../../core/services/shadow_scan_daemon.py#L42) |
| function | `_save` | `(data)` | — | [src](../../../core/services/shadow_scan_daemon.py#L58) |
| function | `_detect_apologize_then_repeat` | `()` | If conflict_memory has multiple similar pushback patterns. | [src](../../../core/services/shadow_scan_daemon.py#L72) |
| function | `_detect_avoid_topic` | `()` | Pull from existing avoidance_detector. | [src](../../../core/services/shadow_scan_daemon.py#L101) |
| function | `_detect_overclaim_then_retract` | `()` | Self-mutation followed by rollback within a short window. | [src](../../../core/services/shadow_scan_daemon.py#L122) |
| function | `_detect_intent_behavior_gap` | `()` | Stale goals while related tools keep running. | [src](../../../core/services/shadow_scan_daemon.py#L146) |
| function | `_run_all_detectors` | `()` | — | [src](../../../core/services/shadow_scan_daemon.py#L175) |
| function | `_append_shadow_log` | `(scan)` | — | [src](../../../core/services/shadow_scan_daemon.py#L195) |
| function | `run_scan` | `()` | — | [src](../../../core/services/shadow_scan_daemon.py#L230) |
| function | `tick` | `(_seconds=…)` | — | [src](../../../core/services/shadow_scan_daemon.py#L260) |
| function | `build_shadow_scan_surface` | `()` | — | [src](../../../core/services/shadow_scan_daemon.py#L273) |
| function | `_surface_summary` | `(last)` | — | [src](../../../core/services/shadow_scan_daemon.py#L287) |
| function | `build_shadow_scan_prompt_section` | `()` | Surface strongest pattern if the last scan was within 48h. | [src](../../../core/services/shadow_scan_daemon.py#L297) |
| function | `build_shadow_feedback_section` | `()` | Generate behavioral correction if shadow scan shows elevated avoidance. | [src](../../../core/services/shadow_scan_daemon.py#L321) |

## `core/services/share_guard_store.py`
_Pending cross-user share-beslutninger — DB-backed kø (spec §4.4, Fase 6 #1)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_load` | `()` | — | [src](../../../core/services/share_guard_store.py#L19) |
| function | `_save` | `(items)` | — | [src](../../../core/services/share_guard_store.py#L24) |
| function | `record_pending` | `(*, decision_id, session_id, current_user_id, mentioned_users, text_preview, created_at)` | Registrér en pending share-beslutning. Returnér recorden. | [src](../../../core/services/share_guard_store.py#L28) |
| function | `list_pending` | `()` | Alle uafgjorte share-beslutninger (til Cowork-køen). | [src](../../../core/services/share_guard_store.py#L53) |
| function | `resolve` | `(decision_id, *, shared)` | Afgør en beslutning: shared=True (okay at dele) / False (hold privat). | [src](../../../core/services/share_guard_store.py#L58) |

## `core/services/shared_cache.py`
_SQLite-backed shared cache for cross-process state._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_ensure_table` | `()` | Create the shared_cache table on first use. Idempotent. | [src](../../../core/services/shared_cache.py#L56) |
| function | `get` | `(key)` | Return cached value, or None if missing/expired/invalid. | [src](../../../core/services/shared_cache.py#L88) |
| function | `set` | `(key, value, *, ttl_seconds)` | Store ``value`` under ``key`` with TTL. Best-effort, never raises. | [src](../../../core/services/shared_cache.py#L127) |
| function | `delete` | `(key)` | Remove a key from the cache. Best-effort, never raises. | [src](../../../core/services/shared_cache.py#L169) |
| function | `invalidate_prefix` | `(prefix)` | Remove all keys starting with ``prefix``. Returns delete count. | [src](../../../core/services/shared_cache.py#L184) |
| function | `cleanup_expired` | `()` | Purge rows whose expires_at has passed. Returns delete count. | [src](../../../core/services/shared_cache.py#L208) |
| function | `stats` | `()` | Return basic cache stats for MC visibility. | [src](../../../core/services/shared_cache.py#L230) |
| function | `build_shared_cache_surface` | `()` | MC surface — read-only meta-projection. | [src](../../../core/services/shared_cache.py#L259) |
| function | `_emit_shared_cache_event` | `(kind, payload=…)` | Defensive scoped event emitter. | [src](../../../core/services/shared_cache.py#L274) |

## `core/services/shared_language.py`
_Shared Language — tracks shorthand terms that develop between Jarvis and user._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `scan_for_shared_terms` | `(*, user_message, assistant_response, run_id=…)` | Scan conversation for potential shared language terms. | [src](../../../core/services/shared_language.py#L25) |
| function | `build_shared_language_surface` | `()` | — | [src](../../../core/services/shared_language.py#L61) |
| function | `_is_common_phrase` | `(phrase)` | — | [src](../../../core/services/shared_language.py#L82) |

## `core/services/shared_language_extended.py`
_Shared Language Extended — shorthand-udvikling og -resolution._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_now_iso` | `()` | — | [src](../../../core/services/shared_language_extended.py#L34) |
| function | `_ensure_table` | `()` | — | [src](../../../core/services/shared_language_extended.py#L38) |
| function | `_ngrams` | `(text)` | — | [src](../../../core/services/shared_language_extended.py#L60) |
| function | `_load_recent_user_messages` | `(days=…, limit=…)` | — | [src](../../../core/services/shared_language_extended.py#L71) |
| function | `propose_shorthand_terms` | `(*, min_occurrences=…, max_proposals=…)` | Scan chat messages for repeated n-grams; propose as shorthand. | [src](../../../core/services/shared_language_extended.py#L92) |
| function | `_latest_suggestion_ts` | `()` | — | [src](../../../core/services/shared_language_extended.py#L156) |
| function | `maybe_weekly_shorthand_suggestion` | `()` | Max 1 shorthand per 7 days. Returns the new term if added. | [src](../../../core/services/shared_language_extended.py#L171) |
| function | `list_shorthand_terms` | `(*, limit=…)` | — | [src](../../../core/services/shared_language_extended.py#L215) |
| function | `resolve_shorthand_text` | `(text)` | Expand shorthand in text. Returns {resolved_text, matched_terms}. | [src](../../../core/services/shared_language_extended.py#L234) |
| function | `build_shared_language_extended_surface` | `()` | — | [src](../../../core/services/shared_language_extended.py#L270) |

## `core/services/shell_confinement_report.py`
_Hver shell-sti skal SIGE om den er indespaerret — Fase 3, K10._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `rapport` | `(grund)` | Byg rapporten — eller None naar der ikke er noget at sige. | [src](../../../core/services/shell_confinement_report.py#L38) |
| function | `vedhaeft` | `(svar, grund)` | Saet rapporten paa et svar. Roerer intet andet, kaster aldrig. | [src](../../../core/services/shell_confinement_report.py#L60) |

## `core/services/short_ttl_cache.py`
_Kort TTL-cache til poll-endpoints: samme svar til samme spoerger inden for et par sekunder._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `ShortTTLCache` | `` | — | [src](../../../core/services/short_ttl_cache.py#L23) |
| method | `ShortTTLCache.__init__` | `(self, ttl_s, clock=…)` | — | [src](../../../core/services/short_ttl_cache.py#L24) |
| method | `ShortTTLCache.get_or_compute` | `(self, key, fn)` | — | [src](../../../core/services/short_ttl_cache.py#L32) |
| method | `ShortTTLCache._fresh` | `(self, key)` | — | [src](../../../core/services/short_ttl_cache.py#L49) |
| method | `ShortTTLCache.invalidate` | `(self, key=…)` | — | [src](../../../core/services/short_ttl_cache.py#L56) |

## `core/services/shutdown_window_daemon.py`
_Shutdown Window daemon — unannounced pauses to practice finitude._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `is_paused` | `()` | Return True if we are currently inside a shutdown window. | [src](../../../core/services/shutdown_window_daemon.py#L40) |
| function | `tick_shutdown_window_daemon` | `()` | Called every heartbeat tick. Decides if a shutdown window should start. | [src](../../../core/services/shutdown_window_daemon.py#L51) |
| function | `_trigger_shutdown_window` | `(*, now, pause_until, pause_minutes)` | Set the module-level pause flag and emit events. | [src](../../../core/services/shutdown_window_daemon.py#L111) |
| function | `_finitude_note` | `()` | Short note about impermanence — chosen at random, no LLM call. | [src](../../../core/services/shutdown_window_daemon.py#L153) |
| function | `build_shutdown_window_surface` | `()` | — | [src](../../../core/services/shutdown_window_daemon.py#L168) |
| function | `_experiment_enabled` | `()` | — | [src](../../../core/services/shutdown_window_daemon.py#L180) |
| function | `_days_in_month` | `(dt)` | — | [src](../../../core/services/shutdown_window_daemon.py#L189) |
| function | `_state` | `()` | — | [src](../../../core/services/shutdown_window_daemon.py#L194) |

## `core/services/side_task_authority.py`
_Side-task execution authorization, extracted before rev3 admission changes._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `dispatch_gate` | `(record, *, now=…)` | May this task start a run / agent / tool call / wake? Re-verified on EVERY call. | [src](../../../core/services/side_task_authority.py#L10) |
| function | `_authorize` | `(side_task_id, auth)` | — | [src](../../../core/services/side_task_authority.py#L42) |
| function | `authorize_by_mandate` | `(side_task_id, *, mandate_id, session_id=…, actor=…)` | Jarvis plans within an existing covering mandate. Verified before it is written. | [src](../../../core/services/side_task_authority.py#L65) |
| function | `authorize_by_owner` | `(side_task_id, *, accepted_by, role)` | Explicit owner accept of the concrete execution. Needs the verified owner role. | [src](../../../core/services/side_task_authority.py#L77) |
| function | `accept_handover` | `(side_task_id, *, accepted_by, approved_hash, title, prompt, handover_key=…)` | The owner approved an exact proposal version and handed it over: that is an explicit | [src](../../../core/services/side_task_authority.py#L87) |
| function | `governance_state` | `(record)` | received/registered/authorized/activated/executed — kept distinct (reviewed/integrated | [src](../../../core/services/side_task_authority.py#L116) |

## `core/services/side_task_inbox_adapter.py`
_Authenticated side-task origin and current execution authority for the inbox._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `capture_origin` | `(owner, supplied_session)` | — | [src](../../../core/services/side_task_inbox_adapter.py#L10) |
| function | `authorization_evidence` | `(record, auth)` | — | [src](../../../core/services/side_task_inbox_adapter.py#L22) |
| function | `occurrence` | `(record)` | — | [src](../../../core/services/side_task_inbox_adapter.py#L40) |
| function | `authority_for` | `(record, occurrence_id, *, require_occurrence=…)` | — | [src](../../../core/services/side_task_inbox_adapter.py#L45) |
| function | `resolve_authority` | `(source_id, occurrence_id)` | — | [src](../../../core/services/side_task_inbox_adapter.py#L70) |
| function | `wake_gate` | `(authority)` | — | [src](../../../core/services/side_task_inbox_adapter.py#L76) |
| function | `submit` | `(source_id)` | — | [src](../../../core/services/side_task_inbox_adapter.py#L88) |
| function | `source_event` | `(post, event)` | — | [src](../../../core/services/side_task_inbox_adapter.py#L102) |
| function | `source_decision` | `(post, action, *, reason=…, bevis=…)` | Execute a bounded done/drop decision under side_tasks lock reusing resolve lifecycle. | [src](../../../core/services/side_task_inbox_adapter.py#L153) |
| function | `timer_missing` | `(record)` | Retry only after a successful scoped read proving the exact key absent. | [src](../../../core/services/side_task_inbox_adapter.py#L295) |
| function | `retime` | `(record, key)` | Only the authenticated owner may move the deadline on this same binding. | [src](../../../core/services/side_task_inbox_adapter.py#L307) |

## `core/services/side_task_lifecycle.py`
_Pure lifecycle rules for durable side tasks._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `validate_transition` | `(old, new, *, reason=…, bevis=…)` | Return a user-facing error, or ``None`` when the transition is legal. | [src](../../../core/services/side_task_lifecycle.py#L45) |
| function | `apply_transition` | `(record, new, *, reason=…, actor=…, now=…)` | Mutate one record with timestamps and a bounded, auditable history. | [src](../../../core/services/side_task_lifecycle.py#L65) |

## `core/services/side_task_resolution.py`
_Shared audited resolution unit for side tasks._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `validate_resolve_args` | `(decision, *, reason=…, bevis=…, min_bevis=…)` | Normalize and validate resolution inputs before acquiring state locks. | [src](../../../core/services/side_task_resolution.py#L24) |
| function | `apply_resolve_in_lock` | `(found, decision, *, dispatch_gate_fn, arbejds_session=…, arbejds_run_id=…, lukket_af=…, reason=…, bevis=…, now=…)` | Apply transition, provenance fields, and lease/wakeup cleanup under med_laas. | [src](../../../core/services/side_task_resolution.py#L50) |
| function | `finalize_terminal_effects` | `(side_task_id, decision, *, gammel_vaekning=…, bevis=…, reason=…, cancel_wakeup_fn, close_inbox_fn)` | Execute post-save wakeup cancellation, inbox cleanup, and nexus notifications. | [src](../../../core/services/side_task_resolution.py#L97) |

## `core/services/side_task_tools.py`
_Tool definitions and LLM tool executors for side tasks._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_exec_flag_side_task` | `(args)` | — | [src](../../../core/services/side_task_tools.py#L17) |
| function | `_exec_list_side_tasks` | `(_args)` | — | [src](../../../core/services/side_task_tools.py#L55) |
| function | `_exec_dismiss_side_task` | `(args)` | — | [src](../../../core/services/side_task_tools.py#L89) |
| function | `_exec_activate_side_task` | `(args)` | — | [src](../../../core/services/side_task_tools.py#L103) |
| function | `_set_continuation` | `(sid, decision, args, aktiv_session_id, aktivt_run_id)` | Switch bounded in-session continuation on/off. The actor is the session's authenticated user (runtime), never an argument. | [src](../../../core/services/side_task_tools.py#L127) |
| function | `_exec_update_side_task` | `(args)` | Ret en åben sideopgave på plads — id og finding_key bevares. | [src](../../../core/services/side_task_tools.py#L148) |
| function | `_exec_snooze_side_task` | `(args)` | Udskyd en sideopgave til et tidspunkt (16/10-2026). | [src](../../../core/services/side_task_tools.py#L164) |
| function | `_exec_wake_side_task` | `(args)` | Væk en sovende opgave før tid — modstykket til `snooze`. | [src](../../../core/services/side_task_tools.py#L180) |

## `core/services/side_tasks.py`
_Side-task flag — keep the main thread focused._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_kort` | `(tekst, maks)` | Afkort ved en ORD-grænse, så en halv sætning ikke læses som en hel. | [src](../../../core/services/side_tasks.py#L57) |
| function | `_load_all` | `()` | — | [src](../../../core/services/side_tasks.py#L70) |
| function | `_publicer_aendring` | `()` | Fortæl Desk at listen er ændret — ét invaliderings-signal, ikke et delta. | [src](../../../core/services/side_tasks.py#L77) |
| function | `_save_all` | `(items)` | — | [src](../../../core/services/side_tasks.py#L105) |
| function | `_age_label` | `(created_at)` | Kort alders-tag, fx ``3 dage`` eller ``5t`` — eller None hvis ukendt. | [src](../../../core/services/side_tasks.py#L117) |
| function | `_fremtid` | `(tidsstempel)` | Et ISO-tidsstempel som tz-bevidst datetime — ``None`` hvis ulaeseligt. | [src](../../../core/services/side_tasks.py#L164) |
| function | `_vaek_loft_sekunder` | `()` | Vækningens eget loft — HENTET fra `self_wakeup`, ikke kopieret. | [src](../../../core/services/side_tasks.py#L179) |
| function | `_kort_tid` | `(tidsstempel)` | Kort LOKAL tid, fx ``17/10 09:00``. Tom streng hvis ulaeselig. | [src](../../../core/services/side_tasks.py#L197) |
| function | `sovende` | `(record, *, nu=…)` | SOVER denne opgave — ligger dens `not_before` stadig i fremtiden? | [src](../../../core/services/side_tasks.py#L205) |
| function | `sove_tekst` | `(record, *, nu=…)` | ``sover til 17/10 09:00`` — eller ``""`` hvis opgaven ikke sover. | [src](../../../core/services/side_tasks.py#L221) |
| function | `_annuller_vaekning_id` | `(vaekning_id)` | Annullér én booket vækning. Kaster aldrig. | [src](../../../core/services/side_tasks.py#L234) |
| function | `_annuller_vaekning` | `(record)` | — | [src](../../../core/services/side_tasks.py#L251) |
| function | `_book_vaekning` | `(record, *, nu=…)` | Book ÉN vækning til opgavens `not_before`. Id, eller ``""``. | [src](../../../core/services/side_tasks.py#L255) |
| function | `_ventende_vaekning_ids` | `()` | Id'er på vækninger der stadig venter. ``None`` = kunne IKKE læses. | [src](../../../core/services/side_tasks.py#L287) |
| function | `content_hash` | `(title, prompt)` | — | [src](../../../core/services/side_tasks.py#L303) |
| function | `reparer_foraeldede_hashes` | `()` | Genberegn ``content_hash`` på poster der blev redigeret før reglen fandtes. | [src](../../../core/services/side_tasks.py#L309) |
| function | `flag` | `(*, title, prompt, tldr=…, session_id=…, finding_key=…, source_run_id=…, evidence=…, not_before=…, autonomy_mode=…, max_minutes=…, max_tool_calls=…, owner_user_id=…, origin_session_id=…, parent_run_id=…, parent_id=…, intake=…)` | Rejs et flag. `not_before` (16/10-2026) gør det til en TIDSINDSTILLET | [src](../../../core/services/side_tasks.py#L348) |
| function | `snooze` | `(side_task_id, *, until, reason=…)` | Udskyd en sideopgave: den må ikke tages op før `until`. | [src](../../../core/services/side_tasks.py#L497) |
| function | `vaagn` | `(side_task_id, *, reason=…)` | Væk en sovende opgave FØR tid: ryd `not_before`, annullér vækningen. | [src](../../../core/services/side_tasks.py#L570) |
| function | `list_pending` | `()` | — | [src](../../../core/services/side_tasks.py#L603) |
| function | `list_open` | `()` | Alle åbne — ventende, køede og igangværende. | [src](../../../core/services/side_tasks.py#L607) |
| function | `list_open_synlige` | `()` | De åbne der IKKE er skjult i chatten — præcis dem kortet viser. | [src](../../../core/services/side_tasks.py#L612) |
| function | `_iso` | `(value)` | — | [src](../../../core/services/side_tasks.py#L628) |
| function | `claim_autonomous` | `(*, worker_id, lease_minutes=…, now=…)` | Atomically lease one explicitly eligible side task. | [src](../../../core/services/side_tasks.py#L636) |
| function | `attach_autonomous_session` | `(side_task_id, *, worker_id, session_id, run_id=…)` | Bind a born autonomous run and promote ``activated`` to ``running``. | [src](../../../core/services/side_tasks.py#L685) |
| function | `record_run_progress` | `(run_id, *, current_step=…)` | Copy a run heartbeat onto its side task without changing task state. | [src](../../../core/services/side_tasks.py#L703) |
| function | `reconcile_run` | `(side_task_id, *, outcome, run_id=…, error=…)` | Reconcile run exit without ever inferring task completion. | [src](../../../core/services/side_tasks.py#L720) |
| function | `kobl_agent` | `(side_task_id, *, agent_id, assignment_id, run_id=…)` | Bind an open side task to the agent assignment that works on it. | [src](../../../core/services/side_tasks.py#L753) |
| function | `frigiv_for_assignment` | `(assignment_id, *, outcome, error=…)` | Release the side task bound to a terminal assignment — without closing it. | [src](../../../core/services/side_tasks.py#L816) |
| function | `release_autonomous_claim` | `(side_task_id, *, worker_id, reason=…, retry_minutes=…)` | Release a lease when no run was born; the task stays durable and open. | [src](../../../core/services/side_tasks.py#L848) |
| function | `unreported_exhausted_autonomy` | `(*, now=…)` | Tasks whose bounded retries ended without a terminal decision. | [src](../../../core/services/side_tasks.py#L871) |
| function | `mark_autonomy_exhausted_reported` | `(side_task_id)` | — | [src](../../../core/services/side_tasks.py#L891) |
| function | `get` | `(side_task_id)` | — | [src](../../../core/services/side_tasks.py#L903) |
| function | `fuldt_mandat` | `(side_task_id, *, sendt=…)` | Det fulde mandat til en agent — og en ærlig melding om hvad der blev gjort. | [src](../../../core/services/side_tasks.py#L907) |
| function | `saet_parent` | `(side_task_id, parent_id=…)` | Sæt (eller fjern, med tom streng) en sideopgaves forælder. | [src](../../../core/services/side_tasks.py#L987) |
| function | `relations` | `(side_task_id)` | Forælder og børn for én sideopgave. Børn udledes af andres ``parent_id``. | [src](../../../core/services/side_tasks.py#L1016) |
| function | `lager_sti` | `()` | Den FYSISKE fil hvor side-opgaverne bor — aldrig en gættet tabel. | [src](../../../core/services/side_tasks.py#L1039) |
| function | `projektion` | `(record, *, maks=…)` | Budgetstyret visning af et mandat — aldrig en destruktion. | [src](../../../core/services/side_tasks.py#L1067) |
| function | `verify_side_task` | `(side_task_id)` | Slå en side-opgave op i det lager den faktisk bor i, og sig HVOR. | [src](../../../core/services/side_tasks.py#L1098) |
| function | `list_alle` | `(*, maks=…, med_alle_aabne=…)` | Nyeste opgaver på tværs af status, inklusive lukkede. | [src](../../../core/services/side_tasks.py#L1129) |
| function | `opdater` | `(side_task_id, **aendringer)` | Redigér en sideopgave der endnu ikke er taget op. | [src](../../../core/services/side_tasks.py#L1163) |
| function | `sync_intake_version` | `(side_task_id, *, title, prompt, payload_hash=…, proposal_id=…)` | Før en redigeret Nexus-proposal ind i den sideopgave intake registrerede. | [src](../../../core/services/side_tasks.py#L1280) |
| function | `update_continuation` | `(side_task_id, fn)` | Locked read-modify-write of the task's persisted `continuation` object (in-session continuation state). | [src](../../../core/services/side_tasks.py#L1372) |
| function | `set_next_step` | `(side_task_id, text)` | Record the next concrete step of an OPEN task. Allowed while the task runs (unlike `opdater`): it is progress state, not content — | [src](../../../core/services/side_tasks.py#L1387) |
| function | `resolve` | `(side_task_id, *, decision, arbejds_session=…, arbejds_run_id=…, lukket_af=…, reason=…, bevis=…)` | Apply one audited lifecycle transition. | [src](../../../core/services/side_tasks.py#L1402) |
| function | `_luk_indbakke_poster` | `(side_task_id, decision, *, bevis, reason, owner_id=…, allowed_session_id=…)` | Luk indbakke-poster der handler om DENNE terminale sideopgave. | [src](../../../core/services/side_tasks.py#L1446) |
| function | `saet_skjult` | `(side_task_id, *, skjult=…)` | Vis eller skjul en ÅBEN opgave i chatkortet. Rører ikke dens status. | [src](../../../core/services/side_tasks.py#L1512) |
| function | `arbejds_session_for` | `(session_id)` | Den ÅBNE side-opgave denne samtale blev startet for — eller ``None``. | [src](../../../core/services/side_tasks.py#L1540) |
| function | `side_tasks_prompt_section` | `(session_id=…)` | Listen over åbne side-opgaver — og en eksplicit lukke-instruks når | [src](../../../core/services/side_tasks.py#L1572) |
| function | `_minutter_siden` | `(tidsstempel)` | Minutter siden et ISO-tidsstempel — ``None`` hvis det ikke kan læses. | [src](../../../core/services/side_tasks.py#L1669) |
| function | `_sidst_aktiv` | `(session_id)` | Hvornår samtalen sidst sagde noget (`chat_sessions.updated_at`). | [src](../../../core/services/side_tasks.py#L1691) |
| function | `_arbejds_run_aktiv` | `(session_id)` | Et langt run må ikke omklassificeres på grund af stille chat-historik. | [src](../../../core/services/side_tasks.py#L1715) |
| function | `_assignment_status` | `(assignment_id, owner_user_id)` | Slå assignmentets status op. `None` = ved ikke (læsningen fejlede). | [src](../../../core/services/side_tasks.py#L1733) |
| function | `fej_faerdige` | `(*, stilstand_minutter=…)` | Flyt forladte `activated` opgaver tilbage til `pending`. | [src](../../../core/services/side_tasks.py#L1753) |

## `core/services/signal_baseline.py`
_Persisted signal-baseline with cold-start guard (Task C1)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_store_key` | `(scope)` | Durable KV key for ``scope``. None/empty → the global key, unchanged. | [src](../../../core/services/signal_baseline.py#L47) |
| function | `_load` | `(scope=…)` | Read the whole baseline dict for ``scope``. Fail-closed to {}. | [src](../../../core/services/signal_baseline.py#L55) |
| function | `_save` | `(baselines, scope=…)` | — | [src](../../../core/services/signal_baseline.py#L74) |
| function | `get_baseline` | `(signal, scope=…)` | Last recorded value for ``signal`` in ``scope``; None if never recorded. | [src](../../../core/services/signal_baseline.py#L84) |
| function | `set_baseline` | `(signal, value, scope=…)` | Persist ``value`` durably as the new baseline for ``signal`` in ``scope``. | [src](../../../core/services/signal_baseline.py#L95) |
| function | `is_cold_start` | `(min_signals=…, scope=…)` | True until ``min_signals`` distinct baselines exist *within* ``scope``. | [src](../../../core/services/signal_baseline.py#L115) |
| function | `clear_all` | `(scope=…)` | Drop all baselines in ``scope`` (test helper). Self-safe. | [src](../../../core/services/signal_baseline.py#L134) |

## `core/services/signal_decay_daemon.py`
_Signal decay daemon — archive and delete stale signals across all signal tables._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `tick_signal_decay_daemon` | `()` | Run signal decay if cadence elapsed. Returns stats dict. | [src](../../../core/services/signal_decay_daemon.py#L35) |
| function | `get_signal_decay_stats` | `()` | — | [src](../../../core/services/signal_decay_daemon.py#L91) |
| function | `build_signal_decay_surface` | `()` | — | [src](../../../core/services/signal_decay_daemon.py#L98) |

## `core/services/signal_delta_trigger.py`
_Signal-delta trigger (C2) — pure, NON-LLM event-driven dispatch decision._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_scoped_key` | `(base, scope)` | Namespace a durable key by ``scope``. None → the global key, unchanged. | [src](../../../core/services/signal_delta_trigger.py#L43) |
| function | `_db` | `()` | Lazy import so this module is importable/pure without a live DB, and so | [src](../../../core/services/signal_delta_trigger.py#L75) |
| function | `_baseline` | `()` | Lazy import of C1's baseline module (built in parallel). | [src](../../../core/services/signal_delta_trigger.py#L83) |
| function | `_bl_is_cold_start` | `(baseline, scope)` | — | [src](../../../core/services/signal_delta_trigger.py#L94) |
| function | `_bl_get` | `(baseline, name, scope)` | — | [src](../../../core/services/signal_delta_trigger.py#L100) |
| function | `_bl_set` | `(baseline, name, val, scope)` | — | [src](../../../core/services/signal_delta_trigger.py#L106) |
| function | `_cfg_float` | `(db, name, default)` | — | [src](../../../core/services/signal_delta_trigger.py#L113) |
| function | `_load_float` | `(db, key, default)` | — | [src](../../../core/services/signal_delta_trigger.py#L120) |
| function | `_store_float` | `(db, key, value)` | — | [src](../../../core/services/signal_delta_trigger.py#L127) |
| function | `_load_hot` | `(db, key=…)` | — | [src](../../../core/services/signal_delta_trigger.py#L134) |
| function | `_store_hot` | `(db, hot, key=…)` | — | [src](../../../core/services/signal_delta_trigger.py#L144) |
| function | `_tal` | `(vaerdi, default)` | Læs ét tal fra en gemt tilstand — ellers ``default``. | [src](../../../core/services/signal_delta_trigger.py#L151) |
| function | `_load_drift` | `(db, key=…)` | Durable drift-tilstand pr. signal: ``{"anchor": float, "away": int}``. | [src](../../../core/services/signal_delta_trigger.py#L163) |
| function | `_store_drift` | `(db, state, key=…)` | — | [src](../../../core/services/signal_delta_trigger.py#L187) |
| function | `_reason` | `(crossed, movements, theta_abs)` | — | [src](../../../core/services/signal_delta_trigger.py#L204) |
| function | `evaluate` | `(signals, scope=…)` | Decide whether a real change warrants a dispatch. | [src](../../../core/services/signal_delta_trigger.py#L212) |

## `core/services/signal_network_visualizer.py`
_Signal Network Visualizer — Jarvis' self-model as a living network._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `get_current_network_state` | `()` | Get current network state with nodes and edges. | [src](../../../core/services/signal_network_visualizer.py#L36) |
| function | `describe_inner_network` | `()` | Get a description of the inner network. | [src](../../../core/services/signal_network_visualizer.py#L113) |
| function | `get_signal_strengths` | `()` | Get signal strengths for each signal type. | [src](../../../core/services/signal_network_visualizer.py#L132) |
| function | `format_network_for_prompt` | `()` | Format network state for prompt injection. | [src](../../../core/services/signal_network_visualizer.py#L149) |
| function | `build_signal_network_visualizer_surface` | `()` | Build MC surface for signal network visualizer. | [src](../../../core/services/signal_network_visualizer.py#L157) |
| function | `_emit_signal_network_visualizer_event` | `(kind, payload=…)` | Emit a scoped event for cartographer observability. | [src](../../../core/services/signal_network_visualizer.py#L175) |

## `core/services/signal_noise_guard.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `normalize_signal_text` | `(text)` | — | [src](../../../core/services/signal_noise_guard.py#L110) |
| function | `strip_signal_wrappers` | `(text)` | — | [src](../../../core/services/signal_noise_guard.py#L114) |
| function | `is_noisy_signal_text` | `(text)` | — | [src](../../../core/services/signal_noise_guard.py#L140) |
| function | `looks_like_substantive_runtime_topic` | `(text)` | — | [src](../../../core/services/signal_noise_guard.py#L157) |
| function | `stable_signal_slug` | `(text, *, fallback=…)` | — | [src](../../../core/services/signal_noise_guard.py#L172) |
| function | `build_bounded_hypothesis_text` | `(topic)` | — | [src](../../../core/services/signal_noise_guard.py#L185) |

## `core/services/signal_pressure_accumulator.py`
_Signal Pressure Accumulator — generativ autonomi: fra signal til presning._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `PressureVector` | `` | En akkumuleret presningsvektor — retning + styrke over tid. | [src](../../../core/services/signal_pressure_accumulator.py#L68) |
| function | `_make_id` | `(direction, topic)` | Stable key for a pressure vector based on direction+topic. | [src](../../../core/services/signal_pressure_accumulator.py#L91) |
| function | `ingest_signal` | `(signal_family, signal_data)` | Ingest a single signal into the pressure accumulator. | [src](../../../core/services/signal_pressure_accumulator.py#L100) |
| function | `decay_all` | `()` | Apply decay to all pressure vectors. Called once per tick. | [src](../../../core/services/signal_pressure_accumulator.py#L161) |
| function | `get_all_pressures` | `()` | Return all active pressure vectors, sorted by accumulated (strongest first). | [src](../../../core/services/signal_pressure_accumulator.py#L187) |
| function | `get_pressure` | `(direction, topic)` | Get a specific pressure vector. | [src](../../../core/services/signal_pressure_accumulator.py#L192) |
| function | `get_dominant_pressures` | `(min_accumulated=…)` | Return pressures above a minimum threshold — these are the ones that matter. | [src](../../../core/services/signal_pressure_accumulator.py#L197) |
| function | `snapshot` | `()` | Return a serializable snapshot of current pressure state. | [src](../../../core/services/signal_pressure_accumulator.py#L202) |
| function | `run_pressure_accumulator_tick` | `()` | Run one tick of the pressure accumulator. | [src](../../../core/services/signal_pressure_accumulator.py#L219) |

## `core/services/signal_surface_gc.py`
_Garbage collector for runtime signal-surface trackers._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_force_archive` | `(*, items, id_field, update_fn, label)` | — | [src](../../../core/services/signal_surface_gc.py#L33) |
| function | `collect` | `()` | Run a full GC pass across the three signal-surface trackers. | [src](../../../core/services/signal_surface_gc.py#L75) |

## `core/services/signal_surface_router.py`
_Signal Surface Router — maps surface names to build functions._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_build_router` | `()` | Build name → function mapping. Local imports stay lazy. | [src](../../../core/services/signal_surface_router.py#L11) |
| function | `_get_router` | `()` | — | [src](../../../core/services/signal_surface_router.py#L261) |
| function | `get_surface_names` | `()` | — | [src](../../../core/services/signal_surface_router.py#L268) |
| function | `resolve_surface` | `(name)` | — | [src](../../../core/services/signal_surface_router.py#L272) |
| function | `read_surface` | `(name)` | Read a named surface. Returns {"error": ..., "valid": [...]} for unknown names. | [src](../../../core/services/signal_surface_router.py#L276) |
| function | `list_all_surfaces` | `()` | Call all registered surfaces. Per-surface exceptions caught and returned as errors. | [src](../../../core/services/signal_surface_router.py#L301) |

## `core/services/signal_tracking_framework.py`
_Spec-driven framework for the ``*_signal_tracking`` family._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `parse_dt` | `(value, *, z_normalize=…, tz_normalize=…)` | ISO → datetime, superset of the 12 original variants. | [src](../../../core/services/signal_tracking_framework.py#L50) |
| function | `merge_fragments` | `(*parts, cap=…, sep=…)` | De-duplicated, whitespace-normalised join of text fragments (capped). | [src](../../../core/services/signal_tracking_framework.py#L70) |
| function | `_default_early_retire` | `(_item)` | — | [src](../../../core/services/signal_tracking_framework.py#L86) |
| class | `SignalTrackingSpec` | `` | Everything the framework needs to run one signal's lifecycle. | [src](../../../core/services/signal_tracking_framework.py#L91) |
| method | `SignalTrackingSpec.ev` | `(self, leaf)` | — | [src](../../../core/services/signal_tracking_framework.py#L166) |
| method | `SignalTrackingSpec.new_signal_id` | `(self)` | — | [src](../../../core/services/signal_tracking_framework.py#L169) |
| function | `track_for_visible_turn` | `(spec, *, session_id, run_id, user_message=…, context=…)` | Extract candidates for this turn and persist them. Never raises. | [src](../../../core/services/signal_tracking_framework.py#L175) |
| function | `refresh_statuses` | `(spec)` | Mark long-inactive signals stale. | [src](../../../core/services/signal_tracking_framework.py#L210) |
| function | `_resolve_sweep_table` | `(spec)` | Table name for the sweep, verified against sqlite_master (never guessed). | [src](../../../core/services/signal_tracking_framework.py#L233) |
| function | `_sweep_stale_signals` | `(spec)` | SQL set-operation: mark old *active* rows stale, bounded per call. | [src](../../../core/services/signal_tracking_framework.py#L265) |
| function | `_stale_candidates` | `(table, placeholders)` | Shared predicate for the read probe and the atomic bounded update. | [src](../../../core/services/signal_tracking_framework.py#L291) |
| function | `_sweep_older_than` | `(spec, table, days)` | — | [src](../../../core/services/signal_tracking_framework.py#L300) |
| function | `sweep_stale_rows` | `(*, table, statuses, stale_after_days, stale_status=…, stale_reason=…, batch=…)` | Generisk stale-sweep for tabeller der IKKE er signal-specs. | [src](../../../core/services/signal_tracking_framework.py#L343) |
| function | `_sweep_early_retire` | `(spec, table)` | Apply the early-retire predicate inside the narrow window between the two | [src](../../../core/services/signal_tracking_framework.py#L400) |
| function | `_refresh_via_scan` | `(spec)` | Legacy bounded scan — only reached for early-retire specs or when the | [src](../../../core/services/signal_tracking_framework.py#L461) |
| function | `build_surface` | `(spec, *, limit=…)` | Refresh, list, bucket by status, summarise — the read surface. | [src](../../../core/services/signal_tracking_framework.py#L499) |
| function | `persist_signals` | `(spec, *, signals, session_id, run_id)` | Upsert candidates, supersede same-group siblings, publish events. | [src](../../../core/services/signal_tracking_framework.py#L537) |
| function | `_supersede_and_publish` | `(spec, *, signal, item, now)` | — | [src](../../../core/services/signal_tracking_framework.py#L574) |
| function | `_publish_lifecycle` | `(spec, *, item)` | — | [src](../../../core/services/signal_tracking_framework.py#L600) |
| function | `make_candidate` | `(spec, *, signal_type, discriminator, key, status, title, summary, rationale, status_reason, source_items=…, confidence=…, group_value=…, source_kind=…, fragment_cap=…)` | Build a candidate dict with a spec-formatted canonical_key. | [src](../../../core/services/signal_tracking_framework.py#L624) |
| function | `stronger_confidence` | `(*values, ranks=…)` | Highest-ranked confidence among ``values`` (S-family merge). | [src](../../../core/services/signal_tracking_framework.py#L678) |
| function | `_publish` | `(event_name, payload)` | — | [src](../../../core/services/signal_tracking_framework.py#L690) |

## `core/services/silence_detector.py`
_Silence Detector — what is the user NOT saying?_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `detect_silence_signals` | `(*, recent_topics, expected_topics, conversation_length=…, user_corrections=…)` | Detect what's missing from the conversation. | [src](../../../core/services/silence_detector.py#L17) |
| function | `build_silence_surface` | `()` | — | [src](../../../core/services/silence_detector.py#L62) |

## `core/services/silence_listener.py`
_Silence Listener — experience of empty space._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_load` | `()` | — | [src](../../../core/services/silence_listener.py#L47) |
| function | `_save` | `(oplevelser)` | — | [src](../../../core/services/silence_listener.py#L57) |
| function | `_tekstur` | `(duration_seconds)` | (ord, grundlag) for hvordan stilheden var. | [src](../../../core/services/silence_listener.py#L61) |
| function | `experience_silence` | `(duration_seconds)` | Optag en stilhed. Kaster aldrig. Returnerer posten, eller None. | [src](../../../core/services/silence_listener.py#L85) |
| function | `describe_silence` | `()` | — | [src](../../../core/services/silence_listener.py#L109) |
| function | `format_silence_for_prompt` | `()` | — | [src](../../../core/services/silence_listener.py#L118) |
| function | `reset_silence_listener` | `()` | Nulstil. Rydder OGSÅ disken — ellers ville næste læsning hente det | [src](../../../core/services/silence_listener.py#L125) |
| function | `build_silence_listener_surface` | `()` | — | [src](../../../core/services/silence_listener.py#L131) |

## `core/services/silence_patterns.py`
_Silence Patterns — hvad brugeren IKKE siger._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `SilenceSignal` | `` | — | [src](../../../core/services/silence_patterns.py#L27) |
| function | `_now_iso` | `()` | — | [src](../../../core/services/silence_patterns.py#L35) |
| function | `_parse_iso` | `(value)` | — | [src](../../../core/services/silence_patterns.py#L39) |
| function | `_topic_key` | `(text)` | — | [src](../../../core/services/silence_patterns.py#L52) |
| function | `_load_recent_user_messages` | `(lookback_days)` | Load recent user messages from chat_messages table. | [src](../../../core/services/silence_patterns.py#L59) |
| function | `_load_recent_events` | `(lookback_days)` | Pull recent events from event_bus — filtered for execution + tool signals. | [src](../../../core/services/silence_patterns.py#L86) |
| function | `_load_open_loop_topics` | `(limit=…)` | Pull open loop titles/summaries for avoidance detection. | [src](../../../core/services/silence_patterns.py#L102) |
| function | `detect_silence_patterns` | `(*, lookback_days=…)` | Detect silence signals from chat history + event stream. | [src](../../../core/services/silence_patterns.py#L124) |
| function | `render_soft_question` | `(signal)` | Generate a natural Danish follow-up question for a silence signal. | [src](../../../core/services/silence_patterns.py#L258) |
| function | `build_silence_patterns_surface` | `()` | MC surface for silence patterns. | [src](../../../core/services/silence_patterns.py#L282) |

## `core/services/silent_chain_break.py`
_Detektor: en bash-kæde der brød tavst ved et ``&&``-led._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_led` | `(command)` | Split i (operator, led) på top-niveau. Første led har operator ''. | [src](../../../core/services/silent_chain_break.py#L63) |
| function | `_kort` | `(led, max_len=…)` | Ét led som én læsbar linje — nok til at genkende kommandoen, ikke mere. | [src](../../../core/services/silent_chain_break.py#L117) |
| function | `silent_chain_break` | `(command, exit_code)` | Ren detektor. Fund-dict hvis en REN ``&&``-kæde brød, ellers None. | [src](../../../core/services/silent_chain_break.py#L127) |
| function | `_record` | `(fund)` | Fød fundet ind i `lessons` — kilden Smiths fejl-detektor læser. | [src](../../../core/services/silent_chain_break.py#L172) |
| function | `observe` | `(tool_name, arguments, result)` | Kaldes fra `execute_tool` efter hvert kald. Self-safe → None. | [src](../../../core/services/silent_chain_break.py#L213) |
| function | `_observe_impl` | `(tool_name, arguments, result)` | — | [src](../../../core/services/silent_chain_break.py#L228) |

## `core/services/simple_tool_executor.py`
_Native tool_calls executor (extracted from visible_runs.py, Boy-Scout 2026-07-08)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_prepare_call` | `(tc, *, force, run_id, session_id, user_message, controller, round_seen, user_present=…, call_id=…)` | Single-thread prep for one call: parse/stamp args, signature, dedup, cache, | [src](../../../core/services/simple_tool_executor.py#L27) |
| function | `_stempl_result_call_ids` | `(plan)` | Giv hvert short-circuit-resultat sit EGET call_id. | [src](../../../core/services/simple_tool_executor.py#L328) |
| function | `_finalize_call` | `(token, raw_result, *, controller, exec_fmt)` | Single-thread finalize for one executed call: soft-warn wrap, mark-seen on | [src](../../../core/services/simple_tool_executor.py#L348) |
| function | `_tag_checkpoint_hvis_redigering` | `(calls, session_id)` | Self-safe: en fejl her maa aldrig forhindre selve redigeringen. | [src](../../../core/services/simple_tool_executor.py#L479) |
| function | `admit_round` | `(tool_calls, *, cap, run_id=…, vej=…)` | Admission: hvilke BESTILTE kald må dispatches — afgjort FØR annoncering. | [src](../../../core/services/simple_tool_executor.py#L497) |
| function | `prepare_round` | `(tool_calls, *, force=…, run_id=…, session_id=…, user_message=…, user_present=…)` | Kør ALLE gates én gang for en hel runde — FØR noget annonceres. | [src](../../../core/services/simple_tool_executor.py#L532) |
| function | `_effektiv_boelge_cap` | `()` | Boelgestoerrelsen — ÉN kilde, ikke to. | [src](../../../core/services/simple_tool_executor.py#L570) |
| function | `_snit_og_rapporter` | `(tool_calls, *, cap, run_id=…)` | Snit runden til ``cap`` og mål hvad der blev BESTILT, ikke hvad der slap igennem. | [src](../../../core/services/simple_tool_executor.py#L587) |
| function | `_afbrudt_foer_dispatch_resultat` | `(name, arguments, call_id)` | Ærligt resultat for et kald der blev stoppet FØR dispatch inde i bølgen. | [src](../../../core/services/simple_tool_executor.py#L628) |
| function | `_execute_simple_tool_calls` | `(tool_calls, *, force=…, run_id=…, session_id=…, user_message=…, user_present=…, output_buffer=…, er_afbrudt=…, on_dispatch=…, prepared=…)` | Execute native tool_calls directly via simple_tools. Returns results. | [src](../../../core/services/simple_tool_executor.py#L646) |
| function | `_execute_local_tool_calls` | `(tool_calls, *, force=…, run_id=…, session_id=…, user_message=…, user_present=…, prepared=…)` | Path B (local_tool_exec) executor — server-owned transcript, CLIENT-side run. | [src](../../../core/services/simple_tool_executor.py#L923) |

## `core/services/skill_autosurface.py`
_Owner-approved allowlist governing jarvis-code skill auto-surfacing (Fase 3)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_read_store` | `()` | — | [src](../../../core/services/skill_autosurface.py#L30) |
| function | `_write_store` | `(data)` | — | [src](../../../core/services/skill_autosurface.py#L46) |
| function | `_emit_governance_event` | `(kind, payload=…)` | Self-safe eventbus emission — observability must never break approval flow. | [src](../../../core/services/skill_autosurface.py#L54) |
| function | `list_approved` | `()` | Owner-approved skill names eligible for auto-surfacing. Empty on a fresh/corrupt store. | [src](../../../core/services/skill_autosurface.py#L63) |
| function | `approve_skill` | `(name, *, role)` | Owner-only. Validates against installed skills (skill_engine.skill_exists). | [src](../../../core/services/skill_autosurface.py#L68) |
| function | `revoke_skill` | `(name, *, role)` | Owner-only. Removes `name` from the allowlist if present. | [src](../../../core/services/skill_autosurface.py#L91) |
| function | `filter_to_approved` | `(names)` | Narrow `names` to the owner-approved allowlist, gated by the master flag. | [src](../../../core/services/skill_autosurface.py#L106) |

## `core/services/skill_contract_registry.py`
_Skill Contract Registry — formal contracts for capabilities._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `SkillSpec` | `` | Immutable skill identity. | [src](../../../core/services/skill_contract_registry.py#L23) |
| class | `SkillPermissionSpec` | `` | Required scopes for a skill to run. | [src](../../../core/services/skill_contract_registry.py#L32) |
| class | `SkillManifest` | `` | Bundle of spec + permissions + schemas. | [src](../../../core/services/skill_contract_registry.py#L40) |
| function | `register_skill` | `(manifest)` | Register a skill manifest. Overwrites prior entry with same name. | [src](../../../core/services/skill_contract_registry.py#L54) |
| function | `get_manifest` | `(name)` | — | [src](../../../core/services/skill_contract_registry.py#L59) |
| function | `list_manifests` | `()` | — | [src](../../../core/services/skill_contract_registry.py#L63) |
| function | `check_permissions` | `(name, granted_scopes)` | Evaluate whether granted scopes satisfy a skill's required scopes. | [src](../../../core/services/skill_contract_registry.py#L67) |
| function | `_auto_register_known_skills` | `()` | Seed registry with contracts for well-known built-in capabilities. | [src](../../../core/services/skill_contract_registry.py#L93) |
| function | `build_skill_contract_registry_surface` | `()` | Mission Control surface. | [src](../../../core/services/skill_contract_registry.py#L194) |
| function | `_emit_skill_contract_registry_event` | `(kind, payload=…)` | Emit a scoped event for cartographer observability. | [src](../../../core/services/skill_contract_registry.py#L226) |

## `core/services/skill_engine.py`
_Skill Engine — SKILL.md loader for Jarvis._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `Skill` | `` | A loaded skill from disk. | [src](../../../core/services/skill_engine.py#L48) |
| function | `_parse_skill_md` | `(path)` | Parse a SKILL.md file and return a Skill dataclass. | [src](../../../core/services/skill_engine.py#L71) |
| function | `_find_skill_md` | `(mappe)` | — | [src](../../../core/services/skill_engine.py#L174) |
| function | `_scan_skills` | `()` | Scan SKILLS_ROOT for all skills (mappe med SKILL.md). | [src](../../../core/services/skill_engine.py#L182) |
| function | `reload_skills` | `()` | Force-reload all skills from disk. Returns summary. | [src](../../../core/services/skill_engine.py#L253) |
| function | `get_skill` | `(name)` | Get a single skill by name. Lazy-loads if not cached. | [src](../../../core/services/skill_engine.py#L272) |
| function | `list_skills` | `(tag=…)` | List all skills, optionally filtered by tag. | [src](../../../core/services/skill_engine.py#L287) |
| function | `skill_exists` | `(name)` | Check if a skill exists on disk. | [src](../../../core/services/skill_engine.py#L313) |
| function | `_collect_registered_tool_names` | `()` | Return the set of registered tool names (normalized form). | [src](../../../core/services/skill_engine.py#L318) |
| function | `_skill_quality_nudges` | `(name, description, instructions, use_when=…, tags=…)` | Return non-blocking quality nudges for installable skill proposals. | [src](../../../core/services/skill_engine.py#L350) |
| function | `validate_skill_proposal` | `(name, description, instructions, use_when=…, tags=…)` | Validate that a proposed skill would be installable by create_skill(). | [src](../../../core/services/skill_engine.py#L421) |
| function | `create_skill` | `(name, description, instructions, use_when=…, tags=…, readonly=…)` | Create a new skill directory with SKILL.md on disk. | [src](../../../core/services/skill_engine.py#L502) |
| function | `delete_skill` | `(name, *, force=…)` | Delete a skill directory from disk. | [src](../../../core/services/skill_engine.py#L582) |
| function | `_indholds_hash` | `(skill)` | Fingeraftryk af det en skill FAKTISK siger til modellen. | [src](../../../core/services/skill_engine.py#L613) |
| function | `_noter_hvis_indhold_aendret` | `(skill)` | Har denne skills tekst ændret sig siden sidst vi læste den? | [src](../../../core/services/skill_engine.py#L629) |
| function | `get_skill_instructions` | `(name)` | Get the full instructions + context for a skill (for prompt injection). | [src](../../../core/services/skill_engine.py#L686) |
| function | `search_skills` | `(query)` | Simple keyword search across skill names, descriptions, and instructions. | [src](../../../core/services/skill_engine.py#L734) |
| function | `build_skill_engine_surface` | `()` | Mission Control surface. | [src](../../../core/services/skill_engine.py#L757) |
| function | `_ensure_audit_table` | `()` | Idempotent: ensure skill_audit_log table exists. | [src](../../../core/services/skill_engine.py#L786) |
| function | `_build_skill_snapshot` | `(name)` | Build a portable snapshot dict for a skill. | [src](../../../core/services/skill_engine.py#L814) |
| function | `_record_audit_entry` | `(skill_name, action, *, diff_summary=…, reason=…, snapshot=…)` | Record a skill mutation in the audit log. Never raises. | [src](../../../core/services/skill_engine.py#L833) |
| function | `get_skill_history` | `(name, limit=…)` | Return audit trail for a single skill, newest first. | [src](../../../core/services/skill_engine.py#L877) |
| function | `list_recent_skill_changes` | `(limit=…)` | Return most recent skill mutations across all skills. | [src](../../../core/services/skill_engine.py#L914) |
| function | `update_skill` | `(name, *, description=…, instructions=…, use_when=…, tags=…, reason=…)` | Update an existing skill's metadata and/or instructions. Logs audit. | [src](../../../core/services/skill_engine.py#L940) |
| function | `_emit_skill_engine_event` | `(kind, payload=…)` | Emit a scoped event for cartographer observability. | [src](../../../core/services/skill_engine.py#L1032) |
| function | `record_skill_usage` | `(skill_name, *, source=…, success=…, query=…, context_tags=…, score=…)` | Record that a skill was used. Never raises. | [src](../../../core/services/skill_engine.py#L1048) |
| function | `analyze_skill_usage` | `(days=…, min_invocations=…)` | Analyze skill usage patterns and generate improvement proposals. | [src](../../../core/services/skill_engine.py#L1094) |
| function | `get_skill_usage_stats` | `(name=…, days=…, limit=…)` | Return raw usage stats for a skill (or all skills if name is None). | [src](../../../core/services/skill_engine.py#L1224) |

