# `core.services.02` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `core/services/agent_integration_policy.py`
_Standing policy: Jarvis approves NORMAL integration of his own agents' work (side-4818f75209)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_verdict_from_delivery` | `(text)` | Udled den faglige dom af reviewerens leverance. | [src](../../../core/services/agent_integration_policy.py#L58) |
| function | `_reviewer_final_delivery` | `(conn, reviewer_assignment_id)` | Læs reviewerens afsluttende run og den dom dets leverance bærer. | [src](../../../core/services/agent_integration_policy.py#L69) |
| function | `capability` | `(repo)` | — | [src](../../../core/services/agent_integration_policy.py#L105) |
| function | `_refuse` | `(code, why, **extra)` | — | [src](../../../core/services/agent_integration_policy.py#L109) |
| function | `record_review` | `(*, owner_user_id, builder_assignment_id, reviewer_assignment_id, verdict, notes=…)` | Record a reviewer's verdict bound to the revision the reviewer was HANDED (F05). | [src](../../../core/services/agent_integration_policy.py#L113) |
| function | `_review_ok` | `(builder_assignment_id, diff_hash)` | Latest verdict for THIS diff must be explicitly positive. A later non-positive one overrides. | [src](../../../core/services/agent_integration_policy.py#L175) |
| function | `_run_tests` | `(argv, cwd)` | — | [src](../../../core/services/agent_integration_policy.py#L196) |
| function | `decide_integration` | `(*, approval_id, mandate_id, test_argv, session_id=…)` | Jarvis' standing-policy decision on one integration approval; executes it when approved. | [src](../../../core/services/agent_integration_policy.py#L207) |

## `core/services/agent_loop_core.py`
_Agentens model-/vaerktoejsloekke som ren logik (agent-contract-v1 C6, spec 12.1)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_budget_note` | `(rounds, max_rounds, messages)` | Rundebudget-noten, eller ``""`` naar den ikke skal injiceres. | [src](../../../core/services/agent_loop_core.py#L97) |
| function | `_deadline_epoch` | `(deadline_at)` | Deadline som epoch-sekunder, eller ``0.0`` naar der ingen gyldig er. | [src](../../../core/services/agent_loop_core.py#L139) |
| function | `_deadline_note` | `(minutter)` | — | [src](../../../core/services/agent_loop_core.py#L157) |
| function | `_answers_directive` | `(unanswered)` | Ordre om at svare NU ud fra det agenten allerede har fundet (26/10-2026). | [src](../../../core/services/agent_loop_core.py#L164) |
| function | `_promises_action` | `(text)` | True naar teksten lover en handling i stedet for at udfoere den. | [src](../../../core/services/agent_loop_core.py#L193) |
| function | `_declared_coverage` | `(final_text)` | Spoergsmaalsnumrene agenten SELV erklaerer besvaret. ``None`` = ingen erklaering. | [src](../../../core/services/agent_loop_core.py#L268) |
| function | `_own_task` | `(prompt)` | Kun den del af prompten der er DENNE agents opgave. | [src](../../../core/services/agent_loop_core.py#L295) |
| function | `_question_numbers` | `(prompt)` | Spoergsmaalsnumrene i opgaven, uanset om de er skrevet med ord eller som ren nummerering. | [src](../../../core/services/agent_loop_core.py#L335) |
| function | `_answered_numbers` | `(final_text, qs)` | Hvilke af opgavens spoergsmaalsnumre der faktisk er besvaret i resultatet. | [src](../../../core/services/agent_loop_core.py#L359) |
| function | `_bullet_answers` | `(final_text)` | Antal punkter i svaret der baerer indhold. | [src](../../../core/services/agent_loop_core.py#L412) |
| function | `_unanswered_questions` | `(prompt, final_text)` | Antal nummererede spoergsmaal i opgaven uden et NUMMERERET svar i resultatet. | [src](../../../core/services/agent_loop_core.py#L422) |
| function | `_unanswered_detail` | `(prompt, final_text)` | (antal, ord) — tallet OG hvad der faktisk blev maalt. | [src](../../../core/services/agent_loop_core.py#L437) |
| function | `_uden_diff` | `(tekst)` | Instruktionsteksten uden diff-bilag — se `_DIFF_START_RE` for maalingen. | [src](../../../core/services/agent_loop_core.py#L496) |
| function | `_io_wrote_something` | `(io)` | Har agenten aendret sin worktree — uanset hvilket vaerktoej den brugte? | [src](../../../core/services/agent_loop_core.py#L542) |
| function | `_blok_flag_paa` | `()` | Er blokeringssignalet slået til? Læses pr. kald, så en test kan skifte den. | [src](../../../core/services/agent_loop_core.py#L597) |
| function | `_ud_felter` | `(ud)` | (status, exit, tekst) fra et værktøjssvar. | [src](../../../core/services/agent_loop_core.py#L603) |
| function | `_ressourcer` | `(tekst)` | IPv4/CIDR og værtsnavne i en tekst — det anker der binder et kald til opgaven. | [src](../../../core/services/agent_loop_core.py#L629) |
| function | `_daekker` | `(naal, ress)` | CIDR-indeslutning: ``10.0.0.2`` dækkes af ``10.0.0.0/24``. | [src](../../../core/services/agent_loop_core.py#L639) |
| function | `_kaldet_fejlede` | `(felter)` | — | [src](../../../core/services/agent_loop_core.py#L653) |
| function | `_blokerings_grund` | `(kald_log, *, prompt, expected_result, final_text)` | Grund til at en tom leverance var en ÆRLIG BLOKERING — eller ``""``. | [src](../../../core/services/agent_loop_core.py#L658) |
| function | `_delivery_gap` | `(expected_result, final_text, total_tool_calls, prompt=…, write_calls=…, write_capable=…)` | Grunden til at leverancen ikke kan accepteres — eller ``""`` hvis den kan. | [src](../../../core/services/agent_loop_core.py#L716) |
| function | `_delivery_nudge` | `(gap)` | Ordre til en agent hvis leverance ikke kan accepteres. Navngiver hullet, ikke dommen. | [src](../../../core/services/agent_loop_core.py#L790) |
| class | `ApprovalPending` | `` | Et vaerktoejskald kraever en menneskelig godkendelse: loekken PARKERER (checkpoint) i stedet for at | [src](../../../core/services/agent_loop_core.py#L799) |
| method | `ApprovalPending.__init__` | `(self, approval_id, tool_call_id=…)` | — | [src](../../../core/services/agent_loop_core.py#L803) |
| function | `_drain_messages` | `(drain_inbox)` | Hent nye indgaaende beskeder. Fejler tavst-til-tom for RUNNET, men hoejt i loggen. | [src](../../../core/services/agent_loop_core.py#L808) |
| class | `LoopIO` | `` | — | [src](../../../core/services/agent_loop_core.py#L819) |
| method | `LoopIO.model` | `(self, *, messages, tools, requires_tools, provider, model)` | — | [src](../../../core/services/agent_loop_core.py#L820) |
| method | `LoopIO.tool` | `(self, tc)` | — | [src](../../../core/services/agent_loop_core.py#L823) |
| method | `LoopIO.after_tool` | `(self, tc, tool_out)` | — | [src](../../../core/services/agent_loop_core.py#L825) |
| method | `LoopIO.after_round` | `(self, rounds, tool_calls)` | — | [src](../../../core/services/agent_loop_core.py#L827) |
| function | `run_tool_loop` | `(io, *, prompt, tools_payload, requires_tools, provider, model, scout, max_rounds, synthesis_directive, resume=…, expected_result=…, deadline_at=…, drain_inbox=…)` | Koer loekken og returner raa tal + tekst. Kaster aldrig: en fejl bliver ``error_str``. | [src](../../../core/services/agent_loop_core.py#L830) |
| function | `_outcome` | `(final_text, total_input, total_output, total_cost, total_tool_calls, rounds, error_str, t0, parked, incomplete=…, unanswered=…, unanswered_ord=…, stop_reason=…)` | — | [src](../../../core/services/agent_loop_core.py#L1222) |

## `core/services/agent_message_receipt.py`
_En besked til et barn maa ikke fryse foraelderens tur — Fase 6._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_completion_besked` | `(agent_id, resultat, vurdering=…)` | Den tekst der leveres naar baggrundsbarnet lander. | [src](../../../core/services/agent_message_receipt.py#L46) |
| function | `_foraelder_session` | `(agent_id)` | Den samtale der startede barnet, fra barnets egen kontekst — eller "". | [src](../../../core/services/agent_message_receipt.py#L65) |
| function | `_book_completion_wakeup` | `(agent_id, resultat, vurdering=…)` | LEVER baggrundsbarnets sene svar med det samme — uden 60-sekunders-gulvet. | [src](../../../core/services/agent_message_receipt.py#L80) |
| function | `send_med_kvittering` | `(*, agent_id, content, role=…, kind=…, execution_mode=…, taalmodighed_s=…)` | Send beskeden, vent kort, og giv enten svaret eller en kvittering. | [src](../../../core/services/agent_message_receipt.py#L185) |
| function | `_koer_med_taalmodighed` | `(agent_id, udfoer, taalmodighed_s, efterbehandling=…)` | Kør barnet i en tråd med forælderens kontekst; svar eller kvittér. | [src](../../../core/services/agent_message_receipt.py#L209) |
| function | `kvittering` | `(agent_id, *, taalmodighed_s=…)` | Hvad der er ACCEPTERET — ikke hvad der blev svaret. | [src](../../../core/services/agent_message_receipt.py#L284) |
| function | `spawn_med_kvittering` | `(*, taalmodighed_s=…, efterbehandling=…, **spawn_kwargs)` | Spawn en agent, vent kort, returner enten resultat eller kvittering. | [src](../../../core/services/agent_message_receipt.py#L303) |

## `core/services/agent_model_fitness.py`
_Er denne model egnet til agent-arbejde? Svaret bygger på MÅLINGER._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_registret` | `()` | — | [src](../../../core/services/agent_model_fitness.py#L42) |
| function | `dom` | `(provider, model, *, poster=…)` | 'egnet' | 'uegnet' | 'ukendt'. Kaster aldrig. | [src](../../../core/services/agent_model_fitness.py#L50) |
| function | `_dom` | `(provider, model, poster)` | — | [src](../../../core/services/agent_model_fitness.py#L64) |
| function | `er_blokeret` | `(provider, model, *, rolle=…)` | True kun når vi har MÅLT at modellen ikke duer til værktøjs-arbejde. | [src](../../../core/services/agent_model_fitness.py#L83) |
| function | `bedste_egnede` | `(*, undtagen=…)` | Den højest scorende målte model der bestod `follows`. ('','') hvis ingen. | [src](../../../core/services/agent_model_fitness.py#L90) |
| function | `egnede_modeller` | `(*, undtagen=…, maks=…, kraever_vaerktoejer=…)` | Målte, egnede modeller — bedste først. Til rotation. | [src](../../../core/services/agent_model_fitness.py#L114) |
| function | `_levering_taelling` | `(provider, model, rolle)` | (gennemført, leveringsfejl) for kørsler der FAKTISK fik wt_write_file. | [src](../../../core/services/agent_model_fitness.py#L193) |
| function | `leveringsfejlrate` | `(provider, model, *, rolle)` | Andel leveringsfejl, eller None ved for tynd/umålt stikprøve. Kaster aldrig. | [src](../../../core/services/agent_model_fitness.py#L213) |
| function | `skal_nedflyttes` | `(provider, model, *, rolle)` | True når ruten har MÅLT høj leveringsfejl på en SKRIVEROLLE. | [src](../../../core/services/agent_model_fitness.py#L224) |

## `core/services/agent_model_policy.py`
_Modelvalg for agenter: premium-agentpulje -> ejerafhaengig fallback (agent-contract-v1 D, spec 7.1)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_navnet_udsiger_svaghed` | `(model)` | Udsiger MODELNAVNET selv at modellen er lille — eller er det bare ukendt? | [src](../../../core/services/agent_model_policy.py#L34) |
| function | `_capped` | `(rows)` | — | [src](../../../core/services/agent_model_policy.py#L69) |
| class | `ModelUnavailable` | `` | ``MODEL_UNAVAILABLE``: ingen tilladt rute. ``reasons`` er hver afvisning med aarsag. | [src](../../../core/services/agent_model_policy.py#L76) |
| method | `ModelUnavailable.__init__` | `(self, detail, reasons=…)` | — | [src](../../../core/services/agent_model_policy.py#L81) |
| class | `ProviderDenied` | `` | Ejeren maa ikke bruge denne provider (haandhaevet ved selve kaldet). | [src](../../../core/services/agent_model_policy.py#L86) |
| function | `is_platform_owner` | `(owner_user_id)` | Bjoern? Fail-closed: kan ejeren ikke afgoeres, er svaret nej. | [src](../../../core/services/agent_model_policy.py#L95) |
| function | `provider_denied_reason` | `(owner_user_id, provider)` | Tom streng = tilladt, ellers aarsagen. | [src](../../../core/services/agent_model_policy.py#L128) |
| function | `guard_call` | `(*, owner_user_id, provider, model=…)` | Kontrollen VED providerkaldet. Kaldes af hver modelanmodning for en bundet agent. | [src](../../../core/services/agent_model_policy.py#L135) |
| function | `_agent_candidates` | `(*, role, min_tokens, exclude, allow_paid)` | — | [src](../../../core/services/agent_model_policy.py#L146) |
| function | `_cost_class` | `(provider)` | — | [src](../../../core/services/agent_model_policy.py#L154) |
| function | `_evaluate` | `(provider, model, *, owner, role, needs_tools)` | (afvisningsaarsag eller '', fitness_ukendt). | [src](../../../core/services/agent_model_policy.py#L159) |
| function | `_split_requested` | `(requested)` | ('provider','model') for ``provider/model`` eller et bart modelnavn fra kataloget; ellers ('',''). | [src](../../../core/services/agent_model_policy.py#L182) |
| function | `_deepseek_budget_reason` | `()` | Tom = indenfor budget. Fail-closed: et ukendt budget er et afslag, ikke et ja. | [src](../../../core/services/agent_model_policy.py#L205) |
| function | `_estimate_cost` | `(provider, model, budget_tokens)` | — | [src](../../../core/services/agent_model_policy.py#L220) |
| function | `_cli_model_for` | `(provider, role, requested)` | Rollens model — men KUN naar intet valg er taget. | [src](../../../core/services/agent_model_policy.py#L266) |
| function | `decide_route` | `(*, owner_user_id, requested_model=…, hard=…, role=…, needs_tools=…, min_tokens=…, budget_tokens=…, exclude=…)` | Faststil ruten FOER agenten oprettes. Rejser ``ModelUnavailable`` hvis ingen rute er tilladt. | [src](../../../core/services/agent_model_policy.py#L285) |

## `core/services/agent_model_router.py`
_Modelkald for en agent: genvalidering ved kaldet og failover i kandidatkaeden (agent-contract-v1 D)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `ModelCallFailed` | `` | Modelkaldet svigtede (provider, kredit, circuit breaker). Bruges af strict-stien. | [src](../../../core/services/agent_model_router.py#L28) |
| method | `ModelCallFailed.__init__` | `(self, detail, *, provider=…, model=…)` | — | [src](../../../core/services/agent_model_router.py#L33) |
| function | `bound_owner` | `(agent_id)` | Agentens autentificerede ejer, eller '' for en legacy-agent. | [src](../../../core/services/agent_model_router.py#L38) |
| function | `_chain` | `(agent_id)` | — | [src](../../../core/services/agent_model_router.py#L46) |
| function | `_effectful` | `(agent)` | — | [src](../../../core/services/agent_model_router.py#L55) |
| function | `_current_run` | `(latest, run_id)` | Det forsoeg der koerer nu: kalderens run (foelg failover-kaeden), ellers assignmentets seneste run. | [src](../../../core/services/agent_model_router.py#L59) |
| function | `_switch` | `(agent_id, latest, cand, why, run_id=…, chain=…)` | Failover som NYT synligt runforsoeg (G, spec 7.1): det svigtede forsoeg faar sin egen fejlpost, et nyt | [src](../../../core/services/agent_model_router.py#L69) |
| function | `call_agent_model` | `(*, agent, tools_executed=…, facade=…, run_id=…, **execute_kwargs)` | Kald agentens model. ``execute_kwargs`` er argumenterne til ``execute_with_role_or_fallback``. | [src](../../../core/services/agent_model_router.py#L110) |
| function | `_facade` | `()` | — | [src](../../../core/services/agent_model_router.py#L173) |

## `core/services/agent_observation_compressor.py`
_Agent observation compressor — Mastra-style intra-session compression._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_now_iso` | `()` | — | [src](../../../core/services/agent_observation_compressor.py#L63) |
| function | `compress_agent_run` | `(*, agent_id, role, goal, raw_output, proposer=…, user_id=…)` | Run cheap-lane LLM summarisation, store as agent_observation. | [src](../../../core/services/agent_observation_compressor.py#L67) |
| function | `list_agent_observations` | `(*, role=…, agent_id=…, days_back=…, limit=…)` | — | [src](../../../core/services/agent_observation_compressor.py#L137) |
| function | `get_agent_observation` | `(obs_id)` | — | [src](../../../core/services/agent_observation_compressor.py#L179) |
| function | `mark_stale_observations` | `(*, days=…)` | Mark records older than N days as stale (for decay tracking). | [src](../../../core/services/agent_observation_compressor.py#L198) |
| function | `_exec_compress_agent_run` | `(args)` | — | [src](../../../core/services/agent_observation_compressor.py#L230) |
| function | `_exec_list_agent_observations` | `(args)` | — | [src](../../../core/services/agent_observation_compressor.py#L240) |
| function | `_exec_get_agent_observation` | `(args)` | — | [src](../../../core/services/agent_observation_compressor.py#L255) |

## `core/services/agent_outcomes_log.py`
_Agent Outcomes Log — persists solo-agent task completions to AGENT_OUTCOMES.md._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_log_file` | `()` | — | [src](../../../core/services/agent_outcomes_log.py#L16) |
| function | `append_agent_outcome` | `(*, agent_id, name, goal, outcome, execution_mode=…)` | Append a completed agent outcome to AGENT_OUTCOMES.md. | [src](../../../core/services/agent_outcomes_log.py#L23) |
| function | `get_recent_agent_outcomes` | `(limit=…)` | Return the most recent agent outcomes (newest-first). | [src](../../../core/services/agent_outcomes_log.py#L47) |
| function | `build_agent_outcomes_prompt_lines` | `(limit=…)` | Return compact prompt lines for recent agent outcomes. | [src](../../../core/services/agent_outcomes_log.py#L57) |
| function | `build_agent_outcomes_surface` | `(limit=…)` | Build structured surface dict for runtime_self_model and MC. | [src](../../../core/services/agent_outcomes_log.py#L70) |
| function | `_parse_entries` | `(content)` | — | [src](../../../core/services/agent_outcomes_log.py#L83) |
| function | `_parse_single_entry` | `(block)` | — | [src](../../../core/services/agent_outcomes_log.py#L96) |
| function | `_extract_section` | `(block, heading)` | — | [src](../../../core/services/agent_outcomes_log.py#L129) |

## `core/services/agent_parking.py`
_Parkering og genoptagelse af et barn der venter paa en approval (agent-contract-v1 F4b, spec 8.2)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `set_assignment_status` | `(*, assignment_id, status, only_from)` | Atomisk statusskifte inden for de aabne tilstande. ``False`` hvis den ikke stod i ``only_from``. | [src](../../../core/services/agent_parking.py#L26) |
| function | `park_run` | `(*, agent, run_id, result, thread_id=…)` | Gem checkpointen og sæt tilstandene. Returnerer agentens detaljeflade (som en almindelig tur). | [src](../../../core/services/agent_parking.py#L36) |
| function | `take_resume` | `(agent_id)` | Er agenten parkeret og afgjort? Tag checkpointen (atomisk) og returnér loekkens ``resume``-dict, eller | [src](../../../core/services/agent_parking.py#L65) |
| function | `resume_decided` | `(start)` | Genoptag alle parkerede agenter hvis approval er afgjort. ``start(agent_id)`` starter udfoerelsen | [src](../../../core/services/agent_parking.py#L88) |

## `core/services/agent_pool_router.py`
_Agent-pool router (spec §4 + §5.5). Tyndt lag over central_route så agenter_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `route_agent_task` | `(*, kind=…, min_tokens=…, quality_threshold=…, allow_paid=…, exclude=…, owner_user_id=…)` | Vælg (provider, model) for en agent-task via central_route. Aldrig tør. | [src](../../../core/services/agent_pool_router.py#L41) |
| function | `_load_task_scores` | `(provider, model)` | Nuværende task_scores for (provider, model) fra runtime-state. {} ved intet. | [src](../../../core/services/agent_pool_router.py#L114) |
| function | `_save_task_scores` | `(provider, model, scores)` | — | [src](../../../core/services/agent_pool_router.py#L125) |
| function | `update_task_score` | `(*, provider, model, kind, outcome_quality, lr=…)` | §4.4 kvalitets-læring: EMA-opdatér task_score for (model, kind) fra et | [src](../../../core/services/agent_pool_router.py#L133) |

## `core/services/agent_pool_surface.py`
_Agent-puljen — en LET liste man kan filtrere i._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_rows` | `(sql, params=…)` | — | [src](../../../core/services/agent_pool_surface.py#L37) |
| function | `agent_liste` | `(*, status=…, rolle=…, soeg=…, limit=…, offset=…)` | Agenterne med deres koersels-tal. Ét opslag, filtrerbart, sideinddelt. | [src](../../../core/services/agent_pool_surface.py#L43) |
| function | `_varighed` | `(start, slut)` | Sekunder mellem to tidsstempler. 0 naar vi ikke kan regne det ud. | [src](../../../core/services/agent_pool_surface.py#L118) |
| function | `pool_opsummering` | `(timer=…)` | Puljens tilstand: hvor mange, hvilke roller, hvad koster de, hvor er graenserne. | [src](../../../core/services/agent_pool_surface.py#L132) |
| function | `seneste_arbejde` | `(limit=…)` | De nyeste koersler paa tvaers af agenter — «hvad sker der lige nu». | [src](../../../core/services/agent_pool_surface.py#L188) |

## `core/services/agent_prompt_layers.py`
_De tre versionsmaerkede promptlag for en agentrequest + snapshot foer foerste modelkald (C3)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `ensure_prompt_tables` | `(conn)` | — | [src](../../../core/services/agent_prompt_layers.py#L37) |
| function | `_sha` | `(text)` | — | [src](../../../core/services/agent_prompt_layers.py#L58) |
| function | `_redact` | `(text)` | — | [src](../../../core/services/agent_prompt_layers.py#L62) |
| function | `build_layered_prompt` | `(*, agent, messages_text, execution_mode, extra_instruction=…)` | Byg de tre lag, eller ``None`` for en agent uden aabent assignment (legacy-vejen). | [src](../../../core/services/agent_prompt_layers.py#L71) |
| function | `snapshot_prompt` | `(*, run_id, agent, layers, tools_payload=…)` | Gem den effektive prompt + versioner + modelrute + vaerktoejsskema FOER foerste modelkald. | [src](../../../core/services/agent_prompt_layers.py#L142) |
| function | `get_prompt_snapshot` | `(*, owner_user_id, run_id)` | Ejer-kontrolleret opslag; en andens run er ``None``. | [src](../../../core/services/agent_prompt_layers.py#L168) |

## `core/services/agent_relay.py`
_Agent relay — direct A→B messaging between sub-agents._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `relay_message` | `(*, from_agent_id, to_agent_id, content, kind=…)` | Send a message from agent A to agent B. | [src](../../../core/services/agent_relay.py#L25) |
| function | `relay_to_role` | `(*, from_agent_id, council_id, role, content, kind=…)` | Send to whoever in this council holds the given role. | [src](../../../core/services/agent_relay.py#L82) |
| function | `_exec_relay_message` | `(args)` | — | [src](../../../core/services/agent_relay.py#L107) |
| function | `_exec_relay_to_role` | `(args)` | — | [src](../../../core/services/agent_relay.py#L116) |

## `core/services/agent_result_inbox.py`
_Leverer agenters terminale resultater ind i parentens modelrequest (A/B, §6)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_render` | `(msgs, *, leveret_i_runde=…)` | — | [src](../../../core/services/agent_result_inbox.py#L23) |
| function | `_render_state` | `(p)` | Tilstandsbesked (ikke et resultat): et uvist udfald. Hverken succes eller noget at genforsoege. | [src](../../../core/services/agent_result_inbox.py#L64) |
| function | `_render_approvals` | `(rows)` | — | [src](../../../core/services/agent_result_inbox.py#L73) |
| function | `_claim_for_model_step_parts` | `(*, owner_user_id, session_id, runde=…)` | Claim nye leverancer og returnér ``(varigt indhold, aktuel status)``. | [src](../../../core/services/agent_result_inbox.py#L83) |
| function | `claim_for_model_step` | `(*, owner_user_id, session_id, runde=…)` | Claim alle ubehandlede resultater og render den bagudkompatible blok. | [src](../../../core/services/agent_result_inbox.py#L115) |
| function | `add_to_turn_tail` | `(tur_hale, *, owner_user_id, session_id, runde=…)` | Claim det der venter og haeft det VEDVARENDE paa turens hale (resten af turen). | [src](../../../core/services/agent_result_inbox.py#L125) |

## `core/services/agent_result_inbox_adapter.py`
_Fixed server-owned `agent_result` source authority and atomic scoped ACK (M4)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_read_conn` | `()` | Pure read-only checkout; never runs DDL under a dedicated writer lock. | [src](../../../core/services/agent_result_inbox_adapter.py#L25) |
| function | `_ensure_tables_ready` | `()` | Ensure contract + feed tables BEFORE entering a dedicated writer TX. | [src](../../../core/services/agent_result_inbox_adapter.py#L31) |
| function | `_assignment_lineage` | `(*, assignment_id, agent_id, owner_id, session_id, parent_agent_id, parent_run_id, operation, created_at)` | — | [src](../../../core/services/agent_result_inbox_adapter.py#L39) |
| function | `_canon` | `(value)` | Kanonisk owner-id; raa discord-id og kanonisk hash giver samme resultat. | [src](../../../core/services/agent_result_inbox_adapter.py#L66) |
| function | `_authenticated_code_context` | `()` | Read-only live validation of current authenticated scope, user, and role. | [src](../../../core/services/agent_result_inbox_adapter.py#L78) |
| function | `capture_assignment_creation_context` | `(*, owner_user_id, origin_session_id)` | Read-only live capture of authenticated M1 creation scope; None if missing/mismatched. | [src](../../../core/services/agent_result_inbox_adapter.py#L95) |
| function | `serialize_assignment_binding` | `(creation_ctx, *, assignment_id, agent_id, owner_user_id, origin_session_id, parent_agent_id, parent_run_id, operation, created_at)` | Pure serialization of validated creation context (zero DB/pooled calls). | [src](../../../core/services/agent_result_inbox_adapter.py#L119) |
| function | `_parse_binding_for_row` | `(row)` | Pure in-memory verification of stored binding JSON against immutable row columns. | [src](../../../core/services/agent_result_inbox_adapter.py#L179) |
| function | `resolve_authority` | `(source_id, occurrence_id)` | Pure SELECT reconstruction of `SourceAuthority` (no schema DDL, no writes). | [src](../../../core/services/agent_result_inbox_adapter.py#L227) |
| function | `assess_closure` | `(conn, row, identity)` | Historical direct-result evidence from the planner's read snapshot. | [src](../../../core/services/agent_result_inbox_adapter.py#L304) |
| function | `wake_gate` | `(auth)` | — | [src](../../../core/services/agent_result_inbox_adapter.py#L426) |
| function | `source_event` | `(post, event)` | Wait-contract wakes use `wait:` prefix; direct agent results stay notify-only. | [src](../../../core/services/agent_result_inbox_adapter.py#L433) |
| function | `build_execution_prompt` | `(post)` | — | [src](../../../core/services/agent_result_inbox_adapter.py#L442) |
| function | `pending_agent_results` | `(scope=…)` | Pure SELECT query for unacknowledged terminal agent results in exact canonical owner+session. | [src](../../../core/services/agent_result_inbox_adapter.py#L450) |
| function | `acknowledge_agent_result` | `(assignment_id, *, actor=…, _tx_hook=…)` | Atomically ACK feed ref + exact `agent_result_outbox` row on a dedicated ClosingConnection. | [src](../../../core/services/agent_result_inbox_adapter.py#L517) |

## `core/services/agent_retention.py`
_Retention for agentartefakter og agentens hukommelse (agent-contract-v1 leverance C, hul 4; spec 12.1)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_iso` | `(dt)` | — | [src](../../../core/services/agent_retention.py#L50) |
| function | `_parse` | `(value)` | — | [src](../../../core/services/agent_retention.py#L54) |
| function | `_assignment_state` | `(conn, assignment_id, names_worktree)` | Hvorfor (``reason``) et assignments artefakter er beskyttet - eller hvornaar de udloeber (``expires``). | [src](../../../core/services/agent_retention.py#L62) |
| function | `_expire` | `(conn, rec, now)` | Slet filen (kun hvis stien er den forventede) og goer posten til en tombstone. Idempotent. | [src](../../../core/services/agent_retention.py#L110) |
| function | `sweep_artifacts` | `(*, now=…)` | — | [src](../../../core/services/agent_retention.py#L137) |
| function | `sweep_memory` | `(*, now=…)` | Luk-retention for agentens egen hukommelse. Roerer aldrig en agent der ikke er ``closed``. | [src](../../../core/services/agent_retention.py#L165) |
| function | `run` | `(*, now=…)` | Hele retentionrunden: worktrees (7/14/30 dage), artefakter, hukommelse. Hver del er uafhaengig. | [src](../../../core/services/agent_retention.py#L202) |
| function | `_opsummering` | `(result)` | Én linje der kan læses i journalen: hvad runden faktisk fjernede. | [src](../../../core/services/agent_retention.py#L233) |
| function | `run_if_due` | `()` | Throttlet til højst én runde i timen pr. proces (runden er idempotent, saa to processer er ufarligt). | [src](../../../core/services/agent_retention.py#L260) |

## `core/services/agent_runtime.py`
_Agent runtime — sub-agents, councils, swarms (facade)._

_(no top-level classes or functions)_

## `core/services/agent_runtime_base.py`
_Agent runtime — shared foundation (imports, constants, role templates, helpers)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_facade` | `()` | Return the facade module so monkeypatch-through-facade is honored. | [src](../../../core/services/agent_runtime_base.py#L64) |
| function | `_role_needs_tools` | `(role)` | — | [src](../../../core/services/agent_runtime_base.py#L91) |
| function | `_tool_using_roles` | `()` | Rollerne der faktisk får værktøjer — udledt, ikke håndholdt. | [src](../../../core/services/agent_runtime_base.py#L98) |
| function | `agent_tools_enabled` | `()` | Read the reversible ``agent_tools_enabled`` runtime-state flag. | [src](../../../core/services/agent_runtime_base.py#L154) |
| function | `set_agent_tools_enabled` | `(enabled, *, role=…)` | Flip the ``agent_tools_enabled`` flag. Returns the CURRENT value. | [src](../../../core/services/agent_runtime_base.py#L169) |
| function | `_build_agent_tools_payload` | `(allowed_tools, *, ceiling=…)` | Build an OpenAI-compat tools array from an agent's allowed_tools. | [src](../../../core/services/agent_runtime_base.py#L189) |
| function | `_worktree_path_for_agent` | `(agent_id)` | Agentens faktiske worktree-sti, eller ``""`` hvis den ikke har et. | [src](../../../core/services/agent_runtime_base.py#L244) |
| function | `_map_work_root` | `(arguments, worktree_path)` | Oversaet ``/work/...`` til worktree'ens virkelige sti, in-place. | [src](../../../core/services/agent_runtime_base.py#L265) |
| function | `_execute_agent_tool_call` | `(tool_call, *, agent_id)` | Execute one model-issued tool call through the guarded dispatcher. | [src](../../../core/services/agent_runtime_base.py#L289) |
| function | `_run_agent_tool_loop` | `(*, agent, prompt, requires_tools, run_id=…, resume=…)` | Run an agent turn WITH a real tools array + tool-execution loop. | [src](../../../core/services/agent_runtime_base.py#L433) |
| class | `_InProcessLoopIO` | `` | Loekkens I/O naar den koerer i serverprocessen (dagens adfaerd, uaendret). | [src](../../../core/services/agent_runtime_base.py#L523) |
| method | `_InProcessLoopIO.__init__` | `(self, *, agent, run_id, resume=…)` | — | [src](../../../core/services/agent_runtime_base.py#L526) |
| method | `_InProcessLoopIO._persist_usage` | `(self, result)` | Skriv de akkumulerede tal til runnet med det samme — H4, 7/12-2026. | [src](../../../core/services/agent_runtime_base.py#L550) |
| method | `_InProcessLoopIO.model` | `(self, *, messages, tools, requires_tools, provider, model)` | — | [src](../../../core/services/agent_runtime_base.py#L584) |
| method | `_InProcessLoopIO.run_id` | `(self)` | — | [src](../../../core/services/agent_runtime_base.py#L603) |
| method | `_InProcessLoopIO.tool` | `(self, tc)` | — | [src](../../../core/services/agent_runtime_base.py#L606) |
| method | `_InProcessLoopIO.after_tool` | `(self, tc, tool_out)` | — | [src](../../../core/services/agent_runtime_base.py#L627) |
| method | `_InProcessLoopIO.wrote_something` | `(self)` | Har agenten aendret worktree'en — uanset hvilket vaerktoej den brugte? | [src](../../../core/services/agent_runtime_base.py#L630) |
| method | `_InProcessLoopIO._maalt_skrivning` | `(self)` | — | [src](../../../core/services/agent_runtime_base.py#L656) |
| method | `_InProcessLoopIO.after_round` | `(self, rounds, tool_calls)` | — | [src](../../../core/services/agent_runtime_base.py#L667) |
| method | `_InProcessLoopIO.budget_remaining` | `(self, total_input, total_output)` | Tokens tilbage under assignmentets loft, eller ``None`` hvis intet loft kan laeses. | [src](../../../core/services/agent_runtime_base.py#L675) |
| method | `_InProcessLoopIO.over_budget` | `(self, rounds, total_input, total_output, total_cost)` | Persistér forbruget UNDERVejs og stop naar assignmentets loft er naaet — H4, 7/12-2026. | [src](../../../core/services/agent_runtime_base.py#L698) |
| function | `_bogfoer_start` | `(agent, run_id, tc)` | Startposten for et vaerktoejskald (status ``running``, ``started_at`` sat, ingen ``finished_at``). | [src](../../../core/services/agent_runtime_base.py#L734) |
| function | `_bogfoer_vaerktoejskald` | `(agent, run_id, tc, tool_out)` | BOGFOER KALDET (db + per-agent transcript). `agent_tool_calls` havde foer NUL kaldere: | [src](../../../core/services/agent_runtime_base.py#L750) |
| function | `_loop_result` | `(o, *, scout, provider, model)` | — | [src](../../../core/services/agent_runtime_base.py#L799) |
| function | `_role_prompt` | `(intro, *, tools=…, structured=…)` | Compose a role intro with the shared discipline blocks. ``tools`` adds the | [src](../../../core/services/agent_runtime_base.py#L992) |
| function | `tools_for_policy` | `(policy)` | Concrete tool-name allowlist for a tool_policy. Unknown/empty → []. | [src](../../../core/services/agent_runtime_base.py#L1072) |
| function | `_now_iso` | `()` | — | [src](../../../core/services/agent_runtime_base.py#L1212) |
| function | `_json_loads` | `(raw, fallback)` | — | [src](../../../core/services/agent_runtime_base.py#L1216) |

## `core/services/agent_runtime_council.py`
_Agent runtime — council & swarm collective rounds._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_trim` | `(text, limit=…)` | Forkort en position synligt. Selve reglen bor i `text_clip`. | [src](../../../core/services/agent_runtime_council.py#L50) |
| function | `_parse_percent_confidence` | `(text)` | — | [src](../../../core/services/agent_runtime_council.py#L61) |
| function | `_extract_confidence` | `(text)` | — | [src](../../../core/services/agent_runtime_council.py#L79) |
| function | `_extract_vote` | `(text)` | — | [src](../../../core/services/agent_runtime_council.py#L96) |
| function | `_format_peer_context` | `(messages, *, target_agent_id=…, limit=…)` | — | [src](../../../core/services/agent_runtime_council.py#L110) |
| function | `_detect_swarm_conflicts` | `(outputs)` | Detect disagreements across swarm/council outputs. | [src](../../../core/services/agent_runtime_council.py#L121) |
| function | `_load_council_model_config` | `()` | Read ~/.jarvis-v2/config/council_models.json, return role_models list. | [src](../../../core/services/agent_runtime_council.py#L142) |
| function | `create_council_session_runtime` | `(*, topic, roles=…, owner_agent_id=…, member_models=…)` | — | [src](../../../core/services/agent_runtime_council.py#L155) |
| function | `create_swarm_session_runtime` | `(*, topic, roles=…, owner_agent_id=…, member_models=…)` | — | [src](../../../core/services/agent_runtime_council.py#L205) |
| function | `post_council_message` | `(*, council_id, content, kind=…, role=…)` | — | [src](../../../core/services/agent_runtime_council.py#L255) |
| function | `_derive_initiative` | `(synthesis, *, topic=…)` | Distil a short, actionable initiative string from a synthesis. | [src](../../../core/services/agent_runtime_council.py#L278) |
| function | `_augment_council_surface` | `(council_id, *, conclusion, initiative=…)` | Build the collective-round return dict with conclusion + initiative. | [src](../../../core/services/agent_runtime_council.py#L308) |
| function | `_run_collective_round` | `(council_id, *, mode)` | Run one collective (council or swarm) round to a conclusion. | [src](../../../core/services/agent_runtime_council.py#L327) |
| function | `_close_council_agents` | `(council_id)` | Mark all council member agents as completed to release spawn slots. | [src](../../../core/services/agent_runtime_council.py#L676) |
| function | `_build_council_role_prefixed_summary` | `(members)` | — | [src](../../../core/services/agent_runtime_council.py#L699) |
| function | `run_council_round` | `(council_id)` | Run one council round and ALWAYS close the session afterwards. | [src](../../../core/services/agent_runtime_council.py#L710) |
| function | `run_swarm_round` | `(council_id)` | Run one swarm round and ALWAYS close the session afterwards. | [src](../../../core/services/agent_runtime_council.py#L727) |

## `core/services/agent_runtime_spawn.py`
_Agent runtime — spawn, execution, messaging, scheduling & lifecycle._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_maybe_relay_watcher_signal` | `(*, agent_id, name, text)` | Emit watcher.signal event when output contains notable content. | [src](../../../core/services/agent_runtime_spawn.py#L55) |
| function | `_spawn_depth_for` | `(parent_agent_id)` | Return depth for a new child agent (parent_depth + 1). | [src](../../../core/services/agent_runtime_spawn.py#L80) |
| function | `_scout_maa_betale` | `(role, tool_policy)` | Må denne agent vælge blandt de BETALTE udbydere? | [src](../../../core/services/agent_runtime_spawn.py#L113) |
| function | `spawn_agent_task` | `(*, role, goal, system_prompt=…, tool_policy=…, allowed_tools=…, parent_agent_id=…, persistent=…, ttl_seconds=…, budget_tokens=…, max_turns=…, context=…, result_contract=…, execution_mode=…, auto_execute=…, council_id=…, provider=…, respekter_model=…, model=…, contract=…)` | — | [src](../../../core/services/agent_runtime_spawn.py#L138) |
| function | `_agent_thread_id` | `(agent_id)` | — | [src](../../../core/services/agent_runtime_spawn.py#L459) |
| function | `_format_messages` | `(messages, *, limit=…)` | — | [src](../../../core/services/agent_runtime_spawn.py#L468) |
| function | `_result_contract_text` | `(contract)` | — | [src](../../../core/services/agent_runtime_spawn.py#L481) |
| function | `_build_agent_prompt` | `(*, agent, messages, execution_mode, extra_instruction=…)` | — | [src](../../../core/services/agent_runtime_spawn.py#L488) |
| function | `_snapshot_tools` | `(agent)` | Det vaerktoejsskema agenten faktisk faar (tomt naar den koerer uden haender). | [src](../../../core/services/agent_runtime_spawn.py#L510) |
| function | `_live_run` | `(run_id)` | Det runforsoeg der koerer nu (G): foelger en failover-kaede; aldrig en undtagelse. | [src](../../../core/services/agent_runtime_spawn.py#L534) |
| function | `execute_agent_task` | `(*, agent_id, thread_id=…, execution_mode=…)` | Koer et barns arbejde. | [src](../../../core/services/agent_runtime_spawn.py#L554) |
| function | `_execute_agent_task_impl` | `(*, agent_id, thread_id=…, execution_mode=…)` | — | [src](../../../core/services/agent_runtime_spawn.py#L618) |
| function | `send_message_to_agent` | `(*, agent_id, content, role=…, kind=…, execution_mode=…, auto_execute=…)` | — | [src](../../../core/services/agent_runtime_spawn.py#L1211) |
| function | `send_peer_message` | `(*, from_agent_id, to_agent_id, content, kind=…)` | — | [src](../../../core/services/agent_runtime_spawn.py#L1239) |
| function | `_council_thread_id` | `(council_id)` | — | [src](../../../core/services/agent_runtime_spawn.py#L1267) |
| function | `schedule_agent_task` | `(*, agent_id, schedule_kind=…, delay_seconds=…, schedule_expr=…, activate=…)` | — | [src](../../../core/services/agent_runtime_spawn.py#L1271) |
| function | `cleanup_stale_agents` | `(*, waiting_timeout_minutes=…, failed_timeout_minutes=…, active_timeout_minutes=…, starting_timeout_minutes=…, blocked_timeout_minutes=…, max_per_run=…)` | Auto-cancel agents hanging in non-terminal states for too long. | [src](../../../core/services/agent_runtime_spawn.py#L1309) |
| function | `run_due_agent_schedules` | `(*, limit=…)` | — | [src](../../../core/services/agent_runtime_spawn.py#L1529) |
| function | `_check_spawn_limits` | `()` | — | [src](../../../core/services/agent_runtime_spawn.py#L1573) |
| function | `_check_budget_and_expire` | `(agent_id, *, tokens_used)` | Expire agent if it has exceeded its token budget. Returns True if expired. | [src](../../../core/services/agent_runtime_spawn.py#L1582) |
| function | `_check_max_turns_and_expire` | `(agent_id)` | Expire agent if it has reached its max_turns limit. Returns True if expired. | [src](../../../core/services/agent_runtime_spawn.py#L1621) |
| function | `_schedule_retry_backoff` | `(agent_id, failure_count)` | Schedule a retry with exponential backoff. Returns delay seconds. | [src](../../../core/services/agent_runtime_spawn.py#L1651) |
| function | `cancel_agent` | `(agent_id, *, note=…)` | — | [src](../../../core/services/agent_runtime_spawn.py#L1666) |
| function | `suspend_agent` | `(agent_id, *, note=…)` | — | [src](../../../core/services/agent_runtime_spawn.py#L1685) |
| function | `resume_agent` | `(agent_id)` | — | [src](../../../core/services/agent_runtime_spawn.py#L1702) |
| function | `expire_agent` | `(agent_id, *, reason=…)` | — | [src](../../../core/services/agent_runtime_spawn.py#L1721) |
| function | `promote_agent_result` | `(agent_id, *, note=…)` | File an autonomy proposal to promote the agent's latest result to Jarvis memory. | [src](../../../core/services/agent_runtime_spawn.py#L1743) |
| function | `_frisk` | `(agent, *, minutter=…)` | Er raekken roert for nylig? Bruges KUN til at afgoere om et tomt | [src](../../../core/services/agent_runtime_spawn.py#L1783) |
| function | `recover_crashed_agents` | `()` | Called on API startup: reset agents that were mid-execution when the process died. | [src](../../../core/services/agent_runtime_spawn.py#L1800) |

## `core/services/agent_runtime_surfaces.py`
_Agent runtime — read surfaces (agent + council/swarm projections)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `build_agent_runtime_surface` | `(limit=…)` | — | [src](../../../core/services/agent_runtime_surfaces.py#L31) |
| function | `enrich_agent_surface` | `(agent)` | — | [src](../../../core/services/agent_runtime_surfaces.py#L63) |
| function | `build_agent_detail_surface` | `(agent_id)` | — | [src](../../../core/services/agent_runtime_surfaces.py#L105) |
| function | `build_council_surface` | `(limit=…)` | — | [src](../../../core/services/agent_runtime_surfaces.py#L112) |
| function | `enrich_council_surface` | `(session)` | — | [src](../../../core/services/agent_runtime_surfaces.py#L136) |
| function | `build_council_detail_surface` | `(council_id)` | — | [src](../../../core/services/agent_runtime_surfaces.py#L149) |
| function | `_progress_label` | `(*, agent, latest_run)` | — | [src](../../../core/services/agent_runtime_surfaces.py#L156) |

## `core/services/agent_sandbox.py`
_bubblewrap-sandbox til en agent-worker (agent-contract-v1 C6b, spec 12.1)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `SandboxUnavailable` | `` | Sandboxen kan ikke etableres - agentens loekke maa ikke koere usandboxet. | [src](../../../core/services/agent_sandbox.py#L54) |
| function | `bwrap_path` | `()` | — | [src](../../../core/services/agent_sandbox.py#L58) |
| function | `python_prefixes` | `()` | — | [src](../../../core/services/agent_sandbox.py#L65) |
| function | `sandbox_python_mounts` | `()` | ``(kilde, maal)`` for hvert Python-prefix - kilden bindes til en NEUTRAL sti uden for /home. | [src](../../../core/services/agent_sandbox.py#L73) |
| function | `sandbox_path` | `(path)` | Den sti ``path`` har INDE i sandboxen. | [src](../../../core/services/agent_sandbox.py#L78) |
| function | `build_bwrap_argv` | `(command, *, pass_fds=…, extra_env=…, worker_files=…, rw_binds=…, chdir=…, mounts=…, nproc_limit=…)` | Byg ``bwrap``-kommandolinjen for ``command`` (som koeres INDE i sandboxen). | [src](../../../core/services/agent_sandbox.py#L91) |
| function | `pids_limit_disabled` | `()` | — | [src](../../../core/services/agent_sandbox.py#L144) |
| function | `scope_env` | `()` | Miljoeet ``systemd-run --user`` skal bruge. En systemd-service har ofte ikke ``XDG_RUNTIME_DIR``. | [src](../../../core/services/agent_sandbox.py#L148) |
| function | `_scope_argv` | `(limit)` | — | [src](../../../core/services/agent_sandbox.py#L157) |
| function | `cgroup_pids_available` | `(*, force=…)` | Kan vi lave en cgroup-scope med ``TasksMax`` for den aktuelle bruger? Cachet i 30 s (brugerens | [src](../../../core/services/agent_sandbox.py#L164) |
| function | `nproc_fallback_allowed` | `()` | Maa RLIMIT_NPROC-vejen bruges her? KUN i det VERIFICEREDE isolerede testmiljoe. | [src](../../../core/services/agent_sandbox.py#L185) |
| function | `pids_prefix` | `(limit)` | ``systemd-run --user --scope -p TasksMax=N`` foer bwrap, eller ``[]`` hvis graensen er fravalgt. | [src](../../../core/services/agent_sandbox.py#L203) |
| function | `nproc_limit` | `(limit)` | Den tredje vej: RLIMIT_NPROC inde i sandboxens EGET user-namespace. | [src](../../../core/services/agent_sandbox.py#L218) |
| function | `resource_prefix` | `(*, address_space, cpu_seconds, open_files=…, file_size=…)` | ``prlimit`` foer bwrap: graenserne arves af workeren og kan ikke haeves derinde. | [src](../../../core/services/agent_sandbox.py#L241) |
| function | `spawn_in_sandbox` | `(command, *, pass_fds=…, stdout=…, stderr=…, address_space=…, cpu_seconds=…, extra_env=…, worker_files=…, rw_binds=…, chdir=…, stdin=…, file_size=…, mounts=…, pids_limit=…)` | Start ``command`` i sandboxen under en cgroup-scope med ``TasksMax=pids_limit`` (fork-bombe-vaern). | [src](../../../core/services/agent_sandbox.py#L253) |
| function | `sandbox_usable` | `()` | Smoketest: kan et trivielt program koere i sandboxen? (ja/nej, grund) | [src](../../../core/services/agent_sandbox.py#L273) |

## `core/services/agent_self_evaluation.py`
_Agent self-evaluation — track quality, adherence, goal progress (READ-ONLY)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_som_int` | `(vaerdi)` | Læs et tælletal fra et signal — 0 hvis det ikke kan læses. | [src](../../../core/services/agent_self_evaluation.py#L108) |
| function | `_score_daemons` | `(indre)` | 0-10: kørte daemon-sweepet, og hvad kostede fejlene? | [src](../../../core/services/agent_self_evaluation.py#L123) |
| function | `_dispatch_udrettede` | `(act)` | Udleder om et dispatch faktisk udrettede noget — af dets EGNE felter. | [src](../../../core/services/agent_self_evaluation.py#L139) |
| function | `_reaction_reasons` | `(signals)` | De signaler der KRÆVER handling — fælles for reaktionsleddet og `had_priorities`. | [src](../../../core/services/agent_self_evaluation.py#L169) |
| function | `_score_reaktion` | `(signals, priorities, actions, *, act=…)` | 0-45: så slaget noget der krævede handling — og handlede det? | [src](../../../core/services/agent_self_evaluation.py#L185) |
| function | `_previous_eval` | `()` | — | [src](../../../core/services/agent_self_evaluation.py#L237) |
| function | `_score_novelty` | `(nu, foer)` | Gav dette slag noget ANDET end det forrige? | [src](../../../core/services/agent_self_evaluation.py#L248) |
| function | `_score_outcome` | `(act, actions)` | 0-35: blev slagets eget arbejde efterprøvet, og fejlede lokale kald? | [src](../../../core/services/agent_self_evaluation.py#L281) |
| function | `_slim_history` | `(evals)` | Behold fuld detalje i de nyeste poster, skær den af de ældre. | [src](../../../core/services/agent_self_evaluation.py#L352) |
| function | `evaluate_tick_quality` | `(*, tick_result)` | Score et slag på hvad SLAGET SELV rapporterede — intet globalt opslag. | [src](../../../core/services/agent_self_evaluation.py#L373) |
| function | `comparable_score` | `(e)` | Slagets score som % af rubrikkens max UDEN nyhed — sammenlignelig på tværs af rubrikker. | [src](../../../core/services/agent_self_evaluation.py#L516) |
| function | `summary_level` | `(summary, which=…)` | Det sammenlignelige tal (% uden nyhed) fra et summary; faldback til råt tal. | [src](../../../core/services/agent_self_evaluation.py#L546) |
| function | `tick_quality_summary` | `(*, days=…)` | Aggregate stats over recent evaluations. | [src](../../../core/services/agent_self_evaluation.py#L557) |
| function | `_parse_ts` | `(raw)` | Parse et ISO-tidsstempel fra basen — ``Z`` og ``+00:00`` er samme tid. | [src](../../../core/services/agent_self_evaluation.py#L643) |
| function | `_load_active_and_progress` | `()` | (aktive mål, sidste reelle fremskridt pr. mål-id) — rå læsning. | [src](../../../core/services/agent_self_evaluation.py#L668) |
| function | `_active_with_last_progress` | `()` | Self-safe indpakning: en ulæselig mål-kilde må ikke vælte heartbeat'et. | [src](../../../core/services/agent_self_evaluation.py#L677) |
| function | `detect_stale_goals` | `(*, stale_days=…)` | Find aktive mål hvis sidste REELLE fremskridt er ældre end ``stale_days``. | [src](../../../core/services/agent_self_evaluation.py#L688) |
| function | `stale_goals_section` | `()` | — | [src](../../../core/services/agent_self_evaluation.py#L744) |
| function | `_collect_adherence_coverage` | `(*, all_ids, unscored_ids, reviewed, total, unreviewed)` | Read unknown-dilution and coverage counts from db_decisions. | [src](../../../core/services/agent_self_evaluation.py#L760) |
| function | `decision_adherence_summary` | `()` | Compute adherence over ACTIVE behavioral decisions (the curated kind). | [src](../../../core/services/agent_self_evaluation.py#L817) |
| function | `_normalize_decision_directive` | `(value)` | — | [src](../../../core/services/agent_self_evaluation.py#L980) |
| function | `_duplicate_decision_groups` | `(decisions)` | — | [src](../../../core/services/agent_self_evaluation.py#L984) |
| function | `_adherence_recovery_plan` | `(*, score, low_decisions, duplicate_groups, unreviewed, excluded_unknown=…)` | — | [src](../../../core/services/agent_self_evaluation.py#L1014) |
| function | `self_evaluation_section` | `()` | Compact awareness section combining all trackers. | [src](../../../core/services/agent_self_evaluation.py#L1050) |
| function | `_exec_tick_quality_summary` | `(args)` | — | [src](../../../core/services/agent_self_evaluation.py#L1136) |
| function | `_exec_detect_stale_goals` | `(args)` | — | [src](../../../core/services/agent_self_evaluation.py#L1140) |
| function | `_exec_decision_adherence` | `(args)` | — | [src](../../../core/services/agent_self_evaluation.py#L1145) |

## `core/services/agent_skill_distiller.py`
_Agent skill distillation — turns observed outcomes into principles._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_gather_recent_outcomes` | `(role, days=…)` | Pull recent runs/outcomes for this role from agent observations. | [src](../../../core/services/agent_skill_distiller.py#L24) |
| function | `_build_distill_prompt` | `(role, outcomes)` | — | [src](../../../core/services/agent_skill_distiller.py#L50) |
| function | `_parse_distillation` | `(text)` | — | [src](../../../core/services/agent_skill_distiller.py#L72) |
| function | `distill_skills_for_role` | `(role, *, days=…)` | Distill recent outcomes for a role into principles. Appends to skills.md. | [src](../../../core/services/agent_skill_distiller.py#L96) |
| function | `distill_all_known_roles` | `(*, days=…)` | — | [src](../../../core/services/agent_skill_distiller.py#L133) |

## `core/services/agent_skill_library.py`
_Agent Skill Library — per-role learned patterns + workflows._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_skills_path` | `(role)` | — | [src](../../../core/services/agent_skill_library.py#L48) |
| function | `_hash` | `(text)` | — | [src](../../../core/services/agent_skill_library.py#L53) |
| function | `get_skills` | `(role)` | Read the skills.md for a role. Returns {role, content, exists, path}. | [src](../../../core/services/agent_skill_library.py#L57) |
| function | `append_skill_observation` | `(*, role, section, observation, proposer=…)` | Append an observation to a section of the role's skills.md. | [src](../../../core/services/agent_skill_library.py#L74) |
| function | `_record_skill_mutation` | `(*, role, path, before, after, reason, proposer)` | — | [src](../../../core/services/agent_skill_library.py#L140) |
| function | `rollback_skill_mutation` | `(mutation_id)` | Restore a skills.md to its before-state from a logged mutation. | [src](../../../core/services/agent_skill_library.py#L180) |
| function | `list_skill_mutations` | `(*, role=…, limit=…)` | — | [src](../../../core/services/agent_skill_library.py#L217) |
| function | `list_known_roles` | `()` | Return all roles that have a skills.md file. | [src](../../../core/services/agent_skill_library.py#L242) |
| function | `_exec_get_agent_skills` | `(args)` | — | [src](../../../core/services/agent_skill_library.py#L255) |
| function | `_exec_append_skill` | `(args)` | — | [src](../../../core/services/agent_skill_library.py#L259) |
| function | `_exec_rollback_skill_mutation` | `(args)` | — | [src](../../../core/services/agent_skill_library.py#L268) |
| function | `_exec_list_skill_mutations` | `(args)` | — | [src](../../../core/services/agent_skill_library.py#L272) |
| function | `_exec_list_known_roles` | `(args)` | — | [src](../../../core/services/agent_skill_library.py#L282) |

## `core/services/agent_task_facade.py`
_The five-field model-facing Task facade over agent-contract-v1._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_budget_decision` | `(role, requested, *, parent_budget=…)` | De adskilte budgetlag — og det EFFEKTIVE budget, synligt foer dispatch. | [src](../../../core/services/agent_task_facade.py#L72) |
| function | `_kendte_vaerktoejer` | `()` | Runtime-registerets værktøjsnavne. Tomt sæt hvis det ikke kan læses: vagten | [src](../../../core/services/agent_task_facade.py#L148) |
| function | `_vaerktoejer_for` | `(policy)` | Agentens værktøjer = policyens sæt + agent-kun-værktøjerne. | [src](../../../core/services/agent_task_facade.py#L159) |
| function | `_cli_providers` | `()` | De ruter der kører en ekstern CLI frem for Jarvis' egen værktøjsflade. | [src](../../../core/services/agent_task_facade.py#L182) |
| function | `_cli_rute` | `(model)` | Ruten en modelstreng faktisk peger paa — gennem den autoritative resolver. | [src](../../../core/services/agent_task_facade.py#L193) |
| function | `_annoncerede_vaerktoejer` | `(policy, model, har_workspace)` | Hvilke værktøjer facaden må LOVe agenten — på den rute den faktisk kører. | [src](../../../core/services/agent_task_facade.py#L208) |
| function | `_session_scope` | `(owner, session)` | — | [src](../../../core/services/agent_task_facade.py#L243) |
| function | `_narrow_side_effect` | `(a, b)` | — | [src](../../../core/services/agent_task_facade.py#L313) |
| function | `_earlier_iso` | `(a, b)` | — | [src](../../../core/services/agent_task_facade.py#L319) |
| function | `_resolve_parent_mandate` | `(parent_agent_id, parent_mandate_id)` | — | [src](../../../core/services/agent_task_facade.py#L325) |
| function | `derive` | `(*, owner_user_id, origin_session_id, parent_run_id, parent_agent_id, description, prompt, subagent_type, model, run_in_background, budget_tokens=…, team_id=…, member_index=…, guard_text=…, side_task_id=…, max_depth=…, max_fanout=…, parent_mandate_id=…, grant_id=…)` | — | [src](../../../core/services/agent_task_facade.py#L342) |
| function | `derive_team_id` | `(*, owner_user_id, origin_session_id, parent_run_id, description, prompt, team_name, members)` | Deterministisk ``team_id``, saa et gentaget ``Task(team=...)`` rammer den samme raekke. | [src](../../../core/services/agent_task_facade.py#L644) |
| function | `_member_type` | `(team_type)` | Et teammedlems type — spaerringen ligger paa KIND, ikke paa rollenavnet. | [src](../../../core/services/agent_task_facade.py#L663) |
| function | `derive_team` | `(*, owner_user_id, origin_session_id, parent_run_id, parent_agent_id, description, prompt, team, subagent_type=…, model=…, run_in_background=…, budget_tokens=…)` | Udled en plan pr. teammedlem — al validering sker FOER den foerste dispatch. | [src](../../../core/services/agent_task_facade.py#L679) |
| function | `_reserve_plan` | `(plan, *, parent_agent_id, parent_run_id)` | Turn a role-bounded request into an authoritative atomic allocation. | [src](../../../core/services/agent_task_facade.py#L742) |
| function | `_release_plans` | `(plans)` | — | [src](../../../core/services/agent_task_facade.py#L791) |
| function | `execute_team` | `(**fields)` | Dispatch et helt team — eller intet. | [src](../../../core/services/agent_task_facade.py#L798) |
| function | `execute` | `(**fields)` | — | [src](../../../core/services/agent_task_facade.py#L841) |

## `core/services/agent_task_requirements.py`
_Hvilke værktøjer en opgaveprompt KRÆVER at agenten kalder._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `ufuldstaendige_vaerktoejer` | `(prompt, allowed_tools, known_tools)` | Kendte runtime-værktøjer prompten beder agenten KALDE, men som den ikke har. | [src](../../../core/services/agent_task_requirements.py#L32) |

## `core/services/agent_todos.py`
_Per-session todo tracker — Jarvis' working memory for "what am I doing right now"._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `effective_status` | `(todo, now_iso)` | Udledt status: 'expired' hvis expires_at er passeret og todo'en ikke er | [src](../../../core/services/agent_todos.py#L38) |
| function | `_load_all` | `()` | — | [src](../../../core/services/agent_todos.py#L49) |
| function | `_save_all` | `(data)` | — | [src](../../../core/services/agent_todos.py#L60) |
| function | `_session_key` | `(session_id)` | — | [src](../../../core/services/agent_todos.py#L64) |
| function | `list_todos` | `(session_id)` | — | [src](../../../core/services/agent_todos.py#L68) |
| function | `set_todos` | `(session_id, items)` | Replace the entire todo list for this session. | [src](../../../core/services/agent_todos.py#L72) |
| function | `update_todo_status` | `(session_id, todo_id, new_status)` | — | [src](../../../core/services/agent_todos.py#L150) |
| function | `add_todo` | `(session_id, content)` | — | [src](../../../core/services/agent_todos.py#L196) |
| function | `create_from_plan` | `(*, plan_id, session_id, steps)` | Append pending todos for each plan step. Idempotent. | [src](../../../core/services/agent_todos.py#L215) |
| function | `_maybe_dismiss_orphaned_plan` | `(session_id, old_plan_ids, new_todos)` | Dismiss any awaiting_approval plan that no longer has linked todos. | [src](../../../core/services/agent_todos.py#L261) |
| function | `remove_todo` | `(session_id, todo_id)` | — | [src](../../../core/services/agent_todos.py#L307) |
| function | `add_cowork_todo` | `(content)` | Opret en todo i den delte cowork-session (Mission Control UI). | [src](../../../core/services/agent_todos.py#L333) |
| function | `_find_session_for_todo` | `(todo_id)` | — | [src](../../../core/services/agent_todos.py#L338) |
| function | `update_todo_status_anywhere` | `(todo_id, new_status)` | Skift status på en todo uanset hvilken session den lever i (cowork kender | [src](../../../core/services/agent_todos.py#L345) |
| function | `remove_todo_anywhere` | `(todo_id)` | Slet en todo uanset hvilken session den lever i. | [src](../../../core/services/agent_todos.py#L354) |
| function | `set_todo_expiry_anywhere` | `(todo_id, expires_at)` | Sæt/ryd udløbstidspunkt (ISO) på en todo uanset session. None = intet udløb. | [src](../../../core/services/agent_todos.py#L362) |
| function | `clear_session_todos` | `(session_id)` | — | [src](../../../core/services/agent_todos.py#L379) |
| function | `todos_prompt_section` | `(session_id)` | Format the active todo list as a prompt block, or None if empty. | [src](../../../core/services/agent_todos.py#L394) |

## `core/services/agent_transcript.py`
_Per-agent JSONL transcript persistence._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `transcript_dir` | `()` | Transcript-roden — løst ved KALDSTID, ikke ved import. | [src](../../../core/services/agent_transcript.py#L27) |
| function | `_agent_dir` | `(agent_id)` | — | [src](../../../core/services/agent_transcript.py#L51) |
| function | `_ensure_dir` | `(agent_id)` | — | [src](../../../core/services/agent_transcript.py#L55) |
| function | `_now_iso` | `()` | — | [src](../../../core/services/agent_transcript.py#L61) |
| function | `write_event` | `(agent_id, entry)` | Append one event-line to the agent's transcript.jsonl. | [src](../../../core/services/agent_transcript.py#L69) |
| function | `write_meta` | `(agent_id, meta)` | Write (or overwrite) the agent's metadata sidecar. | [src](../../../core/services/agent_transcript.py#L86) |
| function | `write_lifecycle` | `(agent_id, event, *, note=…)` | Convenience: write a lifecycle event (spawned/started/completed/failed/...). | [src](../../../core/services/agent_transcript.py#L94) |
| function | `write_prompt` | `(agent_id, prompt, *, run_id=…)` | Write the prompt sent to the model. | [src](../../../core/services/agent_transcript.py#L102) |
| function | `write_result` | `(agent_id, text, *, run_id=…, input_tokens=…, output_tokens=…, cost_usd=…)` | Write the model's result. | [src](../../../core/services/agent_transcript.py#L111) |
| function | `write_tool_call` | `(agent_id, tool_call_id, name, arguments, *, run_id=…)` | Write a tool call the model requested. | [src](../../../core/services/agent_transcript.py#L125) |
| function | `write_tool_result` | `(agent_id, tool_call_id, content, *, run_id=…)` | Write the result of a tool execution. | [src](../../../core/services/agent_transcript.py#L137) |
| function | `write_failure` | `(agent_id, error, *, run_id=…)` | Write a failure/error event. | [src](../../../core/services/agent_transcript.py#L148) |
| function | `load_transcript` | `(agent_id)` | Load ALL lines from transcript.jsonl as a list of dicts. | [src](../../../core/services/agent_transcript.py#L161) |
| function | `load_meta` | `(agent_id)` | Load metadata sidecar, or None if missing. | [src](../../../core/services/agent_transcript.py#L170) |
| function | `load_events_by_kind` | `(agent_id, kind)` | Return only events of a specific kind (e.g. ``"tool_call"``). | [src](../../../core/services/agent_transcript.py#L179) |
| function | `list_transcripts` | `(limit=…)` | List available agent transcripts with metadata, newest-first. | [src](../../../core/services/agent_transcript.py#L188) |
| function | `prune_old_transcripts` | `(max_age_days=…)` | Remove transcript directories older than *max_age_days*. | [src](../../../core/services/agent_transcript.py#L212) |
| function | `write_sidechain` | `(agent_id, role, goal)` | Write a human-readable sidechain.md for quick inspection. | [src](../../../core/services/agent_transcript.py#L234) |
| function | `resume_from_transcript` | `(agent_id)` | Build a prompt-context dict from the transcript for agent resume. | [src](../../../core/services/agent_transcript.py#L259) |
| function | `list_agents` | `(limit=…)` | Seneste agenter med transkript, nyeste foerst. | [src](../../../core/services/agent_transcript.py#L322) |
| function | `read_events` | `(agent_id)` | Alle events for én agent. Tom liste hvis intet transkript. | [src](../../../core/services/agent_transcript.py#L345) |
| function | `summarize` | `(agent_id, *, max_arg_chars=…, max_result_chars=…)` | Hvad gjorde agenten, og hvad kom der ud af det? | [src](../../../core/services/agent_transcript.py#L362) |

## `core/services/agent_wake_inbox_adapter.py`
_M2 wake-contract (`agent_result` wait: prefix) adapter & shared canonical wake lifecycle._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `assess_legacy_closure` | `(conn, row, identity)` | Read historical agent-wait facts without manufacturing a wake binding. | [src](../../../core/services/agent_wake_inbox_adapter.py#L37) |
| function | `durable_user_role` | `(owner_id)` | Pure read-only durable `(role, workspace)` check from SQLite `users`. | [src](../../../core/services/agent_wake_inbox_adapter.py#L161) |
| function | `_wait_lineage` | `(*, contract_id, owner_id, session_id, parent_run_id, condition, assignment_ids, asg_lineages, created_at)` | — | [src](../../../core/services/agent_wake_inbox_adapter.py#L180) |
| function | `_parse_wait_source_id` | `(source_id, occurrence_id)` | — | [src](../../../core/services/agent_wake_inbox_adapter.py#L195) |
| function | `_resolve_wait_proof` | `(contract_id)` | Pure SELECT proof correlating wait contract, assignments, bindings, stops, and outbox. | [src](../../../core/services/agent_wake_inbox_adapter.py#L206) |
| function | `resolve_wait_authority` | `(source_id, occurrence_id)` | Pure read-only M1 authority resolver for `agent_result` wait-contract wakes. | [src](../../../core/services/agent_wake_inbox_adapter.py#L314) |
| function | `wait_wake_gate` | `(auth)` | Pure read-only wake gate for wait-contract wakes. | [src](../../../core/services/agent_wake_inbox_adapter.py#L339) |
| function | `build_wait_execution_prompt` | `(post)` | — | [src](../../../core/services/agent_wake_inbox_adapter.py#L360) |
| function | `register_wake_with_gateway` | `(rec, *, auth)` | Register a wake with exact `wake_gateway.anmod_om_vaekning` contract (no guessing). | [src](../../../core/services/agent_wake_inbox_adapter.py#L381) |
| function | `mark_journal_queued` | `(task_id, *, kilde_id, gateway_status, expected_generation=…, expected_owner=…)` | — | [src](../../../core/services/agent_wake_inbox_adapter.py#L423) |
| function | `mark_journal_parked` | `(task_id, *, reason, kilde_id=…, expected_generation=…, expected_owner=…)` | — | [src](../../../core/services/agent_wake_inbox_adapter.py#L449) |
| function | `stage_and_register_wait_contract` | `(contract)` | Stage a fired wait contract with immutable proof and register with canonical gateway. | [src](../../../core/services/agent_wake_inbox_adapter.py#L477) |
| function | `dispatch_claimed_wake_registration_only` | `(krav, *, generation, owner, retry_after_s)` | Legacy recovery dispatcher wake branch: registration-only, always `started: 0`. | [src](../../../core/services/agent_wake_inbox_adapter.py#L527) |
| function | `_receipt_key` | `(post)` | — | [src](../../../core/services/agent_wake_inbox_adapter.py#L593) |
| function | `_same_receipt` | `(saved, key)` | — | [src](../../../core/services/agent_wake_inbox_adapter.py#L611) |
| function | `_read_fresh_m1_claim` | `(post, event)` | Pure SELECT verification of canonical `inbox_items` row (no DDL, closed conn). | [src](../../../core/services/agent_wake_inbox_adapter.py#L615) |
| function | `_verified_terminal_outcome` | `(fresh_post, run_id)` | Require canonical terminal settlement AND exact persisted `visible_runs` outcome. | [src](../../../core/services/agent_wake_inbox_adapter.py#L648) |
| function | `handle_wake_source_event` | `(post, event, *, expected_source_kind, verify_fresh_source, on_newly_accepted=…)` | Canonical M1 `source_event` handler under existing `in_flight_runs` FileLock. | [src](../../../core/services/agent_wake_inbox_adapter.py#L688) |
| function | `wait_source_event` | `(post, event)` | Canonical M1 callback for wait-contract wakes (`agent_result` `wait:` prefix). | [src](../../../core/services/agent_wake_inbox_adapter.py#L792) |

## `core/services/agent_wake_intentions.py`
_Varig fortsaettelsesintention for en parent der venter paa agenter (B2, §6)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `wake_message` | `(*, condition, assignment_ids)` | Teksten der starter det vaagnede run. Maerket som fra systemet (staaende | [src](../../../core/services/agent_wake_intentions.py#L33) |
| function | `stage_wake` | `(*, task_id, session_id, owner_user_id, message, parent_run_id=…, wake_kind=…, max_chain=…, attempt=…, limit=…, m1_binding=…, booking_role=…, source_kind=…, source_id=…, occurrence_id=…, authority_ref=…, revision=…, lineage=…, signal_dispatcher=…)` | Stage an immutable wake intention idempotently on exact `task_id`. | [src](../../../core/services/agent_wake_intentions.py#L46) |
| function | `stage_parked_wake` | `(*, task_id, owner_user_id=…, message=…, parent_run_id=…, wake_kind=…, source_kind=…, source_id=…, occurrence_id=…, reason=…)` | Durably park an unbound/unverified wake without guessing home/mode. | [src](../../../core/services/agent_wake_intentions.py#L119) |
| function | `cancel_pending_wake` | `(task_id, *, reason)` | Cancel an unaccepted wake (`recovering` or `queued_inbox`). Already | [src](../../../core/services/agent_wake_intentions.py#L156) |

## `core/services/agent_worker_main.py`
_Entry for en sandboxet agent-worker (agent-contract-v1 C6b)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `RpcIO` | `` | LoopIO der sender hvert kald til brokeren og venter paa svaret. | [src](../../../core/services/agent_worker_main.py#L28) |
| method | `RpcIO.__init__` | `(self, sock, reader)` | — | [src](../../../core/services/agent_worker_main.py#L31) |
| method | `RpcIO.call` | `(self, op, **payload)` | — | [src](../../../core/services/agent_worker_main.py#L34) |
| method | `RpcIO.model` | `(self, *, messages, tools, requires_tools, provider, model)` | — | [src](../../../core/services/agent_worker_main.py#L48) |
| method | `RpcIO.tool` | `(self, tc)` | — | [src](../../../core/services/agent_worker_main.py#L53) |
| method | `RpcIO.after_tool` | `(self, tc, tool_out)` | — | [src](../../../core/services/agent_worker_main.py#L63) |
| method | `RpcIO.after_round` | `(self, rounds, tool_calls)` | — | [src](../../../core/services/agent_worker_main.py#L66) |
| method | `RpcIO.over_budget` | `(self, rounds, total_input, total_output, total_cost)` | Loebende budget-graense ogsaa i worker-stien — H4, 7/12-2026. | [src](../../../core/services/agent_worker_main.py#L70) |
| method | `RpcIO.drain` | `(self)` | — | [src](../../../core/services/agent_worker_main.py#L83) |
| function | `_apply_limits` | `(limits)` | Kun stramninger (en soft-graense under den arvede hard-graense); aldrig en haevning. | [src](../../../core/services/agent_worker_main.py#L87) |
| function | `main` | `(argv)` | — | [src](../../../core/services/agent_worker_main.py#L97) |

## `core/services/agent_worker_protocol.py`
_Wire-protokollen mellem serverens broker og en sandboxet agent-worker (C6b)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `ProtocolError` | `` | Misdannet eller for stor ramme. | [src](../../../core/services/agent_worker_protocol.py#L19) |
| class | `FrameTooLarge` | `` | — | [src](../../../core/services/agent_worker_protocol.py#L23) |
| function | `send` | `(sock, obj)` | — | [src](../../../core/services/agent_worker_protocol.py#L27) |
| class | `FrameReader` | `` | Laeser rammer ét ad gangen. ``read(timeout)`` giver ``None`` ved timeout, hæver ``EOFError`` | [src](../../../core/services/agent_worker_protocol.py#L34) |
| method | `FrameReader.__init__` | `(self, sock)` | — | [src](../../../core/services/agent_worker_protocol.py#L38) |
| method | `FrameReader.read` | `(self, timeout=…)` | — | [src](../../../core/services/agent_worker_protocol.py#L42) |

## `core/services/agent_worker_runner.py`
_Server-siden af en sandboxet agent-worker: spawn, broker og draeb (agent-contract-v1 C6b)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `WorkerError` | `` | Workeren fejlede eller blev draebt. ``code`` er stabil. | [src](../../../core/services/agent_worker_runner.py#L50) |
| method | `WorkerError.__init__` | `(self, code, detail=…)` | — | [src](../../../core/services/agent_worker_runner.py#L53) |
| function | `worker_mode_enabled` | `()` | Fail-closed: enhver laesefejl er ``False`` (= den eksisterende in-process-vej). | [src](../../../core/services/agent_worker_runner.py#L58) |
| function | `set_worker_mode` | `(enabled, *, role=…)` | At TAENDE er en ejerbeslutning; at slukke er altid tilladt. | [src](../../../core/services/agent_worker_runner.py#L68) |
| function | `_require_sandbox` | `()` | — | [src](../../../core/services/agent_worker_runner.py#L77) |
| function | `_kill_group` | `(proc)` | — | [src](../../../core/services/agent_worker_runner.py#L87) |
| function | `_safe` | `(obj)` | — | [src](../../../core/services/agent_worker_runner.py#L103) |
| class | `_Broker` | `` | Politik ved sømmen: hvad en worker maa faa serveren til at goere. | [src](../../../core/services/agent_worker_runner.py#L107) |
| method | `_Broker.__init__` | `(self, *, agent, run_id, prompt, tools_payload, provider, model, max_tool_calls, resume=…)` | — | [src](../../../core/services/agent_worker_runner.py#L110) |
| method | `_Broker.handle` | `(self, msg)` | — | [src](../../../core/services/agent_worker_runner.py#L125) |
| method | `_Broker._drain` | `(self)` | Indbakken for den KOERENDE worker — samme kaede som in-process-stien. | [src](../../../core/services/agent_worker_runner.py#L153) |
| method | `_Broker._model` | `(self, msg)` | — | [src](../../../core/services/agent_worker_runner.py#L170) |
| method | `_Broker._adopt_live_run` | `(self)` | G: et failover har afloest runnet - bogfoering og logs foelger det nye forsoeg. | [src](../../../core/services/agent_worker_runner.py#L196) |
| method | `_Broker._model_text` | `(self, msg)` | — | [src](../../../core/services/agent_worker_runner.py#L201) |
| method | `_Broker._tool` | `(self, msg)` | — | [src](../../../core/services/agent_worker_runner.py#L217) |
| function | `_agent_cancelled` | `(agent_id)` | — | [src](../../../core/services/agent_worker_runner.py#L239) |
| function | `_save_logs` | `(agent, run_id, out_path, err_path)` | — | [src](../../../core/services/agent_worker_runner.py#L251) |
| function | `run_agent_in_worker` | `(*, agent, prompt, requires_tools, run_id, tools_payload=…, timeout_s=…, max_tool_calls=…, address_space=…, worker_files=…, worker_command=…, resume=…)` | Koer agentens tur i en sandboxet worker og returner resultatet i SAMME form som in-process-vejen. | [src](../../../core/services/agent_worker_runner.py#L269) |

## `core/services/agent_worktree_exec.py`
_Skrivning i et agent-worktree - KUN gennem en sandbox (agent-contract-v1 C5b, spec 8.1 og 12.1)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `ExecError` | `` | Kommandoen blev afvist foer den koerte (stabil ``code``). | [src](../../../core/services/agent_worktree_exec.py#L66) |
| method | `ExecError.__init__` | `(self, code, detail=…)` | — | [src](../../../core/services/agent_worktree_exec.py#L69) |
| function | `_active_worktree` | `(worktree_id)` | — | [src](../../../core/services/agent_worktree_exec.py#L74) |
| function | `_clip` | `(data)` | — | [src](../../../core/services/agent_worktree_exec.py#L87) |
| function | `_refuse_if_expired` | `(code, hvornaar)` | — | [src](../../../core/services/agent_worktree_exec.py#L92) |
| function | `_fence_watch` | `(proc, done, denied)` | Draeb sandboxen hvis attemptet mister sin skriveret mens kommandoen koerer. Gruppe-kill tager | [src](../../../core/services/agent_worktree_exec.py#L97) |
| function | `_run` | `(wt, command, *, timeout_s, stdin_bytes=…, with_git=…)` | — | [src](../../../core/services/agent_worktree_exec.py#L111) |
| function | `run_in_worktree` | `(*, worktree_id, command, timeout_s=…)` | Koer en shell-kommando med worktree'et som /work. Kaster ``ExecError`` hvis den afvises. | [src](../../../core/services/agent_worktree_exec.py#L155) |
| function | `write_file_in_worktree` | `(*, worktree_id, path, content)` | Skriv en fil (relativ sti) i worktree'et. Stien loeses INDE i sandboxen og afvises hvis den | [src](../../../core/services/agent_worktree_exec.py#L163) |

## `core/services/agent_worktree_git.py`
_Git-operationer for agent-worktrees (agent-contract-v1 C5a, spec 8.1)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `GitError` | `` | — | [src](../../../core/services/agent_worktree_git.py#L27) |
| method | `GitError.__init__` | `(self, detail, *, returncode=…)` | — | [src](../../../core/services/agent_worktree_git.py#L28) |
| function | `_env` | `(extra=…)` | — | [src](../../../core/services/agent_worktree_git.py#L33) |
| function | `run_git` | `(args, *, cwd=…, env=…, timeout=…, check=…, input_bytes=…)` | — | [src](../../../core/services/agent_worktree_git.py#L41) |
| function | `safe_ref` | `(ref)` | — | [src](../../../core/services/agent_worktree_git.py#L54) |
| function | `safe_name` | `(name, what=…)` | — | [src](../../../core/services/agent_worktree_git.py#L61) |
| function | `validate_repo` | `(path, allowed_roots)` | Returner repoets toplevel (realpath) hvis det ligger under en tilladt rod og er et almindeligt | [src](../../../core/services/agent_worktree_git.py#L67) |
| function | `resolve_commit` | `(repo, ref=…)` | Resolve one named ref to a commit without relying on the checked-out HEAD. | [src](../../../core/services/agent_worktree_git.py#L84) |
| function | `read_gitdir` | `(repo, path)` | Hovedrepoets administrationsmappe for et NYOPRETTET worktree, laest fra dets ``.git``-fil | [src](../../../core/services/agent_worktree_git.py#L95) |
| function | `add_worktree` | `(repo, path, branch, base_commit)` | — | [src](../../../core/services/agent_worktree_git.py#L116) |
| function | `_wt_env` | `(gitdir, path)` | — | [src](../../../core/services/agent_worktree_git.py#L121) |
| function | `stage_all` | `(gitdir, path)` | — | [src](../../../core/services/agent_worktree_git.py#L125) |
| function | `diff_against` | `(gitdir, path, base_commit)` | Hele agentens aendring ift. basen - ogsaa nye og slettede filer og commits (binaer-sikker). | [src](../../../core/services/agent_worktree_git.py#L129) |
| function | `review_diff_against` | `(gitdir, path, base_commit)` | Capture the worktree without changing the builder's Git index. | [src](../../../core/services/agent_worktree_git.py#L136) |
| function | `changed_files` | `(gitdir, path, base_commit)` | — | [src](../../../core/services/agent_worktree_git.py#L153) |
| function | `commits_since` | `(gitdir, path, base_commit)` | — | [src](../../../core/services/agent_worktree_git.py#L161) |
| function | `make_bundle` | `(repo, branch, base_commit, dest)` | Bundle af agentens commits (``base..branch``). ``False`` naar der ingen commits er. | [src](../../../core/services/agent_worktree_git.py#L166) |
| function | `remove_worktree` | `(repo, path, branch)` | Fjern worktree + branch. Idempotent: et allerede fjernet worktree er ikke en fejl. | [src](../../../core/services/agent_worktree_git.py#L175) |
| function | `tree_size` | `(path)` | Samlet filstoerrelse (bytes) uden at foelge symlinks ud af traeet. | [src](../../../core/services/agent_worktree_git.py#L189) |
| function | `path_is_inside` | `(path, root)` | — | [src](../../../core/services/agent_worktree_git.py#L201) |
| function | `ensure_dir` | `(path)` | — | [src](../../../core/services/agent_worktree_git.py#L206) |
| function | `current_head` | `(repo)` | — | [src](../../../core/services/agent_worktree_git.py#L218) |
| function | `ref_exists` | `(repo, ref)` | — | [src](../../../core/services/agent_worktree_git.py#L222) |
| function | `commit_worktree_tree` | `(gitdir, path, base_commit, message)` | Skriv agentens samlede arbejdstilstand som ÉT commit ovenpaa basen (server-side, med det gemte gitdir). | [src](../../../core/services/agent_worktree_git.py#L226) |
| function | `commit_worktree_tree_excluding` | `(gitdir, path, base_commit, message, exclude_paths=…)` | Som ``commit_worktree_tree``, men de angivne stier skrives med BASENS blob. | [src](../../../core/services/agent_worktree_git.py#L235) |
| function | `tree_excluding` | `(repo, tree, base_commit, exclude_paths=…)` | Trae-oid som ``tree``, men de angivne stier skrives med ``base_commit``'s blob. | [src](../../../core/services/agent_worktree_git.py#L270) |
| function | `_agent_has_main_lines` | `(path, env, base_blob, main_blob, agent_blob)` | — | [src](../../../core/services/agent_worktree_git.py#L302) |
| function | `commit_worktree_changes_onto` | `(gitdir, path, base_commit, onto_commit, message, exclude_paths=…)` | Agentens aendringer ift. ``base_commit`` lagt som ÉT commit ovenpaa ``onto_commit``. | [src](../../../core/services/agent_worktree_git.py#L311) |
| function | `merge_tree` | `(repo, ours, theirs)` | ``git merge-tree --write-tree``: (tree-oid, []) ved ren fletning, (None, konfliktfiler) ved konflikt. | [src](../../../core/services/agent_worktree_git.py#L361) |
| function | `commit_tree` | `(repo, tree, parents, message)` | — | [src](../../../core/services/agent_worktree_git.py#L374) |
| function | `create_ref` | `(repo, ref, oid)` | Opret ``ref`` -> ``oid`` KUN hvis den ikke findes (old-value = nul): en eksisterende gren overskrives aldrig. | [src](../../../core/services/agent_worktree_git.py#L381) |
| function | `set_ref` | `(repo, ref, new, old)` | — | [src](../../../core/services/agent_worktree_git.py#L386) |
| function | `is_ancestor` | `(repo, commit, ref)` | Er ``commit`` ancestor af (eller lig) ``ref``? Ukendt objekt/ref => False (aldrig en paastand uden bevis). | [src](../../../core/services/agent_worktree_git.py#L390) |

## `core/services/agent_worktree_gitdir.py`
_Agentens EGEN git-administrationsmappe (agent-contract-v1 leverance C, hul 1; spec 8.1)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `gitdir_path` | `(worktree_path)` | Den private gitdir ligger ved siden af worktree'et (altsaa UDEN for det der mountes som /work). | [src](../../../core/services/agent_worktree_gitdir.py#L57) |
| function | `work_ref` | `(assignment_id)` | — | [src](../../../core/services/agent_worktree_gitdir.py#L62) |
| function | `_objects_chain` | `(repo)` | Hovedrepoets objektmappe + dens egne alternates (kaeden), som absolutte stier der findes. | [src](../../../core/services/agent_worktree_gitdir.py#L66) |
| function | `create` | `(repo, path, branch, base_commit)` | Opret den private gitdir for et NYT worktree (foer agenten har roert noget). Returnerer stien. | [src](../../../core/services/agent_worktree_gitdir.py#L85) |
| function | `sandbox_mounts` | `(repo, path)` | Mounts til ``agent_sandbox`` der giver agenten git i sin egen gitdir. ``None`` hvis worktree'et | [src](../../../core/services/agent_worktree_gitdir.py#L103) |
| function | `sandbox_env` | `()` | — | [src](../../../core/services/agent_worktree_gitdir.py#L120) |
| function | `import_agent_work` | `(repo, path, branch, assignment_id)` | Hent agentens commits ind i hovedrepoet som ``refs/agent-work/<assignment>`` og returner tippen | [src](../../../core/services/agent_worktree_gitdir.py#L128) |
| function | `commits_since` | `(repo, base_commit, assignment_id)` | Agentens importerede commits ``base..refs/agent-work/<id>`` (tom hvis intet er importeret). | [src](../../../core/services/agent_worktree_gitdir.py#L148) |
| function | `remove` | `(repo, path)` | Fjern den private gitdir og det importerede ref. Idempotent. | [src](../../../core/services/agent_worktree_gitdir.py#L156) |

## `core/services/agent_worktrees.py`
_Worktrees til skrivende kodeagenter (agent-contract-v1 C5a, spec 8.1 og 12.3)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `ensure_worktree_tables` | `(conn)` | — | [src](../../../core/services/agent_worktrees.py#L60) |
| function | `worktree_root` | `()` | — | [src](../../../core/services/agent_worktrees.py#L90) |
| function | `allowed_workspace_roots` | `()` | — | [src](../../../core/services/agent_worktrees.py#L94) |
| function | `_iso` | `(dt)` | — | [src](../../../core/services/agent_worktrees.py#L99) |
| function | `_parse` | `(value)` | — | [src](../../../core/services/agent_worktrees.py#L103) |
| function | `_estimate_bytes` | `(repo, commit)` | — | [src](../../../core/services/agent_worktrees.py#L107) |
| function | `_free_floor` | `(path)` | — | [src](../../../core/services/agent_worktrees.py#L117) |
| function | `_holding_bytes` | `(conn, target)` | Diskforbruget i kvoten. ``reserved_bytes`` er reservationens estimat og skrives kun ved | [src](../../../core/services/agent_worktrees.py#L122) |
| function | `_quota` | `(conn, target)` | Taellingerne paa en GIVEN forbindelse. VIGTIGT: ``connect()`` ruller en aaben transaktion tilbage | [src](../../../core/services/agent_worktrees.py#L137) |
| function | `quota_status` | `(*, target=…)` | — | [src](../../../core/services/agent_worktrees.py#L149) |
| function | `_heal_before_capacity_refusal` | `(target)` | Kør den idempotente ``sweep`` FØR en afvisning, hvis antal-loftet ser fuldt ud. | [src](../../../core/services/agent_worktrees.py#L153) |
| function | `reserve` | `(*, owner_user_id, assignment_id, repo_path, base_ref=…, target=…)` | Reserver plads og en plads i kvoten ATOMISK. Intet er oprettet paa disk endnu. | [src](../../../core/services/agent_worktrees.py#L171) |
| function | `get` | `(*, worktree_id)` | — | [src](../../../core/services/agent_worktrees.py#L222) |
| function | `get_for_assignment` | `(*, owner_user_id, assignment_id)` | Worktree for assignmentet — praecist ejer-match foerst, saa verificerede aliaser. | [src](../../../core/services/agent_worktrees.py#L226) |
| function | `repo_path_for_agent` | `(*, owner_user_id, agent_id)` | Repo-stien agenten allerede arbejder i — kilden naar et NYT assignment skal have sit eget worktree. | [src](../../../core/services/agent_worktrees.py#L248) |
| function | `get_for_run` | `(*, run_id)` | Worktree'et for det run der kører lige nu — ``None`` hvis agenten ikke har ét. | [src](../../../core/services/agent_worktrees.py#L266) |
| function | `_set` | `(worktree_id, **fields)` | — | [src](../../../core/services/agent_worktrees.py#L288) |
| function | `materialize` | `(*, worktree_id)` | Opret selve git-worktree'et. Alt-eller-intet: ved fejl ryddes det halve, og reservationen frigives. | [src](../../../core/services/agent_worktrees.py#L296) |
| function | `_prune_empty_parent` | `(path)` | Fjern den nu tomme foraelder (``agent-<hash>/``) efter et worktree er revet ned. | [src](../../../core/services/agent_worktrees.py#L345) |
| function | `_discard_partial` | `(wt)` | — | [src](../../../core/services/agent_worktrees.py#L365) |
| function | `provision` | `(*, owner_user_id, assignment_id, repo_path, base_ref=…, target=…)` | reserve + materialize som ét skridt; ved fejl er intet efterladt og reservationen frigivet. | [src](../../../core/services/agent_worktrees.py#L375) |
| function | `writes_allowed` | `(*, worktree_id)` | — | [src](../../../core/services/agent_worktrees.py#L385) |
| function | `check_growth` | `(*, worktree_id)` | Maal diskforbruget. Over kvoten (eller for lidt ledig plads) stopper NYE skrivninger og bevarer | [src](../../../core/services/agent_worktrees.py#L390) |
| function | `snapshot_for_assignment` | `(*, assignment_id)` | Ved terminalt udfald: gem diff, aendrede filer og commits som artefakter, og bevar worktree'et | [src](../../../core/services/agent_worktrees.py#L406) |
| function | `decide` | `(*, owner_user_id, worktree_id, decision)` | Registrer ejerens/approverens beslutning om det bevarede arbejde. Selve integrationen i hovedgrenen | [src](../../../core/services/agent_worktrees.py#L464) |
| function | `redecide` | `(*, owner_user_id, worktree_id, decision)` | Ret en beslutning der allerede er registreret. | [src](../../../core/services/agent_worktrees.py#L487) |
| function | `_verified_remove` | `(wt)` | Fjern et worktree - KUN hvis posten, ejeren og stien hænger sammen. Returnerer om det lykkedes. | [src](../../../core/services/agent_worktrees.py#L510) |
| function | `_archive` | `(wt)` | Pak diff + commits (bundle) i checksumverificerede artefakter foer fysisk oprydning. | [src](../../../core/services/agent_worktrees.py#L533) |
| function | `_ghost_work_safe` | `(wt)` | Er der INTET unikt arbejde tilbage uden for den manglende mappe? Sandt kun naar agentens | [src](../../../core/services/agent_worktrees.py#L556) |
| function | `_release_ghost` | `(wt, t)` | Luk en post hvis mappe er væk, efter verificeret sti/ejer og at intet unikt arbejde gaar tabt. | [src](../../../core/services/agent_worktrees.py#L580) |
| function | `_cleanup_vanished_decided` | `(wt)` | Ryd rester efter en afgjort worktree hvis mappe allerede er vaek fra disken. | [src](../../../core/services/agent_worktrees.py#L595) |
| function | `_refs_all_merged_in_repo` | `(repo, gitdir)` | Sandt KUN hvis hver eneste ref i ``gitdir`` er ancestor af ``main`` eller ``HEAD`` i ``repo``. | [src](../../../core/services/agent_worktrees.py#L625) |
| function | `_repo_for_orphan_worktree` | `(path, known_repos)` | Find det tilhoerende hovedrepo for en foraeldreloes worktree- eller .gitdir-sti. | [src](../../../core/services/agent_worktrees.py#L646) |
| function | `prune_orphan_worktrees` | `(*, now=…, min_age=…)` | Ryd foraeldreloese rester under ``worktree_root()`` uden aktiv DB-holding. | [src](../../../core/services/agent_worktrees.py#L673) |
| function | `drift_report` | `()` | Skrivebeskyttet vagt: poster der holder kvote (HOLDING) men hvis sti ikke findes paa disken. | [src](../../../core/services/agent_worktrees.py#L803) |
| function | `sweep` | `(*, now=…)` | Retentionrunde. Afgjort + 7 dage -> fjernes. Ubehandlet: opmaerksomhed efter 14 dage, arkiveres | [src](../../../core/services/agent_worktrees.py#L814) |
| function | `_mergede_grene` | `(repo, cache)` | Grennavne der er fuldt merget i ``main`` — ét git-kald pr. repo, ikke pr. raekke. | [src](../../../core/services/agent_worktrees.py#L878) |
| function | `pending_decisions` | `(*, min_age=…)` | Bevarede worktrees der venter paa en beslutning - altsaa arbejde nogen skal tage stilling til. | [src](../../../core/services/agent_worktrees.py#L903) |
| function | `reconcile` | `()` | Markér aktive/bevarede poster hvis worktree er forsvundet fra disken som ``unknown`` (ikke 'removed'). | [src](../../../core/services/agent_worktrees.py#L944) |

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

