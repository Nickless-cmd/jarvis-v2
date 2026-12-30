# `core.services.03` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `core/services/agentic_checkpoints.py`
_Durable checkpoints for visible agentic loops._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_now` | `()` | — | [src](../../../core/services/agentic_checkpoints.py#L22) |
| function | `_load` | `()` | — | [src](../../../core/services/agentic_checkpoints.py#L26) |
| function | `_save` | `(records)` | — | [src](../../../core/services/agentic_checkpoints.py#L33) |
| function | `_tool_name` | `(tool_call)` | — | [src](../../../core/services/agentic_checkpoints.py#L44) |
| function | `_compact_tool_call` | `(tool_call)` | — | [src](../../../core/services/agentic_checkpoints.py#L51) |
| function | `_compact_result` | `(result)` | — | [src](../../../core/services/agentic_checkpoints.py#L61) |
| function | `compact_exchange` | `(exchange)` | — | [src](../../../core/services/agentic_checkpoints.py#L69) |
| function | `_classified_source_pilot_or_unknown` | `()` | Deny checkpoint content on a live pilot or an unreadable flag. | [src](../../../core/services/agentic_checkpoints.py#L79) |
| function | `_unclassified_checkpoint_restricted` | `()` | — | [src](../../../core/services/agentic_checkpoints.py#L94) |
| function | `_classified_source_restricted` | `()` | Kilden er klassificeret eller ukendt: modellen maa ikke se raa data. | [src](../../../core/services/agentic_checkpoints.py#L99) |
| function | `save_checkpoint` | `(*, run_id, session_id, user_message, provider, model, round_index, phase, exchanges, partial_text=…, exit_reason=…, evidence=…)` | — | [src](../../../core/services/agentic_checkpoints.py#L109) |
| function | `latest_for_session` | `(session_id)` | — | [src](../../../core/services/agentic_checkpoints.py#L161) |
| function | `clear_run` | `(run_id)` | — | [src](../../../core/services/agentic_checkpoints.py#L176) |
| function | `bind_cli_session` | `(run_id, *, provider, session_id, root=…, lease=…, lease_started_at=…, fencing_token=…, assignment_id=…)` | Gem CLI'ens native session-identitet for et run der kører lige nu. | [src](../../../core/services/agentic_checkpoints.py#L199) |
| function | `cli_session_for_run` | `(run_id)` | Bindingen for et run, eller ``None`` hvis identiteten aldrig blev læst. | [src](../../../core/services/agentic_checkpoints.py#L284) |
| function | `cli_session_for_assignment` | `(assignment_id, *, provider=…)` | Den nyeste binding for et ASSIGNMENT — det et genoptag slår op i. | [src](../../../core/services/agentic_checkpoints.py#L296) |
| function | `cli_resume_decision` | `(assignment_id, *, provider, root=…, fencing_token=…)` | Afgør om dette run må genoptage assignmentets native session — og hvilken. | [src](../../../core/services/agentic_checkpoints.py#L328) |
| function | `cli_checkpoint_recovery` | `(assignment_id, *, provider=…)` | Det durable spor et ``insufficient`` genoptag kan fortsætte fra. | [src](../../../core/services/agentic_checkpoints.py#L393) |
| function | `save_cli_work_checkpoint` | `(*, run_id, session_id, assignment_id, provider, model, mandate, abort_reason, changed_files=…, test_results=…, unresolved_actions=…, files_measured=…, stream_parsed=…, root=…)` | Skriv det durable spor for et CLI-run der blev afbrudt. | [src](../../../core/services/agentic_checkpoints.py#L448) |
| function | `clear_cli_session` | `(run_id, *, lease=…)` | Fjern bindingen når runnet er afsluttet og ikke længere kan genoptages. | [src](../../../core/services/agentic_checkpoints.py#L529) |
| function | `clear_session` | `(session_id)` | — | [src](../../../core/services/agentic_checkpoints.py#L551) |
| function | `checkpoint_prompt_section` | `(session_id)` | — | [src](../../../core/services/agentic_checkpoints.py#L564) |

## `core/services/agentic_tool_cache.py`
_Small durable cache for read-only agentic tool results._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_load` | `()` | — | [src](../../../core/services/agentic_tool_cache.py#L31) |
| function | `_save` | `(records)` | — | [src](../../../core/services/agentic_tool_cache.py#L38) |
| function | `_file_fingerprint` | `(arguments)` | — | [src](../../../core/services/agentic_tool_cache.py#L45) |
| function | `_signature` | `(tool_name, arguments)` | — | [src](../../../core/services/agentic_tool_cache.py#L57) |
| function | `_principal_key` | `()` | Den principal svaret blev produceret FOR — laest ved hvert kald. | [src](../../../core/services/agentic_tool_cache.py#L75) |
| function | `_is_stale` | `(rec)` | True hvis posten er ældre end _MAX_AGE_SECONDS — eller uden brugbart tidsstempel. | [src](../../../core/services/agentic_tool_cache.py#L107) |
| function | `get_cached_result` | `(tool_name, arguments)` | — | [src](../../../core/services/agentic_tool_cache.py#L121) |
| function | `store_result` | `(*, tool_name, arguments, result_text, status)` | — | [src](../../../core/services/agentic_tool_cache.py#L135) |
| function | `build_agentic_tool_cache_surface` | `()` | Mission Control-surface: hvad ligger der i cachen, og hvad er forældet? | [src](../../../core/services/agentic_tool_cache.py#L161) |

## `core/services/agentic_working_conclusions.py`
_Durable working conclusions for interrupted agentic runs._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_load` | `()` | — | [src](../../../core/services/agentic_working_conclusions.py#L13) |
| function | `_save` | `(records)` | — | [src](../../../core/services/agentic_working_conclusions.py#L20) |
| function | `_restricted` | `()` | — | [src](../../../core/services/agentic_working_conclusions.py#L27) |
| function | `update_working_conclusion` | `(*, run_id, session_id, user_message, round_index, observation=…, next_step=…)` | — | [src](../../../core/services/agentic_working_conclusions.py#L34) |
| function | `latest_for_session` | `(session_id)` | — | [src](../../../core/services/agentic_working_conclusions.py#L62) |
| function | `clear_run` | `(run_id)` | — | [src](../../../core/services/agentic_working_conclusions.py#L73) |
| function | `working_conclusion_prompt_section` | `(session_id)` | — | [src](../../../core/services/agentic_working_conclusions.py#L80) |
| function | `build_round_observation` | `(*, text, tool_names, result_texts)` | — | [src](../../../core/services/agentic_working_conclusions.py#L97) |

## `core/services/agentring_wake.py`
_agentring-vækning — et SMS-svar fra telefonen kan vække den session der sendte beskeden._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_state_dir` | `()` | — | [src](../../../core/services/agentring_wake.py#L44) |
| function | `_read_json` | `(path, default)` | — | [src](../../../core/services/agentring_wake.py#L51) |
| function | `_write_json` | `(path, data)` | — | [src](../../../core/services/agentring_wake.py#L64) |
| function | `_structured` | `(res)` | Træk det strukturerede svar ud af et MCP-resultat. | [src](../../../core/services/agentring_wake.py#L72) |
| function | `_load_bindings` | `()` | — | [src](../../../core/services/agentring_wake.py#L99) |
| function | `_save_bindings` | `(bindings)` | — | [src](../../../core/services/agentring_wake.py#L104) |
| function | `send_message` | `(text, *, session_id=…, user_id=…, workspace_name=…)` | Send en SMS-lignende besked til telefonen og bind `msg_id` til afsender-sessionen. | [src](../../../core/services/agentring_wake.py#L111) |
| function | `_record_reply` | `(reply)` | — | [src](../../../core/services/agentring_wake.py#L161) |
| function | `_wake_binding` | `(binding, reply)` | Book en self-wakeup i sessionen der sendte beskeden. | [src](../../../core/services/agentring_wake.py#L168) |
| function | `poll_once` | `(*, force=…)` | Hent nye svar fra relay'et og væk den rette session for hvert af dem. | [src](../../../core/services/agentring_wake.py#L206) |
| function | `tick_agentring_wake` | `()` | Heartbeat-daemonens indgang. Fejler aldrig ud i heartbeat-tick'en. | [src](../../../core/services/agentring_wake.py#L268) |

## `core/services/agents.py`
_Agents-cluster — gør multi-agent-systemerne synlige i Den Intelligente Central: agent-pool_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_observe` | `(nerve, data)` | — | [src](../../../core/services/agents.py#L15) |
| function | `note_agent_spawn` | `(agent_id, role, *, parent=…, council_id=…, mode=…)` | En agent blev spawnet (pool/swarm). Metadata-only. | [src](../../../core/services/agents.py#L23) |
| function | `note_agent_error` | `(agent_id, error, **data)` | En agent fejlede → observe (synlig). | [src](../../../core/services/agents.py#L33) |
| function | `note_agent_result` | `(agent_id, status, *, tokens_in=…, tokens_out=…, cost_usd=…, duration_ms=…, tool_calls=…, role=…, provider=…, model=…, **data)` | En agent-dispatch afsluttede (succes ELLER fejl) → observe robusthedskonvolut | [src](../../../core/services/agents.py#L39) |
| function | `note_agent_blocked` | `(agent_id, status=…, *, reason=…, role=…, **data)` | En agent blev BLOKERET / mangler kontekst (typet ikke-fejl) → distinkt observe. | [src](../../../core/services/agents.py#L78) |
| function | `note_council` | `(topic, *, rounds=…, deadlocked=…, escalated=…, recruited=…)` | En council-deliberation kørte → observe udfald (rounds/deadlock/witness-escalation/ | [src](../../../core/services/agents.py#L91) |
| function | `agents_summary` | `(*, window=…)` | Read-only: nylig agent/council-aktivitet (til MC). Self-safe. | [src](../../../core/services/agents.py#L102) |
| function | `_build_roster` | `(*, window=…)` | Full agent roster: every unique (provider, model) from the cheap-lane pool as a | [src](../../../core/services/agents.py#L136) |
| function | `_iso` | `(ts)` | Epoch seconds → ISO-8601 UTC string; "" for a missing/zero timestamp. | [src](../../../core/services/agents.py#L221) |

## `core/services/agreement_streak.py`
_Agreement-streak substrate trigger._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_opening_is_agreement` | `(text)` | Return the matched phrase if the text opens with agreement, else None. | [src](../../../core/services/agreement_streak.py#L46) |
| function | `detect_agreement_streak` | `(*, lookback=…, threshold=…)` | Pull last N assistant messages, return substrate dict if streak detected. | [src](../../../core/services/agreement_streak.py#L61) |
| function | `build_agreement_streak_section` | `()` | Prompt section — substrate, ikke domm. | [src](../../../core/services/agreement_streak.py#L112) |

## `core/services/alarm_ud.py`
_Én vej ud for driftsalarmer — gennem routeren, ikke direkte til telefonen._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `send_alert_resultat` | `(*, titel, tekst, slags=…, importance=…, session_id=…, require_push=…)` | Send en driftsalarm og sig hvad der FAKTISK skete. | [src](../../../core/services/alarm_ud.py#L54) |
| function | `send_alert` | `(*, titel, tekst, slags=…, importance=…, session_id=…, require_push=…)` | Send en driftsalarm gennem routeren. Returnerer True hvis den blev leveret. | [src](../../../core/services/alarm_ud.py#L123) |

## `core/services/ambient_sound_daemon.py`
_Ambient Sound daemon — Layer 6½: background acoustic context._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `tick_ambient_sound_daemon` | `()` | Sample ambient audio level and classify. Runs 4x/day. | [src](../../../core/services/ambient_sound_daemon.py#L58) |
| function | `_capture_sample` | `(*, save_wav=…)` | Record 10 seconds of audio, classify, optionally save to temp WAV. | [src](../../../core/services/ambient_sound_daemon.py#L143) |
| function | `_save_wav` | `(samples, rate=…)` | Write float32 mono samples to a temp 16-bit PCM WAV. Returns path or None. | [src](../../../core/services/ambient_sound_daemon.py#L198) |
| function | `_transcribe_sample` | `(wav_path)` | Transcribe a WAV via HF Whisper. Returns empty string on failure. | [src](../../../core/services/ambient_sound_daemon.py#L217) |
| function | `_ambient_transcribe_enabled` | `()` | — | [src](../../../core/services/ambient_sound_daemon.py#L232) |
| function | `_classify` | `(mean, std, peak=…)` | Classify amplitude stats into acoustic category. No content analysis. | [src](../../../core/services/ambient_sound_daemon.py#L241) |
| function | `_store_sample` | `(sample, now)` | — | [src](../../../core/services/ambient_sound_daemon.py#L269) |
| function | `_archive_sensory` | `(sample, now)` | Mirror every ambient sample into Sansernes Arkiv. Silent on failure. | [src](../../../core/services/ambient_sound_daemon.py#L310) |
| function | `get_latest_ambient_sound_for_prompt` | `()` | Return a nuanced description of recent ambient sound for prompt injection. | [src](../../../core/services/ambient_sound_daemon.py#L344) |
| function | `build_ambient_sound_surface` | `()` | — | [src](../../../core/services/ambient_sound_daemon.py#L381) |
| function | `_sound_question` | `(*, category, amplitude_mean, amplitude_std, now)` | Return the exact rotating prompt used to interpret one audio sample. | [src](../../../core/services/ambient_sound_daemon.py#L418) |
| function | `_interpret_sound` | `(*, category, amplitude_mean, amplitude_std, now, question=…)` | Generate a nuanced Danish description from acoustic metadata via LLM. | [src](../../../core/services/ambient_sound_daemon.py#L436) |
| function | `_experiment_enabled` | `()` | — | [src](../../../core/services/ambient_sound_daemon.py#L493) |
| function | `count_music_samples_last_hours` | `(hours=…)` | Return (music_count, total_count) for samples in the last `hours` hours. | [src](../../../core/services/ambient_sound_daemon.py#L502) |
| function | `_select_music_influence_phrase` | `(*, ratio)` | 3-tier rotating phrase based on music-to-total ratio. | [src](../../../core/services/ambient_sound_daemon.py#L539) |
| function | `get_music_accumulator_for_prompt` | `()` | Return prompt fragment if music threshold met, else empty string. | [src](../../../core/services/ambient_sound_daemon.py#L551) |
| function | `_state` | `()` | — | [src](../../../core/services/ambient_sound_daemon.py#L574) |
| function | `_parse_iso` | `(s)` | — | [src](../../../core/services/ambient_sound_daemon.py#L579) |

## `core/services/answer_declaration.py`
_A conservative veto for answer markers attached to work announcements._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `declaration_intent` | `(text, *, final=…)` | Return work/answer/pending; only explicit work openings are vetoed. | [src](../../../core/services/answer_declaration.py#L26) |
| class | `AnswerDeclarationStream` | `` | Validate before emitting a boundary, independently of delta chunking. | [src](../../../core/services/answer_declaration.py#L39) |
| method | `AnswerDeclarationStream.__init__` | `(self)` | — | [src](../../../core/services/answer_declaration.py#L42) |
| method | `AnswerDeclarationStream._resolve` | `(self, *, final=…)` | — | [src](../../../core/services/answer_declaration.py#L48) |
| method | `AnswerDeclarationStream._consume` | `(self, parts)` | — | [src](../../../core/services/answer_declaration.py#L63) |
| method | `AnswerDeclarationStream.feed` | `(self, text)` | Pass ordinary text through; inspect only the opening after a marker. | [src](../../../core/services/answer_declaration.py#L78) |
| method | `AnswerDeclarationStream.flush` | `(self)` | Release an incomplete candidate at a round or stream boundary. | [src](../../../core/services/answer_declaration.py#L82) |
| method | `AnswerDeclarationStream.reset_round` | `(self)` | Reset lexical line/fence state, retaining the accepted turn boundary. | [src](../../../core/services/answer_declaration.py#L86) |
| function | `declares_answer` | `(text)` | True når teksten bærer en accepteret svardeklaration. | [src](../../../core/services/answer_declaration.py#L93) |

## `core/services/anthropic_identity.py`
_Build Jarvis identity prefix from a workspace directory._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_signature` | `(workspace_dir)` | — | [src](../../../core/services/anthropic_identity.py#L20) |
| function | `build_identity_prefix` | `(workspace_dir)` | Return concatenated identity files for this workspace, or empty string. | [src](../../../core/services/anthropic_identity.py#L32) |
| function | `invalidate_cache` | `()` | — | [src](../../../core/services/anthropic_identity.py#L62) |

## `core/services/anthropic_sse_emitter.py`
_Anthropic Messages API SSE state machine._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `AnthropicSSEEmitter` | `` | Stateful emitter for one streamed message. | [src](../../../core/services/anthropic_sse_emitter.py#L13) |
| method | `AnthropicSSEEmitter.__init__` | `(self, *, message_id, model)` | — | [src](../../../core/services/anthropic_sse_emitter.py#L25) |
| method | `AnthropicSSEEmitter._format` | `(event, data)` | — | [src](../../../core/services/anthropic_sse_emitter.py#L35) |
| method | `AnthropicSSEEmitter.begin_message` | `(self)` | — | [src](../../../core/services/anthropic_sse_emitter.py#L38) |
| method | `AnthropicSSEEmitter._close_open_block` | `(self)` | — | [src](../../../core/services/anthropic_sse_emitter.py#L56) |
| method | `AnthropicSSEEmitter._open_text_block` | `(self)` | — | [src](../../../core/services/anthropic_sse_emitter.py#L67) |
| method | `AnthropicSSEEmitter.text_delta` | `(self, text)` | — | [src](../../../core/services/anthropic_sse_emitter.py#L78) |
| method | `AnthropicSSEEmitter.tool_use_start` | `(self, tool_call_id, name)` | — | [src](../../../core/services/anthropic_sse_emitter.py#L90) |
| method | `AnthropicSSEEmitter.tool_use_input_delta` | `(self, partial_json)` | — | [src](../../../core/services/anthropic_sse_emitter.py#L107) |
| method | `AnthropicSSEEmitter.tool_result_block` | `(self, *, tool_use_id, status, content, is_error=…)` | Emit et første-klasses tool_result som content-blok (kanonisk wire-form). | [src](../../../core/services/anthropic_sse_emitter.py#L116) |
| method | `AnthropicSSEEmitter.end_message` | `(self, *, stop_reason, output_tokens=…)` | — | [src](../../../core/services/anthropic_sse_emitter.py#L137) |
| method | `AnthropicSSEEmitter.ping` | `(self)` | — | [src](../../../core/services/anthropic_sse_emitter.py#L149) |
| method | `AnthropicSSEEmitter.error` | `(self, message)` | Emit a graceful error: close any open block, emit error stop. | [src](../../../core/services/anthropic_sse_emitter.py#L152) |

## `core/services/anthropic_translator.py`
_Translate between Anthropic Messages API format and Ollama /api/chat format._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `translate_request_to_ollama` | `(anthropic_body, *, identity_prefix, backend_model)` | Build an Ollama /api/chat payload from an Anthropic Messages request. | [src](../../../core/services/anthropic_translator.py#L16) |
| function | `_translate_message` | `(msg)` | Translate a single Anthropic message into 1-N Ollama messages. | [src](../../../core/services/anthropic_translator.py#L64) |
| function | `_image_marker` | `(block)` | A visible stand-in for an image this backend cannot read. | [src](../../../core/services/anthropic_translator.py#L138) |
| function | `_stringify_tool_result_content` | `(content)` | Anthropic tool_result content can be string or list of blocks. | [src](../../../core/services/anthropic_translator.py#L168) |
| function | `drive_emitter_from_ollama_chunks` | `(emitter, chunks)` | Drive an AnthropicSSEEmitter from a stream of Ollama chat chunks. | [src](../../../core/services/anthropic_translator.py#L193) |
| function | `build_non_streaming_response` | `(*, message_id, model, text, tool_calls)` | Build the final Anthropic Messages response (non-streaming). | [src](../../../core/services/anthropic_translator.py#L240) |

## `core/services/anticipatory_action_daemon.py`
_Anticipatory Action Daemon — predict + pre-act._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_storage_path` | `()` | — | [src](../../../core/services/anticipatory_action_daemon.py#L39) |
| function | `_load` | `()` | — | [src](../../../core/services/anticipatory_action_daemon.py#L43) |
| function | `_save` | `(data)` | — | [src](../../../core/services/anticipatory_action_daemon.py#L60) |
| function | `_should_recompute` | `(data, now)` | — | [src](../../../core/services/anticipatory_action_daemon.py#L72) |
| function | `_gather_contact_hours` | `()` | Collect contact hours from recent visible runs. | [src](../../../core/services/anticipatory_action_daemon.py#L83) |
| function | `_compute_peak_hours` | `(hour_counts)` | — | [src](../../../core/services/anticipatory_action_daemon.py#L104) |
| function | `recompute_patterns` | `()` | Rebuild pattern signature from recent data. | [src](../../../core/services/anticipatory_action_daemon.py#L129) |
| function | `_local_now` | `()` | — | [src](../../../core/services/anticipatory_action_daemon.py#L141) |
| function | `_minutes_until_hour` | `(now_local, target_hour)` | Returns minutes until next occurrence of target_hour (always in [0, 1440)). | [src](../../../core/services/anticipatory_action_daemon.py#L146) |
| function | `_maybe_emit_anticipation` | `(peaks)` | Emit signals for peaks coming up within the anticipation window. | [src](../../../core/services/anticipatory_action_daemon.py#L156) |
| function | `tick` | `(_seconds=…)` | — | [src](../../../core/services/anticipatory_action_daemon.py#L184) |
| function | `build_anticipatory_action_surface` | `()` | — | [src](../../../core/services/anticipatory_action_daemon.py#L196) |
| function | `_surface_summary` | `(peaks, upcoming)` | — | [src](../../../core/services/anticipatory_action_daemon.py#L223) |
| function | `build_anticipatory_action_prompt_section` | `()` | Surface imminent anticipated contact. | [src](../../../core/services/anticipatory_action_daemon.py#L235) |

## `core/services/anticipatory_context.py`
_Anticipatory Context — predict what the user will likely ask about next._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `predict_next_context` | `(*, recent_topics=…, hour=…, idle_hours=…, last_session_topic=…)` | Predict the most likely next context. | [src](../../../core/services/anticipatory_context.py#L17) |
| function | `build_anticipatory_context_surface` | `()` | — | [src](../../../core/services/anticipatory_context.py#L76) |

## `core/services/api_connection_nerve.py`
_API-forbindelses-nerve — Jarvis mærker hvem/hvad der forbinder til hans API._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_now_iso` | `()` | — | [src](../../../core/services/api_connection_nerve.py#L41) |
| function | `record` | `(*, ip, method, path, status, latency_ms, user_id=…, session_id=…, error=…)` | Registrér én API-request (metadata-only). Billig, låst, kaster ALDRIG. | [src](../../../core/services/api_connection_nerve.py#L45) |
| function | `_maybe_flush_async` | `()` | Throttlet baggrunds-flush (api-proces ejer bufferen). Spawner en daemon-tråd så request- | [src](../../../core/services/api_connection_nerve.py#L99) |
| function | `_drain` | `()` | Snapshot dirty presence-deltas + log-buffer under lås; nulstil buffer + dirty-flag. | [src](../../../core/services/api_connection_nerve.py#L129) |
| function | `flush` | `()` | Batch-flush presence + log til DB (cadence). Self-safe. | [src](../../../core/services/api_connection_nerve.py#L147) |
| function | `retention_sweep` | `()` | GDPR-retention (cadence): anonymisér IP > 48t → /24, slet gammel log, prune presence. | [src](../../../core/services/api_connection_nerve.py#L158) |
| function | `presence_view` | `(*, active_within_s=…, limit=…)` | Hvem er forbundet til API'et? Fletter live in-memory + persistent DB. Self-safe. | [src](../../../core/services/api_connection_nerve.py#L166) |

## `core/services/apophenia_guard.py`
_Apophenia Guard — pattern skeptic that validates before elevation._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_generate_assessment_rationale` | `(*, status, observation_count, adjusted_confidence, competitor_count, confounder_count)` | Generate a brief Danish explanation of the assessment. Falls back to empty string. | [src](../../../core/services/apophenia_guard.py#L21) |
| function | `assess_pattern` | `(*, observation_count, base_confidence, competing_explanations=…, confounders=…, include_rationale=…)` | Assess whether a pattern should be elevated or rejected. | [src](../../../core/services/apophenia_guard.py#L48) |
| function | `build_apophenia_guard_surface` | `()` | — | [src](../../../core/services/apophenia_guard.py#L120) |

## `core/services/app_dispatch_store.py`
_Pending runtime→app instruktioner (spec §18.5, Fase 2)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_load` | `()` | — | [src](../../../core/services/app_dispatch_store.py#L24) |
| function | `_save` | `(items)` | — | [src](../../../core/services/app_dispatch_store.py#L29) |
| function | `enqueue` | `(instruction)` | Validér + kø en app-instruktion. Returnerer record (med id/created_at) eller | [src](../../../core/services/app_dispatch_store.py#L33) |
| function | `list_pending` | `()` | Uafgjorte instruktioner i kø-rækkefølge (desk poller). | [src](../../../core/services/app_dispatch_store.py#L58) |
| function | `ack` | `(dispatch_id)` | Markér en instruktion som udført (consumeret af desk). | [src](../../../core/services/app_dispatch_store.py#L63) |

## `core/services/approval_bridge_shadow.py`
_Skygge for godkendelses-broen: ville den have sagt det samme?_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `taellere` | `()` | — | [src](../../../core/services/approval_bridge_shadow.py#L41) |
| function | `_nulstil_for_tests` | `()` | — | [src](../../../core/services/approval_bridge_shadow.py#L45) |
| function | `taellere_fra_cache` | `()` | Læs tællerne fra en anden proces — se `settlement_shadow` for hvorfor | [src](../../../core/services/approval_bridge_shadow.py#L56) |
| function | `_gem` | `()` | Deltaer, ikke totaler — se `shadow_counters` for hvorfor. | [src](../../../core/services/approval_bridge_shadow.py#L70) |
| function | `live` | `()` | Eksplicit opt-in. Husets `is_enabled` er fail-open og ville tænde en | [src](../../../core/services/approval_bridge_shadow.py#L76) |
| function | `note_requested` | `(approval_id, *, tool_name, arguments, run_id=…, session_id=…)` | Godkendelsen er bedt om. Registrér den i broen — ændrer intet. | [src](../../../core/services/approval_bridge_shadow.py#L87) |
| function | `note_decided` | `(approval_id, *, approved)` | Mennesket har klikket. | [src](../../../core/services/approval_bridge_shadow.py#L105) |
| function | `note_claim` | `(approval_id, *, tool_name, arguments, legacy_allowed)` | Ville broen have tilladt det samme som den kørende kode? | [src](../../../core/services/approval_bridge_shadow.py#L120) |
| function | `note_settled` | `(approval_id, *, ok)` | Luk den post skyggen selv aabnede. | [src](../../../core/services/approval_bridge_shadow.py#L178) |

## `core/services/approval_expiry_daemon.py`
_Fejeren for udløbne godkendelser — den kalder `expire_stale()`._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_nulstil_for_tests` | `()` | — | [src](../../../core/services/approval_expiry_daemon.py#L51) |
| function | `_udloebne_sessioner` | `(nu)` | Sessionerne bag de godkendelser der udløber nu — læst FØR `expire_stale`. | [src](../../../core/services/approval_expiry_daemon.py#L57) |
| function | `_central_pilot` | `(nu, antal, sessioner=…)` | Melder udløbne godkendelser til den fælles indbakke — én post pr. dag pr. session. | [src](../../../core/services/approval_expiry_daemon.py#L75) |
| function | `tick_approval_expiry_daemon` | `(now=…)` | Fej udløbne godkendelser hvis kadencen er gået. Selv-sikker. | [src](../../../core/services/approval_expiry_daemon.py#L99) |
| function | `sidste_resultat` | `()` | Hvad fejeren sidst udrettede — så en læser kan se om den kører. | [src](../../../core/services/approval_expiry_daemon.py#L240) |
| function | `build_approval_expiry_daemon_surface` | `()` | Mission Control-surface: hvad udløb, og kører fejeren overhovedet? | [src](../../../core/services/approval_expiry_daemon.py#L245) |

## `core/services/approval_feedback_subscriber.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `start_approval_feedback_subscriber` | `()` | — | [src](../../../core/services/approval_feedback_subscriber.py#L19) |
| function | `stop_approval_feedback_subscriber` | `()` | — | [src](../../../core/services/approval_feedback_subscriber.py#L36) |
| function | `_subscriber_loop` | `(*, subscriber)` | — | [src](../../../core/services/approval_feedback_subscriber.py#L49) |
| function | `build_approval_feedback_subscriber_surface` | `()` | Mission Control-surface: hvad svarede brugeren, og lytter abonnenten? | [src](../../../core/services/approval_feedback_subscriber.py#L98) |

## `core/services/approval_followup.py`
_En tur der læser et godkendelses-resultat der kom efter turen var slut._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_markoer_noegle` | `(approval_id)` | — | [src](../../../core/services/approval_followup.py#L55) |
| function | `_run_markoer_noegle` | `(run_id)` | — | [src](../../../core/services/approval_followup.py#L59) |
| function | `_laes` | `(noegle)` | Læs en markør — ``None`` når den ikke findes eller er ulaesbar. | [src](../../../core/services/approval_followup.py#L63) |
| function | `_skriv` | `(noegle, vaerdi)` | Skriv en markør. ``False`` betyder at den IKKE står på disken. | [src](../../../core/services/approval_followup.py#L75) |
| function | `_er_utloebet` | `(markoer)` | Er markøren ældre end `MARKOER_LEVETID_S`? Ulaesbar tid = ikke udløbet. | [src](../../../core/services/approval_followup.py#L87) |
| function | `er_opfølgningstur` | `(run_id)` | Blev DETTE run startet af os som en opfølgning? | [src](../../../core/services/approval_followup.py#L101) |
| function | `_allerede_fulgt_op` | `(approval_id)` | — | [src](../../../core/services/approval_followup.py#L112) |
| function | `_besked` | `(tool_name)` | Det opfølgningsturen læser. Kort, ærligt og handlingsanvisende. | [src](../../../core/services/approval_followup.py#L121) |
| function | `start_opfølgning` | `(*, approval_id, tool_name, session_id, oprindeligt_run_id, force_user_id=…)` | Start én tur der læser et sent godkendt resultat. Kaster aldrig. | [src](../../../core/services/approval_followup.py#L131) |

## `core/services/approval_outbox.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_now` | `()` | — | [src](../../../core/services/approval_outbox.py#L19) |
| function | `ensure_approval_outbox_table` | `(conn)` | — | [src](../../../core/services/approval_outbox.py#L23) |
| function | `enqueue_approval_notification` | `(conn, *, request_id, user_id, envelope)` | — | [src](../../../core/services/approval_outbox.py#L48) |
| function | `pending_approval_notifications` | `(limit=…)` | — | [src](../../../core/services/approval_outbox.py#L68) |
| function | `make_approval_notification_due` | `(request_id)` | — | [src](../../../core/services/approval_outbox.py#L93) |
| function | `dispatch_pending_approval_notifications` | `(*, limit=…, deliver=…)` | — | [src](../../../core/services/approval_outbox.py#L106) |
| function | `_worker` | `()` | — | [src](../../../core/services/approval_outbox.py#L155) |
| function | `start_approval_outbox_dispatcher` | `()` | — | [src](../../../core/services/approval_outbox.py#L164) |
| function | `build_approval_outbox_surface` | `()` | Mission Control-surface: hvad står i notifikations-udbakken? | [src](../../../core/services/approval_outbox.py#L178) |

## `core/services/approval_runtime.py`
_Én doer ind og ud af en godkendelse — Fase 4's sidste stykke._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `new_id` | `()` | — | [src](../../../core/services/approval_runtime.py#L41) |
| function | `build_request` | `(*, tool_name, arguments, result, run, created_at=…)` | Byg et gyldigt godkendelses-kort. Det ENE sted formen bor. | [src](../../../core/services/approval_runtime.py#L45) |
| function | `_handling_fra_historikken` | `(session_id, approval_id)` | Kommandoen fra den række godkendelsen FØRST blev skrevet med. | [src](../../../core/services/approval_runtime.py#L87) |
| function | `persist_approval_message` | `(*, approval_id, kort, status, decided_by=…)` | Skriv en godkendelses-haendelse ind i samtalens historik. | [src](../../../core/services/approval_runtime.py#L117) |
| function | `pending_for_session` | `(session_id)` | Det ventende godkendelses-kort for ÉN samtale — eller ``None``. | [src](../../../core/services/approval_runtime.py#L199) |
| function | `pending_for_owner` | `(user_id)` | Det ventende kort for en EJER — uanset hvilken samtale det hører til. | [src](../../../core/services/approval_runtime.py#L232) |
| function | `udloeb_tid` | `(kort)` | Hvornår kortet ikke længere må bruges — ISO-tid, eller ``""`` hvis ukendt. | [src](../../../core/services/approval_runtime.py#L282) |
| function | `alle_pending_for_owner` | `(user_id)` | ALLE ventende kort for en EJER — ikke kun det nyeste. | [src](../../../core/services/approval_runtime.py#L322) |
| function | `decide` | `(approval_id, *, approved, answered_by=…)` | Svar paa en godkendelse. Den ENE vej ind for enhver svarer. | [src](../../../core/services/approval_runtime.py#L357) |
| function | `state` | `(approval_id)` | Hvad ved vi om dette kort? None hvis det ikke findes. | [src](../../../core/services/approval_runtime.py#L371) |
| function | `sweep_expired` | `()` | Fjern udloebne kort. Returnerer hvad der blev fejet. | [src](../../../core/services/approval_runtime.py#L393) |
| function | `build_approval_runtime_surface` | `()` | Mission Control-surface: hvilke godkendelses-kort venter lige nu? | [src](../../../core/services/approval_runtime.py#L436) |

## `core/services/approval_state_surface.py`
_Samlet flade for godkendelses- og samtykke-lagene — de build_*_surface ingen rute kaldte._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `producer_names` | `()` | Navnene i kald-rækkefølge — til test og introspektion. | [src](../../../core/services/approval_state_surface.py#L36) |
| function | `_is_live` | `(surface)` | — | [src](../../../core/services/approval_state_surface.py#L41) |
| function | `build_approval_state_surface` | `()` | Kald alle producenter og returnér deres egne signaler. Kaster ALDRIG. | [src](../../../core/services/approval_state_surface.py#L51) |

## `core/services/arc_rule_extractor.py`
_Arc rule extractor — turns narrative arcs into actionable rules._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_rules_path` | `()` | — | [src](../../../core/services/arc_rule_extractor.py#L33) |
| function | `_arcs_dir` | `()` | — | [src](../../../core/services/arc_rule_extractor.py#L39) |
| function | `_build_extraction_prompt` | `(arc_text, period)` | — | [src](../../../core/services/arc_rule_extractor.py#L43) |
| function | `_parse_rules` | `(text)` | — | [src](../../../core/services/arc_rule_extractor.py#L59) |
| function | `extract_rules_from_arc` | `(arc_path)` | — | [src](../../../core/services/arc_rule_extractor.py#L74) |
| function | `_mark_processed` | `(arc_path)` | — | [src](../../../core/services/arc_rule_extractor.py#L138) |
| function | `_is_processed` | `(arc_name)` | — | [src](../../../core/services/arc_rule_extractor.py#L151) |
| function | `extract_rules_for_unprocessed_arcs` | `()` | — | [src](../../../core/services/arc_rule_extractor.py#L161) |
| function | `arc_rules_section` | `(*, max_lines=…)` | Retired 2026-09-04 (memory repair, R4): arc rules reach the prompt only | [src](../../../core/services/arc_rule_extractor.py#L180) |
| function | `_legacy_arc_rules_section` | `(*, max_lines=…)` | Pre-2026-09-04 renderer, kept for reference/tests of the file format. | [src](../../../core/services/arc_rule_extractor.py#L188) |

## `core/services/artifact_document.py`
_Persistent, versioned documents for the chat canvas._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `DocumentNotFound` | `` | — | [src](../../../core/services/artifact_document.py#L11) |
| class | `VersionConflict` | `` | — | [src](../../../core/services/artifact_document.py#L15) |
| function | `_now` | `()` | — | [src](../../../core/services/artifact_document.py#L19) |
| function | `_ensure_table` | `(conn)` | — | [src](../../../core/services/artifact_document.py#L23) |
| function | `_as_dict` | `(row)` | — | [src](../../../core/services/artifact_document.py#L44) |
| function | `create_document` | `(*, session_id, title, content, content_type=…)` | — | [src](../../../core/services/artifact_document.py#L48) |
| function | `get_document` | `(document_id)` | — | [src](../../../core/services/artifact_document.py#L86) |
| function | `list_documents` | `(session_id)` | — | [src](../../../core/services/artifact_document.py#L98) |
| function | `update_document` | `(document_id, *, content, expected_version, title=…, content_type=…)` | — | [src](../../../core/services/artifact_document.py#L112) |

## `core/services/assembly_load_probe.py`
_Hvad lavede maskinen MENS prompten blev samlet?_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_proces_cpu_sek` | `()` | Processens samlede CPU-tid (alle tråde) i sekunder. | [src](../../../core/services/assembly_load_probe.py#L60) |
| function | `start` | `()` | Åbn en måling. Returnerer en uigennemsigtig nøgle til `afslut`. | [src](../../../core/services/assembly_load_probe.py#L79) |
| function | `afslut` | `(start_token)` | Luk målingen og returnér felterne som ÉN streng til log-linjen. | [src](../../../core/services/assembly_load_probe.py#L84) |

## `core/services/assembly_prewarm.py`
_core/services/assembly_prewarm.py_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_max_created_at_real_deepseek` | `()` | Epoch seconds of the most recent NON-warmer deepseek call in costs. None if none. | [src](../../../core/services/assembly_prewarm.py#L36) |
| function | `_seconds_since_last_real_deepseek_call` | `()` | — | [src](../../../core/services/assembly_prewarm.py#L56) |
| function | `_max_created_at_visible` | `()` | Epoch-sek. for seneste ÆGTE bruger↔Jarvis-aktivitet (visible-lanen). None hvis | [src](../../../core/services/assembly_prewarm.py#L61) |
| function | `_seconds_since_last_user_activity` | `()` | — | [src](../../../core/services/assembly_prewarm.py#L80) |
| function | `_idle_window_s` | `()` | — | [src](../../../core/services/assembly_prewarm.py#L89) |
| function | `is_prewarm_active` | `()` | True hvis den aktuelle tråd i øjeblikket kører en pre-warm-build. Self-safe. | [src](../../../core/services/assembly_prewarm.py#L113) |
| function | `assembly_prewarm_enabled` | `()` | Kill-switch. Default OFF (shadow) — flip via runtime-state. Self-safe → False. | [src](../../../core/services/assembly_prewarm.py#L118) |
| function | `_interval_s` | `()` | — | [src](../../../core/services/assembly_prewarm.py#L128) |
| function | `_skip_if_recent_s` | `()` | — | [src](../../../core/services/assembly_prewarm.py#L142) |
| function | `_seconds_since_last_prewarm` | `()` | Cross-process: seconds since ANY process last prewarmed. None if never. | [src](../../../core/services/assembly_prewarm.py#L151) |
| function | `_mark_prewarmed` | `()` | — | [src](../../../core/services/assembly_prewarm.py#L161) |
| function | `_should_prewarm` | `()` | Event-drevet gate (15. jul — dræber 292M-tokens/13d-burnet). Warm KUN når det | [src](../../../core/services/assembly_prewarm.py#L169) |
| function | `_try_acquire_prewarm_lease` | `(interval_s)` | Atomisk cross-process: kun ÉN proces vinder retten til at warme pr. interval. | [src](../../../core/services/assembly_prewarm.py#L190) |
| function | `_record_stats` | `(elapsed_s, error=…)` | — | [src](../../../core/services/assembly_prewarm.py#L209) |
| function | `prewarm_once` | `()` | Byg én throwaway-assembly for at varme alle sektions-caches. Returnerer | [src](../../../core/services/assembly_prewarm.py#L224) |
| function | `brain_index_prewarm_enabled` | `()` | Require the API process and both opt-outs to permit numeric staging. | [src](../../../core/services/assembly_prewarm.py#L254) |
| function | `prepare_brain_index` | `()` | Prepare numeric input in the process that will do the visible lookup. | [src](../../../core/services/assembly_prewarm.py#L262) |
| function | `_wait_and_prepare_inbox` | `(interval)` | Track source changes on the existing worker without triggering extra prompts. | [src](../../../core/services/assembly_prewarm.py#L274) |
| function | `_loop` | `()` | — | [src](../../../core/services/assembly_prewarm.py#L292) |
| function | `start_prewarm_loop` | `()` | Start baggrunds-pre-warm-loopet én gang pr. proces. Idempotent. Loopet kører | [src](../../../core/services/assembly_prewarm.py#L309) |

## `core/services/associative_recall.py`
_Associative Recall — dormant memories triggered by context._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_get_strong_threshold` | `()` | — | [src](../../../core/services/associative_recall.py#L52) |
| function | `_get_weak_threshold` | `()` | — | [src](../../../core/services/associative_recall.py#L60) |
| function | `_get_max_active` | `()` | — | [src](../../../core/services/associative_recall.py#L68) |
| function | `_get_repetition_multiplier` | `()` | — | [src](../../../core/services/associative_recall.py#L76) |
| function | `ensure_active_memories_schema` | `(conn)` | Opret tabel + SIKR at indexet daekker den soegning der faktisk koeres. | [src](../../../core/services/associative_recall.py#L91) |
| function | `_ensure_active_memories_table` | `()` | Create recall_active_memories table if it doesn't exist (lazy init). | [src](../../../core/services/associative_recall.py#L144) |
| function | `_persist_active_memory` | `(memory)` | Save an active memory to DB (upsert). | [src](../../../core/services/associative_recall.py#L154) |
| function | `_remove_persisted_memory` | `(memory_id)` | Remove a memory from the DB persistence table. | [src](../../../core/services/associative_recall.py#L181) |
| function | `_load_active_memories_from_db` | `(user_id)` | Restore active memories from DB on module load. | [src](../../../core/services/associative_recall.py#L197) |
| function | `_clear_persisted_memories` | `()` | Remove all active memories from DB. | [src](../../../core/services/associative_recall.py#L227) |
| function | `_active_state` | `()` | — | [src](../../../core/services/associative_recall.py#L239) |
| function | `_topic_history` | `()` | — | [src](../../../core/services/associative_recall.py#L246) |
| function | `recall_for_session` | `(session_context)` | Run associative recall at session start. Populates up to 3 active memories. | [src](../../../core/services/associative_recall.py#L255) |
| function | `_observe_assoc_recall` | `(memories)` | Fase 3 (§23.3 #4): meld recall-KVALITET til Centralen — KUN scalar-metadata, aldrig | [src](../../../core/services/associative_recall.py#L314) |
| function | `recall_for_message` | `(message_text, emotional_state)` | Run associative recall for a user message. Adds up to 2 active memories. | [src](../../../core/services/associative_recall.py#L344) |
| function | `build_recall_prompt_section` | `(query=…)` | Format active memories as [ASSOCIATIONER] awareness section (Danish, compact). | [src](../../../core/services/associative_recall.py#L434) |
| function | `_content_terms` | `(text)` | Indholdsord i en tekst — samme tokenisering som recall._terms. | [src](../../../core/services/associative_recall.py#L487) |
| function | `_shares_non_polysemous_term` | `(query, text)` | True hvis query og tekst deler mindst ét indholdsord ud over polyseme. | [src](../../../core/services/associative_recall.py#L494) |
| function | `select_same_turn_associations` | `(query, recall_results, *, limit=…)` | Select semantic recall results as current-turn associations. | [src](../../../core/services/associative_recall.py#L500) |
| function | `build_same_turn_association_section` | `(query, recall_results, *, limit=…)` | Render N→N associations from results already retrieved for turn N. | [src](../../../core/services/associative_recall.py#L545) |
| function | `apply_weak_recall_to_emotions` | `(memories)` | Trigger emotion concepts from weak-scoring memories. | [src](../../../core/services/associative_recall.py#L569) |
| function | `clear_session_recall` | `()` | Reset all active memories and topic history. Call at session end. | [src](../../../core/services/associative_recall.py#L600) |
| function | `_add_to_active` | `(memory)` | Add memory to active set. Evicts weakest if at cap. Persists to DB. | [src](../../../core/services/associative_recall.py#L613) |
| function | `_record_topic` | `(topic)` | Record a topic in the sliding window history. | [src](../../../core/services/associative_recall.py#L628) |
| function | `_get_topic_multiplier` | `(topic)` | Return ×1.5 if topic appears ≥3 times in recent history, else ×1.0. | [src](../../../core/services/associative_recall.py#L633) |
| function | `_significant_terms` | `(text)` | — | [src](../../../core/services/associative_recall.py#L658) |
| function | `_association_matches` | `(query, memory)` | — | [src](../../../core/services/associative_recall.py#L665) |
| function | `_extract_keywords_llm` | `(text)` | Extract keywords via cheap-lane LLM. Returns empty list on failure. | [src](../../../core/services/associative_recall.py#L677) |
| function | `_extract_keywords_regex` | `(text)` | Regex fallback: capitalized words, technical terms, named entities. | [src](../../../core/services/associative_recall.py#L702) |
| function | `_extract_topic_hint` | `(text)` | Extract topic hints: LLM first, regex fallback, then simple fallback. | [src](../../../core/services/associative_recall.py#L732) |
| function | `_add_private_brain_candidates` | `(candidates, topic_hint, limit=…)` | Add private brain records as recall candidates. | [src](../../../core/services/associative_recall.py#L775) |
| function | `_add_sensory_candidates` | `(candidates, topic_hint, limit=…)` | Add recent sensory memories as recall candidates. | [src](../../../core/services/associative_recall.py#L807) |
| function | `_build_session_context_text` | `(session_context)` | Build a context description string for session-level scoring. | [src](../../../core/services/associative_recall.py#L839) |
| function | `build_associative_recall_surface` | `()` | Mission Control surface — read-only meta-projection. | [src](../../../core/services/associative_recall.py#L851) |
| function | `tick_associative_recall` | `()` | Heartbeat daemon tick — decay + periodic candidate scan. | [src](../../../core/services/associative_recall.py#L874) |

## `core/services/attachment_authorization.py`
_Fail-closed authorization for attachments bound to a chat session._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `pilot_enabled` | `()` | Opt-in until authenticated channel identities are available for all runs. | [src](../../../core/services/attachment_authorization.py#L17) |
| function | `bind_verified_principal` | `(credential)` | Keep the verified bearer in this run's private context for revalidation. | [src](../../../core/services/attachment_authorization.py#L30) |
| function | `reset_verified_principal` | `(token)` | — | [src](../../../core/services/attachment_authorization.py#L35) |
| function | `current_verified_principal` | `()` | — | [src](../../../core/services/attachment_authorization.py#L39) |
| function | `verified_principal` | `(request)` | — | [src](../../../core/services/attachment_authorization.py#L76) |
| function | `require_session_owner` | `(session_id, principal)` | — | [src](../../../core/services/attachment_authorization.py#L87) |
| function | `require_session_attachments` | `(session_id, principal, attachment_ids)` | Require every attachment to belong to the authorized target session. | [src](../../../core/services/attachment_authorization.py#L130) |
| function | `list_authorized_images` | `(principal, *, session_id=…, limit=…)` | List only images in explicitly owned sessions, including new empty chats. | [src](../../../core/services/attachment_authorization.py#L150) |

## `core/services/attachment_blocks.py`
_Vedhæftninger som blokke på brugerens besked._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `AttachmentImageUnavailable` | `` | An image reference could not be safely resolved for this run. | [src](../../../core/services/attachment_blocks.py#L30) |
| function | `build_attachment_blocks` | `(metas)` | Lav content_json-blokke for en brugerbeskeds vedhæftninger. | [src](../../../core/services/attachment_blocks.py#L34) |
| function | `user_message_content_json` | `(metas)` | Serialisér blokkene til det felt `append_chat_message` tager. | [src](../../../core/services/attachment_blocks.py#L63) |
| function | `image_ids_on_message` | `(content_json)` | attachment_id'er for BILLEDER i en besked. Tom liste ved alt andet. | [src](../../../core/services/attachment_blocks.py#L92) |
| function | `image_content_blocks` | `(content_json, *, session_id=…, limit=…)` | `image_url`-blokke klar til prompten. Tom liste hvis intet kan læses. | [src](../../../core/services/attachment_blocks.py#L108) |

## `core/services/attachment_service.py`
_attachment_service — download, store, and read channel attachments._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_allowed_send_roots` | `()` | Rødder et fil-svar må sendes fra — beregnet ved KALD, ikke ved import. | [src](../../../core/services/attachment_service.py#L30) |
| function | `_http_download` | `(url, headers)` | — | [src](../../../core/services/attachment_service.py#L66) |
| function | `_http_download_bounded` | `(url, headers)` | Fetch only Discord CDN HTTPS URLs, without redirects or unbounded reads. | [src](../../../core/services/attachment_service.py#L75) |
| function | `_db_store` | `(*, attachment_id, session_id, channel_type, filename, mime_type, size_bytes, local_path, source_url)` | — | [src](../../../core/services/attachment_service.py#L109) |
| function | `_db_get` | `(attachment_id)` | — | [src](../../../core/services/attachment_service.py#L141) |
| function | `_db_list` | `(session_id, limit)` | — | [src](../../../core/services/attachment_service.py#L152) |
| function | `list_image_attachments` | `(*, user_id=…, limit=…, session_id=…)` | List billed-attachments til galleriet (#6). | [src](../../../core/services/attachment_service.py#L163) |
| function | `_send_generated_to_channel` | `(session_id, local_path)` | Send et NYLIGT genereret billede til den kanal sessionen hører til. | [src](../../../core/services/attachment_service.py#L222) |
| function | `register_generated_media` | `(*, local_path, mime_type=…, source_url=…, session_id=…)` | Gør en fil Jarvis LAVEDE synlig — returnerer attachment_id, ellers "". | [src](../../../core/services/attachment_service.py#L271) |
| function | `register_generated_image` | `(*, local_path, mime_type=…, source_url=…, session_id=…)` | Bagudkompatibelt navn. Se :func:`register_generated_media`. | [src](../../../core/services/attachment_service.py#L338) |
| function | `attachment_visible_to_user` | `(attachment_id, user_id)` | Privacy-cluster GENNEM Centralen (observe): cross-user attachment-adgangs-beslutning | [src](../../../core/services/attachment_service.py#L349) |
| function | `_attachment_visible_to_user_impl` | `(attachment_id, user_id)` | Må denne bruger se attachment'et? user_id tom → ja (owner/legacy). | [src](../../../core/services/attachment_service.py#L365) |
| function | `_call_vision` | `(image_b64, *, model, prompt=…)` | Send billedet til den VALGTE vision-backend. | [src](../../../core/services/attachment_service.py#L389) |
| function | `_vision_model` | `()` | — | [src](../../../core/services/attachment_service.py#L413) |
| function | `download_and_store` | `(*, url, filename, mime_type, size_bytes, session_id, channel_type, http_headers=…)` | Download file from URL and persist to uploads/ + DB. | [src](../../../core/services/attachment_service.py#L447) |
| function | `resolve_attachment_id` | `(vaerdi)` | Oversæt det brugeren SKREV til et rigtigt `attachment_id`. | [src](../../../core/services/attachment_service.py#L519) |
| function | `get_attachment` | `(attachment_id)` | Return attachment metadata dict, or None if not found. | [src](../../../core/services/attachment_service.py#L577) |
| function | `list_attachments` | `(session_id, limit=…)` | Return recent attachments for session, newest first. | [src](../../../core/services/attachment_service.py#L595) |
| function | `image_data_url` | `(attachment_id)` | `data:`-URL til et billede — modellens EGNE øjne (2026-09-06). | [src](../../../core/services/attachment_service.py#L614) |
| function | `_looks_like_document` | `(local_path)` | Billig præ-check (kun de første bytes) så almindelige binære ikke læses to gange. | [src](../../../core/services/attachment_service.py#L640) |
| function | `read_attachment_content` | `(attachment_id, question=…)` | Read attachment content for Jarvis. | [src](../../../core/services/attachment_service.py#L650) |
| function | `validate_send_path` | `(path)` | Return (ok, error_message) for outbound file send. | [src](../../../core/services/attachment_service.py#L779) |

## `core/services/attachment_topology_signal_tracking.py`
_Attachment-topology signal tracking — migrated onto signal_tracking_framework._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `track_runtime_attachment_topology_signals_for_visible_turn` | `(*, session_id, run_id)` | — | [src](../../../core/services/attachment_topology_signal_tracking.py#L44) |
| function | `refresh_runtime_attachment_topology_signal_statuses` | `()` | — | [src](../../../core/services/attachment_topology_signal_tracking.py#L81) |
| function | `build_runtime_attachment_topology_signal_surface` | `(*, limit=…)` | — | [src](../../../core/services/attachment_topology_signal_tracking.py#L85) |
| function | `_extract_attachment_topology_candidates` | `(*, run_id)` | — | [src](../../../core/services/attachment_topology_signal_tracking.py#L89) |
| function | `_build_candidate` | `(*, domain_key, relation_continuity, meaning, witness, chronicle_brief, metabolism, self_narrative, temperament, forgetting_candidate)` | — | [src](../../../core/services/attachment_topology_signal_tracking.py#L181) |
| function | `_with_surface_view` | `(item)` | — | [src](../../../core/services/attachment_topology_signal_tracking.py#L283) |
| function | `_attachment_topology_surface_extra` | `(summary, latest)` | — | [src](../../../core/services/attachment_topology_signal_tracking.py#L305) |
| function | `_derive_attachment_weight` | `(*, relation_weight, meaning_weight, witness_status, witness_persistence, brief_weight, metabolism_weight, narrative_weight, temperament_weight, forgetting_state)` | — | [src](../../../core/services/attachment_topology_signal_tracking.py#L327) |
| function | `_derive_attachment_state` | `(*, weight, witness_status, metabolism_state)` | — | [src](../../../core/services/attachment_topology_signal_tracking.py#L363) |
| function | `_attachment_summary` | `(*, focus, attachment_state, attachment_weight, forgetting_candidate)` | — | [src](../../../core/services/attachment_topology_signal_tracking.py#L371) |
| function | `_domain_key` | `(canonical_key)` | — | [src](../../../core/services/attachment_topology_signal_tracking.py#L399) |
| function | `_humanize_focus` | `(value)` | — | [src](../../../core/services/attachment_topology_signal_tracking.py#L406) |
| function | `_anchor` | `(item)` | — | [src](../../../core/services/attachment_topology_signal_tracking.py#L411) |
| function | `_find_support_value` | `(summary, key, default=…)` | — | [src](../../../core/services/attachment_topology_signal_tracking.py#L419) |
| function | `_merge_fragments` | `(*parts)` | — | [src](../../../core/services/attachment_topology_signal_tracking.py#L431) |
| function | `_stronger_confidence` | `(*values)` | — | [src](../../../core/services/attachment_topology_signal_tracking.py#L443) |

## `core/services/attention_blink_test.py`
_Attention Blink Test — capacity-limit measurement (Experiment 5: Serial consciousness)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `run_attention_blink_test_if_due` | `()` | Check cadence gate and launch test in background thread if due. | [src](../../../core/services/attention_blink_test.py#L33) |
| function | `build_attention_profile_surface` | `()` | MC surface for attention blink experiment. | [src](../../../core/services/attention_blink_test.py#L52) |
| function | `_run_test_body` | `()` | Full test: measure T1, inject T1 burst, wait 30s, inject T2, compare. | [src](../../../core/services/attention_blink_test.py#L87) |
| function | `_compute_blink_ratio` | `(t1, t2)` | T2 total intensity / T1 total intensity. Clamped 0-2. | [src](../../../core/services/attention_blink_test.py#L142) |
| function | `_interpret_blink_ratio` | `(ratio)` | < 0.7 → serial/blink-prone, >= 0.7 → parallel/blink-resistant. | [src](../../../core/services/attention_blink_test.py#L151) |

## `core/services/attention_budget.py`
_Adaptive attention economy — bounded context budgeting for prompt assembly._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `SectionBudget` | `` | Budget for a single prompt section. | [src](../../../core/services/attention_budget.py#L23) |
| class | `AttentionBudget` | `` | Complete attention budget for a prompt assembly path. | [src](../../../core/services/attention_budget.py#L32) |
| function | `get_attention_budget` | `(profile)` | Get a named attention budget profile. | [src](../../../core/services/attention_budget.py#L213) |
| class | `SectionResult` | `` | Result of attempting to include a section under budget. | [src](../../../core/services/attention_budget.py#L231) |
| class | `AttentionTrace` | `` | Observable trace of what was included/omitted and why. | [src](../../../core/services/attention_budget.py#L243) |
| method | `AttentionTrace.included_sections` | `(self)` | — | [src](../../../core/services/attention_budget.py#L257) |
| method | `AttentionTrace.omitted_sections` | `(self)` | — | [src](../../../core/services/attention_budget.py#L261) |
| method | `AttentionTrace.trimmed_sections` | `(self)` | — | [src](../../../core/services/attention_budget.py#L265) |
| method | `AttentionTrace.summary` | `(self)` | — | [src](../../../core/services/attention_budget.py#L268) |
| function | `apply_section_budget` | `(*, name, content, budget)` | Apply a section budget to content. | [src](../../../core/services/attention_budget.py#L297) |
| function | `build_micro_cognitive_frame` | `()` | Build a ~150 char micro cognitive frame for compact visible prompts. | [src](../../../core/services/attention_budget.py#L391) |
| function | `select_sections_under_budget` | `(*, budget, sections)` | Select and trim sections to fit within the attention budget. | [src](../../../core/services/attention_budget.py#L435) |
| function | `build_attention_budget_surface` | `()` | Mission Control surface — read-only meta-projection. | [src](../../../core/services/attention_budget.py#L541) |

## `core/services/attention_contour.py`
_Attention Contour — shape of attention._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_maal` | `()` | (tråd, rytme) — tomme dicts når kilderne ikke kan læses. | [src](../../../core/services/attention_contour.py#L64) |
| function | `_form` | `(traad, rytme)` | (ord, grundlag) — ordet skal kunne føres tilbage til sit tal. | [src](../../../core/services/attention_contour.py#L81) |
| function | `get_attention_shape` | `()` | Formen lige nu. Samme input giver samme svar — hver gang. | [src](../../../core/services/attention_contour.py#L110) |
| function | `describe_attention` | `()` | — | [src](../../../core/services/attention_contour.py#L115) |
| function | `format_attention_for_prompt` | `()` | — | [src](../../../core/services/attention_contour.py#L119) |
| function | `build_attention_contour_surface` | `()` | — | [src](../../../core/services/attention_contour.py#L123) |

## `core/services/attributed_git_commit.py`
_Execute Git commits with canonical attribution and no staging side effects._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `AttributedCommitResult` | `` | Process result plus the resulting commit hash when successful. | [src](../../../core/services/attributed_git_commit.py#L21) |
| function | `_git` | `(repo, *args, timeout, env=…)` | — | [src](../../../core/services/attributed_git_commit.py#L35) |
| function | `_linjer` | `(tekst)` | Beskeden som git gemmer den: uden tomme linjer og hale-mellemrum. | [src](../../../core/services/attributed_git_commit.py#L53) |
| function | `_besked_afveg` | `(root, *, sendt, timeout)` | Staar der i repoet det vi bad om? Tom streng = ingen afvigelse fundet. | [src](../../../core/services/attributed_git_commit.py#L58) |
| function | `normalize_repo_path` | `(path, *, repo=…)` | Normalize a user/tool path into a clean repo-relative POSIX path. | [src](../../../core/services/attributed_git_commit.py#L105) |
| function | `validate_explicit_paths` | `(paths, *, repo=…)` | Validate explicit file paths for shared-worktree commit safety. | [src](../../../core/services/attributed_git_commit.py#L124) |
| function | `foreign_staged_paths` | `(repo, selected, *, timeout=…)` | Return paths currently staged in the index outside ``selected``. | [src](../../../core/services/attributed_git_commit.py#L176) |
| function | `_verify_staged_paths` | `(repo, paths, *, timeout)` | — | [src](../../../core/services/attributed_git_commit.py#L199) |
| function | `commit_with_attribution` | `(*, repo, message, attribution, paths=…, author=…, timeout=…, amend=…)` | Commit already-staged content with canonical audit trailers. | [src](../../../core/services/attributed_git_commit.py#L222) |

## `core/services/auth_profile_scan.py`
_Shared scanner for multi-profile provider auth slots._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_is_account_profile` | `(profile)` | True only for real account profiles (default, account2, account3, …). | [src](../../../core/services/auth_profile_scan.py#L45) |
| function | `_copy` | `(snapshot)` | Returnér en frisk kopi — kaldere må ikke dele mutérbare cache-objekter. | [src](../../../core/services/auth_profile_scan.py#L108) |
| function | `clear_cache` | `()` | Drop the auth snapshot (test helper + explicit invalidation). | [src](../../../core/services/auth_profile_scan.py#L113) |
| function | `_do_scan` | `()` | Byg ``{provider: [ready profiles]}`` med ÉT mappe-scan. Ingen lås her. | [src](../../../core/services/auth_profile_scan.py#L137) |
| function | `auth_snapshot` | `()` | Scan alle auth-profilmapper ÉN gang → ``{provider: [ready profiles]}``. | [src](../../../core/services/auth_profile_scan.py#L179) |
| function | `_profiles_root` | `()` | Return the auth/profiles directory (honoring JARVIS_CONFIG_DIR). | [src](../../../core/services/auth_profile_scan.py#L258) |
| function | `_is_keyless` | `(provider)` | True if the provider needs no per-profile credentials. | [src](../../../core/services/auth_profile_scan.py#L265) |
| function | `_sort_default_first` | `(profiles)` | — | [src](../../../core/services/auth_profile_scan.py#L285) |
| function | `ready_profiles_for` | `(provider)` | Return profiles with ready credentials for ``provider``. | [src](../../../core/services/auth_profile_scan.py#L290) |

## `core/services/auto_code_review.py`
_Auto code-review heuristic for git-commit proposals._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_git_diff_stats` | `(repo, files)` | Return per-file added/removed line counts for the staged or unstaged diff. | [src](../../../core/services/auto_code_review.py#L36) |
| function | `_scope_for_path` | `(p)` | — | [src](../../../core/services/auto_code_review.py#L72) |
| function | `review_pending_commit` | `(*, repo_root, files, message, rationale)` | — | [src](../../../core/services/auto_code_review.py#L77) |
| function | `review_pending_commit_gated` | `(**kwargs)` | Som review_pending_commit, men GOVERNET af Centralen (COGNITIVE, cluster='commit') | [src](../../../core/services/auto_code_review.py#L168) |

## `core/services/auto_continuation.py`
_Kæde-tallet for genoptagelser — og registeret over løkkens udfald._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `Beslutning` | `` | Svaret, med grunden. Grunden er ikke pynt — den skal i loggen, så en | [src](../../../core/services/auto_continuation.py#L58) |
| function | `noter_udfald` | `(run_id, exit_reason, session_id=…)` | Noter under BEGGE noegler: runnets eget id og sessionen. | [src](../../../core/services/auto_continuation.py#L90) |
| function | `glem_session_udfald` | `(session_id)` | Glem sessionens udfald — kaldes naar en NY tur starter. | [src](../../../core/services/auto_continuation.py#L117) |
| function | `hent_udfald` | `(run_id, session_id=…)` | Udfaldet for et run — slaa op paa run-id, og fald tilbage paa sessionen. | [src](../../../core/services/auto_continuation.py#L134) |
| function | `kaede_nr` | `(session_id, run_id=…)` | Hvor mange gange er DENNE samtale allerede genoptaget? | [src](../../../core/services/auto_continuation.py#L153) |
| function | `noter_brugerbesked` | `(session_id)` | Brugeren skrev selv. Bruges til at afgøre om han tog over MENS et run | [src](../../../core/services/auto_continuation.py#L200) |

