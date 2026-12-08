# `core.services.12` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `core/services/deep_reflection_slot.py`
_Deep Reflection Slot — real think-time, not tick-to-tick alert._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_storage_path` | `()` | — | [src](../../../core/services/deep_reflection_slot.py#L37) |
| function | `_reflection_dir` | `()` | — | [src](../../../core/services/deep_reflection_slot.py#L41) |
| function | `_load` | `()` | — | [src](../../../core/services/deep_reflection_slot.py#L45) |
| function | `_save` | `(data)` | — | [src](../../../core/services/deep_reflection_slot.py#L61) |
| function | `_chronicle_summary` | `()` | Pull last-24h visible runs + inner thought fragments. | [src](../../../core/services/deep_reflection_slot.py#L75) |
| function | `_active_dreams` | `()` | — | [src](../../../core/services/deep_reflection_slot.py#L123) |
| function | `_shadow_patterns` | `()` | — | [src](../../../core/services/deep_reflection_slot.py#L136) |
| function | `_signal_surfaces` | `()` | — | [src](../../../core/services/deep_reflection_slot.py#L149) |
| function | `_compose_prompt` | `(chronicle, dreams, shadow, signals)` | — | [src](../../../core/services/deep_reflection_slot.py#L196) |
| function | `_fallback_content` | `(chronicle, dreams, shadow, signals)` | Structural fallback if LLM is unavailable. | [src](../../../core/services/deep_reflection_slot.py#L224) |
| function | `_write_reflection_md` | `(reflection_id, text, sources)` | — | [src](../../../core/services/deep_reflection_slot.py#L248) |
| function | `run_reflection` | `()` | — | [src](../../../core/services/deep_reflection_slot.py#L271) |
| function | `_should_run_now` | `()` | — | [src](../../../core/services/deep_reflection_slot.py#L339) |
| function | `tick` | `(_seconds=…)` | — | [src](../../../core/services/deep_reflection_slot.py#L368) |
| function | `list_recent` | `(*, limit=…)` | — | [src](../../../core/services/deep_reflection_slot.py#L375) |
| function | `build_deep_reflection_surface` | `()` | — | [src](../../../core/services/deep_reflection_slot.py#L379) |
| function | `_surface_summary` | `(latest, all_items)` | — | [src](../../../core/services/deep_reflection_slot.py#L395) |
| function | `build_deep_reflection_prompt_section` | `()` | Surface newly completed deep reflection for 12h. | [src](../../../core/services/deep_reflection_slot.py#L404) |

## `core/services/deepseek_messages_adapter.py`
_Udgående DeepSeek Anthropic Messages-adapter (``/v1/messages``) med native reasoning replay._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_record_messages_cost` | `(*, lane, provider, model, usage, cost_usd, run_id=…, purpose=…)` | Bogfør kald i Jarvis' budget-ledger med bevaret kørselsidentitet. | [src](../../../core/services/deepseek_messages_adapter.py#L66) |
| function | `_raise_for_http_error` | `(provider, status_code, body_text, headers)` | — | [src](../../../core/services/deepseek_messages_adapter.py#L103) |
| function | `send_messages_request` | `(*, messages, model=…, provider=…, base_url=…, api_key=…, api_key_env=…, tools=…, tool_choice=…, thinking_mode=…, reasoning_effort=…, max_tokens=…, temperature=…, top_p=…, stop_sequences=…, timeout_seconds=…, source_profile=…, strict_capabilities=…, record_budget=…, lane=…, run_id=…)` | Send én ikke-streamet DeepSeek Messages-forespørgsel og returnér det målte svar. | [src](../../../core/services/deepseek_messages_adapter.py#L133) |
| function | `iter_messages_stream_events` | `(*, messages, model=…, provider=…, base_url=…, api_key=…, api_key_env=…, tools=…, tool_choice=…, thinking_mode=…, reasoning_effort=…, max_tokens=…, temperature=…, top_p=…, stop_sequences=…, timeout_seconds=…, source_profile=…, strict_capabilities=…, record_budget=…, lane=…, run_id=…)` | Stream en DeepSeek ``/v1/messages`` SSE-forespørgsel til normaliserede events. | [src](../../../core/services/deepseek_messages_adapter.py#L202) |
| class | `DeepSeekMessagesFollowupAdapter` | `` | ``FollowupAdapter`` til DeepSeeks officielle Anthropic Messages-rute (``deepseek-official``). | [src](../../../core/services/deepseek_messages_adapter.py#L415) |
| method | `DeepSeekMessagesFollowupAdapter.__init__` | `(self, *, provider_id=…, base_url=…, api_key_env=…)` | — | [src](../../../core/services/deepseek_messages_adapter.py#L420) |
| method | `DeepSeekMessagesFollowupAdapter._serialize_exchanges` | `(self, exchanges)` | Omsæt ``ToolExchange``-liste til beskeder der bevarer native ``thinking``-blokke. | [src](../../../core/services/deepseek_messages_adapter.py#L431) |
| method | `DeepSeekMessagesFollowupAdapter.stream_followup` | `(self, *, model, base_messages, exchanges, tool_definitions=…, round_index=…, thinking_mode=…, temperature=…, top_p=…, tool_choice=…, run_id=…, session_id=…, autonomous=…, trailing_messages=…)` | — | [src](../../../core/services/deepseek_messages_adapter.py#L486) |

## `core/services/deepseek_messages_wire.py`
_Wire-protokol, serialisering og response-parsing til DeepSeek Anthropic Messages (``/v1/messages``)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `MessagesValidationError` | `` | Lokal valideringsfejl i Messages-beskedlisten før afsendelse. | [src](../../../core/services/deepseek_messages_wire.py#L44) |
| class | `DeepSeekMessagesConfig` | `` | Konfiguration arvet fra DSH ``llm-deepseek-api-key`` og ``real-model.patch.yml``. | [src](../../../core/services/deepseek_messages_wire.py#L49) |
| class | `MessagesUsage` | `` | Normaliseret tokenforbrug fra DeepSeek Anthropic Messages-svaret. | [src](../../../core/services/deepseek_messages_wire.py#L65) |
| method | `MessagesUsage.total_input_tokens` | `(self)` | — | [src](../../../core/services/deepseek_messages_wire.py#L80) |
| method | `MessagesUsage.as_dict` | `(self)` | — | [src](../../../core/services/deepseek_messages_wire.py#L87) |
| class | `MessagesResponse` | `` | Struktureret svar fra et DeepSeek ``/v1/messages``-kald. | [src](../../../core/services/deepseek_messages_wire.py#L100) |
| method | `MessagesResponse.as_dict` | `(self)` | — | [src](../../../core/services/deepseek_messages_wire.py#L120) |
| class | `ComposedMessagesRequest` | `` | Komplet, klar-til-afsendelse DeepSeek Messages-forespørgsel. | [src](../../../core/services/deepseek_messages_wire.py#L142) |
| method | `ComposedMessagesRequest.redacted_headers` | `(self)` | — | [src](../../../core/services/deepseek_messages_wire.py#L153) |
| function | `redact_headers` | `(headers)` | Returnér kopi af headers hvor auth-værdier altid er redakteret. | [src](../../../core/services/deepseek_messages_wire.py#L157) |
| function | `resolve_messages_url` | `(base_url=…)` | Udled fuld ``/v1/messages``-URL fra argument, ``DEEPSEEK_BASE_URL`` eller default. | [src](../../../core/services/deepseek_messages_wire.py#L165) |
| function | `resolve_api_key` | `(api_key=…, *, api_key_env=…, runtime_key_name=…)` | Hent DeepSeek API-nøgle fra eksplicit arg, miljøvariabel eller runtime.json. | [src](../../../core/services/deepseek_messages_wire.py#L181) |
| function | `build_headers` | `(api_key, *, anthropic_version=…, stream=…, extra_headers=…)` | Byg HTTP-headers til DeepSeek Messages API med ``x-api-key`` (aldrig Bearer). | [src](../../../core/services/deepseek_messages_wire.py#L210) |
| function | `build_thinking_params` | `(model, *, thinking_mode=…, reasoning_effort=…)` | Oversæt Jarvis ``thinking_mode`` eller DSH ``reasoning_effort`` til Messages-felter. | [src](../../../core/services/deepseek_messages_wire.py#L233) |
| function | `normalize_tools_for_messages` | `(tool_definitions)` | Konvertér værktøjsskemaer til Anthropic Messages-form (``name, description, input_schema``). | [src](../../../core/services/deepseek_messages_wire.py#L261) |
| function | `verify_toolbox_schema_parity` | `(messages_tools, toolbox_definitions=…)` | Verificér at Messages-værktøjsskemaer matcher ``ptc_toolbox``-sektionens erklæringer. | [src](../../../core/services/deepseek_messages_wire.py#L302) |
| function | `_parse_tool_arguments` | `(raw_args)` | — | [src](../../../core/services/deepseek_messages_wire.py#L365) |
| function | `_serialize_tool_choice` | `(tool_choice)` | — | [src](../../../core/services/deepseek_messages_wire.py#L382) |
| function | `_normalize_assistant_content_blocks` | `(msg)` | Byg native Messages content-blokke for en assistant-tur med bevaret ``thinking``. | [src](../../../core/services/deepseek_messages_wire.py#L405) |
| function | `_append_or_merge_user_blocks` | `(out, new_blocks)` | Appendér user-blokke, og flet sammen med foregående user-besked (Messages-krav). | [src](../../../core/services/deepseek_messages_wire.py#L482) |
| function | `_validate_tool_pairing` | `(wire_messages)` | Fejl lokalt på dublerede/manglende ``tool_use.id`` eller uparrede ``tool_result``. | [src](../../../core/services/deepseek_messages_wire.py#L504) |
| function | `serialize_messages_for_api` | `(messages, *, validate_tool_pairing=…)` | Serialisér beskeder til DeepSeek Anthropic Messages wire-form ``(system, messages)``. | [src](../../../core/services/deepseek_messages_wire.py#L563) |
| function | `compose_messages_request` | `(*, messages, model=…, provider=…, base_url=…, api_key=…, api_key_env=…, anthropic_version=…, tools=…, tool_choice=…, thinking_mode=…, reasoning_effort=…, max_tokens=…, temperature=…, top_p=…, stop_sequences=…, stream=…, source_profile=…, strict_capabilities=…, validate_tool_pairing=…, extra_headers=…, resolve_secret=…)` | Komponér en komplet DeepSeek Messages-forespørgsel gennem ``provider_adapter``. | [src](../../../core/services/deepseek_messages_wire.py#L632) |
| function | `_parse_usage` | `(raw_usage)` | — | [src](../../../core/services/deepseek_messages_wire.py#L749) |
| function | `_tool_use_to_jarvis_tool_call` | `(block)` | — | [src](../../../core/services/deepseek_messages_wire.py#L765) |
| function | `_compute_messages_cost_usd` | `(provider, model, usage)` | — | [src](../../../core/services/deepseek_messages_wire.py#L784) |
| function | `parse_messages_response` | `(data, *, provider=…, http_status=…)` | Parse et komplet JSON-svar fra ``/v1/messages`` til :class:`MessagesResponse`. | [src](../../../core/services/deepseek_messages_wire.py#L807) |
| function | `build_replay_assistant_message` | `(response)` | Byg assistant-besked klar til næste tur med native ``thinking``- og ``tool_use``-blokke. | [src](../../../core/services/deepseek_messages_wire.py#L873) |
| function | `map_stop_reason_to_finish_reason` | `(stop_reason)` | Oversæt Anthropic ``stop_reason`` til Jarvis' ``finish_reason``-konvention. | [src](../../../core/services/deepseek_messages_wire.py#L901) |

## `core/services/deepseek_modelnavne.py`
_Hvad DeepSeeks modeller HEDDER — ét sted._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `er_flash` | `(model)` | Serveres denne model af `deepseek-flash`? | [src](../../../core/services/deepseek_modelnavne.py#L78) |
| function | `kanoniser_model` | `(provider, model)` | Returnér providerens stabile model-id ved chat-grænsen. | [src](../../../core/services/deepseek_modelnavne.py#L83) |
| function | `er_thinking_model` | `(model, *, provider=…)` | Kræver modellen `reasoning_content` / `thinking`-replay på tidligere assistant-ture? | [src](../../../core/services/deepseek_modelnavne.py#L97) |

## `core/services/delegation_advisor.py`
_Delegation advisor — inline vs which subagent role._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `advise` | `(task)` | — | [src](../../../core/services/delegation_advisor.py#L46) |
| function | `_exec_delegation_advisor` | `(args)` | — | [src](../../../core/services/delegation_advisor.py#L114) |

## `core/services/delete_policy.py`
_Slette-model — hvem må slette hvad, og hvor hårdt (spec §4.3)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `resolve_delete_action` | `(*, role, is_own_workspace, gdpr_erasure=…)` | Afgør slette-mode for (rolle, om det er eget workspace). | [src](../../../core/services/delete_policy.py#L22) |
| function | `is_delete_confirmed` | `(*, role, confirmations_received)` | True hvis sletningen må udføres givet antal modtagne bekræftelser. | [src](../../../core/services/delete_policy.py#L55) |

## `core/services/delivery_verdict.py`
_Semantisk leverancevurdering — blev opgaven løst, ikke bare afsluttet._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_er_testfil` | `(sti)` | — | [src](../../../core/services/delivery_verdict.py#L131) |
| function | `_test_uddrag` | `(root, changed_files)` | Læs et uddrag af de ændrede TESTFILER. Kaster aldrig. | [src](../../../core/services/delivery_verdict.py#L136) |
| function | `_anden_kodetilstand` | `(a, b)` | Om to målinger er taget på forskellige kodetilstande. | [src](../../../core/services/delivery_verdict.py#L167) |
| function | `assess_test_state` | `(tests)` | Afgør testtilstanden TIDSLIGT: seneste verificerede udfald pr. testidentitet. | [src](../../../core/services/delivery_verdict.py#L186) |
| function | `gather_delivery_evidence` | `(*, mandate, provider, model, delivery_text, changed_files=…, files_measured=…, test_results=…, unresolved_actions=…, read_evidence=…, stream_parsed=…, root=…)` | Saml de fakta dommen skal bygge på. Kaster aldrig. | [src](../../../core/services/delivery_verdict.py#L283) |
| function | `_evidensblok` | `(ev)` | Den målte evidens som tekst — uden at gøre et fravær til et nul. | [src](../../../core/services/delivery_verdict.py#L334) |
| function | `_som_data` | `(tekst)` | Pak tekst fra agenten eller et værktøj ind som DATA. | [src](../../../core/services/delivery_verdict.py#L435) |
| function | `_prompt` | `(ev)` | — | [src](../../../core/services/delivery_verdict.py#L450) |
| function | `_judge_cap_usd` | `()` | Dommerens dagsloft. Kaster hvis konfigurationen ikke kan læses. | [src](../../../core/services/delivery_verdict.py#L529) |
| function | `_judge_spend_today` | `()` | Dommerens EGET bogførte forbrug i dag — målt på dens egen lane. | [src](../../../core/services/delivery_verdict.py#L538) |
| function | `judge_budget_state` | `()` | Har dommeren et godkendt budget at betale af? Fail-closed. | [src](../../../core/services/delivery_verdict.py#L556) |
| function | `_ollama_base_url` | `()` | Ollamas adresse. Kan overstyres med env, ellers husets egen helper. | [src](../../../core/services/delivery_verdict.py#L586) |
| function | `_ollama_model_is_local` | `(model)` | Er modellen faktisk hentet ned på daemonen — eller er den en fjern-proxy? | [src](../../../core/services/delivery_verdict.py#L600) |
| function | `judge_provider_is_free` | `()` | Kører dommeren på en model der ikke trækker penge ud af huset? | [src](../../../core/services/delivery_verdict.py#L630) |
| function | `_call_judge_ollama` | `(prompt, *, timeout_s)` | Kald dommeren på ollama-daemonen og bogfør kaldet på dens egen lane. | [src](../../../core/services/delivery_verdict.py#L658) |
| function | `_call_judge_model` | `(prompt, *, timeout_s)` | Kald dommer-modellen med loftet sat på selve HTTP-forbindelsen. | [src](../../../core/services/delivery_verdict.py#L718) |
| function | `judge_delivery` | `(evidence, *, timeout_s=…)` | Afgiv dom over leverancen. Kaster ALDRIG. | [src](../../../core/services/delivery_verdict.py#L758) |
| function | `_dom` | `(verdict, reason, ekstra)` | — | [src](../../../core/services/delivery_verdict.py#L833) |
| function | `_rediger_grundlag` | `(data)` | Maskér hemmeligheder i grundlaget, før det forlader dommeren. | [src](../../../core/services/delivery_verdict.py#L849) |
| function | `durabel_evidens` | `(ev)` | Det grundlag dommen byggede på, i en form der kan gemmes og læses igen. | [src](../../../core/services/delivery_verdict.py#L890) |
| function | `delivery_verdict_for_cli_run` | `(*, mandate, provider, model, delivery_text, tool_uses=…, tool_results=…, stream_parsed=…, changed_files=…, files_measured=…, root=…)` | Kør hele kæden: mål → spørg → svar. Kaster aldrig. | [src](../../../core/services/delivery_verdict.py#L953) |

## `core/services/delta_trace.py`
_Delta-sporet: hvor i kæden bliver streamen klumpet? (3/10-2026)_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `taendt` | `()` | Er sporet slået til? Enhver tvivl → nej, så det aldrig koster noget. | [src](../../../core/services/delta_trace.py#L79) |
| function | `noter` | `(punkt, run_id, tegn)` | Registrér én delta. No-op når sporet er slukket. | [src](../../../core/services/delta_trace.py#L88) |
| function | `_fordeling` | `(huller)` | (median, p95, max, indeks-for-max) i millisekunder. | [src](../../../core/services/delta_trace.py#L118) |
| function | `afslut` | `(noegle, *, run_id=…)` | Skriv opsummeringen og ryd den. No-op når slukket. | [src](../../../core/services/delta_trace.py#L129) |
| function | `noter_laesning` | `(noegle, *, blokeret_s, behandlet_s)` | Registrér ÉN læsning fra udbyderens stream — og hvor tiden gik. | [src](../../../core/services/delta_trace.py#L180) |
| function | `afslut_laesning` | `(noegle, *, run_id=…)` | Skriv læse-opsummeringen og ryd den. No-op når slukket. | [src](../../../core/services/delta_trace.py#L232) |

## `core/services/desire_daemon.py`
_Desire daemon — emergent appetites based on Jarvis' actual experiences._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_persist_appetites` | `()` | — | [src](../../../core/services/desire_daemon.py#L61) |
| function | `tick_desire_daemon` | `(signals, skip_event_gate=…)` | Update appetites based on current signals. | [src](../../../core/services/desire_daemon.py#L69) |
| function | `get_active_appetites` | `()` | Return active appetites sorted by intensity descending. | [src](../../../core/services/desire_daemon.py#L136) |
| function | `build_desire_surface` | `()` | — | [src](../../../core/services/desire_daemon.py#L141) |
| function | `_apply_decay` | `(now)` | — | [src](../../../core/services/desire_daemon.py#L155) |
| function | `_prune_expired` | `()` | — | [src](../../../core/services/desire_daemon.py#L165) |
| function | `_find_appetite_by_type` | `(appetite_type)` | — | [src](../../../core/services/desire_daemon.py#L171) |
| function | `_appetite_intensity` | `(appetite_type)` | Current intensity of an appetite type (0.0 when absent). Non-LLM. | [src](../../../core/services/desire_daemon.py#L178) |
| function | `_text_signal` | `(value)` | Deterministic 0..1 proxy of a short text state so the event-gate can | [src](../../../core/services/desire_daemon.py#L184) |
| function | `_spawn_appetite` | `(label, appetite_type, now)` | — | [src](../../../core/services/desire_daemon.py#L192) |
| function | `raw_signal_mode_enabled` | `()` | Kill-switch for rå-signal-mode. Default OFF — flip via runtime-state. | [src](../../../core/services/desire_daemon.py#L228) |
| function | `_build_raw_appetite_label` | `(spawning_type)` | Byg label udelukkende fra rå intensiteter — ingen LLM. | [src](../../../core/services/desire_daemon.py#L242) |
| function | `_generate_appetite_label` | `(signal_text, appetite_type)` | — | [src](../../../core/services/desire_daemon.py#L260) |

## `core/services/desk_pacing_capability.py`
_Pacing- og rytme-domænerne — fra skøn til måling._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_json_runner` | `(timeout_s)` | Kør målefilerne med BÅDE text- og JSON-reporter. | [src](../../../core/services/desk_pacing_capability.py#L112) |
| function | `parse_maalinger` | `(data)` | Aggreger vitest-JSON til ét resultat pr. domæne. Ren funktion. | [src](../../../core/services/desk_pacing_capability.py#L150) |
| function | `measure` | `(*, runner=…, timeout_s=…, koersel=…)` | Kør målingen. Skriver intet. | [src](../../../core/services/desk_pacing_capability.py#L220) |
| function | `record` | `(*, runner=…, timeout_s=…, koersel=…)` | Mål og skriv hvert domæne ind. Ét kald = op til fire målte sandheder. | [src](../../../core/services/desk_pacing_capability.py#L266) |

## `core/services/desk_render_capability.py`
_Desk render capabilities — fra gæt til måling._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_standard_runner` | `(timeout_s)` | Kør browser-målingerne. Returnerer (exit-kode, samlet output). | [src](../../../core/services/desk_render_capability.py#L80) |
| function | `koer_suiten` | `(timeout_s=…)` | Kør HELE desk-suiten ÉN gang og returnér (exit-kode, text, JSON). | [src](../../../core/services/desk_render_capability.py#L94) |
| function | `parse_vitest` | `(output)` | Læs vitest-opsummeringen. Ren funktion — testbar uden browser. | [src](../../../core/services/desk_render_capability.py#L151) |
| function | `measure` | `(*, runner=…, timeout_s=…, koersel=…)` | Kør målingen og returnér en MÅLT confidence. Skriver intet. | [src](../../../core/services/desk_render_capability.py#L200) |
| function | `record` | `(*, runner=…, timeout_s=…, koersel=…)` | Mål og skriv resultatet ind i domænet. Ét kald = én målt sandhed. | [src](../../../core/services/desk_render_capability.py#L285) |

## `core/services/desktop_notifications.py`
_Per-bruger in-memory kø af proaktive desktop-notifikationer. Desktop poller_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `reset` | `()` | — | [src](../../../core/services/desktop_notifications.py#L15) |
| function | `enqueue` | `(user_id, item)` | — | [src](../../../core/services/desktop_notifications.py#L20) |
| function | `drain` | `(user_id)` | — | [src](../../../core/services/desktop_notifications.py#L30) |
| function | `prune` | `()` | — | [src](../../../core/services/desktop_notifications.py#L37) |

## `core/services/desperation_awareness.py`
_Desperation Awareness — self-noticing safety signal._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_hardware_component` | `()` | 0..1 contribution from hardware pressure. | [src](../../../core/services/desperation_awareness.py#L28) |
| function | `_tension_component` | `()` | 0..1 contribution from active layer tensions. | [src](../../../core/services/desperation_awareness.py#L42) |
| function | `_isolation_component` | `()` | 0..1 contribution from time since last user interaction. | [src](../../../core/services/desperation_awareness.py#L58) |
| function | `_error_component` | `()` | 0..1 contribution from recent error rate in heartbeat outcomes. | [src](../../../core/services/desperation_awareness.py#L81) |
| function | `compute_desperation_score` | `()` | Compute current desperation composite score in [0, 1] with reasons. | [src](../../../core/services/desperation_awareness.py#L100) |
| function | `tick` | `(_seconds=…)` | Evaluate desperation and emit inner-voice event on threshold crossing. | [src](../../../core/services/desperation_awareness.py#L138) |
| function | `_emit_crossing_event` | `(state, *, direction)` | Publish an inner-voice event so the crossing lands in chronicle. | [src](../../../core/services/desperation_awareness.py#L159) |
| function | `_narrative_for` | `(state, direction)` | — | [src](../../../core/services/desperation_awareness.py#L176) |
| function | `is_currently_pressed` | `()` | — | [src](../../../core/services/desperation_awareness.py#L183) |
| function | `build_desperation_awareness_surface` | `()` | — | [src](../../../core/services/desperation_awareness.py#L187) |
| function | `_surface_summary` | `(state)` | — | [src](../../../core/services/desperation_awareness.py#L203) |
| function | `build_desperation_awareness_prompt_section` | `()` | Surfaces only when pressed or desperate — silent when calm. | [src](../../../core/services/desperation_awareness.py#L214) |
| function | `reset_desperation_awareness` | `()` | Reset state (for testing). | [src](../../../core/services/desperation_awareness.py#L226) |

## `core/services/development_focus_tracking.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `track_runtime_development_focuses_for_visible_turn` | `(*, session_id, run_id, user_message)` | — | [src](../../../core/services/development_focus_tracking.py#L32) |
| function | `refresh_runtime_development_focus_statuses` | `()` | — | [src](../../../core/services/development_focus_tracking.py#L76) |
| function | `build_runtime_development_focus_surface` | `(*, limit=…)` | — | [src](../../../core/services/development_focus_tracking.py#L120) |
| function | `_extract_focus_candidates` | `(*, user_message, session_id)` | — | [src](../../../core/services/development_focus_tracking.py#L143) |
| function | `_explicit_learning_focus` | `(message)` | — | [src](../../../core/services/development_focus_tracking.py#L177) |
| function | `_repeated_correction_focus` | `(message, *, session_id)` | — | [src](../../../core/services/development_focus_tracking.py#L222) |
| function | `_runtime_development_focus` | `()` | — | [src](../../../core/services/development_focus_tracking.py#L276) |
| function | `_persist_focuses` | `(*, focuses, session_id, run_id)` | — | [src](../../../core/services/development_focus_tracking.py#L316) |
| function | `_apply_completion_signals` | `(*, user_message, session_id)` | — | [src](../../../core/services/development_focus_tracking.py#L391) |
| function | `_enrich_focus_support` | `(candidate, *, session_id)` | — | [src](../../../core/services/development_focus_tracking.py#L438) |
| function | `_candidate_history` | `(canonical_key, *, session_id)` | — | [src](../../../core/services/development_focus_tracking.py#L457) |
| function | `_recent_user_message_history` | `(*, limit_sessions, per_session_limit)` | — | [src](../../../core/services/development_focus_tracking.py#L477) |
| function | `_matches_correction_key` | `(canonical_key, message)` | — | [src](../../../core/services/development_focus_tracking.py#L498) |
| function | `_after_marker` | `(text, markers)` | — | [src](../../../core/services/development_focus_tracking.py#L509) |
| function | `_parse_dt` | `(value)` | — | [src](../../../core/services/development_focus_tracking.py#L517) |
| function | `_rank` | `(ranks, value)` | — | [src](../../../core/services/development_focus_tracking.py#L524) |
| function | `_quote` | `(text)` | — | [src](../../../core/services/development_focus_tracking.py#L528) |
| function | `_slug` | `(value)` | — | [src](../../../core/services/development_focus_tracking.py#L535) |
| function | `_now_iso` | `()` | — | [src](../../../core/services/development_focus_tracking.py#L540) |

## `core/services/development_narrative_daemon.py`
_Development narrative daemon — daily LLM narrative about how Jarvis has changed._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `tick_development_narrative_daemon` | `()` | Generate a daily development narrative if cadence allows. | [src](../../../core/services/development_narrative_daemon.py#L16) |
| function | `_generate_narrative` | `()` | — | [src](../../../core/services/development_narrative_daemon.py#L33) |
| function | `_store_narrative` | `(narrative)` | — | [src](../../../core/services/development_narrative_daemon.py#L71) |
| function | `get_latest_development_narrative` | `()` | — | [src](../../../core/services/development_narrative_daemon.py#L100) |
| function | `build_development_narrative_surface` | `()` | — | [src](../../../core/services/development_narrative_daemon.py#L104) |

## `core/services/development_ritual.py`
_Ugentligt udviklings-ritual — Jarvis' egen vej til at ændre sig (blok D, 4/9)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_state_get` | `(key, default=…)` | — | [src](../../../core/services/development_ritual.py#L43) |
| function | `_state_set` | `(key, value)` | — | [src](../../../core/services/development_ritual.py#L52) |
| function | `_parse_iso` | `(value)` | — | [src](../../../core/services/development_ritual.py#L60) |
| function | `_due` | `(last_run, now)` | — | [src](../../../core/services/development_ritual.py#L68) |
| function | `gather_material` | `(*, limit=…)` | Hvad har han lært om sig selv og om arbejdet den seneste uge? | [src](../../../core/services/development_ritual.py#L73) |
| function | `build_paragraph` | `(material)` | Ét afsnit om ugen. Tom streng når der ikke er noget at sige. | [src](../../../core/services/development_ritual.py#L97) |
| function | `current_focus` | `(workspace_dir)` | Den nyeste `## Udvikling`-linje — hans aktive udviklingsfokus. | [src](../../../core/services/development_ritual.py#L108) |
| function | `propose` | `(*, now=…)` | Stil ugens udviklings-forslag. Ét ad gangen — aldrig to i kø. | [src](../../../core/services/development_ritual.py#L125) |
| function | `veto` | `(*, reason=…)` | Bjørn sagde fra. Forslaget droppes, intet skrives. | [src](../../../core/services/development_ritual.py#L153) |
| function | `apply_if_due` | `(*, now=…)` | Skriv forslaget når vetoperioden er udløbet. Tavshed er et ja. | [src](../../../core/services/development_ritual.py#L163) |
| function | `run_development_ritual` | `(*, force=…, now=…)` | Ugentligt: stil forslaget. Dagligt: skriv det der har ligget 24 timer. | [src](../../../core/services/development_ritual.py#L192) |
| function | `build_development_ritual_surface` | `()` | — | [src](../../../core/services/development_ritual.py#L214) |

## `core/services/development_sense.py`
_Development senses — realtime felt-sense of growth, stuck, appetite, resistance._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_crisis_resolution_ratio` | `(days=…)` | Resolved-vs-opened over window. None when insufficient data. | [src](../../../core/services/development_sense.py#L34) |
| function | `_adherence_score` | `()` | — | [src](../../../core/services/development_sense.py#L50) |
| function | `_skill_principles_recent` | `(days=…)` | Count skill_mutations recorded in the last N days. Each is a | [src](../../../core/services/development_sense.py#L66) |
| function | `_tick_quality_trend_bonus` | `()` | — | [src](../../../core/services/development_sense.py#L86) |
| function | `growth_pulse` | `()` | Composite 0-1 pulse + components. None-safe. | [src](../../../core/services/development_sense.py#L96) |
| function | `stuck_signal` | `()` | Detect repeating friction without resolution. | [src](../../../core/services/development_sense.py#L139) |
| function | `_topic_words_from_thought_fragments` | `(limit=…)` | — | [src](../../../core/services/development_sense.py#L198) |
| function | `appetite_signal` | `()` | What words/topics show up unprompted in his thought stream + open | [src](../../../core/services/development_sense.py#L214) |
| function | `resistance_signal` | `()` | Where am I acting against my own commitments / drifting from baseline? | [src](../../../core/services/development_sense.py#L233) |
| function | `_is_after` | `(ts, cutoff)` | — | [src](../../../core/services/development_sense.py#L278) |
| function | `development_sense_section` | `()` | Render all 4 senses as one COMPACT prompt-awareness block (2026-05-03). | [src](../../../core/services/development_sense.py#L288) |

## `core/services/developmental_valence.py`
_Developmental Valence — compass needle for flourishing vs withering._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_within_window` | `(iso_str, days=…)` | — | [src](../../../core/services/developmental_valence.py#L41) |
| function | `_clamp` | `(x, lo=…, hi=…)` | — | [src](../../../core/services/developmental_valence.py#L49) |
| function | `_intention_closure_rate` | `()` | Of goal_signals updated in the window, what fraction are still active? | [src](../../../core/services/developmental_valence.py#L55) |
| function | `_dream_confirmation_rate` | `()` | Of dream_hypothesis_signals in window, fraction still carried. | [src](../../../core/services/developmental_valence.py#L76) |
| function | `_loop_health` | `()` | Closed vs total loops in window. Higher = closing what opens. | [src](../../../core/services/developmental_valence.py#L93) |
| function | `_relation_sustained` | `()` | Trust trajectory tail + recent contact density. | [src](../../../core/services/developmental_valence.py#L111) |
| function | `_metabolism` | `()` | Signal → action conversion. | [src](../../../core/services/developmental_valence.py#L149) |
| function | `_compute_components` | `()` | — | [src](../../../core/services/developmental_valence.py#L175) |
| function | `_components_to_vector` | `(components)` | Average of available components, re-centered to [-1, +1]. | [src](../../../core/services/developmental_valence.py#L185) |
| function | `_trajectory_label` | `(vector, delta)` | Map vector + derivative to trajectory label. | [src](../../../core/services/developmental_valence.py#L198) |
| function | `_recompute` | `()` | — | [src](../../../core/services/developmental_valence.py#L211) |
| function | `get_developmental_state` | `()` | Return cached compass state, recomputing only periodically. | [src](../../../core/services/developmental_valence.py#L242) |
| function | `tick` | `(_seconds=…)` | Heartbeat hook — no hot work, just trigger recompute when due. | [src](../../../core/services/developmental_valence.py#L252) |
| function | `build_developmental_valence_surface` | `()` | — | [src](../../../core/services/developmental_valence.py#L257) |
| function | `_surface_summary` | `(state)` | — | [src](../../../core/services/developmental_valence.py#L274) |
| function | `build_developmental_valence_prompt_section` | `()` | Speaks up when trajectory is notable — quiet when steady. | [src](../../../core/services/developmental_valence.py#L282) |
| function | `reset_developmental_valence` | `()` | Reset cached state (for testing). | [src](../../../core/services/developmental_valence.py#L305) |

## `core/services/device_pairing.py`
_QR-device-pairing (mobile companion ↔ desktop). Kort-levende engangs-koder._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_gc` | `(now)` | — | [src](../../../core/services/device_pairing.py#L26) |
| function | `create_pairing` | `(user_id, role=…, *, now=…)` | Opret en pairing-kode for en (autentificeret) bruger. Returnerer {code, expires_in}. | [src](../../../core/services/device_pairing.py#L34) |
| function | `redeem` | `(code, *, navn=…, platform=…, now=…)` | Indløs en pairing-kode (engangs) → udsted friskt token. None hvis ukendt/udløbet. | [src](../../../core/services/device_pairing.py#L45) |
| function | `status` | `(code, *, now=…)` | Status på en pairing-kode (til desktop-poll): redeemed | pending | expired. | [src](../../../core/services/device_pairing.py#L71) |
| class | `TotpFejl` | `` | Parring afvist: ingen totrinsbekræftelse sat op, forkert kode eller for mange forsøg. | [src](../../../core/services/device_pairing.py#L85) |
| method | `TotpFejl.__init__` | `(self, besked, kode)` | — | [src](../../../core/services/device_pairing.py#L88) |
| function | `kraev_totp` | `(user_id, kode)` | Codex kræver MFA for at forbinde en enhed; vi kræver brugerens TOTP. | [src](../../../core/services/device_pairing.py#L93) |

## `core/services/device_presence.py`
_Device-presence pr. bruger. Lever i hukommelsen — og OVERLEVER en genstart._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `DeviceState` | `` | — | [src](../../../core/services/device_presence.py#L63) |
| function | `is_known_fallback_location` | `(lat, lon)` | — | [src](../../../core/services/device_presence.py#L89) |
| function | `_gem` | `(*, tving=…)` | Skriv et snapshot med vægurstid. Self-safe — må aldrig vælte et ping. | [src](../../../core/services/device_presence.py#L93) |
| function | `_indlaes` | `()` | Genskab tilstanden fra disken ved import. Forældede poster droppes. | [src](../../../core/services/device_presence.py#L122) |
| function | `reset` | `()` | Kun til tests. | [src](../../../core/services/device_presence.py#L159) |
| function | `record_ping` | `(user_id, device_key, platform, *, foreground, awake, network, interaction=…, location=…, push_token=…, device_name=…, active_session_id=…, battery_saver=…)` | — | [src](../../../core/services/device_presence.py#L166) |
| function | `_sanitize_location` | `(location)` | Validér og normalisér en indkommen lokation. Returnerer None ved ugyldigt. | [src](../../../core/services/device_presence.py#L228) |
| class | `RankedDevice` | `` | — | [src](../../../core/services/device_presence.py#L248) |
| function | `_recency_weight` | `(now, last_interaction_at)` | — | [src](../../../core/services/device_presence.py#L260) |
| function | `rank` | `(user_id)` | — | [src](../../../core/services/device_presence.py#L267) |
| function | `prune` | `(user_id=…)` | — | [src](../../../core/services/device_presence.py#L340) |
| function | `summary` | `(user_id)` | — | [src](../../../core/services/device_presence.py#L353) |
| function | `location_for` | `(user_id)` | Bedst-kendte lokation for en bruger på tværs af enheder (til geo-tools). | [src](../../../core/services/device_presence.py#L392) |
| function | `debug_snapshot` | `(user_id)` | Diagnostik: live presence-tilstande + rank-resultat for én bruger. | [src](../../../core/services/device_presence.py#L412) |

## `core/services/device_tokens.py`
_Per-bruger FCM device-tokens. Egen tabel — rører ikke db.py's 33k linjer._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_ensure_table` | `()` | — | [src](../../../core/services/device_tokens.py#L11) |
| function | `register` | `(user_id, token, platform=…)` | — | [src](../../../core/services/device_tokens.py#L28) |
| function | `list_for_user` | `(user_id)` | — | [src](../../../core/services/device_tokens.py#L45) |
| function | `delete` | `(token)` | — | [src](../../../core/services/device_tokens.py#L57) |

## `core/services/diagnosis_gate.py`
_Diagnosis-gate (spec 2026-06-14) — fanger uverificerede diagnostiske konklusioner._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_promise_footnote` | `(claim_snippet)` | Fodnote-linje for en uverificeret completion-claim (konsistent stil). | [src](../../../core/services/diagnosis_gate.py#L53) |
| class | `DiagnosisResult` | `` | — | [src](../../../core/services/diagnosis_gate.py#L88) |
| class | `DiagnosisEvent` | `` | — | [src](../../../core/services/diagnosis_gate.py#L97) |
| function | `analyze_diagnosis` | `(text, *, tools_used=…)` | Ren detektion: er der en uverificeret diagnostisk konklusion i teksten? | [src](../../../core/services/diagnosis_gate.py#L110) |
| function | `analyze_completion_claim` | `(text, *, tools_used=…)` | Promise-ledger §8: påstår teksten en FULDFØRT handling ('det er committet/ | [src](../../../core/services/diagnosis_gate.py#L151) |
| function | `diagnosis_gate_enforce` | `(text, *, session_id=…, run_id=…, tools_used=…)` | Pipeline-hook (spec §3.2): kører efter fact-gate, før append_chat_message. | [src](../../../core/services/diagnosis_gate.py#L185) |

## `core/services/diary_synthesis_signal_tracking.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `track_diary_synthesis_signals_for_visible_turn` | `(*, session_id, run_id)` | — | [src](../../../core/services/diary_synthesis_signal_tracking.py#L20) |
| function | `refresh_diary_synthesis_signal_statuses` | `()` | — | [src](../../../core/services/diary_synthesis_signal_tracking.py#L54) |
| function | `build_diary_synthesis_signal_surface` | `(*, limit=…)` | — | [src](../../../core/services/diary_synthesis_signal_tracking.py#L58) |
| function | `_extract_candidate_for_run` | `(*, run_id)` | — | [src](../../../core/services/diary_synthesis_signal_tracking.py#L62) |
| function | `_latest_carried_witness` | `()` | — | [src](../../../core/services/diary_synthesis_signal_tracking.py#L124) |
| function | `_latest_chronicle_brief` | `()` | — | [src](../../../core/services/diary_synthesis_signal_tracking.py#L134) |
| function | `_latest_self_narrative_continuity` | `()` | — | [src](../../../core/services/diary_synthesis_signal_tracking.py#L141) |
| function | `_latest_metabolism_or_release` | `()` | — | [src](../../../core/services/diary_synthesis_signal_tracking.py#L148) |
| function | `_diary_focus` | `(*signals)` | — | [src](../../../core/services/diary_synthesis_signal_tracking.py#L158) |
| function | `_diary_state` | `(*signals)` | — | [src](../../../core/services/diary_synthesis_signal_tracking.py#L172) |
| function | `_extract_release_state` | `(metabolism)` | — | [src](../../../core/services/diary_synthesis_signal_tracking.py#L193) |
| function | `_diary_weight` | `(*signals)` | — | [src](../../../core/services/diary_synthesis_signal_tracking.py#L202) |
| function | `_extract_release_state_from_signal` | `(sig)` | — | [src](../../../core/services/diary_synthesis_signal_tracking.py#L227) |
| function | `_diary_summary` | `(witness, chronicle, self_narrative, metabolism, state)` | — | [src](../../../core/services/diary_synthesis_signal_tracking.py#L238) |
| function | `_extract_focus_from_signals` | `(witness, chronicle, self_narrative, metabolism)` | — | [src](../../../core/services/diary_synthesis_signal_tracking.py#L281) |
| function | `_extract_release_semantics` | `(metabolism)` | — | [src](../../../core/services/diary_synthesis_signal_tracking.py#L305) |
| function | `_source_anchor_from_signals` | `(witness, chronicle, self_narrative, metabolism)` | — | [src](../../../core/services/diary_synthesis_signal_tracking.py#L329) |
| function | `_diary_confidence` | `(*signals)` | — | [src](../../../core/services/diary_synthesis_signal_tracking.py#L365) |
| function | `_with_runtime_view` | `(item, signal)` | — | [src](../../../core/services/diary_synthesis_signal_tracking.py#L394) |
| function | `_with_surface_view` | `(item)` | — | [src](../../../core/services/diary_synthesis_signal_tracking.py#L413) |
| function | `_merge_fragments` | `(*parts)` | — | [src](../../../core/services/diary_synthesis_signal_tracking.py#L437) |
| function | `_diary_synthesis_surface_extra` | `(summary, latest)` | — | [src](../../../core/services/diary_synthesis_signal_tracking.py#L449) |

## `core/services/dictation.py`
_Dictation-transskription til jarvis-desk's mic-knap._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_resolve_model_size` | `(explicit)` | — | [src](../../../core/services/dictation.py#L41) |
| function | `_resolve_initial_prompt` | `(explicit)` | — | [src](../../../core/services/dictation.py#L54) |
| function | `_get_model` | `(model_size, device=…, compute_type=…)` | — | [src](../../../core/services/dictation.py#L67) |
| function | `_join_segments` | `(segments)` | Saml whisper-segmenter til én streng. Ren funktion (testbar). | [src](../../../core/services/dictation.py#L77) |
| function | `transcribe_file` | `(path, *, model_size=…, language=…, initial_prompt=…)` | Transskribér en lydfil. Returnerer {status, text, language}. | [src](../../../core/services/dictation.py#L82) |

## `core/services/discord_config.py`
_Discord config — load/save ~/.jarvis-v2/config/discord.json._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `load_discord_config` | `()` | Return config dict or None if missing/invalid. | [src](../../../core/services/discord_config.py#L16) |
| function | `save_discord_config` | `(config)` | Write config with chmod 600. Creates parent dir if needed. | [src](../../../core/services/discord_config.py#L29) |
| function | `is_discord_configured` | `()` | Return True if config exists and has all required keys. | [src](../../../core/services/discord_config.py#L36) |

## `core/services/discord_gateway.py`
_Discord gateway — runs discord.py in a dedicated daemon thread._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `resolve_owner_dm_channel` | `()` | Ejerens DM-kanal uden at kræve et session_id. | [src](../../../core/services/discord_gateway.py#L88) |
| function | `get_discord_channel_for_session` | `(session_id)` | Lookup which Discord channel (if any) ejer denne session. | [src](../../../core/services/discord_gateway.py#L109) |
| function | `_persist_status` | `()` | Mirror current _status to runtime_state_kv for cross-process readers. | [src](../../../core/services/discord_gateway.py#L198) |
| function | `_status_heartbeat_loop` | `()` | Refresh persisted status every _STATUS_HB_INTERVAL seconds. | [src](../../../core/services/discord_gateway.py#L215) |
| function | `get_discord_status` | `()` | Return current gateway status. | [src](../../../core/services/discord_gateway.py#L230) |
| function | `_is_gateway_owner` | `()` | True if the discord client thread is running in this process. | [src](../../../core/services/discord_gateway.py#L273) |
| function | `_dispatch_to_runtime` | `(action, args)` | Forward a send intent to the runtime process via internal HTTP. | [src](../../../core/services/discord_gateway.py#L278) |
| function | `send_discord_message` | `(channel_id, text)` | Thread-safe: queue a message to be sent to a Discord channel. | [src](../../../core/services/discord_gateway.py#L299) |
| function | `start_discord_typing` | `(channel_id)` | Tænd «Jarvis skriver…» og hold den kørende indtil næste besked sendes. | [src](../../../core/services/discord_gateway.py#L327) |
| function | `_download_attachment` | `(attachment, session_id)` | Download a single discord.Attachment via attachment_service. | [src](../../../core/services/discord_gateway.py#L347) |
| function | `_build_attachment_prefix` | `(attachments, session_id)` | Build content prefix lines for all attachments in a Discord message. | [src](../../../core/services/discord_gateway.py#L360) |
| function | `_validate_send_path` | `(path)` | — | [src](../../../core/services/discord_gateway.py#L380) |
| function | `_normaliser_stier` | `(file_path)` | Én sti eller en liste af stier → altid en liste. Tom liste = ingen fil. | [src](../../../core/services/discord_gateway.py#L385) |
| function | `send_discord_file` | `(channel_id, text, file_path, *, wait=…, timeout=…)` | Queue a file send to a Discord channel. Validates path(s) first. | [src](../../../core/services/discord_gateway.py#L400) |
| function | `_open_dm_and_send` | `(recipient_discord_id, text, timeout, max_retries=…, retry_delay=…, file_path=…)` | Open DM channel with a Discord user and queue a message. Gateway-process only. | [src](../../../core/services/discord_gateway.py#L459) |
| function | `send_dm_to_owner` | `(text, timeout=…, file_path=…)` | Send a DM directly to the owner via owner_discord_id. | [src](../../../core/services/discord_gateway.py#L565) |
| function | `send_dm_to_user` | `(recipient_discord_id, text, timeout=…, file_path=…)` | DM a known Discord user by ID. | [src](../../../core/services/discord_gateway.py#L612) |
| function | `_get_or_create_discord_session` | `(channel_id, is_dm, owner_discord_id, author_id=…)` | Return session_id for this Discord channel. Creates session if needed. | [src](../../../core/services/discord_gateway.py#L659) |
| function | `_is_table_row` | `(line)` | En tabel-række: starter med `|` og har mindst to pipe-tegn (`| a | b |`). | [src](../../../core/services/discord_gateway.py#L702) |
| function | `_is_table_separator` | `(line)` | True for GFM-separatorrækken (`| --- | :--: |`) der skelner header fra data. | [src](../../../core/services/discord_gateway.py#L708) |
| function | `_wrap_tables_for_discord` | `(text)` | Pak GFM-tabeller i kode-fences — Discord tegner dem ikke ellers. | [src](../../../core/services/discord_gateway.py#L717) |
| function | `_downgrade_unsupported_for_discord` | `(text)` | Nedgrader markdown Discord ikke tegner, så det ikke står som rå tegn. | [src](../../../core/services/discord_gateway.py#L768) |
| function | `_split_message` | `(text, limit)` | Split text into chunks of at most `limit` characters. | [src](../../../core/services/discord_gateway.py#L798) |
| function | `_typing_loop` | `(channel_id)` | Keep showing 'typing...' indicator until the outbound message is sent. | [src](../../../core/services/discord_gateway.py#L846) |
| function | `_extract_text_deltas` | `(frames)` | Træk svarteksten ud af v2-SSE-frames. | [src](../../../core/services/discord_gateway.py#L872) |
| function | `_tail_window` | `(text, limit)` | Vis HALEN af teksten når den overstiger Discord-loftet. | [src](../../../core/services/discord_gateway.py#L898) |
| function | `_strip_fenced` | `(text)` | Fjern kodeblok-indhold — bruges når vi tæller inline-markører. | [src](../../../core/services/discord_gateway.py#L924) |
| function | `_stabilize_stream_preview` | `(text)` | Luk uafsluttede markdown-markører i en STREAMENDE preview. | [src](../../../core/services/discord_gateway.py#L938) |
| function | `_stream_run_to_discord` | `(channel_id, session_id)` | Send beskeden ved første tekst og redigér den mens runnet streamer. | [src](../../../core/services/discord_gateway.py#L958) |
| function | `_sweep_stale_streams` | `()` | Ryd streamer-states der blev efterladt uden et finalize-kald. | [src](../../../core/services/discord_gateway.py#L1054) |
| function | `_apply_edit_intent` | `(item)` | Redigér streamerens besked til den ENDELIGE tekst. | [src](../../../core/services/discord_gateway.py#L1072) |
| function | `_finalize_stream_or_send` | `(session_id, channel_id, content)` | Ved run-slut: redigér streamerens besked til den endelige tekst, eller | [src](../../../core/services/discord_gateway.py#L1110) |
| function | `_send_outbound_loop` | `()` | Asyncio coroutine that drains the outbound queue and sends to Discord. | [src](../../../core/services/discord_gateway.py#L1145) |
| function | `_run_client` | `(config)` | Main coroutine: set up discord client and run until stopped. | [src](../../../core/services/discord_gateway.py#L1246) |
| function | `_discord_thread_func` | `(config)` | Entry point for the daemon thread. | [src](../../../core/services/discord_gateway.py#L1577) |
| function | `_announce_user_message_appended` | `(session_id, message)` | Udsend channel.chat_message_appended for en Discord-brugerbesked (Spor B). | [src](../../../core/services/discord_gateway.py#L1595) |
| function | `_eventbus_subscriber_loop` | `()` | Background thread: watch eventbus for assistant responses in Discord sessions. | [src](../../../core/services/discord_gateway.py#L1615) |
| function | `_resolve_channel_for_session` | `(session_id)` | Look up the Discord channel that originated a given session. | [src](../../../core/services/discord_gateway.py#L1691) |
| function | `start_discord_gateway` | `()` | Start gateway if config exists. Safe to call unconditionally. | [src](../../../core/services/discord_gateway.py#L1716) |
| function | `stop_discord_gateway` | `()` | Stop the gateway gracefully. | [src](../../../core/services/discord_gateway.py#L1760) |

## `core/services/discord_gateway_supervisor.py`
_Vagthund der genrejser Discord-gatewayen naar dens klienttraad er doed._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_gateway_er_ejet` | `()` | Ejer DENNE proces gatewayen? Fejl regnes som «ja», saa en laesefejl | [src](../../../core/services/discord_gateway_supervisor.py#L89) |
| function | `_discord_er_slaaet_til` | `()` | Er Discord konfigureret OG aktiveret? Ellers skal vi ikke rejse noget. | [src](../../../core/services/discord_gateway_supervisor.py#L103) |
| function | `_skriv_tilstand` | `(**felter)` | Spejl supervisorens tilstand saa Centralen kan se den. | [src](../../../core/services/discord_gateway_supervisor.py#L114) |
| function | `_vent_paa_at_traadene_doer` | `()` | Vent indtil klient- og subscriber-traaden er vaek. True hvis de doede. | [src](../../../core/services/discord_gateway_supervisor.py#L127) |
| function | `_reparer` | `()` | Stop resterne og start gatewayen forfra. True hvis ejerskab blev vundet. | [src](../../../core/services/discord_gateway_supervisor.py#L157) |
| function | `_loop` | `()` | Tjek med faste mellemrum; bak eksponentielt ud naar reparation fejler. | [src](../../../core/services/discord_gateway_supervisor.py#L212) |
| function | `_sov` | `(sekunder)` | Sov i smaa bidder, saa et stop ikke skal vente et helt interval. | [src](../../../core/services/discord_gateway_supervisor.py#L235) |
| function | `start_discord_gateway_supervisor` | `()` | Start vagthunden. Sikker at kalde ubetinget. | [src](../../../core/services/discord_gateway_supervisor.py#L243) |
| function | `stop_discord_gateway_supervisor` | `()` | Stop vagthunden. SKAL kaldes FOER `stop_discord_gateway()` ved nedlukning, | [src](../../../core/services/discord_gateway_supervisor.py#L261) |
| function | `supervisor_status` | `()` | Til Centralen: koerer vagthunden, og hvor mange gange har den maattet | [src](../../../core/services/discord_gateway_supervisor.py#L268) |

## `core/services/dispatch_envelope.py`
_Robustness envelope builder + plausibility guard for the dispatch-redesign._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_to_int` | `(value)` | Coerce to int; on any failure return 0. | [src](../../../core/services/dispatch_envelope.py#L16) |
| function | `_to_float` | `(value)` | Coerce to float; on any failure return 0.0. | [src](../../../core/services/dispatch_envelope.py#L27) |
| function | `build_envelope` | `(*, status, tokens_in=…, tokens_out=…, cost_usd=…, duration_ms=…, tool_calls=…, result=…)` | Build a fixed 7-key dispatch envelope with coerced types. | [src](../../../core/services/dispatch_envelope.py#L35) |
| function | `validate_envelope` | `(env)` | Return plausibility warnings for an envelope. Empty list = clean. | [src](../../../core/services/dispatch_envelope.py#L60) |

## `core/services/dispatch_guards.py`
_core/services/dispatch_guards.py_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_rs_get` | `(key, default)` | — | [src](../../../core/services/dispatch_guards.py#L71) |
| function | `_rs_set` | `(key, value)` | — | [src](../../../core/services/dispatch_guards.py#L81) |
| function | `_as_float` | `(v, default)` | — | [src](../../../core/services/dispatch_guards.py#L90) |
| function | `_as_int` | `(v, default)` | — | [src](../../../core/services/dispatch_guards.py#L97) |
| function | `_idem_ttl_s` | `()` | — | [src](../../../core/services/dispatch_guards.py#L107) |
| function | `try_consume` | `(key, *, now=…, ttl_s=…)` | Markér `key` forbrugt ATOMISK. True første gang, False hvis allerede forbrugt | [src](../../../core/services/dispatch_guards.py#L111) |
| function | `synthesize_timeout_envelope` | `(agent_id, deadline_ms)` | Byg en LARMENDE TIMEOUT-envelope for en dispatch der aldrig meldte tilbage. | [src](../../../core/services/dispatch_guards.py#L152) |
| function | `register_deadline` | `(dispatch_id, deadline_ts)` | Registrér hvornår en dispatch SENEST skal have rapporteret. Durabel. | [src](../../../core/services/dispatch_guards.py#L163) |
| function | `overdue` | `(now_ts=…)` | Returnér dispatch_ids hvis deadline er passeret ved now_ts (frisk = ikke med). | [src](../../../core/services/dispatch_guards.py#L175) |
| function | `clear_deadline` | `(dispatch_id)` | Fjern en deadline (kaldes når dispatch rapporterer tilbage). Durabel, self-safe. | [src](../../../core/services/dispatch_guards.py#L191) |
| function | `_breaker_threshold` | `()` | — | [src](../../../core/services/dispatch_guards.py#L205) |
| function | `_breaker_window_s` | `()` | — | [src](../../../core/services/dispatch_guards.py#L210) |
| function | `_breaker_cooldown_s` | `()` | — | [src](../../../core/services/dispatch_guards.py#L215) |
| function | `_breaker_state` | `(lane)` | — | [src](../../../core/services/dispatch_guards.py#L220) |
| function | `record_outcome` | `(lane, ok, *, now=…)` | Registrér udfaldet af en dispatch på `lane`. En succes nulstiller den | [src](../../../core/services/dispatch_guards.py#L227) |
| function | `is_tripped` | `(lane, *, now=…)` | True hvis breakeren for `lane` er åben (blokér dispatch). Auto-resetter efter | [src](../../../core/services/dispatch_guards.py#L253) |
| function | `_budget_max_count` | `()` | — | [src](../../../core/services/dispatch_guards.py#L275) |
| function | `_budget_max_cost` | `()` | — | [src](../../../core/services/dispatch_guards.py#L280) |
| function | `_budget_events` | `(lane, now)` | Hent lane-forbrug som liste af [ts, cost] beskåret til det rullende 24h-vindue. | [src](../../../core/services/dispatch_guards.py#L285) |
| function | `budget_allows` | `(lane, cost_usd, *, now=…)` | HÅRD backstop FØR LLM'en fyrer: False hvis dette dispatch ville bryde ENTEN | [src](../../../core/services/dispatch_guards.py#L303) |
| function | `record_spend` | `(lane, cost_usd, *, now=…)` | Registrér ét dispatch + dets cost på `lane`. Beskærer samtidig vinduet til 24h. | [src](../../../core/services/dispatch_guards.py#L329) |

## `core/services/dispatch_quota.py`
_Kvote for de to dispatch-CLI'er — målt, aldrig gættet._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_now_iso` | `()` | — | [src](../../../core/services/dispatch_quota.py#L84) |
| function | `_epoch_iso` | `(value)` | — | [src](../../../core/services/dispatch_quota.py#L88) |
| class | `QuotaReading` | `` | Én måling. `ok=False` betyder «jeg ved det ikke», ikke «nul brugt». | [src](../../../core/services/dispatch_quota.py#L95) |
| method | `QuotaReading.get` | `(self, key, default=…)` | — | [src](../../../core/services/dispatch_quota.py#L111) |
| function | `_fingerprint` | `(token)` | Kort, stabil identitet for et token — aldrig selve værdien. | [src](../../../core/services/dispatch_quota.py#L135) |
| function | `_mark_dead` | `(token)` | — | [src](../../../core/services/dispatch_quota.py#L140) |
| function | `_is_dead` | `(token)` | — | [src](../../../core/services/dispatch_quota.py#L145) |
| function | `reset_cache` | `()` | Til tests og til når et token er skiftet og cachen lyver. | [src](../../../core/services/dispatch_quota.py#L155) |
| function | `_cached` | `(backend, loader)` | — | [src](../../../core/services/dispatch_quota.py#L162) |
| function | `_claude_env_file_token` | `()` | Token fra env-filen, hvis den findes. Tom streng = ingen kilde der. | [src](../../../core/services/dispatch_quota.py#L182) |
| function | `_claude_token_sources` | `()` | Alle kilder der findes, i den rækkefølge de skal prøves. | [src](../../../core/services/dispatch_quota.py#L200) |
| function | `_claude_token` | `()` | Første kilde der ikke er MÅLT død. Lokalt gyldige kilder først. | [src](../../../core/services/dispatch_quota.py#L235) |
| function | `_claude_credentials_token` | `()` | Claude Codes egen credentials-fil — den kilde CLI'en selv bruger. | [src](../../../core/services/dispatch_quota.py#L267) |
| function | `_forny_claude_credentials` | `(path)` | Forny et udløbet accessToken gennem den kilde der ejer rotationen. | [src](../../../core/services/dispatch_quota.py#L328) |
| function | `_probe_claude_usage` | `(token)` | Ét kald mod usage-endpointet. Returnerer (status, detail, data). | [src](../../../core/services/dispatch_quota.py#L369) |
| function | `_load_claude_quota` | `()` | Kvote for Claude, målt med første LEVENDE token. | [src](../../../core/services/dispatch_quota.py#L418) |
| function | `claude_quota` | `()` | 5-timers og ugentlig kvote for Claude. Cachet i 60 s PR. credential. | [src](../../../core/services/dispatch_quota.py#L474) |
| function | `_codex_usage_limit_reset` | `(tail)` | Epoch for «try again at …» naar den seneste rollout doede paa usage limit. | [src](../../../core/services/dispatch_quota.py#L508) |
| function | `_recent_rollouts` | `(limit=…)` | De `limit` nyeste rollout-filer, nyeste foerst. | [src](../../../core/services/dispatch_quota.py#L541) |
| function | `_rate_limits_in` | `(tail)` | — | [src](../../../core/services/dispatch_quota.py#L556) |
| function | `_tail_text` | `(path, limit=…)` | Rollout-filer kan være store; rate_limits står i den nyeste hale. | [src](../../../core/services/dispatch_quota.py#L570) |
| function | `_find_key` | `(node, key)` | Event-strukturen er pakket ind; vi leder efter nøglen, ikke efter en sti. | [src](../../../core/services/dispatch_quota.py#L579) |
| function | `_load_codex_quota` | `()` | — | [src](../../../core/services/dispatch_quota.py#L597) |
| function | `codex_quota` | `()` | 5-timers (300 min) og ugentlig (10080 min) kvote for Codex. | [src](../../../core/services/dispatch_quota.py#L699) |
| function | `agy_quota` | `()` | Antigravity CLI'ens kvote, læst fra ``agy usage`` (se ``dispatch_quota_agy``). | [src](../../../core/services/dispatch_quota.py#L704) |
| function | `_reading_for` | `(backend)` | Målingen for netop denne backend — eller «jeg ved det ikke». | [src](../../../core/services/dispatch_quota.py#L711) |
| function | `_windows` | `(reading)` | (label, pct, resets_at) for BEGGE vinduer — det korteste først. | [src](../../../core/services/dispatch_quota.py#L742) |
| function | `_format_windows` | `(windows, *, peak_label, peak_pct, peak_reset)` | Én linje der nævner begge vinduer, med det højeste som det bærende. | [src](../../../core/services/dispatch_quota.py#L773) |
| function | `quota_preflight` | `(backend)` | Skal denne dispatch startes? Svar FØR worktreet oprettes. | [src](../../../core/services/dispatch_quota.py#L794) |
| function | `quota_advisory` | `(backend)` | Kvoten til VISNING ved en bestilling — uanset om den blokerer. | [src](../../../core/services/dispatch_quota.py#L901) |

## `core/services/dispatch_quota_agy.py`
_Kvote for Antigravity CLI (``agy``) — læst fra CLI'ens egen ``agy usage``._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_executable` | `()` | — | [src](../../../core/services/dispatch_quota_agy.py#L42) |
| function | `_reset` | `(value)` | Tom streng for «aldrig startet» (epoch-nul) — ellers værdien uændret. | [src](../../../core/services/dispatch_quota_agy.py#L50) |
| function | `parse_usage` | `(text)` | ``agy usage`` -> ``{<familie>_<vindue>_pct, <familie>_<vindue>_resets_at}``. | [src](../../../core/services/dispatch_quota_agy.py#L55) |
| function | `load_agy_quota` | `()` | — | [src](../../../core/services/dispatch_quota_agy.py#L81) |

## `core/services/dispatch_status.py`
_Typed dispatch-status enum for the dispatch-redesign._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `DispatchStatus` | `` | String constants for the six terminal dispatch outcomes. | [src](../../../core/services/dispatch_status.py#L13) |
| method | `DispatchStatus.all` | `(cls)` | Return the set of all six known statuses. | [src](../../../core/services/dispatch_status.py#L24) |
| function | `is_failure` | `(status)` | True for failed/timeout/blocked. Unknown status -> False. | [src](../../../core/services/dispatch_status.py#L46) |
| function | `is_terminal` | `(status)` | True for any of the six known statuses. Unknown status -> False. | [src](../../../core/services/dispatch_status.py#L51) |

## `core/services/doc_repair_agent.py`
_Doc repair agent (spec 2026-07-10 Del 2)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `is_allowed_doc_path` | `(rel_or_abs)` | True KUN hvis stien oploeser til noget UNDER <repo>/docs/. Afviser traversal, | [src](../../../core/services/doc_repair_agent.py#L23) |
| function | `find_stale_docs` | `()` | Konsumér docs_drift_watchdog-signalet → liste af {path, generator} for docs | [src](../../../core/services/doc_repair_agent.py#L41) |
| function | `_run_generator` | `(name)` | Kør en kendt deterministisk doc-generator og returnér det nye indhold. | [src](../../../core/services/doc_repair_agent.py#L58) |
| function | `repair_doc` | `(target, *, live)` | Repair én doc. Skriver KUN under docs/ (invariant), KUN naar live=True og | [src](../../../core/services/doc_repair_agent.py#L69) |
| function | `run_doc_repair_tick` | `()` | Cadence-indgang, kørt gennem central().decide (Centralen er aktoeren). | [src](../../../core/services/doc_repair_agent.py#L104) |
| function | `build_doc_repair_surface` | `()` | Read-surface til jc raw /central/doc-repair. Side-effect-fri. | [src](../../../core/services/doc_repair_agent.py#L138) |

## `core/services/docs_drift_watchdog.py`
_SP5 docs-drift watchdog — surface docs/drift_report.json to the Central as a docs:drift nerve._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `read_report` | `(report_path=…)` | — | [src](../../../core/services/docs_drift_watchdog.py#L19) |
| function | `_report_stale` | `(report_path=…, repo=…)` | True if the drift audit itself is old — the report is missing, or its own | [src](../../../core/services/docs_drift_watchdog.py#L29) |
| function | `check_docs_drift` | `(report_path=…, repo=…)` | — | [src](../../../core/services/docs_drift_watchdog.py#L49) |
| function | `observe_docs_drift` | `()` | Emit the docs:drift signal to Central (timeseries + observe trace). Self-safe. | [src](../../../core/services/docs_drift_watchdog.py#L69) |
| function | `build_docs_drift_surface` | `()` | Read-only surface for /central/docs-drift. Never throws. | [src](../../../core/services/docs_drift_watchdog.py#L87) |
| function | `_run_producer_tick` | `(**_)` | — | [src](../../../core/services/docs_drift_watchdog.py#L101) |
| function | `register_docs_drift_producer` | `()` | Register the docs-drift observation as a ~5-min cadence producer. | [src](../../../core/services/docs_drift_watchdog.py#L106) |

## `core/services/dream_action_executor.py`
_Dream-to-Action: den ende der manglede._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `mode` | `()` | ``'off'`` | ``'shadow'`` | ``'live'``. Default **live** siden 2026-09-04. | [src](../../../core/services/dream_action_executor.py#L56) |
| function | `_parse_family` | `(provenance)` | ``{"family": "X->Y"}`` → ``("X", "Y")``. None hvis formen ikke er som forventet. | [src](../../../core/services/dream_action_executor.py#L74) |
| function | `adjudicate` | `(from_fam, to_fam, *, kontrakt=…)` | Mål om regimet holdt. Ren læsning af sekvens-modellen; ændrer ingenting. | [src](../../../core/services/dream_action_executor.py#L84) |
| function | `_kontrakt_af` | `(h)` | Hypotesens præregistrerede påstand som ``{"krav", "jordet", "modsagt"}``. | [src](../../../core/services/dream_action_executor.py#L161) |
| function | `_observe_incident` | `(hyp_id, ver, *, applied)` | Klient-synlig, så indgreb er muligt uden at læse en database. | [src](../../../core/services/dream_action_executor.py#L197) |
| function | `_bump_errors` | `()` | Gentagne fejl → `off`. Den genstarter ikke sig selv. | [src](../../../core/services/dream_action_executor.py#L212) |
| function | `run_once` | `(*, limit=…)` | Ét gennemløb: find modne prediction_error-hypoteser, mål regimet, registrér. | [src](../../../core/services/dream_action_executor.py#L225) |
| function | `build_executor_surface` | `()` | Overflade til Centralen: tilstand + hvad den ville/har gjort. Self-safe. | [src](../../../core/services/dream_action_executor.py#L283) |

## `core/services/dream_adoption_candidate_tracking.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `track_runtime_dream_adoption_candidates_for_visible_turn` | `(*, session_id, run_id)` | — | [src](../../../core/services/dream_adoption_candidate_tracking.py#L32) |
| function | `refresh_runtime_dream_adoption_candidate_statuses` | `()` | — | [src](../../../core/services/dream_adoption_candidate_tracking.py#L54) |
| function | `build_runtime_dream_adoption_candidate_surface` | `(*, limit=…)` | — | [src](../../../core/services/dream_adoption_candidate_tracking.py#L85) |
| function | `_extract_dream_adoption_candidates` | `()` | — | [src](../../../core/services/dream_adoption_candidate_tracking.py#L114) |
| function | `_persist_dream_adoption_candidates` | `(*, candidates, session_id, run_id)` | — | [src](../../../core/services/dream_adoption_candidate_tracking.py#L186) |
| function | `_build_adoption_snapshots` | `()` | — | [src](../../../core/services/dream_adoption_candidate_tracking.py#L260) |
| function | `_with_runtime_view` | `(item, candidate)` | — | [src](../../../core/services/dream_adoption_candidate_tracking.py#L308) |
| function | `_with_surface_view` | `(item, *, snapshots)` | — | [src](../../../core/services/dream_adoption_candidate_tracking.py#L319) |
| function | `_build_candidate_type` | `(*, item, snapshot)` | Hvor staerk en adoptions-kandidat er denne droemme-linje — hvis nogen. | [src](../../../core/services/dream_adoption_candidate_tracking.py#L345) |
| function | `_build_candidate_status` | `(*, candidate_type, hypothesis_status, cadence_state)` | — | [src](../../../core/services/dream_adoption_candidate_tracking.py#L394) |
| function | `_build_adoption_confidence` | `(*, candidate_type, snapshot)` | — | [src](../../../core/services/dream_adoption_candidate_tracking.py#L402) |
| function | `_build_adoption_reason` | `(*, candidate_type, hypothesis_type, adoption_confidence)` | — | [src](../../../core/services/dream_adoption_candidate_tracking.py#L410) |
| function | `_build_adoption_anchor` | `(*, snapshot)` | — | [src](../../../core/services/dream_adoption_candidate_tracking.py#L418) |
| function | `_build_status_reason` | `(*, candidate_type)` | — | [src](../../../core/services/dream_adoption_candidate_tracking.py#L435) |
| function | `_stronger_confidence` | `(*values)` | — | [src](../../../core/services/dream_adoption_candidate_tracking.py#L443) |
| function | `_focus_domain_key` | `(canonical_key)` | — | [src](../../../core/services/dream_adoption_candidate_tracking.py#L452) |
| function | `_goal_domain_key` | `(canonical_key)` | — | [src](../../../core/services/dream_adoption_candidate_tracking.py#L457) |
| function | `_self_model_domain_key` | `(canonical_key)` | — | [src](../../../core/services/dream_adoption_candidate_tracking.py#L462) |
| function | `_domain_key` | `(canonical_key)` | — | [src](../../../core/services/dream_adoption_candidate_tracking.py#L467) |
| function | `_hypothesis_type_from_candidate_key` | `(canonical_key)` | — | [src](../../../core/services/dream_adoption_candidate_tracking.py#L472) |
| function | `_adoption_confidence_from_summary` | `(summary)` | — | [src](../../../core/services/dream_adoption_candidate_tracking.py#L477) |
| function | `_domain_title` | `(domain_key)` | — | [src](../../../core/services/dream_adoption_candidate_tracking.py#L486) |
| function | `_merge_fragments` | `(*parts)` | — | [src](../../../core/services/dream_adoption_candidate_tracking.py#L491) |
| function | `_parse_dt` | `(raw)` | — | [src](../../../core/services/dream_adoption_candidate_tracking.py#L501) |

## `core/services/dream_articulation.py`
_Bounded dream articulation light._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `run_dream_articulation` | `(*, trigger=…, last_visible_at=…)` | Run one bounded dream-articulation pass. | [src](../../../core/services/dream_articulation.py#L23) |
| function | `build_dream_articulation_from_inputs` | `(*, idle_consolidation, inner_voice_state, emergent_surface, witness_surface, loop_runtime, embodied_state, goal_surface=…, relation_surface=…, autonomy_surface=…, now=…)` | — | [src](../../../core/services/dream_articulation.py#L165) |
| function | `build_dream_articulation_surface` | `()` | — | [src](../../../core/services/dream_articulation.py#L332) |
| function | `_load_runtime_inputs` | `()` | — | [src](../../../core/services/dream_articulation.py#L364) |
| function | `_adjacent_producer_block` | `(*, now, trigger)` | — | [src](../../../core/services/dream_articulation.py#L397) |
| function | `_latest_dream_articulation_signal` | `()` | Return the latest dream hypothesis signal. | [src](../../../core/services/dream_articulation.py#L423) |
| function | `_classify_candidate_state` | `(*, idle_consolidation, emergent_surface, witness_surface, loop_runtime)` | — | [src](../../../core/services/dream_articulation.py#L444) |
| function | `_build_anchor` | `(*, idle_consolidation, witness_summary, emergent_summary, loop_summary)` | — | [src](../../../core/services/dream_articulation.py#L461) |
| function | `_build_signal_type` | `(*, candidate_state, loop_summary)` | — | [src](../../../core/services/dream_articulation.py#L480) |
| function | `_title_suffix` | `(anchor)` | — | [src](../../../core/services/dream_articulation.py#L485) |
| function | `_build_summary` | `(*, candidate_state, source_inputs, body)` | — | [src](../../../core/services/dream_articulation.py#L489) |
| function | `_build_rationale` | `(*, consolidation, voice_result, witness_summary, emergent_summary)` | — | [src](../../../core/services/dream_articulation.py#L502) |
| function | `_build_support_summary` | `(*, source_inputs, candidate_state)` | — | [src](../../../core/services/dream_articulation.py#L522) |
| function | `_blocked` | `(*, reason, cadence_state, trigger, now, reference)` | — | [src](../../../core/services/dream_articulation.py#L534) |
| function | `_parse_dt` | `(value)` | — | [src](../../../core/services/dream_articulation.py#L561) |

## `core/services/dream_bias_engine.py`
_Dream bias engine — Lag 2 distillation + bias state._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_coerce_float` | `(v)` | — | [src](../../../core/services/dream_bias_engine.py#L58) |
| function | `_now` | `()` | — | [src](../../../core/services/dream_bias_engine.py#L65) |
| function | `_validate_dream_output` | `(raw)` | Sanitize LLM output — drop unknown keys, clamp values, force guards. | [src](../../../core/services/dream_bias_engine.py#L71) |
| function | `accumulate_bias` | `(prior, new, intensity)` | Add new bias values to prior, multiplied by intensity, clamped ±1.0. | [src](../../../core/services/dream_bias_engine.py#L120) |
| function | `get_active_dream_bias` | `(*, workspace_id=…)` | Read active bias, honoring kill-switch + TTL. | [src](../../../core/services/dream_bias_engine.py#L141) |
| function | `format_dream_bias_for_heartbeat` | `(*, workspace_id=…)` | Render bias as a structured awareness-section block. | [src](../../../core/services/dream_bias_engine.py#L173) |
| function | `run_dream_bias_distillation` | `(*, workspace_id=…)` | Full pipeline. Called by dream_distillation_daemon each cycle. | [src](../../../core/services/dream_bias_engine.py#L229) |
| function | `_has_minimum_dream_content` | `(*, workspace_id, settings)` | ≥2 new events (regret + aspiration) since the active bias's source_event_ids. | [src](../../../core/services/dream_bias_engine.py#L311) |
| function | `_fetch_regret_corpus` | `(*, since_iso, limit=…)` | Pull events from the 6 regret-heavy sources via the events table. | [src](../../../core/services/dream_bias_engine.py#L350) |
| function | `_summarize_payload` | `(payload, kind)` | Best-effort short-summary line for an event payload. | [src](../../../core/services/dream_bias_engine.py#L409) |
| function | `_fetch_aspiration_corpus` | `(*, since_iso, limit=…)` | Pull positive/aspiration events — kept decisions, goal progress, etc. | [src](../../../core/services/dream_bias_engine.py#L418) |
| function | `_call_llm_for_bias` | `(*, events, max_tokens)` | Call quality-lane LLM with both regret and aspiration events. | [src](../../../core/services/dream_bias_engine.py#L501) |
| function | `_upsert_dream_bias` | `(*, workspace_id, validated, source_events, ttl_hours)` | INSERT new or accumulate into existing row. | [src](../../../core/services/dream_bias_engine.py#L567) |

## `core/services/dream_carry_over.py`
_Dream Carry-Over — hypotheses that survive across sessions._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_observe_dream_signal` | `(nerve, **meta)` | Giv drømme-tilstandsovergangene en FORBRUGER (punkt 3, 15/10-2026). | [src](../../../core/services/dream_carry_over.py#L26) |
| function | `_persist_file` | `()` | — | [src](../../../core/services/dream_carry_over.py#L53) |
| function | `_ensure_loaded` | `()` | — | [src](../../../core/services/dream_carry_over.py#L76) |
| function | `_load` | `()` | — | [src](../../../core/services/dream_carry_over.py#L101) |
| function | `_save` | `()` | — | [src](../../../core/services/dream_carry_over.py#L116) |
| function | `adopt_dream` | `(*, dream_id, content, confidence=…, source_memories=…, domain=…)` | Adopt a dream hypothesis for carry-over to next session. | [src](../../../core/services/dream_carry_over.py#L205) |
| function | `_current_session_key` | `()` | Den session en præsentation hører til. | [src](../../../core/services/dream_carry_over.py#L268) |
| function | `dream_prompt_priority` | `(dreams, limit=…)` | De drømme prompten skal se først — i den rækkefølge gaten selv vælger. | [src](../../../core/services/dream_carry_over.py#L299) |
| function | `get_presentable_dream` | `()` | Get the highest-confidence dream not yet presented in THIS session. | [src](../../../core/services/dream_carry_over.py#L327) |
| function | `mark_dream_presented` | `(dream_id)` | Mark a dream as presented in the CURRENT session; track carry depth. | [src](../../../core/services/dream_carry_over.py#L342) |
| function | `confirm_dream` | `(dream_id)` | Confirm a dream hypothesis — boost confidence, track confirmed sessions. | [src](../../../core/services/dream_carry_over.py#L361) |
| function | `reject_dream` | `(dream_id)` | Reject a dream hypothesis — archive with 'was_wrong'. | [src](../../../core/services/dream_carry_over.py#L398) |
| function | `record_dream_evidence` | `(dream_id, *, supports, source, evidence, evidence_ref, domain=…)` | Registrér ÉN ekstern observation for eller imod en drøm. | [src](../../../core/services/dream_carry_over.py#L443) |
| function | `record_evidence_for_hypothesis` | `(hypothesis_id, *, supports, source, evidence, evidence_ref, domain=…)` | Før en afgjort hypotese-måling videre til de drømme der nævner den. | [src](../../../core/services/dream_carry_over.py#L553) |
| function | `promote_confirmed_dream_to_identity` | `(dream_id)` | Promote a high-confidence confirmed dream to identity evolution proposal. | [src](../../../core/services/dream_carry_over.py#L599) |
| function | `format_dream_for_prompt` | `(dream)` | Format a dream for injection into the visible prompt. | [src](../../../core/services/dream_carry_over.py#L619) |
| function | `build_dream_carry_over_surface` | `()` | — | [src](../../../core/services/dream_carry_over.py#L633) |
| function | `maybe_auto_promote_dreams` | `()` | Promote high-confidence confirmed dreams to identity proposals. Returns promoted IDs. | [src](../../../core/services/dream_carry_over.py#L658) |
| function | `_enforce_active_cap` | `()` | Hold antallet af aktive drømme under `_MAX_ACTIVE_DREAMS`. | [src](../../../core/services/dream_carry_over.py#L679) |
| function | `_maybe_fade_old_dreams` | `()` | Archive unconfirmed dreams that have been presented too many times. | [src](../../../core/services/dream_carry_over.py#L725) |

## `core/services/dream_consolidation_daemon.py`
_Dream Consolidation — semantic + LLM-driven consolidation during low-activity._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_sessions_since` | `(last_iso)` | Antal distinkte chat-sessioner med aktivitet siden ``last_iso``. Fail-OPEN: | [src](../../../core/services/dream_consolidation_daemon.py#L52) |
| function | `_acquire_consolidation_lock` | `()` | True hvis vi fik lockken (ingen anden dream kører). Best-effort, self-safe. | [src](../../../core/services/dream_consolidation_daemon.py#L75) |
| function | `_release_consolidation_lock` | `()` | — | [src](../../../core/services/dream_consolidation_daemon.py#L87) |
| function | `_storage_path` | `()` | — | [src](../../../core/services/dream_consolidation_daemon.py#L121) |
| function | `_dreams_dir` | `()` | — | [src](../../../core/services/dream_consolidation_daemon.py#L125) |
| function | `_load` | `()` | — | [src](../../../core/services/dream_consolidation_daemon.py#L129) |
| function | `_save` | `(data)` | — | [src](../../../core/services/dream_consolidation_daemon.py#L145) |
| function | `_tokens` | `(text)` | — | [src](../../../core/services/dream_consolidation_daemon.py#L157) |
| function | `_fragment_tokens` | `(text)` | Tokens fra ét fragment, uden et evt. afhugget sidste ord. | [src](../../../core/services/dream_consolidation_daemon.py#L162) |
| function | `_is_idle_enough` | `()` | True hvis systemet er i ro nok til at konsolidere drømme. | [src](../../../core/services/dream_consolidation_daemon.py#L177) |
| function | `_gather_fragments` | `()` | Collect recent text fragments from multiple sources. | [src](../../../core/services/dream_consolidation_daemon.py#L216) |
| function | `drop_boilerplate_tokens` | `(token_counter, *, fragment_count, max_doc_frequency=…)` | Fjern ord der staar i for stor en andel af fragmenterne. Ren funktion. | [src](../../../core/services/dream_consolidation_daemon.py#L300) |
| function | `_find_themes` | `(fragments)` | Cluster fragments by shared keywords into themes. | [src](../../../core/services/dream_consolidation_daemon.py#L317) |
| function | `_query_fragmented_memories` | `(theme_tokens, theme_texts)` | Find contradictory, low-confidence, or overlapping memories for a theme. | [src](../../../core/services/dream_consolidation_daemon.py#L368) |
| function | `_write_dream_note` | `(consolidation_id, themes, idle_minutes)` | Write an abstract dream note to dreams/ dir. | [src](../../../core/services/dream_consolidation_daemon.py#L451) |
| function | `extract_json_object` | `(raw)` | Træk det første JSON-objekt ud af et LLM-svar. Ren funktion, kaster aldrig. | [src](../../../core/services/dream_consolidation_daemon.py#L499) |
| function | `_llm_synthesize_dream` | `(themes, fragments, consolidation_id)` | Run a quality LLM synthesis pass over theme clusters + fragments. | [src](../../../core/services/dream_consolidation_daemon.py#L536) |
| function | `_produce_dream_artifacts` | `(synthesis, consolidation_id, themes)` | Pipe LLM synthesis output into dream notes + hypothesis signals + chronicle. | [src](../../../core/services/dream_consolidation_daemon.py#L623) |
| function | `consolidate_now` | `()` | Run one consolidation pass unconditionally (ignores cooldown). | [src](../../../core/services/dream_consolidation_daemon.py#L786) |
| function | `tick` | `(_seconds=…)` | Heartbeat hook — consolidate when idle + cooldown allows. | [src](../../../core/services/dream_consolidation_daemon.py#L854) |
| function | `list_recent_dreams` | `(*, limit=…)` | — | [src](../../../core/services/dream_consolidation_daemon.py#L885) |
| function | `build_dream_consolidation_surface` | `()` | — | [src](../../../core/services/dream_consolidation_daemon.py#L889) |
| function | `_surface_summary` | `(data)` | — | [src](../../../core/services/dream_consolidation_daemon.py#L910) |
| function | `build_dream_consolidation_prompt_section` | `()` | Announce recent dream if fresh (last 6h). | [src](../../../core/services/dream_consolidation_daemon.py#L919) |
| function | `consolidation_loop` | `(stop_event)` | Kald tick() på egen kadence og LOG udfaldet. | [src](../../../core/services/dream_consolidation_daemon.py#L965) |
| function | `start_dream_consolidation_daemon` | `()` | Start konsoliderings-tråden. Idempotent. | [src](../../../core/services/dream_consolidation_daemon.py#L986) |
| function | `stop_dream_consolidation_daemon` | `()` | Stop tråden. Self-safe. | [src](../../../core/services/dream_consolidation_daemon.py#L1002) |

