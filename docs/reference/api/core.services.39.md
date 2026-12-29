# `core.services.39` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `core/services/visible_content_phases.py`
_Incremental content roles shared by every visible provider and persistence._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `ContentPhaseStream` | `` | Hold only a possible declaration prefix; emit ordinary text immediately. | [src](../../../core/services/visible_content_phases.py#L22) |
| method | `ContentPhaseStream.__init__` | `(self)` | — | [src](../../../core/services/visible_content_phases.py#L25) |
| method | `ContentPhaseStream._emit` | `(self, text, *, final=…)` | Apply the same opening veto as the wire before locking the saved answer. | [src](../../../core/services/visible_content_phases.py#L34) |
| method | `ContentPhaseStream.feed` | `(self, text)` | — | [src](../../../core/services/visible_content_phases.py#L50) |
| method | `ContentPhaseStream.feed_events` | `(self, text)` | Som ``feed``, men bevarer deklarationen som hændelse: ``('marker', fase, '')``. | [src](../../../core/services/visible_content_phases.py#L53) |
| method | `ContentPhaseStream.flush_events` | `(self)` | — | [src](../../../core/services/visible_content_phases.py#L105) |
| method | `ContentPhaseStream.flush` | `(self)` | — | [src](../../../core/services/visible_content_phases.py#L109) |
| function | `project_work_blocks` | `(blocks)` | Persist explicit partials without inferring terminality from their position. | [src](../../../core/services/visible_content_phases.py#L113) |
| class | `WorkContentProjection` | `` | Canonical source-order work blocks, using the same incremental content parser. | [src](../../../core/services/visible_content_phases.py#L127) |
| method | `WorkContentProjection.__init__` | `(self)` | — | [src](../../../core/services/visible_content_phases.py#L135) |
| method | `WorkContentProjection.tekst_blok_id` | `(self)` | Identiteten på den tekstblok næste tekst lander i. | [src](../../../core/services/visible_content_phases.py#L156) |
| method | `WorkContentProjection._bind_flader` | `(self, index)` | Bind nyankomne markører til netop denne blok (``nr`` = plads I blokken). | [src](../../../core/services/visible_content_phases.py#L171) |
| method | `WorkContentProjection._stamp` | `(self, block)` | — | [src](../../../core/services/visible_content_phases.py#L188) |
| method | `WorkContentProjection._append` | `(self, events)` | Anvend parserhændelser i rækkefølge; ``answer_span_state`` opdateres pr. HÆNDELSE. | [src](../../../core/services/visible_content_phases.py#L193) |
| method | `WorkContentProjection._graense_sat` | `(self)` | Er turens svargrænse allerede etableret? Den første markør vinder. | [src](../../../core/services/visible_content_phases.py#L231) |
| method | `WorkContentProjection._notér_dublet` | `(self)` | Mål om beskeden nu bærer gentaget tekst. Rører intet. | [src](../../../core/services/visible_content_phases.py#L236) |
| method | `WorkContentProjection.add_text` | `(self, text)` | — | [src](../../../core/services/visible_content_phases.py#L249) |
| method | `WorkContentProjection.start_round` | `(self)` | — | [src](../../../core/services/visible_content_phases.py#L253) |
| method | `WorkContentProjection._tool_block` | `(self, kind, tid, key)` | — | [src](../../../core/services/visible_content_phases.py#L264) |
| method | `WorkContentProjection.announce_tool` | `(self, call, *, round_key=…)` | — | [src](../../../core/services/visible_content_phases.py#L269) |
| method | `WorkContentProjection.add_thinking` | `(self, text)` | — | [src](../../../core/services/visible_content_phases.py#L306) |
| method | `WorkContentProjection.settle_tools` | `(self, calls, results)` | — | [src](../../../core/services/visible_content_phases.py#L312) |
| method | `WorkContentProjection.mark` | `(self)` | Hvor projektionen står FØR et forsøg på en runde (til C11-kassering ved retry). | [src](../../../core/services/visible_content_phases.py#L333) |
| method | `WorkContentProjection.discard_since` | `(self, mark)` | Kassér alt et fejlet forsøg har streamet siden ``mark`` — tekst, tænkning og parserstate. | [src](../../../core/services/visible_content_phases.py#L343) |
| method | `WorkContentProjection.mark_forced_round` | `(self)` | Markér at et værn tvang endnu en runde: tekst indtil her var et afvist løfte. | [src](../../../core/services/visible_content_phases.py#L365) |
| method | `WorkContentProjection.flush_pending` | `(self)` | Læg det parseren og ekko-filteret endnu holder ind i blokkene. Idempotent. | [src](../../../core/services/visible_content_phases.py#L375) |
| method | `WorkContentProjection.declared_closing_answer` | `(self, reject=…)` | Modellens egen deklarerede besvarelse, ellers ''. | [src](../../../core/services/visible_content_phases.py#L380) |
| method | `WorkContentProjection.toolless_closing_answer` | `(self, reject=…)` | Svaret når modellen lukkede arbejdet med en tekstrunde uden værktøjskald og UDEN markør. | [src](../../../core/services/visible_content_phases.py#L408) |
| method | `WorkContentProjection.stamp_closing_boundary` | `(self)` | Stempl det bekræftede svar som runtime'ens terminale svargrænse. | [src](../../../core/services/visible_content_phases.py#L442) |
| method | `WorkContentProjection.snapshot` | `(self)` | — | [src](../../../core/services/visible_content_phases.py#L456) |

## `core/services/visible_delivery.py`
_Runtime-owned, tool-free final answer delivery after continuation policy closes._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `DeliveryCommit` | `` | — | [src](../../../core/services/visible_delivery.py#L18) |
| method | `DeliveryCommit.close_work` | `(cls, *, reason)` | — | [src](../../../core/services/visible_delivery.py#L22) |
| class | `DeliveryDelta` | `` | — | [src](../../../core/services/visible_delivery.py#L29) |
| class | `DeliveryHeartbeat` | `` | — | [src](../../../core/services/visible_delivery.py#L34) |
| class | `DeliveryResult` | `` | — | [src](../../../core/services/visible_delivery.py#L39) |
| function | `stream_delivery` | `(run, *, commit, base_messages, exchanges, controller=…, provider_stream=…, provider=…, model=…, empty_fallback=…)` | Generate a fresh answer with the selected visible provider/model, without tools. | [src](../../../core/services/visible_delivery.py#L43) |
| function | `complete_delivery` | `(run, *, turn, outcome, controller, work_text, reason, base_messages=…, exchanges=…, tool_scope=…, provider=…, model=…, empty_fallback=…)` | Shared runtime exit: close policy, stream delivery, retain canonical bytes. | [src](../../../core/services/visible_delivery.py#L201) |

## `core/services/visible_delivery_adapters.py`
_Tool-free delivery adapters for visible providers outside follow-up dispatch._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `stream_openai_delivery` | `(*, model, base_messages, exchanges, trailing_messages, tool_definitions=…, run_id=…, session_id=…, **kwargs)` | Use the same native Responses transport/auth as OpenAI's first pass. | [src](../../../core/services/visible_delivery_adapters.py#L7) |
| function | `stream_phase1_delivery` | `(*, model, base_messages, **kwargs)` | The local deterministic development provider never has tool authority. | [src](../../../core/services/visible_delivery_adapters.py#L61) |

## `core/services/visible_first_pass_output.py`
_Én synlig grænse for første modelsvar._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `FirstPassOutputFilter` | `` | Filtrér capability-markup, DSML og synlige runtime-markører — i den rækkefølge. | [src](../../../core/services/visible_first_pass_output.py#L50) |
| method | `FirstPassOutputFilter.__init__` | `(self, kilder=…)` | — | [src](../../../core/services/visible_first_pass_output.py#L53) |
| method | `FirstPassOutputFilter._dsml` | `(self, text)` | — | [src](../../../core/services/visible_first_pass_output.py#L70) |
| method | `FirstPassOutputFilter._halv` | `(self, text)` | Fjern den halve DSL-form: navnet og de rå tags — men BEHOLD indholdet. | [src](../../../core/services/visible_first_pass_output.py#L82) |
| method | `FirstPassOutputFilter.feed` | `(self, text)` | — | [src](../../../core/services/visible_first_pass_output.py#L117) |
| method | `FirstPassOutputFilter.fundet` | `(self)` | Citation-markører fundet i strømmen. | [src](../../../core/services/visible_first_pass_output.py#L131) |
| method | `FirstPassOutputFilter.flush` | `(self)` | — | [src](../../../core/services/visible_first_pass_output.py#L140) |

## `core/services/visible_first_pass_pump.py`
_Worker-thread pump for the first visible model stream._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `pump_first_pass` | `(run, *, controller, tool_scope, loop, queue, sentinel, stream_fn=…)` | — | [src](../../../core/services/visible_first_pass_pump.py#L10) |

## `core/services/visible_first_pass_results.py`
_Publish first-pass tool outcomes before post-tool prompt assembly._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `surface_tool_result` | `(sr, status=…)` | Close one measured call immediately before its terminal UI fact. | [src](../../../core/services/visible_first_pass_results.py#L18) |
| function | `_ejer_kan_svare` | `(run)` | Er der et menneske i den anden ende af DENNE kørsel? | [src](../../../core/services/visible_first_pass_results.py#L42) |
| function | `publish_first_pass_results` | `(results, *, run, step_counter, out, ptc_register=…)` | Resolve approvals and publish terminal UI facts; do not persist transcript. | [src](../../../core/services/visible_first_pass_results.py#L72) |

## `core/services/visible_first_pass_text.py`
_Akkumuleret first-pass-tekst med indbygget degenerations-vagt._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `FirstPassText` | `` | Samler first-pass-tekst og siger til når den degenererer. | [src](../../../core/services/visible_first_pass_text.py#L31) |
| method | `FirstPassText.text` | `(self)` | — | [src](../../../core/services/visible_first_pass_text.py#L39) |
| method | `FirstPassText.__len__` | `(self)` | — | [src](../../../core/services/visible_first_pass_text.py#L42) |
| method | `FirstPassText.__bool__` | `(self)` | — | [src](../../../core/services/visible_first_pass_text.py#L45) |
| method | `FirstPassText.feed` | `(self, delta)` | Tilføj en delta. Returnér (degenereret, årsag). | [src](../../../core/services/visible_first_pass_text.py#L48) |

## `core/services/visible_followup.py`
_Provider-neutral agentic follow-up dispatcher._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `supported_followup_providers` | `()` | Provider ids with a working follow-up adapter. | [src](../../../core/services/visible_followup.py#L129) |
| function | `stream_visible_followup` | `(*, provider, model, base_messages, exchanges, tool_definitions=…, round_index=…, thinking_mode=…, temperature=…, top_p=…, tool_choice=…, run_id=…, session_id=…, autonomous=…, trailing_messages=…, delivery_only=…)` | Dispatch to the provider's follow-up adapter; yield FollowupEvents. | [src](../../../core/services/visible_followup.py#L139) |
| function | `synthesize_nonthinking_rescue` | `(*, provider, model, base_messages, exchanges)` | Sidste-udvejs synteseturn der OMGÅR DeepSeek #1453 (tom completion efter | [src](../../../core/services/visible_followup.py#L279) |
| function | `synthesize_final_answer` | `(*, provider, model, base_messages, exchanges, on_delta=…)` | HARNESS-FINALIZE lag 2b (Bjørn 4. jul, provider-AGNOSTISK): ét tool-FRIT | [src](../../../core/services/visible_followup.py#L367) |
| function | `synthesize_continuation` | `(*, provider, model, base_messages, exchanges, partial_text, continuation_instruction=…)` | CUT-OFF-FORTSÆTTELSE (2026-08-20): når provideren lukkede streamen med | [src](../../../core/services/visible_followup.py#L464) |
| function | `agentic_round_retry_enabled` | `()` | Er rund-niveau stream-retry (Fase 1) slået til? Default False. | [src](../../../core/services/visible_followup.py#L571) |
| function | `provider_failover_enabled` | `()` | Er visible-lane provider-failover (Fase 3, spec §11.2) slået til? Default False. | [src](../../../core/services/visible_followup.py#L615) |
| function | `plan_failover_target` | `(current_provider, current_model, *, has_tools=…, has_exchanges=…, candidate=…)` | Evaluér capability-kompatibilitet for failover via :mod:`provider_adapter`. | [src](../../../core/services/visible_followup.py#L634) |
| function | `pick_failover_target` | `(current_provider, current_model, *, has_tools=…, has_exchanges=…)` | Vælg en capability-verificeret fallback-provider for RESTEN af denne tur. | [src](../../../core/services/visible_followup.py#L703) |
| function | `apply_failover_exchanges` | `(exchanges, *, from_provider, from_model, to_provider, to_model, has_tools=…, strict=…)` | Oversæt ``exchanges`` ved failover ud fra kilde- og mål-profil. | [src](../../../core/services/visible_followup.py#L741) |
| function | `inject_fault` | `(shape, *, partial_deltas=…, drop_as_exception=…, http_status=…, fire_once=…, fail_times=…, recover_text=…)` | Registrér en fejl-injektion for NÆSTE ``stream_visible_followup``-kald. | [src](../../../core/services/visible_followup.py#L791) |
| function | `clear_faults` | `()` | Fjern enhver aktiv injektion. Idempotent. TEST-ONLY. | [src](../../../core/services/visible_followup.py#L837) |
| class | `fault_injection` | `` | Context-manager der registrerer en injektion + RYDDER den ved exit | [src](../../../core/services/visible_followup.py#L844) |
| method | `fault_injection.__init__` | `(self, shape, **kwargs)` | — | [src](../../../core/services/visible_followup.py#L854) |
| method | `fault_injection.__enter__` | `(self)` | — | [src](../../../core/services/visible_followup.py#L858) |
| method | `fault_injection.__exit__` | `(self, *_exc)` | — | [src](../../../core/services/visible_followup.py#L862) |
| function | `_maybe_inject_fault` | `(round_index)` | Prod-no-op hook: returnér en event-iterator hvis en injektion er aktiv, | [src](../../../core/services/visible_followup.py#L867) |
| function | `_yield_injected_fault` | `(fault, round_index)` | Generér event-strømmen for en given injektion (test-only). | [src](../../../core/services/visible_followup.py#L900) |

## `core/services/visible_followup_adapter_utils.py`
_Shared followup image and trace helpers._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_billed_besked` | `(tr)` | Pixels som en user-besked — eller None naar resultatet ikke bar et billede. | [src](../../../core/services/visible_followup_adapter_utils.py#L6) |
| function | `_billeder_efter_tool_svarene` | `(messages, billeder)` | Laeg billederne EFTER alle tool-svarene i runden, ikke mellem dem. | [src](../../../core/services/visible_followup_adapter_utils.py#L25) |
| function | `_dt_ind` | `(session_id, tekst)` | Notér én delta i delta-sporets punkt «ind» — fra UDBYDEREN. | [src](../../../core/services/visible_followup_adapter_utils.py#L57) |
| function | `normalize_assistant_tool_calls` | `(tool_calls)` | Normalize assistant tool_calls to match the OpenAI chat-completions | [src](../../../core/services/visible_followup_adapter_utils.py#L89) |

## `core/services/visible_followup_adapters.py`
_Per-provider follow-up adapters (split from ``visible_followup.py``)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `OllamaFollowupAdapter` | `` | Follow-up via Ollama's ``/api/chat`` streaming NDJSON endpoint. | [src](../../../core/services/visible_followup_adapters.py#L57) |
| method | `OllamaFollowupAdapter._normalize_tool_calls` | `(self, tool_calls)` | Replay tool_calls — men REPARÉR afkortede/malformede argument-strenge først. | [src](../../../core/services/visible_followup_adapters.py#L80) |
| method | `OllamaFollowupAdapter._repair_arguments` | `(container)` | Hvis container['arguments'] er en STRENG der ikke er gyldig JSON → erstat med {}. | [src](../../../core/services/visible_followup_adapters.py#L106) |
| method | `OllamaFollowupAdapter._compact_exchanges` | `(self, exchanges)` | Bound Ollama follow-up replay so long tool loops do not 400. | [src](../../../core/services/visible_followup_adapters.py#L131) |
| method | `OllamaFollowupAdapter._serialize_exchanges` | `(self, exchanges)` | Replay exchanges as structured assistant + role=tool messages. | [src](../../../core/services/visible_followup_adapters.py#L192) |
| method | `OllamaFollowupAdapter.stream_followup` | `(self, *, model, base_messages, exchanges, tool_definitions=…, round_index=…, thinking_mode=…, temperature=…, top_p=…, trailing_messages=…, run_id=…)` | — | [src](../../../core/services/visible_followup_adapters.py#L257) |
| class | `OpenAICompatFollowupAdapter` | `` | Follow-up via OpenAI-compatible ``/chat/completions`` SSE streams. | [src](../../../core/services/visible_followup_adapters.py#L623) |
| method | `OpenAICompatFollowupAdapter.__init__` | `(self, *, provider_id)` | — | [src](../../../core/services/visible_followup_adapters.py#L633) |
| method | `OpenAICompatFollowupAdapter._normalize_assistant_tool_calls` | `(self, tool_calls)` | — | [src](../../../core/services/visible_followup_adapters.py#L636) |
| method | `OpenAICompatFollowupAdapter._build_request` | `(self, **kwargs)` | — | [src](../../../core/services/visible_followup_adapters.py#L640) |
| method | `OpenAICompatFollowupAdapter._serialize_exchanges` | `(self, exchanges)` | Turn accumulated exchanges into OpenAI-compat tool messages. | [src](../../../core/services/visible_followup_adapters.py#L644) |
| method | `OpenAICompatFollowupAdapter.stream_followup` | `(self, *, model, base_messages, exchanges, tool_definitions=…, round_index=…, thinking_mode=…, temperature=…, top_p=…, tool_choice=…, run_id=…, session_id=…, autonomous=…, trailing_messages=…, _length_retry=…)` | — | [src](../../../core/services/visible_followup_adapters.py#L706) |

## `core/services/visible_followup_codex_adapter.py`
_Codex Responses API followup adapter._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `CodexFollowupAdapter` | `` | Follow-up via the OpenAI Codex Responses API (chatgpt.com/backend-api). | [src](../../../core/services/visible_followup_codex_adapter.py#L10) |
| method | `CodexFollowupAdapter._build_input` | `(self, base_messages, exchanges, *, trailing_messages=…)` | — | [src](../../../core/services/visible_followup_codex_adapter.py#L24) |
| method | `CodexFollowupAdapter.stream_followup` | `(self, *, model, base_messages, exchanges, tool_definitions=…, round_index=…, thinking_mode=…, trailing_messages=…)` | — | [src](../../../core/services/visible_followup_codex_adapter.py#L66) |

## `core/services/visible_followup_events.py`
_Follow-up event/carrier types + the adapter protocol (split from_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_observe_malformed_stream_payload` | `(provider, model, round_index, *, ended_malformed, detail=…)` | A11 (spec §11.1): followup-adapterens NDJSON/SSE-decoder mødte en malformet | [src](../../../core/services/visible_followup_events.py#L21) |
| class | `FollowupDelta` | `` | A chunk of prose produced by the model during this follow-up round. | [src](../../../core/services/visible_followup_events.py#L50) |
| class | `FollowupReasoningDelta` | `` | A chunk of REASONING (thinking-mode trace) streamed token-for-token. | [src](../../../core/services/visible_followup_events.py#L57) |
| class | `FollowupToolCalls` | `` | Model requested one or more additional tool calls in this round. | [src](../../../core/services/visible_followup_events.py#L67) |
| class | `FollowupDone` | `` | The model finished this round (may have emitted text, tool calls, or both). | [src](../../../core/services/visible_followup_events.py#L74) |
| class | `FollowupFailed` | `` | The round failed before completing (network error, HTTP 5xx, timeout, etc.). | [src](../../../core/services/visible_followup_events.py#L101) |
| class | `ToolResult` | `` | One executed tool's output, keyed back to the model's original tool_call. | [src](../../../core/services/visible_followup_events.py#L130) |
| function | `er_fejlstatus` | `(status)` | — | [src](../../../core/services/visible_followup_events.py#L172) |
| class | `ToolExchange` | `` | One round of tool-calling: the assistant's tool_calls + the executed results. | [src](../../../core/services/visible_followup_events.py#L177) |
| class | `FollowupAdapter` | `` | — | [src](../../../core/services/visible_followup_events.py#L215) |
| method | `FollowupAdapter.stream_followup` | `(self, *, model, base_messages, exchanges, tool_definitions=…, round_index=…)` | — | [src](../../../core/services/visible_followup_events.py#L218) |

## `core/services/visible_followup_lean.py`
_Lean agentic-round-prompt transform + kill-switch (split from_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_split_on_double_newline` | `(text)` | Split en sammensat besked i blokke på ``\n\n`` (assembly-join-grænsen). | [src](../../../core/services/visible_followup_lean.py#L80) |
| function | `_lean_strip_user_message` | `(text)` | Skær den tunge per-turn-hale af ÉN bruger-besked, men bevar de load-bearing | [src](../../../core/services/visible_followup_lean.py#L85) |
| function | `build_lean_base_messages` | `(base_messages)` | Producér en LEAN udgave af ``base_messages`` til agentiske runder ≥2. | [src](../../../core/services/visible_followup_lean.py#L143) |
| function | `agentic_lean_prompt_enabled` | `()` | Er lean agentic-round-prompt (runde ≥2, spec §4.7) slået til? Default True. | [src](../../../core/services/visible_followup_lean.py#L255) |

## `core/services/visible_followup_recovery.py`
_Recovery and final observation of empty post-tool completions._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `real_answer` | `(text)` | Strip protocol placeholders before assessing a visible answer. | [src](../../../core/services/visible_followup_recovery.py#L4) |
| function | `record_empty_completion` | `(run, exchanges, rounds)` | Observe the exhausted run and choose its existing user-facing fallback. | [src](../../../core/services/visible_followup_recovery.py#L10) |
| function | `empty_completion_fallback` | `(run, exchanges, rounds, *, pending_ask, answer, status)` | Observe exhausted work and reserve the note for an empty interactive delivery. | [src](../../../core/services/visible_followup_recovery.py#L40) |
| function | `empty_reply_nudge` | `(*, text, after_tools, already_tried, last_round, pending, finish_reason)` | One model opportunity, never a tool replay or extension of the run budget. | [src](../../../core/services/visible_followup_recovery.py#L48) |

## `core/services/visible_followup_request.py`
_OpenAI-compatible followup request construction, extracted without layout changes._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `build_request` | `(self, *, model, messages, tool_definitions, temperature=…, top_p=…, tool_choice=…, extra_body=…, spor=…)` | — | [src](../../../core/services/visible_followup_request.py#L6) |

## `core/services/visible_followup_results.py`
_Runde-resultater → `ToolResult` til modellens naeste runde og til den gemte tur._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_nudge` | `()` | The runtime nudge, worded from the SAME numbers as the workflow contract. | [src](../../../core/services/visible_followup_results.py#L29) |
| function | `_billede` | `(result)` | — | [src](../../../core/services/visible_followup_results.py#L51) |
| function | `to_followup_results` | `(tool_calls, round_results, resolved_texts, *, source_run_id=…, source_session_id=…)` | — | [src](../../../core/services/visible_followup_results.py#L56) |
| function | `_model_projection` | `(result)` | Modelkanalen ved klassificeret eller ukendt kilde: ALTID afvisning. | [src](../../../core/services/visible_followup_results.py#L134) |
| function | `_empty_output` | `(result)` | Match the runtime marker, including cached and fenced web results. | [src](../../../core/services/visible_followup_results.py#L156) |
| function | `med_react_nudge` | `(results)` | PROMPT-kopien: samme resultater, men det sidste baerer ReAct-nudgen. | [src](../../../core/services/visible_followup_results.py#L168) |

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
| function | `stream_visible_model` | `(*, message, provider, model, session_id=…, controller=…, thinking_mode=…)` | — | [src](../../../core/services/visible_model.py#L344) |
| function | `available_ollama_models_for_visible_target` | `()` | — | [src](../../../core/services/visible_model.py#L421) |
| function | `_build_visible_input` | `(message, *, session_id, provider=…, model=…, caller_phase=…)` | — | [src](../../../core/services/visible_model.py#L477) |
| function | `_giv_modellen_oejne` | `(messages, *, session_id, model)` | Sæt billed-blokke på den sidste user-besked. Self-safe: fejl → uændret. | [src](../../../core/services/visible_model.py#L576) |
| function | `_build_visible_chat_messages_for_github` | `(message, *, session_id, provider=…, model=…)` | Build OpenAI chat-completions messages for the visible lane. | [src](../../../core/services/visible_model.py#L609) |
| function | `_split_dynamic_tail` | `(instruction)` | Separate volatile runtime instructions without changing their role. | [src](../../../core/services/visible_model.py#L707) |
| function | `_is_current_user_turn` | `(message, current_text)` | Match the persisted current turn, not merely any user-role runtime item. | [src](../../../core/services/visible_model.py#L721) |
| function | `_insert_system_tail_before_current_user` | `(messages, tail)` | Keep volatile prompt sections cache-late while preserving system attribution. | [src](../../../core/services/visible_model.py#L740) |
| function | `_insert_typed_system_tail_before_current_user` | `(items, tail)` | — | [src](../../../core/services/visible_model.py#L753) |
| function | `_visible_system_instruction_for_provider` | `(*, provider, model, user_message, session_id)` | — | [src](../../../core/services/visible_model.py#L767) |
| function | `_member_context_user_id` | `()` | Known non-owner (or unknown nonempty id): never use the owner prompt. | [src](../../../core/services/visible_model.py#L777) |
| function | `_canonical_user_role` | `(uid)` | Rollen for et kanonisk ``users.user_id`` — "" naar den ikke kan bevises. | [src](../../../core/services/visible_model.py#L795) |
| function | `_is_canonical_owner_id` | `(uid)` | Er ``uid`` ejerens KANONISKE bruger-id (``users.user_id``) og ikke et Discord-id? | [src](../../../core/services/visible_model.py#L817) |
| function | `_build_visible_prompt_assembly` | `(*, provider, model, user_message, session_id, caller_phase=…)` | Return the full PromptAssembly (including structured transcript). | [src](../../../core/services/visible_model.py#L836) |

## `core/services/visible_model_adapters.py`
_Per-provider visible-lane adapters + auth/probe/readiness helpers._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_vm` | `()` | Return the ``visible_model`` facade module. | [src](../../../core/services/visible_model_adapters.py#L87) |
| function | `_normalize_github_models_model_id` | `(model)` | — | [src](../../../core/services/visible_model_adapters.py#L104) |
| function | `_github_model_matches_requested` | `(*, requested, candidate)` | — | [src](../../../core/services/visible_model_adapters.py#L117) |
| function | `_probe_github_copilot_model` | `(*, profile, model)` | — | [src](../../../core/services/visible_model_adapters.py#L137) |
| function | `_ensure_github_copilot_model_available` | `(*, profile, model)` | — | [src](../../../core/services/visible_model_adapters.py#L173) |
| function | `_set_github_visible_cooldown` | `(profile, ttl_minutes=…)` | — | [src](../../../core/services/visible_model_adapters.py#L195) |
| function | `_is_github_visible_cooled_down` | `(profile)` | — | [src](../../../core/services/visible_model_adapters.py#L206) |
| function | `_get_github_visible_cooldown_status` | `(profile)` | — | [src](../../../core/services/visible_model_adapters.py#L217) |
| function | `_stream_openai_compatible_model` | `(*, provider, model, message, session_id=…, controller=…, thinking_mode=…)` | Native SSE streaming for openai-compat providers (deepseek, groq, ...). | [src](../../../core/services/visible_model_adapters.py#L241) |
| function | `_run_openai_compatible_visible` | `(*, provider, model, message, session_id, extra_body=…)` | Shared entry point for openai-compat visible providers. | [src](../../../core/services/visible_model_adapters.py#L596) |
| function | `visible_execution_readiness` | `()` | — | [src](../../../core/services/visible_model_adapters.py#L717) |
| function | `_execute_phase1_model` | `(*, message, provider, model)` | — | [src](../../../core/services/visible_model_adapters.py#L875) |
| function | `_execute_openai_model` | `(*, message, model, session_id=…)` | — | [src](../../../core/services/visible_model_adapters.py#L892) |
| function | `_stream_openai_codex_model` | `(*, message, model, session_id=…, controller=…)` | Real token-by-token streaming for the openai-codex provider. | [src](../../../core/services/visible_model_adapters.py#L920) |
| function | `_execute_openai_codex_model` | `(*, message, model, session_id=…)` | — | [src](../../../core/services/visible_model_adapters.py#L1025) |
| function | `_build_openai_codex_visible_prompt` | `(*, message, model, session_id)` | — | [src](../../../core/services/visible_model_adapters.py#L1057) |
| function | `_execute_github_copilot_visible_model` | `(*, message, model, session_id=…)` | — | [src](../../../core/services/visible_model_adapters.py#L1075) |
| function | `_stream_openai_model` | `(*, message, model, session_id=…, controller=…)` | — | [src](../../../core/services/visible_model_adapters.py#L1162) |
| function | `_stream_github_copilot_model` | `(*, message, model, session_id=…, controller=…)` | — | [src](../../../core/services/visible_model_adapters.py#L1243) |
| function | `_load_openai_api_key` | `()` | — | [src](../../../core/services/visible_model_adapters.py#L1353) |
| function | `_load_openai_api_key_for_profile` | `(profile)` | — | [src](../../../core/services/visible_model_adapters.py#L1361) |
| function | `_resolve_openai_profile` | `()` | — | [src](../../../core/services/visible_model_adapters.py#L1371) |
| function | `_openai_profile_status` | `(profile)` | — | [src](../../../core/services/visible_model_adapters.py#L1389) |
| function | `_provider_profile_status` | `(*, provider, profile)` | — | [src](../../../core/services/visible_model_adapters.py#L1407) |
| function | `_provider_router_config` | `(*, provider)` | — | [src](../../../core/services/visible_model_adapters.py#L1423) |
| function | `_post_openai_responses` | `(*, payload, api_key, base_url=…)` | — | [src](../../../core/services/visible_model_adapters.py#L1433) |
| function | `_probe_openai_model` | `(*, profile, model)` | — | [src](../../../core/services/visible_model_adapters.py#L1450) |
| function | `_extract_output_text` | `(data)` | — | [src](../../../core/services/visible_model_adapters.py#L1521) |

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
| function | `_opløs` | `(model)` | Modelnavnet ollama faktisk kender. Fail-open. | [src](../../../core/services/visible_model_ollama.py#L286) |
| function | `_stream_ollama_model` | `(*, message, model, session_id=…, controller=…, thinking_mode=…)` | — | [src](../../../core/services/visible_model_ollama.py#L295) |
| function | `_probe_ollama_visible_target` | `(*, model, base_url)` | — | [src](../../../core/services/visible_model_ollama.py#L641) |
| function | `_build_ollama_prompt` | `(message, *, model, session_id)` | — | [src](../../../core/services/visible_model_ollama.py#L682) |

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
| class | `VisibleModelDelta` | `` | — | [src](../../../core/services/visible_model_types.py#L55) |
| class | `VisibleModelReasoningDelta` | `` | Én tanke-bid fra en thinking-model, UNDER første pas. | [src](../../../core/services/visible_model_types.py#L60) |
| class | `VisibleModelStreamDone` | `` | — | [src](../../../core/services/visible_model_types.py#L74) |
| class | `VisibleModelToolCalls` | `` | — | [src](../../../core/services/visible_model_types.py#L79) |
| class | `VisibleModelStreamCancelled` | `` | — | [src](../../../core/services/visible_model_types.py#L83) |
| class | `VisibleModelRateLimited` | `` | Visible-lanens provider er rate-limited (429) eller returnerede en | [src](../../../core/services/visible_model_types.py#L87) |
| method | `VisibleModelRateLimited.__init__` | `(self, *args, provider=…, model=…)` | — | [src](../../../core/services/visible_model_types.py#L94) |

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

