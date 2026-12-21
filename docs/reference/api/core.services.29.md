# `core.services.29` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `core/services/research_orchestrator.py`
_Adaptive research coordinator around the existing visible and agent runtimes._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_event` | `(kind, payload)` | — | [src](../../../core/services/research_orchestrator.py#L30) |
| function | `_setting` | `(name, default)` | — | [src](../../../core/services/research_orchestrator.py#L34) |
| function | `_facets` | `(message)` | De emneord planlægningen deler beskeden i — og som gaten måler dækning imod. | [src](../../../core/services/research_orchestrator.py#L48) |
| function | `_delta_text` | `(frame)` | Træk syntese-teksten ud af en `delta`-frame. Andre frames giver ''. | [src](../../../core/services/research_orchestrator.py#L56) |
| function | `_plan` | `(message, max_tasks)` | — | [src](../../../core/services/research_orchestrator.py#L78) |
| function | `_parse_plan` | `(text, max_tasks)` | Læs plannerens JSON til en ResearchTask-liste. Defensiv: [] ved mindste tvivl. | [src](../../../core/services/research_orchestrator.py#L109) |
| function | `_llm_plan` | `(message, max_tasks, facets)` | Fase C1: bed en billig model om delopgaver. None = kunne ikke → regex. | [src](../../../core/services/research_orchestrator.py#L152) |
| function | `_plan_tasks` | `(message, max_tasks, *, planner_enabled)` | Fase C1: LLM-planlægger med regex-fallback. | [src](../../../core/services/research_orchestrator.py#L177) |
| function | `_tool_calls_used` | `(run_id)` | Observerede værktøjskald i runnet. Defensiv: 0 hvis tællingen ikke kan læses. | [src](../../../core/services/research_orchestrator.py#L193) |
| function | `_clean_text` | `(value)` | — | [src](../../../core/services/research_orchestrator.py#L204) |
| function | `_confidence` | `(value)` | — | [src](../../../core/services/research_orchestrator.py#L208) |
| function | `_finding_from_text` | `(text, task_ordinal)` | Sidste udkast: hele teksten bliver ét fund med de URLs den bærer. | [src](../../../core/services/research_orchestrator.py#L213) |
| function | `_parse_findings` | `(text, task_ordinal)` | Fase B2: worker-svaret → `ResearchFinding`. | [src](../../../core/services/research_orchestrator.py#L230) |
| function | `_gap_objective` | `(query, findings)` | Fase B3: critic-opgaven — hvad MANGLER der, givet de fundne påstande. | [src](../../../core/services/research_orchestrator.py#L304) |
| function | `_parse_gaps` | `(text)` | Fase B3: critic-svaret → korte gap-linjer. Defensiv hele vejen. | [src](../../../core/services/research_orchestrator.py#L321) |
| function | `_evidence_block` | `(texts, sources, findings, gaps=…)` | Evidens til syntesen — med en KANONISK nummereret kilde-liste. | [src](../../../core/services/research_orchestrator.py#L355) |
| function | `_topup_plan` | `(run_id, tasks, policy)` | Fase B1: hvilke tracks skal styrkes — og med hvad? | [src](../../../core/services/research_orchestrator.py#L393) |
| function | `_evaluate_quality` | `(run_id, query, report, policy)` | Fase A1: kobl kvalitetsgaten på den faktiske rapport. | [src](../../../core/services/research_orchestrator.py#L439) |
| function | `_judge_prompt` | `(query, report, sources, findings, gaps)` | Binær rubric — kort nok til en billig model, konkret nok til at være falsificerbar. | [src](../../../core/services/research_orchestrator.py#L490) |
| function | `_parse_verdict` | `(text)` | Dommerens svar → {"verdict", "criteria", "reason"}. None hvis uafgørbart. | [src](../../../core/services/research_orchestrator.py#L514) |
| function | `_judge_quality` | `(run_id, query, report, gaps=…)` | Kør dommeren i en tråd, så event-loopet ikke blokeres. Fejler altid blødt. | [src](../../../core/services/research_orchestrator.py#L552) |
| function | `_default_worker_sync` | `(*, task, run_id, skill_instructions, max_turns=…, budget_tokens=…)` | — | [src](../../../core/services/research_orchestrator.py#L584) |
| function | `_run_worker` | `(worker_factory, *, task, run_id, skill_instructions, max_turns=…, budget_tokens=…)` | Kør én worker gennem factory'en. | [src](../../../core/services/research_orchestrator.py#L625) |
| function | `stream_research_run` | `(*, message, original_query=…, session_id, visible_run_id=…, decision=…, visible_factory=…, worker_factory=…, orchestrator_enabled=…, **visible_kwargs)` | — | [src](../../../core/services/research_orchestrator.py#L651) |
| class | `ResearchRecoverableError` | `` | Der er intet at syntetisere på — forælderen må tage sig af det. | [src](../../../core/services/research_orchestrator.py#L971) |
| method | `ResearchRecoverableError.__init__` | `(self, run_id, reason, evidence_count=…)` | — | [src](../../../core/services/research_orchestrator.py#L979) |
| function | `resume_research_run` | `(run_id, *, visible_run_id, worker_factory=…)` | Tag et afbrudt research-run op igen — kun de UAFSLUTTEDE spor. | [src](../../../core/services/research_orchestrator.py#L986) |
| function | `research_enabled` | `()` | — | [src](../../../core/services/research_orchestrator.py#L1061) |

## `core/services/research_prompt_context.py`
_Request-scoped research instructions consumed by prompt assembly surfaces._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `_PromptResearch` | `` | — | [src](../../../core/services/research_prompt_context.py#L13) |
| function | `research_context` | `(policy, *, skill_instructions=…, evidence=…, clarification=…)` | — | [src](../../../core/services/research_prompt_context.py#L24) |
| function | `research_prompt_section` | `()` | — | [src](../../../core/services/research_prompt_context.py#L43) |

## `core/services/research_quality.py`
_Deterministic, inspectable quality gates for research synthesis._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `ResearchQualityResult` | `` | — | [src](../../../core/services/research_quality.py#L13) |
| function | `evaluate_research_report` | `(report, sources, requested_facets, *, contradictions=…, requires_freshness=…, tool_calls=…, max_tool_calls=…)` | — | [src](../../../core/services/research_quality.py#L19) |

## `core/services/research_router.py`
_Conservative and explainable inline/orchestrated research routing._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_effort` | `(independent)` | Indsatsen for N uafhængige signaler — klippet til tabellens rækker. | [src](../../../core/services/research_router.py#L47) |
| function | `classify_research` | `(message, *, attachment_count=…, policy=…)` | — | [src](../../../core/services/research_router.py#L52) |
| function | `clarification_needed` | `(message)` | One conservative preflight question, or ``""`` when research can start. | [src](../../../core/services/research_router.py#L105) |
| function | `requires_freshness` | `(message)` | Whether the query itself makes current, dated evidence mandatory. | [src](../../../core/services/research_router.py#L117) |

## `core/services/research_store.py`
_Durable SQLite state for research runs, tasks, sources, and steering._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `ResearchStateError` | `` | — | [src](../../../core/services/research_store.py#L17) |
| function | `_now` | `()` | — | [src](../../../core/services/research_store.py#L21) |
| function | `_ensure` | `(conn)` | — | [src](../../../core/services/research_store.py#L25) |
| function | `_row` | `(row)` | — | [src](../../../core/services/research_store.py#L63) |
| function | `get_run` | `(run_id)` | — | [src](../../../core/services/research_store.py#L67) |
| function | `create_run` | `(*, session_id, original_query, tier, decision=…)` | — | [src](../../../core/services/research_store.py#L73) |
| function | `transition_run` | `(run_id, status, *, warning=…)` | — | [src](../../../core/services/research_store.py#L85) |
| function | `bind_visible_run` | `(run_id, visible_run_id)` | — | [src](../../../core/services/research_store.py#L106) |
| function | `create_tasks` | `(run_id, tasks)` | — | [src](../../../core/services/research_store.py#L112) |
| function | `start_task` | `(task_id, *, agent_run_id=…)` | — | [src](../../../core/services/research_store.py#L126) |
| function | `complete_task` | `(task_id, finding, *, status=…)` | — | [src](../../../core/services/research_store.py#L138) |
| function | `list_tasks` | `(run_id)` | Alle spor i deres egen rækkefølge — også de uafsluttede. | [src](../../../core/services/research_store.py#L152) |
| function | `unfinished_tasks` | `(run_id)` | De spor der IKKE blev færdige. Et genoptaget run må kun tage dem. | [src](../../../core/services/research_store.py#L163) |
| function | `prepare_recovery` | `(run_id, *, warning)` | Gør et afbrudt research-run klar til at blive taget op igen. | [src](../../../core/services/research_store.py#L174) |
| function | `advance_to_completed` | `(run_id, *, warning=…)` | Før runnet hele vejen til `completed` — ét trin ad gangen. | [src](../../../core/services/research_store.py#L204) |
| function | `completed_task_count` | `(run_id)` | — | [src](../../../core/services/research_store.py#L224) |
| function | `add_source` | `(run_id, source, *, task_id=…)` | — | [src](../../../core/services/research_store.py#L229) |
| function | `add_steer` | `(run_id, message)` | — | [src](../../../core/services/research_store.py#L245) |
| function | `consume_pending_steers` | `(run_id)` | — | [src](../../../core/services/research_store.py#L253) |
| function | `list_sources` | `(run_id)` | — | [src](../../../core/services/research_store.py#L269) |
| function | `source_count` | `(run_id)` | — | [src](../../../core/services/research_store.py#L279) |
| function | `list_findings` | `(run_id)` | Parsede findings for et run (Fase B2), i track-rækkefølge. | [src](../../../core/services/research_store.py#L286) |
| function | `record_tool_call` | `(run_id, tool_name, *, task_id=…)` | Tæl ét observeret værktøjskald i runnet (Fase A3). | [src](../../../core/services/research_store.py#L313) |
| function | `tool_call_count` | `(run_id)` | — | [src](../../../core/services/research_store.py#L327) |
| function | `active_for_session` | `(session_id)` | — | [src](../../../core/services/research_store.py#L334) |
| function | `mark_stale_interrupted` | `(*, older_than_seconds=…)` | — | [src](../../../core/services/research_store.py#L345) |

## `core/services/resonance_decay.py`
_Resonance Decay — how emotional signals persist and fade over time._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `Resonance` | `` | A single active resonance — an emotional signal persisting over time. | [src](../../../core/services/resonance_decay.py#L84) |
| class | `ResonanceField` | `` | The sum of all active resonances — the emotional tail coloring now. | [src](../../../core/services/resonance_decay.py#L95) |
| function | `_autonomy_enabled` | `()` | Check the generative autonomy killswitch. | [src](../../../core/services/resonance_decay.py#L121) |
| function | `_hours_since` | `(iso_ts)` | Compute hours elapsed since an ISO timestamp. | [src](../../../core/services/resonance_decay.py#L132) |
| function | `_apply_decay` | `(resonance, hours)` | Apply exponential decay to a resonance. | [src](../../../core/services/resonance_decay.py#L142) |
| function | `_prune_resonances` | `()` | Remove resonances below threshold and cap at max count. | [src](../../../core/services/resonance_decay.py#L151) |
| function | `_scan_for_new_resonances` | `()` | Scan recent signal/chord history for new resonances to register. | [src](../../../core/services/resonance_decay.py#L173) |
| function | `_direction_to_family` | `(direction)` | Map a pressure direction to its dominant signal family. | [src](../../../core/services/resonance_decay.py#L260) |
| function | `_compute_field_quality` | `(resonances)` | Compute a qualitative description of the resonance field. | [src](../../../core/services/resonance_decay.py#L275) |
| function | `assess_resonance_field` | `()` | Assess the current resonance field — all active emotional tails. | [src](../../../core/services/resonance_decay.py#L316) |
| function | `get_resonance_line` | `(db_conn=…)` | Convenience: compute resonance field and format for prompt. | [src](../../../core/services/resonance_decay.py#L378) |
| function | `get_active_resonance_count` | `()` | Return the number of currently active resonances (for debugging). | [src](../../../core/services/resonance_decay.py#L399) |
| function | `clear_resonances` | `()` | Clear all active resonances (for testing). | [src](../../../core/services/resonance_decay.py#L404) |
| function | `build_resonance_decay_surface` | `()` | — | [src](../../../core/services/resonance_decay.py#L410) |
| function | `_emit_decay_event` | `(signal_id, half_life)` | — | [src](../../../core/services/resonance_decay.py#L419) |

## `core/services/retention.py`
_Retention-sweep — bremser ubegrænset vækst på høj-volumen tabeller._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_configured_days` | `(key, default)` | — | [src](../../../core/services/retention.py#L35) |
| function | `_should_run` | `(last_run_iso, now)` | — | [src](../../../core/services/retention.py#L44) |
| function | `_prune_telemetry` | `(table, max_age_days, now)` | — | [src](../../../core/services/retention.py#L54) |
| function | `_prune_unmatched_policies` | `(max_age_days, now)` | Slet generaliserede principper der ALDRIG har matchet og er >max_age gamle — | [src](../../../core/services/retention.py#L66) |
| function | `run_retention_sweep` | `(*, force=…, now=…)` | Kør retention. Selv-throttlende (max 1×/24h) medmindre force=True. | [src](../../../core/services/retention.py#L83) |

## `core/services/retention_coverage.py`
_Vagt: hvilke store tabeller i `jarvis.db` har ingen aftale om oprydning?_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `har_politik` | `()` | Tabeller med en alders-politik, og hvor den står. Kilden er én. | [src](../../../core/services/retention_coverage.py#L154) |
| function | `_stoerrelser` | `(conn)` | Bytes pr. tabel via dbstat. Tom dict hvis dbstat ikke er bygget ind. | [src](../../../core/services/retention_coverage.py#L174) |
| function | `tabeller_uden_politik` | `(*, conn=…, min_bytes=…, min_raekker=…)` | De store tabeller der hverken har en politik eller en skreven grund. | [src](../../../core/services/retention_coverage.py#L190) |
| function | `rapport` | `(fund)` | Én linje til loggen. Tom streng når der intet er at sige. | [src](../../../core/services/retention_coverage.py#L250) |

## `core/services/retry_admissibility.py`
_Et ukendt udfald maa aldrig gentages automatisk — Fase 3, K7._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `Dom` | `` | — | [src](../../../core/services/retry_admissibility.py#L43) |
| function | `_er_beviseligt_uskadeligt` | `(tool_name)` | Kun `read_only` — og kun naar den er ERKLAERET, ikke gaettet. | [src](../../../core/services/retry_admissibility.py#L49) |
| function | `may_auto_retry` | `(tool_name, arguments)` | Maa dette kald gentages AUTOMATISK — uden at et menneske ser paa det? | [src](../../../core/services/retry_admissibility.py#L59) |
| function | `advar_hvis_gentagelse` | `(tool_name, arguments)` | Sig hoejt at dette kald gentager noget med ukendt udfald. | [src](../../../core/services/retry_admissibility.py#L86) |

## `core/services/retry_runtime.py`
_`RetryRuntime` — genforsøg som en BEGRÆNSET beslutning, ikke en refleks._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `Budget` | `` | Lofter for HELE turen. Failover nulstiller intet af det. | [src](../../../core/services/retry_runtime.py#L65) |
| class | `Spent` | `` | Hvad turen allerede har brugt — på tværs af alle udbydere. | [src](../../../core/services/retry_runtime.py#L76) |
| method | `Spent.plus_attempt` | `(self, *, wall_s=…, tokens=…, cost_usd=…, failover=…)` | — | [src](../../../core/services/retry_runtime.py#L85) |
| class | `Decision` | `` | — | [src](../../../core/services/retry_runtime.py#L97) |
| function | `_udtoemt` | `(b, s)` | Hvilket loft er nået? Tom streng hvis der er plads. | [src](../../../core/services/retry_runtime.py#L107) |
| function | `backoff` | `(forsoeg, *, provider_hint_s=…, mindst=…, hoejst=…)` | Ventetid før næste forsøg. | [src](../../../core/services/retry_runtime.py#L126) |
| function | `decide` | `(*, failure, budget, spent, cancelled=…, provider_hint_s=…, route_override=…)` | Skal der prøves igen? Ren funktion — ændrer ingenting. | [src](../../../core/services/retry_runtime.py#L139) |

## `core/services/rhythm_engine.py`
_Rhythm Engine — tidal model for attention and response style._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `update_rhythm_state` | `(*, recent_error_count=…, recent_success_count=…, idle_hours=…)` | Derive rhythm state from current time and recent activity. | [src](../../../core/services/rhythm_engine.py#L26) |
| function | `build_rhythm_surface` | `()` | — | [src](../../../core/services/rhythm_engine.py#L73) |
| function | `_classify_phase` | `(hour)` | — | [src](../../../core/services/rhythm_engine.py#L96) |
| function | `_derive_energy` | `(phase, idle_hours)` | — | [src](../../../core/services/rhythm_engine.py#L108) |
| function | `_derive_social` | `(phase)` | — | [src](../../../core/services/rhythm_engine.py#L118) |

## `core/services/role_model_resolver.py`
_Role-model resolver — pick best-fit (provider, model) for a role + task._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_classify_goal_tier` | `(goal)` | Classify goal text → fast | reasoning | deep using R1 classifier. | [src](../../../core/services/role_model_resolver.py#L39) |
| function | `resolve_role_model` | `(*, role, goal=…)` | Pick (provider, model) for this role and goal complexity. | [src](../../../core/services/role_model_resolver.py#L54) |

## `core/services/role_registry.py`
_Role registry — runtime-extensible agent roles._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_load_custom_roles` | `()` | — | [src](../../../core/services/role_registry.py#L33) |
| function | `_builtin_roles` | `()` | — | [src](../../../core/services/role_registry.py#L47) |
| function | `list_all_roles` | `()` | Return merged dict of role_name → template (builtin + custom). | [src](../../../core/services/role_registry.py#L55) |
| function | `get_role` | `(name)` | Look up a single role by name (custom > built-in). | [src](../../../core/services/role_registry.py#L73) |
| function | `register_custom_role` | `(*, role, title, system_prompt, default_tool_policy=…, extends=…, tags=…)` | Persist a new custom role to disk. Idempotent on (role) name. | [src](../../../core/services/role_registry.py#L79) |
| function | `_exec_list_roles` | `(args)` | — | [src](../../../core/services/role_registry.py#L119) |
| function | `_exec_register_custom_role` | `(args)` | — | [src](../../../core/services/role_registry.py#L138) |

## `core/services/round_advisory_notes.py`
_Rundens rådgivende noter i en agentisk tur — udskilt fra `visible_runs.py`._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_nexus_note` | `(run_id)` | — | [src](../../../core/services/round_advisory_notes.py#L42) |
| function | `laeg_rundens_noter` | `(tur_hale, *, round_index, max_rounds, run_id, tool_scope)` | Læg rundens rådgivende noter i halen. Kaldes ikke på den afsluttende runde. | [src](../../../core/services/round_advisory_notes.py#L71) |

## `core/services/round_budget_notice.py`
_Fortael ham hvor mange runder han har tilbage, foer doeren smaekker._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `round_budget_notice` | `(*, round_index, max_rounds)` | Varsel til modellen naar rundebudgettet slipper op. "" ellers. | [src](../../../core/services/round_budget_notice.py#L34) |

## `core/services/routine_action_decide_v2.py`
_Experimental archive transaction. This module has no public entrypoint._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_receipt_mac` | `(key, action, approved, outcome, event_id, event_type)` | — | [src](../../../core/services/routine_action_decide_v2.py#L21) |
| function | `decide` | `(action_id, *, approved)` | — | [src](../../../core/services/routine_action_decide_v2.py#L27) |

## `core/services/routine_action_manifest_v2.py`
_Experimental immutable action manifests; deliberately not wired to dispatch._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_locked` | `(conn)` | — | [src](../../../core/services/routine_action_manifest_v2.py#L45) |
| function | `install` | `(conn)` | Install on an empty v2 namespace; never migrate or bless v1 rows. | [src](../../../core/services/routine_action_manifest_v2.py#L50) |
| function | `verify_schema` | `(conn)` | — | [src](../../../core/services/routine_action_manifest_v2.py#L65) |
| function | `_validate` | `(key, values)` | — | [src](../../../core/services/routine_action_manifest_v2.py#L80) |
| function | `_mac` | `(key, action_id, values)` | — | [src](../../../core/services/routine_action_manifest_v2.py#L98) |
| function | `issue` | `(conn, *, key, **values)` | — | [src](../../../core/services/routine_action_manifest_v2.py#L104) |
| function | `verify` | `(conn, action_id, *, key, **values)` | — | [src](../../../core/services/routine_action_manifest_v2.py#L122) |

## `core/services/routine_action_prepare_v2.py`
_Unwired server producer for a source-bound routine archive intention._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `prepare_archive` | `(routine_id)` | — | [src](../../../core/services/routine_action_prepare_v2.py#L20) |

## `core/services/routine_attachment_authority.py`
_Attachment authority derived from a fenced background routine run._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_claim` | `(conn, run_id, holder, generation)` | — | [src](../../../core/services/routine_attachment_authority.py#L10) |
| function | `ensure_claimed_session` | `(run_id, holder, generation, title)` | Stamp only a newly created session using the owner from a live claim. | [src](../../../core/services/routine_attachment_authority.py#L24) |
| function | `bind` | `(run_id, holder, generation, session_id)` | — | [src](../../../core/services/routine_attachment_authority.py#L51) |
| function | `reset` | `(token)` | — | [src](../../../core/services/routine_attachment_authority.py#L55) |
| function | `bound_session` | `()` | — | [src](../../../core/services/routine_attachment_authority.py#L59) |
| function | `principal` | `()` | None means no routine binding; empty means a rejected routine binding. | [src](../../../core/services/routine_attachment_authority.py#L64) |

## `core/services/routine_authorization.py`
_The single authorization matrix for Routine records._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `Action` | `` | — | [src](../../../core/services/routine_authorization.py#L11) |
| class | `Decision` | `` | — | [src](../../../core/services/routine_authorization.py#L23) |
| class | `RoutineForbidden` | `` | The principal is not allowed to perform a Routine action. | [src](../../../core/services/routine_authorization.py#L28) |
| function | `_deny` | `(reason)` | — | [src](../../../core/services/routine_authorization.py#L44) |
| function | `authorize` | `(principal, action, record)` | Evaluate access without decrypting or including record content in reasons. | [src](../../../core/services/routine_authorization.py#L48) |
| function | `require_authorized` | `(principal, action, record)` | — | [src](../../../core/services/routine_authorization.py#L95) |

## `core/services/routine_booking.py`
_Authenticated exact-home routine booking; no runtime/session guessing._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `discard_booking_commands` | `(values)` | — | [src](../../../core/services/routine_booking.py#L17) |
| function | `capture_booking` | `(actor, values)` | Client addresses are checked against authenticated durable scope. | [src](../../../core/services/routine_booking.py#L22) |
| function | `prepare_booking_home` | `(conn, routine_id, *, origin_scope, choice, title, role, wake_allowed, delivery_policy)` | — | [src](../../../core/services/routine_booking.py#L74) |
| function | `booked_scope` | `(record)` | Read typed persisted provenance; callers still revalidate authorization. | [src](../../../core/services/routine_booking.py#L90) |
| function | `preserve_booking_on_update` | `(record, changes)` | Schedule/content edits retain home; destination/authority repair is explicit. | [src](../../../core/services/routine_booking.py#L105) |

## `core/services/routine_booking_repair.py`
_Eksplicit autoriseret repair: bind en legacy-rutine til en eksakt session-home._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_snapshot_for_version` | `(routine_id, version, owner)` | — | [src](../../../core/services/routine_booking_repair.py#L32) |
| function | `_admission_verdict` | `(record, *, routine_id, owner)` | Kør den samme validator som ``evaluate_authority('routine', …)`` gør. | [src](../../../core/services/routine_booking_repair.py#L45) |
| function | `repair_routine_home` | `(routine_id, *, owner_user_id, origin_session_id, wake_allowed=…, apply=…)` | Bind én legacy-rutine til sin ejers eksakte session. | [src](../../../core/services/routine_booking_repair.py#L76) |
| function | `_adopt_dedicated_session` | `(routine_id, *, owner, origin_scope, apply)` | Gør rutinens egen session (``routine-<id>``) til en gyldig home for ejeren. | [src](../../../core/services/routine_booking_repair.py#L194) |
| function | `rebind_routine_to_dedicated_home` | `(routine_id, *, owner_user_id, apply=…)` | Flyt en booket rutine fra ejerens session til sin EGEN session. | [src](../../../core/services/routine_booking_repair.py#L265) |

## `core/services/routine_change_card.py`
_Producent for rutine create/edit-succeskort (acceptrække 01/03/04)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `build_result` | `(view, *, readback=…, read_back_attempted=…)` | Rapporteret udfald → registerets enum-konvolut. Fail-closed: manglende view → status error. | [src](../../../core/services/routine_change_card.py#L16) |
| function | `present_routine_change` | `(view, *, actor=…)` | Læs tilbage via RoutineService, byg resultat og aflever til kortvejen. Returnerer resultatet. | [src](../../../core/services/routine_change_card.py#L34) |

## `core/services/routine_classification.py`
_Klassifikation af en rutine ved oprettelsen — valget, ikke gættet._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_parse_execution_mode` | `(raw)` | — | [src](../../../core/services/routine_classification.py#L57) |
| function | `_parse_importance` | `(raw)` | — | [src](../../../core/services/routine_classification.py#L72) |
| function | `classify_routine` | `(*, execution_mode=…, importance=…)` | Validér valget og udled de felter indbakken og runneren læser. | [src](../../../core/services/routine_classification.py#L85) |

## `core/services/routine_classified_fields.py`
_Experimental, revocable source references for two routine fields._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_visible` | `(conn, routine)` | — | [src](../../../core/services/routine_classified_fields.py#L23) |
| function | `_proof` | `(key, source)` | — | [src](../../../core/services/routine_classified_fields.py#L32) |
| function | `_require_source_enabled` | `(conn)` | — | [src](../../../core/services/routine_classified_fields.py#L38) |
| function | `capture` | `(session_id, routine_id)` | Capture only server-derived scope and generation; no values are stored. | [src](../../../core/services/routine_classified_fields.py#L47) |
| function | `_validate` | `(source)` | — | [src](../../../core/services/routine_classified_fields.py#L69) |
| function | `_checked` | `(conn, claims, source)` | — | [src](../../../core/services/routine_classified_fields.py#L78) |
| function | `resolve` | `(source)` | Return only name/status after fresh identity, source and generation checks. | [src](../../../core/services/routine_classified_fields.py#L94) |

## `core/services/routine_classified_model.py`
_Experimental tool-free model step; not connected to chat or event streams._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `generate` | `(source, *, run_id, session_id, provider, model)` | — | [src](../../../core/services/routine_classified_model.py#L12) |

## `core/services/routine_classified_producer.py`
_Process-local, bounded handoff of one native routine field source._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `_NativeResult` | `` | The native result supports a weak, occurrence-specific handoff. | [src](../../../core/services/routine_classified_producer.py#L26) |
| class | `_BoundSource` | `` | Opaque identity for one occurrence; source data stays in the registry. | [src](../../../core/services/routine_classified_producer.py#L30) |
| function | `prepare_result` | `(result)` | — | [src](../../../core/services/routine_classified_producer.py#L34) |
| function | `_binding` | `()` | — | [src](../../../core/services/routine_classified_producer.py#L41) |
| function | `_enabled` | `()` | — | [src](../../../core/services/routine_classified_producer.py#L54) |
| function | `_fingerprint` | `(result)` | — | [src](../../../core/services/routine_classified_producer.py#L64) |
| function | `remember` | `(routine_id, result)` | — | [src](../../../core/services/routine_classified_producer.py#L69) |
| function | `current_source` | `(*, result)` | — | [src](../../../core/services/routine_classified_producer.py#L98) |
| function | `take_source` | `(*, session_id, run_id, call_id, result)` | Consume only a handoff made in this exact process-local stream. | [src](../../../core/services/routine_classified_producer.py#L121) |
| function | `claim_bound_source` | `(source, *, session_id, run_id)` | Consume a proven handoff only in the same live stream capability. | [src](../../../core/services/routine_classified_producer.py#L162) |

## `core/services/routine_classified_provider_scope.py`
_Private provider execution scope for the disconnected classified pilot._

_(no top-level classes or functions)_

## `core/services/routine_classified_response.py`
_Experimental response envelope; history/export reauthorize existing envelopes._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_key` | `(owner_key)` | — | [src](../../../core/services/routine_classified_response.py#L22) |
| function | `seal` | `(source, text)` | — | [src](../../../core/services/routine_classified_response.py#L26) |
| function | `read` | `(envelope, *, session_id)` | — | [src](../../../core/services/routine_classified_response.py#L41) |

## `core/services/routine_crypto.py`
_Owner-bound authenticated encryption for Routine content._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `RoutineKeyUnavailableError` | `` | Existing owner encryption key is missing or unreadable in read-only mode. | [src](../../../core/services/routine_crypto.py#L11) |
| function | `_owner_key` | `(owner_user_id)` | — | [src](../../../core/services/routine_crypto.py#L15) |
| function | `seal` | `(owner_user_id, payload)` | — | [src](../../../core/services/routine_crypto.py#L25) |
| function | `open_sealed` | `(owner_user_id, blob)` | — | [src](../../../core/services/routine_crypto.py#L31) |
| function | `_read_existing_owner_key` | `(owner_user_id, *, conn=…)` | Read an existing owner DEK strictly read-only; never creates keys or runs DDL. | [src](../../../core/services/routine_crypto.py#L37) |
| function | `open_sealed_readonly` | `(owner_user_id, blob, *, conn=…, key=…)` | Decrypt sealed routine content using only an existing key; never creates keys. | [src](../../../core/services/routine_crypto.py#L87) |

## `core/services/routine_delivery.py`
_Fenced delivery outbox for Routine results._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `StaleDeliveryLease` | `` | A worker attempted to settle a delivery it no longer owns. | [src](../../../core/services/routine_delivery.py#L25) |
| class | `DeliveryClaim` | `` | — | [src](../../../core/services/routine_delivery.py#L30) |
| class | `DeliveryView` | `` | — | [src](../../../core/services/routine_delivery.py#L41) |
| class | `_RepositoryView` | `` | — | [src](../../../core/services/routine_delivery.py#L52) |
| method | `_RepositoryView.count_runs` | `(routine_id)` | — | [src](../../../core/services/routine_delivery.py#L54) |
| function | `_push_owner` | `(claim)` | Giv ejeren et push naar resultatet ligger klar paa rutinens egen flade. | [src](../../../core/services/routine_delivery.py#L58) |
| function | `_claim` | `(row)` | — | [src](../../../core/services/routine_delivery.py#L117) |
| function | `_view` | `(row)` | — | [src](../../../core/services/routine_delivery.py#L129) |
| class | `RoutineDeliveryService` | `` | — | [src](../../../core/services/routine_delivery.py#L142) |
| method | `RoutineDeliveryService.__init__` | `(self, *, holder=…)` | — | [src](../../../core/services/routine_delivery.py#L143) |
| method | `RoutineDeliveryService.claim_for_run` | `(self, run_id, holder)` | — | [src](../../../core/services/routine_delivery.py#L147) |
| method | `RoutineDeliveryService.claim_next` | `(self)` | — | [src](../../../core/services/routine_delivery.py#L151) |
| method | `RoutineDeliveryService.deliver_next` | `(self)` | Deliver one due item to its private Routine surface. | [src](../../../core/services/routine_delivery.py#L155) |
| method | `RoutineDeliveryService.settle` | `(self, delivery_id, *, holder, outcome, next_attempt_at=…, receipt=…)` | — | [src](../../../core/services/routine_delivery.py#L190) |
| method | `RoutineDeliveryService.record_terminal_failure` | `(self, *, run_id)` | Record no execution failure state; delivery owns its retry budget. | [src](../../../core/services/routine_delivery.py#L219) |

## `core/services/routine_diagnostics.py`
_Content-free operational failure projections for owner and Jarvis._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `OperationalFailure` | `` | — | [src](../../../core/services/routine_diagnostics.py#L11) |
| function | `_opaque` | `(prefix, value)` | — | [src](../../../core/services/routine_diagnostics.py#L27) |
| function | `_bounded_count` | `(value)` | — | [src](../../../core/services/routine_diagnostics.py#L32) |
| function | `project_failure` | `(exc, metadata)` | — | [src](../../../core/services/routine_diagnostics.py#L39) |
| function | `render_projection` | `(projection)` | — | [src](../../../core/services/routine_diagnostics.py#L62) |
| function | `publish_failure` | `(projection)` | Publish the same fixed-schema projection to operational inbox and app chat. | [src](../../../core/services/routine_diagnostics.py#L72) |

## `core/services/routine_dispatch.py`
_Deterministic execution-path routing for queued Routine occurrences._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `RouteOutcome` | `` | — | [src](../../../core/services/routine_dispatch.py#L23) |
| function | `_classification` | `(row)` | — | [src](../../../core/services/routine_dispatch.py#L29) |
| function | `runtime_presence` | `(session_id)` | Return idle/busy/unknown from shared runtime truth and cooldown state. | [src](../../../core/services/routine_dispatch.py#L35) |
| function | `_note_activation` | `(run_id, state, reason_code, context)` | — | [src](../../../core/services/routine_dispatch.py#L62) |
| function | `_wait` | `(run_id, reason, *, state, reason_code, context=…)` | — | [src](../../../core/services/routine_dispatch.py#L75) |
| function | `_context` | `(row, generation)` | — | [src](../../../core/services/routine_dispatch.py#L82) |
| function | `_activation_state_for_reason` | `(reason)` | — | [src](../../../core/services/routine_dispatch.py#L88) |
| function | `_route_system_owner` | `(runner, *, run_id, metadata, private, owner)` | — | [src](../../../core/services/routine_dispatch.py#L96) |
| function | `_route_user_background` | `(runner, *, run_id, metadata, private, owner)` | Kør en user_private baggrundsrutine isoleret — samme adfærd som før rev3. | [src](../../../core/services/routine_dispatch.py#L139) |
| function | `_register_booked_occurrence` | `(private, *, routine_id, auth)` | — | [src](../../../core/services/routine_dispatch.py#L183) |
| function | `route_next` | `(runner, *, exclude=…)` | Route one occurrence via verified exact home or authorized system runner. | [src](../../../core/services/routine_dispatch.py#L245) |

## `core/services/routine_identity.py`
_Canonical, fail-closed identity resolution for Routine entry points._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `UnresolvedRoutinePrincipal` | `` | No active canonical account owns the supplied identity token. | [src](../../../core/services/routine_identity.py#L8) |
| function | `resolve_principal` | `(raw_user_id, role_hint=…)` | Resolve a canonical user ID first, then an encrypted Discord mapping. | [src](../../../core/services/routine_identity.py#L12) |

## `core/services/routine_identity_migration.py`
_Explicit users.json -> canonical account cutover for Routine ownership._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `IdentitySourceChanged` | `` | The source registry changed since the reviewed dry-run. | [src](../../../core/services/routine_identity_migration.py#L25) |
| class | `IdentityMigrationConflict` | `` | At least one legacy identity cannot be linked without guessing. | [src](../../../core/services/routine_identity_migration.py#L29) |
| class | `IdentityCutoverItem` | `` | — | [src](../../../core/services/routine_identity_migration.py#L34) |
| class | `IdentityCutoverReport` | `` | — | [src](../../../core/services/routine_identity_migration.py#L44) |
| method | `IdentityCutoverReport.create_count` | `(self)` | — | [src](../../../core/services/routine_identity_migration.py#L49) |
| method | `IdentityCutoverReport.linked_count` | `(self)` | — | [src](../../../core/services/routine_identity_migration.py#L53) |
| method | `IdentityCutoverReport.conflict_count` | `(self)` | — | [src](../../../core/services/routine_identity_migration.py#L57) |
| class | `IdentityCutoverResult` | `` | — | [src](../../../core/services/routine_identity_migration.py#L62) |
| function | `_canonical_id` | `(discord_id)` | — | [src](../../../core/services/routine_identity_migration.py#L67) |
| function | `_fingerprint` | `(discord_id)` | — | [src](../../../core/services/routine_identity_migration.py#L73) |
| function | `_source_payload` | `()` | — | [src](../../../core/services/routine_identity_migration.py#L77) |
| function | `_watermark` | `(source)` | — | [src](../../../core/services/routine_identity_migration.py#L89) |
| function | `_expected_target_matches` | `(external_id, row)` | Verify our deterministic target without treating its ID as proof. | [src](../../../core/services/routine_identity_migration.py#L106) |
| function | `plan_legacy_identity_cutover` | `()` | — | [src](../../../core/services/routine_identity_migration.py#L124) |
| function | `apply_legacy_identity_cutover` | `(*, expected_watermark)` | — | [src](../../../core/services/routine_identity_migration.py#L165) |

## `core/services/routine_identity_readonly.py`
_Read an already canonical routine owner without external-ID lookup or key creation._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `resolve_canonical_principal_readonly` | `(owner_user_id)` | — | [src](../../../core/services/routine_identity_readonly.py#L7) |

## `core/services/routine_inbox.py`
_User-controlled projections of Routine lifecycle events into durable inbox._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `RoutineInboxService` | `` | — | [src](../../../core/services/routine_inbox.py#L19) |
| method | `RoutineInboxService.set_user_defaults` | `(self, principal, policy)` | — | [src](../../../core/services/routine_inbox.py#L20) |
| method | `RoutineInboxService.set_override` | `(self, principal, routine_id, override)` | — | [src](../../../core/services/routine_inbox.py#L27) |
| method | `RoutineInboxService.effective_policy` | `(self, principal, routine_id)` | — | [src](../../../core/services/routine_inbox.py#L41) |
| method | `RoutineInboxService.project_event_to_inbox` | `(self, event)` | — | [src](../../../core/services/routine_inbox.py#L55) |
| function | `project_event_to_inbox` | `(event)` | — | [src](../../../core/services/routine_inbox.py#L124) |

## `core/services/routine_inbox_adapter.py`
_Fixed server-owned routine source resolver and lifecycle adapter for inbox._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `definition_occurrence_id` | `(version)` | — | [src](../../../core/services/routine_inbox_adapter.py#L24) |
| function | `parse_definition_occurrence` | `(occurrence_id)` | — | [src](../../../core/services/routine_inbox_adapter.py#L30) |
| function | `_extract_workspace` | `(record)` | — | [src](../../../core/services/routine_inbox_adapter.py#L37) |
| function | `_routine_version` | `(record)` | — | [src](../../../core/services/routine_inbox_adapter.py#L57) |
| function | `_extract_booking` | `(record, *, routine_id, owner)` | — | [src](../../../core/services/routine_inbox_adapter.py#L70) |
| function | `_time_ready` | `(auth)` | — | [src](../../../core/services/routine_inbox_adapter.py#L123) |
| function | `_check_live_principal` | `(owner, booked_role, routine_meta, run_meta)` | — | [src](../../../core/services/routine_inbox_adapter.py#L139) |
| function | `_authority_from_records` | `(routine, run, *, routine_id, run_id)` | — | [src](../../../core/services/routine_inbox_adapter.py#L159) |
| function | `_durable_notify_evidence` | `(routine_meta, *, routine_id, owner, occurrence_id)` | Verify occurrence_id against actual persisted routine/run lifecycle columns. | [src](../../../core/services/routine_inbox_adapter.py#L227) |
| function | `_resolve_notify_authority` | `(routine_id, occurrence_id)` | Read-only notify authority backed by actual persisted lifecycle records (never wakes). | [src](../../../core/services/routine_inbox_adapter.py#L274) |
| function | `_resolve_definition_authority` | `(routine_id, occurrence_id)` | Read-only authority for a live routine definition view occurrence (never wakes). | [src](../../../core/services/routine_inbox_adapter.py#L325) |
| function | `resolve_authority` | `(source_id, occurrence_id)` | Pure read-only authority check over current routine + durable occurrence. | [src](../../../core/services/routine_inbox_adapter.py#L388) |
| function | `wake_gate` | `(authority)` | — | [src](../../../core/services/routine_inbox_adapter.py#L413) |
| function | `_claim_fields` | `(post)` | — | [src](../../../core/services/routine_inbox_adapter.py#L428) |
| function | `_lease_holder` | `(token, epoch, ver, admitted)` | — | [src](../../../core/services/routine_inbox_adapter.py#L441) |
| function | `_receipt_digest` | `(token, epoch, ver, admitted, event)` | — | [src](../../../core/services/routine_inbox_adapter.py#L445) |
| function | `_parse_lease_holder` | `(holder)` | — | [src](../../../core/services/routine_inbox_adapter.py#L450) |
| function | `_project_event` | `(owner_id, routine_id, run_id, event_type, *, event_id=…)` | — | [src](../../../core/services/routine_inbox_adapter.py#L459) |
| function | `_handle_accepted` | `(expected, fields)` | — | [src](../../../core/services/routine_inbox_adapter.py#L478) |
| function | `_handle_terminal` | `(post, expected, fields)` | — | [src](../../../core/services/routine_inbox_adapter.py#L534) |
| function | `prepare_execution` | `(post)` | Decrypt & build execution prompt at effect time after live authority recheck. | [src](../../../core/services/routine_inbox_adapter.py#L585) |
| function | `build_execution_prompt` | `(post)` | — | [src](../../../core/services/routine_inbox_adapter.py#L625) |
| function | `reconcile_visible_terminal` | `(run_row, *, visible_status)` | Reconcile a definite terminal visible run via canonical settlement + lifecycle APIs. | [src](../../../core/services/routine_inbox_adapter.py#L630) |
| function | `source_event` | `(post, event)` | — | [src](../../../core/services/routine_inbox_adapter.py#L689) |

## `core/services/routine_mutation_generation.py`
_SQLite generation evidence for future approval-bound Routine mutations._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_normal` | `(sql)` | — | [src](../../../core/services/routine_mutation_generation.py#L31) |
| function | `verify` | `(conn)` | — | [src](../../../core/services/routine_mutation_generation.py#L35) |
| function | `install` | `()` | Install exactly once; a damaged existing barrier must never be repaired silently. | [src](../../../core/services/routine_mutation_generation.py#L42) |
| function | `current` | `(conn, routine_id)` | Read inside the caller's write transaction; validate barrier every time. | [src](../../../core/services/routine_mutation_generation.py#L61) |

## `core/services/routine_pause_authority_epoch.py`
_Durable session authority epoch for the opt-in pause/source pilots._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `migrate_late_triggers` | `(conn)` | Atomically replace known duplicate epoch triggers, preserving ticket cleanup. | [src](../../../core/services/routine_pause_authority_epoch.py#L37) |
| function | `_install_triggers` | `(conn, marker, triggers)` | — | [src](../../../core/services/routine_pause_authority_epoch.py#L56) |
| function | `_verify_triggers` | `(conn, marker, triggers)` | — | [src](../../../core/services/routine_pause_authority_epoch.py#L70) |
| function | `install_shared` | `(conn)` | — | [src](../../../core/services/routine_pause_authority_epoch.py#L80) |
| function | `install` | `(conn)` | — | [src](../../../core/services/routine_pause_authority_epoch.py#L97) |
| function | `verify_shared` | `(conn)` | — | [src](../../../core/services/routine_pause_authority_epoch.py#L102) |
| function | `verify` | `(conn)` | — | [src](../../../core/services/routine_pause_authority_epoch.py#L110) |
| function | `current` | `(conn, session_id)` | — | [src](../../../core/services/routine_pause_authority_epoch.py#L117) |

