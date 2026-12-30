# `core.services.13` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `core/services/decision_breach_reader.py`
_Læseren for breach-events — den manglende anden halvdel af sløjfen._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_records` | `()` | Læs de rå brud-records. Aldrig en undtagelse — tom liste ved fejl. | [src](../../../core/services/decision_breach_reader.py#L50) |
| function | `_alder_timer` | `(iso_ts, *, now)` | — | [src](../../../core/services/decision_breach_reader.py#L61) |
| function | `breach_stats` | `(*, window_days=…, now=…)` | Aggregér brud pr. beslutning inden for vinduet. | [src](../../../core/services/decision_breach_reader.py#L71) |
| function | `breach_line` | `(decision_id, stats=…)` | Én kort linje til trigger-injektionen, eller ``None`` uden brud. | [src](../../../core/services/decision_breach_reader.py#L104) |
| function | `_direktiv_har_gate_maal` | `(directive)` | Kan gaten overhovedet matche dette direktiv? | [src](../../../core/services/decision_breach_reader.py#L127) |
| function | `classify` | `(decision, stats=…)` | Klassificér ÉN beslutning i de tre egenskaber. | [src](../../../core/services/decision_breach_reader.py#L144) |
| function | `health_report` | `(decisions=…, *, stats=…)` | Aggregat over alle aktive beslutninger — og en ærlig opgørelse af huller. | [src](../../../core/services/decision_breach_reader.py#L194) |

## `core/services/decision_enforcement.py`
_Decision enforcement — close the loop between commitment and behavior._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `enforcement_section` | `()` | High-priority awareness: lists active decisions as obligations + asks | [src](../../../core/services/decision_enforcement.py#L39) |
| function | `_raekkefoelge_blok` | `(blocks)` | Rækkefølgen som prompt-tekst — inkl. markøren når svaret blev skubbet. | [src](../../../core/services/decision_enforcement.py#L114) |
| function | `_seneste_bruger_besked` | `(limit=…, workspace=…)` | De seneste beskeder fra brugeren — præmissen dommen skal holdes op mod. | [src](../../../core/services/decision_enforcement.py#L139) |
| function | `_build_breach_prompt` | `(assistant_text, decisions, blocks=…)` | — | [src](../../../core/services/decision_enforcement.py#L179) |
| function | `_parse_breaches` | `(text)` | — | [src](../../../core/services/decision_enforcement.py#L212) |
| function | `_blok_tekst` | `(b)` | Blokkens tekst, trimmet. Tom for alt der ikke er en tekstblok. | [src](../../../core/services/decision_enforcement.py#L262) |
| function | `_blok_kald` | `(b)` | Navnet på det værktøj blokken kalder — tom streng hvis den ikke er et kald. | [src](../../../core/services/decision_enforcement.py#L269) |
| function | `blok_rekkefoelge` | `(blocks)` | Turens blokke som en kort, ordnet liste — til dommerens prompt. | [src](../../../core/services/decision_enforcement.py#L276) |
| function | `svar_blev_arbejde` | `(blocks)` | Blev turens svar skubbet ind i «arbejdet»? | [src](../../../core/services/decision_enforcement.py#L301) |
| function | `detect_breach_in_output` | `(assistant_text, blocks=…)` | Return list of detected breaches. Empty if none. LLM-led. | [src](../../../core/services/decision_enforcement.py#L348) |
| function | `_blokke_fra_payload` | `(payload, besked)` | Turens blokliste ud af `channel.chat_message_appended`. | [src](../../../core/services/decision_enforcement.py#L421) |
| function | `_observer_svar_skubbet` | `(blokke)` | Mål mønsteret i Centralen — uafhængigt af dommeren og dens cooldown. | [src](../../../core/services/decision_enforcement.py#L469) |
| function | `_poll_loop` | `()` | — | [src](../../../core/services/decision_enforcement.py#L498) |
| function | `subscribe` | `()` | — | [src](../../../core/services/decision_enforcement.py#L551) |

## `core/services/decision_evidence.py`
_Ekstern sandhed til adfærds-reviews — hvad der FAKTISK skete i vinduet._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_afgraens_workspace` | `(eksplicit=…)` | Den workspace regnskabet må læse fra. Tom streng = læs intet. | [src](../../../core/services/decision_evidence.py#L115) |
| function | `_repo_root` | `()` | Repoets rod, fundet ud fra dette moduls egen placering. | [src](../../../core/services/decision_evidence.py#L143) |
| function | `_tool_names_since` | `(since, until, *, task_id=…)` | Hvilke værktøjer blev udført i vinduet, og hvor mange gange. | [src](../../../core/services/decision_evidence.py#L148) |
| function | `_commits_since` | `(since, until)` | Commits i vinduet, som korte emnelinjer. | [src](../../../core/services/decision_evidence.py#L192) |
| function | `_foelelses_uddrag` | `(tekst, *, foer=…, efter=…)` | Vinduet OMKRING markøren — ikke begyndelsen af svaret. | [src](../../../core/services/decision_evidence.py#L215) |
| function | `_foelelses_traef` | `(uddrag)` | De uddrag der nævner en indre tilstand. Se ``_FOLELSE_MARKOER``. | [src](../../../core/services/decision_evidence.py#L232) |
| function | `_normalisér_ord` | `(tekst)` | Tekst → ordrække, lowercase, uden tegnsætning. Ren funktion. | [src](../../../core/services/decision_evidence.py#L247) |
| function | `_citat_traef` | `(bjoern_tekster, mine_tekster)` | Hvilke af Bjørns beskeder har et genkendeligt uddrag i mine svar? | [src](../../../core/services/decision_evidence.py#L252) |
| function | `_messages_since` | `(since, until, workspace=…)` | Indgående beskeder i vinduet — tvillingen til ``_own_words_since``. | [src](../../../core/services/decision_evidence.py#L279) |
| function | `_own_words_since` | `(since, until, workspace=…)` | Mine egne synlige svar i vinduet — kanalen hvor «sig det højt» står. | [src](../../../core/services/decision_evidence.py#L345) |
| function | `_signals_since` | `(since, until)` | Beslutnings-triggere der fyrede i vinduet — instrumentets puls. | [src](../../../core/services/decision_evidence.py#L394) |
| function | `_inner_state_since` | `(since, until)` | Den indre tilstand, som runtime selv skrev den ned i vinduet. | [src](../../../core/services/decision_evidence.py#L434) |
| function | `gather_evidence` | `(*, since, until=…, workspace=…, decision_id=…, task_id=…)` | Saml regnskabet for vinduet. Returnerer også en kompakt tekst. | [src](../../../core/services/decision_evidence.py#L464) |
| function | `channel_has_data` | `(evidence, channel)` | Har den kanal dommen hviler på faktisk data i vinduet? | [src](../../../core/services/decision_evidence.py#L607) |
| function | `_scope_navne` | `(scope_tools)` | Beslutningens værktøjs-scope som et sæt navne. Tomt = uden scope. | [src](../../../core/services/decision_evidence.py#L622) |
| function | `_kanal_haendelser` | `(evidence, channel)` | De konkrete hændelser i ÉN kanal — det et anker må pege på. | [src](../../../core/services/decision_evidence.py#L638) |
| function | `anchor_matches_evidence` | `(evidence, anchor, *, channel=…, scope_tools=…)` | Findes dommens anker som en konkret hændelse i den valgte kanal? | [src](../../../core/services/decision_evidence.py#L673) |
| function | `evidence_permits_verdict` | `(verdict, evidence, *, channel=…, anchor=…, scope_tools=…)` | Nedgradér en dom der ikke har dækning i regnskabet. | [src](../../../core/services/decision_evidence.py#L717) |

## `core/services/decision_gate.py`
_Decision gate — pre-execution decision conflict detection._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_scope_tillader` | `(decision, tool_name)` | Gælder beslutningen dette værktøj? Manglende scope = alle værktøjer. | [src](../../../core/services/decision_gate.py#L35) |
| function | `check_decision_gate` | `(tool_name, tool_args=…, user_message=…)` | Check if a tool call conflicts with active decisions. | [src](../../../core/services/decision_gate.py#L73) |
| function | `_aldrig_maalt_er_svag` | `(decision_id, brud)` | Har en beslutning uden måling et brud-mønster i vinduet? | [src](../../../core/services/decision_gate.py#L201) |
| function | `directive_har_maal` | `(directive)` | Kan `_detect_conflict` overhovedet finde et mål i dette direktiv? | [src](../../../core/services/decision_gate.py#L211) |
| function | `ejeren_har_sagt_alligevel` | `(user_message)` | Har BRUGEREN sagt «alligevel» i sin egen besked? | [src](../../../core/services/decision_gate.py#L233) |
| function | `evaluate_decision_conflict` | `(tool_name, tool_args=…, user_message=…)` | Graderet decision-conflict. Returnerer (severity, reason): | [src](../../../core/services/decision_gate.py#L249) |
| function | `_build_context` | `(tool_name, tool_args, user_message)` | Build conflict context from the proposed action, not the whole request. | [src](../../../core/services/decision_gate.py#L374) |
| function | `_helt_ord` | `(maal, tekst)` | Delstreng var for loest: «findes» ramte ogsaa «genfindes» og «befindes». | [src](../../../core/services/decision_gate.py#L441) |
| function | `_detect_conflict` | `(directive, context, decision)` | Detect if the context conflicts with a decision directive. | [src](../../../core/services/decision_gate.py#L446) |

## `core/services/decision_ghosts.py`
_Decision Ghosts — de veje der blev fravalgt, og dem der holdt._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_load` | `()` | — | [src](../../../core/services/decision_ghosts.py#L58) |
| function | `_save` | `(data)` | — | [src](../../../core/services/decision_ghosts.py#L70) |
| function | `_vaelg` | `(poster, felt)` | Den mest saliente — eller den nyeste hvis ingen har et maalt tal. | [src](../../../core/services/decision_ghosts.py#L77) |
| function | `record_rejected_path` | `(decision, reason, alternative, regret_potential=…)` | Gem en vej der blev fravalgt eller brudt. | [src](../../../core/services/decision_ghosts.py#L91) |
| function | `record_confirmed_path` | `(decision, outcome, key_factor=…, success_echo=…)` | Gem en beslutning der holdt. `success_echo` er `adherence_score`. | [src](../../../core/services/decision_ghosts.py#L113) |
| function | `record_reaffirmed_decision` | `(decision_id, title, verdict, adherence_score=…)` | Kaldes fra `behavioral_decisions.review_decision`. | [src](../../../core/services/decision_ghosts.py#L128) |
| function | `record_broken_decision` | `(decision_id, title, adherence_score=…, note=…)` | En brudt beslutning er den rigtige kilde til en fortrydelse. | [src](../../../core/services/decision_ghosts.py#L145) |
| function | `describe_ghost_decision` | `()` | — | [src](../../../core/services/decision_ghosts.py#L163) |
| function | `describe_success_echo` | `()` | — | [src](../../../core/services/decision_ghosts.py#L171) |
| function | `format_decision_ghost_for_prompt` | `()` | — | [src](../../../core/services/decision_ghosts.py#L179) |
| function | `format_decision_echo_for_prompt` | `()` | — | [src](../../../core/services/decision_ghosts.py#L184) |
| function | `reset_decision_ghosts` | `()` | — | [src](../../../core/services/decision_ghosts.py#L189) |
| function | `build_decision_ghosts_surface` | `()` | — | [src](../../../core/services/decision_ghosts.py#L193) |

## `core/services/decision_log.py`
_Decision Log — records high-stakes decisions with context, options, and rationale._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `record_decision` | `(*, title, context=…, options=…, decision=…, why=…, refs=…)` | Record a decision in the log. | [src](../../../core/services/decision_log.py#L20) |
| function | `build_decision_log_surface` | `()` | — | [src](../../../core/services/decision_log.py#L50) |

## `core/services/decision_review_daemon.py`
_Decision review daemon — closes the adherence loop automatically._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_record_own_state` | `(result)` | Skriv tick'ets eget spor til DAEMON_STATE — uafhængigt af returvejen. | [src](../../../core/services/decision_review_daemon.py#L34) |
| function | `tick_decision_review_daemon` | `()` | Daemon tick: review overdue behavioral decisions. | [src](../../../core/services/decision_review_daemon.py#L55) |

## `core/services/decision_review_prompter.py`
_Decision review prompter — closes the adherence loop._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_dedup_gate_enabled` | `()` | Er 24t-skip-gaten aktiv? Default TRUE (den reducerede, tilsigtede adfærd). | [src](../../../core/services/decision_review_prompter.py#L44) |
| function | `_last_review_time` | `(decision)` | Nyeste review-tidspunkt for en beslutning. | [src](../../../core/services/decision_review_prompter.py#L53) |
| function | `_vindue_start` | `(decision, now)` | Nedre grænse for regnskabet — beslutningen kan ikke dømmes på tiden før den. | [src](../../../core/services/decision_review_prompter.py#L92) |
| function | `_build_review_prompt` | `(decision, evidence=…)` | — | [src](../../../core/services/decision_review_prompter.py#L117) |
| function | `_parse_review` | `(text)` | Læs dommen. Returnerer (verdict, channel, reasoning) — eller None. | [src](../../../core/services/decision_review_prompter.py#L154) |
| function | `_parse_anchor` | `(text)` | Læs ANCHOR-linjen — det konkrete uddrag af regnskabet dommen hviler på. | [src](../../../core/services/decision_review_prompter.py#L190) |
| function | `review_pending_decisions` | `(*, max_reviews=…)` | Run the review loop. Returns counts. | [src](../../../core/services/decision_review_prompter.py#L209) |

## `core/services/decision_signal_staging.py`
_Efemer staging af decision-signals til model-kontekst (2026-07-04 runaway-fix)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `compose_signal_note` | `(decision_id, trigger_name, context_summary)` | Den efemere note modellen ser næste runde (omgivet af blanke linjer). | [src](../../../core/services/decision_signal_staging.py#L22) |
| function | `stage_signal` | `(active, decision_id, note, *, cap=…)` | Dedup pr. decision-id (erstat, akkumulér ALDRIG) + cap antal distinkte | [src](../../../core/services/decision_signal_staging.py#L30) |
| function | `compose_exchange_text` | `(base_parts, active)` | Assistant-turen til næste rundes model-input = det ægte svar (`base_parts`) | [src](../../../core/services/decision_signal_staging.py#L46) |

## `core/services/decision_signal_telemetry.py`
_Decision-signal telemetry — track whether decision signals get heeded._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_load` | `()` | — | [src](../../../core/services/decision_signal_telemetry.py#L70) |
| function | `_save` | `(data)` | — | [src](../../../core/services/decision_signal_telemetry.py#L82) |
| function | `record_surface` | `(*, decision_id, trigger_name, session_id=…, at=…)` | Record a decision_signal.fired surface for later heed-tracking. | [src](../../../core/services/decision_signal_telemetry.py#L117) |
| function | `record_heed` | `(*, tool, session_id=…, at=…)` | Mark recent surfaces as heeded if they match the reaction window. | [src](../../../core/services/decision_signal_telemetry.py#L155) |
| function | `sweep_expired_surfaces` | `()` | Mark surfaces as ignored once they pass window+grace with no heed. | [src](../../../core/services/decision_signal_telemetry.py#L199) |
| function | `get_telemetry_summary` | `(*, hours=…)` | Aggregate over the lookback window. `heed_rate` is reaction latency only. | [src](../../../core/services/decision_signal_telemetry.py#L229) |
| function | `_poll_db_for_events` | `()` | Poll events table for decision_signal.fired and tool.completed. | [src](../../../core/services/decision_signal_telemetry.py#L272) |
| function | `subscribe` | `()` | Start the DB-polling telemetry listener. Idempotent per process. | [src](../../../core/services/decision_signal_telemetry.py#L341) |
| function | `telemetry_section` | `()` | Render telemetry as awareness section. Only when >= 5 surfaces/24h. | [src](../../../core/services/decision_signal_telemetry.py#L354) |
| function | `build_decision_signal_telemetry_surface` | `()` | MC surface — read-only meta-projection. | [src](../../../core/services/decision_signal_telemetry.py#L372) |
| function | `_emit_decision_signal_telemetry_event` | `(kind, payload=…)` | Defensive scoped event emitter. | [src](../../../core/services/decision_signal_telemetry.py#L387) |

## `core/services/decision_signals.py`
_Decisions-as-signals: per-turn evaluation of behavioral decisions._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `TriggerContext` | `` | Snapshot of state available to a trigger function. | [src](../../../core/services/decision_signals.py#L25) |
| class | `TriggerSpec` | `` | — | [src](../../../core/services/decision_signals.py#L38) |
| class | `FiredDecision` | `` | — | [src](../../../core/services/decision_signals.py#L46) |
| function | `register` | `(name, fire_fn, *, cooldown_seconds=…, cooldown_turns=…)` | — | [src](../../../core/services/decision_signals.py#L64) |
| function | `_active_decisions_with_triggers` | `()` | Return active decisions that have a trigger_name set. | [src](../../../core/services/decision_signals.py#L81) |
| function | `_read_last_fired` | `(decision_id)` | — | [src](../../../core/services/decision_signals.py#L97) |
| function | `_read_last_fired_seq` | `(decision_id)` | — | [src](../../../core/services/decision_signals.py#L111) |
| function | `_write_last_fired` | `(decision_id, iso_ts)` | — | [src](../../../core/services/decision_signals.py#L125) |
| function | `_write_last_fired_seq` | `(decision_id, seq, iso_ts)` | — | [src](../../../core/services/decision_signals.py#L140) |
| function | `_cooldown_active` | `(spec, decision_id, ctx)` | — | [src](../../../core/services/decision_signals.py#L155) |
| function | `_publish_fired_event` | `(*, decision_id, trigger_name, ctx)` | — | [src](../../../core/services/decision_signals.py#L176) |
| function | `evaluate_decision_triggers` | `(ctx)` | Evaluate all active decisions with triggers; return those that fire. | [src](../../../core/services/decision_signals.py#L190) |
| function | `fired_decisions_section` | `(ctx)` | Build the [FIRED_DECISIONS] section text. None if nothing fired. | [src](../../../core/services/decision_signals.py#L289) |
| function | `build_trigger_context` | `(*, user_message=…, session_id=…, run_id=…, consecutive_tool_only_rounds=…, recent_tool_calls=…, recent_assistant_text=…, agentic_round_seq=…)` | Build a TriggerContext from explicit fields. Used in tests and as | [src](../../../core/services/decision_signals.py#L314) |
| function | `get_current_trigger_context_or_build` | `(*, user_message=…, session_id=…)` | Return the bound ContextVar if set, else build a minimal fallback. | [src](../../../core/services/decision_signals.py#L338) |
| function | `bind_context` | `(ctx)` | Bind the per-run TriggerContext. Caller must reset_token after use. | [src](../../../core/services/decision_signals.py#L353) |
| function | `reset_context` | `(token)` | — | [src](../../../core/services/decision_signals.py#L358) |

## `core/services/decision_weight.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `classify_decision_weight` | `(action_description)` | Score an action description on a 1–4 risk scale. | [src](../../../core/services/decision_weight.py#L35) |

## `core/services/decisions_journal.py`
_Decisions Journal — moralsk beslutnings-log (extension of decision_log)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_tokens` | `(text)` | — | [src](../../../core/services/decisions_journal.py#L34) |
| function | `_fingerprint` | `(title, decision)` | — | [src](../../../core/services/decisions_journal.py#L38) |
| function | `create_decision_record` | `(*, title, context, options, decision, why, regrets=…, refs=…)` | Journalize a decision. Required: title, decision, why. | [src](../../../core/services/decisions_journal.py#L42) |
| function | `capture_decision_signal` | `(*, event_type, payload, refs=…, strong_signal=…, user_confirmed=…)` | Capture an automatic decision-signal from runtime events. | [src](../../../core/services/decisions_journal.py#L107) |
| function | `find_relevant_decisions` | `(query, *, limit=…)` | Token-overlap search: find decisions matching the query. | [src](../../../core/services/decisions_journal.py#L177) |
| function | `build_decisions_journal_surface` | `()` | MC surface for decisions journal (extension view vs decision_log's basic view). | [src](../../../core/services/decisions_journal.py#L198) |

## `core/services/deep_analyzer.py`
_Deep Analyzer — scoped kodebase-introspection._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `SelectedFile` | `` | — | [src](../../../core/services/deep_analyzer.py#L43) |
| function | `_keywords` | `(chunks)` | — | [src](../../../core/services/deep_analyzer.py#L50) |
| function | `_file_score` | `(path, keywords)` | Score a file by filename + path match against keywords. | [src](../../../core/services/deep_analyzer.py#L59) |
| function | `_scan_repo` | `(*, root, paths, keywords, max_files, max_file_bytes, max_total_bytes)` | — | [src](../../../core/services/deep_analyzer.py#L68) |
| function | `_is_ignored` | `(path, root)` | — | [src](../../../core/services/deep_analyzer.py#L133) |
| function | `_find_first_keyword_line` | `(lines, keywords)` | — | [src](../../../core/services/deep_analyzer.py#L144) |
| function | `_build_outline` | `(*, goal, question_set, max_sections)` | — | [src](../../../core/services/deep_analyzer.py#L154) |
| function | `_build_findings` | `(*, scope, selected, keywords, max_findings=…)` | — | [src](../../../core/services/deep_analyzer.py#L169) |
| function | `_build_risks` | `(findings)` | — | [src](../../../core/services/deep_analyzer.py#L221) |
| function | `_build_next_steps` | `(*, findings, scope)` | — | [src](../../../core/services/deep_analyzer.py#L241) |
| function | `run_deep_analysis` | `(*, goal, scope=…, paths=…, question_set=…, repo_root=…, max_files=…, max_file_bytes=…, max_total_bytes=…, max_sections=…)` | Run a scoped deep analysis. Returns {summary, findings, risks, next_steps, meta}. | [src](../../../core/services/deep_analyzer.py#L252) |
| function | `build_deep_analyzer_surface` | `()` | MC surface — deep analyzer is stateless but advertises capability + recent runs. | [src](../../../core/services/deep_analyzer.py#L318) |
| function | `evidence_paths_exist` | `(result, repo_root=…)` | Verify all evidence paths referenced in findings actually exist. | [src](../../../core/services/deep_analyzer.py#L334) |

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
| function | `iter_messages_stream_events` | `(*, messages, model=…, provider=…, base_url=…, api_key=…, api_key_env=…, tools=…, tool_choice=…, thinking_mode=…, reasoning_effort=…, max_tokens=…, temperature=…, top_p=…, stop_sequences=…, timeout_seconds=…, source_profile=…, strict_capabilities=…, record_budget=…, lane=…, run_id=…)` | Stream en DeepSeek ``/v1/messages`` SSE-forespørgsel til normaliserede events. | [src](../../../core/services/deepseek_messages_adapter.py#L211) |
| class | `DeepSeekMessagesFollowupAdapter` | `` | ``FollowupAdapter`` til DeepSeeks officielle Anthropic Messages-rute (``deepseek-official``). | [src](../../../core/services/deepseek_messages_adapter.py#L433) |
| method | `DeepSeekMessagesFollowupAdapter.__init__` | `(self, *, provider_id=…, base_url=…, api_key_env=…)` | — | [src](../../../core/services/deepseek_messages_adapter.py#L438) |
| method | `DeepSeekMessagesFollowupAdapter._serialize_exchanges` | `(self, exchanges)` | Omsæt ``ToolExchange``-liste til beskeder der bevarer native ``thinking``-blokke. | [src](../../../core/services/deepseek_messages_adapter.py#L449) |
| method | `DeepSeekMessagesFollowupAdapter.stream_followup` | `(self, *, model, base_messages, exchanges, tool_definitions=…, round_index=…, thinking_mode=…, temperature=…, top_p=…, tool_choice=…, run_id=…, session_id=…, autonomous=…, trailing_messages=…)` | — | [src](../../../core/services/deepseek_messages_adapter.py#L504) |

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

## `core/services/deletion_quarantine.py`
_Crash recovery for owner file deletion. No authority from filename patterns._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_prefix` | `(owner)` | — | [src](../../../core/services/deletion_quarantine.py#L21) |
| function | `_identity` | `(path)` | — | [src](../../../core/services/deletion_quarantine.py#L27) |
| function | `_forget` | `(key, raw)` | — | [src](../../../core/services/deletion_quarantine.py#L34) |
| function | `_quarantine` | `(path, operation)` | — | [src](../../../core/services/deletion_quarantine.py#L40) |
| function | `remove` | `(owner, path, expected, *, final)` | Reserve this exact file and operation, then verify the file actually moved. | [src](../../../core/services/deletion_quarantine.py#L44) |
| function | `recover` | `(owner, *, final=…)` | Return unresolved operation count. Never discover files by scanning a directory. | [src](../../../core/services/deletion_quarantine.py#L87) |

## `core/services/deletion_undo.py`
_7-dages fortrydelsesarkiv for ALMINDELIG sletning (P1, beslutning 26/12-2026)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_owner_lock_path` | `(user_id)` | Låsefil pr. ejer i state-mappen — navnet er en hash, så uid ikke står i filnavnet. | [src](../../../core/services/deletion_undo.py#L37) |
| function | `owner_restore_lock` | `(user_id)` | Fælles lås pr. ejer omkring HELE restore og HELE sletning (inkl. endelig). | [src](../../../core/services/deletion_undo.py#L45) |
| class | `DeletionPaused` | `` | Fremtidige sletninger er stoppet af flaget. Allerede slettede data påvirkes ikke. | [src](../../../core/services/deletion_undo.py#L81) |
| function | `deletions_paused` | `()` | Flaget kan kun STOPPE sletninger. Fravær/læsefejl = ikke sat. | [src](../../../core/services/deletion_undo.py#L85) |
| function | `assert_deletions_allowed` | `()` | — | [src](../../../core/services/deletion_undo.py#L94) |
| function | `_now` | `()` | — | [src](../../../core/services/deletion_undo.py#L99) |
| function | `_iso` | `(dt)` | — | [src](../../../core/services/deletion_undo.py#L103) |
| function | `ensure_table` | `(conn)` | — | [src](../../../core/services/deletion_undo.py#L107) |
| function | `encryption_key` | `(user_id)` | Ejerens nøgle til arkiv-kryptering. Kaldes FØR transaktionen: get_user_key læser DB. | [src](../../../core/services/deletion_undo.py#L122) |
| function | `_enc` | `(value)` | — | [src](../../../core/services/deletion_undo.py#L137) |
| function | `_dec` | `(value)` | — | [src](../../../core/services/deletion_undo.py#L141) |
| function | `_encrypt_payload` | `(payload, key)` | — | [src](../../../core/services/deletion_undo.py#L145) |
| function | `_decrypt_payload` | `(stored, key)` | — | [src](../../../core/services/deletion_undo.py#L150) |
| function | `snapshot_rows` | `(conn, table, where_sql, params=…)` | Kopi af de rækker en sletning er ved at fjerne. ``None`` = tabellen findes ikke / ingen rækker. | [src](../../../core/services/deletion_undo.py#L159) |
| function | `archive` | `(conn, user_id, layer, *, tables=…, files=…, key=…)` | Gem en fortrydelseskopi i CALLERENS transaktion (atomisk med sletningen). | [src](../../../core/services/deletion_undo.py#L169) |
| class | `DeletionStopped` | `` | Almindelig sletning stoppet FØR datatab: den krævede krypterede fortrydelseskopi kunne ikke sikres. | [src](../../../core/services/deletion_undo.py#L199) |
| method | `DeletionStopped.__init__` | `(self, reason, *, layer=…, detail=…)` | — | [src](../../../core/services/deletion_undo.py#L206) |
| function | `archive_or_stop` | `(conn, user_id, layer, *, tables=…, files=…, key=…)` | Arkivér i kalderens transaktion — eller STOP før datatab. | [src](../../../core/services/deletion_undo.py#L218) |
| function | `_has_table` | `(conn)` | — | [src](../../../core/services/deletion_undo.py#L239) |
| function | `purge_expired` | `(conn, now=…)` | Fjern kopier hvis 7 dage er gået. Kaldes ved hver arkivering/fortryd og kan kaldes af en planlægger. | [src](../../../core/services/deletion_undo.py#L243) |
| function | `purge_user` | `(conn, user_id)` | ENDELIG sletning: fjern ALLE kopier for brugeren straks og ophæv resten af fortrydelsesperioden. | [src](../../../core/services/deletion_undo.py#L250) |
| function | `pending_for` | `(conn, user_id, now=…)` | — | [src](../../../core/services/deletion_undo.py#L257) |
| function | `restore_user` | `(user_id, *, now=…)` | Fortryd: genindsæt arkiverede base-rækker/filer (``INSERT OR IGNORE``, overskriver aldrig nyere data). | [src](../../../core/services/deletion_undo.py#L266) |
| function | `_restore_user_rows` | `(user_id, *, now=…)` | — | [src](../../../core/services/deletion_undo.py#L287) |
| function | `_restore_file` | `(path, text)` | Skriv kun hvis filen i dag er tom/mangler — fortryd må aldrig overskrive nyere indhold. | [src](../../../core/services/deletion_undo.py#L353) |
| function | `_hash_file` | `(path)` | — | [src](../../../core/services/deletion_undo.py#L399) |
| function | `file_fingerprint` | `(path)` | SHA-256 af filens rå bytes, eller None hvis den ikke kan læses. | [src](../../../core/services/deletion_undo.py#L407) |
| function | `archive_fingerprints` | `(paths)` | Fingerprint for hver eksisterende variant (plaintext og ``.enc``) af de logiske stier. | [src](../../../core/services/deletion_undo.py#L415) |
| function | `_restore_quarantine` | `(quarantine, target)` | Læg den flyttede fil tilbage på ``target`` uden at overskrive noget. | [src](../../../core/services/deletion_undo.py#L426) |

## `core/services/delivery_verdict.py`
_Semantisk leverancevurdering — blev opgaven løst, ikke bare afsluttet._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_er_testfil` | `(sti)` | — | [src](../../../core/services/delivery_verdict.py#L138) |
| function | `_test_uddrag` | `(root, changed_files)` | Læs et uddrag af de ændrede TESTFILER. Kaster aldrig. | [src](../../../core/services/delivery_verdict.py#L143) |
| function | `_anden_kodetilstand` | `(a, b)` | Om to målinger er taget på forskellige kodetilstande. | [src](../../../core/services/delivery_verdict.py#L174) |
| function | `assess_test_state` | `(tests)` | Afgør testtilstanden TIDSLIGT: seneste verificerede udfald pr. testidentitet. | [src](../../../core/services/delivery_verdict.py#L193) |
| function | `gather_delivery_evidence` | `(*, mandate, provider, model, delivery_text, changed_files=…, files_measured=…, test_results=…, unresolved_actions=…, read_evidence=…, stream_parsed=…, root=…)` | Saml de fakta dommen skal bygge på. Kaster aldrig. | [src](../../../core/services/delivery_verdict.py#L290) |
| function | `_evidensblok` | `(ev)` | Den målte evidens som tekst — uden at gøre et fravær til et nul. | [src](../../../core/services/delivery_verdict.py#L341) |
| function | `_som_data` | `(tekst)` | Pak tekst fra agenten eller et værktøj ind som DATA. | [src](../../../core/services/delivery_verdict.py#L442) |
| function | `_prompt` | `(ev)` | — | [src](../../../core/services/delivery_verdict.py#L457) |
| function | `_judge_cap_usd` | `()` | Dommerens dagsloft. Kaster hvis konfigurationen ikke kan læses. | [src](../../../core/services/delivery_verdict.py#L536) |
| function | `_judge_spend_today` | `()` | Dommerens EGET bogførte forbrug i dag — målt på dens egen lane. | [src](../../../core/services/delivery_verdict.py#L545) |
| function | `judge_budget_state` | `()` | Har dommeren et godkendt budget at betale af? Fail-closed. | [src](../../../core/services/delivery_verdict.py#L563) |
| function | `_ollama_base_url` | `()` | Ollamas adresse. Kan overstyres med env, ellers husets egen helper. | [src](../../../core/services/delivery_verdict.py#L593) |
| function | `_ollama_model_is_local` | `(model)` | Er modellen faktisk hentet ned på daemonen — eller er den en fjern-proxy? | [src](../../../core/services/delivery_verdict.py#L607) |
| function | `judge_provider_is_free` | `()` | Kører dommeren på en model der ikke trækker penge ud af huset? | [src](../../../core/services/delivery_verdict.py#L637) |
| function | `_call_judge_ollama` | `(prompt, *, timeout_s)` | Kald dommeren på ollama-daemonen og bogfør kaldet på dens egen lane. | [src](../../../core/services/delivery_verdict.py#L665) |
| function | `_call_judge_model` | `(prompt, *, timeout_s)` | Kald dommer-modellen med loftet sat på selve HTTP-forbindelsen. | [src](../../../core/services/delivery_verdict.py#L725) |
| function | `judge_delivery` | `(evidence, *, timeout_s=…)` | Afgiv dom over leverancen. Kaster ALDRIG. | [src](../../../core/services/delivery_verdict.py#L765) |
| function | `_dom` | `(verdict, reason, ekstra)` | — | [src](../../../core/services/delivery_verdict.py#L840) |
| function | `_rediger_grundlag` | `(data)` | Maskér hemmeligheder i grundlaget, før det forlader dommeren. | [src](../../../core/services/delivery_verdict.py#L856) |
| function | `durabel_evidens` | `(ev)` | Det grundlag dommen byggede på, i en form der kan gemmes og læses igen. | [src](../../../core/services/delivery_verdict.py#L897) |
| function | `delivery_verdict_for_cli_run` | `(*, mandate, provider, model, delivery_text, tool_uses=…, tool_results=…, stream_parsed=…, changed_files=…, files_measured=…, root=…)` | Kør hele kæden: mål → spørg → svar. Kaster aldrig. | [src](../../../core/services/delivery_verdict.py#L960) |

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

## `core/services/derived_data_erasure.py`
_Afledte lag under sletning (P1, plan 26/12-2026). Bruges AF de eksisterende deleters i_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_has` | `(conn, table)` | — | [src](../../../core/services/derived_data_erasure.py#L52) |
| function | `_cols` | `(conn, table)` | — | [src](../../../core/services/derived_data_erasure.py#L56) |
| function | `_chunks` | `(items, n=…)` | — | [src](../../../core/services/derived_data_erasure.py#L60) |
| function | `owned_session_ids` | `(conn, uid)` | Sessioner brugeren ejer. En session ejet af en ANDEN ikke-tom ejer medtages aldrig. | [src](../../../core/services/derived_data_erasure.py#L65) |
| function | `_own_runs_sql` | `(conn)` | SQL-fragment (parameter ``:u``) over brugerens run-id'er. | [src](../../../core/services/derived_data_erasure.py#L85) |
| function | `_withdraw_runtime_candidates` | `(conn, where_sql, params)` | — | [src](../../../core/services/derived_data_erasure.py#L97) |
| function | `_minimal_payload` | `(raw)` | — | [src](../../../core/services/derived_data_erasure.py#L108) |
| function | `minimize_events` | `(conn, session_ids)` | Events der nævner et EJET session_id beholder kun minimal historik (kind, tidspunkt, id'er) — ingen | [src](../../../core/services/derived_data_erasure.py#L122) |
| function | `erase_session_derived` | `(conn, uid, session_ids)` | Afledt af brugerens samtaler. Kaldes FØR baserækkerne slettes. Returnerer tællere + Chroma-oprydning | [src](../../../core/services/derived_data_erasure.py#L143) |
| function | `erase_chroma_for_sessions` | `(session_ids)` | Fjern brugerens episoder i BEGGE Chroma-lagre (``experience_substrate`` og ``experience_episodes``). | [src](../../../core/services/derived_data_erasure.py#L174) |
| function | `erase_sense_derived` | `(conn, uid)` | — | [src](../../../core/services/derived_data_erasure.py#L212) |
| function | `erase_brain_derived` | `(conn, uid)` | Afledt af brugerens brain-poster/runs. Kaldes FØR private_brain_records slettes. | [src](../../../core/services/derived_data_erasure.py#L224) |
| function | `erasure_workspace_dir` | `(uid)` | ``workspace_dir(uid)``, men også for en TOMBSTONET konto med et erasure-job. | [src](../../../core/services/derived_data_erasure.py#L302) |
| function | `daily_memory_files` | `(uid)` | Plaintext-stierne (uden .enc) for ``workspaces/<user>/memory/daily/*`` — begge former findes på disk. | [src](../../../core/services/derived_data_erasure.py#L328) |
| function | `read_daily_snapshot` | `(uid)` | — | [src](../../../core/services/derived_data_erasure.py#L348) |
| function | `read_daily_snapshot_strict` | `(uid)` | Som ``read_daily_snapshot``, men en ulaeselig fil STOPPER i stedet for at blive sprunget over. | [src](../../../core/services/derived_data_erasure.py#L361) |
| function | `erase_daily_files` | `(uid, *, fingerprints=…, final=…)` | Fjern daglige noter. Almindelig sletning rammer KUN den arkiverede version | [src](../../../core/services/derived_data_erasure.py#L382) |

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
| function | `_json_runner` | `(timeout_s)` | Kør målefilerne med BÅDE text- og JSON-reporter. | [src](../../../core/services/desk_pacing_capability.py#L114) |
| function | `parse_maalinger` | `(data)` | Aggreger vitest-JSON til ét resultat pr. domæne. Ren funktion. | [src](../../../core/services/desk_pacing_capability.py#L150) |
| function | `measure` | `(*, runner=…, timeout_s=…, koersel=…)` | Kør målingen. Skriver intet. | [src](../../../core/services/desk_pacing_capability.py#L220) |
| function | `record` | `(*, runner=…, timeout_s=…, koersel=…)` | Mål og skriv hvert domæne ind. Ét kald = op til fire målte sandheder. | [src](../../../core/services/desk_pacing_capability.py#L266) |

## `core/services/desk_render_capability.py`
_Desk render capabilities — fra gæt til måling._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_standard_runner` | `(timeout_s)` | Kør browser-målingerne. Returnerer (exit-kode, samlet output). | [src](../../../core/services/desk_render_capability.py#L82) |
| function | `koer_suiten` | `(timeout_s=…)` | Kør HELE desk-suiten ÉN gang og returnér (exit-kode, text, JSON). | [src](../../../core/services/desk_render_capability.py#L93) |
| function | `parse_vitest` | `(output)` | Læs vitest-opsummeringen. Ren funktion — testbar uden browser. | [src](../../../core/services/desk_render_capability.py#L148) |
| function | `measure` | `(*, runner=…, timeout_s=…, koersel=…)` | Kør målingen og returnér en MÅLT confidence. Skriver intet. | [src](../../../core/services/desk_render_capability.py#L197) |
| function | `record` | `(*, runner=…, timeout_s=…, koersel=…)` | Mål og skriv resultatet ind i domænet. Ét kald = én målt sandhed. | [src](../../../core/services/desk_render_capability.py#L282) |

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
| function | `_is_about_self` | `(summary)` | Er linjen en læring om MIG — ikke en note om en tredjeparts sag? | [src](../../../core/services/development_ritual.py#L92) |
| function | `gather_material` | `(*, limit=…)` | Hvad har han lært om sig selv den seneste uge? | [src](../../../core/services/development_ritual.py#L105) |
| function | `build_paragraph` | `(material)` | Ét afsnit om ugen. Tom streng når der ikke er noget at sige. | [src](../../../core/services/development_ritual.py#L134) |
| function | `current_focus` | `(workspace_dir)` | Den nyeste `## Udvikling`-linje — hans aktive udviklingsfokus. | [src](../../../core/services/development_ritual.py#L145) |
| function | `propose` | `(*, now=…)` | Stil ugens udviklings-forslag. Ét ad gangen — aldrig to i kø. | [src](../../../core/services/development_ritual.py#L162) |
| function | `veto` | `(*, reason=…)` | Bjørn sagde fra. Forslaget droppes, intet skrives. | [src](../../../core/services/development_ritual.py#L190) |
| function | `apply_if_due` | `(*, now=…)` | Skriv forslaget når vetoperioden er udløbet. Tavshed er et ja. | [src](../../../core/services/development_ritual.py#L200) |
| function | `run_development_ritual` | `(*, force=…, now=…)` | Ugentligt: stil forslaget. Dagligt: skriv det der har ligget 24 timer. | [src](../../../core/services/development_ritual.py#L229) |
| function | `build_development_ritual_surface` | `()` | — | [src](../../../core/services/development_ritual.py#L251) |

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
| function | `create_pairing` | `(user_id, role=…, *, now=…, canonical_generation=…, principal=…)` | Opret en pairing-kode for en (autentificeret) bruger. Returnerer {code, expires_in}. | [src](../../../core/services/device_pairing.py#L34) |
| function | `redeem` | `(code, *, navn=…, platform=…, now=…)` | Indløs en pairing-kode (engangs) → udsted friskt token. None hvis ukendt/udløbet. | [src](../../../core/services/device_pairing.py#L59) |
| function | `status` | `(code, *, now=…)` | Status på en pairing-kode (til desktop-poll): redeemed | pending | expired. | [src](../../../core/services/device_pairing.py#L97) |
| class | `TotpFejl` | `` | Parring afvist: ingen totrinsbekræftelse sat op, forkert kode eller for mange forsøg. | [src](../../../core/services/device_pairing.py#L111) |
| method | `TotpFejl.__init__` | `(self, besked, kode)` | — | [src](../../../core/services/device_pairing.py#L114) |
| function | `kraev_totp` | `(user_id, kode)` | Codex kræver MFA for at forbinde en enhed; vi kræver brugerens TOTP. | [src](../../../core/services/device_pairing.py#L119) |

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
| function | `location_for` | `(user_id)` | Bedst-kendte lokation for en bruger på tværs af enheder (til geo-tools). | [src](../../../core/services/device_presence.py#L395) |
| function | `debug_snapshot` | `(user_id)` | Diagnostik: live presence-tilstande + rank-resultat for én bruger. | [src](../../../core/services/device_presence.py#L415) |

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
| function | `track_diary_synthesis_signals_for_visible_turn` | `(*, session_id, run_id)` | — | [src](../../../core/services/diary_synthesis_signal_tracking.py#L22) |
| function | `refresh_diary_synthesis_signal_statuses` | `()` | — | [src](../../../core/services/diary_synthesis_signal_tracking.py#L56) |
| function | `build_diary_synthesis_signal_surface` | `(*, limit=…)` | — | [src](../../../core/services/diary_synthesis_signal_tracking.py#L60) |
| function | `_extract_candidate_for_run` | `(*, run_id)` | — | [src](../../../core/services/diary_synthesis_signal_tracking.py#L64) |
| function | `_latest_carried_witness` | `()` | — | [src](../../../core/services/diary_synthesis_signal_tracking.py#L126) |
| function | `_latest_chronicle_brief` | `()` | — | [src](../../../core/services/diary_synthesis_signal_tracking.py#L136) |
| function | `_latest_self_narrative_continuity` | `()` | — | [src](../../../core/services/diary_synthesis_signal_tracking.py#L143) |
| function | `_latest_metabolism_or_release` | `()` | — | [src](../../../core/services/diary_synthesis_signal_tracking.py#L150) |
| function | `_is_machine_identifier` | `(value, sig=…)` | Return True if *value* is a run-id, session-id, UUID, hex token, or placeholder. | [src](../../../core/services/diary_synthesis_signal_tracking.py#L195) |
| function | `_slugify_focus` | `(text)` | — | [src](../../../core/services/diary_synthesis_signal_tracking.py#L219) |
| function | `_truncate_focus` | `(text, limit=…)` | — | [src](../../../core/services/diary_synthesis_signal_tracking.py#L225) |
| function | `_extract_signal_focus_text` | `(sig)` | Extract human-readable focus text from a signal, rejecting run/session IDs. | [src](../../../core/services/diary_synthesis_signal_tracking.py#L232) |
| function | `_diary_focus` | `(*signals)` | — | [src](../../../core/services/diary_synthesis_signal_tracking.py#L283) |
| function | `_diary_state` | `(*signals)` | — | [src](../../../core/services/diary_synthesis_signal_tracking.py#L303) |
| function | `_extract_release_state` | `(metabolism)` | — | [src](../../../core/services/diary_synthesis_signal_tracking.py#L324) |
| function | `_diary_weight` | `(*signals)` | — | [src](../../../core/services/diary_synthesis_signal_tracking.py#L333) |
| function | `_extract_release_state_from_signal` | `(sig)` | — | [src](../../../core/services/diary_synthesis_signal_tracking.py#L358) |
| function | `_diary_summary` | `(witness, chronicle, self_narrative, metabolism, state)` | — | [src](../../../core/services/diary_synthesis_signal_tracking.py#L369) |
| function | `_extract_focus_from_signals` | `(witness, chronicle, self_narrative, metabolism)` | — | [src](../../../core/services/diary_synthesis_signal_tracking.py#L429) |
| function | `_extract_release_semantics` | `(metabolism)` | — | [src](../../../core/services/diary_synthesis_signal_tracking.py#L445) |
| function | `_source_anchor_from_signals` | `(witness, chronicle, self_narrative, metabolism)` | — | [src](../../../core/services/diary_synthesis_signal_tracking.py#L469) |
| function | `_diary_confidence` | `(*signals)` | — | [src](../../../core/services/diary_synthesis_signal_tracking.py#L505) |
| function | `_with_runtime_view` | `(item, signal)` | — | [src](../../../core/services/diary_synthesis_signal_tracking.py#L534) |
| function | `_with_surface_view` | `(item)` | — | [src](../../../core/services/diary_synthesis_signal_tracking.py#L553) |
| function | `_merge_fragments` | `(*parts)` | — | [src](../../../core/services/diary_synthesis_signal_tracking.py#L577) |
| function | `_diary_synthesis_surface_extra` | `(summary, latest)` | — | [src](../../../core/services/diary_synthesis_signal_tracking.py#L589) |

