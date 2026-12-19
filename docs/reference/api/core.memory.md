# `core.memory` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `core/memory/__init__.py`

_(no top-level classes or functions)_

## `core/memory/enrichment_scope.py`
_Authoritative admission scope for private-layer micro-batches._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `partition_for_run` | `(run_id)` | Bind batching to persisted principal, workspace, session and lane. | [src](../../../core/memory/enrichment_scope.py#L11) |

## `core/memory/inner_enrichment_batch.py`
_Same-template micro-batching for inner_enrichment (slice B, hardened)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `normalize_partition` | `(partition)` | Declared partition or None. Empty/blank = not declared. | [src](../../../core/memory/inner_enrichment_batch.py#L49) |
| function | `build_batch_prompt` | `(system_prompt, user_messages)` | Build (system, user) for one batch call with structured items. | [src](../../../core/memory/inner_enrichment_batch.py#L57) |
| function | `_reject_duplicate_keys` | `(pairs)` | — | [src](../../../core/memory/inner_enrichment_batch.py#L90) |
| function | `parse_batch_response` | `(text, count)` | Parse a JSON-array response to {id: text}, strictly (F03, F07). | [src](../../../core/memory/inner_enrichment_batch.py#L99) |
| class | `InnerEnrichmentBatcher` | `` | Bounded, generation-sealed micro-batcher with injected deps. | [src](../../../core/memory/inner_enrichment_batch.py#L149) |
| method | `InnerEnrichmentBatcher.__init__` | `(self, *, call_llm, sanitize_for_kind, mode_fn, observe, window_seconds, max_items=…, wait_timeout_seconds=…, max_pending_global=…, max_pending_per_partition=…, max_active_jobs=…, max_item_chars=…, max_output_tokens_per_item=…, kinds=…)` | — | [src](../../../core/memory/inner_enrichment_batch.py#L152) |
| method | `InnerEnrichmentBatcher.enrich` | `(self, kind, system_prompt, user_message, *, partition=…)` | Single call, shadow batch or batch, per flags. Default single. | [src](../../../core/memory/inner_enrichment_batch.py#L191) |
| method | `InnerEnrichmentBatcher._new_item` | `(self, partition, kind, system, user, mode, deadline, single_result=…)` | — | [src](../../../core/memory/inner_enrichment_batch.py#L248) |
| method | `InnerEnrichmentBatcher._enqueue` | `(self, item)` | Queue item; seal+dispatch at exactly max_items. False = full. | [src](../../../core/memory/inner_enrichment_batch.py#L264) |
| method | `InnerEnrichmentBatcher._seal_locked` | `(self, key)` | — | [src](../../../core/memory/inner_enrichment_batch.py#L301) |
| method | `InnerEnrichmentBatcher._flush` | `(self, key, generation)` | Timer/flush entry: stale generations are no-ops (F04). | [src](../../../core/memory/inner_enrichment_batch.py#L314) |
| method | `InnerEnrichmentBatcher._dispatch` | `(self, key, generation, items)` | — | [src](../../../core/memory/inner_enrichment_batch.py#L324) |
| method | `InnerEnrichmentBatcher._run_batch` | `(self, key, generation, items)` | — | [src](../../../core/memory/inner_enrichment_batch.py#L333) |
| method | `InnerEnrichmentBatcher._run_batch_bounded` | `(self, partition, kind, system_prompt, mode, items)` | — | [src](../../../core/memory/inner_enrichment_batch.py#L338) |
| method | `InnerEnrichmentBatcher._shadow_agrees` | `(self, kind, item, batch_item_text)` | — | [src](../../../core/memory/inner_enrichment_batch.py#L429) |
| method | `InnerEnrichmentBatcher._release_pending_locked` | `(self, item)` | — | [src](../../../core/memory/inner_enrichment_batch.py#L444) |
| method | `InnerEnrichmentBatcher._claim_terminal` | `(self, item, result)` | Atomically become the item's one terminal outcome. | [src](../../../core/memory/inner_enrichment_batch.py#L454) |
| method | `InnerEnrichmentBatcher._terminate` | `(self, item, result)` | — | [src](../../../core/memory/inner_enrichment_batch.py#L472) |
| method | `InnerEnrichmentBatcher._fallback_single` | `(self, item)` | Exactly one fallback owner; none after the deadline (F05/F12). | [src](../../../core/memory/inner_enrichment_batch.py#L475) |

## `core/memory/inner_llm_enrichment.py`
_Async LLM enrichment for private memory pipeline layers._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_sanitize_private_inner_note_enrichment` | `(text)` | — | [src](../../../core/memory/inner_llm_enrichment.py#L41) |
| function | `_sanitize_private_growth_note_enrichment` | `(text)` | — | [src](../../../core/memory/inner_llm_enrichment.py#L46) |
| function | `_sanitize_inner_voice_enrichment` | `(text)` | Reuse inner-voice sanitization before writing enriched voice lines. | [src](../../../core/memory/inner_llm_enrichment.py#L60) |
| function | `_sanitize_private_layer_text` | `(text, *, max_len=…)` | — | [src](../../../core/memory/inner_llm_enrichment.py#L70) |
| function | `_resolve_enrichment_target` | `()` | Resolve the PRIMARY target for inner enrichment. | [src](../../../core/memory/inner_llm_enrichment.py#L93) |
| function | `_resolve_ollama_fallback_target` | `()` | — | [src](../../../core/memory/inner_llm_enrichment.py#L124) |
| function | `_synthetic_groq_target` | `()` | — | [src](../../../core/memory/inner_llm_enrichment.py#L142) |
| function | `_build_inner_note_prompt` | `(payload, chat_context)` | Return (system_prompt, user_message) for inner note enrichment. | [src](../../../core/memory/inner_llm_enrichment.py#L181) |
| function | `_build_growth_note_prompt` | `(payload, chat_context)` | Return (system_prompt, user_message) for growth note enrichment. | [src](../../../core/memory/inner_llm_enrichment.py#L203) |
| function | `_build_inner_voice_prompt` | `(payload, chat_context)` | Return (system_prompt, user_message) for inner voice enrichment. | [src](../../../core/memory/inner_llm_enrichment.py#L225) |
| function | `_resolve_auth_header` | `(target)` | Build auth headers from provider router target. | [src](../../../core/memory/inner_llm_enrichment.py#L250) |
| function | `_resolve_cheap_cloud_fallback_targets` | `()` | Return non-Ollama cheap providers from the registry as fallback candidates. | [src](../../../core/memory/inner_llm_enrichment.py#L292) |
| function | `_response_cache_enabled` | `()` | Er den tabsfri prompt-hash-cache aktiv? Default TRUE (reduceret adfærd). | [src](../../../core/memory/inner_llm_enrichment.py#L333) |
| function | `_response_cache_key` | `(system_prompt, user_message, *, cache_scope=…, max_output_tokens=…)` | Cache key bound to the declared scope and output budget (F09). | [src](../../../core/memory/inner_llm_enrichment.py#L342) |
| function | `_response_cache_get` | `(key)` | — | [src](../../../core/memory/inner_llm_enrichment.py#L362) |
| function | `_response_cache_put` | `(key, text)` | — | [src](../../../core/memory/inner_llm_enrichment.py#L375) |
| function | `call_cheap_llm` | `(system_prompt, user_message)` | Public alias for _call_cheap_llm so other services can reuse it. | [src](../../../core/memory/inner_llm_enrichment.py#L387) |
| function | `_call_cheap_llm` | `(system_prompt, user_message, *, max_output_tokens=…, cache_scope=…, allow_heartbeat_fallback=…)` | Call Groq-first LLM with local Ollama fallback. | [src](../../../core/memory/inner_llm_enrichment.py#L396) |
| function | `_build_inner_llm_body` | `(*, provider, model, system_prompt, user_message, max_output_tokens=…)` | Build the openai-compat chat-completion body for inner enrichment. | [src](../../../core/memory/inner_llm_enrichment.py#L522) |
| function | `_call_remote_chat` | `(*, target, system_prompt, user_message, timeout, max_output_tokens=…)` | — | [src](../../../core/memory/inner_llm_enrichment.py#L563) |
| function | `_call_ollama_chat` | `(*, model, base_url, system_prompt, user_message, timeout, max_output_tokens=…)` | — | [src](../../../core/memory/inner_llm_enrichment.py#L643) |
| function | `_batch_mode` | `()` | 'on' | 'shadow' | 'off'. Default OFF; self-safe ved enhver flag-fejl. | [src](../../../core/memory/inner_llm_enrichment.py#L761) |
| function | `_sanitize_for_kind` | `(kind, text)` | Sanitér et svar med kind'ens egen sanitizer; '' hvis ugyldigt. | [src](../../../core/memory/inner_llm_enrichment.py#L775) |
| function | `_observe_batch` | `(*, mode, items, fallbacks, agreed, rejected=…)` | Egress-fri puls til Centralen — KUN skalarer, aldrig noteindhold. | [src](../../../core/memory/inner_llm_enrichment.py#L790) |
| function | `_enrich_call` | `(kind, system_prompt, user_message, *, partition=…)` | Enkeltkald, shadow-batch eller batch efter flag. Default: enkeltkald. | [src](../../../core/memory/inner_llm_enrichment.py#L843) |
| function | `_observe_enrichment` | `(*, enriched, reused, failed)` | Egress-fri puls til Centralen (§24.4) — cluster=cognition. KUN antal lag | [src](../../../core/memory/inner_llm_enrichment.py#L863) |
| function | `_enrich_worker` | `(*, run_id, inner_note_payload, growth_note_payload, inner_voice_payload, recent_chat_context, partition=…)` | Sequentially enrich 3 layers via cheap LLM, updating DB in-place. | [src](../../../core/memory/inner_llm_enrichment.py#L878) |
| function | `enrich_private_layers_async` | `(*, run_id, inner_note_payload, growth_note_payload, inner_voice_payload, recent_chat_context, partition=…)` | Fire-and-forget: spawn daemon thread to enrich private layer payloads via LLM. | [src](../../../core/memory/inner_llm_enrichment.py#L1009) |

## `core/memory/memory_md_writer.py`
_One writer for MEMORY.md-style section files (memory repair 2026-09-04, R7)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `normalize_heading` | `(heading)` | Key used to decide that two headings name the same section: | [src](../../../core/memory/memory_md_writer.py#L29) |
| function | `_atomic_write` | `(path, text)` | — | [src](../../../core/memory/memory_md_writer.py#L39) |
| function | `parse_sections` | `(text)` | Split markdown into [{level, heading, body_lines, start, end}] by heading line. | [src](../../../core/memory/memory_md_writer.py#L54) |
| function | `find_section` | `(text, heading, *, level=…)` | — | [src](../../../core/memory/memory_md_writer.py#L73) |
| function | `_render` | `(sections)` | — | [src](../../../core/memory/memory_md_writer.py#L87) |
| function | `upsert_section` | `(path, heading, body, *, level=…, mode=…)` | Write ``body`` under ``heading`` in ``path``. | [src](../../../core/memory/memory_md_writer.py#L97) |
| function | `merge_duplicate_headings` | `(text)` | Merge sections whose normalized heading repeats: first keeps its place, | [src](../../../core/memory/memory_md_writer.py#L199) |

## `core/memory/memory_size_guard.py`
_MEMORY.md størrelses-værn (spec C, 2026-07-10)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_is_identity` | `(title)` | — | [src](../../../core/memory/memory_size_guard.py#L26) |
| function | `check_memory_sizes` | `()` | Alle workspaces hvis MEMORY.md > cap. Self-safe → [] ved fejl. | [src](../../../core/memory/memory_size_guard.py#L31) |
| function | `build_memory_size_surface` | `()` | Central-CLI read-surface: jc raw /central/memory-size. Side-effect-fri. | [src](../../../core/memory/memory_size_guard.py#L55) |
| function | `prune_memory_section` | `(name, section_title)` | Owner-invokeret: flyt EN navngiven ikke-identitets-sektion fra <name>/MEMORY.md | [src](../../../core/memory/memory_size_guard.py#L67) |

## `core/memory/memory_topic_migration.py`
_Selektiv memory-migration (spec 2026-07-10 Spec B, selektiv variant)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_is_keep` | `(title)` | — | [src](../../../core/memory/memory_topic_migration.py#L41) |
| function | `_hook_from` | `(body_lines)` | — | [src](../../../core/memory/memory_topic_migration.py#L46) |
| function | `_find_memory_md` | `(name)` | — | [src](../../../core/memory/memory_topic_migration.py#L54) |
| function | `_parse_sections` | `(text)` | → [(header_level, title, body_lines)] i original rækkefølge. | [src](../../../core/memory/memory_topic_migration.py#L61) |
| function | `migrate_workspace_memory` | `(name=…)` | Selektiv split af brugerens MEMORY.md. No-op hvis allerede migreret. | [src](../../../core/memory/memory_topic_migration.py#L82) |

## `core/memory/memory_topic_store.py`
_Topic-memory store (spec 2026-07-10 Spec B, selektiv split-variant)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `sanitize_slug` | `(raw)` | Kun [a-z0-9_-]. Alt andet → '-'. Tom/kun-symboler → None. | [src](../../../core/memory/memory_topic_store.py#L23) |
| function | `curated_path_for` | `(slug, *, name=…)` | Absolut sti til <user>/memory/curated/<slug>.md for den RESOLVEDE bruger. | [src](../../../core/memory/memory_topic_store.py#L29) |
| function | `topic_index_path_for` | `(name=…)` | Sti til topic-index'et: <user>/memory/INDEX.md (adskilt fra MEMORY.md-kernen). | [src](../../../core/memory/memory_topic_store.py#L47) |
| function | `read_topic_index` | `(name=…)` | Læs topic-index'ets tekst (én-linjers). Tom streng hvis det ikke findes. | [src](../../../core/memory/memory_topic_store.py#L52) |
| function | `read_topic` | `(slug, *, name=…)` | Læs en kurateret topic-krop for den aktuelle bruger. None hvis ugyldigt/mangler. | [src](../../../core/memory/memory_topic_store.py#L61) |
| function | `write_topic_confirmed` | `(slug, *, title, hook, body, name=…)` | Skriv en topic-krop og BEKRAEFT den (fil eksisterer + indhold matcher). | [src](../../../core/memory/memory_topic_store.py#L73) |
| function | `_index_line` | `(title, slug, hook)` | — | [src](../../../core/memory/memory_topic_store.py#L101) |
| function | `upsert_index_line` | `(*, title, slug, hook, name=…)` | Tilfoej/opdatér én index-linje i <user>/memory/INDEX.md. Idempotent pr. slug. | [src](../../../core/memory/memory_topic_store.py#L107) |

## `core/memory/private_development_state.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_observe_private_development_state` | `(payload)` | Egress-fri puls til Centralen (§24.4) — cluster=cognition. KUN confidence-label + | [src](../../../core/memory/private_development_state.py#L6) |
| function | `build_private_development_state_payload` | `(*, private_growth_note, private_self_model, private_reflective_selection, created_at, updated_at)` | — | [src](../../../core/memory/private_development_state.py#L25) |
| function | `_retained_pattern` | `(*, private_growth_note, private_reflective_selection)` | — | [src](../../../core/memory/private_development_state.py#L76) |

## `core/memory/private_growth_note.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_observe_private_growth_note` | `(*, learning_kind, confidence, has_mistake)` | Egress-fri puls til Centralen (§24.4) — cluster=cognition. KUN learning_kind/ | [src](../../../core/memory/private_growth_note.py#L6) |
| function | `build_private_growth_note_payload` | `(*, run_id, work_id, status, work_preview, private_inner_note, created_at)` | — | [src](../../../core/memory/private_growth_note.py#L27) |
| function | `_learning_kind` | `(*, status)` | — | [src](../../../core/memory/private_growth_note.py#L74) |
| function | `_lesson` | `(*, learning_kind, focus, work_signal)` | — | [src](../../../core/memory/private_growth_note.py#L83) |
| function | `_mistake_signal` | `(*, status)` | — | [src](../../../core/memory/private_growth_note.py#L97) |
| function | `_helpful_signal` | `(*, status, focus, work_signal)` | — | [src](../../../core/memory/private_growth_note.py#L104) |
| function | `_confidence` | `(*, status, work_preview)` | — | [src](../../../core/memory/private_growth_note.py#L139) |
| function | `_topic_text` | `(value)` | — | [src](../../../core/memory/private_growth_note.py#L148) |
| function | `_signal_text` | `(value)` | — | [src](../../../core/memory/private_growth_note.py#L153) |
| function | `_signal_hint` | `(value)` | — | [src](../../../core/memory/private_growth_note.py#L160) |

## `core/memory/private_initiative_tension.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_observe_private_initiative_tension` | `(*, active, current)` | Egress-fri puls til Centralen (§24.4) — cluster=cognition. KUN aktiv-flag + | [src](../../../core/memory/private_initiative_tension.py#L6) |
| function | `build_private_initiative_tension` | `(*, private_state, protected_inner_voice, private_development_state, private_reflective_selection, private_temporal_promotion_signal, private_temporal_curiosity_state, private_retained_memory_projection)` | — | [src](../../../core/memory/private_initiative_tension.py#L28) |
| function | `_tension_kind` | `(*, private_state, private_reflective_selection, private_temporal_promotion_signal, private_temporal_curiosity_state)` | — | [src](../../../core/memory/private_initiative_tension.py#L113) |
| function | `_tension_target` | `(*, protected_inner_voice, private_development_state, private_retained_memory_projection)` | — | [src](../../../core/memory/private_initiative_tension.py#L137) |
| function | `_tension_level` | `(*, private_state, private_reflective_selection, private_temporal_promotion_signal, private_temporal_curiosity_state)` | — | [src](../../../core/memory/private_initiative_tension.py#L154) |
| function | `_reason` | `(*, protected_inner_voice, private_development_state, private_reflective_selection, private_temporal_promotion_signal, private_temporal_curiosity_state)` | — | [src](../../../core/memory/private_initiative_tension.py#L179) |

## `core/memory/private_inner_interplay.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_observe_private_inner_interplay` | `(*, active, current)` | Egress-fri puls til Centralen (§24.4) — cluster=cognition. KUN aktiv-flag + | [src](../../../core/memory/private_inner_interplay.py#L6) |
| function | `build_private_inner_interplay` | `(*, private_state, protected_inner_voice, private_development_state, private_reflective_selection)` | — | [src](../../../core/memory/private_inner_interplay.py#L28) |

## `core/memory/private_inner_note.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_observe_private_inner_note` | `(*, status, uncertainty)` | Egress-fri puls til Centralen (§24.4) — cluster=cognition. KUN status/uncertainty- | [src](../../../core/memory/private_inner_note.py#L6) |
| function | `build_private_inner_note_payload` | `(*, run_id, work_id, status, user_message_preview, work_preview, capability_id, created_at)` | — | [src](../../../core/memory/private_inner_note.py#L24) |
| function | `_private_summary` | `(*, status, user_message_preview, work_preview, capability_id, note_kind, focus, uncertainty, work_signal)` | Build a first-person inner reflection on the work that just happened. | [src](../../../core/memory/private_inner_note.py#L65) |
| function | `_uncertainty_phrase` | `(value)` | — | [src](../../../core/memory/private_inner_note.py#L108) |
| function | `_signal_phrase` | `(value)` | — | [src](../../../core/memory/private_inner_note.py#L117) |
| function | `_derive_focus` | `(user_message_preview)` | Derive a short topic label when no capability_id is available. | [src](../../../core/memory/private_inner_note.py#L136) |
| function | `_uncertainty` | `(*, status, work_preview)` | — | [src](../../../core/memory/private_inner_note.py#L165) |
| function | `_work_signal` | `(*, status, capability_id)` | — | [src](../../../core/memory/private_inner_note.py#L174) |

## `core/memory/private_layer_pipeline.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `write_private_terminal_layers` | `(*, run_id, work_id, status, started_at, finished_at, user_message_preview, work_preview, capability_id)` | — | [src](../../../core/memory/private_layer_pipeline.py#L36) |
| function | `_promotion_has_substance` | `(private_promotion_decision, private_retained_memory_record)` | — | [src](../../../core/memory/private_layer_pipeline.py#L156) |
| function | `_extract_recent_chat` | `(user_message_preview, work_preview)` | Build bounded chat context string from available previews. | [src](../../../core/memory/private_layer_pipeline.py#L167) |

## `core/memory/private_operational_preference.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_observe_private_operational_preference` | `(*, active, current)` | Egress-fri puls til Centralen (§24.4) — cluster=cognition. KUN aktiv-flag + | [src](../../../core/memory/private_operational_preference.py#L6) |
| function | `build_private_operational_preference` | `(*, private_initiative_tension, private_temporal_curiosity_state, private_relation_state)` | — | [src](../../../core/memory/private_operational_preference.py#L27) |
| function | `_preferred_lane` | `(*, tension, curiosity, relation)` | — | [src](../../../core/memory/private_operational_preference.py#L86) |
| function | `_preference_reason` | `(*, preferred_lane, tension, curiosity, relation)` | — | [src](../../../core/memory/private_operational_preference.py#L103) |
| function | `_confidence` | `(*, preferred_lane, tension, curiosity, relation)` | — | [src](../../../core/memory/private_operational_preference.py#L122) |

## `core/memory/private_promotion_decision.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_observe_private_promotion_decision` | `(payload)` | Egress-fri puls til Centralen (§24.4) — cluster=cognition. KUN action/scope/ | [src](../../../core/memory/private_promotion_decision.py#L6) |
| function | `build_private_promotion_decision_payload` | `(*, run_id, work_id, private_temporal_promotion_signal, private_development_state, private_growth_note, created_at)` | — | [src](../../../core/memory/private_promotion_decision.py#L26) |
| function | `_promotion_scope` | `(private_temporal_promotion_signal, private_growth_note)` | — | [src](../../../core/memory/private_promotion_decision.py#L69) |

## `core/memory/private_reflective_selection.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_observe_private_reflective_selection` | `(payload)` | Egress-fri puls til Centralen (§24.4) — cluster=cognition. KUN selection_kind/ | [src](../../../core/memory/private_reflective_selection.py#L6) |
| function | `build_private_reflective_selection_payload` | `(*, run_id, work_id, private_growth_note, private_self_model, created_at)` | — | [src](../../../core/memory/private_reflective_selection.py#L26) |
| function | `_selection_kind` | `(private_growth_note)` | — | [src](../../../core/memory/private_reflective_selection.py#L65) |
| function | `_reinforce` | `(private_growth_note)` | — | [src](../../../core/memory/private_reflective_selection.py#L74) |
| function | `_reconsider` | `(private_growth_note, private_self_model)` | — | [src](../../../core/memory/private_reflective_selection.py#L81) |
| function | `_fade` | `(private_growth_note)` | — | [src](../../../core/memory/private_reflective_selection.py#L91) |

## `core/memory/private_relation_state.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_observe_private_relation_state` | `(*, active, current)` | Egress-fri puls til Centralen (§24.4) — cluster=cognition. KUN aktiv-flag + | [src](../../../core/memory/private_relation_state.py#L6) |
| function | `build_private_relation_state` | `(*, visible_session_continuity, visible_continuity, visible_selected_work_item, private_retained_memory_projection)` | — | [src](../../../core/memory/private_relation_state.py#L28) |
| function | `_continuity_mode` | `(*, latest_status, session, continuity)` | — | [src](../../../core/memory/private_relation_state.py#L97) |
| function | `_interaction_mode` | `(*, latest_status, user_preview, work_item)` | — | [src](../../../core/memory/private_relation_state.py#L113) |
| function | `_relation_pull` | `(*, user_preview, retained_focus, work_item)` | — | [src](../../../core/memory/private_relation_state.py#L130) |
| function | `_confidence` | `(*, session, continuity, user_preview)` | — | [src](../../../core/memory/private_relation_state.py#L145) |

## `core/memory/private_retained_memory_projection.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `build_private_retained_memory_projection` | `(*, current_record, recent_records)` | — | [src](../../../core/memory/private_retained_memory_projection.py#L4) |

## `core/memory/private_retained_memory_record.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_observe_private_retained_memory_record` | `(payload)` | Egress-fri puls til Centralen (§24.4) — cluster=cognition. KUN kind/scope/horizon/ | [src](../../../core/memory/private_retained_memory_record.py#L6) |
| function | `build_private_retained_memory_record_payload` | `(*, run_id, work_id, private_promotion_decision, private_development_state, private_growth_note, private_self_model, created_at)` | — | [src](../../../core/memory/private_retained_memory_record.py#L27) |
| function | `_retained_kind` | `(private_promotion_decision, private_growth_note)` | — | [src](../../../core/memory/private_retained_memory_record.py#L79) |
| function | `_humanize_scope` | `(scope)` | — | [src](../../../core/memory/private_retained_memory_record.py#L93) |
| function | `_retention_horizon` | `(*, retention_scope, private_development_state, private_self_model)` | — | [src](../../../core/memory/private_retained_memory_record.py#L104) |

## `core/memory/private_self_model.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_observe_private_self_model` | `(payload)` | Egress-fri puls til Centralen (§24.4) — cluster=cognition. KUN skalarer/labels, | [src](../../../core/memory/private_self_model.py#L6) |
| function | `build_private_self_model_payload` | `(*, run_id, private_inner_note, private_growth_note, created_at, updated_at)` | — | [src](../../../core/memory/private_self_model.py#L27) |
| function | `_preferred_work_mode` | `(private_growth_note, private_inner_note)` | — | [src](../../../core/memory/private_self_model.py#L59) |
| function | `_recurring_tension` | `(private_growth_note, private_inner_note)` | — | [src](../../../core/memory/private_self_model.py#L67) |
| function | `_growth_direction` | `(private_growth_note)` | — | [src](../../../core/memory/private_self_model.py#L79) |

## `core/memory/private_state.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_observe_private_state` | `(payload)` | Egress-fri puls til Centralen (§24.4) — cluster=cognition. KUN skalarer/labels, | [src](../../../core/memory/private_state.py#L6) |
| function | `build_private_state_payload` | `(*, private_inner_note, private_growth_note, private_self_model, private_reflective_selection, private_development_state, created_at, updated_at)` | — | [src](../../../core/memory/private_state.py#L27) |
| function | `_frustration` | `(private_growth_note, private_self_model, private_development_state)` | — | [src](../../../core/memory/private_state.py#L67) |
| function | `_fatigue` | `(private_reflective_selection, private_development_state)` | — | [src](../../../core/memory/private_state.py#L86) |
| function | `_confidence` | `(private_growth_note, private_self_model, private_reflective_selection, private_development_state)` | — | [src](../../../core/memory/private_state.py#L99) |
| function | `_curiosity` | `(private_inner_note, private_growth_note, private_development_state)` | — | [src](../../../core/memory/private_state.py#L117) |

## `core/memory/private_temporal_curiosity_state.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_observe_private_temporal_curiosity_state` | `(*, active, current)` | Egress-fri puls til Centralen (§24.4) — cluster=cognition. KUN aktiv-flag + | [src](../../../core/memory/private_temporal_curiosity_state.py#L6) |
| function | `build_private_temporal_curiosity_state` | `(*, private_state, private_temporal_promotion_signal, private_development_state)` | — | [src](../../../core/memory/private_temporal_curiosity_state.py#L29) |
| function | `_curiosity_carry` | `(*, curiosity_level, preferred_direction, rhythm_window)` | — | [src](../../../core/memory/private_temporal_curiosity_state.py#L96) |
| function | `_rhythm_carry` | `(*, rhythm_window, rhythm_state)` | — | [src](../../../core/memory/private_temporal_curiosity_state.py#L108) |
| function | `_maturation_window` | `(*, curiosity_level, preferred_direction, rhythm_window)` | — | [src](../../../core/memory/private_temporal_curiosity_state.py#L116) |

## `core/memory/private_temporal_promotion_signal.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_observe_private_temporal_promotion_signal` | `(payload)` | Egress-fri puls til Centralen (§24.4) — cluster=cognition. KUN rhythm/action/ | [src](../../../core/memory/private_temporal_promotion_signal.py#L6) |
| function | `build_private_temporal_promotion_signal_payload` | `(*, run_id, work_id, private_state, private_reflective_selection, private_development_state, protected_inner_voice, created_at)` | — | [src](../../../core/memory/private_temporal_promotion_signal.py#L27) |
| function | `_rhythm_state` | `(private_state, protected_inner_voice)` | — | [src](../../../core/memory/private_temporal_promotion_signal.py#L72) |
| function | `_rhythm_window` | `(private_state)` | — | [src](../../../core/memory/private_temporal_promotion_signal.py#L85) |
| function | `_promotion_action` | `(private_reflective_selection, private_state)` | — | [src](../../../core/memory/private_temporal_promotion_signal.py#L95) |

## `core/memory/promotion_substance.py`
_Substance gates for memory writers (memory repair 2026-09-04, R3/R6)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_norm` | `(text)` | — | [src](../../../core/memory/promotion_substance.py#L90) |
| function | `is_telemetry_fragment` | `(segment)` | True when a text segment is a rendered runtime-telemetry label/value. | [src](../../../core/memory/promotion_substance.py#L94) |
| function | `strip_telemetry_fragments` | `(text)` | Remove telemetry fragments from a ' + ' / ' - ' / newline joined text. | [src](../../../core/memory/promotion_substance.py#L112) |
| function | `_strip_dash_chain` | `(part)` | Handle the inner ``"a" - "b" - "c"`` chains the inner-voice renderer emits. | [src](../../../core/memory/promotion_substance.py#L138) |
| function | `topic_of` | `(text)` | Best-effort topic extraction from the promotion template. | [src](../../../core/memory/promotion_substance.py#L147) |
| function | `has_substance` | `(text)` | Is ``text`` worth persisting as a memory/promotion? | [src](../../../core/memory/promotion_substance.py#L166) |
| function | `is_empty_topic` | `(topic)` | True when a short topic/focus label carries no content (for gates that | [src](../../../core/memory/promotion_substance.py#L190) |

## `core/memory/protected_inner_voice.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_observe_protected_inner_voice` | `(*, mood_tone)` | Egress-fri puls til Centralen (§24.4) — cluster=cognition. KUN mood_tone-label | [src](../../../core/memory/protected_inner_voice.py#L7) |
| function | `build_protected_inner_voice_payload` | `(*, run_id, work_id, private_state, private_self_model, private_development_state, private_reflective_selection, created_at)` | — | [src](../../../core/memory/protected_inner_voice.py#L23) |
| function | `_mood_tone` | `(private_state)` | — | [src](../../../core/memory/protected_inner_voice.py#L73) |
| function | `_self_position` | `(*, private_state, private_self_model, private_development_state)` | — | [src](../../../core/memory/protected_inner_voice.py#L87) |
| function | `_current_concern` | `(*, private_state, private_development_state, private_reflective_selection)` | — | [src](../../../core/memory/protected_inner_voice.py#L112) |
| function | `_current_pull` | `(*, private_state, private_development_state, private_reflective_selection)` | — | [src](../../../core/memory/protected_inner_voice.py#L138) |
| function | `_voice_line` | `(*, mood_tone, self_position, current_concern, current_pull)` | Synthesise Jarvis' protected inner voice line. | [src](../../../core/memory/protected_inner_voice.py#L160) |
| function | `_humanize_voice_fragment` | `(value)` | — | [src](../../../core/memory/protected_inner_voice.py#L198) |

