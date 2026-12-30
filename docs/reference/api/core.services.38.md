# `core.services.38` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `core/services/tool_embeddings.py`
_Tool description embedding cache._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_tool_embed_provider` | `()` | Hvilken embedder værktøjs-routeren bruger. Tom → nomic via Ollama. | [src](../../../core/services/tool_embeddings.py#L28) |
| function | `_embed_model_id` | `()` | Model-id i cache-nøglen — et modelskift skal invaliderer gamle vektorer. | [src](../../../core/services/tool_embeddings.py#L44) |
| function | `_embed_base` | `()` | — | [src](../../../core/services/tool_embeddings.py#L52) |
| function | `_connect` | `()` | Egen database (tool_embeddings.sqlite) — IKKE poolen, som peger på jarvis.db. | [src](../../../core/services/tool_embeddings.py#L60) |
| function | `_pack` | `(vec)` | — | [src](../../../core/services/tool_embeddings.py#L84) |
| function | `_unpack` | `(blob)` | — | [src](../../../core/services/tool_embeddings.py#L88) |
| function | `_hash_desc` | `(desc)` | — | [src](../../../core/services/tool_embeddings.py#L93) |
| function | `_openai_embedding` | `(text, *, timeout_s=…)` | Ét OpenAI-embed-kald (text-embedding-3-large). Kaster ved fejl. | [src](../../../core/services/tool_embeddings.py#L104) |
| function | `_compute_embedding` | `(text, *, timeout_s=…)` | Call the configured embedding endpoint. Override in tests. | [src](../../../core/services/tool_embeddings.py#L124) |
| function | `get_embedding` | `(name, description)` | — | [src](../../../core/services/tool_embeddings.py#L145) |
| function | `invalidate` | `(name)` | — | [src](../../../core/services/tool_embeddings.py#L165) |
| function | `_cosine` | `(a, b)` | — | [src](../../../core/services/tool_embeddings.py#L171) |
| function | `top_k_similar` | `(query, k=…, *, timeout_s=…)` | Return (tool_name, similarity) sorted desc by cosine similarity. | [src](../../../core/services/tool_embeddings.py#L182) |
| function | `_openai_embed_batch` | `(texts, *, timeout_s=…)` | Batch-embed til warmup: ét HTTP-kald pr. 256 beskrivelser. | [src](../../../core/services/tool_embeddings.py#L206) |
| function | `warmup_all` | `()` | Compute embeddings for every registered tool. Returns count computed. | [src](../../../core/services/tool_embeddings.py#L225) |
| function | `_warmup_all_openai` | `(items)` | Batch-warmup når provider=openai — 485 serielle kald ville tage minutter. | [src](../../../core/services/tool_embeddings.py#L250) |
| function | `build_tool_embeddings_surface` | `()` | Mission Control-surface: hvor mange vaerktoejer har en embedding, og hvor frisk er den? | [src](../../../core/services/tool_embeddings.py#L283) |

## `core/services/tool_execution_trace.py`
_Process-local timing and bounded live-output state for visible tool calls._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `OutputDelta` | `` | — | [src](../../../core/services/tool_execution_trace.py#L21) |
| class | `BoundedOutputBuffer` | `` | Thread-safe non-blocking queue that drops oldest output under pressure. | [src](../../../core/services/tool_execution_trace.py#L29) |
| method | `BoundedOutputBuffer.__init__` | `(self, max_frames=…, max_pending_chars=…)` | — | [src](../../../core/services/tool_execution_trace.py#L32) |
| method | `BoundedOutputBuffer.put` | `(self, delta)` | — | [src](../../../core/services/tool_execution_trace.py#L41) |
| method | `BoundedOutputBuffer.drain` | `(self)` | — | [src](../../../core/services/tool_execution_trace.py#L62) |
| class | `_ExecutionBinding` | `` | — | [src](../../../core/services/tool_execution_trace.py#L71) |
| class | `_CallTrace` | `` | — | [src](../../../core/services/tool_execution_trace.py#L83) |
| function | `current_execution_scope` | `()` | Return the server-bound call identity, never requester-supplied arguments. | [src](../../../core/services/tool_execution_trace.py#L108) |
| function | `_timing_enabled` | `()` | — | [src](../../../core/services/tool_execution_trace.py#L116) |
| function | `_milliseconds` | `(start, end)` | — | [src](../../../core/services/tool_execution_trace.py#L127) |
| function | `start_call` | `(tool_use_id, *, tool, run_id, session_id=…, title=…, command=…, announced_at=…)` | — | [src](../../../core/services/tool_execution_trace.py#L133) |
| function | `_tool_source` | `(tool_name)` | — | [src](../../../core/services/tool_execution_trace.py#L171) |
| function | `_publish_job_event` | `(event_type, item, payload)` | — | [src](../../../core/services/tool_execution_trace.py#L175) |
| function | `mark_dispatch` | `(tool_use_id, *, now=…)` | — | [src](../../../core/services/tool_execution_trace.py#L190) |
| function | `mark_execution_complete` | `(tool_use_id, *, now=…)` | — | [src](../../../core/services/tool_execution_trace.py#L197) |
| function | `mark_approval_wait` | `(tool_use_id, *, now=…)` | — | [src](../../../core/services/tool_execution_trace.py#L204) |
| function | `mark_approved_dispatch` | `(tool_use_id, *, now=…)` | — | [src](../../../core/services/tool_execution_trace.py#L211) |
| function | `note_executor_timing` | `(tool_use_id, timing)` | — | [src](../../../core/services/tool_execution_trace.py#L218) |
| function | `_live_child` | `(process)` | — | [src](../../../core/services/tool_execution_trace.py#L240) |
| function | `observe_bash_execution` | `(process=…)` | Record concurrent server requests separately from proven live children. | [src](../../../core/services/tool_execution_trace.py#L251) |
| function | `_finish` | `(tool_use_id, *, status, exit_code, now, result_text=…, raw_result=…, timeout_s=…)` | — | [src](../../../core/services/tool_execution_trace.py#L303) |
| function | `surface_result` | `(tool_use_id, *, status, exit_code=…, now=…, result_text=…, raw_result=…, timeout_s=…)` | — | [src](../../../core/services/tool_execution_trace.py#L375) |
| function | `cancel_call` | `(tool_use_id, *, now=…)` | — | [src](../../../core/services/tool_execution_trace.py#L396) |
| function | `bind_execution` | `(tool_use_id, output_buffer, *, run_id=…, session_id=…, tool_name=…)` | — | [src](../../../core/services/tool_execution_trace.py#L401) |
| function | `emit_current_output` | `(stream, chunk, seq=…, truncated=…)` | — | [src](../../../core/services/tool_execution_trace.py#L425) |

## `core/services/tool_failure_surface.py`
_Turn raw tool failures into short, actionable text for visible surfaces._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_field` | `(raw_result, name)` | — | [src](../../../core/services/tool_failure_surface.py#L7) |
| function | `normalise_tool_failure` | `(status, result_text, raw_result, *, timeout_s=…)` | Keep existing detail, otherwise derive a concrete cause from raw output. | [src](../../../core/services/tool_failure_surface.py#L11) |

## `core/services/tool_hunt_nudge.py`
_Han leder efter et værktøj med bash — og værktøjet findes allerede._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_i_kodetraeet` | `(sti)` | Ligger stien i kodetræet? Både «docs/x.md» og «/media/.../docs/x.md». | [src](../../../core/services/tool_hunt_nudge.py#L267) |
| function | `_leverbar_fil` | `(navn, argumenter)` | Filen han lige skrev, hvis den ligner noget Bjørn skal kunne åbne. | [src](../../../core/services/tool_hunt_nudge.py#L283) |
| function | `_aftryk` | `(navn, argumenter)` | Identiteten af ét kald: værktøj + argumenter, uanset nøglerækkefølge. | [src](../../../core/services/tool_hunt_nudge.py#L310) |
| function | `_noter_gentagelse` | `(noegle, navn, argumenter)` | Hvor mange gange i træk er PRÆCIS dette kald nu set? 1 = nyt. | [src](../../../core/services/tool_hunt_nudge.py#L324) |
| function | `_gentagelses_note` | `(noegle, navn, argumenter, antal)` | Påmindelsen for denne stime, eller "". Hver tærskel fyrer én gang. | [src](../../../core/services/tool_hunt_nudge.py#L339) |
| function | `_taeller` | `(noegle, hvad)` | Tæl én forekomst af `hvad` i turen og giv det nye tal. | [src](../../../core/services/tool_hunt_nudge.py#L361) |
| function | `_taendt` | `()` | — | [src](../../../core/services/tool_hunt_nudge.py#L387) |
| function | `_afgoer_udestaaende` | `(noegle, navn)` | Kaldte han det værktøj noten pegede på? Eller gav han op på at svare? | [src](../../../core/services/tool_hunt_nudge.py#L395) |
| function | `_husk_udestaaende` | `(noegle, vaerktoej, slags)` | — | [src](../../../core/services/tool_hunt_nudge.py#L409) |
| function | `_log_svar` | `(udfald, noegle, sag)` | — | [src](../../../core/services/tool_hunt_nudge.py#L415) |
| function | `rapport` | `(*, limit=…)` | Blev noterne fulgt? Tallet bag «fortjener den her at eskalere». | [src](../../../core/services/tool_hunt_nudge.py#L428) |
| function | `_maa_sige` | `(noegle, slags)` | — | [src](../../../core/services/tool_hunt_nudge.py#L459) |
| function | `ryd_tur` | `(run_id)` | Turen er slut. Self-safe. Et ubesvaret nudge tælles som et nej. | [src](../../../core/services/tool_hunt_nudge.py#L467) |
| function | `note` | `(*, navn, argumenter, run_id=…, resultat_tekst=…)` | Noten der skal hæftes på resultatet, eller `""`. | [src](../../../core/services/tool_hunt_nudge.py#L478) |
| function | `_foerste_ukendte` | `(argumenter, svar)` | Det navn han bad om, som ikke findes. Fra argumenterne, ikke fra svaret. | [src](../../../core/services/tool_hunt_nudge.py#L590) |
| function | `_naermeste_navne` | `(gaettet, antal=…)` | De nærmeste rigtige navne — leksikalsk, ingen model. | [src](../../../core/services/tool_hunt_nudge.py#L609) |
| function | `_log` | `(vaerktoej, run_id, score, tekst)` | — | [src](../../../core/services/tool_hunt_nudge.py#L621) |
| function | `build_tool_hunt_nudge_surface` | `(*, limit=…)` | Mission Control-surface: sagde noterne noget, og tog han imod? | [src](../../../core/services/tool_hunt_nudge.py#L634) |

## `core/services/tool_intent_approval_runtime.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `build_tool_intent_approval_surface` | `(intent_surface, *, requested_at)` | — | [src](../../../core/services/tool_intent_approval_runtime.py#L50) |
| function | `build_sudo_approval_window_surface` | `(intent_surface, *, now=…)` | — | [src](../../../core/services/tool_intent_approval_runtime.py#L177) |
| function | `sudo_approval_window_scope_from_request` | `(request)` | — | [src](../../../core/services/tool_intent_approval_runtime.py#L224) |
| function | `sudo_approval_window_scope_from_intent` | `(intent_surface)` | — | [src](../../../core/services/tool_intent_approval_runtime.py#L232) |
| function | `sudo_approval_window_allows_request` | `(request, *, now=…)` | — | [src](../../../core/services/tool_intent_approval_runtime.py#L240) |
| function | `resolve_tool_intent_approval` | `(intent_surface, *, approval_state, approval_source, resolution_reason, resolution_message=…, session_id=…, resolved_at=…)` | — | [src](../../../core/services/tool_intent_approval_runtime.py#L300) |
| function | `build_approval_feedback_surface` | `()` | — | [src](../../../core/services/tool_intent_approval_runtime.py#L364) |
| function | `tool_intent_approval_key` | `(intent_surface)` | — | [src](../../../core/services/tool_intent_approval_runtime.py#L373) |
| function | `_approval_reason` | `(intent_surface)` | — | [src](../../../core/services/tool_intent_approval_runtime.py#L385) |
| function | `_intent_tool_name` | `(intent_surface)` | — | [src](../../../core/services/tool_intent_approval_runtime.py#L479) |
| function | `_emit_approval_resolved_event` | `(*, intent_key, approval_state, approval_source, resolved_at, resolution_reason, resolution_message, session_id, tool_name)` | — | [src](../../../core/services/tool_intent_approval_runtime.py#L489) |
| function | `_find_verbal_resolution` | `(intent_surface, request)` | — | [src](../../../core/services/tool_intent_approval_runtime.py#L518) |
| function | `_decision_from_text` | `(content)` | — | [src](../../../core/services/tool_intent_approval_runtime.py#L555) |
| function | `_matches_intent_context` | `(content, intent_surface)` | — | [src](../../../core/services/tool_intent_approval_runtime.py#L566) |
| function | `_sudo_approval_window_scope` | `(*, capability_id, command_text, proposal_scope)` | — | [src](../../../core/services/tool_intent_approval_runtime.py#L579) |
| function | `_now` | `()` | — | [src](../../../core/services/tool_intent_approval_runtime.py#L607) |
| function | `_normalize` | `(value)` | — | [src](../../../core/services/tool_intent_approval_runtime.py#L611) |
| function | `_parse_iso` | `(value)` | — | [src](../../../core/services/tool_intent_approval_runtime.py#L623) |
| function | `sweep_expired_intents` | `()` | Luk udloebne intentioner der ALDRIG blev spurgt til igen — fase 11. | [src](../../../core/services/tool_intent_approval_runtime.py#L636) |

## `core/services/tool_intent_runtime.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `build_tool_intent_runtime_surface` | `()` | — | [src](../../../core/services/tool_intent_runtime.py#L27) |
| function | `_build_tool_intent_runtime_surface` | `()` | — | [src](../../../core/services/tool_intent_runtime.py#L43) |
| function | `_build_mutating_exec_proposal_surface` | `()` | — | [src](../../../core/services/tool_intent_runtime.py#L486) |
| function | `_build_sudo_exec_proposal_surface` | `(mutating_exec_surface)` | — | [src](../../../core/services/tool_intent_runtime.py#L669) |
| function | `_derive_intent_from_awareness` | `(*, awareness, repo_observation)` | — | [src](../../../core/services/tool_intent_runtime.py#L725) |
| function | `_emit_tool_intent_runtime_event` | `(kind, payload=…)` | Emit a scoped event for cartographer observability. | [src](../../../core/services/tool_intent_runtime.py#L836) |

## `core/services/tool_lexical_match.py`
_Leksikalsk vaerktoejs-opslag: saerkende ord slaar semantisk lighed._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `Traef` | `` | Et bud. ``ord`` er de saerkende ord det byggede paa, mest saerkende foerst. | [src](../../../core/services/tool_lexical_match.py#L78) |
| function | `ord_i` | `(tekst)` | Saerkende ord i en tekst — smaa bogstaver, stopord ude. | [src](../../../core/services/tool_lexical_match.py#L87) |
| class | `Korpus` | `` | IDF over vaerktoejskorpuset. Bygges én gang pr. vaerktoejssaet. | [src](../../../core/services/tool_lexical_match.py#L92) |
| method | `Korpus.__init__` | `(self, tekster, *, tunge=…)` | — | [src](../../../core/services/tool_lexical_match.py#L99) |
| method | `Korpus.idf` | `(self, ord_)` | Sjaeldne ord vejer tungt, paa en skala der ikke afhaenger af korpus-stoerrelsen. | [src](../../../core/services/tool_lexical_match.py#L121) |
| method | `Korpus.slaa_op` | `(self, besked, kandidater=…, ekstra_stopord=…)` | Bedste bud, eller ``None`` naar intet staar klart nok over feltet. | [src](../../../core/services/tool_lexical_match.py#L133) |
| function | `byg_korpus_fra_definitioner` | `(definitioner, *, dansk=…)` | Korpus ud fra ``get_tool_definitions()``-formen (baade rå og indpakket). | [src](../../../core/services/tool_lexical_match.py#L179) |
| function | `hyppige_ord_hos_brugeren` | `(beskeder, *, graense=…)` | Ord brugeren siger HELE TIDEN — spaerret uanset hvor saerkende de er | [src](../../../core/services/tool_lexical_match.py#L206) |

## `core/services/tool_lifecycle_hooks.py`
_Opt-in interception around model-initiated tool execution._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `HookDecision` | `` | — | [src](../../../core/services/tool_lifecycle_hooks.py#L18) |
| method | `HookDecision.block` | `(cls, reason)` | — | [src](../../../core/services/tool_lifecycle_hooks.py#L23) |
| class | `ToolLifecycleHook` | `` | — | [src](../../../core/services/tool_lifecycle_hooks.py#L27) |
| method | `ToolLifecycleHook.before_tool` | `(self, tool_name, arguments)` | — | [src](../../../core/services/tool_lifecycle_hooks.py#L28) |
| method | `ToolLifecycleHook.after_tool` | `(self, tool_name, arguments, result)` | — | [src](../../../core/services/tool_lifecycle_hooks.py#L32) |
| function | `register_hook` | `(hook)` | — | [src](../../../core/services/tool_lifecycle_hooks.py#L42) |
| function | `unregister_hook` | `(hook)` | — | [src](../../../core/services/tool_lifecycle_hooks.py#L48) |
| function | `clear_hooks` | `()` | — | [src](../../../core/services/tool_lifecycle_hooks.py#L54) |
| function | `set_enabled` | `(enabled)` | — | [src](../../../core/services/tool_lifecycle_hooks.py#L59) |
| function | `is_enabled` | `()` | — | [src](../../../core/services/tool_lifecycle_hooks.py#L65) |
| function | `_snapshot` | `()` | — | [src](../../../core/services/tool_lifecycle_hooks.py#L70) |
| function | `execute_with_hooks` | `(tool_name, arguments, execute)` | Run ``execute`` between registered before/after callbacks. | [src](../../../core/services/tool_lifecycle_hooks.py#L75) |

## `core/services/tool_observer.py`
_Tools-cluster query-helpers (Phase 1) oven på tool_call-observe i execute_tool._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `recent_tool_calls` | `(*, session_id=…, kind=…, status=…, limit=…)` | Læs tool_call-observe-records fra central_trace, filtreret. Nyeste først. | [src](../../../core/services/tool_observer.py#L14) |
| function | `recent_tool_failures` | `(*, session_id=…, kind=…, limit=…)` | Kun FEJLEDE tool-kald — debugging-indgang når en bruger melder en fejl ude af huset. | [src](../../../core/services/tool_observer.py#L44) |
| function | `tool_call_summary` | `()` | Aggregeret overblik (MC/debug): antal kald pr. kind + fejlrate. Self-safe. | [src](../../../core/services/tool_observer.py#L57) |

## `core/services/tool_outcome_memory.py`
_Bridge tool execution outcomes into durable runtime action evidence._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `record_tool_outcome_memory` | `(*, tool_name, arguments, result, mode=…)` | Persist a tool outcome as runtime action evidence. | [src](../../../core/services/tool_outcome_memory.py#L12) |
| function | `_udfald` | `(tool_name, status, *, arguments=…, result=…)` | De fem tilstande — med eksekveringsvejens EGEN disposition først. | [src](../../../core/services/tool_outcome_memory.py#L77) |
| function | `_run_anchor` | `(arguments)` | Hvilken kørsel handlingen skete i — og hvilken session. | [src](../../../core/services/tool_outcome_memory.py#L121) |
| function | `_summary_for_result` | `(tool_name, result)` | — | [src](../../../core/services/tool_outcome_memory.py#L148) |
| function | `classify_tool_family` | `(tool_name)` | — | [src](../../../core/services/tool_outcome_memory.py#L156) |
| function | `_score_for_outcome` | `(*, status, family, result, state=…)` | — | [src](../../../core/services/tool_outcome_memory.py#L171) |
| function | `_preview_arguments` | `(arguments)` | — | [src](../../../core/services/tool_outcome_memory.py#L220) |

## `core/services/tool_pattern_miner.py`
_Tool pattern miner — discover repeating tool sequences as composite candidates._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_recent_tool_invocations` | `(*, hours=…, limit=…)` | — | [src](../../../core/services/tool_pattern_miner.py#L30) |
| function | `_extract_sequences` | `(invocations, *, min_len, max_len)` | Slide window over tool calls, count N-gram occurrences. | [src](../../../core/services/tool_pattern_miner.py#L57) |
| function | `find_candidate_composites` | `(*, hours=…, min_repeat=…, max_results=…)` | Mine tool history for repeating sequences worth composing. | [src](../../../core/services/tool_pattern_miner.py#L82) |
| function | `composite_candidates_section` | `()` | Awareness section listing top 3 candidate composites. | [src](../../../core/services/tool_pattern_miner.py#L124) |
| function | `_exec_mine_tool_patterns` | `(args)` | — | [src](../../../core/services/tool_pattern_miner.py#L137) |

## `core/services/tool_presentation_registry.py`
_Server-owned, narrow descriptors for registered read-only tool presentations._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `Descriptor` | `` | — | [src](../../../core/services/tool_presentation_registry.py#L34) |
| function | `schema_hash` | `(found)` | Stabil hash af den kontrakt et kort er signeret mod (række 07). | [src](../../../core/services/tool_presentation_registry.py#L52) |
| function | `_envelope` | `(raw, list_key)` | Konvolut-tjekket alle deskriptorer deler: status ok og en liste under egen nøgle. | [src](../../../core/services/tool_presentation_registry.py#L66) |
| function | `project_side_tasks` | `(raw, *, principal)` | Semantic fallback for exact-owner side tasks; never expose raw fields. | [src](../../../core/services/tool_presentation_registry.py#L74) |
| function | `project_routines` | `(raw, *, principal=…)` | Rutinelisten er ikke ejerfiltreret: kilden er allerede brugerens egne rutiner. | [src](../../../core/services/tool_presentation_registry.py#L98) |
| function | `project_routine_change` | `(raw, *, principal=…)` | Create/edit-succes som enum-styret statuslinje (række 01/03/04); aldrig rå felter. | [src](../../../core/services/tool_presentation_registry.py#L118) |
| function | `descriptor` | `(tool)` | Den registrerede kontrakt for et værktøj — None når værktøjet ikke har nogen. | [src](../../../core/services/tool_presentation_registry.py#L162) |
| function | `label_for` | `(tool)` | Den server-ejede korttitel. None når værktøjet er uregistreret eller uden titel. | [src](../../../core/services/tool_presentation_registry.py#L167) |
| function | `project` | `(tool, raw, *, principal)` | Én indgang: tjek konvolutten deskriptoren erklærer, og lad dens projektor formatere. | [src](../../../core/services/tool_presentation_registry.py#L173) |
| function | `is_trivial` | `(tool, raw)` | Række 06: et ok-resultat uden noget at vise (tom liste) fortjener intet kort. | [src](../../../core/services/tool_presentation_registry.py#L200) |
| function | `classify_outcome` | `(raw)` | (outcome, verification) ud fra en lukket enum — fail-closed. | [src](../../../core/services/tool_presentation_registry.py#L209) |
| function | `project_outcome` | `(raw, *, subject=…)` | Sandfærdig, enum-styret statuslinje. Viser aldrig rå felter; subject renses og kappes. | [src](../../../core/services/tool_presentation_registry.py#L225) |
| function | `unclassified_fields` | `(found, item)` | Felter i `item` som deskriptoren ikke har klassificeret (række 12) — deny by default. | [src](../../../core/services/tool_presentation_registry.py#L235) |

## `core/services/tool_result_aging.py`
_Provider-agnostic tool-result aging for the visible agentic loop._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_tool_results_dir` | `()` | Runtime-store for originals, matching the existing TOOL_RESULTS_DIR. | [src](../../../core/services/tool_result_aging.py#L60) |
| function | `_recovery_path` | `(recovery_key)` | — | [src](../../../core/services/tool_result_aging.py#L66) |
| function | `_recovery_key` | `(tool_call_id, content)` | — | [src](../../../core/services/tool_result_aging.py#L71) |
| function | `_store_tool_result` | `(recovery_key, content)` | Persist exact content atomically; propagate failure so aging can abstain. | [src](../../../core/services/tool_result_aging.py#L78) |
| function | `recover_tool_result` | `(tool_use_id)` | Return an aged tool result's exact original text, or ``None`` if absent. | [src](../../../core/services/tool_result_aging.py#L95) |
| function | `aging_trigger_tokens` | `()` | Configured full-content token trigger for aging. Default 120k. Self-safe. | [src](../../../core/services/tool_result_aging.py#L107) |
| function | `tool_result_aging_mode` | `()` | Current aging mode: 'off' | 'shadow' | 'active'. Default 'shadow'. | [src](../../../core/services/tool_result_aging.py#L118) |
| function | `tool_aging_allowed` | `(model)` | Har DENNE model tilladelse til at aelde tool-resultater? Egen switch. | [src](../../../core/services/tool_result_aging.py#L135) |
| function | `_recovery_hint` | `(recovery_key, path)` | — | [src](../../../core/services/tool_result_aging.py#L172) |
| function | `_clear_placeholder` | `(n, recovery_key, path)` | — | [src](../../../core/services/tool_result_aging.py#L176) |
| function | `_is_already_aged` | `(content)` | Er resultatet ALLEREDE aeldet? Baade ryddet og forkortet taeller. | [src](../../../core/services/tool_result_aging.py#L180) |
| function | `age_tool_results` | `(exchanges, *, keep_full=…, mode, strength=…, allowed=…, round_index, compress_fn=…, trigger_tokens=…)` | Age tool-result content on exchanges older than the ``keep_full`` most recent. | [src](../../../core/services/tool_result_aging.py#L190) |

## `core/services/tool_result_binding_store.py`
_Kortlivet opslag af strukturerede tool-resultater til DIL-binding._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `registrer` | `(run_id, tool_use_id, resultat)` | — | [src](../../../core/services/tool_result_binding_store.py#L19) |
| function | `hent` | `(run_id, tool_use_id)` | — | [src](../../../core/services/tool_result_binding_store.py#L31) |

## `core/services/tool_result_store.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_default_root` | `()` | — | [src](../../../core/services/tool_result_store.py#L24) |
| function | `summarize_result` | `(content, max_length=…)` | — | [src](../../../core/services/tool_result_store.py#L41) |
| function | `save_tool_result` | `(tool_name, arguments, result_content, *, created_at=…, root=…, summary=…, max_chars=…, extra_fields=…)` | Gem ét resultat. De fire sidste parametre bruges af G2-referencelaget | [src](../../../core/services/tool_result_store.py#L48) |
| function | `get_tool_result` | `(result_id, *, user_id=…, root=…)` | Hent en gemt handle. | [src](../../../core/services/tool_result_store.py#L120) |
| function | `cleanup_old_results` | `(max_age_days=…)` | — | [src](../../../core/services/tool_result_store.py#L203) |
| function | `build_tool_result_reference` | `(result_id, *, tool_name, summary)` | — | [src](../../../core/services/tool_result_store.py#L232) |
| function | `parse_tool_result_reference` | `(content)` | — | [src](../../../core/services/tool_result_store.py#L244) |
| function | `_hoved_og_hale` | `(tekst, budget)` | Behold begyndelsen OG slutningen, og sig hvor meget der er udeladt. | [src](../../../core/services/tool_result_store.py#L284) |
| function | `render_tool_result_for_prompt` | `(content, *, expand, max_chars=…, stub=…)` | — | [src](../../../core/services/tool_result_store.py#L301) |
| function | `_redact` | `(tekst)` | Maskér hemmeligheder i METADATA. Kaster aldrig. | [src](../../../core/services/tool_result_store.py#L351) |
| function | `_redigeret` | `(args)` | Argumenterne som de skal LIGGE PAA DISKEN. | [src](../../../core/services/tool_result_store.py#L360) |
| function | `_digest` | `(text)` | sha256 over indholdet. Handlen kan dermed VERIFICERES, ikke kun slås op. | [src](../../../core/services/tool_result_store.py#L383) |
| function | `_sikr_privat_rod` | `(root=…)` | Roden er 0700 — kun ejeren. Værktøjsresultater indeholder alt hvad et | [src](../../../core/services/tool_result_store.py#L388) |
| class | `UnsafeResultId` | `` | `result_id` peger uden for storen — eller kunne gøre det. | [src](../../../core/services/tool_result_store.py#L405) |
| function | `_result_path` | `(result_id, root=…)` | Stien til ét resultat. Afviser alt der kan pege ud af roden. | [src](../../../core/services/tool_result_store.py#L409) |
| function | `_prefixed_tool_text` | `(tool_name, text)` | — | [src](../../../core/services/tool_result_store.py#L432) |
| function | `_parse_dt` | `(value)` | — | [src](../../../core/services/tool_result_store.py#L440) |
| function | `repair_permissions` | `()` | Saet 0600 paa gamle handles der blev skrevet foer O_EXCL-stien fandtes. | [src](../../../core/services/tool_result_store.py#L455) |

## `core/services/tool_round_label.py`
_Én kort etiket for en afsluttet værktøjs-runde — «Rettede NPE i UserService»._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_model` | `()` | — | [src](../../../core/services/tool_round_label.py#L123) |
| function | `_base_url` | `()` | — | [src](../../../core/services/tool_round_label.py#L134) |
| function | `_klip` | `(v, maks)` | Kort, én linje, og aldrig `None` som teksten «None». | [src](../../../core/services/tool_round_label.py#L145) |
| function | `_navn_og_input` | `(v)` | Navn og argumenter, uanset hvilken form kaldet har. | [src](../../../core/services/tool_round_label.py#L154) |
| function | `_uden_egen_tekst` | `(raa_input)` | Kaldets input uden de felter hvor Jarvis selv skriver en linje. | [src](../../../core/services/tool_round_label.py#L168) |
| function | `byg_prompt` | `(vaerktoejer, hensigt=…)` | Det kompakte billede af runden som modellen får. | [src](../../../core/services/tool_round_label.py#L194) |
| function | `_kald_model` | `(prompt)` | — | [src](../../../core/services/tool_round_label.py#L226) |
| function | `_klip_haengende` | `(s, blev_klippet)` | Få en klippet etiket til at slutte hvor et led slutter. | [src](../../../core/services/tool_round_label.py#L263) |
| function | `_ryd` | `(s)` | Én linje, uden instruktion, uden anførselstegn, uden punktum, klippet | [src](../../../core/services/tool_round_label.py#L297) |
| function | `_opdigtet` | `(tekst, billede)` | Hvilket navn i etiketten står IKKE i kaldene? `""` når alt er dækket. | [src](../../../core/services/tool_round_label.py#L329) |
| function | `_er_kommandolinje` | `(s)` | Er etiketten bare kommandoen igen? | [src](../../../core/services/tool_round_label.py#L372) |
| function | `_ikke_datid` | `(tekst)` | Står linjen i nutid eller bydeform? Så beskriver den ikke et afsluttet forløb. | [src](../../../core/services/tool_round_label.py#L412) |
| function | `_verbum_lyver` | `(tekst, kald)` | Påstår etiketten en ændring i en runde der kun læste? | [src](../../../core/services/tool_round_label.py#L442) |
| function | `_opdigtet_hex` | `(tekst, billede)` | Et hex-token i etiketten der IKKE står i kaldene (en opdigtet SHA). `""` når alt er dækket. | [src](../../../core/services/tool_round_label.py#L461) |
| function | `_starter_med_versaler` | `(tekst)` | Første ord er et versalt ord («PUSH»): en kommando eller et mærkat, ikke et datids-verbum. | [src](../../../core/services/tool_round_label.py#L474) |
| function | `_handling` | `(kald)` | Er HVER kald i runden den samme handling (push, merge, commit)? Så er verbet givet; ellers `None` (blandede runder dømmes ikke her). | [src](../../../core/services/tool_round_label.py#L489) |
| function | `_input_dict` | `(v)` | Kaldets argumenter som dict, uanset om de kom som streng eller objekt. | [src](../../../core/services/tool_round_label.py#L511) |
| function | `egen_runde_etiket` | `(kald)` | Jarvis' egen linje for runden, hvis han skrev en. Ellers `""`. | [src](../../../core/services/tool_round_label.py#L522) |
| function | `_har_egen_beskrivelse` | `(kald)` | Er runden ÉT kald der bærer en brugbar `description`? | [src](../../../core/services/tool_round_label.py#L545) |
| function | `_doem` | `(ud, kald, billede)` | Kør en færdig tekst gennem værnene. `""` = kasseret. | [src](../../../core/services/tool_round_label.py#L561) |
| function | `etiket` | `(vaerktoejer, hensigt=…, egen=…)` | Én kort etiket for runden, eller `""`. | [src](../../../core/services/tool_round_label.py#L602) |
| function | `tool_use_ids` | `(vaerktoejer)` | Hvilke kald etiketten dækker. | [src](../../../core/services/tool_round_label.py#L651) |

## `core/services/tool_router.py`
_Per-turn tool selection._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `ToolSelection` | `` | — | [src](../../../core/services/tool_router.py#L48) |
| function | `_clarity_signal` | `(msg)` | Hvor sandsynligt er det at turen har brug for et vaerktoej? | [src](../../../core/services/tool_router.py#L70) |
| function | `_score` | `(user_message, *, top_sim)` | Hvor sikkert rammer beskeden noget UDENFOR kerne-vaerktoejerne? | [src](../../../core/services/tool_router.py#L145) |
| function | `_all_tool_names` | `()` | — | [src](../../../core/services/tool_router.py#L157) |
| function | `_always_core_set` | `(limit)` | Top-N tools by 7-day call count ∪ pinned set ∪ coldstart, with fallback. | [src](../../../core/services/tool_router.py#L187) |
| function | `kald_pr_bruger` | `(dage=…)` | Hvilke vaerktoejer kalder hver bruger — grundlaget kernen mangler. | [src](../../../core/services/tool_router.py#L231) |
| function | `_load_more_rate_7d` | `()` | — | [src](../../../core/services/tool_router.py#L264) |
| function | `_confidence_buckets` | `(values, n_buckets=…)` | — | [src](../../../core/services/tool_router.py#L282) |
| function | `_count_missed_tools` | `(rows)` | — | [src](../../../core/services/tool_router.py#L290) |
| function | `build_tool_router_surface` | `()` | Mission Control surface for tool router state. | [src](../../../core/services/tool_router.py#L306) |
| function | `select_tools` | `(*, user_message, session_id, lane, run_id=…)` | Select a subset of tools for this turn. Always returns a ToolSelection. | [src](../../../core/services/tool_router.py#L410) |
| function | `_sprog_bro_taendt` | `()` | Live-kontakt for sprog-broen. Self-safe: kan config ikke laeses, er den TIL. | [src](../../../core/services/tool_router.py#L450) |
| function | `_embedding_query` | `(user_message)` | Forespoergslen der embeddes — dansk broet til engelsk. | [src](../../../core/services/tool_router.py#L459) |
| function | `_select_inner` | `(*, user_message, session_id, lane, run_id, settings, started_at)` | — | [src](../../../core/services/tool_router.py#L490) |
| function | `_persist` | `(sel, user_message, session_id, lane, run_id)` | — | [src](../../../core/services/tool_router.py#L557) |

## `core/services/tool_router_runtime.py`
_Nightly daemon: recompute tool embeddings and publish a run summary._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `run_once` | `()` | Single daemon iteration. Safe to call manually for testing. | [src](../../../core/services/tool_router_runtime.py#L18) |
| function | `_loop` | `()` | — | [src](../../../core/services/tool_router_runtime.py#L37) |
| function | `start_tool_router_runtime` | `()` | — | [src](../../../core/services/tool_router_runtime.py#L46) |
| function | `stop_tool_router_runtime` | `()` | — | [src](../../../core/services/tool_router_runtime.py#L58) |
| function | `build_tool_router_runtime_surface` | `()` | Mission Control-surface: koerer router-daemonen, og hvad sagde dens sidste kørsel? | [src](../../../core/services/tool_router_runtime.py#L62) |

## `core/services/tool_shell_hooks.py`
_Brugerdefinerbare tool-hooks som shell-kommandoer._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `rotate_log_if_needed` | `()` | Rotér hook-loggen før næste hook-skrivning; behold én generation. | [src](../../../core/services/tool_shell_hooks.py#L76) |
| class | `HookResultat` | `` | Hvad en enkelt hook-kørsel svarede. Bruges af tests og af status. | [src](../../../core/services/tool_shell_hooks.py#L91) |
| class | `ShellHook` | `` | Én konfigureret hook. Implements ``ToolLifecycleHook`` strukturelt. | [src](../../../core/services/tool_shell_hooks.py#L102) |
| method | `ShellHook.rammer` | `(self, tool_name)` | — | [src](../../../core/services/tool_shell_hooks.py#L113) |
| method | `ShellHook._miljoe` | `(self, *, fase, tool_name)` | — | [src](../../../core/services/tool_shell_hooks.py#L117) |
| method | `ShellHook._koer` | `(self, kommando, *, fase, tool_name, arguments)` | — | [src](../../../core/services/tool_shell_hooks.py#L124) |
| method | `ShellHook.before_tool` | `(self, tool_name, arguments)` | — | [src](../../../core/services/tool_shell_hooks.py#L186) |
| method | `ShellHook.after_tool` | `(self, tool_name, arguments, result)` | — | [src](../../../core/services/tool_shell_hooks.py#L204) |
| function | `_parse` | `(raw)` | Config-dokument → (enabled, hooks, fejl). Kaster aldrig. | [src](../../../core/services/tool_shell_hooks.py#L234) |
| function | `read_config` | `()` | Det rå config-dokument, som redigeringsfladen skal have det. | [src](../../../core/services/tool_shell_hooks.py#L271) |
| function | `validate_config` | `(raw)` | Alle fejl i et config-dokument, ikke kun den første. | [src](../../../core/services/tool_shell_hooks.py#L295) |
| function | `save_config` | `(raw)` | Validér, tag backup og skriv config atomisk. Rører intet ved ugyldig input. | [src](../../../core/services/tool_shell_hooks.py#L348) |
| function | `ensure_loaded` | `(*, tving=…)` | Læs config én gang pr. proces. Returnerer True hvis hooks er aktive. | [src](../../../core/services/tool_shell_hooks.py#L400) |
| function | `status` | `()` | Hvad er indlæst, og hvorfor ikke? Måling i stedet for formodning. | [src](../../../core/services/tool_shell_hooks.py#L449) |
| function | `_nulstil_for_test` | `()` | Kun til tests: glem hvad der er indlæst, så en fixture kan styre det. | [src](../../../core/services/tool_shell_hooks.py#L468) |

## `core/services/tool_tagger.py`
_Tool tag taxonomy._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_load_json` | `(p)` | — | [src](../../../core/services/tool_tagger.py#L39) |
| function | `_ensure_loaded` | `()` | — | [src](../../../core/services/tool_tagger.py#L49) |
| function | `get_tags` | `(tool_name)` | Return tags for `tool_name`. Overrides win over auto. Empty if unknown. | [src](../../../core/services/tool_tagger.py#L65) |
| function | `get_pinned_set` | `()` | — | [src](../../../core/services/tool_tagger.py#L75) |
| function | `invalidate_cache` | `()` | — | [src](../../../core/services/tool_tagger.py#L80) |
| function | `bootstrap_tags` | `(*, dry_run=…)` | Use cheap-lane LLM to generate domain tags for every registered tool. | [src](../../../core/services/tool_tagger.py#L85) |
| function | `build_tool_tagger_surface` | `()` | Mission Control-surface: hvor mange vaerktoejer er tagget, overstyret og pinnet? | [src](../../../core/services/tool_tagger.py#L149) |

## `core/services/tool_usage_store.py`
_Tools-cluster Phase 2 — persistent forbrugs-statistik (DB-backed, cross-proces)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_ensure` | `(conn)` | — | [src](../../../core/services/tool_usage_store.py#L29) |
| function | `record_use` | `(tool, *, kind=…, ok=…)` | UPSERT-increment forbrugs-tæller for ét tool-kald. Best-effort, hot-path-sikker. | [src](../../../core/services/tool_usage_store.py#L41) |
| function | `usage_stats` | `()` | {tool: {count, errors, kind, last_used}} for alle tools der ER blevet kaldt. | [src](../../../core/services/tool_usage_store.py#L67) |
| function | `_bucket_for` | `(count)` | — | [src](../../../core/services/tool_usage_store.py#L85) |
| function | `usage_buckets` | `(registered=…)` | Klassificér tools i most/often/sometimes/rare/never. Hvis `registered` gives, indgår | [src](../../../core/services/tool_usage_store.py#L92) |
| function | `tool_order` | `(registered)` | Ordn registrerede tools efter forbrug: mest-brugte FØRST, aldrig-brugte SIDST. | [src](../../../core/services/tool_usage_store.py#L106) |
| function | `dead_tools` | `(registered)` | Registrerede tools der ALDRIG er kaldt (count 0). Vises sidst / kandidater til at | [src](../../../core/services/tool_usage_store.py#L116) |
| function | `observe_stats` | `(registered=…)` | Periodisk (cadence): central.observe forbrugs-summary + flag antal døde tools. | [src](../../../core/services/tool_usage_store.py#L123) |
| function | `build_tool_usage_store_surface` | `()` | Mission Control-surface: hvad er der faktisk talt i `tool_usage`? | [src](../../../core/services/tool_usage_store.py#L147) |

## `core/services/tool_world_change.py`
_Ændrede dette værktøjskald verden? (loop-fix 2026-09-05)_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_shell_command` | `(arguments)` | — | [src](../../../core/services/tool_world_change.py#L37) |
| function | `_mutation_tool_names` | `()` | Navne fra verification_gate — ét sted at vedligeholde listen. | [src](../../../core/services/tool_world_change.py#L45) |
| function | `call_changed_the_world` | `(*, tool_name, arguments=…, status=…)` | True når kaldet reelt ændrede state (og lykkedes). | [src](../../../core/services/tool_world_change.py#L54) |
| function | `round_changed_the_world` | `(results)` | Ændrede mindst ét kald i denne agentiske runde verden? | [src](../../../core/services/tool_world_change.py#L83) |

## `core/services/totp_verifier.py`
_TOTP-verifikation (RFC 6238) til owner-override — ren stdlib, ingen dependency._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_b32_decode` | `(seed)` | Dekodér base32-seed; tilføj padding + uppercase. Tom/ugyldig → b''. | [src](../../../core/services/totp_verifier.py#L31) |
| function | `_hotp` | `(key, counter)` | RFC 4226 HOTP — HMAC-SHA1 + dynamic truncation → _DIGITS cifre. | [src](../../../core/services/totp_verifier.py#L43) |
| function | `generate_code` | `(seed, *, timestamp=…)` | 6-cifret TOTP for `seed` på `timestamp` (default: nu). | [src](../../../core/services/totp_verifier.py#L52) |
| function | `verify` | `(code, *, seed, now=…, valid_window=…)` | True hvis `code` matcher TOTP for `seed` inden for ±valid_window vinduer. | [src](../../../core/services/totp_verifier.py#L62) |
| function | `generate_seed` | `()` | Ny tilfældig 16-byte base32-nøgle (uden padding) til QR-setup. | [src](../../../core/services/totp_verifier.py#L88) |
| function | `provisioning_uri` | `(seed, *, account, issuer=…)` | Byg en otpauth://-URI som authenticator-apps (Google Authenticator, Authy, | [src](../../../core/services/totp_verifier.py#L94) |
| function | `revoke` | `(_old_seed=…)` | Returnér en ny seed. Caller (owner-session) persisterer den + smider den gamle. | [src](../../../core/services/totp_verifier.py#L106) |
| function | `record_attempt` | `(session_id, *, now=…)` | Registrér et override-forsøg. True hvis tilladt, False hvis rate-limited. | [src](../../../core/services/totp_verifier.py#L120) |

## `core/services/truth_gate_v2.py`
_Evidens-baseret TruthGate v2 (Fase 2). Detekterer handlings-påstande og verificerer_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `ActionClaim` | `` | — | [src](../../../core/services/truth_gate_v2.py#L35) |
| function | `_er_mellemmenneskeligt` | `(text, m)` | Peger paastanden paa en person eller paa noget der er SAGT? | [src](../../../core/services/truth_gate_v2.py#L74) |
| function | `detect_action_claims` | `(text)` | Deterministisk: find handlings-påstande. commit_hash tæller kun i commit/git/log- | [src](../../../core/services/truth_gate_v2.py#L85) |
| function | `_er_hash_vi_selv_har_vist` | `(hash_i_tekst)` | Er det den commit-hash env-blokken selv skrev ind i hans prompt? | [src](../../../core/services/truth_gate_v2.py#L128) |
| function | `_run_result_text` | `(followup_exchanges)` | — | [src](../../../core/services/truth_gate_v2.py#L165) |
| function | `verify_claim` | `(claim, executed_tool_names, followup_exchanges)` | In-run evidens: kørte et tool i kategorien? + (for citeret output/hash) matcher | [src](../../../core/services/truth_gate_v2.py#L173) |
| function | `classify_severity` | `(claims)` | — | [src](../../../core/services/truth_gate_v2.py#L218) |
| function | `_footnote_for` | `(claim)` | Byg én fodnote-linje for et uverificeret claim i den konsistente stil. | [src](../../../core/services/truth_gate_v2.py#L222) |
| function | `_annotate` | `(text, claims)` | Bevar teksten + append fodnote(r) i bunden (én pr. claim, adskilt fra | [src](../../../core/services/truth_gate_v2.py#L232) |
| function | `_annotate_soft` | `(text, claims=…)` | Bagudkompatibel: bløde påstande → fodnote. (claims valgfri; uden dem | [src](../../../core/services/truth_gate_v2.py#L241) |
| function | `_llm_judge` | `(text)` | Spørg billig lane om teksten påstår en handling der kræver tool-evidens. | [src](../../../core/services/truth_gate_v2.py#L256) |
| function | `_maybe_llm_claim` | `(text)` | LLM-dommer KUN hvis teksten har et handlings-hint men intet deterministisk match. | [src](../../../core/services/truth_gate_v2.py#L279) |
| function | `truth_gate_v2` | `(ctx)` | ctx: {text, executed_tool_names, followup_exchanges, run_id, session_id}. | [src](../../../core/services/truth_gate_v2.py#L293) |

## `core/services/turens_vaerktoejer.py`
_Ét værktøjssæt for HELE turen — begge trin ser det samme._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_navn` | `(d)` | — | [src](../../../core/services/turens_vaerktoejer.py#L47) |
| function | `_session_extras` | `(catalog)` | Keep the PTC entry promised by the prompt available even on an old pin. | [src](../../../core/services/turens_vaerktoejer.py#L51) |
| function | `_meld_uleverbare` | `(alle, eget, *, chat_scope=…)` | Meld HOEJT de garanterede som scopets katalog ikke kan baere. | [src](../../../core/services/turens_vaerktoejer.py#L63) |
| function | `_injected_definitions` | `(by_name, *, registered_names=…)` | Pruner-injicerede definitioner (aktuelt kun `call_loaded_tool`) som | [src](../../../core/services/turens_vaerktoejer.py#L84) |
| function | `_filtrer` | `(alle, saet, eget, *, by_name=…)` | Katalog-rækkefølgen, filtreret på navn — og med prunerens egne som hale. | [src](../../../core/services/turens_vaerktoejer.py#L102) |
| function | `vaerktoejer_for_session` | `(alle, *, session_id, authorized_names=…, registered_names=…)` | Det LÅSTE værktøjssæt for sessionen — samme array som turen sender. | [src](../../../core/services/turens_vaerktoejer.py#L133) |
| function | `vaerktoejer_for_turen` | `(alle, *, user_message, session_id, lane=…, run_id=…, authorized_names=…, registered_names=…)` | Værktøjerne for DENNE tur — samme sæt i begge trin. | [src](../../../core/services/turens_vaerktoejer.py#L211) |

## `core/services/turn_changelog.py`
_End-of-turn changelog — auto-summarize what this turn changed._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_tool_calls_during` | `(run_id, started_at)` | — | [src](../../../core/services/turn_changelog.py#L27) |
| function | `_git_changed_files` | `(repo)` | — | [src](../../../core/services/turn_changelog.py#L50) |
| function | `build_turn_changelog` | `(*, run_id=…, started_at=…, repo_root=…)` | — | [src](../../../core/services/turn_changelog.py#L67) |
| function | `previous_turn_changelog_section` | `(session_id)` | Look at the most recent visible run for this session and surface the | [src](../../../core/services/turn_changelog.py#L80) |
| function | `format_changelog` | `(changelog)` | Render a compact human-readable summary, or None if empty. | [src](../../../core/services/turn_changelog.py#L129) |

## `core/services/turn_spans.py`
_Ydre timing-spans for ét modelforsøg (Continuity-v1 §9.2) og forsøgets bærer._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `TurnAttempt` | `` | — | [src](../../../core/services/turn_spans.py#L38) |
| function | `begin` | `()` | — | [src](../../../core/services/turn_spans.py#L55) |
| function | `release` | `(token)` | — | [src](../../../core/services/turn_spans.py#L65) |
| function | `current` | `()` | — | [src](../../../core/services/turn_spans.py#L72) |
| function | `build_span` | `()` | Mål én assembly-build på det aktuelle forsøg. No-op uden forsøg. | [src](../../../core/services/turn_spans.py#L77) |
| function | `note_event` | `(attempt, *, has_text)` | — | [src](../../../core/services/turn_spans.py#L100) |
| function | `_flatten_text` | `(obj)` | Al tekst i en request-struktur (beskeder, indholdsblokke), nøgler udeladt. | [src](../../../core/services/turn_spans.py#L108) |
| function | `note_request` | `(request)` | Mål om forsøgets wake-up-tekst FAKTISK står i den færdige request. | [src](../../../core/services/turn_spans.py#L119) |
| function | `_ms` | `(seconds)` | — | [src](../../../core/services/turn_spans.py#L136) |
| function | `spans_ms` | `(attempt)` | Spans, total, residual og navnene på det der ikke kunne måles. | [src](../../../core/services/turn_spans.py#L140) |
| function | `finish` | `(attempt, *, outcome, session_id)` | Luk forsøget og meld det til Centralen. Kaster aldrig. | [src](../../../core/services/turn_spans.py#L172) |

## `core/services/turn_tail_timing.py`
_Hvor bliver sekunderne af EFTER svaret er skrevet færdigt?_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `start` | `(run_id)` | — | [src](../../../core/services/turn_tail_timing.py#L47) |
| function | `mark` | `(run_id, navn)` | Notér at ét led er færdigt. Gratis hvis `start` aldrig blev kaldt. | [src](../../../core/services/turn_tail_timing.py#L62) |
| function | `_iso` | `(epoch)` | — | [src](../../../core/services/turn_tail_timing.py#L72) |
| function | `_persistér` | `(rid, h, i_alt)` | Append én komplet tur. Self-safe: må aldrig vælte stream-stien. | [src](../../../core/services/turn_tail_timing.py#L76) |
| function | `slut` | `(run_id)` | Afslut målingen. Returnerer halens længde i sekunder (0 hvis ukendt). | [src](../../../core/services/turn_tail_timing.py#L102) |
| function | `_nulstil_for_tests` | `()` | — | [src](../../../core/services/turn_tail_timing.py#L123) |

## `core/services/turn_timeline.py`
_Én tidslinje for én besked: fra serverens modtagelse til første synlige svar (TTFT-måling, jarvis-ttft-20261230)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `enabled` | `()` | Flaget, læst højst hvert tredje sekund. Kan det ikke læses, er målingen SLUKKET. | [src](../../../core/services/turn_timeline.py#L54) |
| function | `_ms` | `(t0, t)` | — | [src](../../../core/services/turn_timeline.py#L69) |
| class | `Attempt` | `` | Ét FYSISK HTTP-forsøg mod udbyderen. Retries og følgerunder får hvert sit nummer. | [src](../../../core/services/turn_timeline.py#L73) |
| method | `Attempt.__init__` | `(self, index, kind, round_key)` | — | [src](../../../core/services/turn_timeline.py#L76) |
| method | `Attempt.first` | `(self, name, t)` | — | [src](../../../core/services/turn_timeline.py#L89) |
| method | `Attempt.last` | `(self, name, t)` | — | [src](../../../core/services/turn_timeline.py#L92) |
| class | `Timeline` | `` | — | [src](../../../core/services/turn_timeline.py#L96) |
| method | `Timeline.__init__` | `(self, trace_id, owner, workspace, session_id, client_linked)` | — | [src](../../../core/services/turn_timeline.py#L97) |
| method | `Timeline.mark` | `(self, name)` | — | [src](../../../core/services/turn_timeline.py#L117) |
| method | `Timeline.new_attempt` | `(self, kind, round_key)` | — | [src](../../../core/services/turn_timeline.py#L121) |
| method | `Timeline.to_doc` | `(self)` | — | [src](../../../core/services/turn_timeline.py#L134) |
| function | `_db_path` | `()` | — | [src](../../../core/services/turn_timeline.py#L162) |
| function | `_connect` | `(*, create=…)` | Åbn lageret. ``create=False`` for LÆSNINGER: en visning må aldrig oprette det den læser (kaster ``FileNotFoundError``). | [src](../../../core/services/turn_timeline.py#L167) |
| function | `_immediate` | `(conn)` | Læs-og-skriv af en post som ÉN atomisk enhed. ``BEGIN IMMEDIATE`` tager skrivelåsen FØR læsningen, så en samtidig klientrapport og en | [src](../../../core/services/turn_timeline.py#L187) |
| function | `_bump_lost` | `(conn, n=…)` | — | [src](../../../core/services/turn_timeline.py#L200) |
| function | `_save` | `(tl, *, merge_client=…)` | Gem tidslinjen. En eksisterende klientdel bevares (en sen server-skrivning må aldrig slette den). | [src](../../../core/services/turn_timeline.py#L211) |
| function | `turn_reports` | `(owner, workspace, limit=…)` | Posterne som ``turn_reports`` til overblikkets tidsvisning (``continuity_overview.summarize_spans``). Kun det MÅLTE; rest regnes, aldrig gættes. | [src](../../../core/services/turn_timeline.py#L256) |
| function | `_save_soon` | `(tl)` | Gem i en tråd uden at vente på den: en skrivning til disken i svarstrømmens egen løkke ville være målingens eget bidrag til forsinkelsen. | [src](../../../core/services/turn_timeline.py#L287) |
| function | `read_ttft` | `(owner, workspace, limit=…)` | Det Mission Control læser: ``{version, enabled, lost, reports}`` nyeste først. Kun ejerens egne poster. Kaster aldrig. | [src](../../../core/services/turn_timeline.py#L296) |
| function | `begin_request` | `(raw_trace_id, *, owner, workspace, session_id)` | S0: kaldes først i rute-handleren. None når målingen er slukket eller ikke kan startes. | [src](../../../core/services/turn_timeline.py#L323) |
| function | `current_request` | `()` | — | [src](../../../core/services/turn_timeline.py#L341) |
| function | `mark` | `(name)` | Et navngivet server-stempel på den aktuelle forespørgsel (første gang vinder). | [src](../../../core/services/turn_timeline.py#L345) |
| function | `bind_run` | `(run_id, *, attached)` | Knyt tidslinjen til det run forespørgslen startede. Et ``attached`` run ejer denne POST ikke: ingen binding. | [src](../../../core/services/turn_timeline.py#L355) |
| function | `_for_run` | `()` | Tidslinjen for det run arbejdstråden kører under. | [src](../../../core/services/turn_timeline.py#L372) |
| function | `_is_live` | `(tl)` | — | [src](../../../core/services/turn_timeline.py#L414) |
| function | `on_model_attempt_begin` | `()` | Det logiske modelforsøg starter i arbejdstråden (S1): første gang pr. tidslinje. | [src](../../../core/services/turn_timeline.py#L419) |
| function | `on_build` | `(t_start, t_end)` | En assembly-build er slut. Den første start og den sidste slut siden sidste fysiske forsøg bæres over på det næste. | [src](../../../core/services/turn_timeline.py#L432) |
| function | `current_attempt` | `()` | — | [src](../../../core/services/turn_timeline.py#L446) |
| function | `note_first` | `(kind)` | Første ikke-tomme tanke (``s4t``), værktøjsfragment (``s4f``) eller svartekst (``s4x``) i det aktuelle forsøg. | [src](../../../core/services/turn_timeline.py#L450) |
| function | `_trace_hook` | `(att)` | — | [src](../../../core/services/turn_timeline.py#L460) |
| function | `_followup_timeline` | `(run_id, session_id)` | Resolve the worker's explicit ids without installing them as ambient authority. | [src](../../../core/services/turn_timeline.py#L484) |
| function | `urllib_begin` | `(*, history_count, tool_count, body_bytes, run_id=…, session_id=…, round_index=…)` | Et fysisk urllib-forsøg (følgerunder) begynder; kaldes lige efter at request-bodyen er bygget (S2). | [src](../../../core/services/turn_timeline.py#L503) |
| function | `note_attempt` | `(name)` | Første stempel med dette navn på det aktuelle forsøg (``s3_first``, ``s4h``). | [src](../../../core/services/turn_timeline.py#L526) |
| function | `httpx_stream` | `(method, url, *, json=…, headers=…, timeout=…)` | Erstatning for ``httpx.stream`` der måler det fysiske forsøg. UDEN en aktiv tidslinje er det PRÆCIS ``httpx.stream``. | [src](../../../core/services/turn_timeline.py#L537) |
| function | `_inject` | `(frame, tt)` | Læg ``jarvis_tt`` top-level i JSON-delen af en SSE-ramme. Kan det ikke, returneres rammen uændret. | [src](../../../core/services/turn_timeline.py#L580) |
| function | `_text_delta_block` | `(frame)` | Blok-indekset hvis rammen er en ikke-tom svartekst-delta, ellers None. | [src](../../../core/services/turn_timeline.py#L597) |
| class | `_Writer` | `` | — | [src](../../../core/services/turn_timeline.py#L613) |
| method | `_Writer.__init__` | `(self, tl)` | — | [src](../../../core/services/turn_timeline.py#L614) |
| method | `_Writer.out` | `(self, frame)` | Kaldes lige FØR en ramme afleveres til transporten. Returnerer rammen (evt. med jarvis_tt). | [src](../../../core/services/turn_timeline.py#L618) |
| method | `_Writer.sent` | `(self)` | Kaldes da generatoren genoptages, altså da den forrige skrivning er færdig. Sand når en måleramme netop er afsluttet. | [src](../../../core/services/turn_timeline.py#L652) |
| function | `wrap_stream` | `(source, run_id)` | Yderste led om svarstrømmen: injicerer ``jarvis_tt`` og stempler S5. | [src](../../../core/services/turn_timeline.py#L662) |
| function | `_wrapped` | `(source, tl, run_id)` | — | [src](../../../core/services/turn_timeline.py#L674) |
| function | `finish` | `(run_id)` | Runnet/strømmen er slut: gem tidslinjen og frigiv hukommelsen. Kaster aldrig. | [src](../../../core/services/turn_timeline.py#L691) |
| function | `_clean_mark` | `(value)` | — | [src](../../../core/services/turn_timeline.py#L712) |
| function | `merge_client_report` | `(owner, workspace, body)` | Flet klientens måling ind i ejerens egen post. Returnerer ``ok`` eller ``not_found``/``invalid``. Kaster aldrig. | [src](../../../core/services/turn_timeline.py#L718) |
| function | `_flush_live` | `(owner, workspace, trace_id, run_id)` | Klienten kan melde FØR ``_save_soon`` er nået at skrive (en optaget executor, en langsom disk): findes der en LEVENDE tidslinje for præcis denne | [src](../../../core/services/turn_timeline.py#L766) |
| function | `_validated_match` | `(claimed, doc)` | Klientens påstand om hvilken ramme den parrede, afprøvet mod det SERVEREN selv har stemplet: forsøget skal findes, og dets block og seq skal være | [src](../../../core/services/turn_timeline.py#L777) |
| function | `_derive` | `(doc)` | (C2 - C1) - (S5 - S0) for det parrede forsøg: den samlede rest for begge transportretninger, proxyer og umålte overgange. Ellers None. | [src](../../../core/services/turn_timeline.py#L788) |

## `core/services/turn_trace.py`
_core/services/turn_trace.py_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_sentinel` | `()` | — | [src](../../../core/services/turn_trace.py#L29) |
| function | `active` | `()` | — | [src](../../../core/services/turn_trace.py#L36) |
| function | `start` | `(label=…)` | Nulstil tidslinjen ved request-in. No-op uden sentinel. | [src](../../../core/services/turn_trace.py#L40) |
| function | `mark` | `(kind, label=…, dur_ms=…)` | Tilføj ét event + print en LIVE-linje til stderr (så ruten kan følges i | [src](../../../core/services/turn_trace.py#L58) |
| function | `dump` | `(reason=…)` | Skriv hele tidslinjen til latest.json + kompakt stderr-resumé, og sluk. | [src](../../../core/services/turn_trace.py#L79) |

## `core/services/ui_catalog_version.py`
_Klient-/katalogversion-handshake for UI-protokollen (acceptscenarie 90)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `mode_for` | `(raw)` | Afgør leveringsform ud fra den annoncerede klientversion. | [src](../../../core/services/ui_catalog_version.py#L24) |
| function | `raw_header_for_request` | `(request)` | Læs rå ``X-Jarvis-UI-Catalog``-værdi fra et request-lignende objekt. | [src](../../../core/services/ui_catalog_version.py#L36) |
| function | `mode_for_request` | `(request)` | — | [src](../../../core/services/ui_catalog_version.py#L49) |
| function | `response_headers` | `(request)` | Server -> klient-halvdelen af handshaken. | [src](../../../core/services/ui_catalog_version.py#L57) |

## `core/services/ui_panel_store.py`
_Pending UI-panel-kald (spec §8.2, Fase 6 #3, opdateret 2026-06-16 med scope)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `request_panel` | `(panel, *, detail=…, scope=…, session_id=…, action=…)` | Tilføj en pending panel-forespørgsel. | [src](../../../core/services/ui_panel_store.py#L32) |
| function | `list_pending` | `(*, session_id=…)` | Returnér alle pending requests (status='pending'), valgfrit filtreret på session. | [src](../../../core/services/ui_panel_store.py#L73) |
| function | `ack_panel` | `(request_id)` | Markér en request som 'opened' (desk-appen har åbnet panelet). | [src](../../../core/services/ui_panel_store.py#L83) |
| function | `get_request_status` | `(request_id)` | Nuværende status ('pending'/'opened') for en request, eller None hvis ukendt. | [src](../../../core/services/ui_panel_store.py#L94) |
| function | `_load` | `()` | — | [src](../../../core/services/ui_panel_store.py#L103) |
| function | `_save` | `(state)` | — | [src](../../../core/services/ui_panel_store.py#L114) |

## `core/services/unconscious_modulation.py`
_Unconscious modulation — sub-symbolic sampling-parameter shift._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_modulation_enabled` | `()` | Kill-switch check. True = modulate; False = pass base through. | [src](../../../core/services/unconscious_modulation.py#L32) |
| function | `compute_unconscious_modulation` | `(*, base_temperature, base_top_p, workspace_id=…)` | Return (modulated_temperature, modulated_top_p). | [src](../../../core/services/unconscious_modulation.py#L40) |

## `core/services/unconscious_temperature_field.py`
_Unconscious temperature field — backwards-compat wrapper for Lag 10._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `build_unconscious_temperature_hint` | `()` | Backwards-compat: returns heartbeat-formatted hint string or None. | [src](../../../core/services/unconscious_temperature_field.py#L15) |
| function | `build_unconscious_temperature_field_surface` | `(*, force_refresh=…)` | Backwards-compat: surface dict for Mission Control consumers. | [src](../../../core/services/unconscious_temperature_field.py#L30) |

## `core/services/unfinished_intent.py`
_Unfinished-intent detector for visible-run output._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `UnfinishedIntent` | `` | Resultat af detector: hvilken pattern matched. | [src](../../../core/services/unfinished_intent.py#L30) |
| function | `_tail` | `(text, n=…)` | Returner sidste ~n tegn af teksten. | [src](../../../core/services/unfinished_intent.py#L157) |
| function | `_er_negeret` | `(tail, m)` | True hvis pausenøgleordet er indledt af en negation («uden at …»). | [src](../../../core/services/unfinished_intent.py#L183) |
| function | `_sætning_omkring` | `(tail, m)` | Returner (sætning, startindeks) for sætningen matchet står i. | [src](../../../core/services/unfinished_intent.py#L303) |
| function | `_er_jeg_skal_beskrivelse_eller_afsluttet` | `(tail, m)` | True når ``jeg skal`` beskriver noget eller efterfølges af en lukning. | [src](../../../core/services/unfinished_intent.py#L315) |
| function | `_er_sætningsblokeret` | `(tail, m, *, registrering=…)` | True hvis sætningen omkring matchet er negeret eller spørgende. | [src](../../../core/services/unfinished_intent.py#L337) |
| function | `detect_unfinished_intent` | `(text)` | Returner UnfinishedIntent hvis teksten antyder Jarvis stoppede midt | [src](../../../core/services/unfinished_intent.py#L402) |
| function | `detect_promise_intent` | `(text)` | Registrerings-gate (rodårsag 2, side-02afb491ea 10/11-2026). | [src](../../../core/services/unfinished_intent.py#L457) |
| function | `_detect_intent_core` | `(stripped, *, registrering=…)` | Alle detektor-mønstrene på en allerede strippet tekst — uden | [src](../../../core/services/unfinished_intent.py#L489) |
| function | `is_in_cooldown` | `(session_id)` | True hvis session_id har triggered en continuation indenfor cooldown-vinduet. | [src](../../../core/services/unfinished_intent.py#L587) |
| function | `mark_triggered` | `(session_id)` | Marker at en continuation netop er triggered for session_id. | [src](../../../core/services/unfinished_intent.py#L596) |
| function | `reset_cooldown_for_tests` | `()` | Test-helper: tøm cooldown-state mellem test cases. | [src](../../../core/services/unfinished_intent.py#L604) |

## `core/services/untrusted_fencing.py`
_Indhegning af utroet indhold — porteret fra jarvis-code._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_neutralisér` | `(tekst)` | Afvaebn hegn-markoerer INDE i nyttelasten. | [src](../../../core/services/untrusted_fencing.py#L47) |
| function | `fence` | `(kilde, indhold)` | Pak indhold ind som utroet data. Self-safe. | [src](../../../core/services/untrusted_fencing.py#L64) |
| function | `_stamnavn` | `(navn)` | — | [src](../../../core/services/untrusted_fencing.py#L94) |
| function | `_udled_kilde` | `(navn)` | Datakilden for et vaerktoej, eller None hvis lokal/strukturelt. Ren. | [src](../../../core/services/untrusted_fencing.py#L106) |
| function | `kilde_for_tool` | `(navn)` | Hvilken slags kilde er dette vaerktoejs resultat? Ren. | [src](../../../core/services/untrusted_fencing.py#L123) |
| function | `should_fence` | `(navn)` | Skal dette vaerktoejs resultat hegnes ind? Ren. | [src](../../../core/services/untrusted_fencing.py#L130) |
| function | `_hegn_blok` | `(kilde, blok)` | Hegn teksten i én indholdsblok. Ikke-tekst-blokke roeres ikke. | [src](../../../core/services/untrusted_fencing.py#L140) |
| function | `fence_tool_result` | `(navn, resultat)` | Hegn den laesbare krop af et vaerktoejs-resultat. Self-safe. | [src](../../../core/services/untrusted_fencing.py#L151) |

## `core/services/upload_sandbox.py`
_Uploadede filer og arkiver — pakket ud ét sted, og aldrig eksekverbart._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `ExtractResult` | `` | — | [src](../../../core/services/upload_sandbox.py#L47) |
| method | `ExtractResult.as_dict` | `(self)` | — | [src](../../../core/services/upload_sandbox.py#L55) |
| function | `looks_like_archive` | `(path)` | Er filen et arkiv? Afgøres på INDHOLD, ikke på navn. | [src](../../../core/services/upload_sandbox.py#L61) |
| function | `harden_upload` | `(path)` | Gør en uploadet fil ulæselig for andre og umulig at eksekvere. | [src](../../../core/services/upload_sandbox.py#L76) |
| function | `sandbox_root_for` | `(attachment_id)` | Mappen et bestemt arkiv pakkes ud i. Én pr. vedhæftning. | [src](../../../core/services/upload_sandbox.py#L89) |
| function | `_is_inside` | `(root, candidate)` | Ligger `candidate` under `root` — også efter symlink-opløsning? | [src](../../../core/services/upload_sandbox.py#L95) |
| function | `_reject_name` | `(name)` | Tom streng hvis navnet er i orden, ellers grunden til at det ikke er. | [src](../../../core/services/upload_sandbox.py#L109) |
| function | `_write_entry` | `(dest, data_iter, remaining)` | Skriv én post og returnér antal skrevne bytes. Rejser ValueError ved loft. | [src](../../../core/services/upload_sandbox.py#L122) |
| function | `_chunks` | `(fileobj, size=…)` | — | [src](../../../core/services/upload_sandbox.py#L136) |
| function | `safe_extract` | `(archive_path, attachment_id)` | Pak et arkiv ud i sin egen sandkasse — post for post. | [src](../../../core/services/upload_sandbox.py#L144) |
| function | `scan_tree` | `(root)` | Kør ClamAV på en udpakket sandkasse. (ren, begrundelse). | [src](../../../core/services/upload_sandbox.py#L234) |

## `core/services/user_activity.py`
_Bruger-aktivitets-nerve — ét sted der svarer "hvornår var X sidst aktiv, og hvordan"._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_q1` | `(conn, sql, params)` | — | [src](../../../core/services/user_activity.py#L17) |
| function | `build_user_activity_surface` | `(*, active_within_s=…)` | Pr. registreret bruger: sidst aktiv (flettet fra alle kilder), via hvad, aktiv nu, | [src](../../../core/services/user_activity.py#L25) |

## `core/services/user_contradiction_tracker.py`
_User Contradiction Tracker — detects when the user contradicts themselves._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_tokens` | `(text)` | — | [src](../../../core/services/user_contradiction_tracker.py#L46) |
| function | `_has_negation` | `(text)` | — | [src](../../../core/services/user_contradiction_tracker.py#L50) |
| function | `_fetch_recent_user_messages` | `(*, hours=…, limit=…)` | Fetch recent user (role='user') chat messages. | [src](../../../core/services/user_contradiction_tracker.py#L54) |
| function | `_fetch_existing_statements` | `(*, limit=…)` | Fetch stored user statements for comparison. | [src](../../../core/services/user_contradiction_tracker.py#L82) |
| function | `_ensure_user_contradiction_tables` | `(conn)` | Idempotent table creation — delegates to db_user_contradiction's helper. | [src](../../../core/services/user_contradiction_tracker.py#L101) |
| function | `extract_statements` | `(text)` | Split a message into individual claim-like sentences. | [src](../../../core/services/user_contradiction_tracker.py#L111) |
| function | `_classify_topic` | `(text)` | Simple keyword-based topic classification. | [src](../../../core/services/user_contradiction_tracker.py#L144) |
| function | `_detect_contradictions_between` | `(new_statement, new_topic, existing, *, max_findings=…)` | Compare a new statement against existing stored statements. | [src](../../../core/services/user_contradiction_tracker.py#L176) |
| function | `scan_for_contradictions` | `(*, hours=…)` | Main entry point — scan recent user messages for contradictions. | [src](../../../core/services/user_contradiction_tracker.py#L237) |
| function | `build_user_contradiction_surface` | `(*, limit=…)` | Build signal surface for user contradictions. | [src](../../../core/services/user_contradiction_tracker.py#L361) |
| function | `record_user_statement` | `(text, topic=…, session_id=…, source=…, user_id=…)` | Record a user statement. Thin wrapper around DB upsert. | [src](../../../core/services/user_contradiction_tracker.py#L436) |
| function | `check_contradiction` | `(text, topic=…, user_id=…)` | Check a statement against existing stored statements for contradictions. | [src](../../../core/services/user_contradiction_tracker.py#L473) |
| function | `detect_and_store_contradiction` | `(text, topic=…, session_id=…, source=…, user_id=…)` | Record a statement AND detect/store contradictions in one call. | [src](../../../core/services/user_contradiction_tracker.py#L495) |
| function | `get_user_contradictions` | `(*, limit=…, status=…, user_id=…)` | Get stored contradictions. Thin wrapper around DB query. | [src](../../../core/services/user_contradiction_tracker.py#L582) |

## `core/services/user_emotional_resonance.py`
_User Emotional Resonance — detect and respond to the user's mood._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `detect_user_mood` | `(*, user_message, run_id=…)` | Detect user mood from message and persist. | [src](../../../core/services/user_emotional_resonance.py#L72) |
| function | `get_current_user_mood` | `()` | Get the latest detected user mood. | [src](../../../core/services/user_emotional_resonance.py#L138) |
| function | `build_user_emotional_resonance_surface` | `()` | MC surface for user emotional resonance. | [src](../../../core/services/user_emotional_resonance.py#L147) |

