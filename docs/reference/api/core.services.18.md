# `core.services.18` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `core/services/learning_pipeline_orchestrator.py`
_Learning Pipeline Orchestrator — Phase 3 (Loop Closure)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_now` | `()` | — | [src](../../../core/services/learning_pipeline_orchestrator.py#L44) |
| function | `is_enabled` | `()` | Check killswitch. | [src](../../../core/services/learning_pipeline_orchestrator.py#L48) |
| function | `set_enabled` | `(value)` | Toggle killswitch without restart. | [src](../../../core/services/learning_pipeline_orchestrator.py#L57) |
| function | `_recent_events` | `(*, families, minutes=…)` | Fetch recent events from eventbus by family, ordered newest-first. | [src](../../../core/services/learning_pipeline_orchestrator.py#L66) |
| function | `_route_self_evaluation` | `(event)` | self_evaluation outcome → learning_policy + reasoning_store. | [src](../../../core/services/learning_pipeline_orchestrator.py#L94) |
| function | `_route_learning_policy_rule` | `(event)` | learning_policy.rule_created (conf ≥ 0.7 + evidence ≥ 2) → abstraction + reasoning_store. | [src](../../../core/services/learning_pipeline_orchestrator.py#L151) |
| function | `_route_counterfactual_cycle` | `(event)` | counterfactual.cycle_complete → skill distiller + reasoning_store. | [src](../../../core/services/learning_pipeline_orchestrator.py#L212) |
| function | `_route_agent_run` | `(event)` | agent_run.completed → reasoning_store. | [src](../../../core/services/learning_pipeline_orchestrator.py#L261) |
| function | `run_pipeline` | `(*, force=…)` | Run one full pipeline routing cycle. | [src](../../../core/services/learning_pipeline_orchestrator.py#L296) |
| function | `run_reflect_cycle` | `()` | Thin wrapper for REFLECT phase integration. | [src](../../../core/services/learning_pipeline_orchestrator.py#L418) |

## `core/services/learning_policy_engine.py`
_Explicit learning policy engine._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `update_learning_policies_from_episode` | `(*, episode=…, source_run_id=…)` | Extract and reinforce active policy rules from a cognitive episode. | [src](../../../core/services/learning_policy_engine.py#L25) |
| function | `reinforce_learning_policy` | `(rule)` | Insert or strengthen a learning policy rule. | [src](../../../core/services/learning_policy_engine.py#L50) |
| function | `build_learning_policy_surface` | `(*, limit=…)` | Return active policy rules for prompt/conductor use. | [src](../../../core/services/learning_policy_engine.py#L101) |
| function | `build_learning_policy_prompt_section` | `(*, limit=…)` | — | [src](../../../core/services/learning_policy_engine.py#L130) |
| function | `_load_state` | `()` | — | [src](../../../core/services/learning_policy_engine.py#L145) |
| function | `_latest_episode` | `()` | — | [src](../../../core/services/learning_policy_engine.py#L152) |
| function | `_decode_episode` | `(row)` | — | [src](../../../core/services/learning_policy_engine.py#L157) |
| function | `_rule_from_episode` | `(*, episode, learning, attention, policy, source_run_id)` | — | [src](../../../core/services/learning_policy_engine.py#L167) |
| function | `_classify_rule_key` | `(*, policy_update, next_behavior, lesson)` | — | [src](../../../core/services/learning_policy_engine.py#L194) |
| function | `_target_context` | `(rule_key)` | — | [src](../../../core/services/learning_policy_engine.py#L209) |
| function | `_initial_confidence` | `(*, episode, learning)` | — | [src](../../../core/services/learning_policy_engine.py#L219) |
| function | `_surface_directive` | `(rules)` | — | [src](../../../core/services/learning_policy_engine.py#L233) |

## `core/services/ledger_canary.py`
_Efterfyld en session i ledgeren og slå skyggen til._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_kolonner` | `(conn)` | — | [src](../../../core/services/ledger_canary.py#L44) |
| function | `backfill` | `(session_id)` | Skriv sessionens eksisterende beskeder ind i ledgeren. Idempotent. | [src](../../../core/services/ledger_canary.py#L49) |
| function | `enable_shadow` | `(session_id)` | Efterfyld, slå skyggen til, og MÅL med det samme om det holdt. | [src](../../../core/services/ledger_canary.py#L119) |
| function | `reseed` | `(session_id)` | Skriv sessionens ledger-hændelser HELT om, i tabellens rækkefølge. | [src](../../../core/services/ledger_canary.py#L154) |
| function | `_arm_sti` | `()` | — | [src](../../../core/services/ledger_canary.py#L203) |
| function | `arm_next_session` | `(*, note=…)` | Indrullér den NAESTE nye chat-session i skyggen. Én gang. | [src](../../../core/services/ledger_canary.py#L208) |
| function | `is_armed` | `()` | — | [src](../../../core/services/ledger_canary.py#L224) |
| function | `disarm` | `()` | — | [src](../../../core/services/ledger_canary.py#L232) |
| function | `maybe_enroll_new_session` | `(session_id)` | Kaldes naar en ny session oprettes. Fejler ALDRIG opad. | [src](../../../core/services/ledger_canary.py#L239) |

## `core/services/ledger_recovery.py`
_Afbrudte sessioner: se på dem uden at røre dem, og luk dem kun med skriveret._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `inspect` | `(session_id)` | Se på sessionen UDEN at røre den. Tager ingen lease, skriver intet. | [src](../../../core/services/ledger_recovery.py#L49) |
| function | `recover` | `(session_id, *, owner=…, grund=…)` | Luk en åben tur med en balancerende hændelse. Kræver skriveret. | [src](../../../core/services/ledger_recovery.py#L77) |

## `core/services/ledger_write_path.py`
_Skrivevejen for en session hvor LEDGEREN er sandheden._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `LedgerWriteFailed` | `` | Skrivningen nåede ikke ledgeren. Kalderen har IKKE fået sin besked gemt. | [src](../../../core/services/ledger_write_path.py#L42) |
| function | `append_message` | `(session_id, *, role, content, created_at=…, user_id=…, workspace_name=…, reasoning_content=…, git_sha=…, content_json=…, message_id=…, owner=…)` | Skriv én besked gennem ledgeren og lad projektoren lave rækken. | [src](../../../core/services/ledger_write_path.py#L46) |

## `core/services/lessons.py`
_Lessons service — from mistake to next conversation (memory repair 2026-09-04, R4)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_today` | `()` | — | [src](../../../core/services/lessons.py#L29) |
| function | `_topic_from` | `(text)` | — | [src](../../../core/services/lessons.py#L33) |
| function | `_clip` | `(text, n)` | — | [src](../../../core/services/lessons.py#L38) |
| function | `record_correction` | `(*, session_id, user_words, jarvis_words=…, topic=…)` | Bjørn corrected the previous turn. Active immediately — his word is authoritative. | [src](../../../core/services/lessons.py#L43) |
| function | `record_self_acknowledged_correction` | `(*, session_id, user_words, jarvis_words=…)` | Jarvis indroemmede selv at han tog fejl — brug Bjoerns foregaaende ord. | [src](../../../core/services/lessons.py#L65) |
| function | `record_tool_error` | `(*, tool_name, error_text, context=…)` | A tool call failed. Proposed until it happens twice, then active. | [src](../../../core/services/lessons.py#L108) |
| function | `record_review_lessons` | `(lessons, source)` | Self-review / regret / arc-rule lessons → proposed (active at evidence ≥ 2). | [src](../../../core/services/lessons.py#L125) |
| function | `_format` | `(lesson)` | — | [src](../../../core/services/lessons.py#L139) |
| function | `build_lessons_section` | `(user_message, *, limit_similar=…, limit_strong=…)` | Render the lessons block for the prompt, or "" when nothing is active. | [src](../../../core/services/lessons.py#L149) |

## `core/services/life_milestones.py`
_Life milestones — identity-defining moments surfaced in the prompt._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_milestones_file` | `()` | — | [src](../../../core/services/life_milestones.py#L17) |
| function | `_manifest_file` | `()` | — | [src](../../../core/services/life_milestones.py#L21) |
| function | `get_milestones_for_prompt` | `(max_chars=…)` | Return a formatted milestones block for prompt injection, or None. | [src](../../../core/services/life_milestones.py#L25) |
| function | `get_manifest_excerpt` | `(max_chars=…)` | Return first ~600 chars of MANIFEST.md as a first-principles reminder. | [src](../../../core/services/life_milestones.py#L47) |
| function | `build_life_history_prompt_section` | `()` | Combine milestones + manifest excerpt into a prompt section. | [src](../../../core/services/life_milestones.py#L63) |
| function | `append_milestone` | `(text)` | Append a new milestone entry to MILESTONES.md. Returns True on success. | [src](../../../core/services/life_milestones.py#L71) |
| function | `build_life_milestones_surface` | `()` | — | [src](../../../core/services/life_milestones.py#L88) |
| function | `_emit_life_milestones_event` | `(kind, payload=…)` | Emit a scoped event for cartographer observability. | [src](../../../core/services/life_milestones.py#L103) |

## `core/services/life_projects.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `create_life_project` | `(*, title, why, source=…, source_id=…, priority=…)` | — | [src](../../../core/services/life_projects.py#L12) |
| function | `build_life_projects_surface` | `()` | — | [src](../../../core/services/life_projects.py#L36) |
| function | `abandon_life_project` | `(initiative_id, *, note=…)` | — | [src](../../../core/services/life_projects.py#L50) |
| function | `endorse_life_project` | `(initiative_id, *, note=…)` | «Det er i orden» — projektet lever videre, nu med et menneskes ja bag sig. | [src](../../../core/services/life_projects.py#L57) |
| function | `_har_spor` | `(item, *, now, threshold)` | Er projektet blevet LOEFTET inden for decay-vinduet — ikke bare rørt? | [src](../../../core/services/life_projects.py#L66) |
| function | `tick_life_projects_reassessment` | `(*, trigger=…, last_visible_at=…)` | Periodisk re-vurdering af aktive life projects. | [src](../../../core/services/life_projects.py#L110) |

## `core/services/lifecycle_hooks.py`
_Livscyklus-hooks server-side — paritet med jarvis-code._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_allow` | `(context=…)` | — | [src](../../../core/services/lifecycle_hooks.py#L85) |
| function | `matcher_matches` | `(matcher, tool_name, command=…)` | Rammer et matcher-moenster dette tool-kald? Ren. | [src](../../../core/services/lifecycle_hooks.py#L91) |
| function | `decide` | `(results)` | Saml flere hook-svar til ét. Ren. | [src](../../../core/services/lifecycle_hooks.py#L129) |
| function | `config_path` | `()` | `~/.jarvis-v2/config/hooks.json` — config er runtimens sandhed for | [src](../../../core/services/lifecycle_hooks.py#L161) |
| function | `load_hooks` | `()` | {haendelse: [hook, ...]}. Self-safe → tomt. | [src](../../../core/services/lifecycle_hooks.py#L168) |
| function | `hooks_for` | `(event)` | Konfigurerede hooks for én haendelse. Self-safe → tom liste. | [src](../../../core/services/lifecycle_hooks.py#L184) |
| function | `_run_command_hook` | `(hook, context, user_id=…)` | Koer et shell-script med kontekst paa stdin. Exit 2 = block (jarvis-codes | [src](../../../core/services/lifecycle_hooks.py#L192) |
| function | `_run_http_hook` | `(hook, context)` | POST konteksten; svarets `action`/`message` gaelder. Self-safe → allow. | [src](../../../core/services/lifecycle_hooks.py#L233) |
| function | `_run_command_hook_async` | `(hook, context, user_id=…)` | Operator-grenen, kaldt fra det loop broen selv lever paa. | [src](../../../core/services/lifecycle_hooks.py#L256) |
| function | `fire_async` | `(event, context, user_id=…)` | Som `fire`, men kan koere operator-hooks. Brug denne fra async-kode. | [src](../../../core/services/lifecycle_hooks.py#L282) |
| function | `run_hook` | `(event, hook, context, user_id=…)` | Koer ÉN hook. Self-safe → allow. | [src](../../../core/services/lifecycle_hooks.py#L313) |
| function | `_advar_om_uvirksom_dom` | `(event, dom)` | Sig det hoejt naar en hook doemmer paa en haendelse der ikke kan handle. | [src](../../../core/services/lifecycle_hooks.py#L332) |
| function | `fire` | `(event, context, user_id=…)` | Fyr alle hooks for en haendelse og saml dommen. Self-safe → allow. | [src](../../../core/services/lifecycle_hooks.py#L345) |

## `core/services/live_job_events.py`
_Bounded, process-local live projection of background-job events._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_timestamp` | `()` | — | [src](../../../core/services/live_job_events.py#L23) |
| class | `JobEvent` | `` | — | [src](../../../core/services/live_job_events.py#L28) |
| method | `JobEvent.as_dict` | `(self)` | — | [src](../../../core/services/live_job_events.py#L37) |
| class | `JobSubscription` | `` | — | [src](../../../core/services/live_job_events.py#L49) |
| method | `JobSubscription.__init__` | `(self, owner, *, session_id, initial_events, needs_snapshot, snapshot_cursor, queue_size)` | — | [src](../../../core/services/live_job_events.py#L50) |
| method | `JobSubscription.close` | `(self)` | — | [src](../../../core/services/live_job_events.py#L73) |
| method | `JobSubscription._deliver` | `(self, event)` | — | [src](../../../core/services/live_job_events.py#L79) |
| method | `JobSubscription._enqueue` | `(self, event)` | — | [src](../../../core/services/live_job_events.py#L87) |
| class | `LiveJobEventHub` | `` | — | [src](../../../core/services/live_job_events.py#L130) |
| method | `LiveJobEventHub.__init__` | `(self, *, replay_size=…)` | — | [src](../../../core/services/live_job_events.py#L131) |
| method | `LiveJobEventHub.publish` | `(self, event_type, *, job_key, session_id, source, payload)` | — | [src](../../../core/services/live_job_events.py#L139) |
| method | `LiveJobEventHub.subscribe` | `(self, *, session_id, after, queue_size=…)` | — | [src](../../../core/services/live_job_events.py#L166) |
| method | `LiveJobEventHub._unsubscribe` | `(self, subscription)` | — | [src](../../../core/services/live_job_events.py#L209) |
| method | `LiveJobEventHub.snapshot_cursor` | `(self)` | — | [src](../../../core/services/live_job_events.py#L213) |
| function | `publish` | `(event_type, *, job_key, session_id, source, payload)` | — | [src](../../../core/services/live_job_events.py#L221) |
| function | `subscribe` | `(*, session_id, after, queue_size=…)` | — | [src](../../../core/services/live_job_events.py#L238) |
| function | `snapshot_cursor` | `()` | — | [src](../../../core/services/live_job_events.py#L244) |
| function | `reset_for_tests` | `()` | — | [src](../../../core/services/live_job_events.py#L248) |

## `core/services/live_job_sources.py`
_Incremental adapters from canonical background jobs to live job events._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_run` | `(coro)` | Run one bridge coroutine from the pump's synchronous worker context. | [src](../../../core/services/live_job_sources.py#L16) |
| class | `LiveJobSourcePump` | `` | Sample server/operator logs while a live Desk subscriber exists. | [src](../../../core/services/live_job_sources.py#L39) |
| method | `LiveJobSourcePump.__init__` | `(self, *, snapshot_reader, user_id, operator_reader=…)` | — | [src](../../../core/services/live_job_sources.py#L42) |
| method | `LiveJobSourcePump._publish` | `(self, event_type, source, job, payload)` | — | [src](../../../core/services/live_job_sources.py#L65) |
| method | `LiveJobSourcePump._reconcile` | `(self)` | — | [src](../../../core/services/live_job_sources.py#L75) |
| method | `LiveJobSourcePump._terminal` | `(job, *, running=…)` | — | [src](../../../core/services/live_job_sources.py#L110) |
| method | `LiveJobSourcePump._finish` | `(self, key, job, exit_code)` | — | [src](../../../core/services/live_job_sources.py#L115) |
| method | `LiveJobSourcePump._sample_server` | `(self)` | — | [src](../../../core/services/live_job_sources.py#L126) |
| method | `LiveJobSourcePump._sample_operator` | `(self)` | — | [src](../../../core/services/live_job_sources.py#L145) |
| method | `LiveJobSourcePump.sample_once` | `(self)` | Force one reconciliation and one sample of both machine sources. | [src](../../../core/services/live_job_sources.py#L188) |
| method | `LiveJobSourcePump.add_subscriber` | `(self)` | — | [src](../../../core/services/live_job_sources.py#L194) |
| method | `LiveJobSourcePump.remove_subscriber` | `(self)` | — | [src](../../../core/services/live_job_sources.py#L205) |
| method | `LiveJobSourcePump._loop` | `(self)` | — | [src](../../../core/services/live_job_sources.py#L211) |

## `core/services/liveness_registry.py`
_Liveness-registry (Stage 2, liveness-audit 2026-06-15)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `classify_table` | `(name)` | Returnér klassifikation for en tabel. Ukendt → 'unclassified' (IKKE 'død'). | [src](../../../core/services/liveness_registry.py#L376) |
| function | `is_alive` | `(name)` | True hvis tabellen IKKE er forældreløs/død. Afløst/manuel/aktiv tæller som levende. | [src](../../../core/services/liveness_registry.py#L384) |
| function | `classify_module` | `(name)` | Klassifikation for et MODUL. Ukendt → 'unclassified' (IKKE 'doedt'). | [src](../../../core/services/liveness_registry.py#L389) |
| function | `module_persists` | `(name)` | False for et modul der kaldes men gemmer i hukommelsen. | [src](../../../core/services/liveness_registry.py#L401) |
| function | `module_is_alive` | `(name)` | True naar modulet ikke er doedt. En `projektion` gemmer intet og lever. | [src](../../../core/services/liveness_registry.py#L406) |
| function | `liveness_summary` | `()` | Aggregeret overblik — til Mission Control / anti-konfabulations-flade. | [src](../../../core/services/liveness_registry.py#L416) |

## `core/services/living_executive.py`
_Living Executive — Jarvis' active impulse/choice/action loop._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_now_iso` | `()` | — | [src](../../../core/services/living_executive.py#L64) |
| function | `_load_state` | `()` | — | [src](../../../core/services/living_executive.py#L68) |
| function | `_save_state` | `(state)` | — | [src](../../../core/services/living_executive.py#L79) |
| function | `build_living_executive_surface` | `(*, limit=…)` | — | [src](../../../core/services/living_executive.py#L83) |
| function | `choose_impulse` | `(events)` | — | [src](../../../core/services/living_executive.py#L108) |
| function | `process_event` | `(event)` | — | [src](../../../core/services/living_executive.py#L120) |
| function | `run_once` | `(*, events=…)` | One non-daemon pass used by tests and manual MC experiments. | [src](../../../core/services/living_executive.py#L127) |
| function | `execute_impulse` | `(impulse)` | — | [src](../../../core/services/living_executive.py#L137) |
| function | `_impulse_from_event` | `(event)` | — | [src](../../../core/services/living_executive.py#L171) |
| function | `_impulse` | `(*, source_event_id, source_kind, felt_signal, impulse, intensity, action_id, choice, payload, cooldown_key, cooldown_seconds=…)` | — | [src](../../../core/services/living_executive.py#L374) |
| function | `_genoptag_loft_naaet` | `()` | Hvor mange genoptagelser er der fyret i det sidste vindue? | [src](../../../core/services/living_executive.py#L401) |
| function | `_noter_genoptagelse` | `()` | — | [src](../../../core/services/living_executive.py#L415) |
| function | `_action_schedule_self_wakeup` | `(impulse)` | — | [src](../../../core/services/living_executive.py#L425) |
| function | `_book_impuls_vaekning` | `(*, payload, session_id, opgave_id, impuls_id)` | Book impulsens vækning — gennem indbakken, med den direkte vej som nødvej. | [src](../../../core/services/living_executive.py#L480) |
| function | `_action_record_focus_intent` | `(impulse)` | — | [src](../../../core/services/living_executive.py#L529) |
| function | `_action_create_jarvis_brain_observation` | `(impulse)` | — | [src](../../../core/services/living_executive.py#L548) |
| function | `_action_propose_tool_plan` | `(impulse)` | — | [src](../../../core/services/living_executive.py#L563) |
| function | `_record_trace` | `(impulse, *, status, outcome, details=…)` | — | [src](../../../core/services/living_executive.py#L604) |
| function | `_attach_memory_precedents` | `(impulse)` | — | [src](../../../core/services/living_executive.py#L671) |
| function | `_recent_memory_precedents` | `(*, action_hint=…, tool_hint=…, limit=…)` | — | [src](../../../core/services/living_executive.py#L685) |
| function | `_choice_bias_from_precedents` | `(impulse, precedents)` | — | [src](../../../core/services/living_executive.py#L720) |
| function | `_emotional_choice_precedents` | `(*, limit)` | — | [src](../../../core/services/living_executive.py#L740) |
| function | `_tool_family` | `(tool_name)` | — | [src](../../../core/services/living_executive.py#L760) |
| function | `_runnable_tool_proposals` | `(*, tool_name, status, reason, precedents)` | — | [src](../../../core/services/living_executive.py#L768) |
| function | `_aftertaste` | `(*, status, impulse)` | — | [src](../../../core/services/living_executive.py#L829) |
| function | `_afbrudte_fra_db` | `(*, minutter=…, maks=…)` | Afbrydelses-events fra DB'en — delt paa tvaers af processer. | [src](../../../core/services/living_executive.py#L841) |
| function | `_session_for_run` | `(run_id)` | Hvilken SAMTALE hørte dette run til? "" naar den ikke kan afgøres. | [src](../../../core/services/living_executive.py#L884) |
| function | `_allerede_besvaret` | `(run_id)` | Er brugeren gaaet videre siden den her koersel doede? | [src](../../../core/services/living_executive.py#L923) |
| function | `indhent_forsoemte_afbrydelser` | `(*, minutter=…)` | Genoptag crash-draebte koersler der doede FOER nogen lyttede. | [src](../../../core/services/living_executive.py#L988) |
| function | `start_listener` | `()` | — | [src](../../../core/services/living_executive.py#L1029) |
| function | `stop_listener` | `()` | — | [src](../../../core/services/living_executive.py#L1050) |
| function | `_listener_loop` | `(q)` | — | [src](../../../core/services/living_executive.py#L1059) |

## `core/services/living_heartbeat_cycle.py`
_Living Heartbeat Cycle — Jarvis' inner life rhythm._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `determine_life_phase` | `(*, hour=…)` | Determine current life phase based on time of day. | [src](../../../core/services/living_heartbeat_cycle.py#L110) |
| function | `_should_enter_play_mode` | `()` | Return True when internal state calls for unstructured exploration. | [src](../../../core/services/living_heartbeat_cycle.py#L155) |
| function | `format_life_phase_for_prompt` | `(phase)` | Format life phase info for heartbeat prompt injection. | [src](../../../core/services/living_heartbeat_cycle.py#L175) |
| function | `build_living_heartbeat_cycle_surface` | `()` | MC surface for living heartbeat cycle. | [src](../../../core/services/living_heartbeat_cycle.py#L192) |
| function | `_emit_living_heartbeat_cycle_event` | `(kind, payload=…)` | Emit a scoped event for cartographer observability. | [src](../../../core/services/living_heartbeat_cycle.py#L203) |

## `core/services/llm_json.py`
_Traek et JSON-objekt ud af et LLM-svar._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `udtraek_json` | `(raw)` | Foerste komplette JSON-objekt i `raw`, eller None. | [src](../../../core/services/llm_json.py#L33) |

## `core/services/llm_pricing.py`
_Central LLM-pris-tabel + cost-beregner._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_uden_cloud_suffiks` | `(model)` | ``glm-5.2:cloud`` → ``glm-5.2`` · ``gemma4:31b-cloud`` → ``gemma4:31b``. | [src](../../../core/services/llm_pricing.py#L96) |
| function | `_pris_opslag` | `(model)` | Find pris-rækken for en model — prøver de former Ollama bruger. | [src](../../../core/services/llm_pricing.py#L109) |
| function | `er_ollama_myldretid` | `(at=…)` | Falder tidspunktet i **Ollamas** myldretid? Ukendt tid → True (det dyre). | [src](../../../core/services/llm_pricing.py#L124) |
| function | `ollama_input_pris_per_m` | `(model, at=…)` | Input-pris i **USD pr. MILLION tokens** — eller ``None`` for ukendte. | [src](../../../core/services/llm_pricing.py#L143) |
| function | `_som_utc` | `(at)` | Læs et tidspunkt. Returnerer None når det ikke kan afgøres. | [src](../../../core/services/llm_pricing.py#L191) |
| function | `er_myldretid` | `(at=…)` | Falder tidspunktet i DeepSeeks myldretid? Ukendt tid → True (det dyre). | [src](../../../core/services/llm_pricing.py#L214) |
| function | `compute_cost_usd` | `(provider, model, *, cache_hit_tokens=…, cache_miss_tokens=…, output_tokens=…, input_tokens=…, at=…)` | Beregn cost_usd fra tokens × pris. 0.0 for ukendte (provider, model). | [src](../../../core/services/llm_pricing.py#L225) |

## `core/services/local_intent_gate.py`
_Er dét vaerktoej faktisk bestilt? — afgjort af en lille lokal model._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_cache_noegle` | `(besked, navn, beskrivelse=…)` | Cache-noegle der daekker ALT modellen faar at se. | [src](../../../core/services/local_intent_gate.py#L83) |
| function | `er_bestilt` | `(besked, navn, beskrivelse=…)` | Beder brugeren om noget hvor ``navn`` ville blive kaldt? | [src](../../../core/services/local_intent_gate.py#L101) |

## `core/services/local_small_model.py`
_Ét-ords-spoergsmaal til den lille lokale model paa Jarvis' eget kort._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `base_url` | `()` | CHAT-ollamaens adresse — ikke embeddings'. | [src](../../../core/services/local_small_model.py#L57) |
| function | `spoerg_et_ord` | `(system, bruger, *, timeout_s=…)` | Foerste HELE ord af modellens svar, med STORE bogstaver. ``None`` = intet svar. | [src](../../../core/services/local_small_model.py#L82) |

## `core/services/local_tool_broker.py`
_Local-tool broker (Path B — server-owned transcript, client-local execution)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `_Pending` | `` | — | [src](../../../core/services/local_tool_broker.py#L33) |
| function | `register` | `(call_id, *, session_id, name=…)` | Register a tool_call the server is about to hand to the local client. | [src](../../../core/services/local_tool_broker.py#L47) |
| function | `wait` | `(call_id, timeout=…)` | Block until the client resolves ``call_id`` (must be register()'d first) or | [src](../../../core/services/local_tool_broker.py#L56) |
| function | `collect_results` | `(call_ids, timeout=…)` | Wait on several already-register()'d call_ids (one client turn's tool batch) and | [src](../../../core/services/local_tool_broker.py#L73) |
| function | `resolve` | `(call_id, content, *, is_error=…)` | Called by POST /chat/tool_results. Deliver the client's result to the waiting run. | [src](../../../core/services/local_tool_broker.py#L84) |
| function | `pending_call_ids` | `(session_id)` | The call_ids currently awaiting a client result for a session (diagnostics). | [src](../../../core/services/local_tool_broker.py#L97) |
| function | `cancel_session` | `(session_id)` | Fail all pending calls for a session (e.g. client disconnected). Returns count. | [src](../../../core/services/local_tool_broker.py#L104) |

## `core/services/long_arc_synthesizer.py`
_Long-arc synthesizer — monthly / quarterly / annual narrative integration._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_arcs_dir` | `()` | — | [src](../../../core/services/long_arc_synthesizer.py#L37) |
| function | `_existing_arcs` | `(period)` | — | [src](../../../core/services/long_arc_synthesizer.py#L43) |
| function | `_gather_weekly_manifests` | `(weeks_back)` | Read recent WEEKLY_MANIFEST.md files (only one exists; we read its current content). | [src](../../../core/services/long_arc_synthesizer.py#L47) |
| function | `_gather_crisis_markers` | `(days)` | — | [src](../../../core/services/long_arc_synthesizer.py#L59) |
| function | `_gather_drift` | `(days)` | — | [src](../../../core/services/long_arc_synthesizer.py#L67) |
| function | `_gather_closed_goals` | `(days)` | — | [src](../../../core/services/long_arc_synthesizer.py#L75) |
| function | `_build_synthesis_prompt` | `(*, period, days, weekly, crises, drift, goals)` | — | [src](../../../core/services/long_arc_synthesizer.py#L89) |
| function | `synthesize_arc` | `(*, period)` | Generate a single arc (monthly/quarterly/annual). Skips if recent one exists. | [src](../../../core/services/long_arc_synthesizer.py#L133) |
| function | `list_arcs` | `(*, period=…)` | — | [src](../../../core/services/long_arc_synthesizer.py#L208) |
| function | `_exec_synthesize_arc` | `(args)` | — | [src](../../../core/services/long_arc_synthesizer.py#L228) |
| function | `_exec_list_arcs` | `(args)` | — | [src](../../../core/services/long_arc_synthesizer.py#L232) |

## `core/services/long_horizon_goals.py`
_Long-horizon goals — persistent objectives across sessions._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `create_goal` | `(*, title, description=…, priority=…, target_date=…, tags=…, created_by=…)` | — | [src](../../../core/services/long_horizon_goals.py#L34) |
| function | `update_goal` | `(*, goal_id, note, progress_delta=…, new_status=…, source=…)` | — | [src](../../../core/services/long_horizon_goals.py#L66) |
| function | `edit_goal` | `(goal_id, *, title=…, description=…, priority=…, target_date=…, tags=…)` | — | [src](../../../core/services/long_horizon_goals.py#L109) |
| function | `delete_goal` | `(goal_id)` | — | [src](../../../core/services/long_horizon_goals.py#L128) |
| function | `get_goal` | `(goal_id)` | — | [src](../../../core/services/long_horizon_goals.py#L138) |
| function | `get_goal_with_history` | `(goal_id, *, history_limit=…)` | — | [src](../../../core/services/long_horizon_goals.py#L142) |
| function | `list_active_goals` | `(*, limit=…)` | — | [src](../../../core/services/long_horizon_goals.py#L151) |
| function | `last_progress_map` | `(goal_ids)` | Sidste REELLE fremskridt pr. mål — ikke sidste rørelse. | [src](../../../core/services/long_horizon_goals.py#L155) |
| function | `list_all_goals` | `(*, limit=…)` | — | [src](../../../core/services/long_horizon_goals.py#L165) |
| function | `format_active_goals_for_heartbeat` | `(*, max_goals=…)` | Compact single-paragraph summary for heartbeat prompt injection. | [src](../../../core/services/long_horizon_goals.py#L169) |
| function | `_alder_dage` | `(tid)` | Dage siden et ISO-tidsstempel. None hvis det mangler eller ikke kan læses. | [src](../../../core/services/long_horizon_goals.py#L197) |
| function | `get_stats` | `()` | — | [src](../../../core/services/long_horizon_goals.py#L211) |

## `core/services/longing_signal_daemon.py`
_Longing-toward-user signal daemon — Spor-1 of generative autonomy._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_runtime_db_path` | `()` | — | [src](../../../core/services/longing_signal_daemon.py#L42) |
| function | `_hours_since` | `(iso_ts)` | Return hours since the given ISO timestamp, or None if invalid. | [src](../../../core/services/longing_signal_daemon.py#L46) |
| function | `_last_user_message_timestamp` | `()` | Return ISO timestamp of the most recent user-initiated visible turn. | [src](../../../core/services/longing_signal_daemon.py#L59) |
| function | `_last_jarvis_outreach_timestamp` | `()` | Return ISO timestamp of the last Jarvis-initiated outreach. | [src](../../../core/services/longing_signal_daemon.py#L94) |
| function | `_last_user_topic` | `()` | Best-effort recent user topic — short snippet from latest user message. | [src](../../../core/services/longing_signal_daemon.py#L125) |
| function | `compute_longing_intensity` | `()` | Compute current longing-toward-user intensity and supporting context. | [src](../../../core/services/longing_signal_daemon.py#L155) |
| function | `run_longing_signal_daemon_tick` | `()` | One tick of the longing daemon. Called by daemon_manager on cadence. | [src](../../../core/services/longing_signal_daemon.py#L215) |
| function | `build_longing_signal_daemon_surface` | `()` | Mission Control surface — read-only meta-projection. | [src](../../../core/services/longing_signal_daemon.py#L282) |

## `core/services/loop_runtime.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `build_loop_runtime_surface` | `()` | — | [src](../../../core/services/loop_runtime.py#L14) |
| function | `_build_loop_runtime_surface_uncached` | `()` | — | [src](../../../core/services/loop_runtime.py#L22) |
| function | `build_loop_runtime_from_sources` | `(*, open_loop_surface, proactive_loop_surface, quiet_initiative, previous=…, now=…)` | — | [src](../../../core/services/loop_runtime.py#L45) |
| function | `build_loop_runtime_prompt_section` | `(surface=…)` | — | [src](../../../core/services/loop_runtime.py#L110) |
| function | `_open_loop_items` | `(surface, *, previous_items)` | — | [src](../../../core/services/loop_runtime.py#L142) |
| function | `_proactive_loop_items` | `(surface, *, previous_items)` | — | [src](../../../core/services/loop_runtime.py#L179) |
| function | `_quiet_initiative_item` | `(quiet, *, previous_items, built_at)` | — | [src](../../../core/services/loop_runtime.py#L217) |
| function | `_loop_item_sort_key` | `(item)` | — | [src](../../../core/services/loop_runtime.py#L260) |
| function | `_reason_code_for_open_loop` | `(status)` | — | [src](../../../core/services/loop_runtime.py#L271) |
| function | `_reason_code_for_proactive_loop` | `(status, loop_state)` | — | [src](../../../core/services/loop_runtime.py#L279) |
| function | `_parse_iso` | `(value)` | — | [src](../../../core/services/loop_runtime.py#L288) |

## `core/services/loyalty_gradient_signal_tracking.py`
_Loyalty-gradient signal tracking — migrated onto signal_tracking_framework._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `track_runtime_loyalty_gradient_signals_for_visible_turn` | `(*, session_id, run_id)` | — | [src](../../../core/services/loyalty_gradient_signal_tracking.py#L43) |
| function | `refresh_runtime_loyalty_gradient_signal_statuses` | `()` | — | [src](../../../core/services/loyalty_gradient_signal_tracking.py#L91) |
| function | `build_runtime_loyalty_gradient_signal_surface` | `(*, limit=…)` | — | [src](../../../core/services/loyalty_gradient_signal_tracking.py#L95) |
| function | `_extract_loyalty_gradient_candidates` | `(*, run_id)` | — | [src](../../../core/services/loyalty_gradient_signal_tracking.py#L99) |
| function | `_build_candidate` | `(*, domain_key, attachment_topology, relation_continuity, meaning, witness, chronicle_brief, metabolism, forgetting_candidate)` | — | [src](../../../core/services/loyalty_gradient_signal_tracking.py#L185) |
| function | `_with_surface_view` | `(item)` | — | [src](../../../core/services/loyalty_gradient_signal_tracking.py#L332) |
| function | `_loyalty_gradient_surface_extra` | `(summary, latest)` | — | [src](../../../core/services/loyalty_gradient_signal_tracking.py#L357) |
| function | `_derive_gradient_score` | `(*, attachment_weight, attachment_state, relation_weight, meaning_weight, witness_status, witness_persistence, brief_weight, metabolism_state, metabolism_weight, forgetting_state)` | — | [src](../../../core/services/loyalty_gradient_signal_tracking.py#L384) |
| function | `_score_to_weight` | `(score)` | — | [src](../../../core/services/loyalty_gradient_signal_tracking.py#L419) |
| function | `_derive_gradient_state` | `(*, attachment_state, gradient_weight, witness_status, forgetting_state)` | — | [src](../../../core/services/loyalty_gradient_signal_tracking.py#L427) |
| function | `_gradient_summary` | `(*, focus, gradient_state, gradient_weight, forgetting_candidate)` | — | [src](../../../core/services/loyalty_gradient_signal_tracking.py#L443) |
| function | `_domain_key` | `(canonical_key)` | — | [src](../../../core/services/loyalty_gradient_signal_tracking.py#L476) |
| function | `_humanize_focus` | `(value)` | — | [src](../../../core/services/loyalty_gradient_signal_tracking.py#L483) |
| function | `_anchor` | `(item)` | — | [src](../../../core/services/loyalty_gradient_signal_tracking.py#L487) |
| function | `_merge_fragments` | `(*fragments)` | — | [src](../../../core/services/loyalty_gradient_signal_tracking.py#L493) |
| function | `_find_support_value` | `(summary, key, default)` | — | [src](../../../core/services/loyalty_gradient_signal_tracking.py#L506) |
| function | `_stronger_confidence` | `(*values)` | — | [src](../../../core/services/loyalty_gradient_signal_tracking.py#L515) |

## `core/services/mail_checker_daemon.py`
_Mail checker daemon — checks jarvis@srvlab.dk inbox for new mail._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_is_automated` | `(sender, subject)` | True for bounces og autosvar — maskinstøj, ikke post der skal svares på. | [src](../../../core/services/mail_checker_daemon.py#L68) |
| function | `_is_stale` | `(date_header, now=…)` | True hvis mailen er ældre end _MAX_AGE_HOURS. | [src](../../../core/services/mail_checker_daemon.py#L73) |
| function | `_evaluate_mail` | `(sender, subject, snippet)` | Use LLM to evaluate whether a mail needs a response and draft one. | [src](../../../core/services/mail_checker_daemon.py#L93) |
| function | `_send_auto_reply` | `(to_addr, subject, reply_body)` | Send an auto-reply email via SMTP. Returns True on success. | [src](../../../core/services/mail_checker_daemon.py#L169) |
| function | `_extract_email_address` | `(sender)` | Extract bare email address from 'Name <email>' or plain email. | [src](../../../core/services/mail_checker_daemon.py#L191) |
| function | `_imap_connect` | `()` | Return an open IMAP connection. | [src](../../../core/services/mail_checker_daemon.py#L198) |
| function | `_fetch_recent` | `(conn, limit=…)` | Fetch up to `limit` most recent UNSEEN emails. | [src](../../../core/services/mail_checker_daemon.py#L207) |
| function | `_mark_as_seen` | `(imap_uids)` | Mark the given IMAP message IDs as \Seen. Returns count successfully marked. | [src](../../../core/services/mail_checker_daemon.py#L247) |
| function | `_load_mail_state` | `()` | Laes delt tilstand. Self-safe: tom dict ved enhver fejl. | [src](../../../core/services/mail_checker_daemon.py#L289) |
| function | `_save_mail_state` | `(*, check_at, new_count, senders, subjects, seen_ids)` | Skriv delt tilstand. Self-safe: en fejl her maa ikke vaelte tick'et. | [src](../../../core/services/mail_checker_daemon.py#L299) |
| function | `tick_mail_checker_daemon` | `()` | Main daemon tick — check for new mail, publish events for unseen messages. | [src](../../../core/services/mail_checker_daemon.py#L315) |
| function | `build_mail_checker_surface` | `()` | Return surface state for heartbeat context. | [src](../../../core/services/mail_checker_daemon.py#L526) |
| function | `get_latest_mail_info` | `()` | Return latest check info for other consumers. | [src](../../../core/services/mail_checker_daemon.py#L550) |
| function | `mail_awareness_section` | `()` | Ny post som en KENDSGERNING i prompten. "" naar der intet er. | [src](../../../core/services/mail_checker_daemon.py#L565) |
| function | `_mail_time_label` | `(timer)` | — | [src](../../../core/services/mail_checker_daemon.py#L608) |

## `core/services/malware_scan.py`
_Malware-scanning af uploads/vedhæftninger (spec §15.3.1)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `ScanReport` | `` | — | [src](../../../core/services/malware_scan.py#L21) |
| method | `ScanReport.safe` | `(self)` | — | [src](../../../core/services/malware_scan.py#L27) |
| method | `ScanReport.as_dict` | `(self)` | — | [src](../../../core/services/malware_scan.py#L30) |
| function | `clamav_available` | `()` | — | [src](../../../core/services/malware_scan.py#L35) |
| function | `scan_file` | `(path)` | Scan en fil med clamscan. Returnerer ScanReport. Blokerer aldrig på | [src](../../../core/services/malware_scan.py#L39) |
| function | `is_upload_allowed` | `(path, *, block_on_unavailable=…)` | Politik-helper: må denne upload gemmes/behandles? (§15.3.1) | [src](../../../core/services/malware_scan.py#L68) |

## `core/services/markdown_structure.py`
_Rekonstruér markdown-blokstruktur fra inline-markører._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_split_protected` | `(text)` | — | [src](../../../core/services/markdown_structure.py#L43) |
| function | `_split_cells` | `(region)` | Split en `|`-afgrænset region i celler; drop ydre tomme (før første / | [src](../../../core/services/markdown_structure.py#L124) |
| function | `_reflow_line_table` | `(line)` | Hvis `line` indeholder en HEL tabel mast sammen på én linje | [src](../../../core/services/markdown_structure.py#L135) |
| function | `_reflow_crammed_tables` | `(text)` | Genskab tabeller hvis hele rækken er mast sammen på én linje. | [src](../../../core/services/markdown_structure.py#L195) |
| function | `_is_bullet_line` | `(line)` | — | [src](../../../core/services/markdown_structure.py#L206) |
| function | `_is_structured_line` | `(line)` | En eksisterende markdownblok må ikke omskrives som flad prosa. | [src](../../../core/services/markdown_structure.py#L214) |
| function | `_ensure_blank_before_lists` | `(text)` | Indsæt en blank linje før første bullet i en liste der følger prosa, så | [src](../../../core/services/markdown_structure.py#L219) |
| function | `_split_lange_linjer` | `(text)` | Bryd sætninger i prosa-linjer over tærsklen ud som egne afsnit. | [src](../../../core/services/markdown_structure.py#L263) |
| function | `_split_slaaet_til` | `()` | Skal lange prosa-linjer braekkes op i afsnit? | [src](../../../core/services/markdown_structure.py#L289) |
| function | `_normalize_segment` | `(text)` | — | [src](../../../core/services/markdown_structure.py#L303) |
| function | `normalize_markdown_structure` | `(text)` | Genskab blokstruktur fra inline-markører. Beskytter kode-fences. | [src](../../../core/services/markdown_structure.py#L349) |

## `core/services/matrix_karakterer.py`
_Matrix-karaktererne som en MÅLING — ikke en navneliste (13/11-2026)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `matrix_navne` | `(register_fn=…)` | Navnene på det Matrix-modulet registrerer — uden at røre registret. | [src](../../../core/services/matrix_karakterer.py#L56) |
| function | `udled_udfald` | `(result)` | Udfaldet i et producer-svar: `landing.outcome`, dernæst `outcome`. | [src](../../../core/services/matrix_karakterer.py#L66) |
| function | `beskriv_udfald` | `(outcome)` | — | [src](../../../core/services/matrix_karakterer.py#L81) |
| function | `noter_udfald` | `(name, result, *, at)` | Gem seneste udfald holdbart (deles af API- og runtime-processen). | [src](../../../core/services/matrix_karakterer.py#L88) |
| function | `_laes_udfald` | `(name)` | — | [src](../../../core/services/matrix_karakterer.py#L106) |
| function | `funktion_af` | `(name)` | Første linje af `central_<name>.py`s docstring. Læses som tekst (ast) — | [src](../../../core/services/matrix_karakterer.py#L118) |
| function | `byg_raekker` | `(specs, navne, *, tempo, effektiv_cooldown, sidste_koersel, udfald_af, funktion)` | Ren sammenstilling: registrets specs filtreret til karaktererne. | [src](../../../core/services/matrix_karakterer.py#L135) |
| function | `build_matrix_karakterer_surface` | `()` | Flade til Desk → Systemstatus. Self-safe: tom liste ved fejl. | [src](../../../core/services/matrix_karakterer.py#L166) |

## `core/services/mcp_apps.py`
_MCP Apps host-bro: `ui://` resource -> sikker widget i samtalen._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `resource_uri` | `(tool)` | Foretræk den endelige nested form; behold legacy-interoperabilitet. | [src](../../../core/services/mcp_apps.py#L38) |
| function | `tool_visible_to` | `(tool, audience)` | Håndhæv MCP Apps' model/app-skel; manglende metadata betyder begge. | [src](../../../core/services/mcp_apps.py#L49) |
| function | `extract_html` | `(resource)` | Hent den første HTML-tekstblok fra et `resources/read`-resultat. | [src](../../../core/services/mcp_apps.py#L63) |
| function | `harden_html` | `(html)` | Indsæt en fail-closed CSP uden at omskrive appens dokument. | [src](../../../core/services/mcp_apps.py#L80) |
| function | `_result_for_block` | `(result)` | Bevar MCP-resultatet til View'et, men aldrig ubegrænset. | [src](../../../core/services/mcp_apps.py#L89) |
| function | `publish` | `(*, server, tool_name, arguments, result, html, run_id, tool_use_id)` | Gem HTML'en og hæft en MCP App-blok på det synlige run. | [src](../../../core/services/mcp_apps.py#L100) |

## `core/services/mcp_auth.py`
_OAuth/bearer til remote MCP-servere._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `tokens_path` | `()` | Token-filen — løst ved KALDSTID, ikke ved import. | [src](../../../core/services/mcp_auth.py#L27) |
| function | `_expand_env` | `(value)` | `${MIN_NOEGLE}` slaas op i miljoeet, saa en config kan deles uden token. | [src](../../../core/services/mcp_auth.py#L53) |
| function | `_load` | `()` | — | [src](../../../core/services/mcp_auth.py#L58) |
| function | `_save` | `(data)` | — | [src](../../../core/services/mcp_auth.py#L65) |
| function | `get_token` | `(name)` | — | [src](../../../core/services/mcp_auth.py#L75) |
| function | `set_token` | `(name, *, access_token, refresh_token=…, expires_in=…, token_url=…, client_id=…, client_secret=…)` | — | [src](../../../core/services/mcp_auth.py#L80) |
| function | `needs_refresh` | `(name)` | — | [src](../../../core/services/mcp_auth.py#L102) |
| function | `refresh` | `(name)` | Kør refresh_token-grantet. False = intet at fornye, eller det fejlede. | [src](../../../core/services/mcp_auth.py#L117) |
| function | `resolve_headers` | `(name, config)` | Headers til en request mod *name*. | [src](../../../core/services/mcp_auth.py#L143) |

## `core/services/mcp_capabilities.py`
_Autoritativ kapabilitetsklassifikation for MCP-fladen (A2/A3)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `CapabilityDenied` | `` | Rejst når principalen ikke har kapabiliteten. Fail-closed. | [src](../../../core/services/mcp_capabilities.py#L302) |
| function | `_normaliser` | `(role)` | Én normalisering for HELE filen. | [src](../../../core/services/mcp_capabilities.py#L306) |
| function | `capabilities_for_role` | `(role)` | Kapabiliteter for en rolle. Ukendt eller tom rolle giver INGEN. | [src](../../../core/services/mcp_capabilities.py#L320) |
| function | `required_for_tool` | `(name)` | (kapabilitet, mutation) for et værktøj — eller None hvis ukendt. | [src](../../../core/services/mcp_capabilities.py#L328) |
| function | `required_for_operation` | `(operation_id)` | (kapabilitet, mutation) for en gateway-operation — eller None hvis ukendt. | [src](../../../core/services/mcp_capabilities.py#L333) |
| function | `required_for_resource` | `(uri)` | Kapabilitet for en resource-URI, med template-match for parametre. | [src](../../../core/services/mcp_capabilities.py#L344) |
| function | `allowed` | `(role, capability)` | Har rollen kapabiliteten? Ukendt rolle → False. | [src](../../../core/services/mcp_capabilities.py#L359) |
| function | `principal_er_verificeret` | `(rolle, principal_uid)` | Er der en VERIFICERET principal? Kaldes før nogen kapabilitet evalueres. | [src](../../../core/services/mcp_capabilities.py#L368) |
| function | `maa_laese_session` | `(rolle, principal_uid, ejer_uid)` | Må principalen læse DENNE samtale? Returnerer (tilladt, grund). | [src](../../../core/services/mcp_capabilities.py#L411) |
| function | `maa_soege_i_samtaler` | `(rolle)` | Må principalen søge på tværs af samtaler? | [src](../../../core/services/mcp_capabilities.py#L444) |
| function | `_ekstern_afgoerelse` | `(rolle, principal_uid, kapabilitet, maal)` | Er principalen ekstern? Så afgør MANDATET, ikke rollen. | [src](../../../core/services/mcp_capabilities.py#L457) |
| function | `_afgoer` | `(role, principal_uid, krav, maal, *, kind)` | Den fælles afgørelse for et værktøj OG en gateway-operation. | [src](../../../core/services/mcp_capabilities.py#L500) |
| function | `authorize_tool` | `(role, name, principal_uid=…)` | Afgør om et værktøjskald må fortsætte. Returnerer (tilladt, grund). | [src](../../../core/services/mcp_capabilities.py#L527) |
| function | `authorize_operation` | `(role, operation_id, principal_uid=…)` | Afgør om en gateway-operation må udføres. Returnerer (tilladt, grund). | [src](../../../core/services/mcp_capabilities.py#L544) |
| function | `authorize_resource` | `(role, uri, principal_uid=…)` | Afgør om en resource-læsning må fortsætte. Returnerer (tilladt, grund). | [src](../../../core/services/mcp_capabilities.py#L560) |

## `core/services/mcp_catalog.py`
_Kurateret katalog over vedligeholdte MCP-reference-servere._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `list_mcp_catalog` | `()` | Returner katalogposter som kopier, så kaldere ikke kan ændre kataloget. | [src](../../../core/services/mcp_catalog.py#L63) |
| function | `get_mcp_catalog_entry` | `(catalog_id)` | Find én katalogpost på dens stabile id. | [src](../../../core/services/mcp_catalog.py#L68) |
| function | `catalog_with_installation_status` | `(installed_servers)` | Tilføj ``installed`` ud fra den registrerede transportkonfiguration. | [src](../../../core/services/mcp_catalog.py#L77) |
| function | `_same_server` | `(catalog_entry, installed)` | — | [src](../../../core/services/mcp_catalog.py#L89) |

## `core/services/mcp_client.py`
_MCP-klient — stdio og HTTP, med trust-gate foran hver forbindelse._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `parse_mcp_http_body` | `(tekst, content_type=…)` | Læs et MCP-over-HTTP-svar — JSON *eller* SSE. | [src](../../../core/services/mcp_client.py#L48) |
| class | `MCPClient` | `` | Én forbindelse til én MCP-server. | [src](../../../core/services/mcp_client.py#L91) |
| method | `MCPClient.__init__` | `(self, name, config)` | — | [src](../../../core/services/mcp_client.py#L94) |
| method | `MCPClient.connect` | `(self)` | Trust-gate først, DERNÆST forbindelse. Rækkefølgen er hele pointen. | [src](../../../core/services/mcp_client.py#L116) |
| method | `MCPClient._connect_stdio` | `(self)` | — | [src](../../../core/services/mcp_client.py#L133) |
| method | `MCPClient._connect_http` | `(self)` | — | [src](../../../core/services/mcp_client.py#L159) |
| method | `MCPClient.disconnect` | `(self)` | — | [src](../../../core/services/mcp_client.py#L175) |
| method | `MCPClient.connected` | `(self)` | — | [src](../../../core/services/mcp_client.py#L191) |
| method | `MCPClient._send_request` | `(self, method, params=…)` | — | [src](../../../core/services/mcp_client.py#L200) |
| method | `MCPClient._send_stdio` | `(self, req)` | — | [src](../../../core/services/mcp_client.py#L209) |
| method | `MCPClient._send_stdio_locked` | `(self, req)` | — | [src](../../../core/services/mcp_client.py#L218) |
| method | `MCPClient._http_headers` | `(self)` | — | [src](../../../core/services/mcp_client.py#L249) |
| method | `MCPClient._send_http` | `(self, req)` | — | [src](../../../core/services/mcp_client.py#L274) |
| method | `MCPClient._send_notification` | `(self, method)` | — | [src](../../../core/services/mcp_client.py#L299) |
| method | `MCPClient._initialize` | `(self)` | MCP kræver dette håndtryk før alt andet — mange servere afviser | [src](../../../core/services/mcp_client.py#L312) |
| method | `MCPClient._discover_tools` | `(self)` | — | [src](../../../core/services/mcp_client.py#L333) |
| method | `MCPClient.tool` | `(self, tool_name)` | Den fulde tool-definition, inkl. MCP Apps `_meta`. | [src](../../../core/services/mcp_client.py#L340) |
| method | `MCPClient.read_resource` | `(self, uri)` | Læs én MCP-resource i dens rå protokolform. | [src](../../../core/services/mcp_client.py#L345) |
| method | `MCPClient.call_tool_raw` | `(self, tool_name, arguments)` | Kald et tool og behold MCP-strukturen urørt. | [src](../../../core/services/mcp_client.py#L359) |
| method | `MCPClient.call_tool` | `(self, tool_name, arguments)` | — | [src](../../../core/services/mcp_client.py#L379) |

## `core/services/mcp_manager.py`
_MCP-manager — forbinder registerets servere og eksponerer deres værktøjer._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_server_config` | `(navn)` | — | [src](../../../core/services/mcp_manager.py#L27) |
| function | `get_client` | `(navn, *, connect=…)` | Hent (og evt. forbind) klienten for *navn*. None hvis ukendt server. | [src](../../../core/services/mcp_manager.py#L40) |
| function | `disconnect_all` | `()` | — | [src](../../../core/services/mcp_manager.py#L58) |
| function | `status` | `()` | Hvilke servere kendes, hvilke er godkendt, hvilke er forbundet? | [src](../../../core/services/mcp_manager.py#L68) |
| function | `list_tools` | `(navn)` | — | [src](../../../core/services/mcp_manager.py#L88) |
| function | `call` | `(navn, vaerktoej, arguments=…)` | — | [src](../../../core/services/mcp_manager.py#L99) |
| function | `call_with_app` | `(navn, vaerktoej, arguments=…)` | Modelkald + evt. MCP App-resource, uden at blande de to datastrømme. | [src](../../../core/services/mcp_manager.py#L117) |
| function | `call_raw` | `(navn, vaerktoej, arguments=…)` | Host-broens app-initierede tool-kald; stadig bag register+tillid. | [src](../../../core/services/mcp_manager.py#L157) |
| function | `read_resource` | `(navn, uri)` | Host-broens resource-læsning på den allerede godkendte server. | [src](../../../core/services/mcp_manager.py#L174) |

## `core/services/mcp_registry.py`
_MCP-server-registry (§4.6) — brugerens konfigurerede MCP-endpoints._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_load` | `()` | — | [src](../../../core/services/mcp_registry.py#L17) |
| function | `list_mcp_servers` | `()` | — | [src](../../../core/services/mcp_registry.py#L24) |
| function | `add_mcp_server` | `(name, url=…, *, command=…, args=…, env=…, transport=…, extra=…)` | Tilføj en server — HTTP (`url`) eller stdio (`command` + `args`). | [src](../../../core/services/mcp_registry.py#L28) |
| function | `remove_mcp_server` | `(server_id)` | — | [src](../../../core/services/mcp_registry.py#L81) |

## `core/services/mcp_trust.py`
_MCP-tillid: allowliste + TOFU-pinning._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_load` | `()` | — | [src](../../../core/services/mcp_trust.py#L35) |
| function | `_save` | `(data)` | — | [src](../../../core/services/mcp_trust.py#L44) |
| function | `is_allowlisted` | `(name)` | — | [src](../../../core/services/mcp_trust.py#L48) |
| function | `allow` | `(name)` | Godkend et servernavn. Idempotent. | [src](../../../core/services/mcp_trust.py#L52) |
| function | `revoke` | `(name)` | Fjern fra allowlisten OG drop pinnen. Idempotent. | [src](../../../core/services/mcp_trust.py#L65) |
| function | `list_trust` | `()` | — | [src](../../../core/services/mcp_trust.py#L80) |
| function | `_sha256_file` | `(path)` | — | [src](../../../core/services/mcp_trust.py#L85) |
| function | `check_pin_stdio` | `(name, command)` | Pin en stdio-servers binær (sti + sha256). Første syn pinner. | [src](../../../core/services/mcp_trust.py#L96) |
| function | `check_pin_http` | `(name, url)` | Pin en HTTP-servers vaert. Første syn pinner. | [src](../../../core/services/mcp_trust.py#L117) |

## `core/services/meaning_significance_signal_tracking.py`
_Meaning/significance signal tracking — migrated onto signal_tracking_framework._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `track_runtime_meaning_significance_signals_for_visible_turn` | `(*, session_id, run_id)` | — | [src](../../../core/services/meaning_significance_signal_tracking.py#L39) |
| function | `refresh_runtime_meaning_significance_signal_statuses` | `()` | — | [src](../../../core/services/meaning_significance_signal_tracking.py#L65) |
| function | `build_runtime_meaning_significance_signal_surface` | `(*, limit=…)` | — | [src](../../../core/services/meaning_significance_signal_tracking.py#L69) |
| function | `_extract_meaning_significance_candidates` | `(*, run_id)` | — | [src](../../../core/services/meaning_significance_signal_tracking.py#L73) |
| function | `_build_candidate` | `(*, run_id, focus, relation_continuity, chronicle_brief, chronicle_proposal, executive_contradiction, temporal_promotion, regulation)` | — | [src](../../../core/services/meaning_significance_signal_tracking.py#L103) |
| function | `_latest_chronicle_brief` | `(*, run_id, focus_key)` | — | [src](../../../core/services/meaning_significance_signal_tracking.py#L240) |
| function | `_latest_chronicle_proposal` | `(*, run_id, focus_key)` | — | [src](../../../core/services/meaning_significance_signal_tracking.py#L252) |
| function | `_latest_executive_contradiction` | `(*, run_id, focus_key)` | — | [src](../../../core/services/meaning_significance_signal_tracking.py#L264) |
| function | `_latest_temporal_promotion` | `(*, run_id, focus_key)` | — | [src](../../../core/services/meaning_significance_signal_tracking.py#L276) |
| function | `_latest_regulation` | `(*, run_id, focus_key)` | — | [src](../../../core/services/meaning_significance_signal_tracking.py#L288) |
| function | `_focus_key` | `(item)` | — | [src](../../../core/services/meaning_significance_signal_tracking.py#L300) |
| function | `_derive_meaning_type` | `(*, has_proposal, continuity_state, contradiction_pressure, promotion_pull)` | — | [src](../../../core/services/meaning_significance_signal_tracking.py#L308) |
| function | `_derive_meaning_weight` | `(*, chronicle_weight, continuity_weight, contradiction_pressure, promotion_pull)` | — | [src](../../../core/services/meaning_significance_signal_tracking.py#L324) |
| function | `_derive_status` | `(*, proposal_status, brief_status, continuity_status)` | — | [src](../../../core/services/meaning_significance_signal_tracking.py#L343) |
| function | `_grounding_mode` | `(*, has_brief, has_proposal, has_contradiction, has_promotion, has_regulation)` | — | [src](../../../core/services/meaning_significance_signal_tracking.py#L351) |
| function | `_meaning_summary` | `(*, focus, meaning_type, meaning_weight, continuity_alignment, continuity_watchfulness, regulation_pressure)` | — | [src](../../../core/services/meaning_significance_signal_tracking.py#L373) |
| function | `_value` | `(*values, default=…)` | — | [src](../../../core/services/meaning_significance_signal_tracking.py#L390) |
| function | `_stronger_confidence` | `(*values)` | — | [src](../../../core/services/meaning_significance_signal_tracking.py#L398) |
| function | `_merge_fragments` | `(*values)` | — | [src](../../../core/services/meaning_significance_signal_tracking.py#L409) |
| function | `_anchor` | `(item)` | — | [src](../../../core/services/meaning_significance_signal_tracking.py#L421) |
| function | `_with_runtime_view` | `(item, signal)` | — | [src](../../../core/services/meaning_significance_signal_tracking.py#L433) |
| function | `_with_surface_view` | `(item)` | — | [src](../../../core/services/meaning_significance_signal_tracking.py#L450) |
| function | `_meaning_significance_surface_extra` | `(summary, latest)` | — | [src](../../../core/services/meaning_significance_signal_tracking.py#L493) |
| function | `_canonical_segment` | `(value, *, index)` | — | [src](../../../core/services/meaning_significance_signal_tracking.py#L513) |
| function | `_grounding_mode_from_support_summary` | `(value)` | — | [src](../../../core/services/meaning_significance_signal_tracking.py#L520) |
| function | `_weight_from_summary` | `(value, *, canonical_key)` | — | [src](../../../core/services/meaning_significance_signal_tracking.py#L528) |

## `core/services/media_artifact.py`
_Fælles media-artifact-kontrakt for billede- og videoværktøjer + DIL/HTML-bro._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `generated_dir` | `()` | — | [src](../../../core/services/media_artifact.py#L53) |
| function | `safe_filename` | `(prompt, gen_id, ext)` | — | [src](../../../core/services/media_artifact.py#L58) |
| function | `detect_image_info` | `(raw, fallback_mime=…)` | Udled (width, height, mime_type) fra billedets header i ren Python. | [src](../../../core/services/media_artifact.py#L66) |
| function | `_resolve_published_files_root` | `()` | Resolve aktiv brugers ``files/u/<workspace>`` (med owner-fallback kun når ingen bruger er sat). | [src](../../../core/services/media_artifact.py#L130) |
| function | `_default_authorized_roots` | `()` | — | [src](../../../core/services/media_artifact.py#L158) |
| function | `_forbidden_roots` | `()` | — | [src](../../../core/services/media_artifact.py#L205) |
| function | `_is_under` | `(path, root)` | — | [src](../../../core/services/media_artifact.py#L231) |
| function | `validate_authorized_media_path` | `(raw_path, *, allowed_media_prefix=…, extra_allowed_roots=…, max_bytes=…)` | Validér at ``raw_path`` er en autoriseret lokal mediefil (ingen SSRF/traversal/secrets). | [src](../../../core/services/media_artifact.py#L239) |
| function | `write_sidecar` | `(media_path, metadata)` | — | [src](../../../core/services/media_artifact.py#L297) |
| function | `save_media_artifact` | `(raw, *, prompt, gen_id, provider, model, mime_type, funding_source, cost_usd=…, job_id=…, duration_seconds=…, save_dir=…, extra=…, index=…, total_count=…, session_id=…)` | Gem mediebytes i artifact-lageret med hash, sidecar og attachment-registrering. | [src](../../../core/services/media_artifact.py#L308) |
| function | `note_media_on_turn` | `(args, items)` | Læg genererede billeder/videoer på turen så Desk/PWA/mobil viser dem inline. | [src](../../../core/services/media_artifact.py#L406) |
| function | `visibility_warning` | `(attached, total, *, noun=…)` | — | [src](../../../core/services/media_artifact.py#L438) |
| function | `resolve_attachment_data_uri` | `(attachment_id, *, user_id=…, max_bytes=…)` | Opløs en autoriseret vedhæftning til en CSP-sikker ``data:``-URI til DIL/HTML. | [src](../../../core/services/media_artifact.py#L448) |
| function | `build_media_html_fragment` | `(attachment_id, *, user_id=…, alt=…, caption=…, poster_attachment_id=…, max_bytes=…)` | Byg et sikkert HTML-fragment (``<img>`` eller ``<video controls muted>``) til DIL/HTML. | [src](../../../core/services/media_artifact.py#L508) |

## `core/services/media_observation.py`
_Visuel observation af filer Jarvis selv har adgang til — uden upload._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `ObservationDenied` | `` | Filen må ikke observeres — ukendt ejerskab eller uden for autoriserede rødder. | [src](../../../core/services/media_observation.py#L76) |
| function | `_ffmpeg` | `()` | — | [src](../../../core/services/media_observation.py#L80) |
| function | `_ffprobe` | `()` | — | [src](../../../core/services/media_observation.py#L84) |
| function | `_allowed_roots` | `()` | De rødder en fil må observeres fra — samme som udlevering bruger. | [src](../../../core/services/media_observation.py#L88) |
| function | `resolve_observable_path` | `(path)` | Returnér den resolvede sti, eller kast `ObservationDenied`. | [src](../../../core/services/media_observation.py#L100) |
| function | `probe_media` | `(path)` | Tekniske egenskaber ved filen — varighed, format, frame-antal. | [src](../../../core/services/media_observation.py#L128) |
| function | `_plan_timestamps` | `(*, duration_s, frames, count, start, end)` | Hvilke tidspunkter skal der samples på? Eksplicitte vinder over fordeling. | [src](../../../core/services/media_observation.py#L175) |
| function | `extract_frames` | `(path, timestamps, *, out_dir=…)` | Træk ÉN frame pr. tidsstempel. Returnerer sti + tidsstempel pr. frame. | [src](../../../core/services/media_observation.py#L194) |
| function | `build_contact_sheet` | `(frames, *, cols=…, cell_w=…)` | Læg frames i ét grid med tidsstempler — ét billede, hele forløbet. | [src](../../../core/services/media_observation.py#L230) |
| function | `_data_url_for_file` | `(path)` | `data:`-URL for en billedfil — samme form som `image_data_url`. | [src](../../../core/services/media_observation.py#L293) |
| function | `_describe_frame` | `(path, *, question, model, provider)` | Send én frame gennem de øjne der er valgt lige nu. | [src](../../../core/services/media_observation.py#L312) |
| function | `observe_media` | `(path, *, question=…, frames=…, count=…, start=…, end=…, model=…, provider=…, run_id=…, session_id=…)` | Se på en fil — ét billede eller et forløb af frames. | [src](../../../core/services/media_observation.py#L323) |
| function | `_record_observation` | `(*, path, kind, frames, model, provider, run_id, session_id, ok, extra=…)` | Observability: ét spor pr. observation, uden billeddata i loggen. | [src](../../../core/services/media_observation.py#L536) |
| function | `build_media_observation_surface` | `()` | — | [src](../../../core/services/media_observation.py#L590) |

## `core/services/memory_breathing.py`
_Memory Breathing — use-strengthens, disuse-fades._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_get_record_salience` | `(record_id)` | — | [src](../../../core/services/memory_breathing.py#L33) |
| function | `reinforce` | `(record_ids, *, boost=…)` | Raise salience of the given records. | [src](../../../core/services/memory_breathing.py#L45) |
| function | `record_access` | `(record_ids, *, context=…, boost=…)` | Log access and reinforce simultaneously. | [src](../../../core/services/memory_breathing.py#L75) |
| function | `recent_access_stats` | `(*, limit=…)` | Return stats about recent access pattern. | [src](../../../core/services/memory_breathing.py#L97) |
| function | `build_memory_breathing_surface` | `()` | — | [src](../../../core/services/memory_breathing.py#L114) |
| function | `reset_memory_breathing` | `()` | Reset access log (for testing). | [src](../../../core/services/memory_breathing.py#L130) |

