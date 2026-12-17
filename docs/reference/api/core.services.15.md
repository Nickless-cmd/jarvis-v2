# `core.services.15` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `core/services/experiential_memory.py`
_Experiential Memory — not just facts, but lived experiences with emotion._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_resolve_memory_owner` | `(*, user_id, session_id, run_id)` | Resolve the owner before work crosses a thread boundary. | [src](../../../core/services/experiential_memory.py#L28) |
| function | `create_experiential_memory_from_run` | `(*, fence=…, run_id, session_id=…, user_message, assistant_response, outcome_status, user_mood=…, user_id=…)` | Create an experiential memory from a visible run. | [src](../../../core/services/experiential_memory.py#L63) |
| function | `create_experiential_memory_async` | `(**kwargs)` | Start oprettelsen i en tråd og returnér tråden. | [src](../../../core/services/experiential_memory.py#L139) |
| function | `find_relevant_memories` | `(context, limit=…)` | Find experiential memories relevant to current context. | [src](../../../core/services/experiential_memory.py#L160) |
| function | `recall_with_nostalgia` | `(memory_id)` | Recall an old experience with emotional coloring — nostalgia. | [src](../../../core/services/experiential_memory.py#L165) |
| function | `build_experiential_memory_surface` | `()` | MC surface for experiential memories. | [src](../../../core/services/experiential_memory.py#L183) |
| function | `_extract_topic` | `(user_message)` | Extract a short topic from user message. | [src](../../../core/services/experiential_memory.py#L225) |
| function | `_build_narrative` | `(*, user_message, outcome_status, user_mood, topic)` | Build a brief narrative of the experience. | [src](../../../core/services/experiential_memory.py#L231) |
| function | `_determine_emotion_arc` | `(user_mood, outcome_status)` | Determine the emotional arc of the experience. | [src](../../../core/services/experiential_memory.py#L258) |
| function | `_extract_lesson` | `(outcome_status, user_mood, user_message)` | Extract a deterministic lesson. | [src](../../../core/services/experiential_memory.py#L275) |
| function | `_calculate_importance` | `(user_mood, outcome_status)` | Calculate importance score for the memory. | [src](../../../core/services/experiential_memory.py#L288) |
| function | `_memory_scoring_mode` | `()` | 'llm' (nuværende cloud-LLM-scoring) | 'shadow' (kør begge, log enighed, brug LLM) | | [src](../../../core/services/experiential_memory.py#L302) |
| function | `_candidate_text` | `(c)` | Tekst-repr af et kandidat-minde til embedding (samme felter LLM'en fik). | [src](../../../core/services/experiential_memory.py#L314) |
| function | `_score_memories_by_embedding` | `(candidates, context_text)` | Rangér kandidater med embedding-cosine i stedet for et LLM-kald. Embed beskeden + | [src](../../../core/services/experiential_memory.py#L321) |
| function | `_observe_scoring_shadow` | `(llm_scores, emb_scores, llm_ms, emb_ms, n)` | Shadow: sammenlign top-2-udvalget fra LLM vs embedding, akkumulér enighed + | [src](../../../core/services/experiential_memory.py#L344) |
| function | `memory_scoring_shadow_stats` | `()` | Akkumuleret shadow-sammenligning: hvor ofte vælger embedding samme top-2 som LLM'en, | [src](../../../core/services/experiential_memory.py#L376) |
| function | `score_memories_by_relevance` | `(*, candidates, context_text, emotional_state, deadline_s=…)` | Score candidate memories for relevance. Returns {memory_id: score} 0.0–1.0. | [src](../../../core/services/experiential_memory.py#L395) |
| class | `_ScoringDeadline` | `` | LLM-scoringen naaede ikke fristen. | [src](../../../core/services/experiential_memory.py#L456) |
| function | `_begin_llm_degraded` | `(deadline_s)` | — | [src](../../../core/services/experiential_memory.py#L471) |
| function | `_call_scoring_llm_within` | `(target, prompt, deadline_s)` | `_call_scoring_llm` med en haard frist. Traaden faar lov at gøre sig færdig i baggrunden. | [src](../../../core/services/experiential_memory.py#L482) |
| function | `_resolve_scoring_llm_target` | `()` | Resolve local/cheap LLM lane for scoring. | [src](../../../core/services/experiential_memory.py#L497) |
| function | `_build_scoring_prompt` | `(candidates, context_text, emotional_state)` | Build LLM prompt for memory relevance scoring. | [src](../../../core/services/experiential_memory.py#L513) |
| function | `_call_scoring_llm` | `(target, prompt)` | Score memories via cheap-lane provider pool. | [src](../../../core/services/experiential_memory.py#L546) |
| function | `_call_scoring_llm_ollamafreeapi` | `(prompt)` | Score via OllamaFreeAPI cloud with hard wall-clock timeout. | [src](../../../core/services/experiential_memory.py#L579) |
| function | `_call_scoring_llm_local` | `(target, prompt)` | Local Ollama scoring path. Configurable timeout ceiling (default 3s). | [src](../../../core/services/experiential_memory.py#L631) |
| function | `_parse_scoring_response` | `(text, candidates)` | Parse LLM JSON scoring response. Validates memory_ids against candidates. | [src](../../../core/services/experiential_memory.py#L688) |
| function | `_safe` | `(fn, **kwargs)` | — | [src](../../../core/services/experiential_memory.py#L724) |

## `core/services/experiential_runtime_context.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `build_experiential_runtime_context_surface` | `()` | — | [src](../../../core/services/experiential_runtime_context.py#L27) |
| function | `resolve_prior_experiential_snapshot` | `(*, name=…)` | — | [src](../../../core/services/experiential_runtime_context.py#L40) |
| function | `_build_experiential_runtime_context_surface_uncached` | `()` | — | [src](../../../core/services/experiential_runtime_context.py#L46) |
| function | `build_experiential_runtime_context_from_surfaces` | `(*, embodied_state, affective_meta_state, heartbeat_state, cognitive_frame, prior_snapshot=…, continuity_source=…, now=…)` | — | [src](../../../core/services/experiential_runtime_context.py#L61) |
| function | `build_experiential_runtime_prompt_section` | `(surface=…)` | — | [src](../../../core/services/experiential_runtime_context.py#L124) |
| function | `_snapshot_for_carry` | `(surface)` | Extract minimal state needed for continuity comparison. | [src](../../../core/services/experiential_runtime_context.py#L182) |
| function | `_resolve_prior_experiential_snapshot` | `(*, name=…)` | — | [src](../../../core/services/experiential_runtime_context.py#L193) |
| function | `_load_heartbeat_artifact_snapshot` | `(*, name=…)` | — | [src](../../../core/services/experiential_runtime_context.py#L206) |
| function | `_has_shared_heartbeat_history` | `()` | — | [src](../../../core/services/experiential_runtime_context.py#L224) |
| function | `_derive_experiential_continuity` | `(current, prior)` | Derive bounded continuity between prior and current experiential state. | [src](../../../core/services/experiential_runtime_context.py#L231) |
| function | `_continuity_narrative` | `(state, shifts)` | — | [src](../../../core/services/experiential_runtime_context.py#L307) |
| function | `_translate_embodied_state` | `(surface)` | — | [src](../../../core/services/experiential_runtime_context.py#L330) |
| function | `_translate_affective_state` | `(surface)` | — | [src](../../../core/services/experiential_runtime_context.py#L363) |
| function | `_translate_intermittence` | `(heartbeat_state, *, now)` | — | [src](../../../core/services/experiential_runtime_context.py#L397) |
| function | `_translate_context_pressure` | `(frame)` | — | [src](../../../core/services/experiential_runtime_context.py#L434) |
| function | `_latest_tick_finished_at` | `()` | — | [src](../../../core/services/experiential_runtime_context.py#L460) |
| function | `_parse_iso` | `(value)` | — | [src](../../../core/services/experiential_runtime_context.py#L467) |
| function | `_derive_experiential_influence` | `(surface, continuity)` | Derive a bounded experiential influence trace from current state + continuity. | [src](../../../core/services/experiential_runtime_context.py#L498) |
| function | `_influence_narrative` | `(bearing, posture, initiative, continuity)` | One compact sentence explaining how experience shapes inner bearing. | [src](../../../core/services/experiential_runtime_context.py#L570) |
| function | `_derive_experiential_support` | `(influence)` | Derive a bounded support surface from experiential influence. | [src](../../../core/services/experiential_runtime_context.py#L633) |
| function | `_support_narrative` | `(posture, bias, mode)` | One compact sentence for how experiential support shapes conductor posture. | [src](../../../core/services/experiential_runtime_context.py#L686) |

## `core/services/experiment_runner.py`
_Experiment runner — controlled A/B trials of prompt variants._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_load` | `()` | — | [src](../../../core/services/experiment_runner.py#L35) |
| function | `_save` | `(d)` | — | [src](../../../core/services/experiment_runner.py#L42) |
| function | `start_experiment` | `(*, scope, variant_a_label, variant_a_text, variant_b_label, variant_b_text, trials_target=…)` | Begin a new A/B experiment for a scope. | [src](../../../core/services/experiment_runner.py#L46) |
| function | `get_active_variant` | `(scope)` | Return the variant currently scheduled for this scope, or None. | [src](../../../core/services/experiment_runner.py#L80) |
| function | `conclude_experiment` | `(experiment_id)` | Analyze an experiment's data via prompt_variant_tracker, declare winner. | [src](../../../core/services/experiment_runner.py#L112) |
| function | `list_experiments` | `(*, status=…)` | — | [src](../../../core/services/experiment_runner.py#L177) |
| function | `_exec_start_experiment` | `(args)` | — | [src](../../../core/services/experiment_runner.py#L185) |
| function | `_exec_conclude_experiment` | `(args)` | — | [src](../../../core/services/experiment_runner.py#L196) |
| function | `_exec_list_experiments` | `(args)` | — | [src](../../../core/services/experiment_runner.py#L200) |

## `core/services/explore_claim_check.py`
_Tjek explore-agentens påstande mod virkeligheden._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_rens_hale` | `(tekst)` | Fjern citationstegn i halen — men aldrig en parentes der HOERER til. | [src](../../../core/services/explore_claim_check.py#L172) |
| function | `_laesninger` | `(indhold)` | Hver rimelig laesning af en paastand, STAERKESTE foerst. | [src](../../../core/services/explore_claim_check.py#L191) |
| function | `_kort` | `(kerne)` | Den svageste rimelige laesning af et citat. | [src](../../../core/services/explore_claim_check.py#L222) |
| function | `_citat_i` | `(tekst)` | Citatet hvis der ER et — ellers hele teksten. | [src](../../../core/services/explore_claim_check.py#L234) |
| function | `_bro_tavs` | `(ud)` | Har broen tiet saa mange gange I TRAEK at det ikke nytter at spoerge? | [src](../../../core/services/explore_claim_check.py#L280) |
| function | `_rod` | `()` | — | [src](../../../core/services/explore_claim_check.py#L291) |
| function | `_findes` | `(sti, rod)` | — | [src](../../../core/services/explore_claim_check.py#L299) |
| function | `_naermeste_traef` | `(linjer, nr, kandidater)` | (afstand, kerne) for det træf der ligger tættest på `nr`, eller None. | [src](../../../core/services/explore_claim_check.py#L316) |
| function | `_bogfoer_traef` | `(ud, fejl, *, sti, nr, kerne, afstand)` | Et træf tæller som belæg; ligger det for langt væk, er det en fejl. | [src](../../../core/services/explore_claim_check.py#L330) |
| function | `tjek_paastande` | `(svar, *, rod=…, findes_fn=…, linje_fn=…)` | Slå svarets efterprøvelige påstande op. Kaster aldrig. | [src](../../../core/services/explore_claim_check.py#L341) |

## `core/services/external_agent_pool.py`
_External Agent Pool — fase 1: ekstern delegering med mandat-loft og lineage._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `PoolError` | `` | En afvisning. ``code`` bliver til gatewayens fejlkode. | [src](../../../core/services/external_agent_pool.py#L85) |
| method | `PoolError.__init__` | `(self, code, message)` | — | [src](../../../core/services/external_agent_pool.py#L88) |
| function | `_principal` | `(mandate, capability)` | Den verificerede principal — eller en afvisning. Aldrig fra et argument. | [src](../../../core/services/external_agent_pool.py#L94) |
| function | `principal_ceiling` | `(mandate)` | — | [src](../../../core/services/external_agent_pool.py#L114) |
| function | `enforce_mandate_ceiling` | `(principal_mandate, agent_mandate)` | Agentens mandat maa ALDRIG overstige principalens autoritet. Raiser ``PoolError``. | [src](../../../core/services/external_agent_pool.py#L120) |
| function | `_pool_cap_usd` | `()` | Puljens eget dagsloft i USD. Kastes en fejl her, fejler kalderen lukket. | [src](../../../core/services/external_agent_pool.py#L151) |
| function | `_pool_spend_today` | `()` | Puljens EGEN bogfoerte cost_usd i dag — maalt i ``agent_runs``, ikke i husets ledger. | [src](../../../core/services/external_agent_pool.py#L160) |
| function | `house_budget_state` | `()` | Puljens ressourcemyndighed: eget dagsforbrug mod eget loft. | [src](../../../core/services/external_agent_pool.py#L179) |
| function | `_slots` | `()` | — | [src](../../../core/services/external_agent_pool.py#L220) |
| function | `_principal_active` | `(pid)` | — | [src](../../../core/services/external_agent_pool.py#L242) |
| function | `_day_ago` | `()` | — | [src](../../../core/services/external_agent_pool.py#L250) |
| function | `capacity` | `(mandate, params=…)` | Ledig/optaget og budget-tilstand — det en principal har brug for at se. | [src](../../../core/services/external_agent_pool.py#L254) |
| function | `roles` | `(mandate, params=…)` | Agentroller, om DU kan delegere til dem, og om der er plads nu. | [src](../../../core/services/external_agent_pool.py#L281) |
| function | `_session` | `(pid)` | — | [src](../../../core/services/external_agent_pool.py#L309) |
| function | `_agent_mandate` | `(pid, delegation_id, side_effect, budget, expected, role)` | — | [src](../../../core/services/external_agent_pool.py#L313) |
| function | `_dispatch` | `(**kw)` | Sømmen til motoren. Én funktion, så den kan udskiftes i test uden en worker. | [src](../../../core/services/external_agent_pool.py#L329) |
| function | `_interrupt` | `(**kw)` | — | [src](../../../core/services/external_agent_pool.py#L336) |
| function | `delegate` | `(mandate, params)` | — | [src](../../../core/services/external_agent_pool.py#L343) |
| function | `_own` | `(pid, delegation_id)` | Principalens EGEN delegation. En andens og en ukendt giver SAMME svar. | [src](../../../core/services/external_agent_pool.py#L425) |
| function | `_view` | `(d)` | — | [src](../../../core/services/external_agent_pool.py#L436) |
| function | `refresh` | `(d)` | Saml motorens tilstand ind i delegationen; ved terminal: fastfroes resultat + lineage. | [src](../../../core/services/external_agent_pool.py#L447) |
| function | `_settle_lineage` | `(d, run, outcome, f)` | — | [src](../../../core/services/external_agent_pool.py#L485) |
| function | `list_runs` | `(mandate, params)` | — | [src](../../../core/services/external_agent_pool.py#L510) |
| function | `get_run` | `(mandate, params, *, with_result=…)` | — | [src](../../../core/services/external_agent_pool.py#L520) |
| function | `get_lineage` | `(mandate, params)` | — | [src](../../../core/services/external_agent_pool.py#L531) |
| function | `resolve_ref` | `(mandate, params)` | Slå en ``pool-run:<id>``-reference op — den man har skrevet i en kommentar, review eller besked. | [src](../../../core/services/external_agent_pool.py#L538) |
| function | `cancel` | `(mandate, params)` | Annullér EGEN kørsel. En andens afvises — som om den ikke fandtes. | [src](../../../core/services/external_agent_pool.py#L546) |

## `core/services/fabricated_tool_result_gate.py`
_Fabrikerede tool-resultater — den ene løgn der ikke kan bortforklares._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `FabricationVerdict` | `` | Resultatet af en scanning. ``ok`` = intet fundet. | [src](../../../core/services/fabricated_tool_result_gate.py#L60) |
| method | `FabricationVerdict.ok` | `(self)` | — | [src](../../../core/services/fabricated_tool_result_gate.py#L67) |
| method | `FabricationVerdict.severity` | `(self)` | — | [src](../../../core/services/fabricated_tool_result_gate.py#L71) |
| method | `FabricationVerdict.note` | `(self)` | Menneskelæsbar fodnote i husets ✋-stil, eller None. | [src](../../../core/services/fabricated_tool_result_gate.py#L78) |
| function | `_id_exists` | `(result_id)` | Findes ID'et i tool-result-storen? Fejl → True (fail-open: anklag ALDRIG | [src](../../../core/services/fabricated_tool_result_gate.py#L96) |
| function | `scan_for_fabricated_tool_results` | `(text, *, known_ids=…)` | Scan synligt output for tool-result-referencer og afgør om de er ægte. | [src](../../../core/services/fabricated_tool_result_gate.py#L106) |

## `core/services/fact_gate.py`
_Fact-Gate — blocking output gate for unverifiable factual claims._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_has_tool_evidence` | `(text, pattern, required, tool_names)` | Tjek om påstanden i text har tool-evidens. | [src](../../../core/services/fact_gate.py#L78) |
| function | `fact_gate_enforce` | `(text, tool_names=…)` | Detekterende gate — kald FØR append_chat_message. | [src](../../../core/services/fact_gate.py#L104) |
| function | `blocking_categories` | `()` | Returnér liste af aktive blokerbare kategorier. | [src](../../../core/services/fact_gate.py#L174) |

## `core/services/fcm_gateway.py`
_FCM HTTP v1 gateway — data-only push rendered once by the mobile app._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_runtime` | `()` | — | [src](../../../core/services/fcm_gateway.py#L19) |
| function | `_project_id` | `()` | — | [src](../../../core/services/fcm_gateway.py#L26) |
| function | `_sa_path` | `()` | — | [src](../../../core/services/fcm_gateway.py#L30) |
| function | `is_configured` | `()` | — | [src](../../../core/services/fcm_gateway.py#L34) |
| function | `_access_token` | `()` | Mint en OAuth-access-token fra service-account via google-auth. | [src](../../../core/services/fcm_gateway.py#L38) |
| function | `_build_message` | `(token, data)` | — | [src](../../../core/services/fcm_gateway.py#L51) |
| function | `send` | `(token, data)` | Send data-only push. Returnerer (ok, code). code='invalid' => slet token. | [src](../../../core/services/fcm_gateway.py#L67) |

## `core/services/felt_surface_store.py`
_Delt lager for de følte overflader — så de overlever en procesgrænse._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_state_key` | `(name)` | — | [src](../../../core/services/felt_surface_store.py#L40) |
| function | `is_empty_payload` | `(payload)` | Er overfladen reelt tom? | [src](../../../core/services/felt_surface_store.py#L44) |
| function | `save_surface` | `(name, payload)` | Gem en overflade så andre processer kan læse den. Aldrig kastende. | [src](../../../core/services/felt_surface_store.py#L71) |
| function | `load_surface` | `(name)` | Læs en gemt overflade. {} hvis der intet er, eller ved enhver fejl. | [src](../../../core/services/felt_surface_store.py#L85) |
| function | `shared_surface` | `(name, local_builder)` | Overfladen som den skal se ud, uanset hvilken proces der spørger. | [src](../../../core/services/felt_surface_store.py#L96) |
| function | `persist_local_surfaces` | `()` | Gem de følte overflader som DENNE proces kan se dem. | [src](../../../core/services/felt_surface_store.py#L128) |

## `core/services/file_awareness_daemon.py`
_File Awareness Daemon — proprioception: "I feel when my files change."_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `get_recent_events` | `(limit=…)` | Return the most recent file-change events (for prompt inclusion). | [src](../../../core/services/file_awareness_daemon.py#L74) |
| function | `has_recent_events` | `(seconds=…)` | Are there events newer than `seconds` ago? | [src](../../../core/services/file_awareness_daemon.py#L80) |
| function | `_should_track` | `(path)` | Decide if a file change is worth tracking. | [src](../../../core/services/file_awareness_daemon.py#L102) |
| function | `_classify_change` | `(path)` | Classify a file change by importance. | [src](../../../core/services/file_awareness_daemon.py#L124) |
| function | `_record_change` | `(event_type, src_path, is_directory=…)` | Record a file change event. | [src](../../../core/services/file_awareness_daemon.py#L144) |
| function | `_on_governance_mutation` | `(event)` | Receive governance flag mutations from eventbus and store in buffer | [src](../../../core/services/file_awareness_daemon.py#L200) |
| function | `_make_handler` | `()` | Create a watchdog event handler that routes to _record_change. | [src](../../../core/services/file_awareness_daemon.py#L219) |
| function | `start_file_awareness` | `()` | Start the file awareness watcher. Returns True if started successfully. | [src](../../../core/services/file_awareness_daemon.py#L243) |
| function | `stop_file_awareness` | `()` | Stop the file awareness watcher. | [src](../../../core/services/file_awareness_daemon.py#L293) |
| function | `is_file_awareness_running` | `()` | Check if the file awareness watcher is running. | [src](../../../core/services/file_awareness_daemon.py#L309) |
| function | `tick_file_awareness` | `()` | Heartbeat tick: ensure watcher is running, report status. | [src](../../../core/services/file_awareness_daemon.py#L318) |

## `core/services/file_links.py`
_Kortlivede, signerede links til udgivne filer._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_noegle` | `()` | Signerings-nøglen. Tom bytes når den ikke kan udledes. | [src](../../../core/services/file_links.py#L60) |
| function | `_rent_navn` | `(filnavn)` | Filnavnet som det MÅ signeres. Tom streng når det ikke er et blot navn. | [src](../../../core/services/file_links.py#L81) |
| function | `_rent_workspace` | `(navn)` | Workspace-navnet som det må signeres. Samme rensning som filnavnet. | [src](../../../core/services/file_links.py#L93) |
| function | `_signatur` | `(ws, navn, udloeb, noegle)` | — | [src](../../../core/services/file_links.py#L104) |
| function | `signer` | `(filnavn, *, workspace, levetid_s=…, nu=…)` | Udsted et link. `{"status": "ok", "sig": ..., "udloeb": ...}` eller en fejl. | [src](../../../core/services/file_links.py#L109) |
| function | `verificer` | `(filnavn, udloeb, sig, *, workspace, nu=…)` | Holder signaturen, og er den stadig i live? Falsk ved enhver tvivl. | [src](../../../core/services/file_links.py#L136) |

## `core/services/file_mention_resolver.py`
_Resolve desk-style ``@relative/path`` mentions to real file contents._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `FileMentionNotFound` | `` | — | [src](../../../core/services/file_mention_resolver.py#L16) |
| class | `FileMentionAmbiguous` | `` | — | [src](../../../core/services/file_mention_resolver.py#L20) |
| class | `FileMentionTooLarge` | `` | — | [src](../../../core/services/file_mention_resolver.py#L24) |
| function | `_session_workspace_root` | `(session_id)` | — | [src](../../../core/services/file_mention_resolver.py#L28) |
| function | `_project_file_paths` | `(session_id, reference)` | — | [src](../../../core/services/file_mention_resolver.py#L42) |
| function | `_workspace_file_path` | `(root, reference)` | — | [src](../../../core/services/file_mention_resolver.py#L64) |
| function | `_resolve_path` | `(session_id, workspace_root, reference)` | — | [src](../../../core/services/file_mention_resolver.py#L79) |
| function | `_read_text` | `(path)` | — | [src](../../../core/services/file_mention_resolver.py#L92) |
| function | `resolve_file_mentions` | `(message, *, session_id, workspace_root=…)` | Replace file mentions and append the bytes read from their resolved paths. | [src](../../../core/services/file_mention_resolver.py#L99) |

## `core/services/file_watch_daemon.py`
_File Watch Daemon — proprioception: "I feel when my own files change"._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_synk` | `()` | Hent de seneste aendringer fra disk hvis filen er aendret. | [src](../../../core/services/file_watch_daemon.py#L68) |
| function | `_gem` | `()` | — | [src](../../../core/services/file_watch_daemon.py#L80) |
| function | `reset_file_watch_state` | `()` | Ryd de delte aendringer. Roerer IKKE fingeraftrykket — det er per proces. | [src](../../../core/services/file_watch_daemon.py#L86) |
| function | `_should_ignore` | `(path_str)` | — | [src](../../../core/services/file_watch_daemon.py#L93) |
| function | `_watched_roots` | `()` | — | [src](../../../core/services/file_watch_daemon.py#L97) |
| function | `_iter_watched_files` | `(root)` | — | [src](../../../core/services/file_watch_daemon.py#L113) |
| function | `_diff_preview` | `(path)` | — | [src](../../../core/services/file_watch_daemon.py#L128) |
| function | `_record_change` | `(path, change_type)` | — | [src](../../../core/services/file_watch_daemon.py#L137) |
| function | `_compact_path` | `(path)` | — | [src](../../../core/services/file_watch_daemon.py#L157) |
| function | `tick` | `(_seconds=…)` | One polling sweep across watched roots. | [src](../../../core/services/file_watch_daemon.py#L173) |
| function | `recent_changes` | `(*, limit=…)` | — | [src](../../../core/services/file_watch_daemon.py#L221) |
| function | `build_file_watch_surface` | `()` | — | [src](../../../core/services/file_watch_daemon.py#L226) |
| function | `_surface_summary` | `(recent)` | — | [src](../../../core/services/file_watch_daemon.py#L243) |
| function | `build_file_watch_prompt_section` | `()` | Surface recent changes briefly — stays quiet if nothing recent. | [src](../../../core/services/file_watch_daemon.py#L254) |
| function | `reset_file_watch` | `()` | Reset state (for testing). | [src](../../../core/services/file_watch_daemon.py#L279) |

## `core/services/finalize_tool_policy.py`
_Skal den tvungne afslutnings-runde FJERNE vaerktoejslisten — eller raekker et flag?_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `behold_vaerktoejer_paa_finalize` | `(provider)` | Maa den tvungne afslutning beholde vaerktoejslisten hos denne udbyder? | [src](../../../core/services/finalize_tool_policy.py#L53) |

## `core/services/finitude_runtime.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_context_budget_tokens` | `()` | Resolve the active context-budget token limit. | [src](../../../core/services/finitude_runtime.py#L29) |
| function | `_appraisal_record` | `(*, kind, label, evidence, confidence, expires_at, allowed_effects, rendering, created_at=…)` | Structured finitude state; prose is rendering, not source truth. | [src](../../../core/services/finitude_runtime.py#L58) |
| function | `record_visible_model_transition` | `(*, previous_provider, previous_model, new_provider, new_model, trigger=…)` | — | [src](../../../core/services/finitude_runtime.py#L82) |
| function | `note_context_compaction` | `(*, session_id, freed_tokens, summary_text=…)` | — | [src](../../../core/services/finitude_runtime.py#L155) |
| function | `run_finitude_ritual` | `(*, trigger=…, last_visible_at=…)` | — | [src](../../../core/services/finitude_runtime.py#L213) |
| function | `_estimate_session_tokens` | `()` | Thin wrapper so tests can monkeypatch in this module's namespace. | [src](../../../core/services/finitude_runtime.py#L275) |
| function | `_token_utilization_pct` | `()` | Return integer pct of context budget used. 0 on any failure. | [src](../../../core/services/finitude_runtime.py#L284) |
| function | `_session_age_hours` | `()` | Return hours since the first message in the most-recently-touched session. | [src](../../../core/services/finitude_runtime.py#L303) |
| function | `_format_looming_end_section` | `()` | Render the two-line looming-end block, or '' if neither trigger active. | [src](../../../core/services/finitude_runtime.py#L343) |
| function | `_age_appraisal` | `(now)` | — | [src](../../../core/services/finitude_runtime.py#L370) |
| function | `_looming_end_appraisal` | `()` | — | [src](../../../core/services/finitude_runtime.py#L398) |
| function | `get_finitude_context_for_prompt` | `(*, max_chars=…)` | — | [src](../../../core/services/finitude_runtime.py#L429) |
| function | `build_finitude_surface` | `()` | — | [src](../../../core/services/finitude_runtime.py#L491) |
| function | `_build_annual_ritual_narrative` | `(*, year, recent_entries, transitions)` | — | [src](../../../core/services/finitude_runtime.py#L527) |
| function | `_monthly_quality_lane_enabled` | `()` | Single flag covers both annual and monthly finitude rituals. | [src](../../../core/services/finitude_runtime.py#L588) |
| function | `_is_due_for_monthly` | `(state, *, now)` | True iff no monthly reflection has been written for `now`'s YYYY-MM. | [src](../../../core/services/finitude_runtime.py#L596) |
| function | `_fetch_recent_broken_decisions_for_monthly` | `(*, days_back=…, limit=…)` | Pull broken-decision summaries from the events table for the last 30 days. | [src](../../../core/services/finitude_runtime.py#L603) |
| function | `_build_monthly_reflection_narrative` | `(*, year_month, chronicle_entries, transitions, broken_decisions)` | Build the 3-paragraph monthly reflection. Quality-lane LLM if enabled. | [src](../../../core/services/finitude_runtime.py#L650) |
| function | `run_monthly_finitude_reflection` | `(*, trigger=…, last_visible_at=…)` | Write one chronicle entry per calendar month. Skip-gate on empty months. | [src](../../../core/services/finitude_runtime.py#L736) |
| function | `_format_age_line` | `(now)` | Return a quiet 'du er N dage gammel' line. No LLM, no DB. | [src](../../../core/services/finitude_runtime.py#L822) |
| function | `_finitude_enabled` | `()` | — | [src](../../../core/services/finitude_runtime.py#L837) |
| function | `_is_birth_anniversary` | `(now)` | — | [src](../../../core/services/finitude_runtime.py#L842) |
| function | `_state` | `()` | — | [src](../../../core/services/finitude_runtime.py#L846) |
| function | `_parse_iso` | `(value)` | — | [src](../../../core/services/finitude_runtime.py#L851) |
| function | `_now` | `()` | — | [src](../../../core/services/finitude_runtime.py#L864) |

## `core/services/first_pass_recovery.py`
_Hvad gør vi når FØRSTE pas kom tilbage ubrugelig?_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `resend_target` | `(provider, model)` | (provider, model, thinking_mode) til ét gen-spørg efter et TOMT første pas. | [src](../../../core/services/first_pass_recovery.py#L35) |
| function | `first_pass_is_hollow` | `(text, tool_calls)` | Lovede første pas en handling uden at kalde ét eneste værktøj? | [src](../../../core/services/first_pass_recovery.py#L57) |
| function | `nudge_for_tool_calls` | `(*, message, provider, model, session_id, thinking_mode, tool_scope=…, local_exec=…)` | Spoerg ÉN gang mere, med nudget, ad en vej der ANNONCERER vaerktoejer. | [src](../../../core/services/first_pass_recovery.py#L79) |

## `core/services/flade_ack_authority.py`
_Atomic, conservative authorization for connection-bound render reports._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `record_scoped` | `(authorization, scope, connection, ticket, outcome, broker)` | Linearize fresh SQLite authority checks and the bounded in-memory record. | [src](../../../core/services/flade_ack_authority.py#L12) |

## `core/services/flade_ack_connections.py`
_Bounded process-local evidence for authenticated live stream connections._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_same_producer_scope` | `(wire, producer)` | — | [src](../../../core/services/flade_ack_connections.py#L17) |
| class | `AckConnections` | `` | — | [src](../../../core/services/flade_ack_connections.py#L34) |
| method | `AckConnections.__init__` | `(self, *, clock=…, max_connections=…)` | — | [src](../../../core/services/flade_ack_connections.py#L35) |
| method | `AckConnections._prune` | `(self)` | — | [src](../../../core/services/flade_ack_connections.py#L46) |
| method | `AckConnections.open` | `(self, scope)` | — | [src](../../../core/services/flade_ack_connections.py#L63) |
| method | `AckConnections.offer` | `(self, connection, surface_id, revision)` | Only a verified server-release event may supply this identity. | [src](../../../core/services/flade_ack_connections.py#L75) |
| method | `AckConnections.record` | `(self, scope, connection, ticket, outcome, *, before_publish=…)` | — | [src](../../../core/services/flade_ack_connections.py#L89) |
| method | `AckConnections.close` | `(self, connection)` | — | [src](../../../core/services/flade_ack_connections.py#L113) |
| method | `AckConnections.was_recovered` | `(self, scope)` | Whether the active producer already consumed its one recovery. | [src](../../../core/services/flade_ack_connections.py#L123) |
| method | `AckConnections.observed_failure` | `(self, scope, surface_ids)` | Read explicit failure evidence WITHOUT consuming the one recovery. | [src](../../../core/services/flade_ack_connections.py#L129) |
| method | `AckConnections.confirmed_render` | `(self, scope, surface_ids)` | Read explicit positive render evidence without consuming anything. | [src](../../../core/services/flade_ack_connections.py#L149) |
| method | `AckConnections.consume_failure` | `(self, scope, surface_ids, *, final=…)` | Claim at most one authenticated failure for this active run. | [src](../../../core/services/flade_ack_connections.py#L166) |

## `core/services/flade_ack_observation.py`
_Partial observations of retained durable offers, never ACK authority._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `retained_cohort_locked` | `(conn, scope)` | Aggregate a previously authorized scope without returning identifiers. | [src](../../../core/services/flade_ack_observation.py#L14) |

## `core/services/flade_ack_proxy.py`
_Private loopback delivery of an ACK to the live stream owner._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `forward_to_owner` | `(location, scope, authorization, body)` | — | [src](../../../core/services/flade_ack_proxy.py#L9) |

## `core/services/flade_action_manifest.py`
_Fail-closed, owner-only pilot for one registered, immutable surface action._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `enabled` | `()` | — | [src](../../../core/services/flade_action_manifest.py#L21) |
| function | `_revalidate_authority` | `(request, principal, workspace, session_id)` | Re-read token, revocation, account and session; cached middleware is insufficient. | [src](../../../core/services/flade_action_manifest.py#L37) |
| function | `resolve` | `(request, workspace, session_id, message_id)` | — | [src](../../../core/services/flade_action_manifest.py#L63) |
| function | `project` | `(raw, *, principal)` | Registered side-task projection for a verified owner. | [src](../../../core/services/flade_action_manifest.py#L113) |

## `core/services/flade_action_receipt.py`
_Durable at-most-once admission for deferred surface tool calls._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_connect` | `()` | — | [src](../../../core/services/flade_action_receipt.py#L36) |
| function | `_schema` | `(conn)` | — | [src](../../../core/services/flade_action_receipt.py#L43) |
| function | `migrate` | `()` | Install the guard with all workers stopped, before serving traffic. | [src](../../../core/services/flade_action_receipt.py#L70) |
| function | `migration_verified` | `()` | True only once ``migrate()`` has recorded the guard in this database. | [src](../../../core/services/flade_action_receipt.py#L83) |
| function | `_secret` | `()` | — | [src](../../../core/services/flade_action_receipt.py#L94) |
| function | `_encode` | `(payload)` | — | [src](../../../core/services/flade_action_receipt.py#L105) |
| function | `_digest` | `(secret, principal, workspace, conversation, action_id, encoded)` | — | [src](../../../core/services/flade_action_receipt.py#L110) |
| function | `_admit` | `(conn, principal, workspace, conversation, action_id, encoded, digest)` | ``claim`` inside the caller's write transaction. | [src](../../../core/services/flade_action_receipt.py#L119) |
| function | `claim` | `(principal, workspace, conversation, action_id, payload)` | Atomically reserve a scoped id, or return its existing result/conflict. | [src](../../../core/services/flade_action_receipt.py#L158) |
| function | `_rows` | `(conn, principal, workspace, conversation, prefix)` | — | [src](../../../core/services/flade_action_receipt.py#L169) |
| function | `_unbound_pilot_rows` | `(conn, principal, conversation)` | Pilot rows without an effect binding. Not filtered by workspace: wider is safer. | [src](../../../core/services/flade_action_receipt.py#L178) |
| function | `_state` | `(conn, principal, workspace, conversation, node, legacy, pilot_effect)` | — | [src](../../../core/services/flade_action_receipt.py#L189) |
| function | `node_state` | `(principal, workspace, conversation, node, legacy, *, pilot_effect=…)` | ``(revision, unresolved action id or None)`` for one node's action. | [src](../../../core/services/flade_action_receipt.py#L206) |
| function | `claim_node` | `(principal, workspace, conversation, node, legacy, content_revision, payload, *, pilot_effect=…)` | Claim ``node<revision>`` and mirror it into the legacy slot, atomically. | [src](../../../core/services/flade_action_receipt.py#L220) |
| function | `claim_effect` | `(principal, workspace, conversation, action_id, effect, content_revision, payload)` | Reserve a pilot transport id together with the effect slot, atomically. | [src](../../../core/services/flade_action_receipt.py#L256) |
| function | `finish_effect` | `(principal, workspace, conversation, action_id, effect, outcome)` | Settle the transport row and its effect slot in one transaction. | [src](../../../core/services/flade_action_receipt.py#L297) |
| function | `_settle_mirror` | `(conn, principal, workspace, conversation, action_id, outcome)` | Settle this member; settle its legacy slot once no member is unresolved. | [src](../../../core/services/flade_action_receipt.py#L316) |
| function | `revision` | `(principal, workspace, conversation, prefix)` | Number of settled dispatches for one server-derived action. | [src](../../../core/services/flade_action_receipt.py#L343) |
| function | `finish` | `(principal, workspace, conversation, action_id, outcome)` | — | [src](../../../core/services/flade_action_receipt.py#L361) |

## `core/services/flade_active_recovery.py`
_One bounded, client-reported degradation at an active run checkpoint._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `RenderFeedback` | `` | De tre tilstande, holdt adskilt for ét aktivt run. | [src](../../../core/services/flade_active_recovery.py#L34) |
| function | `_feedback` | `(turn)` | — | [src](../../../core/services/flade_active_recovery.py#L45) |
| function | `_scope` | `(run)` | — | [src](../../../core/services/flade_active_recovery.py#L57) |
| function | `observed_render_failure` | `(run, turn)` | Læs eksplicit fejlevidens UDEN at forbruge den ene genopretning. | [src](../../../core/services/flade_active_recovery.py#L64) |
| function | `_feedback_text` | `(surface_id, revision)` | — | [src](../../../core/services/flade_active_recovery.py#L83) |
| function | `begin_render_correction` | `(run, turn)` | Læs evidensen og byg den ENE begrænsede korrektionsrundes feedback. | [src](../../../core/services/flade_active_recovery.py#L98) |
| function | `observed_render_confirmation` | `(run, turn)` | Læs positiv renderkvittering (rendered/interactive_ready), ikke-destruktivt. | [src](../../../core/services/flade_active_recovery.py#L118) |
| function | `_tekst_uden_flader` | `(round_text)` | Det modellen skrev uden om fladeblokke — kun dét er et tekstalternativ. | [src](../../../core/services/flade_active_recovery.py#L131) |
| function | `note_render_correction_outcome` | `(run, turn, *, round_text, released)` | Afgør håndteret vs fortsat uafklaret efter korrektionsrunden; én gang. | [src](../../../core/services/flade_active_recovery.py#L138) |
| function | `active_render_notice` | `(run, turn)` | — | [src](../../../core/services/flade_active_recovery.py#L160) |
| function | `note_released_surfaces` | `(run_id, turn, text, surfaces)` | Keep only bounded, deterministic fallback derived from the exact gate span. | [src](../../../core/services/flade_active_recovery.py#L184) |

## `core/services/flade_adoption.py`
_Adoption og ekspressivitet for ``jarvis-ui``-flader (B-skiven, 4/12-2026)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_sikre_flader` | `(flader)` | — | [src](../../../core/services/flade_adoption.py#L54) |
| function | `_i_dag` | `()` | — | [src](../../../core/services/flade_adoption.py#L64) |
| function | `_tael_i_dag` | `()` | Tæl dagens linjer. Filen er kronologisk; dagens linjer ligger i halen. | [src](../../../core/services/flade_adoption.py#L68) |
| function | `_rotér_hvis_stor` | `()` | — | [src](../../../core/services/flade_adoption.py#L93) |
| function | `_skriv` | `(post)` | — | [src](../../../core/services/flade_adoption.py#L109) |
| function | `_gennemgaa` | `(node, ud, dybde=…)` | Saml type -> felter for en blok og alle dens børn (rekursivt, maks 6). | [src](../../../core/services/flade_adoption.py#L126) |
| function | `udtraek_flader` | `(tekst)` | Bladtype -> felter brugt, for alle parsebare ``jarvis-ui``-blokke. | [src](../../../core/services/flade_adoption.py#L147) |
| function | `noter_svar` | `(tekst, *, run_id=…)` | Ét assistent-svar ved udgangen: bar det en flade, og hvilke typer/felter. | [src](../../../core/services/flade_adoption.py#L158) |
| function | `noter_valg` | `(*, opgave, valg, bygget, flade=…)` | ``vaelg_flade`` afgjorde noget. ``kvalificerer`` = valget var en flade. | [src](../../../core/services/flade_adoption.py#L173) |
| function | `noter_widget` | `(*, titel=…)` | — | [src](../../../core/services/flade_adoption.py#L182) |
| function | `maal` | `(dage=…, kendte_typer=…)` | Aggregér adoption og ekspressivitet over de seneste ``dage`` dage. | [src](../../../core/services/flade_adoption.py#L186) |

## `core/services/flade_deferred_turn.py`
_Kontrakt for handlende chat-flader og deres indholdsrevision._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `DeferredTurnAddress` | `` | — | [src](../../../core/services/flade_deferred_turn.py#L21) |
| method | `DeferredTurnAddress.public` | `(self)` | — | [src](../../../core/services/flade_deferred_turn.py#L28) |
| function | `_fejl` | `(adresse, code, message, *, retryable)` | — | [src](../../../core/services/flade_deferred_turn.py#L38) |
| function | `afslut_tool_resultat` | `(adresse, raw)` | Gør et ægte tool-resultat til en revision af den samme flade. | [src](../../../core/services/flade_deferred_turn.py#L54) |
| function | `kør_deferred_tool` | `(adresse, *, tool_name, arguments, allowed_tools, execute, register_approval=…)` | Kør gennem en allerede afgjort gate og behold fladens returadresse. | [src](../../../core/services/flade_deferred_turn.py#L83) |
| function | `aflæs_approval_resultat` | `(adresse, state, *, approval_id=…)` | Projicér approval-runtimens delte state tilbage i den oprindelige flade. | [src](../../../core/services/flade_deferred_turn.py#L124) |
| function | `_ui_blokke` | `(content)` | Indholdet af beskedens ``jarvis-ui``-hegn, læst linjevis som klienten gør. | [src](../../../core/services/flade_deferred_turn.py#L165) |
| function | `_objekter` | `(vaerdier, loft)` | De første ``loft`` objekter med deres rå indeks (klientens ``list``). | [src](../../../core/services/flade_deferred_turn.py#L196) |
| function | `_node_handlinger` | `(node, *, source_message_id, blok_indeks, sti, dybde=…)` | Find kun tool-noder som den native renderer faktisk kan nå. | [src](../../../core/services/flade_deferred_turn.py#L201) |
| function | `erklaerede_handlinger` | `(content, source_message_id)` | Server-afledte, persistente identiteter for renderbare tool-noder. | [src](../../../core/services/flade_deferred_turn.py#L276) |
| function | `erklaerede_nodeidentiteter` | `(content, source_message_id, tool, arguments)` | Server-id for HVER vist node med denne handling (tom liste: ingen). | [src](../../../core/services/flade_deferred_turn.py#L300) |
| function | `erklaeret_handling` | `(content, tool, arguments)` | Står præcis denne handling som en renderbar ``tool``-node? | [src](../../../core/services/flade_deferred_turn.py#L312) |
| function | `_ens_tal` | `(value)` | ``1.0`` og ``1`` er samme tal: JavaScript sender det første som ``1``. | [src](../../../core/services/flade_deferred_turn.py#L317) |
| function | `_kanonisk` | `(value)` | — | [src](../../../core/services/flade_deferred_turn.py#L328) |
| function | `handlings_noegle` | `(source_message_id, node_id)` | Idempotensnøgle for én erklæret node i én besked (uden revision). | [src](../../../core/services/flade_deferred_turn.py#L332) |
| function | `gammel_handlings_noegle` | `(source_message_id, tool, arguments)` | Nøgleformatet fra før nodeidentiteten, delt af alle noder med samme kald. | [src](../../../core/services/flade_deferred_turn.py#L345) |

## `core/services/flade_guard_incidents.py`
_Incident registration for UI guard changes._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_registrér` | `(aendringer, *, run_id)` | — | [src](../../../core/services/flade_guard_incidents.py#L9) |

## `core/services/flade_html_authority.py`
_Conservative native-surface policy for unavailable executable HTML._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `contains_html_or_dynamic_type` | `(value)` | — | [src](../../../core/services/flade_html_authority.py#L8) |

## `core/services/flade_korrektion.py`
_Ret en ødelagt ``jarvis-ui``-blok FØR svaret vises — ikke efter._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_mekanisk_reparation` | `(tekst)` | Ret det der kan rettes uden at spørge en model. | [src](../../../core/services/flade_korrektion.py#L72) |
| function | `_blok_vinduer` | `(tekst)` | Uddrag af teksten omkring hver ``jarvis-ui``-blok. | [src](../../../core/services/flade_korrektion.py#L110) |
| function | `korriger_flader` | `(tekst, fejl, *, stream_followup, provider, model, base_messages, run_id=…, session_id=…, skema=…)` | Bed modellen rette defekte ``jarvis-ui``-blokke. Returnerer ny tekst. | [src](../../../core/services/flade_korrektion.py#L129) |

## `core/services/flade_late_followup.py`
_Conservative atomic persistence for a scoped late render failure._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_projected_facts` | `(scope, wanted, producer_run)` | Find one exact, scoped persisted fence; no caller-provided facts. | [src](../../../core/services/flade_late_followup.py#L22) |
| function | `deliver` | `(authorization, scope, connection, ticket)` | Commit once or reject; caller must arrange an authorized visible delivery. | [src](../../../core/services/flade_late_followup.py#L97) |

## `core/services/flade_late_tickets.py`
_Bounded durable evidence for an offered surface after a normal terminal._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `AuthorityStamp` | `` | — | [src](../../../core/services/flade_late_tickets.py#L26) |
| function | `_connect` | `()` | — | [src](../../../core/services/flade_late_tickets.py#L31) |
| function | `initialize` | `()` | Install the bounded store and automatic session/account deletion hooks. | [src](../../../core/services/flade_late_tickets.py#L36) |
| function | `_nonce_hash` | `(value)` | — | [src](../../../core/services/flade_late_tickets.py#L83) |
| function | `surface_tag` | `(scope, surface_hash, *, producer_run=…)` | Domain-separated scoped MAC; auth-secret rotation invalidates old tags. | [src](../../../core/services/flade_late_tickets.py#L89) |
| function | `capture_generation` | `(scope)` | Capture the currently active canonical owner and session generation. | [src](../../../core/services/flade_late_tickets.py#L105) |
| function | `issue` | `(scope, connection, ticket, surface_hash, *, producer_run=…, expected_generation=…)` | Record an existing trusted offer; capacity or uncertainty fails closed. | [src](../../../core/services/flade_late_tickets.py#L123) |
| function | `finish` | `(scope, connection, *, terminal)` | Commit evidence only after normal delivery; disconnect drops it. | [src](../../../core/services/flade_late_tickets.py#L168) |
| function | `lookup_evidence_locked` | `(conn, scope, connection, ticket, *, now)` | Read exact terminal evidence; acceptance must hold a write lock. | [src](../../../core/services/flade_late_tickets.py#L190) |
| function | `active_offer_authorized_locked` | `(conn, scope, connection, ticket, *, now)` | Revalidate the issued offer and its captured session authority under lock. | [src](../../../core/services/flade_late_tickets.py#L213) |
| function | `lookup_locked` | `(conn, scope, connection, ticket, *, now)` | — | [src](../../../core/services/flade_late_tickets.py#L234) |
| function | `_prune_locked` | `(conn, now)` | — | [src](../../../core/services/flade_late_tickets.py#L239) |
| function | `prune_expired` | `()` | Remove expired records; safe before first initialization. | [src](../../../core/services/flade_late_tickets.py#L248) |

## `core/services/flade_log_reader.py`
_Read the current and previous bounded JSONL telemetry files._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `log_lines` | `(path, *, on_error=…, on_absent=…)` | Read a stable pair of file identities, retrying concurrent rotations. | [src](../../../core/services/flade_log_reader.py#L13) |

## `core/services/flade_render_ack_state.py`
_Bounded, process-local state for the default-off client render pilot._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_read_flag` | `()` | — | [src](../../../core/services/flade_render_ack_state.py#L22) |
| function | `enabled` | `()` | The pilot is off unless explicitly enabled; read errors fail closed. | [src](../../../core/services/flade_render_ack_state.py#L28) |
| function | `_identifier` | `(value)` | — | [src](../../../core/services/flade_render_ack_state.py#L37) |
| class | `RunScope` | `` | — | [src](../../../core/services/flade_render_ack_state.py#L44) |
| method | `RunScope.__post_init__` | `(self)` | — | [src](../../../core/services/flade_render_ack_state.py#L50) |
| class | `Ticket` | `` | — | [src](../../../core/services/flade_render_ack_state.py#L56) |
| class | `CapacityExceeded` | `` | A per-run memory bound would be exceeded. | [src](../../../core/services/flade_render_ack_state.py#L62) |
| class | `RenderAckRun` | `` | Run-owned evidence; closing a run permanently rejects further reports. | [src](../../../core/services/flade_render_ack_state.py#L66) |
| method | `RenderAckRun.__init__` | `(self, scope, *, enabled, clock=…, max_surfaces=…, max_connections=…)` | — | [src](../../../core/services/flade_render_ack_state.py#L73) |
| method | `RenderAckRun.create_surface` | `(self)` | — | [src](../../../core/services/flade_render_ack_state.py#L88) |
| method | `RenderAckRun.bind_surface` | `(self, surface_id, revision)` | Bind a server-verified release, never an id from a client report. | [src](../../../core/services/flade_render_ack_state.py#L98) |
| method | `RenderAckRun.revise` | `(self, surface_id)` | — | [src](../../../core/services/flade_render_ack_state.py#L116) |
| method | `RenderAckRun.offer` | `(self, surface_id, connection_id, *, deadline_seconds)` | — | [src](../../../core/services/flade_render_ack_state.py#L125) |
| method | `RenderAckRun._find` | `(self, scope, connection_id, ticket)` | — | [src](../../../core/services/flade_render_ack_state.py#L148) |
| method | `RenderAckRun.record` | `(self, scope, connection_id, ticket, outcome, *, defer_failure=…, before_publish=…)` | — | [src](../../../core/services/flade_render_ack_state.py#L163) |
| method | `RenderAckRun.status` | `(self, scope, connection_id, ticket)` | Return closed for an authenticated ticket once terminal; no reopening. | [src](../../../core/services/flade_render_ack_state.py#L190) |
| method | `RenderAckRun.failed_offer` | `(self, scope, connection_id, surface_ids)` | Read explicit failure evidence WITHOUT consuming it. | [src](../../../core/services/flade_render_ack_state.py#L202) |
| method | `RenderAckRun.confirmed_offer` | `(self, scope, connection_id, surface_ids)` | Read explicit positive render evidence WITHOUT consuming anything. | [src](../../../core/services/flade_render_ack_state.py#L224) |
| method | `RenderAckRun.failed_surface` | `(self, scope, connection_id, surface_ids)` | Evidence only for a live connection and producer-owned identities. | [src](../../../core/services/flade_render_ack_state.py#L244) |
| method | `RenderAckRun.close` | `(self)` | — | [src](../../../core/services/flade_render_ack_state.py#L249) |
| method | `RenderAckRun.disconnect` | `(self, connection_id)` | Revoke a known connection without allowing its identity to be reused. | [src](../../../core/services/flade_render_ack_state.py#L253) |

## `core/services/flade_repair.py`
_Bounded flade-repair for Chat Mode (side-41673c3b7e)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_tabel_flade` | `(text)` | — | [src](../../../core/services/flade_repair.py#L34) |
| function | `_stats_flade` | `(text)` | — | [src](../../../core/services/flade_repair.py#L60) |
| function | `reparer_flade` | `(text, *, scope=…)` | Returnér ``text`` + højst én flade-blok, ellers ``text`` uændret. | [src](../../../core/services/flade_repair.py#L75) |

## `core/services/flade_revision.py`
_G5 lag 1: durable flade-revisioner._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `RevisionFejl` | `` | Ugyldig revision — afvises før den når disken. | [src](../../../core/services/flade_revision.py#L72) |
| class | `RevisionKonflikt` | `` | Klientens forventede grundlag er ikke længere det nyeste. | [src](../../../core/services/flade_revision.py#L76) |
| class | `RevisionUtilgaengelig` | `` | The authoritative history could not be safely read or written. | [src](../../../core/services/flade_revision.py#L85) |
| class | `FladeRevision` | `` | Én nummereret tilstand af en flade, med sin oprindelse. | [src](../../../core/services/flade_revision.py#L90) |
| method | `FladeRevision.til_json` | `(self)` | — | [src](../../../core/services/flade_revision.py#L107) |
| method | `FladeRevision.fra_json` | `(cls, flade_id, typ, raa)` | — | [src](../../../core/services/flade_revision.py#L122) |
| function | `flade_identitet` | `(typ, binds, *, session_id, besked_id, instans=…)` | Stabil, host-genereret identitet for én konkret flade-instans. | [src](../../../core/services/flade_revision.py#L140) |
| function | `_valider_state` | `(state)` | — | [src](../../../core/services/flade_revision.py#L192) |
| function | `_valider_spec` | `(spec)` | Et helt flade-snapshot, eller ``None`` når formen ikke er ændret. | [src](../../../core/services/flade_revision.py#L226) |
| function | `_historik` | `(post)` | Reject damaged nested history rather than silently deleting or hiding it. | [src](../../../core/services/flade_revision.py#L265) |
| function | `_alle` | `(flade_id, *, owner, workspace)` | — | [src](../../../core/services/flade_revision.py#L287) |
| function | `gem_revision` | `(typ, state, *, owner, workspace, mandate, session_id, besked_id, instans=…, expected_base_revision=…, spec=…)` | Gem en ny revision af fladens state. Returnerer den gemte revision. | [src](../../../core/services/flade_revision.py#L309) |
| function | `hent_seneste` | `(flade_id, *, owner, workspace)` | Nyeste revision for denne ejer/workspace, eller ``None``. | [src](../../../core/services/flade_revision.py#L410) |
| function | `hent_revision` | `(flade_id, revision, *, owner, workspace)` | En bestemt revision — historikken kan læses tilbage, ikke kun seneste. | [src](../../../core/services/flade_revision.py#L418) |
| function | `liste_revisioner` | `(flade_id, *, owner, workspace, limit=…)` | Revisioner nyeste først, højst ``limit``. | [src](../../../core/services/flade_revision.py#L428) |

## `core/services/flade_revision_authority.py`
_Revision scope pilot: legacy OFF; ON stays unavailable pending source binding._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `enabled` | `()` | — | [src](../../../core/services/flade_revision_authority.py#L16) |
| function | `require_source` | `(session_id, message_id, workspace, owner)` | Require current verified principal, stamped session and assistant message. | [src](../../../core/services/flade_revision_authority.py#L32) |

## `core/services/flade_runde_repair.py`
_Ét afgrænset reparationskald for flader degraderet i den agentiske gren._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_vaelg` | `(poster)` | De poster der har en hel blok og kan være i ét kald uden at blive klippet. | [src](../../../core/services/flade_runde_repair.py#L32) |
| function | `_flade_data` | `(blok)` | Parse one fenced surface without normalising or inventing values. | [src](../../../core/services/flade_runde_repair.py#L46) |
| function | `_bevarer_data` | `(original, rettet)` | Accept only structural repair; every original path and value stays put. | [src](../../../core/services/flade_runde_repair.py#L59) |
| function | `_deterministisk_reparation` | `(blok, run_id)` | Add only an unambiguous missing discriminator; never synthesize data. | [src](../../../core/services/flade_runde_repair.py#L82) |
| function | `_certificér` | `(tekst, originaler, run_id)` | Fresh fail-closed validation plus exact source-data conservation. | [src](../../../core/services/flade_runde_repair.py#L103) |
| function | `_indsaet` | `(tekst, bindinger, erstatninger, blok_id=…)` | Sæt hver reparation ind på den markør dens ``surface_id`` er bundet til. | [src](../../../core/services/flade_runde_repair.py#L118) |
| function | `_bundne` | `(bindinger)` | — | [src](../../../core/services/flade_runde_repair.py#L153) |
| function | `reparer_degraderede` | `(run, *, turn, controller, base_messages, provider, model)` | Reparér turens degraderede flader på stedet. Yielder SSE-frames; fail-open. | [src](../../../core/services/flade_runde_repair.py#L157) |

## `core/services/flade_semantic_fallback.py`
_Conservative, bounded textual projection of selected native surfaces._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_unique_object` | `(pairs)` | — | [src](../../../core/services/flade_semantic_fallback.py#L13) |
| function | `_text` | `(value, *, optional=…, limit=…)` | — | [src](../../../core/services/flade_semantic_fallback.py#L22) |
| function | `semantic_fallback` | `(fence, *, _depth=…)` | Return exact facts from a small recognized surface, else an empty string. | [src](../../../core/services/flade_semantic_fallback.py#L35) |

## `core/services/flade_server_taeller.py`
_Server-side tæller for degraderede ``jarvis-ui``-flader._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_i_dag` | `()` | — | [src](../../../core/services/flade_server_taeller.py#L62) |
| function | `_tael_i_dag` | `()` | Tæl dagens linjer bagfra — filen er kronologisk, så de ligger i halen. | [src](../../../core/services/flade_server_taeller.py#L66) |
| function | `_rotér_hvis_stor` | `()` | Rotér en fyldt fil væk — kun hvis dens sidste linje er fra i går. | [src](../../../core/services/flade_server_taeller.py#L102) |
| function | `noter` | `(udfald, *, fejl=…, run_id=…, blok=…)` | Gem kun kategorier; indhold, fejltekst og id kan indeholde private data. | [src](../../../core/services/flade_server_taeller.py#L120) |
| function | `noter_fra_guard` | `(*, foer, efter, aendringer, run_id=…)` | Omsæt guardens ændringsliste til tællerlinjer. | [src](../../../core/services/flade_server_taeller.py#L145) |
| function | `taelling` | `(dage=…)` | Aggregér de seneste ``dage`` dage: pr. dag og pr. udfald, plus top-fejl. | [src](../../../core/services/flade_server_taeller.py#L180) |
| function | `daekning` | `(dage=…)` | Andelen af Jarvis' svar der bærer en ``jarvis-ui``-flade. | [src](../../../core/services/flade_server_taeller.py#L233) |

## `core/services/flade_stream_gate.py`
_Flade-frigivelsesgate — én autoritativ præsentationskontrakt på udgangen._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `FladeFejl` | `` | Én udsendt markør: den rå blok og validatorens fejl. Kun i hukommelsen. | [src](../../../core/services/flade_stream_gate.py#L60) |
| class | `SurfaceOccurrence` | `` | Identity and Python-character span in one released text result. | [src](../../../core/services/flade_stream_gate.py#L76) |
| class | `GateResult` | `` | — | [src](../../../core/services/flade_stream_gate.py#L86) |
| class | `_Fragments` | `` | List with the length of emitted text maintained in constant time. | [src](../../../core/services/flade_stream_gate.py#L93) |
| method | `_Fragments.__init__` | `(self)` | — | [src](../../../core/services/flade_stream_gate.py#L96) |
| method | `_Fragments.append` | `(self, text)` | — | [src](../../../core/services/flade_stream_gate.py#L100) |
| function | `_uafsluttet_markor` | `(tekst)` | Længden af den længste hale der er et ufuldstændigt fence-prefix. | [src](../../../core/services/flade_stream_gate.py#L105) |
| function | `_scan_fence_end` | `(text, pos, in_string, escaped, marker=…)` | Find a fence outside JSON strings, retaining at most two pending ticks. | [src](../../../core/services/flade_stream_gate.py#L119) |
| function | `_uafsluttet_kodehegn` | `(tekst, *, linjestart)` | Hold an unfinished fence line until its complete delimiter is known. | [src](../../../core/services/flade_stream_gate.py#L141) |
| function | `_uafsluttet_bar_markor` | `(tekst, *, linjestart, i_andet_hegn)` | Længden af en hale ved linjestart der kan blive en bar ``jarvis-ui``-blok. | [src](../../../core/services/flade_stream_gate.py#L163) |
| function | `_kan_blive_json_fortsaettelse` | `(del_linje)` | True hvis en ufærdig linje stadig kan udvikle sig til JSON-fortsættelse. | [src](../../../core/services/flade_stream_gate.py#L193) |
| function | `_find_bar_blok_slut_i_hold` | `(hold)` | Returnér slut-indeks (ekskl. afsluttende ``\n``) hvis bar blok er færdig. | [src](../../../core/services/flade_stream_gate.py#L203) |
| class | `FladeReleaseGate` | `` | Holder uafsluttede ``jarvis-ui``-blokke tilbage og validerer dem ved luk. | [src](../../../core/services/flade_stream_gate.py#L246) |
| method | `FladeReleaseGate.__init__` | `(self, *, run_id=…, maks_hold=…, identity_enabled=…, fail_closed=…, fejlsink=…)` | — | [src](../../../core/services/flade_stream_gate.py#L254) |
| method | `FladeReleaseGate.degraderet` | `(self)` | Antal blokke denne gate har degraderet. Til telemetri og tests. | [src](../../../core/services/flade_stream_gate.py#L291) |
| method | `FladeReleaseGate.holder` | `(self)` | True når der lige nu ligger en uafsluttet flade tilbage. | [src](../../../core/services/flade_stream_gate.py#L296) |
| method | `FladeReleaseGate.pending` | `(self)` | Whether text is buffered or being discarded across a boundary. | [src](../../../core/services/flade_stream_gate.py#L301) |
| method | `FladeReleaseGate._discard_overflow` | `(self)` | Discard without buffering until a provable close; preserve following prose. | [src](../../../core/services/flade_stream_gate.py#L305) |
| method | `FladeReleaseGate._avancer_tilstand` | `(self, tekst)` | Opdatér linjestart og evt. omgivende ikke-jarvis-ui kodehegn. | [src](../../../core/services/flade_stream_gate.py#L361) |
| method | `FladeReleaseGate._find_foerste_bar_start` | `(self, tekst)` | Find indeks for første bare ``jarvis-ui``-blok i ``tekst``. | [src](../../../core/services/flade_stream_gate.py#L431) |
| method | `FladeReleaseGate._find_alternative_surface` | `(self, text)` | Find a complete top-level Markdown header, skipping outer code. | [src](../../../core/services/flade_stream_gate.py#L493) |
| method | `FladeReleaseGate.feed` | `(self, text)` | Tilføj tekst og returnér den del der må frigives nu. | [src](../../../core/services/flade_stream_gate.py#L523) |
| method | `FladeReleaseGate.feed_structured` | `(self, text)` | Return released text and optional identities relative to that text. | [src](../../../core/services/flade_stream_gate.py#L527) |
| method | `FladeReleaseGate._feed` | `(self, text, *, structured)` | — | [src](../../../core/services/flade_stream_gate.py#L531) |
| method | `FladeReleaseGate._feed_piece` | `(self, piece, *, structured)` | — | [src](../../../core/services/flade_stream_gate.py#L560) |
| method | `FladeReleaseGate._append_surface` | `(self, ud, surfaces, degradations, blok)` | — | [src](../../../core/services/flade_stream_gate.py#L744) |
| method | `FladeReleaseGate._identity` | `(self, start, end)` | — | [src](../../../core/services/flade_stream_gate.py#L767) |
| method | `FladeReleaseGate.flush` | `(self)` | Frigiv det sidste. En uafsluttet fence degraderes; en bar blok valideres. | [src](../../../core/services/flade_stream_gate.py#L774) |
| method | `FladeReleaseGate.flush_structured` | `(self)` | Flush with identities for complete bare blocks, if enabled. | [src](../../../core/services/flade_stream_gate.py#L778) |
| method | `FladeReleaseGate._flush` | `(self, *, structured)` | — | [src](../../../core/services/flade_stream_gate.py#L782) |
| method | `FladeReleaseGate._kan_repareres` | `(self)` | En degraderet blok skal have identitet når den kan repareres, også uden pilot. | [src](../../../core/services/flade_stream_gate.py#L816) |
| method | `FladeReleaseGate._frigiv` | `(self, blok)` | Validér en komplet blok med den autoritative kontrakt. | [src](../../../core/services/flade_stream_gate.py#L820) |
| method | `FladeReleaseGate._release_block` | `(self, blok, *, certify)` | — | [src](../../../core/services/flade_stream_gate.py#L834) |
| method | `FladeReleaseGate._noter_fejl` | `(self, blok)` | — | [src](../../../core/services/flade_stream_gate.py#L846) |
| method | `FladeReleaseGate._frigiv_certified` | `(self, blok)` | Preserve legacy output while failing closed on uncertain validation. | [src](../../../core/services/flade_stream_gate.py#L859) |
| method | `FladeReleaseGate._degrader` | `(self, *, rapportér=…)` | — | [src](../../../core/services/flade_stream_gate.py#L891) |

## `core/services/flade_surface_provenance.py`
_Bounded process-local proof from producer gate to exact public v2 release._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `SurfaceProvenance` | `` | — | [src](../../../core/services/flade_surface_provenance.py#L17) |
| method | `SurfaceProvenance.__init__` | `(self, *, clock=…, capacity=…, ttl=…)` | — | [src](../../../core/services/flade_surface_provenance.py#L18) |
| method | `SurfaceProvenance._prune` | `(self)` | — | [src](../../../core/services/flade_surface_provenance.py#L28) |
| method | `SurfaceProvenance.remember` | `(self, run, surface, text)` | — | [src](../../../core/services/flade_surface_provenance.py#L38) |
| method | `SurfaceProvenance.bind` | `(self, producer_run, wire_run, source, raw, mapped)` | — | [src](../../../core/services/flade_surface_provenance.py#L57) |
| method | `SurfaceProvenance.verify` | `(self, wire_run, surfaces)` | — | [src](../../../core/services/flade_surface_provenance.py#L96) |
| method | `SurfaceProvenance.verified_digest` | `(self, wire_run, surface, *, producer_run=…)` | Return the digest for exact coordinates and, if supplied, producer. | [src](../../../core/services/flade_surface_provenance.py#L116) |
| method | `SurfaceProvenance.locate` | `(self, wire_run, surface_id, revision)` | Resolve one already-bound identity to its exact public coordinates. | [src](../../../core/services/flade_surface_provenance.py#L135) |
| method | `SurfaceProvenance.verify_stream` | `(self, wire_run, surfaces, capability)` | — | [src](../../../core/services/flade_surface_provenance.py#L149) |

