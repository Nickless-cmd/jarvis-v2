# `core.services.40` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `core/services/visible_model_observe.py`
_Central-observe helpers + thinking-delimiter cleanup for the visible lane._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_observe_visible_prefill` | `(provider, model, *, prompt_tokens, prefill_ms)` | Gør ollama-lanens PREFILL-cache MÅLBAR (2026-07-19, blind-spot-luk). | [src](../../../core/services/visible_model_observe.py#L11) |
| function | `_observe_visible_provider_error` | `(provider, model, status_code, detail)` | Gør en VISIBLE-lane provider-fejl synlig i Centralen (stream-cluster). Self-safe. | [src](../../../core/services/visible_model_observe.py#L51) |
| function | `_observe_malformed_stream_payload` | `(provider, model, path, *, ended_malformed, detail=…)` | A11 (spec §11.1): den egne SSE/NDJSON-decoder mødte en malformet/trunkeret | [src](../../../core/services/visible_model_observe.py#L67) |
| function | `_observe_content_empty_thinking_fallback` | `(provider, model, path, thinking_len)` | Reasoning-model svarede i `message.thinking` mens `message.content` var TOM | [src](../../../core/services/visible_model_observe.py#L94) |
| function | `_strip_thinking_delimiters` | `(text)` | Fjern løse thinking-delimiter-tokens hvis et thinking-felt surfaces som svar. | [src](../../../core/services/visible_model_observe.py#L115) |
| function | `_reasoning_fallback_text` | `(reasoning, *, finish_reason=…)` | Surface reasoning only when the provider completed it cleanly. | [src](../../../core/services/visible_model_observe.py#L130) |

## `core/services/visible_model_ollama.py`
_Ollama visible-lane adapter (execute + native NDJSON streaming)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_vm` | `()` | Return the ``visible_model`` facade module. | [src](../../../core/services/visible_model_ollama.py#L51) |
| function | `_execute_ollama_model` | `(*, message, model, session_id=…)` | — | [src](../../../core/services/visible_model_ollama.py#L66) |
| function | `_cache_split` | `(data, prompt_tokens)` | (cache-hit, cache-miss) fra Ollamas ``prompt_eval_cached_count``. | [src](../../../core/services/visible_model_ollama.py#L189) |
| function | `_apply_thinking_mode` | `(payload, thinking_mode)` | Translate UI thinking-mode label to ollama-chat payload keys. | [src](../../../core/services/visible_model_ollama.py#L209) |
| function | `_apply_visible_ollama_options` | `(payload)` | Set ollama generation options for the visible lane. | [src](../../../core/services/visible_model_ollama.py#L246) |
| function | `_opløs` | `(model)` | Modelnavnet ollama faktisk kender. Fail-open. | [src](../../../core/services/visible_model_ollama.py#L290) |
| function | `_stream_ollama_model` | `(*, message, model, session_id=…, controller=…, thinking_mode=…)` | — | [src](../../../core/services/visible_model_ollama.py#L299) |
| function | `_probe_ollama_visible_target` | `(*, model, base_url)` | — | [src](../../../core/services/visible_model_ollama.py#L661) |
| function | `_build_ollama_prompt` | `(message, *, model, session_id)` | — | [src](../../../core/services/visible_model_ollama.py#L702) |

## `core/services/visible_model_prompt.py`
_Continuity / support-signal / capability prompt builders for the visible lane._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_visible_session_continuity_instruction` | `()` | — | [src](../../../core/services/visible_model_prompt.py#L28) |
| function | `_visible_continuity_instruction` | `()` | — | [src](../../../core/services/visible_model_prompt.py#L58) |
| function | `_capability_continuity_instruction` | `()` | — | [src](../../../core/services/visible_model_prompt.py#L85) |
| function | `_visible_work_instruction` | `()` | — | [src](../../../core/services/visible_model_prompt.py#L116) |
| function | `_private_support_signal_instruction` | `()` | — | [src](../../../core/services/visible_model_prompt.py#L157) |
| function | `_growth_support_signal_instruction` | `()` | — | [src](../../../core/services/visible_model_prompt.py#L186) |
| function | `_self_model_support_signal_instruction` | `()` | — | [src](../../../core/services/visible_model_prompt.py#L223) |
| function | `_retained_memory_support_signal_instruction` | `()` | — | [src](../../../core/services/visible_model_prompt.py#L229) |
| function | `_temporal_support_signal_instruction` | `()` | — | [src](../../../core/services/visible_model_prompt.py#L264) |
| function | `visible_capability_continuity_summary` | `()` | — | [src](../../../core/services/visible_model_prompt.py#L295) |
| function | `visible_session_continuity_summary` | `()` | — | [src](../../../core/services/visible_model_prompt.py#L327) |
| function | `visible_continuity_summary` | `()` | — | [src](../../../core/services/visible_model_prompt.py#L336) |
| function | `_capability_instruction` | `()` | — | [src](../../../core/services/visible_model_prompt.py#L372) |

## `core/services/visible_model_sse.py`
_SSE / Chat-Completions stream parsing + small cost/token utilities._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_estimate_tokens` | `(text)` | — | [src](../../../core/services/visible_model_sse.py#L34) |
| function | `_parse_utc` | `(value)` | — | [src](../../../core/services/visible_model_sse.py#L39) |
| function | `_calculate_openai_cost_usd` | `(*, model, input_tokens, output_tokens)` | — | [src](../../../core/services/visible_model_sse.py#L43) |
| function | `_chunk_text` | `(text, size=…)` | — | [src](../../../core/services/visible_model_sse.py#L57) |
| function | `_extract_chat_completion_delta` | `(event)` | — | [src](../../../core/services/visible_model_sse.py#L61) |
| function | `_extract_chat_completion_reasoning` | `(event)` | Pull reasoning_content delta from a streaming Chat Completions chunk. | [src](../../../core/services/visible_model_sse.py#L83) |
| function | `_finalize_openai_tool_calls` | `(tool_calls)` | Normalize OpenAI-style tool_calls so arguments is a dict, not a JSON string. | [src](../../../core/services/visible_model_sse.py#L102) |
| function | `_merge_openai_tool_call_deltas` | `(accumulator, event)` | Merge OpenAI SSE tool_calls delta chunks into a per-index accumulator. | [src](../../../core/services/visible_model_sse.py#L130) |
| function | `_chat_completion_stream_is_terminal` | `(event)` | — | [src](../../../core/services/visible_model_sse.py#L167) |
| function | `_raa_linjer` | `(response, maale_noegle=…)` | Rå linjer fra streamen — og, når sporet er tændt, HVOR tiden gik. | [src](../../../core/services/visible_model_sse.py#L177) |
| function | `_iter_sse_events` | `(response, *, provider=…, model=…, maale_noegle=…)` | Hærdet SSE-decoder (spec §1A + §11.1 A11). | [src](../../../core/services/visible_model_sse.py#L226) |

## `core/services/visible_model_types.py`
_Value/result classes and typed exceptions for the visible model lane._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `VisibleModelResult` | `` | — | [src](../../../core/services/visible_model_types.py#L22) |
| class | `VisibleModelDelta` | `` | — | [src](../../../core/services/visible_model_types.py#L69) |
| class | `VisibleModelReasoningDelta` | `` | Én tanke-bid fra en thinking-model, UNDER første pas. | [src](../../../core/services/visible_model_types.py#L74) |
| class | `VisibleModelStreamDone` | `` | — | [src](../../../core/services/visible_model_types.py#L88) |
| class | `VisibleModelToolCalls` | `` | — | [src](../../../core/services/visible_model_types.py#L93) |
| class | `VisibleModelStreamCancelled` | `` | — | [src](../../../core/services/visible_model_types.py#L97) |
| class | `VisibleModelRateLimited` | `` | Visible-lanens provider er rate-limited (429) eller returnerede en | [src](../../../core/services/visible_model_types.py#L101) |
| method | `VisibleModelRateLimited.__init__` | `(self, *args, provider=…, model=…)` | — | [src](../../../core/services/visible_model_types.py#L108) |

## `core/services/visible_outcome_blocks.py`
_Helpers for assembling persisted visible-turn blocks._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `sanitize_text_blocks` | `(blocks, *, run_id)` | Validate text across block boundaries before persisting structured content. | [src](../../../core/services/visible_outcome_blocks.py#L9) |
| function | `_indsaet_ved_deres_vaerktoej` | `(blocks, filer)` | Sæt hver udgiven fil på sin plads — to slags filer, to pladser. | [src](../../../core/services/visible_outcome_blocks.py#L36) |
| function | `_indsat_ved_anker` | `(blocks, filer)` | Indsæt hver mediefil lige efter sit eget værktøj (`tool_use_id`). | [src](../../../core/services/visible_outcome_blocks.py#L74) |
| function | `_monter_paa_plads` | `(blocks, filer)` | Montér hver flade dér hvor forfatteren satte dens markør. | [src](../../../core/services/visible_outcome_blocks.py#L103) |
| function | `_with_thinking_block` | `(blocks, run, reasoning)` | Sæt turens tænkning FORREST i blok-arrayet, hvis der blev tænkt. | [src](../../../core/services/visible_outcome_blocks.py#L193) |
| function | `_med_tabt_optakt` | `(tekst, blokke)` | Giv `content` den optakt som blokkene har, men teksten mangler. | [src](../../../core/services/visible_outcome_blocks.py#L242) |
| function | `_ws` | `(s)` | Samme normalisering som klienternes `assistantNorm`. | [src](../../../core/services/visible_outcome_blocks.py#L299) |
| function | `_er_kun_reaktion` | `(run, tekst)` | Er turens tekst blot det emoji turen selv satte som reaktion? | [src](../../../core/services/visible_outcome_blocks.py#L305) |

## `core/services/visible_outcome_persist.py`
_Durable visible-run start and outcome projections._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_lifecycle_only` | `(run, member)` | A disabled member preview must not erase the autonomous run's lifecycle. | [src](../../../core/services/visible_outcome_persist.py#L7) |
| function | `persist_visible_run_start` | `(run)` | Skriv en ``running``-række i ``visible_runs`` i det øjeblik runnet starter. | [src](../../../core/services/visible_outcome_persist.py#L16) |
| function | `_persist_visible_run_outcome` | `(run, *, status, finished_at, text_preview=…, error=…, no_model_call=…)` | — | [src](../../../core/services/visible_outcome_persist.py#L74) |

## `core/services/visible_outcome_text.py`
_Small text helpers shared by visible-run outcome persistence._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `preview_text` | `(text, limit=…)` | — | [src](../../../core/services/visible_outcome_text.py#L5) |
| function | `mark_mid_word_truncation` | `(text)` | Mark a likely sentence cut off in the middle of its final word. | [src](../../../core/services/visible_outcome_text.py#L12) |
| function | `origin_of_session` | `(session_id)` | «auto-dream-20260902» → «dream»; empty for ordinary chats. | [src](../../../core/services/visible_outcome_text.py#L27) |

## `core/services/visible_post_tool_synthesis.py`
_Stream the existing tool-free final synthesis without buffering its deltas._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `SynthesisDelta` | `` | — | [src](../../../core/services/visible_post_tool_synthesis.py#L17) |
| class | `SynthesisDone` | `` | — | [src](../../../core/services/visible_post_tool_synthesis.py#L22) |
| function | `stream_final_synthesis` | `(*, provider, model, base_messages, exchanges, min_chars=…)` | Yield clean text deltas, then the exact text the caller should persist. | [src](../../../core/services/visible_post_tool_synthesis.py#L26) |

## `core/services/visible_preview_crypto.py`
_Encrypt durable previews for visible member runs._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `member_for_run` | `(run)` | — | [src](../../../core/services/visible_preview_crypto.py#L11) |
| function | `protect_preview` | `(text, member)` | — | [src](../../../core/services/visible_preview_crypto.py#L23) |
| function | `laesbaar_preview` | `(text_preview, session_id=…, user_id=…)` | Preview som en dommer/prompt/LLM trygt kan laese. ALDRIG chiffertekst. | [src](../../../core/services/visible_preview_crypto.py#L34) |
| function | `reveal_preview` | `(text, user_id)` | Som `laesbaar_preview` med kun `user_id` — aldrig chiffertekst ud. | [src](../../../core/services/visible_preview_crypto.py#L70) |
| function | `er_laesbar` | `(text_preview)` | Er dette preview et SVAR en dommer/prompt maa citere? | [src](../../../core/services/visible_preview_crypto.py#L75) |
| function | `preview_til_skrivning` | `(kilde, snit)` | Skrive-stiens vagt: er KILDEN chiffertekst, skrives pladsholderen. | [src](../../../core/services/visible_preview_crypto.py#L91) |

## `core/services/visible_prompt_manifest.py`
_Dedupliceret sektions-lager + per-runde manifest for synlige ture._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_sha` | `(text)` | — | [src](../../../core/services/visible_prompt_manifest.py#L47) |
| function | `_redact` | `(text)` | Hemmeligheder må ikke ende i en bredt læst tabel. | [src](../../../core/services/visible_prompt_manifest.py#L51) |
| function | `ensure_manifest_tables` | `(conn)` | — | [src](../../../core/services/visible_prompt_manifest.py#L61) |
| function | `_conn` | `()` | Ensure-én-gang-per-proces-og-DB. ``None`` hvis DB ikke kan åbnes. | [src](../../../core/services/visible_prompt_manifest.py#L107) |
| function | `_now_iso` | `()` | — | [src](../../../core/services/visible_prompt_manifest.py#L125) |
| function | `gem_sektioner` | `(sections)` | Gem sektionerne dedupliceret. Returnerer manifestet: sha, label, chars i rækkefølge. | [src](../../../core/services/visible_prompt_manifest.py#L130) |
| function | `gem_tur` | `(*, run_id, session_id, provider, model, manifest, total_chars)` | Én sektionsversion pr. tur: rækkefølgen + hashes + turens samlede størrelse. | [src](../../../core/services/visible_prompt_manifest.py#L173) |
| function | `gem_runde` | `(*, run_id, round_num, provider, model, prompt_chars, section_count)` | Manifest pr. runde — det er den eneste ændring der sker mellem runder. | [src](../../../core/services/visible_prompt_manifest.py#L205) |
| function | `rekonstruer` | `(run_id)` | Den faktisk sammensatte tekst for en tur, genskabt fra lageret. | [src](../../../core/services/visible_prompt_manifest.py#L237) |
| function | `status` | `(*, run_id=…, limit=…)` | Hvad lageret indeholder — til Mission Control, ikke en skjult mekanisme. | [src](../../../core/services/visible_prompt_manifest.py#L272) |

## `core/services/visible_ptc_progress.py`
_Wave-local observations of PTC handlers. Only display-safe previews cross this boundary._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `ObservedResults` | `` | Runtime-only sidecar. JSON, tool payloads and list(results) in the model path never carry it. | [src](../../../core/services/visible_ptc_progress.py#L14) |
| method | `ObservedResults.__init__` | `(self, values, run, session, round_key, children)` | — | [src](../../../core/services/visible_ptc_progress.py#L17) |
| method | `ObservedResults.for_followup` | `(self, results, run, session)` | — | [src](../../../core/services/visible_ptc_progress.py#L24) |
| method | `ObservedResults.for_history` | `(self, round_key, parent)` | — | [src](../../../core/services/visible_ptc_progress.py#L29) |
| class | `PtcWave` | `` | Bound to the copied worker context only. Late events die with their wave. | [src](../../../core/services/visible_ptc_progress.py#L39) |
| method | `PtcWave.__init__` | `(self, worker, run, session, round_key, parents, *, native_run=…)` | — | [src](../../../core/services/visible_ptc_progress.py#L42) |
| method | `PtcWave.frames` | `(self, sse)` | — | [src](../../../core/services/visible_ptc_progress.py#L53) |
| method | `PtcWave.drain` | `(self)` | — | [src](../../../core/services/visible_ptc_progress.py#L62) |
| class | `_Child` | `` | — | [src](../../../core/services/visible_ptc_progress.py#L78) |
| method | `_Child.__init__` | `(self, wave, parent, child, seq, tool)` | — | [src](../../../core/services/visible_ptc_progress.py#L79) |
| method | `_Child.finish` | `(self, outcome, *, failure_reason=…, result=…)` | — | [src](../../../core/services/visible_ptc_progress.py#L91) |
| function | `bind_child` | `(worker, ctx, child, seq, name, args=…)` | Require the actual enclosing executor binding, independently of dispatch arguments. | [src](../../../core/services/visible_ptc_progress.py#L121) |
| function | `is_native_child` | `(call_id)` | — | [src](../../../core/services/visible_ptc_progress.py#L151) |
| function | `handler_started` | `(name)` | Only mark_dispatched reaches this point, after the last gateway check. | [src](../../../core/services/visible_ptc_progress.py#L157) |

## `core/services/visible_round_identity.py`
_Autoritativ rundeidentitet, mintet ved rundens FØDSEL (1/12-2026)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `round_key` | `(run_id, index)` | — | [src](../../../core/services/visible_round_identity.py#L24) |
| function | `begin_round` | `(run_id, turn, index)` | Fødsel af runde `index`. Returnerer SSE-framen, eller '' hvis runden allerede er født. | [src](../../../core/services/visible_round_identity.py#L28) |

## `core/services/visible_run_abandonment.py`
_Hvad der sker naar et run doer midt-flugt._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_loop_lag` | `()` | Hvor sultent var event-loopet lige nu? | [src](../../../core/services/visible_run_abandonment.py#L40) |
| function | `report_abandoned_run` | `(run, *, abort_kind, run_stage, visible_len)` | Rapportér et run der aldrig naaede sin beslutning. Kaster aldrig. | [src](../../../core/services/visible_run_abandonment.py#L53) |
| function | `abandon_bridge_records` | `(run)` | K6: giv runnets uafklarede godkendelses-poster deres AERLIGE udfald. | [src](../../../core/services/visible_run_abandonment.py#L92) |

## `core/services/visible_run_cost.py`
_Bogfoer en koersels omkostning — ét sted._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `bogfoer_koerslens_omkostning` | `(run, *, input_tokens, output_tokens, cache_hit_tokens, cache_miss_tokens, cost_usd=…)` | Skriv koerslens raekke i hovedbogen. | [src](../../../core/services/visible_run_cost.py#L37) |

## `core/services/visible_run_firstpass.py`
_Ventetiden foer modellens FOERSTE element — livstegn, sandhed og et loft._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `genforsoeg_ventetid_s` | `(*, provider, status_code, error_code, forsoeg, har_streamet_event)` | Ventetid for et sikkert nyt first-pass-kald, ellers ``None``. | [src](../../../core/services/visible_run_firstpass.py#L106) |
| function | `hjerteslag_fase` | `(ventet_s)` | Hvad hjerteslaget skal sige at den laver. | [src](../../../core/services/visible_run_firstpass.py#L132) |
| function | `loft_naaet` | `(ventet_s)` | Har vi ventet laengere end nogen sund koersel nogensinde har gjort? | [src](../../../core/services/visible_run_firstpass.py#L145) |
| function | `opgiv_tekst` | `(ventet_s, *, provider, model)` | Den besked brugeren faar. Den skal sige HVAD der skete og HVOR. | [src](../../../core/services/visible_run_firstpass.py#L150) |

## `core/services/visible_run_guard_notices.py`
_Værns-noterne — hvad Bjørn ser, og hvad modellen må se._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `forbindelsen_glippede` | `()` | P6 graceful-degrade: forbindelsen svigtede gentagne gange. Klasse 3. | [src](../../../core/services/visible_run_guard_notices.py#L85) |
| function | `loekken_tvang_en_afslutning` | `()` | Løkken tvang en afslutning med et ventende tool-intent. Klasse 3. | [src](../../../core/services/visible_run_guard_notices.py#L94) |
| function | `tool_call_loekke` | `(runder)` | Flere runder med værktøjskald og intet synligt svar. Klasse 3. | [src](../../../core/services/visible_run_guard_notices.py#L103) |
| function | `ingen_tekst_i_runder` | `(runder)` | Runder uden tekst overhovedet — KLASSE 1, den holder runnet i gang. | [src](../../../core/services/visible_run_guard_notices.py#L112) |
| function | `tomt_loefte_advarsel` | `()` | Advarslen til NÆSTE runde om et tomt løfte. Klasse 2 — MÆRKET. | [src](../../../core/services/visible_run_guard_notices.py#L128) |
| function | `systemmaerket` | `(tekst)` | Mærk en vilkårlig runtime-besked som fra systemet. Klasse 1 og 2. | [src](../../../core/services/visible_run_guard_notices.py#L151) |
| function | `er_menneske_note` | `(tekst)` | Er dette en klasse-3-note — altså til Bjørn og ikke til modellen? | [src](../../../core/services/visible_run_guard_notices.py#L183) |
| function | `er_handler_note` | `(tekst)` | Er dette en klasse-1-note? Den SKAL naa modellen; her kun til mærkning. | [src](../../../core/services/visible_run_guard_notices.py#L201) |
| function | `fjern_menneske_noter` | `(dele)` | Fjern klasse-3-noter fra de dele der bliver model-input. | [src](../../../core/services/visible_run_guard_notices.py#L213) |
| function | `fjern_menneske_noter_fra_historik` | `(historik)` | Fjern klasse-3-noter fra den PERSISTEREDE historik modellen får. | [src](../../../core/services/visible_run_guard_notices.py#L230) |

## `core/services/visible_run_interruption.py`
_Hvad afbrød et synligt run — til fejl-envelopen og Centralen._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `classify_visible_run_interruption` | `(error_message)` | — | [src](../../../core/services/visible_run_interruption.py#L17) |

## `core/services/visible_run_journal.py`
_Persist the visible run and its composer context for durable recovery._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `mark_visible_run_started` | `(run, *, tool_scope=…, force_user_id=…, recovery_task_id=…)` | Record the settings a resumed run needs to keep its original lane. | [src](../../../core/services/visible_run_journal.py#L9) |

## `core/services/visible_run_outcome_state.py`
_Et synligt runs terminale beslutning — og vagten mod en optimistisk standard._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `RunOutcomeState` | `` | Holder beslutningen og beskytter den mod at blive arvet ved et uheld. | [src](../../../core/services/visible_run_outcome_state.py#L45) |
| method | `RunOutcomeState.__init__` | `(self)` | — | [src](../../../core/services/visible_run_outcome_state.py#L50) |
| method | `RunOutcomeState.status` | `(self)` | — | [src](../../../core/services/visible_run_outcome_state.py#L57) |
| method | `RunOutcomeState.error` | `(self)` | — | [src](../../../core/services/visible_run_outcome_state.py#L61) |
| method | `RunOutcomeState.finalized` | `(self)` | Nåede runnet et eksplicit terminalt punkt? | [src](../../../core/services/visible_run_outcome_state.py#L65) |
| method | `RunOutcomeState.is_default` | `(self)` | Står beslutningen stadig på den optimistiske standard? | [src](../../../core/services/visible_run_outcome_state.py#L70) |
| method | `RunOutcomeState.mark` | `(self, status, *, error=…, finalized=…)` | Træf den terminale beslutning. | [src](../../../core/services/visible_run_outcome_state.py#L75) |
| method | `RunOutcomeState.reach_finalization` | `(self)` | Marker at runnet nåede sit done-yield uden at ændre status. | [src](../../../core/services/visible_run_outcome_state.py#L89) |
| method | `RunOutcomeState.set_error` | `(self, error)` | — | [src](../../../core/services/visible_run_outcome_state.py#L93) |
| method | `RunOutcomeState.downgrade_if_abandoned` | `(self, abort_kind=…)` | Nedgradér en aldrig-nået standard til `interrupted`. Returnerer om | [src](../../../core/services/visible_run_outcome_state.py#L98) |
| method | `RunOutcomeState.__repr__` | `(self)` | — | [src](../../../core/services/visible_run_outcome_state.py#L113) |

## `core/services/visible_run_presentation_invariants.py`
_Presentation leak checks, kept separate from visible-run orchestration._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `PresentationInvariantError` | `` | Raised when user-visible text contains internal runtime markers. | [src](../../../core/services/visible_run_presentation_invariants.py#L12) |
| function | `_assert_presentation_invariant` | `(text)` | — | [src](../../../core/services/visible_run_presentation_invariants.py#L47) |

## `core/services/visible_run_recovery_coordinator.py`
_Durable, idempotent settlement for every visible-run segment ending._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `FailureClass` | `` | — | [src](../../../core/services/visible_run_recovery_coordinator.py#L17) |
| class | `RecoverySettlementRequest` | `` | — | [src](../../../core/services/visible_run_recovery_coordinator.py#L27) |
| class | `RecoverySettlement` | `` | — | [src](../../../core/services/visible_run_recovery_coordinator.py#L41) |
| function | `_was_same_recovery` | `(before, *, reason, final_synthesis)` | — | [src](../../../core/services/visible_run_recovery_coordinator.py#L49) |
| function | `settle_segment` | `(request)` | Settle exactly once before stream closure or continuation dispatch. | [src](../../../core/services/visible_run_recovery_coordinator.py#L60) |

## `core/services/visible_run_recovery_dispatcher.py`
_Én ejer af fortsættelsen — en forladt opgave genoptages præcis én gang._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_udskydelses_backoff` | `(tidligere)` | Vent længere for hver gang samtalen var optaget — men aldrig i det uendelige. | [src](../../../core/services/visible_run_recovery_dispatcher.py#L45) |
| function | `_er_runtime_processen` | `()` | Runtime-processen dispatcher ikke. Den må forlige, ikke starte. | [src](../../../core/services/visible_run_recovery_dispatcher.py#L55) |
| function | `_besked_fra` | `(record)` | Den oprindelige anmodning — det er DEN opgaven handler om. | [src](../../../core/services/visible_run_recovery_dispatcher.py#L61) |
| function | `_luk_afloest_raekke` | `(run_id, *, reason)` | Luk den afløste kørsels EGEN række i `visible_runs`. | [src](../../../core/services/visible_run_recovery_dispatcher.py#L71) |
| function | `_samtalen_gik_videre` | `(session_id, efter)` | Er brugeren gået videre, siden den her kørsel døde? | [src](../../../core/services/visible_run_recovery_dispatcher.py#L112) |
| function | `_runnet_har_svaret` | `(run_id)` | Har kørslen SELV allerede svaret Bjørn? | [src](../../../core/services/visible_run_recovery_dispatcher.py#L158) |
| function | `recover_due_once` | `(*, owner=…)` | Tag ÉN forfalden opgave og start dens fortsættelse. | [src](../../../core/services/visible_run_recovery_dispatcher.py#L184) |
| function | `signal_recovery_dispatcher` | `()` | Væk dispatcheren nu — kaldes lige efter en durabel afregning. | [src](../../../core/services/visible_run_recovery_dispatcher.py#L501) |
| function | `_loop` | `()` | — | [src](../../../core/services/visible_run_recovery_dispatcher.py#L506) |
| function | `start_recovery_dispatcher` | `()` | Start dispatcheren. `False` = den kører ikke her (og skal ikke). | [src](../../../core/services/visible_run_recovery_dispatcher.py#L521) |
| function | `stop_recovery_dispatcher` | `()` | Stop uden at starte nyt arbejde. En nedlukning afregner, den dispatcher ikke. | [src](../../../core/services/visible_run_recovery_dispatcher.py#L538) |

## `core/services/visible_run_round_separator.py`
_Legacy wire separator between visible work rounds._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `round_separator_event` | `(run_id)` | — | [src](../../../core/services/visible_run_round_separator.py#L8) |

## `core/services/visible_run_segment_exit.py`
_Afgoer hvad et agentisk segment blev til, og goer det durabelt._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `kaede_nr_eller_loft` | `(session_id, run_id=…)` | Hvor langt er genoptagelses-kaeden naaet for denne koersel? | [src](../../../core/services/visible_run_segment_exit.py#L46) |
| function | `_journalens_kaede` | `(run_id)` | Hvilken OPGAVE koerslen fortsatte, og hvad der vaekkede den. | [src](../../../core/services/visible_run_segment_exit.py#L66) |
| function | `afgoer_segment_udfald` | `(*, run_id, session_id, exit_reason, final_text=…, finish_reason=…, forced_finalize=…, pending_tool_intent=…, truncated=…)` | Skriv segmentets ophoer durabelt og giv dommen tilbage. | [src](../../../core/services/visible_run_segment_exit.py#L97) |

## `core/services/visible_run_segment_settlement.py`
_Ét sted hvor et unormalt segment-ophør bliver durabelt — før noget lukkes._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `failure_class_for` | `(exit_reason)` | Grundens klasse. Ukendt → `RUNTIME`; vi gætter ikke på en udbyder. | [src](../../../core/services/visible_run_segment_settlement.py#L73) |
| class | `SegmentUdfald` | `` | Dommen, den durable post, og hvad kalderen skal sende ud. | [src](../../../core/services/visible_run_segment_settlement.py#L90) |
| function | `settle_user_stop` | `(*, run_id, session_id=…, task_id=…, reason=…)` | Brugeren trykkede stop. Det er endeligt — og skal skrives ned FØRST. | [src](../../../core/services/visible_run_segment_settlement.py#L106) |
| function | `settle_segment_exit` | `(*, run_id, session_id, exit_reason, final_text=…, finish_reason=…, forced_finalize=…, pending_tool_intent=…, explicit_user_cancel=…, waiting_for_user=…, recovery_attempt=…, recovery_limit=…, task_id=…, summary=…, checkpoint_ref=…, generation=…, owner=…, final_synthesis_attempted=…, failure_class=…)` | Gør segmentets ophør durabelt og sig hvad der skal sendes. | [src](../../../core/services/visible_run_segment_settlement.py#L134) |

## `core/services/visible_run_steers.py`
_Keep real mid-flight user steers distinct from runtime turn notices._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `append_real_user_steers` | `(exchanges, steers)` | Læg ægte klient-styringer i HISTORIKKEN — ikke i halen. | [src](../../../core/services/visible_run_steers.py#L12) |
| function | `deliver_steers` | `(exchanges, steers, run_id, round_number)` | Project accepted input once into history and once into the client stream. | [src](../../../core/services/visible_run_steers.py#L43) |
| function | `pending_question` | `(run, rows)` | Only pause on the actual successful tool, never on a text lookalike. | [src](../../../core/services/visible_run_steers.py#L67) |
| function | `wait_for_answer` | `(run, controller, exchanges, round_number)` | Emit heartbeats until one atomic drain, cancellation or deadline. | [src](../../../core/services/visible_run_steers.py#L83) |

## `core/services/visible_run_terminal_recovery.py`
_Resolve whether an agentic run segment completed or needs recovery._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `has_incompletion_evidence` | `(text)` | Explicit unfinished work; absence of a completion keyword is not proof. | [src](../../../core/services/visible_run_terminal_recovery.py#L79) |
| class | `AgenticExitResolution` | `` | — | [src](../../../core/services/visible_run_terminal_recovery.py#L91) |
| function | `resolve_agentic_exit` | `(*, exit_reason, final_text, finish_reason=…, forced_finalize=…, pending_tool_intent=…, recovery_attempt=…, recovery_limit=…)` | — | [src](../../../core/services/visible_run_terminal_recovery.py#L98) |

## `core/services/visible_run_trace.py`
_Sporet gennem én synlig kørsel — og runde-grænserne i den._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `get_last_visible_execution_trace` | `()` | — | [src](../../../core/services/visible_run_trace.py#L73) |
| function | `run_never_reached_model` | `(run_id, assistant_text)` | Sandt når kørslen hverken har et modelkald eller noget modeloutput. | [src](../../../core/services/visible_run_trace.py#L77) |
| function | `_start_visible_execution_trace` | `(run)` | — | [src](../../../core/services/visible_run_trace.py#L101) |
| function | `_update_visible_execution_trace` | `(run, updates)` | — | [src](../../../core/services/visible_run_trace.py#L136) |
| function | `_set_last_visible_execution_trace` | `(trace)` | — | [src](../../../core/services/visible_run_trace.py#L150) |
| function | `_visible_trace_payload` | `(run)` | — | [src](../../../core/services/visible_run_trace.py#L159) |
| function | `_publish_agentic_round_start` | `(*, run_id, round_num)` | Publish runtime.agentic_round_start event and return its event_id. | [src](../../../core/services/visible_run_trace.py#L168) |
| function | `_etiket` | `(vaerktoejer, hensigt, egen=…)` | Indirektion så tråden kan byttes ud i en test uden at røre modellen. | [src](../../../core/services/visible_run_trace.py#L214) |
| function | `_tanke_resume` | `(tanke, hensigt)` | Indirektion så tråden kan testes uden at røre modellen. | [src](../../../core/services/visible_run_trace.py#L220) |
| function | `udsend_runde_etiket` | `(*, run_id, round_num, vaerktoejer, hensigt=…, tanke=…, egen=…)` | Skriv én kort etiket for runden og udsend den. Blokerer ALDRIG. | [src](../../../core/services/visible_run_trace.py#L226) |
| function | `haent_ventende` | `(run_id)` | Tøm køen af færdige etiketter for en kørsel. | [src](../../../core/services/visible_run_trace.py#L300) |
| function | `hoest_etiketter` | `(run_id, tur=…, frist_s=…)` | Hent faerdige runde-etiketter — og laeg dem i turen, saa de GEMMES. | [src](../../../core/services/visible_run_trace.py#L311) |
| function | `ryd_ventende` | `(run_id)` | Smid en kørsels kø OG dens tråd-bogholderi væk. | [src](../../../core/services/visible_run_trace.py#L330) |
| function | `haent_ventende_med_frist` | `(run_id, frist_s)` | Tøm køen — men vent KORT på en etiket der stadig regnes. | [src](../../../core/services/visible_run_trace.py#L340) |

## `core/services/visible_run_trust.py`
_Per-run model-trust evidence, independent of loop control and presentation._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `RunTrustEvidence` | `` | Keep distinct degeneration reasons so one recovery cannot erase another. | [src](../../../core/services/visible_run_trust.py#L5) |
| method | `RunTrustEvidence.__init__` | `(self)` | — | [src](../../../core/services/visible_run_trust.py#L8) |
| method | `RunTrustEvidence.mark` | `(self, reason)` | — | [src](../../../core/services/visible_run_trust.py#L11) |
| method | `RunTrustEvidence.hollow_outcome` | `(self, *, tool_calls)` | A subsequent tool call resolves only the pending hollow-promise nudge. | [src](../../../core/services/visible_run_trust.py#L14) |
| method | `RunTrustEvidence.degenerated` | `(self, status)` | — | [src](../../../core/services/visible_run_trust.py#L19) |
| method | `RunTrustEvidence.record` | `(self, model, *, status)` | Record earned trust using the existing store and owner-pin contract. | [src](../../../core/services/visible_run_trust.py#L22) |

## `core/services/visible_run_types.py`
_Visible-run request identity, shared with the runtime orchestrator._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `VisibleRun` | `` | — | [src](../../../core/services/visible_run_types.py#L8) |

## `core/services/visible_run_wire.py`
_Legacy visible-run SSE encoding, extracted from visible_runs.py._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_sse` | `(event, data)` | — | [src](../../../core/services/visible_run_wire.py#L14) |
| function | `round_complete` | `(run_id, calls)` | Close one executed tool batch without closing the agentic run. | [src](../../../core/services/visible_run_wire.py#L18) |
| function | `round_start` | `(run_id, round_key, index)` | Runtime-ejet fødsel af en runde (se `visible_round_identity`). | [src](../../../core/services/visible_run_wire.py#L33) |
| function | `_flyt_release` | `(source_text, parts, releases)` | ``flade_release`` omregnet til den tekst der faktisk sendes videre, eller ``None`` hvis det ikke kan gøres sikkert. | [src](../../../core/services/visible_run_wire.py#L43) |
| function | `explicit_answer_stream` | `(function)` | Turn the model's marker into one boundary event for every channel. | [src](../../../core/services/visible_run_wire.py#L80) |

## `core/services/visible_runs.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_kald_digest` | `(tool_name, arguments)` | Digesten over kaldet — broens definition, ikke en ny. | [src](../../../core/services/visible_runs.py#L271) |
| function | `_godkendelses_ejer` | `(run)` | Hvem skal kunne svare paa dette kort? | [src](../../../core/services/visible_runs.py#L283) |
| function | `_friske_godkendelser` | `(raa)` | Genopliv KUN kort der stadig er inden for deres levetid. | [src](../../../core/services/visible_runs.py#L300) |
| function | `godkendelser_nu` | `()` | Kortene som de ER paa disken. Disken er sandheden, ikke processens kopi. | [src](../../../core/services/visible_runs.py#L352) |
| function | `saet_godkendelse` | `(approval_id, kort)` | Tilfoej ét kort — uden at overskrive den anden proces' kort. | [src](../../../core/services/visible_runs.py#L373) |
| function | `fjern_godkendelse` | `(approval_id)` | Fjern ét kort og giv det tilbage. `None` = det fandtes ikke. | [src](../../../core/services/visible_runs.py#L384) |
| function | `_publicer_approval_requested` | `(*, approval_id, tool, run_id, session_id, result)` | Haendelse naar et godkendelses-kort BLIVER LAVET. | [src](../../../core/services/visible_runs.py#L396) |
| class | `VisibleRunController` | `` | — | [src](../../../core/services/visible_runs.py#L517) |
| method | `VisibleRunController.attach_stream` | `(self, stream)` | — | [src](../../../core/services/visible_runs.py#L533) |
| method | `VisibleRunController.clear_stream` | `(self)` | — | [src](../../../core/services/visible_runs.py#L536) |
| method | `VisibleRunController.cancel` | `(self)` | — | [src](../../../core/services/visible_runs.py#L539) |
| method | `VisibleRunController.is_cancelled` | `(self)` | — | [src](../../../core/services/visible_runs.py#L546) |
| function | `_thinking_for_round` | `(run, exchanges)` | Tænknings-tilstand for en agentisk FØLGE-runde. | [src](../../../core/services/visible_runs.py#L565) |
| function | `is_visible_run_alive` | `(run_id)` | Den AUTORITATIVE liveness-test — CROSS-PROCES. | [src](../../../core/services/visible_runs.py#L589) |
| function | `_build_visible_input_with_scope` | `(tool_scope, *args, **kwargs)` | Byg post-tool-prompten MED runnets tool-scope sat i denne worker-traad. | [src](../../../core/services/visible_runs.py#L683) |
| function | `_log_round_tool_scope` | `(run_id, round_num, run_scope, tool_defs)` | Log hvilket tool-scope den agentiske runde FAKTISK koerte med. | [src](../../../core/services/visible_runs.py#L708) |
| function | `_no_reply_terminal` | `(results, parts, *, batch_size=…)` | Er denne batch det terminale stilheds-udfald — eller blot et kald? | [src](../../../core/services/visible_runs.py#L739) |
| function | `start_visible_run` | `(message, session_id=…, approval_mode=…, thinking_mode=…, force_user_id=…, tool_scope=…, provider_override=…, model_override=…, local_tool_exec=…, surface=…, recovery_task_id=…, origin=…, consent_text=…)` | Begin a visible run. | [src](../../../core/services/visible_runs.py#L779) |
| function | `__getattr__` | `(name)` | Doven re-eksport af de autonome run-symboler (se note ovenfor). | [src](../../../core/services/visible_runs.py#L1163) |
| function | `_compact_llm_for_run` | `(prompt)` | Call the compact LLM for run-level summarisation (monkeypatchable). | [src](../../../core/services/visible_runs.py#L1172) |
| function | `_handle_compact_command` | `(run)` | /compact: komprimér nu og giv Jarvis en besked at svare paa. | [src](../../../core/services/visible_runs.py#L1178) |
| function | `_stream_visible_run` | `(run, *, force_user_id=…, tool_scope=…, recovery_task_id=…)` | — | [src](../../../core/services/visible_runs.py#L1203) |
| function | `_native_tool_calls_to_capabilities` | `(tool_calls)` | Convert Ollama native tool_calls to capability-plan entries (legacy compat). | [src](../../../core/services/visible_runs.py#L7319) |
| function | `_finalize_second_pass_visible_text` | `(text, *, fallback)` | — | [src](../../../core/services/visible_runs.py#L7396) |
| function | `_bounded_error` | `(error_message, limit=…)` | — | [src](../../../core/services/visible_runs.py#L7516) |
| function | `_parse_tc_args` | `(tc)` | Extract arguments dict from a tool call (handles both string and dict forms). | [src](../../../core/services/visible_runs.py#L7578) |
| function | `_maybe_fallback_for_autonomous` | `(run, exc)` | Task 10-beslutningsseam: skal en fejlet model-stream faldes til poolen? | [src](../../../core/services/visible_runs.py#L7590) |
| function | `_complete_visible_run_from_fallback` | `(run, fallback)` | Terminal completion for et AUTONOMT run hvis model-stream fejlede og blev | [src](../../../core/services/visible_runs.py#L7646) |
| function | `register_visible_run` | `(run)` | — | [src](../../../core/services/visible_runs.py#L7725) |
| function | `get_visible_run_controller` | `(run_id)` | — | [src](../../../core/services/visible_runs.py#L7763) |
| function | `cancel_visible_run` | `(run_id)` | — | [src](../../../core/services/visible_runs.py#L7767) |
| function | `unregister_visible_run` | `(run_id)` | — | [src](../../../core/services/visible_runs.py#L7778) |
| function | `get_active_visible_run` | `()` | — | [src](../../../core/services/visible_runs.py#L7792) |
| function | `get_last_visible_run_outcome` | `()` | — | [src](../../../core/services/visible_runs.py#L7826) |
| function | `get_last_visible_capability_use` | `()` | — | [src](../../../core/services/visible_runs.py#L7830) |
| function | `set_last_visible_capability_use` | `(run, *, capability_id, invocation, capability_arguments=…, argument_source=…)` | — | [src](../../../core/services/visible_runs.py#L7847) |
| function | `_register_consent_from_run` | `(*, preview, full, user_id, session_id, run_id)` | Classify the FULL user message (never the 64-char preview) for consent. | [src](../../../core/services/visible_runs.py#L7897) |
| function | `_forget_cognitive_seen` | `(run_id)` | Frigiv proces-vagten for et run hvis cognitive-arbejdet ikke blev gjort. | [src](../../../core/services/visible_runs.py#L7944) |
| function | `_update_cognitive_systems_async` | `(*, run_id, session_id, model, user_message, assistant_response, outcome_status, user_id=…, full_user_message=…, completion=…)` | Fire-and-forget updates to all cognitive accumulation systems. | [src](../../../core/services/visible_runs.py#L7961) |

## `core/services/visible_runs_approvals.py`
_Pending tool-approval resolution for visible runs._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_er_udloebet` | `(pending)` | Er godkendelsen for gammel til at maatte bruges? Returnerer grunden. | [src](../../../core/services/visible_runs_approvals.py#L32) |
| function | `resolve_pending_approval` | `(approval_id, *, approved, answered_by=…, surface_revision=…)` | Resolve a pending tool approval. | [src](../../../core/services/visible_runs_approvals.py#L62) |

## `core/services/visible_runs_capabilities.py`
_Workspace-capability planning + execution for visible runs._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_extract_capability_plan` | `(text)` | — | [src](../../../core/services/visible_runs_capabilities.py#L35) |
| function | `_execute_visible_capability_entries` | `(run, *, all_capabilities)` | — | [src](../../../core/services/visible_runs_capabilities.py#L135) |
| function | `_planned_visible_capability_steps` | `(run, *, all_capabilities, step_offset)` | — | [src](../../../core/services/visible_runs_capabilities.py#L344) |
| function | `_visible_capability_step_description` | `(*, capability_id, target_path, command_text)` | — | [src](../../../core/services/visible_runs_capabilities.py#L384) |
| function | `_is_known_workspace_capability` | `(capability_id)` | — | [src](../../../core/services/visible_runs_capabilities.py#L405) |
| function | `_resolve_visible_capability_target_path` | `(*, capability_id, capability_arguments, user_message)` | — | [src](../../../core/services/visible_runs_capabilities.py#L414) |
| function | `_extract_external_target_path_from_user_message` | `(user_message)` | — | [src](../../../core/services/visible_runs_capabilities.py#L440) |
| function | `_resolve_visible_capability_command_text` | `(*, capability_id, capability_arguments, user_message)` | — | [src](../../../core/services/visible_runs_capabilities.py#L449) |
| function | `_merge_argument_sources` | `(*sources)` | — | [src](../../../core/services/visible_runs_capabilities.py#L475) |
| function | `_extract_exec_command_from_user_message` | `(user_message)` | — | [src](../../../core/services/visible_runs_capabilities.py#L486) |
| function | `_capability_visible_text` | `(*, capability_id, invocation)` | — | [src](../../../core/services/visible_runs_capabilities.py#L504) |
| function | `_workspace_search_visible_text` | `(*, capability_id, execution_mode, result)` | — | [src](../../../core/services/visible_runs_capabilities.py#L532) |

## `core/services/visible_runs_cognitive.py`
_Per-turn cognitive/candidate tracking-pipeline for visible runs._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_run_visible_cadence_updates` | `(*, run_id, session_id, user_message, assistant_response, outcome_status, user_mood)` | Run post-turn cadence producers without letting them block finalization. | [src](../../../core/services/visible_runs_cognitive.py#L25) |
| function | `_legacy_regex_detectors_enabled` | `()` | Er de gamle ordmønster-detektorer stadig tændt? (default: nej) | [src](../../../core/services/visible_runs_cognitive.py#L58) |
| function | `_track_step_failed` | `()` | En tracker i _track_runtime_candidates fejlede. | [src](../../../core/services/visible_runs_cognitive.py#L73) |
| function | `_track_runtime_candidates` | `(run, assistant_text)` | — | [src](../../../core/services/visible_runs_cognitive.py#L99) |

## `core/services/visible_runs_error_messaging.py`
_User-facing error messages for visible runs (Jarvis voice)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `friendly_provider_error_message` | `(exc)` | Return a Jarvis-voice Danish message for a visible-model exception. | [src](../../../core/services/visible_runs_error_messaging.py#L15) |

## `core/services/visible_runs_learning_signals.py`
_Post-run learning signals for a visible run (extracted from visible_runs.py,_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `er_brugerafbrydelse` | `(fejl)` | True hvis fejlteksten beskriver en afbrydelse frem for en fejl. | [src](../../../core/services/visible_runs_learning_signals.py#L29) |
| function | `tool_names` | `(collected_native_tool_calls)` | Names of the native tool calls in order (objects or OpenAI-style dicts). | [src](../../../core/services/visible_runs_learning_signals.py#L35) |
| function | `record_visible_run_learning_signals` | `(*, run_ref, collected_native_tool_calls, outcome_status, outcome_error, followup_text, output_tokens)` | — | [src](../../../core/services/visible_runs_learning_signals.py#L53) |

## `core/services/visible_runs_memory.py`
_Memory/continuity post-processing for visible runs._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_arvet_opgave` | `(run_id)` | Opgavens id fra posten der fortsættes — ikke samtalens nyeste. | [src](../../../core/services/visible_runs_memory.py#L24) |
| function | `_recent_internal_tool_context` | `(session_id, *, limit=…)` | — | [src](../../../core/services/visible_runs_memory.py#L51) |
| function | `_attention_fra_aktive_goals` | `()` | Fokus-feltet til kapslen — med forskellen paa «maalt tomt» og «ikke maalt». | [src](../../../core/services/visible_runs_memory.py#L77) |
| function | `_goals_fra_aktive_maal` | `()` | Goals-sektionen til kapslen — maalt, ikke arvet. | [src](../../../core/services/visible_runs_memory.py#L117) |
| function | `_open_thread_fra_registry` | `()` | ``open_thread`` til kapslen — fra den LEVENDE traad-registry. | [src](../../../core/services/visible_runs_memory.py#L161) |
| function | `_relation_fra_turen` | `(run)` | ``last_interaction_type`` til kapslen — fra den FLADE turen kom fra. | [src](../../../core/services/visible_runs_memory.py#L193) |
| function | `_somatic_fra_sansearkivet` | `()` | Somatic-sektionen til kapslen — fra det der faktisk er sanset. | [src](../../../core/services/visible_runs_memory.py#L211) |
| function | `_run_memory_postprocess` | `(run, assistant_text)` | — | [src](../../../core/services/visible_runs_memory.py#L250) |
| function | `_maybe_trigger_continuation` | `(run, assistant_text)` | If Jarvis stopped mid-task, trigger an autonomous-run | [src](../../../core/services/visible_runs_memory.py#L503) |
| function | `_record_promise_from_run` | `(run, assistant_text)` | Bjørn-gate (16. jun 2026), udkoblet fra continuation (rodårsag 3, | [src](../../../core/services/visible_runs_memory.py#L635) |

## `core/services/visible_runs_outcomes.py`
_Persistence + terminal outcome for visible runs (fail/cancel forbliver i main)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_normaliser_tekstblokke` | `(blocks)` | Samme blokstruktur-rettelse på tekstblokkene som på `content`. | [src](../../../core/services/visible_runs_outcomes.py#L39) |
| function | `_med_udgivne_filer` | `(blocks, run)` | Laeg turens udgivne filer paa deres plads i blok-arrayet. | [src](../../../core/services/visible_runs_outcomes.py#L59) |
| function | `_levering_daekker_synlig_session` | `(destination, session_id)` | Sand hvis ``notify_user``-leveringen ``destination`` gør kørslens afslutningstekst overflødig i dens egen session. | [src](../../../core/services/visible_runs_outcomes.py#L87) |
| function | `_persist_session_assistant_message` | `(run, text, *, reasoning_content=…, blocks=…)` | — | [src](../../../core/services/visible_runs_outcomes.py#L106) |
| function | `run_er_terminal` | `(run_id)` | Er runnet slut? ``None`` = kunne ikke afgoeres. | [src](../../../core/services/visible_runs_outcomes.py#L457) |
| function | `_append_chat_message_with_retry` | `(*, session_id, role, content, reasoning_content=…, content_json=…, tool_name=…, tool_arguments=…, full_content=…, run_id=…, _backoffs=…)` | H5 persist-retry (spec §11.2 P5): persistering må ALDRIG tabes tavst pga. | [src](../../../core/services/visible_runs_outcomes.py#L498) |
| function | `_survival_or_fallback` | `()` | OVERLEVELSES-STEMMEN (Bjørn 3. jul): når modellen svigter, lad Jarvis TALE fra | [src](../../../core/services/visible_runs_outcomes.py#L555) |
| function | `_session_last_role` | `(session_id)` | Sidste persisterede besked-rolle for en session (idempotens for invarianten). | [src](../../../core/services/visible_runs_outcomes.py#L569) |
| function | `_guarantee_visible_outcome` | `(run)` | LIVSCYKLUS-INVARIANT (Bjørn 29. jun, #1): en completed INTERAKTIV run må ALDRIG | [src](../../../core/services/visible_runs_outcomes.py#L584) |
| function | `_stemple_afslutning_synkront` | `(run_id, *, status, finished_at, error=…)` | Skriv ``finished_at`` + ``status`` SYNKRONT — luk race-vinduet mod sweepen. | [src](../../../core/services/visible_runs_outcomes.py#L605) |
| function | `_claim_post_run` | `(run_id)` | Afgør atomisk om denne kørsel allerede har fået sin post-run-kæde. | [src](../../../core/services/visible_runs_outcomes.py#L677) |
| function | `_post_run_owner` | `()` | Denne proces' identitet til lease-ejerskab — ``<pid>:<starttid>``. | [src](../../../core/services/visible_runs_outcomes.py#L717) |
| function | `resume_post_run_chain` | `(run_id)` | Genoptag en afbrudt post-run-kæde for ét run — H3, 7/12-2026. | [src](../../../core/services/visible_runs_outcomes.py#L736) |
| function | `sweep_post_run_stages` | `(limit=…)` | Find og genoptag forældreløse post-run-stages — H3, 7/12-2026. | [src](../../../core/services/visible_runs_outcomes.py#L865) |
| function | `set_last_visible_run_outcome` | `(run, *, status, error=…, text_preview=…)` | — | [src](../../../core/services/visible_runs_outcomes.py#L936) |
| function | `_sikr_profil_kolonner` | `(conn)` | Doven migration — samme moenster som `kind` paa chat_sessions. | [src](../../../core/services/visible_runs_outcomes.py#L1025) |
| function | `_profil_for_raekken` | `(run)` | (navn, hash, skema-version) for koerslen. Selv-sikker. | [src](../../../core/services/visible_runs_outcomes.py#L1046) |
| function | `visible_run_findes` | `(run_id)` | Findes ``run_id`` som en reel række i ``visible_runs``? | [src](../../../core/services/visible_runs_outcomes.py#L1060) |
| function | `stamp_visible_run_interrupted` | `(run_id, *, reason=…)` | Stempl en ``running``-række som ``interrupted`` — kun hvis den stadig kører. | [src](../../../core/services/visible_runs_outcomes.py#L1081) |
| function | `stamp_visible_run_superseded` | `(run_id, *, reason=…)` | Luk en afløst række hvis genoptagelse skete under et andet run_id. | [src](../../../core/services/visible_runs_outcomes.py#L1173) |

