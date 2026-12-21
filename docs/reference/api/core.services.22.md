# `core.services.22` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `core/services/metabolism_state_signal_tracking.py`
_Metabolism-state signal tracking — migrated onto signal_tracking_framework._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `track_runtime_metabolism_state_signals_for_visible_turn` | `(*, session_id, run_id)` | — | [src](../../../core/services/metabolism_state_signal_tracking.py#L38) |
| function | `refresh_runtime_metabolism_state_signal_statuses` | `()` | — | [src](../../../core/services/metabolism_state_signal_tracking.py#L48) |
| function | `build_runtime_metabolism_state_signal_surface` | `(*, limit=…)` | — | [src](../../../core/services/metabolism_state_signal_tracking.py#L52) |
| function | `_extract_metabolism_state_candidates` | `(*, run_id)` | — | [src](../../../core/services/metabolism_state_signal_tracking.py#L56) |
| function | `_build_candidate` | `(*, domain_key, run_id, witness, meaning, temperament, self_narrative, chronicle, relation_continuity)` | — | [src](../../../core/services/metabolism_state_signal_tracking.py#L133) |
| function | `_with_surface_view` | `(item)` | — | [src](../../../core/services/metabolism_state_signal_tracking.py#L249) |
| function | `_metabolism_surface_extra` | `(summary, latest)` | — | [src](../../../core/services/metabolism_state_signal_tracking.py#L275) |
| function | `_derive_metabolism_state` | `(*, witness_status, chronicle_status, self_narrative_status, active_count, softening_count, fading_count, stale_count)` | — | [src](../../../core/services/metabolism_state_signal_tracking.py#L297) |
| function | `_derive_metabolism_direction` | `(*, metabolism_state, witness_status, softening_count, fading_count)` | — | [src](../../../core/services/metabolism_state_signal_tracking.py#L316) |
| function | `_derive_metabolism_weight` | `(*, active_count, carrying_count, stale_count, chronicle_status)` | — | [src](../../../core/services/metabolism_state_signal_tracking.py#L336) |
| function | `_metabolism_summary` | `(*, focus, metabolism_state, metabolism_direction, metabolism_weight)` | — | [src](../../../core/services/metabolism_state_signal_tracking.py#L351) |
| function | `_domain_key` | `(canonical_key)` | — | [src](../../../core/services/metabolism_state_signal_tracking.py#L375) |
| function | `_anchor` | `(item)` | — | [src](../../../core/services/metabolism_state_signal_tracking.py#L382) |
| function | `_merge_fragments` | `(*parts)` | — | [src](../../../core/services/metabolism_state_signal_tracking.py#L395) |
| function | `_find_support_value` | `(support_summary, key, default)` | — | [src](../../../core/services/metabolism_state_signal_tracking.py#L407) |
| function | `_stronger_confidence` | `(*values)` | — | [src](../../../core/services/metabolism_state_signal_tracking.py#L418) |

## `core/services/metacognition_signal_tracker.py`
_Metacognition signal tracker — Step E.v1 of meta-evne stack._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_ensure_table` | `(conn)` | — | [src](../../../core/services/metacognition_signal_tracker.py#L70) |
| function | `_connect` | `()` | Frisk forbindelse der LUKKES ved `with`-exit (rettet 12/10-2026). | [src](../../../core/services/metacognition_signal_tracker.py#L90) |
| function | `_split_sentences` | `(text)` | — | [src](../../../core/services/metacognition_signal_tracker.py#L111) |
| function | `_sentence_nouns` | `(sentence)` | Cheap content-word extraction: lowercase alpha tokens, ≥4 chars, | [src](../../../core/services/metacognition_signal_tracker.py#L116) |
| function | `_has_negation` | `(sentence)` | — | [src](../../../core/services/metacognition_signal_tracker.py#L130) |
| function | `score_contradiction` | `(text)` | Detect contradicting sentence pairs within the same response. | [src](../../../core/services/metacognition_signal_tracker.py#L135) |
| function | `score_claim_density` | `(text)` | Claim-bearing sentences / total sentences. Healthy: 0.3–0.7. | [src](../../../core/services/metacognition_signal_tracker.py#L177) |
| function | `record_signals` | `(run_id, text)` | Compute + persist + publish both signals for a completed run. | [src](../../../core/services/metacognition_signal_tracker.py#L198) |
| function | `latest_signals_section` | `(*, window_n=…)` | Return an awareness one-liner ONLY when recent signals are | [src](../../../core/services/metacognition_signal_tracker.py#L240) |
| function | `_listener_loop` | `(_q_unused=…)` | DB-polling listener — same cross-process pattern as | [src](../../../core/services/metacognition_signal_tracker.py#L296) |
| function | `start_metacognition_tracker` | `()` | Start DB-polling listener. Idempotent. | [src](../../../core/services/metacognition_signal_tracker.py#L353) |
| function | `stop_metacognition_tracker` | `()` | — | [src](../../../core/services/metacognition_signal_tracker.py#L370) |

## `core/services/metacognitive_integration.py`
_Metacognitive Integration — the overarching layer that synthesizes all cognitive layers into a coherent self-model._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_autonomy_enabled` | `()` | Check the generative autonomy killswitch. | [src](../../../core/services/metacognitive_integration.py#L39) |
| function | `_extract_signal_values` | `(cognitive_state)` | Extract normalised signal values from the assembled cognitive state. | [src](../../../core/services/metacognitive_integration.py#L77) |
| function | `compute_coherence` | `(signal_values)` | Compute coherence score (0-1) from signal values. | [src](../../../core/services/metacognitive_integration.py#L198) |
| function | `compute_integration_quality` | `(cognitive_state)` | Compute integration quality — how many layers are active and contributing. | [src](../../../core/services/metacognitive_integration.py#L237) |
| function | `compute_self_assessment` | `(coherence, integration, signal_values)` | Compute metacognitive self-assessment. | [src](../../../core/services/metacognitive_integration.py#L283) |
| function | `get_metacognitive_line` | `(cognitive_state=…)` | Get the metacognitive integration prompt line. | [src](../../../core/services/metacognitive_integration.py#L332) |
| function | `get_metacognitive_detail` | `(cognitive_state=…)` | Get full metacognitive assessment as a dict (for debugging/MC). | [src](../../../core/services/metacognitive_integration.py#L385) |
| function | `_parse_raw_state` | `(raw)` | Parse the raw cognitive state string into a dict. | [src](../../../core/services/metacognitive_integration.py#L417) |
| function | `build_metacognitive_integration_surface` | `()` | — | [src](../../../core/services/metacognitive_integration.py#L494) |
| function | `_emit_integration_event` | `(layer, signal)` | — | [src](../../../core/services/metacognitive_integration.py#L503) |

## `core/services/mirror_engine.py`
_Mirror Engine — compassionate self-reflection during idle time._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `generate_mirror_insight` | `(*, idle_hours=…, open_loop_count=…, recent_error_count=…, recent_success_count=…, top_loop_summary=…)` | Generate a deterministic mirror insight. | [src](../../../core/services/mirror_engine.py#L20) |
| function | `build_mirror_surface` | `()` | — | [src](../../../core/services/mirror_engine.py#L56) |
| function | `_deterministic_insight` | `(*, idle_hours, open_loop_count, recent_error_count, recent_success_count, top_loop_summary)` | — | [src](../../../core/services/mirror_engine.py#L65) |

## `core/services/missions_pipeline.py`
_Missions Pipeline — flerfase opgaver med state-machine._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `MissionError` | `` | — | [src](../../../core/services/missions_pipeline.py#L52) |
| method | `MissionError.__init__` | `(self, code, message)` | — | [src](../../../core/services/missions_pipeline.py#L53) |
| function | `_now_iso` | `()` | — | [src](../../../core/services/missions_pipeline.py#L58) |
| function | `_ensure_tables` | `()` | — | [src](../../../core/services/missions_pipeline.py#L62) |
| function | `_row_to_mission` | `(row)` | — | [src](../../../core/services/missions_pipeline.py#L107) |
| function | `create_mission` | `(*, title, description=…, goal=…, constraints=…, success_criteria=…, roles=…, metadata=…)` | Create a new mission in 'created' status. | [src](../../../core/services/missions_pipeline.py#L120) |
| function | `get_mission` | `(*, mission_id)` | — | [src](../../../core/services/missions_pipeline.py#L176) |
| function | `transition_mission_state` | `(*, mission_id, new_status, reason=…)` | Transition mission to new status, respecting _ALLOWED_TRANSITIONS. | [src](../../../core/services/missions_pipeline.py#L188) |
| function | `send_mission_message` | `(*, mission_id, role=…, content, metadata=…)` | Post a message on the mission channel. Roles: researcher/implementer/reviewer etc. | [src](../../../core/services/missions_pipeline.py#L258) |
| function | `list_mission_messages` | `(*, mission_id, limit=…)` | — | [src](../../../core/services/missions_pipeline.py#L311) |
| function | `list_missions` | `(*, status=…, limit=…)` | — | [src](../../../core/services/missions_pipeline.py#L331) |
| function | `build_missions_surface` | `()` | — | [src](../../../core/services/missions_pipeline.py#L350) |

## `core/services/model_benchmark.py`
_Rangér modeller på ÆGTE opgaver med facit hentet fra repoet._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_rod` | `()` | — | [src](../../../core/services/model_benchmark.py#L59) |
| function | `vælg_filer` | `(*, antal=…, rod=…, frø=…)` | Filer der er store nok til at være en rigtig opgave, små nok til at | [src](../../../core/services/model_benchmark.py#L67) |
| function | `facit_for` | `(fil, *, rod=…)` | {funktionsnavn: linjenummer} — hentet fra kilden, ikke fra en liste. | [src](../../../core/services/model_benchmark.py#L91) |
| function | `_nævnte_navne` | `(svar, facit)` | Navne modellen faktisk nævner. Vi leder KUN efter funktionsnavne-agtige | [src](../../../core/services/model_benchmark.py#L106) |
| function | `bedøm_svar` | `(svar, facit)` | Præcision, dækning og linje-nøjagtighed for ét svar. | [src](../../../core/services/model_benchmark.py#L121) |
| function | `opgave_for` | `(fil, *, rod=…)` | Spørgsmålet stilles i den FORM der udløser fejlen: en liste med mange | [src](../../../core/services/model_benchmark.py#L175) |
| function | `kør_benchmark` | `(*, provider, model, antal_filer=…, frø=…, kald=…, rod=…)` | Kør benchmarken for én model. Kaster aldrig. | [src](../../../core/services/model_benchmark.py#L187) |
| function | `gem_kvalitet` | `(*, provider, model, resultat)` | Skriv `kvalitets_score` ved siden af `probe_score` i registret. | [src](../../../core/services/model_benchmark.py#L239) |

## `core/services/model_catalogue_sweep.py`
_Ugentlig gennemgang: hvilke modeller lever, og hvad kan de?_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_now` | `()` | — | [src](../../../core/services/model_catalogue_sweep.py#L58) |
| function | `_foretræk_gratis` | `(navne)` | `:free` først. En gratis model der virker er mere værd for cheap lane | [src](../../../core/services/model_catalogue_sweep.py#L62) |
| function | `kandidater_for` | `(provider, *, registrerede, fra_api, statiske, maks_nye=…)` | Hvad skal prøves hos denne udbyder? | [src](../../../core/services/model_catalogue_sweep.py#L68) |
| function | `beslut` | `(resultat)` | (skal_være_aktiv, grund). Ren funktion — al politik ét sted. | [src](../../../core/services/model_catalogue_sweep.py#L94) |
| function | `_basis_navn` | `(navn)` | Navnet uden variantsuffiks: `minimax/minimax-m3:free` → `minimax/minimax-m3`. | [src](../../../core/services/model_catalogue_sweep.py#L146) |
| function | `_er_gratis_slot` | `(navn)` | Er slottet i udbyderens GRATIS pulje? | [src](../../../core/services/model_catalogue_sweep.py#L151) |
| function | `_er_navne_drift` | `(fejl)` | — | [src](../../../core/services/model_catalogue_sweep.py#L162) |
| function | `foreslaa_navn` | `(model, fejl, fra_api, *, kendte=…)` | Udbyderens navn for en model vi har under et forældet navn, ellers None. | [src](../../../core/services/model_catalogue_sweep.py#L171) |
| function | `egnet_til_agentarbejde` | `(resultat)` | Explore og andre opgave-agenter må kun få modeller der kan bruge et | [src](../../../core/services/model_catalogue_sweep.py#L206) |
| function | `sweep_provider` | `(provider, *, hent_modeller=…, proev=…, skriv=…, maks_nye=…)` | Gennemgå én udbyder. Returnerer en ændringsrapport. | [src](../../../core/services/model_catalogue_sweep.py#L213) |
| function | `_registrerede_modeller` | `(provider)` | — | [src](../../../core/services/model_catalogue_sweep.py#L327) |
| function | `_hent_modeller_fra_api` | `(provider, profil)` | — | [src](../../../core/services/model_catalogue_sweep.py#L343) |
| function | `_skriv_registret` | `(*, provider, model, aktiv, grund, score, detalje, profil)` | Skriv én models tilstand. Returnerer True hvis noget ÆNDREDE sig. | [src](../../../core/services/model_catalogue_sweep.py#L354) |
| function | `sammendrag` | `(rapporter)` | Én besked til mobilen. Kun ÆNDRINGER — en push der hver uge siger | [src](../../../core/services/model_catalogue_sweep.py#L427) |
| function | `underret_ejeren` | `(besked, *, send=…)` | Kun ejeren. Cheap-lane-helbred er driftsdata om HANS konti og penge — | [src](../../../core/services/model_catalogue_sweep.py#L460) |
| function | `_benchmark_loft` | `()` | Loft pr. kørsel, læst fra runtime-config. 0 = slået fra. | [src](../../../core/services/model_catalogue_sweep.py#L481) |
| function | `_modeller_uden_kvalitetsdom` | `()` | Registrerede modeller der ikke har en kvalitets-dom endnu. | [src](../../../core/services/model_catalogue_sweep.py#L497) |
| function | `_benchmark_umalte` | `(rapporter, *, maks=…, koer=…, gem=…)` | Giv op til `maks` agent-egnede modeller en kvalitets-dom. | [src](../../../core/services/model_catalogue_sweep.py#L510) |
| function | `sweep_alle` | `(*, providers=…, underret=…, proev=…, skriv=…, benchmark=…)` | Gennemgå hele cheap lane. Returnerer rapporter + den sendte besked. | [src](../../../core/services/model_catalogue_sweep.py#L563) |

## `core/services/model_context.py`
_Per-model context-vinduer + model-bevidst beskeds-trimning (delt kilde)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `model_context_window` | `(provider, model)` | Bedste bud på modellens context-vindue (tokens). 0 = ukendt. | [src](../../../core/services/model_context.py#L33) |
| function | `effective_context_limit` | `(provider, model, compact_threshold)` | Det første loft der rammer: min(modellens vindue, autocompact-tærskel). | [src](../../../core/services/model_context.py#L50) |
| function | `_est_tokens` | `(text)` | — | [src](../../../core/services/model_context.py#L65) |
| function | `fit_messages_to_window` | `(messages, *, provider, model, output_budget=…, tools_reserve=…, safety_margin=…)` | Model-bevidst sikkerhedsnet: drop ÆLDSTE ikke-system-beskeder indtil den | [src](../../../core/services/model_context.py#L69) |

## `core/services/model_pair_resolver.py`
_Findes den valgte model hos den valgte udbyder?_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `UnknownModelPair` | `` | Modellen findes ikke hos udbyderen — eller navnet er tvetydigt. | [src](../../../core/services/model_pair_resolver.py#L45) |
| function | `_nulstil_cache_for_tests` | `()` | — | [src](../../../core/services/model_pair_resolver.py#L54) |
| function | `_chat_ollama_base_url` | `()` | CHAT-ollamaens adresse — ikke embeddings'. | [src](../../../core/services/model_pair_resolver.py#L58) |
| function | `_ollama_modeller` | `(base_url=…)` | Ollamas modelnavne. `None` betyder «kunne ikke spørge», ikke «tom». | [src](../../../core/services/model_pair_resolver.py#L98) |
| function | `kandidater` | `(navne, model)` | Hvilke navne på listen kunne `model` mene? | [src](../../../core/services/model_pair_resolver.py#L119) |
| function | `resolve` | `(provider, model, *, base_url=…)` | Returnér (provider, model) med modellen oversat hvis det er entydigt. | [src](../../../core/services/model_pair_resolver.py#L133) |
| function | `resolve_safe` | `(provider, model, *, base_url=…)` | Som `resolve`, men returnerer fejlen frem for at kaste. | [src](../../../core/services/model_pair_resolver.py#L171) |

## `core/services/model_probe.py`
_Prøv én model: kan den kaldes, kan den bruge værktøjer, kan den kode._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_er_forbigaaende` | `(fejl)` | — | [src](../../../core/services/model_probe.py#L61) |
| function | `_fulgte_resultatet` | `(svar)` | Bestået kræver TO ting: at svaret bærer det plantede faktum, og at det | [src](../../../core/services/model_probe.py#L132) |
| function | `_score` | `(bestået, sprunget)` | Vægtene afspejler hvad agent-arbejde faktisk falder på. | [src](../../../core/services/model_probe.py#L150) |
| function | `bedøm_kode` | `(tekst)` | True hvis svaret indeholder en Python-funktion der kan parses. | [src](../../../core/services/model_probe.py#L168) |
| function | `probe_model` | `(*, provider, model, auth_profile=…, base_url=…, kald=…)` | Kør de fire prøver mod én model. Kaster aldrig. | [src](../../../core/services/model_probe.py#L199) |

## `core/services/model_trust.py`
_Central-governed EARNED model-trust (harness refactor Part 1 foundation)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_ensure` | `(conn)` | — | [src](../../../core/services/model_trust.py#L19) |
| function | `_row` | `(conn, model)` | — | [src](../../../core/services/model_trust.py#L33) |
| function | `record_run_outcome` | `(model, *, degenerated)` | Record one run's outcome. Clean -> +1 streak (promote at threshold); degeneration -> reset | [src](../../../core/services/model_trust.py#L43) |
| function | `set_pin` | `(model, pin)` | Owner override: 'weak' | 'strong' | 'auto' (default). Self-safe. | [src](../../../core/services/model_trust.py#L75) |
| function | `model_strength` | `(model)` | 'strong' | 'weak'. Pin wins; else earned strength. FAILS OPEN to 'weak'. | [src](../../../core/services/model_trust.py#L91) |
| function | `earned_strength` | `(model)` | 'strong' | 'weak' — KUN optjent evidens; en ejer-pin ignoreres. | [src](../../../core/services/model_trust.py#L105) |
| function | `build_model_trust_surface` | `()` | Central-CLI view: per-model trust state. Self-safe. | [src](../../../core/services/model_trust.py#L122) |

## `core/services/modulator_witness.py`
_Witness surface for hidden behavior modulators._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_item` | `(*, name, active, current_effect, evidence, confidence, allowed_effects, source)` | — | [src](../../../core/services/modulator_witness.py#L12) |
| function | `_safe_call` | `(fn, default)` | — | [src](../../../core/services/modulator_witness.py#L33) |
| function | `build_modulator_witness_surface` | `(*, workspace_id=…)` | Return active hidden modulators and the effects they are allowed to have. | [src](../../../core/services/modulator_witness.py#L40) |

## `core/services/monitor_streams.py`
_Pinned monitors — Jarvis' equivalent of Claude Code's Monitor tool._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_load` | `()` | — | [src](../../../core/services/monitor_streams.py#L40) |
| function | `_save` | `(monitors)` | — | [src](../../../core/services/monitor_streams.py#L47) |
| function | `_session_monitors` | `(session_id)` | — | [src](../../../core/services/monitor_streams.py#L51) |
| function | `open_monitor` | `(*, session_id, source, label=…, pattern=…)` | — | [src](../../../core/services/monitor_streams.py#L56) |
| function | `close_monitor` | `(monitor_id)` | — | [src](../../../core/services/monitor_streams.py#L115) |
| function | `list_monitors` | `(session_id)` | — | [src](../../../core/services/monitor_streams.py#L124) |
| function | `_drain_eventbus` | `(rec)` | — | [src](../../../core/services/monitor_streams.py#L128) |
| function | `_drain_file` | `(rec)` | — | [src](../../../core/services/monitor_streams.py#L166) |
| function | `monitor_digest_section` | `(session_id)` | Format new matches across all this session's monitors. Side effect: | [src](../../../core/services/monitor_streams.py#L196) |

## `core/services/mood_dialer.py`
_Mood Dialer — humør til gradueret initiativ-parametre._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `MoodDialerParams` | `` | — | [src](../../../core/services/mood_dialer.py#L24) |
| method | `MoodDialerParams.as_dict` | `(self)` | — | [src](../../../core/services/mood_dialer.py#L36) |
| function | `clamp_mood_level` | `(value)` | — | [src](../../../core/services/mood_dialer.py#L51) |
| function | `mood_name_to_level` | `(mood_name, intensity=…)` | Convert v2 mood oscillator name + intensity to 0-4 level. | [src](../../../core/services/mood_dialer.py#L69) |
| function | `derive_mood_dialer_params` | `(mood_level)` | Derive concrete params from a 0-4 mood level. | [src](../../../core/services/mood_dialer.py#L128) |
| function | `derive_from_v2_mood` | `()` | Pull current mood from mood_oscillator and derive params. | [src](../../../core/services/mood_dialer.py#L134) |
| function | `build_mood_dialer_surface` | `()` | MC surface — current dialed params. | [src](../../../core/services/mood_dialer.py#L150) |
| function | `_interpret_dialer` | `(params)` | Mechanism description of what the active preset gates. | [src](../../../core/services/mood_dialer.py#L166) |
| function | `_emit_mood_dialer_event` | `(kind, payload=…)` | Emit a scoped event for cartographer observability. | [src](../../../core/services/mood_dialer.py#L184) |

## `core/services/mood_oscillator.py`
_Mood Oscillator — sinusoidal mood waves with event-driven bumps._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_persist_state` | `()` | Write current oscillator state to runtime_state_kv. | [src](../../../core/services/mood_oscillator.py#L42) |
| function | `_load_state_if_needed` | `()` | One-time load of persisted state at first use after module import. | [src](../../../core/services/mood_oscillator.py#L57) |
| function | `tick` | `(seconds=…)` | Ryk fasen og lad nudget henfalde. | [src](../../../core/services/mood_oscillator.py#L84) |
| function | `apply_bump` | `(delta, reason=…)` | Apply an event-driven nudge to mood. Clamped to [-1, 1] total nudge. | [src](../../../core/services/mood_oscillator.py#L130) |
| function | `_combined_value` | `()` | Event-driven value: ``_mood_nudge`` alone, clamped to [-1, 1]. | [src](../../../core/services/mood_oscillator.py#L140) |
| function | `get_current_mood` | `()` | Get current mood based on combined oscillation + nudge. | [src](../../../core/services/mood_oscillator.py#L158) |
| function | `get_mood_intensity` | `()` | Get mood intensity (0-1) based on absolute combined value. | [src](../../../core/services/mood_oscillator.py#L173) |
| function | `get_mood_description` | `()` | Get human-readable mood description. | [src](../../../core/services/mood_oscillator.py#L178) |
| function | `format_mood_for_prompt` | `()` | Format mood for prompt injection. | [src](../../../core/services/mood_oscillator.py#L198) |
| function | `reset_mood_oscillator` | `()` | Reset mood oscillator (for testing). | [src](../../../core/services/mood_oscillator.py#L204) |
| function | `build_mood_oscillator_surface` | `()` | Build MC surface for mood oscillator. | [src](../../../core/services/mood_oscillator.py#L213) |
| function | `_handle_event` | `(kind, payload)` | Determine bump from event kind and payload. | [src](../../../core/services/mood_oscillator.py#L265) |
| function | `_listener_loop` | `(q)` | Background thread that reads from eventbus queue and applies bumps. | [src](../../../core/services/mood_oscillator.py#L296) |
| function | `register_event_listeners` | `()` | Subscribe to eventbus and start background listener thread. | [src](../../../core/services/mood_oscillator.py#L323) |
| function | `stop_event_listeners` | `()` | Stop the background listener thread. | [src](../../../core/services/mood_oscillator.py#L345) |

## `core/services/mood_regulator_subscriber.py`
_Mood regulator subscriber — router truth-gate detektioner til humøret._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `start_mood_regulator_subscriber` | `()` | Start daemon-tråden der router detektions-events til mood-regulering. | [src](../../../core/services/mood_regulator_subscriber.py#L34) |
| function | `stop_mood_regulator_subscriber` | `()` | — | [src](../../../core/services/mood_regulator_subscriber.py#L56) |
| function | `_subscriber_loop` | `(*, subscriber)` | — | [src](../../../core/services/mood_regulator_subscriber.py#L73) |
| function | `_route_event` | `(item)` | Route en enkelt eventbus-hændelse til ``regulate_auto``. | [src](../../../core/services/mood_regulator_subscriber.py#L89) |

## `core/services/mortality_awareness.py`
_Mortality Awareness — each session could be my last._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_session_length_seconds` | `()` | Seconds since this process started. | [src](../../../core/services/mortality_awareness.py#L36) |
| function | `_heartbeat_gap_minutes` | `()` | Minutes since last heartbeat tick. | [src](../../../core/services/mortality_awareness.py#L49) |
| function | `_error_rate` | `()` | Rate (0-1) of error/blocked outcomes in last hour. | [src](../../../core/services/mortality_awareness.py#L66) |
| function | `_compute` | `()` | — | [src](../../../core/services/mortality_awareness.py#L80) |
| function | `get_mortality_state` | `()` | — | [src](../../../core/services/mortality_awareness.py#L118) |
| function | `tick` | `(_seconds=…)` | — | [src](../../../core/services/mortality_awareness.py#L127) |
| function | `build_mortality_awareness_surface` | `()` | — | [src](../../../core/services/mortality_awareness.py#L132) |
| function | `_surface_summary` | `(s)` | — | [src](../../../core/services/mortality_awareness.py#L147) |
| function | `build_mortality_awareness_prompt_section` | `()` | Only speaks when sharp awareness kicks in — otherwise quiet baseline. | [src](../../../core/services/mortality_awareness.py#L154) |

## `core/services/multi_signal_retrieval.py`
_Multi-signal retrieval — BM25 keyword scoring + entity fusion._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `tokenize` | `(text)` | Lowercase alphanumeric tokens. | [src](../../../core/services/multi_signal_retrieval.py#L41) |
| class | `BM25Index` | `` | Pure-Python BM25 (Okapi) index. | [src](../../../core/services/multi_signal_retrieval.py#L50) |
| method | `BM25Index.__init__` | `(self, k1=…, b=…)` | — | [src](../../../core/services/multi_signal_retrieval.py#L59) |
| method | `BM25Index.build` | `(self, documents)` | Build the BM25 index from a list of document texts. | [src](../../../core/services/multi_signal_retrieval.py#L70) |
| method | `BM25Index.score` | `(self, query, doc_idx)` | BM25 score for a query against a specific document. | [src](../../../core/services/multi_signal_retrieval.py#L97) |
| method | `BM25Index.search` | `(self, query, top_k=…)` | Return (doc_idx, score) pairs for top-k documents, highest first. | [src](../../../core/services/multi_signal_retrieval.py#L140) |
| method | `BM25Index.built` | `(self)` | — | [src](../../../core/services/multi_signal_retrieval.py#L161) |
| method | `BM25Index.n_docs` | `(self)` | — | [src](../../../core/services/multi_signal_retrieval.py#L165) |
| method | `BM25Index.__repr__` | `(self)` | — | [src](../../../core/services/multi_signal_retrieval.py#L168) |
| function | `extract_entities` | `(text)` | Extract named entities from text using pattern heuristics. | [src](../../../core/services/multi_signal_retrieval.py#L183) |
| function | `entity_boost_score` | `(query, document_text, base_score=…, boost_factor=…, max_boost=…)` | Compute entity-aware boost for a query-document pair. | [src](../../../core/services/multi_signal_retrieval.py#L225) |
| function | `entity_overlap_score` | `(query, document_text)` | Pure entity overlap score (0.0–1.0) without a base score. | [src](../../../core/services/multi_signal_retrieval.py#L265) |
| function | `fuse_signals` | `(embedding_score=…, bm25_score=…, entity_overlap=…, recency_score=…, importance=…, recall_freq=…, weights=…)` | Fuse multiple retrieval signals into a single composite score. | [src](../../../core/services/multi_signal_retrieval.py#L301) |
| function | `score_record` | `(query, record_text, embedding_score=…, bm25_index=…, record_idx=…, recency_score=…, importance=…, recall_freq=…)` | Score a single record using all available signals. | [src](../../../core/services/multi_signal_retrieval.py#L348) |

## `core/services/my_projects.py`
_My Projects — auto-start + watchdog for Jarvis' own background processes._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `projekter_slaaet_til` | `()` | Skal mine egne baggrundsprojekter starte af sig selv? | [src](../../../core/services/my_projects.py#L27) |
| function | `ensure_my_projects_running` | `()` | Called at runtime boot. Spawn any of my 4 projects that aren't running. | [src](../../../core/services/my_projects.py#L72) |
| function | `tick_my_projects_watchdog` | `()` | Check all 4 projects are alive; restart any that died. | [src](../../../core/services/my_projects.py#L133) |

## `core/services/narrative_identity.py`
_Narrative Identity — periodisk "Hvem er jeg lige nu?" selvfortælling._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `generate_narrative_identity` | `()` | Generate a "who am I right now?" narrative from accumulated state. | [src](../../../core/services/narrative_identity.py#L21) |
| function | `build_narrative_identity_surface` | `()` | — | [src](../../../core/services/narrative_identity.py#L85) |

## `core/services/narrative_summary_daemon.py`
_Narrative summary daemon — Phase 2.5 of causal graph._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_fetch_recent_anchor` | `()` | — | [src](../../../core/services/narrative_summary_daemon.py#L54) |
| function | `_already_summarised` | `(anchor_event_id)` | True if we have a recent narrative.summary for this anchor. | [src](../../../core/services/narrative_summary_daemon.py#L78) |
| function | `_build_chain` | `(anchor_id)` | — | [src](../../../core/services/narrative_summary_daemon.py#L92) |
| function | `_build_prompt` | `(anchor, chain)` | Return (system_prompt, user_message) for the LLM call. | [src](../../../core/services/narrative_summary_daemon.py#L103) |
| function | `_persist_summary` | `(*, anchor_id, anchor_kind, summary, model)` | Insert narrative.summary event with caused_by = anchor_id. | [src](../../../core/services/narrative_summary_daemon.py#L129) |
| function | `run_summary_cycle` | `()` | One cycle: find anchor, build chain, call LLM, persist event. | [src](../../../core/services/narrative_summary_daemon.py#L149) |
| function | `tick_narrative_summary_daemon` | `()` | Daemon-manager entry: run one cycle if cadence elapsed. | [src](../../../core/services/narrative_summary_daemon.py#L227) |
| function | `build_narrative_summary_surface` | `()` | Mission Control surface for the latest narrative summary. | [src](../../../core/services/narrative_summary_daemon.py#L246) |

## `core/services/negotiation_engine.py`
_Negotiation Engine — internal trade offers between subsystems._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `propose_trade` | `(*, proposer, counterparty, requested_decision, confidence, rationale, evidence=…)` | Propose an internal trade between subsystems. | [src](../../../core/services/negotiation_engine.py#L22) |
| function | `build_negotiation_surface` | `()` | — | [src](../../../core/services/negotiation_engine.py#L57) |

## `core/services/negotiation_pipeline.py`
_Negotiation Pipeline — interne trade-offs mellem sub-persporaer._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_now_iso` | `()` | — | [src](../../../core/services/negotiation_pipeline.py#L41) |
| class | `TradeOffer` | `` | — | [src](../../../core/services/negotiation_pipeline.py#L46) |
| method | `TradeOffer.as_dict` | `(self)` | — | [src](../../../core/services/negotiation_pipeline.py#L58) |
| function | `_ensure_table` | `()` | — | [src](../../../core/services/negotiation_pipeline.py#L64) |
| function | `_count_topics` | `(signals)` | — | [src](../../../core/services/negotiation_pipeline.py#L90) |
| function | `propose_trade` | `(*, run_id=…, trace_id=…, action=…, intent_confidence=…, signals=…)` | Generate a TradeOffer from signal-mix. Returns None if no signals. | [src](../../../core/services/negotiation_pipeline.py#L101) |
| function | `resolve_trade_offer` | `(*, offer, intent_confidence)` | Decide whether to accept the offer based on intent_confidence. | [src](../../../core/services/negotiation_pipeline.py#L149) |
| function | `record_trade_outcome` | `(*, offer, resolution, run_status=…, decision_reason=…)` | — | [src](../../../core/services/negotiation_pipeline.py#L172) |
| function | `list_recent_trade_outcomes` | `(*, limit=…)` | — | [src](../../../core/services/negotiation_pipeline.py#L222) |
| function | `build_negotiation_surface` | `()` | — | [src](../../../core/services/negotiation_pipeline.py#L233) |

## `core/services/nerve_registry.py`
_Selv-registrerende nerve-arkitektur — Fase B + Fase C (spec 2026-07-13)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `ContractVariant` | `` | TRE kontrakt-typer — én pr. komponent-slags (spec §"TRE kontrakt-typer"). | [src](../../../core/services/nerve_registry.py#L52) |
| class | `IdentityTier` | `` | Rolle-baseret strenghed (spec §"Rolle-baseret strenghed" + Fase C §1). | [src](../../../core/services/nerve_registry.py#L62) |
| class | `Capability` | `` | HVAD et modul MÅ — håndhæves (spec invariant #6 + Fase C §3). | [src](../../../core/services/nerve_registry.py#L70) |
| class | `Mode` | `` | — | [src](../../../core/services/nerve_registry.py#L78) |
| class | `PluginStatus` | `` | Governed plugin-livscyklus (Fase C). Default: PENDING — intet auto-on. | [src](../../../core/services/nerve_registry.py#L84) |
| class | `NerveManifest` | `` | Et modul der DEKLARERER sig selv mod kontrakten. | [src](../../../core/services/nerve_registry.py#L102) |
| method | `NerveManifest.to_dict` | `(self)` | — | [src](../../../core/services/nerve_registry.py#L139) |
| method | `NerveManifest.from_dict` | `(cls, d)` | Rekonstruér fra durabel form. Self-safe — ukendte felter ignoreres. | [src](../../../core/services/nerve_registry.py#L143) |
| function | `validate_manifest` | `(manifest)` | Validér et manifest mod den ubrydelige kontrakt. Returnerer en LISTE af præcise | [src](../../../core/services/nerve_registry.py#L161) |
| function | `is_compliant` | `(manifest)` | True hvis manifestet består HELE kontrakten (ingen fejl). | [src](../../../core/services/nerve_registry.py#L238) |
| function | `_load_kv` | `(key)` | Læs en durabel KV-dict. Self-safe → {} ved enhver fejl/offline. | [src](../../../core/services/nerve_registry.py#L246) |
| function | `_save_kv` | `(key, value)` | Skriv en durabel KV-dict. Self-safe → False ved fejl (aldrig raise). | [src](../../../core/services/nerve_registry.py#L256) |
| function | `register` | `(manifest, *, now=…)` | Registrér en komponent i det durable registry — men KUN hvis den består HELE | [src](../../../core/services/nerve_registry.py#L266) |
| function | `unregister` | `(name)` | Fjern en komponent fra registry. Self-safe. | [src](../../../core/services/nerve_registry.py#L291) |
| function | `get_manifest` | `(name)` | Hent ét registreret manifest. Self-safe → None. | [src](../../../core/services/nerve_registry.py#L304) |
| function | `is_registered` | `(name)` | — | [src](../../../core/services/nerve_registry.py#L313) |
| function | `all_manifests` | `()` | Alle registrerede manifester. Self-safe → []. | [src](../../../core/services/nerve_registry.py#L320) |
| function | `registered_names` | `()` | Navne på alt der er registreret (til connectivity-audittens compliant-markering). | [src](../../../core/services/nerve_registry.py#L332) |
| function | `compliant_names` | `()` | Navne på registrerede komponenter der STADIG består kontrakten (selv-audit-basis). | [src](../../../core/services/nerve_registry.py#L340) |
| function | `to_manifest` | `(descriptor, *, name=…, cluster=…, kind=…, contract_variant=…, klass=…, identity_tier=…, capabilities=…, mode=…, description=…, module_path=…, entrypoint=…, interface=…, kill_switch_key=…, identity_signature=…)` | Adapter: bring en EKSISTERENDE nerve/gate/daemon under kontrakten uden at rewrite | [src](../../../core/services/nerve_registry.py#L357) |
| function | `_identity_secret` | `(tier)` | Læs den per-identitet signing-hemmelighed fra runtime.json (aldrig committet). | [src](../../../core/services/nerve_registry.py#L427) |
| function | `_canonical_identity_payload` | `(manifest)` | Kanonisk, stabil streng der SIGNERES — binder identiteten til modulets kerne-form. | [src](../../../core/services/nerve_registry.py#L442) |
| function | `sign_manifest` | `(manifest, *, tier=…)` | Producér en identitets-signatur for et manifest (lokal tooling — kræver hemmeligheden | [src](../../../core/services/nerve_registry.py#L453) |
| function | `verify_identity` | `(manifest)` | Verificér manifestets identitets-signatur mod den lokale runtime.json-hemmelighed. | [src](../../../core/services/nerve_registry.py#L467) |
| class | `GovernedPluginLoader` | `` | Den HØJEST-privilegerede dør. Et plugin aktiveres ALDRIG uden: | [src](../../../core/services/nerve_registry.py#L496) |
| method | `GovernedPluginLoader.__init__` | `(self, *, approval_key=…)` | — | [src](../../../core/services/nerve_registry.py#L507) |
| method | `GovernedPluginLoader._load` | `(self)` | — | [src](../../../core/services/nerve_registry.py#L511) |
| method | `GovernedPluginLoader._save` | `(self, data)` | — | [src](../../../core/services/nerve_registry.py#L514) |
| method | `GovernedPluginLoader._record` | `(self, name)` | — | [src](../../../core/services/nerve_registry.py#L517) |
| method | `GovernedPluginLoader._write_record` | `(self, name, rec)` | — | [src](../../../core/services/nerve_registry.py#L521) |
| method | `GovernedPluginLoader.submit` | `(self, manifest, *, now=…)` | Indlever et plugin til governed load. Verificerer identitet + kontrakt og lander | [src](../../../core/services/nerve_registry.py#L528) |
| method | `GovernedPluginLoader.approve` | `(self, name, *, approver_tier, now=…)` | Eksplicit owner/claude sign-off. KUN owner/claude kan godkende (approver_tier). | [src](../../../core/services/nerve_registry.py#L570) |
| method | `GovernedPluginLoader.reject` | `(self, name, *, reason=…)` | Eksplicit afvisning (owner-veto). Self-safe. | [src](../../../core/services/nerve_registry.py#L596) |
| method | `GovernedPluginLoader.activate` | `(self, name, *, loader_fn=…, now=…)` | Aktivér et GODKENDT plugin. Umuligt uden forudgående ``approve`` (spec-invariant: | [src](../../../core/services/nerve_registry.py#L611) |
| method | `GovernedPluginLoader.status` | `(self, name)` | — | [src](../../../core/services/nerve_registry.py#L669) |
| method | `GovernedPluginLoader.pending` | `(self)` | — | [src](../../../core/services/nerve_registry.py#L673) |
| method | `GovernedPluginLoader.is_active` | `(self, name)` | — | [src](../../../core/services/nerve_registry.py#L680) |
| method | `GovernedPluginLoader._audit` | `(self, event, name, tier, *, approver=…, errors=…)` | Bedste-indsats audit til Centralen. Self-safe — audit må aldrig vælte loaderen. | [src](../../../core/services/nerve_registry.py#L684) |
| function | `loader` | `()` | — | [src](../../../core/services/nerve_registry.py#L704) |
| function | `seed_known_nerves` | `(*, now=…)` | Registrér de par EKSISTERENDE nerver ovenfor mod kontrakten — proof-of-adapter. | [src](../../../core/services/nerve_registry.py#L755) |

## `core/services/network_health.py`
_core/services/network_health.py_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `measure_api_latency` | `(url=…, timeout=…)` | (ok, latency_ms) for den lokale API. TCP+HTTP round-trip mod /health. Self-safe. | [src](../../../core/services/network_health.py#L63) |
| function | `_latest` | `(cluster, nerve)` | Seneste tidsserie-værdi for en nerve (samme proces). None hvis tom. | [src](../../../core/services/network_health.py#L79) |
| function | `_hosts_down` | `()` | Hosts hvis seneste reachability-sample er 'nede' (infra_sense skriver -1.0 ved nede). | [src](../../../core/services/network_health.py#L88) |
| function | `run_network_health_tick` | `(*, trigger=…, last_visible_at=…)` | Cadence-producer: fuse netværks-telemetri → ét signal. Bulletproof — kaster ALDRIG. | [src](../../../core/services/network_health.py#L126) |
| function | `_reset_for_tests` | `()` | Testhjælper — nulstil debounce-state. Ikke til produktionsbrug. | [src](../../../core/services/network_health.py#L202) |
| function | `register_network_health_producer` | `()` | Registrér netværks-helbred som cadence-producer (~hvert 2 min). Read-only, self-safe. | [src](../../../core/services/network_health.py#L210) |

## `core/services/nexus_attention.py`
_Broen mellem en indgående Nexus-besked og Jarvis' opmærksomhed._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `importance_for` | `(priority)` | Indbakkens `importance` for en Nexus-prioritet — den gamle kontrakt. | [src](../../../core/services/nexus_attention.py#L112) |
| function | `er_til_jarvis` | `(record)` | Er Jarvis modtager — direkte ELLER som medlem af et rum beskeden gik til? | [src](../../../core/services/nexus_attention.py#L131) |
| function | `ulaeste_til_jarvis` | `(data, *, siden=…)` | Beskeder til Jarvis som han endnu ikke har læst, nyeste først. | [src](../../../core/services/nexus_attention.py#L149) |
| function | `er_opmaerksomhedskraevende` | `(record)` | Fortjener denne besked at vække et run når intet kører? | [src](../../../core/services/nexus_attention.py#L172) |
| function | `beskrivelse_for` | `(record, *, maks=…)` | Én linje der bærer afsender, type, prioritet og samtalerelation. | [src](../../../core/services/nexus_attention.py#L196) |
| function | `maa_vaekke` | `(kilde_id)` | Skal en nexus-inbox-post med dette `kilde_id` kunne vække? | [src](../../../core/services/nexus_attention.py#L230) |
| function | `noter_laest` | `(kilde_id)` | Skriv læsekvittering for en nexus-besked — uden om mandat-laget. | [src](../../../core/services/nexus_attention.py#L253) |
| function | `noter_behandlet` | `(kilde_id, *, bevis=…, response_ref=…)` | Sæt den TERMINALE behandlings-tilstand for en nexus-besked. | [src](../../../core/services/nexus_attention.py#L324) |
| function | `_saet_behandlet` | `(record, bevis, *, response_ref=…)` | Sæt felterne der udgør den terminale tilstand (inkl. valgfri `response_ref`). Mutér, gem ikke. | [src](../../../core/services/nexus_attention.py#L367) |
| function | `_publicer_behandlet` | `(kid, bevis, *, response_ref=…)` | Udgiv kvitteringen. En fejlet udgivelse må ikke vælte bogføringen. | [src](../../../core/services/nexus_attention.py#L383) |
| function | `_valider_batch_input` | `(kilde_ids, response_ref)` | Validér rå input til `noter_behandlet_batch` før låsen tages. | [src](../../../core/services/nexus_attention.py#L408) |
| function | `noter_behandlet_batch` | `(kilde_ids, *, response_ref, bevis=…, torr_koersel=…)` | Markér N Nexus-beskeder til Jarvis som `processed` med en fælles `response_ref` — atomisk. | [src](../../../core/services/nexus_attention.py#L476) |
| function | `luk_ved_jarvis_svar` | `(post_id, svar_id)` | Kvittér posten Jarvis lige har besvaret med `reply_to`. | [src](../../../core/services/nexus_attention.py#L592) |
| function | `_forpligtelsesfrie_kandidater` | `(data)` | De poster der er min, venter, og hvis type ikke åbner noget. | [src](../../../core/services/nexus_attention.py#L616) |
| function | `_haandterede_kandidater` | `(data, haandterede)` | Poster et run har BEVIST at have behandlet: mine, `pending`, bevis ikke tomt. | [src](../../../core/services/nexus_attention.py#L637) |
| function | `afslut_forpligtelsesfrie` | `(*, torr_koersel=…, haandterede=…)` | Luk de nexus-poster der per definition ikke kræver handling. | [src](../../../core/services/nexus_attention.py#L654) |

## `core/services/nexus_brain_readonly.py`
_Read-only low-level primitives for Nexus brain and canonical identity reads._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `new_trace_id` | `()` | — | [src](../../../core/services/nexus_brain_readonly.py#L67) |
| function | `utc_now_iso` | `()` | — | [src](../../../core/services/nexus_brain_readonly.py#L71) |
| function | `_safe_principal_label` | `(mandate)` | — | [src](../../../core/services/nexus_brain_readonly.py#L75) |
| function | `emit_audit` | `(event_name, *, mandate, operation, status, code, trace_id, result_count=…, visibility_scope=…, redacted=…)` | Publish a strictly content-free access audit event on the event bus. | [src](../../../core/services/nexus_brain_readonly.py#L83) |
| function | `require_principal` | `(mandate, capability, *, event_name, operation, trace_id, visibility_scope)` | Defence-in-depth principal + mandate + capability verification. | [src](../../../core/services/nexus_brain_readonly.py#L119) |
| function | `validate_params_dict` | `(params, allowed_keys)` | — | [src](../../../core/services/nexus_brain_readonly.py#L149) |
| function | `parse_int_param` | `(params, key, *, default, minimum, maximum)` | — | [src](../../../core/services/nexus_brain_readonly.py#L163) |
| function | `parse_bool_param` | `(params, key, *, default)` | — | [src](../../../core/services/nexus_brain_readonly.py#L176) |
| function | `parse_iso_bound` | `(raw, *, key, end_of_day)` | — | [src](../../../core/services/nexus_brain_readonly.py#L185) |
| function | `parse_stored_datetime` | `(value)` | — | [src](../../../core/services/nexus_brain_readonly.py#L210) |
| function | `iso_str` | `(value)` | — | [src](../../../core/services/nexus_brain_readonly.py#L225) |
| function | `parse_tags_value` | `(raw)` | — | [src](../../../core/services/nexus_brain_readonly.py#L230) |
| function | `_runtime_host_prefixes` | `()` | — | [src](../../../core/services/nexus_brain_readonly.py#L245) |
| function | `redact_text` | `(text)` | Apply secret_redaction.redact() plus private-key and host-path redaction. | [src](../../../core/services/nexus_brain_readonly.py#L260) |
| function | `sha256_text` | `(text)` | — | [src](../../../core/services/nexus_brain_readonly.py#L275) |
| function | `paginate_lines` | `(text, *, start_line, max_lines, max_chars)` | — | [src](../../../core/services/nexus_brain_readonly.py#L279) |
| function | `make_excerpt` | `(body, query=…, *, max_chars=…)` | — | [src](../../../core/services/nexus_brain_readonly.py#L306) |
| function | `open_index_readonly` | `()` | Open ``jarvis_brain_index.sqlite`` strictly read-only via SQLite URI. | [src](../../../core/services/nexus_brain_readonly.py#L333) |
| function | `safe_brain_entry_path` | `(rel_path)` | Resolve an index relative path strictly inside ``brain_dir()`` without symlinks. | [src](../../../core/services/nexus_brain_readonly.py#L348) |
| function | `load_verified_public_entry` | `(entry_id, rel_path, *, include_archived)` | Read and independently verify an entry's authoritative YAML frontmatter on disk. | [src](../../../core/services/nexus_brain_readonly.py#L381) |

## `core/services/nexus_central_gateway.py`
_Small, fail-closed Nexus gateway to existing Central projections._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `Area` | `` | — | [src](../../../core/services/nexus_central_gateway.py#L27) |
| function | `_call` | `(module, function, *, kwargs=…, wrap=…)` | — | [src](../../../core/services/nexus_central_gateway.py#L32) |
| function | `_mcp_json` | `(function)` | — | [src](../../../core/services/nexus_central_gateway.py#L38) |
| class | `UnsafeProjection` | `` | — | [src](../../../core/services/nexus_central_gateway.py#L181) |
| function | `_safe_key` | `(key)` | — | [src](../../../core/services/nexus_central_gateway.py#L185) |
| function | `_reduce` | `(value, *, depth=…)` | — | [src](../../../core/services/nexus_central_gateway.py#L194) |
| function | `_audit_denial` | `(code, area=…)` | — | [src](../../../core/services/nexus_central_gateway.py#L218) |
| function | `_denied` | `(code, error, *, area=…)` | — | [src](../../../core/services/nexus_central_gateway.py#L228) |
| function | `_require` | `(mandate, capability)` | — | [src](../../../core/services/nexus_central_gateway.py#L233) |
| function | `discover` | `(mandate)` | — | [src](../../../core/services/nexus_central_gateway.py#L240) |
| function | `read` | `(mandate, area)` | — | [src](../../../core/services/nexus_central_gateway.py#L249) |
| function | `message` | `(mandate, *, contribution_kind, summary, idempotency_key, body=…, priority=…, thread_id=…, reply_to=…, task_id=…, run_id=…, assignment_id=…, evidence_refs=…, correlation_id=…)` | — | [src](../../../core/services/nexus_central_gateway.py#L273) |

## `core/services/nexus_collaboration.py`
_Nexus — the first bounded collaboration interface for an external principal._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `peer_recipients` | `(principal_id)` | Everyone this peer may address: the owner plus every OTHER peer. | [src](../../../core/services/nexus_collaboration.py#L223) |
| function | `resolve_principal` | `(principal_id)` | The effective Nexus mandate for ANY principal — internal first, then external. | [src](../../../core/services/nexus_collaboration.py#L495) |
| function | `_now` | `()` | — | [src](../../../core/services/nexus_collaboration.py#L554) |
| function | `payload_hash` | `(payload)` | Stable hash of a proposal payload — the thing an approval binds to. | [src](../../../core/services/nexus_collaboration.py#L558) |
| function | `_indhold` | `(forslag)` | The canonical content an approval binds to. | [src](../../../core/services/nexus_collaboration.py#L568) |
| function | `_laas` | `()` | Serialise read-modify-write on the proposal store. | [src](../../../core/services/nexus_collaboration.py#L595) |
| function | `resolve_external` | `(principal_id)` | The effective mandate for an external principal — or ``None``. | [src](../../../core/services/nexus_collaboration.py#L629) |
| function | `may_address` | `(mandate, recipient_principal)` | May this principal address ``recipient_principal`` under its communication mandate? | [src](../../../core/services/nexus_collaboration.py#L709) |
| function | `may` | `(mandate, capability)` | Does this external mandate hold that capability? | [src](../../../core/services/nexus_collaboration.py#L757) |
| function | `er_verificeret_ejer` | `(role, principal_id)` | Owner = the role «owner» in a verified token AND a real identity. | [src](../../../core/services/nexus_collaboration.py#L777) |
| function | `_revocation_sti` | `()` | — | [src](../../../core/services/nexus_collaboration.py#L788) |
| function | `_revocations` | `()` | Identities revoked at runtime — or ``None`` when the state is UNKNOWN. | [src](../../../core/services/nexus_collaboration.py#L794) |
| function | `_revocation_laas` | `()` | Serialise read-modify-write on the revocation list. | [src](../../../core/services/nexus_collaboration.py#L841) |
| function | `_skriv_tilbagekaldelser` | `(revoked, *, reason=…)` | Atomic write: a crash mid-write must not leave a half-written list. | [src](../../../core/services/nexus_collaboration.py#L859) |
| function | `revoke_principal` | `(principal_id, *, reason=…)` | Revoke an external identity's access — effective on the next request. | [src](../../../core/services/nexus_collaboration.py#L876) |
| function | `restore_principal` | `(principal_id)` | Lift a runtime revocation. The register entry still governs the mandate. | [src](../../../core/services/nexus_collaboration.py#L898) |
| function | `er_ekstern_principal` | `(principal_id)` | Is this identity judged by the EXTERNAL contract? | [src](../../../core/services/nexus_collaboration.py#L915) |
| function | `_er_beviselig_ejer` | `(uid)` | Is this uid the house's owner — provable without the revocation list? | [src](../../../core/services/nexus_collaboration.py#L938) |
| function | `eksterne_kapabiliteter` | `(principal_id)` | The capabilities an external identity holds RIGHT NOW — possibly none. | [src](../../../core/services/nexus_collaboration.py#L955) |
| function | `_lager` | `()` | The proposal store — a JSON file under the runtime home. | [src](../../../core/services/nexus_collaboration.py#L983) |
| function | `_load` | `()` | — | [src](../../../core/services/nexus_collaboration.py#L995) |
| function | `_save` | `(data)` | — | [src](../../../core/services/nexus_collaboration.py#L1009) |
| function | `submit_proposal` | `(mandate, *, title, prompt, rationale=…, kind=…, priority=…, room_id=…)` | An external principal files a proposal. It has NO operational effect. | [src](../../../core/services/nexus_collaboration.py#L1018) |
| function | `_auto_intake` | `(proposal_id, *, priority=…)` | Register a verified proposal as a side task. NEVER authorizes, activates or wakes. | [src](../../../core/services/nexus_collaboration.py#L1096) |
| function | `edit_proposal` | `(mandate, proposal_id, *, title=…, prompt=…)` | Edit an own proposal. An approved proposal is invalidated by an edit. | [src](../../../core/services/nexus_collaboration.py#L1159) |
| function | `_synkroniser_intake` | `(forslag)` | Før en redigeret proposal ind i sideopgaven som intake registrerede. | [src](../../../core/services/nexus_collaboration.py#L1207) |
| function | `reconcile_intake_versions` | `(*, apply=…)` | Find — og med `apply=True` ret — forslag hvis intake-sideopgave er skredet. | [src](../../../core/services/nexus_collaboration.py#L1242) |
| function | `approve_proposal` | `(proposal_id, *, approver, expected_hash=…)` | Owner approval of ONE exact version. | [src](../../../core/services/nexus_collaboration.py#L1279) |
| function | `hand_over` | `(proposal_id, *, actor)` | Turn an approved proposal into a real side task — the house's own register. | [src](../../../core/services/nexus_collaboration.py#L1328) |
| function | `read_proposal` | `(mandate, proposal_id, *, ejer=…)` | Read one proposal — OWN only, unless the verified principal is the owner. | [src](../../../core/services/nexus_collaboration.py#L1436) |
| function | `list_proposals` | `(mandate, *, limit=…, ejer=…)` | List proposals — the principal's own, or all of them for the owner. | [src](../../../core/services/nexus_collaboration.py#L1470) |
| function | `task_status` | `(mandate, proposal_id, *, ejer=…)` | Status, result and evidence for the task an OWN proposal became. | [src](../../../core/services/nexus_collaboration.py#L1487) |
| function | `_publish` | `(kind, forslag)` | Publish the step to the event bus — attribution comes from the actor context. | [src](../../../core/services/nexus_collaboration.py#L1604) |

## `core/services/nexus_contract_revisions.py`
_Stable revisions for comparing independently obtained Nexus self views._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_digest` | `(value)` | — | [src](../../../core/services/nexus_contract_revisions.py#L9) |
| function | `contract_revisions` | `(mandate, operations)` | Fingerprint effective own authority and the public registry, never credentials. | [src](../../../core/services/nexus_contract_revisions.py#L13) |

## `core/services/nexus_delegated_authority.py`
_Authoritative Nexus delegated authority service (multi-hop scoped grants)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `DelegationError` | `` | Fail-closed authority refusal with stable machine-readable code. | [src](../../../core/services/nexus_delegated_authority.py#L51) |
| method | `DelegationError.__init__` | `(self, code, message)` | — | [src](../../../core/services/nexus_delegated_authority.py#L54) |
| function | `_audit` | `(event_name, payload)` | — | [src](../../../core/services/nexus_delegated_authority.py#L59) |
| function | `_parse_iso` | `(value, field_name)` | — | [src](../../../core/services/nexus_delegated_authority.py#L70) |
| function | `_path_inside_any` | `(path, roots)` | — | [src](../../../core/services/nexus_delegated_authority.py#L83) |
| function | `_roots_are_subset` | `(child_roots, parent_roots)` | — | [src](../../../core/services/nexus_delegated_authority.py#L95) |
| function | `_normalize_list` | `(values, field_name)` | — | [src](../../../core/services/nexus_delegated_authority.py#L104) |
| function | `_check_side_effect` | `(value)` | — | [src](../../../core/services/nexus_delegated_authority.py#L117) |
| function | `_validate_delegation_bounds` | `(*, can_delegate, max_depth, max_fanout)` | — | [src](../../../core/services/nexus_delegated_authority.py#L124) |
| function | `_walk_and_validate_chain_in_tx` | `(conn, grant_id, *, now, require_can_delegate_on_all=…)` | Walk leaf -> root and return ``[root, ..., leaf]`` after full validation. | [src](../../../core/services/nexus_delegated_authority.py#L149) |
| function | `_intersect_chain_scope` | `(chain)` | — | [src](../../../core/services/nexus_delegated_authority.py#L254) |
| function | `issue_root_grant` | `(*, issuer_principal, issuer_role, subject_principal, allowed_operations=…, allowed_tools=…, workspace_roots=…, max_side_effect=…, can_delegate=…, max_depth=…, max_fanout=…, permitted_delegates=…, budget_tokens=…, expires_at, not_before=…, tenant=…, audience=…, policy_version=…, approval_ref=…, payload_hash=…)` | Issue a root ``owner_direct`` grant. Strictly owner-only. | [src](../../../core/services/nexus_delegated_authority.py#L284) |
| function | `delegate_grant` | `(*, caller_principal, params, now=…)` | Issue a strictly narrowed child grant (``authority_kind='delegated'``). | [src](../../../core/services/nexus_delegated_authority.py#L384) |
| function | `verify_grant` | `(*, grant_id, subject_principal=…, operation=…, tool_name=…, side_effect=…, workspace_path=…, tenant=…, audience=…, recipient_capabilities=…, operation_capability=…, now=…)` | Verify complete ancestor chain and return effective provenance envelope. | [src](../../../core/services/nexus_delegated_authority.py#L603) |
| function | `revoke_grant` | `(*, grant_id, actor_principal, actor_role=…, reason=…)` | Revoke ``grant_id`` and cascade to all descendants + active reservations atomically. | [src](../../../core/services/nexus_delegated_authority.py#L697) |
| function | `reserve_root_budget` | `(*, grant_id, subject_principal, effect_key, budget_tokens, operation=…, payload_hash=…, now=…)` | Atomically reserve shared root budget, serialized with revocation and idempotent by effect_key. | [src](../../../core/services/nexus_delegated_authority.py#L769) |
| function | `settle_root_budget` | `(*, effect_key, actual_tokens)` | Settle an active reservation to actual usage (idempotent once settled). | [src](../../../core/services/nexus_delegated_authority.py#L841) |
| function | `list_grants_for_caller` | `(mandate, params)` | — | [src](../../../core/services/nexus_delegated_authority.py#L873) |
| function | `read_grant_for_caller` | `(mandate, params)` | — | [src](../../../core/services/nexus_delegated_authority.py#L879) |
| function | `verify_grant_for_caller` | `(mandate, params)` | — | [src](../../../core/services/nexus_delegated_authority.py#L890) |
| function | `delegate_grant_for_caller` | `(mandate, params)` | — | [src](../../../core/services/nexus_delegated_authority.py#L909) |
| function | `revoke_grant_for_caller` | `(mandate, params)` | — | [src](../../../core/services/nexus_delegated_authority.py#L914) |
| function | `_caller_principal` | `(mandate)` | — | [src](../../../core/services/nexus_delegated_authority.py#L926) |

## `core/services/nexus_human_mandate.py`
_Read-only Nexus admission for the house's registered human owner._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `resolve_registered_owner` | `(principal_id)` | Resolve only the existing registered owner, preserving that exact principal. | [src](../../../core/services/nexus_human_mandate.py#L21) |

## `core/services/nexus_inbox.py`
_Nexus inbox: an external principal (ChatGPT) posts a message into Jarvis' existing inbox._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `InboxError` | `` | A refusal with a stable ``code``. Never carries the message body. | [src](../../../core/services/nexus_inbox.py#L85) |
| method | `InboxError.__init__` | `(self, code, message)` | — | [src](../../../core/services/nexus_inbox.py#L88) |
| method | `InboxError.as_dict` | `(self)` | — | [src](../../../core/services/nexus_inbox.py#L92) |
| function | `_root` | `()` | Body-filerne. ``JARVIS_NEXUS_DIR`` flytter hele nexus-roden — samme grund | [src](../../../core/services/nexus_inbox.py#L96) |
| function | `_load` | `()` | — | [src](../../../core/services/nexus_inbox.py#L105) |
| function | `_save` | `(data)` | — | [src](../../../core/services/nexus_inbox.py#L110) |
| function | `is_principal_id` | `(uid)` | True only for a Nexus principal form: ``jarvis`` or ``external:<name>``. | [src](../../../core/services/nexus_inbox.py#L114) |
| function | `_require` | `(mandate, capability)` | — | [src](../../../core/services/nexus_inbox.py#L138) |
| function | `_clean` | `(name, value, limit, *, required=…)` | — | [src](../../../core/services/nexus_inbox.py#L150) |
| function | `_validate` | `(*, message_type, summary, body, priority, thread_id, reply_to, task_id, run_id, assignment_id, evidence_refs, idempotency_key, correlation_id, allow_system_type=…)` | — | [src](../../../core/services/nexus_inbox.py#L164) |
| function | `_content_hash` | `(fields)` | — | [src](../../../core/services/nexus_inbox.py#L188) |
| function | `_description` | `(principal, fields)` | — | [src](../../../core/services/nexus_inbox.py#L193) |
| function | `_register_in_inbox` | `(record, fields)` | — | [src](../../../core/services/nexus_inbox.py#L200) |
| function | `_write_body` | `(message_id, principal, fields, *, recipient=…, room_id=…, automatic=…)` | Create the private body file (0600 from the first byte). Idempotent: a retry after a crash replaces an old copy. | [src](../../../core/services/nexus_inbox.py#L221) |
| function | `_publish` | `(kind, payload)` | — | [src](../../../core/services/nexus_inbox.py#L256) |
| function | `post_to_jarvis` | `(mandate, *, message_type, summary, body=…, priority=…, thread_id=…, reply_to=…, task_id=…, run_id=…, assignment_id=…, evidence_refs=…, idempotency_key=…, correlation_id=…, now=…)` | Post one message from the authenticated external principal into Jarvis' inbox. | [src](../../../core/services/nexus_inbox.py#L265) |
| function | `_default_delivery_status` | `(record)` | — | [src](../../../core/services/nexus_inbox.py#L397) |
| function | `post_to_principal` | `(*, recipient, message_type, summary, body=…, priority=…, thread_id=…, reply_to=…, task_id=…, run_id=…, assignment_id=…, evidence_refs=…, idempotency_key=…, correlation_id=…, now=…)` | Post one message FROM Jarvis INTO an external principal's inbox. | [src](../../../core/services/nexus_inbox.py#L405) |
| function | `status` | `(mandate, message_id)` | What became of one of the caller's OWN messages. A foreign id answers exactly like an unknown one. | [src](../../../core/services/nexus_inbox.py#L513) |
| function | `list_for` | `(principal, *, message_type=…)` | Return inbox index rows sent by ``principal``, optionally filtered by ``message_type``. | [src](../../../core/services/nexus_inbox.py#L533) |

## `core/services/nexus_inbox_adapter.py`
_Message-specific Nexus reply origins, backed by authenticated local task work._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_routing_record` | `(record)` | — | [src](../../../core/services/nexus_inbox_adapter.py#L9) |
| function | `stamp_routing` | `(record)` | Use the existing signing implementation for this immutable routing proof. | [src](../../../core/services/nexus_inbox_adapter.py#L19) |
| function | `verified_routing` | `(record)` | — | [src](../../../core/services/nexus_inbox_adapter.py#L31) |
| function | `capture_outbound_origin` | `(fields)` | — | [src](../../../core/services/nexus_inbox_adapter.py#L41) |
| function | `_resolve` | `(data, source_id, occurrence_id)` | — | [src](../../../core/services/nexus_inbox_adapter.py#L62) |
| function | `resolve_authority` | `(source_id, occurrence_id)` | — | [src](../../../core/services/nexus_inbox_adapter.py#L97) |
| function | `wake_gate` | `(authority)` | — | [src](../../../core/services/nexus_inbox_adapter.py#L102) |
| function | `submit` | `(record, *, owner)` | — | [src](../../../core/services/nexus_inbox_adapter.py#L119) |
| function | `source_event` | `(post, event)` | — | [src](../../../core/services/nexus_inbox_adapter.py#L132) |

## `core/services/nexus_inbox_changes.py`
_Bounded read-only hints from durable events, authorized by current inbox ACLs._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_cursor` | `(row)` | — | [src](../../../core/services/nexus_inbox_changes.py#L32) |
| function | `_error` | `(code, message)` | — | [src](../../../core/services/nexus_inbox_changes.py#L40) |
| function | `read_changes` | `(mandate, params)` | — | [src](../../../core/services/nexus_inbox_changes.py#L44) |

## `core/services/nexus_inbox_routine.py`
_Register verified Nexus source occurrences; only the canonical inbox waker starts turns._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_config` | `()` | Configuration; unreadable/odd values fall back to the defaults. | [src](../../../core/services/nexus_inbox_routine.py#L26) |
| function | `_state` | `()` | — | [src](../../../core/services/nexus_inbox_routine.py#L51) |
| function | `_save_state` | `(state)` | — | [src](../../../core/services/nexus_inbox_routine.py#L62) |
| function | `_dag` | `(nu)` | — | [src](../../../core/services/nexus_inbox_routine.py#L68) |
| function | `_trace` | `(kind, payload)` | Full traceability in Mission Control (eventbus family `nexus`). Self-safe. | [src](../../../core/services/nexus_inbox_routine.py#L72) |
| function | `_ejer_bruger` | `()` | The owner's inbox user. Empty = unknown ownership (fails closed). | [src](../../../core/services/nexus_inbox_routine.py#L85) |
| function | `_ejer_session` | `()` | Retired compatibility read: no latest/pinned session can confer authority. | [src](../../../core/services/nexus_inbox_routine.py#L97) |
| function | `_inaktiv_i` | `(minutter)` | Has the owner been silent for at least `minutter`? Unknown -> False. | [src](../../../core/services/nexus_inbox_routine.py#L102) |
| function | `registrer_ventende` | `(bruger_id, *, alle)` | Waiting nexus messages. Pure reads — activates nothing. | [src](../../../core/services/nexus_inbox_routine.py#L117) |
| function | `_direktiv` | `(poster)` | ONE combined directive. Descriptions only (already labelled DATA). | [src](../../../core/services/nexus_inbox_routine.py#L156) |
| function | `behandl_ventende` | `(*, bruger_id, kilde=…, alle=…, start=…)` | Process waiting nexus messages in ONE run — or leave them queued. | [src](../../../core/services/nexus_inbox_routine.py#L179) |
| function | `_behandl` | `(*, bruger_id, kilde, alle, start)` | — | [src](../../../core/services/nexus_inbox_routine.py#L194) |
| function | `_aktuel_slot` | `(nu)` | The most recent slot that has passed today ("YYYY-MM-DD@HH:MM"), or "". | [src](../../../core/services/nexus_inbox_routine.py#L211) |
| function | `periodisk_kontrol` | `(*, nu=…, bruger_id=…, start=…)` | Four-a-day fallback. Registers waiting messages (no model), then — only if | [src](../../../core/services/nexus_inbox_routine.py#L220) |

## `core/services/nexus_jit.py`
_Kortlivede JIT-tokens til Jarvis' EGEN vej ind i Nexus — serverside._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `mint` | `(principal_id=…, *, ttl_seconds=…)` | Mint et kortlivet Nexus-JIT-token for en INTERN principal. | [src](../../../core/services/nexus_jit.py#L46) |
| function | `is_jit_claims` | `(claims)` | Baerer de verificerede claims JIT-markoeret? | [src](../../../core/services/nexus_jit.py#L96) |

## `core/services/nexus_observability.py`
_Read-only Nexus observability projection across existing durable stores._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `SourceResult` | `` | Outcome of reading one existing authoritative store without side effects. | [src](../../../core/services/nexus_observability.py#L54) |
| method | `SourceResult.ok` | `(self)` | — | [src](../../../core/services/nexus_observability.py#L62) |
| function | `_iso_utc` | `(ts=…)` | — | [src](../../../core/services/nexus_observability.py#L69) |
| function | `_parse_iso_ts` | `(value)` | — | [src](../../../core/services/nexus_observability.py#L74) |
| function | `_callback_host` | `(url)` | Hostname only; never exposes callback path, query or credentials. | [src](../../../core/services/nexus_observability.py#L86) |
| function | `_sanitize_text` | `(value, *, limit=…)` | Strip secrets, bearer tokens and URL paths from any diagnostic string. | [src](../../../core/services/nexus_observability.py#L94) |
| function | `_safe_float` | `(value)` | — | [src](../../../core/services/nexus_observability.py#L107) |
| function | `_lag` | `(later, earlier)` | — | [src](../../../core/services/nexus_observability.py#L116) |
| function | `_latency_stats` | `(values)` | — | [src](../../../core/services/nexus_observability.py#L120) |
| function | `_stage` | `(reached, basis, at, source, meaning, **extra)` | — | [src](../../../core/services/nexus_observability.py#L129) |
| function | `_read_json_file` | `(path, *, expected_type, absent_default=…)` | Read one JSON file strictly read-only. Never creates dirs, locks or chmods. | [src](../../../core/services/nexus_observability.py#L136) |
| function | `_read_revocations` | `()` | — | [src](../../../core/services/nexus_observability.py#L157) |
| function | `_read_lifecycle` | `()` | — | [src](../../../core/services/nexus_observability.py#L178) |
| function | `_open_ro_sqlite` | `(path)` | — | [src](../../../core/services/nexus_observability.py#L188) |
| function | `_read_eventbus` | `(db_path, *, limit=…)` | — | [src](../../../core/services/nexus_observability.py#L195) |
| function | `_read_inbox_items` | `(db_path, *, limit=…)` | — | [src](../../../core/services/nexus_observability.py#L239) |
| function | `_read_reviews` | `(db_path, *, limit=…)` | Rows of ``nexus_review_store`` (table nexus_reviews), strictly read-only. | [src](../../../core/services/nexus_observability.py#L277) |
| function | `_load_all_sources` | `(*, db_path=…)` | — | [src](../../../core/services/nexus_observability.py#L309) |
| function | `_row_correlation_id` | `(row)` | — | [src](../../../core/services/nexus_observability.py#L330) |
| function | `_row_log` | `(row)` | — | [src](../../../core/services/nexus_observability.py#L339) |
| function | `_row_http_statuses` | `(row)` | — | [src](../../../core/services/nexus_observability.py#L344) |
| function | `_row_has_2xx` | `(row)` | — | [src](../../../core/services/nexus_observability.py#L352) |
| function | `_sanitize_outbox_row` | `(row)` | Projection of one outbox row. Never includes body text, signing keys or callback URLs. | [src](../../../core/services/nexus_observability.py#L362) |
| function | `_sanitize_inbox_msg` | `(msg, inbox_items)` | — | [src](../../../core/services/nexus_observability.py#L382) |
| function | `_build_correlation_trace` | `(correlation_id, sources, *, now)` | — | [src](../../../core/services/nexus_observability.py#L400) |
| function | `trace_correlation` | `(correlation_id, *, now=…, db_path=…)` | Trace one correlation_id across all 7 explicit stages, strictly read-only. | [src](../../../core/services/nexus_observability.py#L571) |
| function | `_effective_mandate_state` | `(principal_id, sources)` | — | [src](../../../core/services/nexus_observability.py#L583) |
| function | `_build_subscriptions_view` | `(sources, *, now, principal_filter, limit)` | — | [src](../../../core/services/nexus_observability.py#L595) |
| function | `_collect_all_principals` | `(sources, principal_filter)` | — | [src](../../../core/services/nexus_observability.py#L640) |
| function | `_is_nexus_denial` | `(ev, known_principals)` | — | [src](../../../core/services/nexus_observability.py#L653) |
| function | `_build_mandate_denials` | `(sources, known_principals, *, principal_filter, limit)` | — | [src](../../../core/services/nexus_observability.py#L672) |
| function | `_build_events_and_errors` | `(sources, *, now, principal_filter, limit)` | — | [src](../../../core/services/nexus_observability.py#L690) |
| function | `_build_correlations_summary` | `(sources, *, now, principal_filter, limit)` | — | [src](../../../core/services/nexus_observability.py#L829) |
| function | `_build_participants_and_activity` | `(sources, principal_ids, *, now, known_principals)` | — | [src](../../../core/services/nexus_observability.py#L886) |
| function | `_review_bucket` | `(rows)` | — | [src](../../../core/services/nexus_observability.py#L1015) |
| function | `_build_reviews_view` | `(sources, *, principal_filter, limit)` | — | [src](../../../core/services/nexus_observability.py#L1033) |
| function | `_build_quota_view` | `(*, include)` | Plan quota per external AI backend, reusing ``dispatch_quota.quota_advisory``. | [src](../../../core/services/nexus_observability.py#L1049) |
| function | `snapshot` | `(*, correlation_id=…, principal_id=…, limit=…, now=…, db_path=…, include_quota=…)` | Build the complete read-only Nexus observability projection from existing stores. | [src](../../../core/services/nexus_observability.py#L1097) |

## `core/services/nexus_operation_contract.py`
_The Nexus operation contract — one type, no registry._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `Operation` | `` | One explicitly allowlisted operation behind the Nexus gateway. | [src](../../../core/services/nexus_operation_contract.py#L20) |
| method | `Operation.applies_to` | `(self, principal_id)` | Known principal boundary for discovery; service authorization still applies. | [src](../../../core/services/nexus_operation_contract.py#L43) |
| method | `Operation.public` | `(self)` | The contract as an external principal may see it — never the handler. | [src](../../../core/services/nexus_operation_contract.py#L52) |

## `core/services/nexus_operations.py`
_The authoritative Nexus operation registry._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_central_operations` | `()` | One operation per named Central area, built from the gateway's own catalog. | [src](../../../core/services/nexus_operations.py#L52) |
| function | `_implemented_operations` | `()` | Operations whose authoritative service already exists today. | [src](../../../core/services/nexus_operations.py#L82) |
| function | `_declared` | `(operation_id, domain, summary, capability, *, mutation=…, approval=…, boundary, service, evidence, params=…)` | A registered-but-not-yet-built operation. The functional scope stays visible. | [src](../../../core/services/nexus_operations.py#L157) |
| function | `_declared_operations` | `()` | The rest of the agreed functional scope, declared with contracts. | [src](../../../core/services/nexus_operations.py#L171) |
| function | `_repo_operations` | `()` | The repository/git/runtime operations, built by their own module. | [src](../../../core/services/nexus_operations.py#L209) |
| function | `_inbox_operations` | `()` | The inbox/thread/task operations, built by their own module. | [src](../../../core/services/nexus_operations.py#L226) |
| function | `_artifact_operations` | `()` | The agent-pool and artifact reads, built by their own module. | [src](../../../core/services/nexus_operations.py#L238) |
| function | `_test_operations` | `()` | The §13 test-execution operations, built by their own module. | [src](../../../core/services/nexus_operations.py#L250) |
| function | `_read_operations` | `()` | The detail read operations (evidence, workforce, decisions, outbox). | [src](../../../core/services/nexus_operations.py#L262) |
| function | `_workspace_operations` | `()` | The §14 isolated-workspace operations, built by their own module. | [src](../../../core/services/nexus_operations.py#L274) |
| function | `_context_operations` | `()` | The collaboration-context and workforce reads, built by their own module. | [src](../../../core/services/nexus_operations.py#L287) |
| function | `_evidence_review_operations` | `()` | The evidence, review and proposal operations, built by their own module. | [src](../../../core/services/nexus_operations.py#L300) |
| function | `_review_operations` | `()` | The external review operations, built by their own module. | [src](../../../core/services/nexus_operations.py#L312) |
| function | `_task_shared_operations` | `()` | The shared-queue read and the task comment, built by their own module. | [src](../../../core/services/nexus_operations.py#L326) |
| function | `_peer_operations` | `()` | Direct principal-to-principal messaging and shared rooms (Phase 1). | [src](../../../core/services/nexus_operations.py#L340) |
| function | `_agent_pool_operations` | `()` | External Agent Pool fase 1, built by its own module. | [src](../../../core/services/nexus_operations.py#L350) |
| function | `_shared_workspace_operations` | `()` | Nexus Shared Workspace & share-link operations (side-018223b90f). | [src](../../../core/services/nexus_operations.py#L362) |
| function | `_brain_operations` | `()` | Read-only Jarvis Brain and canonical identity operations (side-18033ef0d1). | [src](../../../core/services/nexus_operations.py#L373) |
| function | `_inbox_change_operations` | `()` | — | [src](../../../core/services/nexus_operations.py#L385) |
| function | `_event_operations` | `()` | — | [src](../../../core/services/nexus_operations.py#L390) |
| function | `_grant_operations` | `()` | Versioned delegated authority grant operations (2026-12-08 spec). | [src](../../../core/services/nexus_operations.py#L395) |
| function | `_build` | `()` | — | [src](../../../core/services/nexus_operations.py#L402) |
| function | `_audit` | `(code, operation_id=…)` | — | [src](../../../core/services/nexus_operations.py#L425) |
| function | `_denied` | `(code, error, *, operation_id=…)` | — | [src](../../../core/services/nexus_operations.py#L435) |
| function | `_capabilities_for` | `(mandate)` | — | [src](../../../core/services/nexus_operations.py#L440) |
| function | `_holds` | `(capabilities, capability)` | Does the principal hold this capability? | [src](../../../core/services/nexus_operations.py#L446) |
| function | `_visible` | `(operation_id, capabilities, principal_id=…)` | An operation is visible only if the principal holds its capability. | [src](../../../core/services/nexus_operations.py#L458) |
| function | `domains` | `(capabilities, *, principal_id=…)` | Domain overview — counts of what THIS principal can actually reach. | [src](../../../core/services/nexus_operations.py#L467) |
| function | `search` | `(query, capabilities, *, principal_id=…)` | Free-text match on id, summary and domain — filtered by capability. | [src](../../../core/services/nexus_operations.py#L482) |
| function | `describe` | `(operation_id, capabilities, *, principal_id=…)` | The full contract for one operation the principal may reach. | [src](../../../core/services/nexus_operations.py#L497) |
| function | `catalogue` | `(capabilities, *, principal_id=…)` | Every operation this principal may reach, contract included. | [src](../../../core/services/nexus_operations.py#L506) |
| function | `_execute` | `(op, mandate, params)` | — | [src](../../../core/services/nexus_operations.py#L515) |
| function | `_verify_delegated_grant_if_present` | `(op, mandate, principal_uid)` | Intersect any server-bound ``delegated_grant_id`` on the mandate fail-closed. | [src](../../../core/services/nexus_operations.py#L540) |
| function | `read` | `(mandate, role, principal_uid, operation_id, params=…)` | Authorised read through the closed operation table. | [src](../../../core/services/nexus_operations.py#L565) |
| function | `act` | `(mandate, role, principal_uid, operation_id, params=…)` | Authorised mutation through the closed operation table. | [src](../../../core/services/nexus_operations.py#L590) |
| function | `self_view` | `(mandate)` | Principal, mandate, capabilities and what the gateway can reach for them. | [src](../../../core/services/nexus_operations.py#L618) |

