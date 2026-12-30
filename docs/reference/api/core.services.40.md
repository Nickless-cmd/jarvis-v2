# `core.services.40` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `core/services/visible_inner_life.py`
_Visible-lane inner-life section — gives the entity its voice in the prompt._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_surface_line` | `(name, d)` | — | [src](../../../core/services/visible_inner_life.py#L59) |
| function | `_build_active_surfaces` | `(limit=…)` | — | [src](../../../core/services/visible_inner_life.py#L79) |
| function | `_run_with_timeout` | `(fn, timeout)` | Run fn in a daemon thread; return [] if it exceeds timeout. | [src](../../../core/services/visible_inner_life.py#L95) |
| function | `_mood_line` | `()` | — | [src](../../../core/services/visible_inner_life.py#L114) |
| function | `_somatic_line` | `()` | — | [src](../../../core/services/visible_inner_life.py#L126) |
| function | `_hardware_body_line` | `()` | Den FYSISKE krop — Jarvis mærker sin egen CPU/temp/disk (rådets #1). Kompakt | [src](../../../core/services/visible_inner_life.py#L151) |
| function | `_pulse_line` | `()` | Heartbeat pulse — a somatic sense of the system's own rhythm. | [src](../../../core/services/visible_inner_life.py#L199) |
| function | `_mc_whisper_line` | `()` | Background noise from Mission Control — only anomalies and incidents that | [src](../../../core/services/visible_inner_life.py#L244) |
| function | `_file_awareness_line` | `()` | Proprioception: I feel when someone touches my files. Returns a compact | [src](../../../core/services/visible_inner_life.py#L288) |
| function | `_governance_line` | `()` | Somatic reaction to governance flag changes. When someone flips a flag | [src](../../../core/services/visible_inner_life.py#L313) |
| function | `_latest_user_message_text` | `()` | — | [src](../../../core/services/visible_inner_life.py#L340) |
| function | `_recall_hints_line` | `()` | No global latest-session recall: this surface has no safe current query. | [src](../../../core/services/visible_inner_life.py#L356) |
| function | `_continuity_line` | `(*, require_explicit_user=…)` | Boot continuity — 'I recognize myself' proprioception. | [src](../../../core/services/visible_inner_life.py#L361) |
| function | `_visible_continuity_line` | `()` | — | [src](../../../core/services/visible_inner_life.py#L428) |
| function | `_room_line` | `()` | The room around him, from Sansernes Arkiv (latest visual memory). He asked | [src](../../../core/services/visible_inner_life.py#L432) |
| function | `_emotional_line` | `()` | Proprioception: han mærker sine egne følelses-akkorder (emergente kvaliteter | [src](../../../core/services/visible_inner_life.py#L448) |
| function | `_self_narrative_line` | `()` | Han mærker sin egen selv-narrativ — ikke bare 'lys → agens', men det | [src](../../../core/services/visible_inner_life.py#L493) |
| function | `_memory_resurfacing_line` | `()` | Han mærker at gammel hukommelse er kommet tilbage til overfladen. | [src](../../../core/services/visible_inner_life.py#L545) |
| function | `build_resurfaced_memory_section` | `()` | Et genfundet minde som KONTEKST — ikke som en replik. | [src](../../../core/services/visible_inner_life.py#L587) |
| function | `_longing_line` | `()` | Han mærker sin længsel efter kontakt når den er reelt til stede. Kilde: | [src](../../../core/services/visible_inner_life.py#L637) |
| function | `_identity_drift_line` | `()` | Han mærker et skift i sin egen identitet når en kerne-fil reelt driver. | [src](../../../core/services/visible_inner_life.py#L665) |
| function | `_experiment_line` | `()` | Lag 5 — han mærker sine egne kognitive eksperimenter når de bærer noget | [src](../../../core/services/visible_inner_life.py#L713) |
| function | `_appraisal_field` | `(appraisal, field)` | Pluk ét evidence-felt ud af en finitude-appraisal (evidence=[{field,value}]). | [src](../../../core/services/visible_inner_life.py#L741) |
| function | `_finitude_line` | `()` | Lag 8 — han mærker sin egen forgængelighed: runtime-alder i dage + | [src](../../../core/services/visible_inner_life.py#L751) |
| function | `_fam_da` | `(name)` | — | [src](../../../core/services/visible_inner_life.py#L799) |
| function | `_surprise_line` | `()` | Lag 8 — han mærker sine egne overraskelser: overgange sekvens-modellen | [src](../../../core/services/visible_inner_life.py#L804) |
| function | `_truncate_clean` | `(text, cap)` | Trunkér på en SÆTNINGS- eller ord-grænse i stedet for en hård char-slice | [src](../../../core/services/visible_inner_life.py#L833) |
| function | `_is_provider_error` | `(text)` | Er dette en regning fra en udbyder i stedet for en tanke? | [src](../../../core/services/visible_inner_life.py#L895) |
| function | `_is_instruction_echo` | `(text)` | Er dette opgaven i stedet for svaret? | [src](../../../core/services/visible_inner_life.py#L915) |
| function | `_voice_as_prose` | `(text)` | Stemme-feltet SKAL være prosa, ikke rå JSON (Jarvis-spec 2026-06-23): produceren | [src](../../../core/services/visible_inner_life.py#L921) |
| function | `_voice_line` | `()` | Latest protected inner voice. The producer currently emits degraded | [src](../../../core/services/visible_inner_life.py#L958) |
| function | `_world_model_line` | `()` | — | [src](../../../core/services/visible_inner_life.py#L996) |
| function | `_arm_for` | `(run_id)` | Beregnet arm — UDEN logning. Logning sker i ``_record_exposure``. | [src](../../../core/services/visible_inner_life.py#L1037) |
| function | `opposition_arm` | `(run_id)` | Armen for en koersel. Bagudkompatibel indgang — logger intet. | [src](../../../core/services/visible_inner_life.py#L1057) |
| function | `_record_exposure` | `(run_id, arm, meta, *, requested)` | Log at indsigelsen BAD om plads — ikke at den fik den. | [src](../../../core/services/visible_inner_life.py#L1069) |
| function | `_opposition_snapshot` | `()` | Indsigelsens linje OG dens ophav — uden arm-gate. | [src](../../../core/services/visible_inner_life.py#L1143) |
| function | `_opposition_line_text` | `()` | Indsigelsens tekst — uden arm-gate. Se ``build_opposition_line``. | [src](../../../core/services/visible_inner_life.py#L1185) |
| function | `confirm_opposition_exposure` | `(included)` | Bekraeft om indsigelsen faktisk stod i den FAERDIGE prompt. | [src](../../../core/services/visible_inner_life.py#L1190) |
| function | `build_opposition_line` | `()` | Indsigelsen som prompt-linje — eller None i kontrol-armen. | [src](../../../core/services/visible_inner_life.py#L1225) |
| function | `build_somatic_snapshot` | `()` | Cheap somatic/inner-life lines for OWNER observation (the ``feel`` command | [src](../../../core/services/visible_inner_life.py#L1260) |
| function | `build_inner_life_section` | `()` | Compose the structured [INDRE LIV] block, or None if nothing is live. | [src](../../../core/services/visible_inner_life.py#L1280) |

## `core/services/visible_lifecycle_stream.py`
_Project runtime lifecycle and content roles onto every visible SSE channel._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `work_content_stream` | `(function)` | Classify work output incrementally; only runtime commitment permits delivery. | [src](../../../core/services/visible_lifecycle_stream.py#L11) |

## `core/services/visible_member_prompt.py`
_Bounded visible prompt for a member's own chat session._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_iso_dt` | `(value)` | ISO-tidsstempel fra chat_messages → aware datetime. None = ukendt. | [src](../../../core/services/visible_member_prompt.py#L21) |
| function | `_canonical_member_user` | `(user_id)` | Kanonisk ``users.user_id`` → bruger fra SQLite. | [src](../../../core/services/visible_member_prompt.py#L33) |
| function | `build_member_prompt` | `(*, user_id, session_id, user_message=…)` | — | [src](../../../core/services/visible_member_prompt.py#L66) |

## `core/services/visible_memory_grounding.py`
_Bounded, current-source grounding for explicit memory questions._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `needs_memory_grounding` | `(message)` | Return true only when the user is clearly invoking remembered context. | [src](../../../core/services/visible_memory_grounding.py#L47) |
| function | `_search_current_workspace` | `(query, *, limit)` | — | [src](../../../core/services/visible_memory_grounding.py#L57) |
| function | `_bounded_search` | `(query, *, limit, timeout_s, search_fn)` | Run the potentially embedding-backed lookup without stalling chat. | [src](../../../core/services/visible_memory_grounding.py#L63) |
| function | `_clip` | `(value, limit)` | — | [src](../../../core/services/visible_memory_grounding.py#L91) |
| function | `ground_memory_question` | `(message, *, limit=…, timeout_s=…, search_fn=…)` | Append bounded current-workspace evidence to an explicit memory query. | [src](../../../core/services/visible_memory_grounding.py#L96) |

## `core/services/visible_model.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_model_is_deepseek_pro_tier` | `(model)` | True hvis modellen er den dyre deepseek-pro/reasoner-pro-tier. | [src](../../../core/services/visible_model.py#L102) |
| function | `_turn_is_owner_scoped` | `()` | Er den aktuelle tur owner-scoped (Bjørn)? Self-safe → False ved fejl. | [src](../../../core/services/visible_model.py#L114) |
| function | `gate_visible_model_tier` | `(provider, model, *, is_owner=…)` | WS5-gate: nedgradér deepseek-v4-pro → v4-flash medmindre (a) kill-switch- | [src](../../../core/services/visible_model.py#L125) |
| function | `_configured_provider_models` | `(provider)` | — | [src](../../../core/services/visible_model.py#L155) |
| function | `available_provider_models` | `(*, provider, auth_profile=…)` | — | [src](../../../core/services/visible_model.py#L177) |
| function | `_stempl_afsendt_inbox` | `(message, session_id)` | Koerer lige foer selve modelkaldet: stempl de indbakkeposter der stod i den prompt der nu sendes. | [src](../../../core/services/visible_model.py#L269) |
| function | `execute_visible_model` | `(*, message, provider, model, session_id=…, thinking_mode=…)` | — | [src](../../../core/services/visible_model.py#L278) |
| function | `stream_visible_model` | `(*, message, provider, model, session_id=…, controller=…, thinking_mode=…)` | Fælles søm for alle udbydere (Continuity-v1 §5 + §9). | [src](../../../core/services/visible_model.py#L344) |
| function | `_confirm_wakeup_for_attempt` | `(attempt, done, session_id)` | Kvittér for det manifest forsøgets assembly bar — men kun hvis adapteren SÅ | [src](../../../core/services/visible_model.py#L386) |
| function | `_stream_visible_model_routed` | `(*, message, provider, model, session_id=…, controller=…, thinking_mode=…)` | — | [src](../../../core/services/visible_model.py#L421) |
| function | `available_ollama_models_for_visible_target` | `()` | — | [src](../../../core/services/visible_model.py#L498) |
| function | `_build_visible_input` | `(message, *, session_id, provider=…, model=…, caller_phase=…)` | — | [src](../../../core/services/visible_model.py#L554) |
| function | `_giv_modellen_oejne` | `(messages, *, session_id, model)` | Sæt billed-blokke på den sidste user-besked. Self-safe: fejl → uændret. | [src](../../../core/services/visible_model.py#L655) |
| function | `_build_visible_chat_messages_for_github` | `(message, *, session_id, provider=…, model=…)` | Build OpenAI chat-completions messages for the visible lane. | [src](../../../core/services/visible_model.py#L688) |
| function | `_split_dynamic_tail` | `(instruction)` | Separate volatile runtime instructions without changing their role. | [src](../../../core/services/visible_model.py#L788) |
| function | `_is_current_user_turn` | `(message, current_text)` | Match the persisted current turn, not merely any user-role runtime item. | [src](../../../core/services/visible_model.py#L802) |
| function | `_insert_system_tail_before_current_user` | `(messages, tail)` | Keep volatile prompt sections cache-late while preserving system attribution. | [src](../../../core/services/visible_model.py#L821) |
| function | `_insert_typed_system_tail_before_current_user` | `(items, tail)` | — | [src](../../../core/services/visible_model.py#L834) |
| function | `_visible_system_instruction_for_provider` | `(*, provider, model, user_message, session_id)` | — | [src](../../../core/services/visible_model.py#L848) |
| function | `_member_context_user_id` | `()` | Known non-owner (or unknown nonempty id): never use the owner prompt. | [src](../../../core/services/visible_model.py#L858) |
| function | `_canonical_user_role` | `(uid)` | Rollen for et kanonisk ``users.user_id`` — "" naar den ikke kan bevises. | [src](../../../core/services/visible_model.py#L876) |
| function | `_is_canonical_owner_id` | `(uid)` | Er ``uid`` ejerens KANONISKE bruger-id (``users.user_id``) og ikke et Discord-id? | [src](../../../core/services/visible_model.py#L898) |
| function | `_build_visible_prompt_assembly` | `(*, provider, model, user_message, session_id, caller_phase=…)` | Return the full PromptAssembly (including structured transcript). | [src](../../../core/services/visible_model.py#L917) |

## `core/services/visible_model_adapters.py`
_Per-provider visible-lane adapters + auth/probe/readiness helpers._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_vm` | `()` | Return the ``visible_model`` facade module. | [src](../../../core/services/visible_model_adapters.py#L88) |
| function | `_normalize_github_models_model_id` | `(model)` | — | [src](../../../core/services/visible_model_adapters.py#L105) |
| function | `_github_model_matches_requested` | `(*, requested, candidate)` | — | [src](../../../core/services/visible_model_adapters.py#L118) |
| function | `_probe_github_copilot_model` | `(*, profile, model)` | — | [src](../../../core/services/visible_model_adapters.py#L138) |
| function | `_ensure_github_copilot_model_available` | `(*, profile, model)` | — | [src](../../../core/services/visible_model_adapters.py#L174) |
| function | `_set_github_visible_cooldown` | `(profile, ttl_minutes=…)` | — | [src](../../../core/services/visible_model_adapters.py#L196) |
| function | `_is_github_visible_cooled_down` | `(profile)` | — | [src](../../../core/services/visible_model_adapters.py#L207) |
| function | `_get_github_visible_cooldown_status` | `(profile)` | — | [src](../../../core/services/visible_model_adapters.py#L218) |
| function | `_stream_openai_compatible_model` | `(*, provider, model, message, session_id=…, controller=…, thinking_mode=…)` | Native SSE streaming for openai-compat providers (deepseek, groq, ...). | [src](../../../core/services/visible_model_adapters.py#L242) |
| function | `_run_openai_compatible_visible` | `(*, provider, model, message, session_id, extra_body=…)` | Shared entry point for openai-compat visible providers. | [src](../../../core/services/visible_model_adapters.py#L607) |
| function | `visible_execution_readiness` | `()` | — | [src](../../../core/services/visible_model_adapters.py#L730) |
| function | `_execute_phase1_model` | `(*, message, provider, model)` | — | [src](../../../core/services/visible_model_adapters.py#L888) |
| function | `_execute_openai_model` | `(*, message, model, session_id=…)` | — | [src](../../../core/services/visible_model_adapters.py#L905) |
| function | `_stream_openai_codex_model` | `(*, message, model, session_id=…, controller=…)` | Real token-by-token streaming for the openai-codex provider. | [src](../../../core/services/visible_model_adapters.py#L933) |
| function | `_execute_openai_codex_model` | `(*, message, model, session_id=…)` | — | [src](../../../core/services/visible_model_adapters.py#L1041) |
| function | `_build_openai_codex_visible_prompt` | `(*, message, model, session_id)` | — | [src](../../../core/services/visible_model_adapters.py#L1073) |
| function | `_execute_github_copilot_visible_model` | `(*, message, model, session_id=…)` | — | [src](../../../core/services/visible_model_adapters.py#L1091) |
| function | `_stream_openai_model` | `(*, message, model, session_id=…, controller=…)` | — | [src](../../../core/services/visible_model_adapters.py#L1178) |
| function | `_stream_github_copilot_model` | `(*, message, model, session_id=…, controller=…)` | — | [src](../../../core/services/visible_model_adapters.py#L1263) |
| function | `_load_openai_api_key` | `()` | — | [src](../../../core/services/visible_model_adapters.py#L1378) |
| function | `_load_openai_api_key_for_profile` | `(profile)` | — | [src](../../../core/services/visible_model_adapters.py#L1386) |
| function | `_resolve_openai_profile` | `()` | — | [src](../../../core/services/visible_model_adapters.py#L1396) |
| function | `_openai_profile_status` | `(profile)` | — | [src](../../../core/services/visible_model_adapters.py#L1414) |
| function | `_provider_profile_status` | `(*, provider, profile)` | — | [src](../../../core/services/visible_model_adapters.py#L1432) |
| function | `_provider_router_config` | `(*, provider)` | — | [src](../../../core/services/visible_model_adapters.py#L1448) |
| function | `_post_openai_responses` | `(*, payload, api_key, base_url=…)` | — | [src](../../../core/services/visible_model_adapters.py#L1458) |
| function | `_probe_openai_model` | `(*, profile, model)` | — | [src](../../../core/services/visible_model_adapters.py#L1475) |
| function | `_extract_output_text` | `(data)` | — | [src](../../../core/services/visible_model_adapters.py#L1546) |

## `core/services/visible_model_fence_seam.py`
_Bounded seam connecting visible_model / turens_vaerktoejer to routine_visible_fence._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `assert_request_allowed` | `(*, session_id=…)` | Validate the live routine fence immediately before an actual provider request. | [src](../../../core/services/visible_model_fence_seam.py#L19) |
| function | `has_active_routine_fence` | `(*, session_id=…)` | Return True iff the current trusted run is routine-fenced; raises if invalid. | [src](../../../core/services/visible_model_fence_seam.py#L24) |
| function | `filter_returned_tools` | `(definitions, *, session_id=…)` | Validate live routine fence (raising RoutineFenceDenied if invalid), then intersect. | [src](../../../core/services/visible_model_fence_seam.py#L32) |
| function | `active_routine_tools_payload` | `(*, session_id=…)` | Rutinens eget værktøjsskema når en aktiv rutine-fence bærer sessionen. | [src](../../../core/services/visible_model_fence_seam.py#L40) |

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
| class | `ToolRounds` | `` | Bind live observations to the round that announced each call. | [src](../../../core/services/visible_round_identity.py#L44) |
| method | `ToolRounds.__init__` | `(self)` | — | [src](../../../core/services/visible_round_identity.py#L47) |
| method | `ToolRounds.announce` | `(self, tool_id, key)` | A replay in the same round must not create another block. | [src](../../../core/services/visible_round_identity.py#L52) |
| method | `ToolRounds.finish` | `(self, tool_id, payload, current)` | Resolve a late result or a result-only call and report whether it has a block. | [src](../../../core/services/visible_round_identity.py#L60) |
| method | `ToolRounds.pending` | `(self, tool_id, key)` | Only a live, announced block can be closed by a denial. | [src](../../../core/services/visible_round_identity.py#L74) |
| method | `ToolRounds.key` | `(self, tool_id, payload, fallback=…)` | Keep explicit round keys on late events. Legacy events follow the announcement. | [src](../../../core/services/visible_round_identity.py#L78) |
| method | `ToolRounds.stamp` | `(self, tool_id, payload, fallback=…)` | Add round identity when known and keep legacy events otherwise unchanged. | [src](../../../core/services/visible_round_identity.py#L85) |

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
| function | `_svar_tekst` | `(run_id, session_id)` | Teksten på det svar runnet skrev, eller "" når den ikke kan slås op. | [src](../../../core/services/visible_run_recovery_dispatcher.py#L184) |
| function | `_laes_svar_tekst` | `(run_id, session_id)` | En tekst der afgør om runnet svarede: et rigtigt svar hvis ét findes. | [src](../../../core/services/visible_run_recovery_dispatcher.py#L198) |
| function | `recover_due_once` | `(*, owner=…)` | Tag ÉN forfalden opgave og start dens fortsættelse. | [src](../../../core/services/visible_run_recovery_dispatcher.py#L225) |
| function | `signal_recovery_dispatcher` | `()` | Væk dispatcheren nu — kaldes lige efter en durabel afregning. | [src](../../../core/services/visible_run_recovery_dispatcher.py#L544) |
| function | `_loop` | `()` | — | [src](../../../core/services/visible_run_recovery_dispatcher.py#L549) |
| function | `start_recovery_dispatcher` | `()` | Start dispatcheren. `False` = den kører ikke her (og skal ikke). | [src](../../../core/services/visible_run_recovery_dispatcher.py#L564) |
| function | `stop_recovery_dispatcher` | `()` | Stop uden at starte nyt arbejde. En nedlukning afregner, den dispatcher ikke. | [src](../../../core/services/visible_run_recovery_dispatcher.py#L581) |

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
| function | `haent_ventende` | `(run_id)` | Tøm køen af færdige etiketter for en kørsel. | [src](../../../core/services/visible_run_trace.py#L303) |
| function | `hoest_etiketter` | `(run_id, tur=…, frist_s=…)` | Hent faerdige runde-etiketter — og laeg dem i turen, saa de GEMMES. | [src](../../../core/services/visible_run_trace.py#L314) |
| function | `ryd_ventende` | `(run_id)` | Smid en kørsels kø OG dens tråd-bogholderi væk. | [src](../../../core/services/visible_run_trace.py#L333) |
| function | `haent_ventende_med_frist` | `(run_id, frist_s)` | Tøm køen — men vent KORT på en etiket der stadig regnes. | [src](../../../core/services/visible_run_trace.py#L343) |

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
| function | `_kald_digest` | `(tool_name, arguments)` | Digesten over kaldet — broens definition, ikke en ny. | [src](../../../core/services/visible_runs.py#L272) |
| function | `_godkendelses_ejer` | `(run)` | Hvem skal kunne svare paa dette kort? | [src](../../../core/services/visible_runs.py#L284) |
| function | `_friske_godkendelser` | `(raa)` | Genopliv KUN kort der stadig er inden for deres levetid. | [src](../../../core/services/visible_runs.py#L301) |
| function | `godkendelser_nu` | `()` | Kortene som de ER paa disken. Disken er sandheden, ikke processens kopi. | [src](../../../core/services/visible_runs.py#L353) |
| function | `saet_godkendelse` | `(approval_id, kort)` | Tilfoej ét kort — uden at overskrive den anden proces' kort. | [src](../../../core/services/visible_runs.py#L374) |
| function | `fjern_godkendelse` | `(approval_id)` | Fjern ét kort og giv det tilbage. `None` = det fandtes ikke. | [src](../../../core/services/visible_runs.py#L385) |
| function | `_publicer_approval_requested` | `(*, approval_id, tool, run_id, session_id, result)` | Haendelse naar et godkendelses-kort BLIVER LAVET. | [src](../../../core/services/visible_runs.py#L397) |
| class | `VisibleRunController` | `` | — | [src](../../../core/services/visible_runs.py#L518) |
| method | `VisibleRunController.attach_stream` | `(self, stream)` | — | [src](../../../core/services/visible_runs.py#L534) |
| method | `VisibleRunController.clear_stream` | `(self)` | — | [src](../../../core/services/visible_runs.py#L537) |
| method | `VisibleRunController.cancel` | `(self)` | — | [src](../../../core/services/visible_runs.py#L540) |
| method | `VisibleRunController.is_cancelled` | `(self)` | — | [src](../../../core/services/visible_runs.py#L547) |
| function | `_thinking_for_round` | `(run, exchanges)` | Tænknings-tilstand for en agentisk FØLGE-runde. | [src](../../../core/services/visible_runs.py#L566) |
| function | `is_visible_run_alive` | `(run_id)` | Den AUTORITATIVE liveness-test — CROSS-PROCES. | [src](../../../core/services/visible_runs.py#L590) |
| function | `_build_visible_input_with_scope` | `(tool_scope, *args, **kwargs)` | Byg post-tool-prompten MED runnets tool-scope sat i denne worker-traad. | [src](../../../core/services/visible_runs.py#L684) |
| function | `_log_round_tool_scope` | `(run_id, round_num, run_scope, tool_defs)` | Log hvilket tool-scope den agentiske runde FAKTISK koerte med. | [src](../../../core/services/visible_runs.py#L709) |
| function | `_no_reply_terminal` | `(results, parts, *, batch_size=…)` | Er denne batch det terminale stilheds-udfald — eller blot et kald? | [src](../../../core/services/visible_runs.py#L740) |
| function | `start_visible_run` | `(message, session_id=…, approval_mode=…, thinking_mode=…, force_user_id=…, tool_scope=…, provider_override=…, model_override=…, local_tool_exec=…, surface=…, recovery_task_id=…, origin=…, consent_text=…)` | Begin a visible run. | [src](../../../core/services/visible_runs.py#L780) |
| function | `__getattr__` | `(name)` | Doven re-eksport af de autonome run-symboler (se note ovenfor). | [src](../../../core/services/visible_runs.py#L1164) |
| function | `_compact_llm_for_run` | `(prompt)` | Call the compact LLM for run-level summarisation (monkeypatchable). | [src](../../../core/services/visible_runs.py#L1173) |
| function | `_handle_compact_command` | `(run)` | /compact: komprimér nu og giv Jarvis en besked at svare paa. | [src](../../../core/services/visible_runs.py#L1179) |
| function | `_stream_visible_run` | `(run, *, force_user_id=…, tool_scope=…, recovery_task_id=…)` | — | [src](../../../core/services/visible_runs.py#L1204) |
| function | `_native_tool_calls_to_capabilities` | `(tool_calls)` | Convert Ollama native tool_calls to capability-plan entries (legacy compat). | [src](../../../core/services/visible_runs.py#L7310) |
| function | `_finalize_second_pass_visible_text` | `(text, *, fallback)` | — | [src](../../../core/services/visible_runs.py#L7387) |
| function | `_bounded_error` | `(error_message, limit=…)` | — | [src](../../../core/services/visible_runs.py#L7507) |
| function | `_parse_tc_args` | `(tc)` | Extract arguments dict from a tool call (handles both string and dict forms). | [src](../../../core/services/visible_runs.py#L7569) |
| function | `_maybe_fallback_for_autonomous` | `(run, exc)` | Task 10-beslutningsseam: skal en fejlet model-stream faldes til poolen? | [src](../../../core/services/visible_runs.py#L7581) |
| function | `_complete_visible_run_from_fallback` | `(run, fallback)` | Terminal completion for et AUTONOMT run hvis model-stream fejlede og blev | [src](../../../core/services/visible_runs.py#L7637) |
| function | `register_visible_run` | `(run)` | — | [src](../../../core/services/visible_runs.py#L7716) |
| function | `get_visible_run_controller` | `(run_id)` | — | [src](../../../core/services/visible_runs.py#L7754) |
| function | `cancel_visible_run` | `(run_id)` | — | [src](../../../core/services/visible_runs.py#L7758) |
| function | `unregister_visible_run` | `(run_id)` | — | [src](../../../core/services/visible_runs.py#L7769) |
| function | `get_active_visible_run` | `()` | — | [src](../../../core/services/visible_runs.py#L7783) |
| function | `get_last_visible_run_outcome` | `()` | — | [src](../../../core/services/visible_runs.py#L7817) |
| function | `get_last_visible_capability_use` | `()` | — | [src](../../../core/services/visible_runs.py#L7821) |
| function | `set_last_visible_capability_use` | `(run, *, capability_id, invocation, capability_arguments=…, argument_source=…)` | — | [src](../../../core/services/visible_runs.py#L7838) |
| function | `_register_consent_from_run` | `(*, preview, full, user_id, session_id, run_id)` | Classify the FULL user message (never the 64-char preview) for consent. | [src](../../../core/services/visible_runs.py#L7888) |
| function | `_forget_cognitive_seen` | `(run_id)` | Frigiv proces-vagten for et run hvis cognitive-arbejdet ikke blev gjort. | [src](../../../core/services/visible_runs.py#L7935) |
| function | `_update_cognitive_systems_async` | `(*, run_id, session_id, model, user_message, assistant_response, outcome_status, user_id=…, full_user_message=…, completion=…)` | Fire-and-forget updates to all cognitive accumulation systems. | [src](../../../core/services/visible_runs.py#L7952) |

