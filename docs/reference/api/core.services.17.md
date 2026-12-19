# `core.services.17` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `core/services/global_workspace.py`
_Global Workspace — shared broadcast buffer (Experiment 3: Global Workspace Theory)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `publish_to_workspace` | `(source, topic, signal_type, payload_summary)` | Add an entry to the shared workspace buffer. | [src](../../../core/services/global_workspace.py#L45) |
| function | `get_workspace_snapshot` | `()` | Return current workspace buffer as a list (newest last). | [src](../../../core/services/global_workspace.py#L63) |
| function | `_extract_topic` | `(event_kind, payload)` | Extract a short topic string from an event payload. | [src](../../../core/services/global_workspace.py#L69) |
| function | `_topic_jaccard` | `(topic_a, topic_b)` | Jaccard similarity between two topic strings (word-level). | [src](../../../core/services/global_workspace.py#L80) |
| function | `_handle_event` | `(kind, payload)` | Map eventbus event to workspace entry. | [src](../../../core/services/global_workspace.py#L91) |
| function | `_listener_loop` | `(q)` | — | [src](../../../core/services/global_workspace.py#L104) |
| function | `register_event_listeners` | `()` | Start background eventbus listener thread. | [src](../../../core/services/global_workspace.py#L120) |
| function | `stop_event_listeners` | `()` | Stop the background listener thread. | [src](../../../core/services/global_workspace.py#L141) |

## `core/services/gmail_connector.py`
_Gmail-connector — API-klient + tool-handlers (vertical: search + list)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_token` | `(user_id)` | — | [src](../../../core/services/gmail_connector.py#L226) |
| function | `_headers` | `(token)` | — | [src](../../../core/services/gmail_connector.py#L233) |
| function | `_clamp` | `(n, lo, hi, default)` | — | [src](../../../core/services/gmail_connector.py#L237) |
| function | `_fetch_messages` | `(user_id, query, max_results)` | Fælles kerne for search/list: hent id-liste → berig med headers/snippet. | [src](../../../core/services/gmail_connector.py#L245) |
| function | `search` | `(user_id, query, *, max_results=…)` | — | [src](../../../core/services/gmail_connector.py#L290) |
| function | `list_inbox` | `(user_id, *, max_results=…)` | — | [src](../../../core/services/gmail_connector.py#L296) |
| function | `_extract_body` | `(payload)` | Fold payload-træet ud og returnér (ren_tekst, html). | [src](../../../core/services/gmail_connector.py#L300) |
| function | `get_message` | `(user_id, message_id)` | Hent ÉN mail med fuld brødtekst (format=full). | [src](../../../core/services/gmail_connector.py#L333) |
| function | `modify_messages` | `(user_id, message_ids, *, action=…, dry_run=…)` | Flyt/arkivér/fortryd på EKSPLICITTE message-id'er. | [src](../../../core/services/gmail_connector.py#L396) |
| function | `_filter_fejl` | `(r)` | Fælles HTTP-fejlmapping for filter-endpoints. | [src](../../../core/services/gmail_connector.py#L479) |
| function | `list_filters` | `(user_id)` | List alle filtre på brugerens konto. | [src](../../../core/services/gmail_connector.py#L489) |
| function | `_kriterie_sat` | `(v)` | Er dette kriterie reelt sat? Booleaner tæller kun når de er sande. | [src](../../../core/services/gmail_connector.py#L522) |
| function | `create_filter` | `(user_id, criteria, action, *, dry_run=…)` | Opret et varigt filter. `dry_run` er default — et kald ændrer intet. | [src](../../../core/services/gmail_connector.py#L534) |
| function | `delete_filter` | `(user_id, filter_id, *, dry_run=…)` | Slet et filter. Påvirker kun fremtidige mails — ikke dem det alt har flyttet. | [src](../../../core/services/gmail_connector.py#L599) |
| function | `send_message` | `(user_id, to, subject, body)` | Send en mail på brugerens vegne. KRÆVER approval-flow før den eksponeres som tool. | [src](../../../core/services/gmail_connector.py#L629) |

## `core/services/goal_pursuit.py`
_Active Pursuit — kæden fra langsigtet mål til arbejdsskridt, evaluering og næste skridt._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_parse_iso` | `(ts)` | — | [src](../../../core/services/goal_pursuit.py#L47) |
| function | `_age_hours` | `(created_at, *, now=…)` | — | [src](../../../core/services/goal_pursuit.py#L60) |
| function | `_clip` | `(text, limit)` | — | [src](../../../core/services/goal_pursuit.py#L68) |
| function | `_map_priority` | `(goal_priority)` | — | [src](../../../core/services/goal_pursuit.py#L76) |
| function | `_extract_weakest_criterion` | `(*texts)` | Find et navngivet svageste/fejlende kriterium (fx fra goal_reporter-noter). | [src](../../../core/services/goal_pursuit.py#L88) |
| function | `_publish_event` | `(kind, payload)` | — | [src](../../../core/services/goal_pursuit.py#L103) |
| function | `select_active_goal` | `()` | Vælg ét aktivt mål fra ``long_horizon_goals``. | [src](../../../core/services/goal_pursuit.py#L110) |
| function | `derive_next_step` | `(goal, *, recent_updates=…, previous_steps=…, attempt_total=…)` | Udled ét konkret, afgrænset og handlingsorienteret arbejdsskridt for målet. | [src](../../../core/services/goal_pursuit.py#L141) |
| function | `register_pursuit_step` | `(goal, *, step_title, rationale=…)` | Opret skridtet i ``goal_pursuit_steps`` og læg det i ``initiative_queue``. | [src](../../../core/services/goal_pursuit.py#L269) |
| function | `evaluate_pursuit_step` | `(step_id, *, stale_after_hours=…, force=…, now=…)` | Mål mod DB om et åbent pursuit-skridt flyttede målet, og gem evalueringen. | [src](../../../core/services/goal_pursuit.py#L342) |
| function | `run_goal_pursuit_cycle` | `(*, goal_id=…, stale_after_hours=…, force_evaluate=…, now=…)` | Kør én fuld Active Pursuit-cyklus. | [src](../../../core/services/goal_pursuit.py#L561) |
| function | `format_pursuit_for_heartbeat` | `(*, max_goals=…)` | Kompakt én-linjes oversigt til heartbeat-prompten, så næste tur ser både | [src](../../../core/services/goal_pursuit.py#L651) |

## `core/services/goal_reporter.py`
_Goal reporter — fører systemets egne målinger tilbage til målet der bad om dem._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `scoring_axes_fingerprint` | `()` | Stabil streng over (kriterium, akse, tærskel) — ændres ved akseskift. | [src](../../../core/services/goal_reporter.py#L87) |
| function | `description_drift` | `(description)` | Pensionerede akse-begreber som beskrivelsen stadig kræver. Tom = ingen drift. | [src](../../../core/services/goal_reporter.py#L92) |
| function | `_criterion_fulfilment` | `(measured, target)` | Hvor stor en del af kriteriet er opfyldt — kappet ved 1.0. | [src](../../../core/services/goal_reporter.py#L98) |
| function | `measure_hollow_promise_axis` | `(*, days=…)` | Andel tvungne løfte-runder (forced=1) der endte uløst med tool_calls=0. | [src](../../../core/services/goal_reporter.py#L113) |
| function | `_find_goal` | `(*, title_fragment)` | Slå det aktive mål op hvis titel indeholder fragmentet. | [src](../../../core/services/goal_reporter.py#L151) |
| function | `collect_metrics` | `(*, days=…)` | Læs tallene. Et manglende tal bliver None. | [src](../../../core/services/goal_reporter.py#L161) |
| function | `compute_progress` | `(*, tick_score, coverage_rate, hollow_rate=…, adherence=…, prediction_accuracy=…, prediction_n=…, window_days=…)` | progress_pct + de enkelte kriterier. Svageste MÅLTE led bestemmer. | [src](../../../core/services/goal_reporter.py#L282) |
| function | `_format_note` | `(metrics, progress)` | Én kort note til update-loggen — tallene, ikke fortællingen om dem. | [src](../../../core/services/goal_reporter.py#L388) |
| function | `report_goal_metrics` | `(*, days=…, dry_run=…, goal_title_fragment=…)` | Mål, skriv til målet, returnér hvad der skete. Aldrig stille. | [src](../../../core/services/goal_reporter.py#L499) |

## `core/services/goal_signal_synthesizer.py`
_Goal signal synthesizer — surface candidate goals from dreams/reflections._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_gather_signals` | `()` | Collect recent introspective signals as text for LLM. | [src](../../../core/services/goal_signal_synthesizer.py#L23) |
| function | `synthesize_candidate_goals` | `(*, max_candidates=…)` | Run one synthesis pass — propose new goals from recent signals. | [src](../../../core/services/goal_signal_synthesizer.py#L52) |

## `core/services/goal_signal_tracking.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `track_runtime_goal_signals_for_visible_turn` | `(*, session_id, run_id, user_message)` | — | [src](../../../core/services/goal_signal_tracking.py#L23) |
| function | `refresh_runtime_goal_signal_statuses` | `()` | — | [src](../../../core/services/goal_signal_tracking.py#L64) |
| function | `build_runtime_goal_signal_surface` | `(*, limit=…)` | — | [src](../../../core/services/goal_signal_tracking.py#L101) |
| function | `_extract_goal_candidates` | `(*, user_message, completed_domains)` | — | [src](../../../core/services/goal_signal_tracking.py#L126) |
| function | `_goal_from_active_focus` | `(focus, *, user_message, completed_domains)` | — | [src](../../../core/services/goal_signal_tracking.py#L152) |
| function | `_persist_goal_signals` | `(*, goals, session_id, run_id)` | — | [src](../../../core/services/goal_signal_tracking.py#L225) |
| function | `_apply_completion_signals` | `(domains)` | — | [src](../../../core/services/goal_signal_tracking.py#L292) |
| function | `_supersede_replaced_goal_signals` | `(persisted_item, *, updated_at)` | — | [src](../../../core/services/goal_signal_tracking.py#L347) |
| function | `_completed_goal_domains` | `(message)` | — | [src](../../../core/services/goal_signal_tracking.py#L377) |
| function | `_blocking_state_for_domain` | `(domain_key)` | — | [src](../../../core/services/goal_signal_tracking.py#L385) |
| function | `_has_completed_goal_history` | `(domain_key)` | — | [src](../../../core/services/goal_signal_tracking.py#L430) |
| function | `_domain_key_from_focus` | `(canonical_key)` | — | [src](../../../core/services/goal_signal_tracking.py#L439) |
| function | `_domain_key_from_critic` | `(canonical_key)` | — | [src](../../../core/services/goal_signal_tracking.py#L463) |
| function | `_domain_key_from_self_model` | `(canonical_key)` | — | [src](../../../core/services/goal_signal_tracking.py#L472) |
| function | `_goal_domain_key` | `(canonical_key)` | — | [src](../../../core/services/goal_signal_tracking.py#L481) |
| function | `_message_domain_key` | `(text)` | — | [src](../../../core/services/goal_signal_tracking.py#L485) |
| function | `_goal_title` | `(domain_key, fallback)` | — | [src](../../../core/services/goal_signal_tracking.py#L494) |
| function | `_merge_fragments` | `(*parts)` | — | [src](../../../core/services/goal_signal_tracking.py#L502) |
| function | `_rank` | `(value)` | — | [src](../../../core/services/goal_signal_tracking.py#L511) |
| function | `_parse_dt` | `(value)` | — | [src](../../../core/services/goal_signal_tracking.py#L515) |

## `core/services/good_enough_gate.py`
_Good-enough gate — completion criterion for autonomous runs._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_recent_run_signals` | `(run_id, limit=…)` | — | [src](../../../core/services/good_enough_gate.py#L34) |
| function | `evaluate_good_enough` | `(*, run_id=…, iterations_done=…, iteration_budget=…, minutes_elapsed=…, minutes_budget=…)` | — | [src](../../../core/services/good_enough_gate.py#L57) |
| function | `_exec_check_good_enough` | `(args)` | — | [src](../../../core/services/good_enough_gate.py#L148) |

## `core/services/google_connector.py`
_Google-pakke-connector — Calendar/Drive/Docs/Sheets/Slides (læse-tools)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_get` | `(user_id, url, params, err_prefix)` | Fælles GET med brugerens Google-token. → {status, data} | {status:error,...}. | [src](../../../core/services/google_connector.py#L249) |
| function | `_send` | `(user_id, method, url, *, json_body=…, params=…, err_prefix=…)` | Skrive-kald (POST/PUT) med brugerens Google-token. Bruges af create/edit-tools. | [src](../../../core/services/google_connector.py#L269) |
| function | `_clamp` | `(n, lo, hi, default)` | — | [src](../../../core/services/google_connector.py#L290) |
| function | `list_events` | `(user_id, *, max_results=…)` | — | [src](../../../core/services/google_connector.py#L297) |
| function | `drive_search` | `(user_id, *, query=…, max_results=…)` | — | [src](../../../core/services/google_connector.py#L318) |
| function | `drive_download` | `(user_id, file_id, *, export_as=…)` | Hent en Drive-fil ned til brugerens EGEN filmappe og returnér et link. | [src](../../../core/services/google_connector.py#L354) |
| function | `_doc_text` | `(content)` | — | [src](../../../core/services/google_connector.py#L457) |
| function | `docs_read` | `(user_id, document_id)` | — | [src](../../../core/services/google_connector.py#L470) |
| function | `sheets_read` | `(user_id, spreadsheet_id, cell_range)` | — | [src](../../../core/services/google_connector.py#L481) |
| function | `_slides_text` | `(pres)` | — | [src](../../../core/services/google_connector.py#L495) |
| function | `slides_read` | `(user_id, presentation_id)` | — | [src](../../../core/services/google_connector.py#L509) |
| function | `create_event` | `(user_id, summary, start, *, end=…, description=…, location=…)` | Opret en begivenhed i brugerens primære kalender. start/end = ISO-8601. | [src](../../../core/services/google_connector.py#L523) |
| function | `append_doc` | `(user_id, document_id, text)` | Tilføj tekst i slutningen af et Google Docs-dokument. | [src](../../../core/services/google_connector.py#L553) |
| function | `create_doc` | `(user_id, title, *, text=…)` | Opret et nyt Google Docs-dokument. `text` indsættes som første indhold. | [src](../../../core/services/google_connector.py#L568) |
| function | `create_sheet` | `(user_id, title, *, values=…)` | Opret et nyt Google Sheets-regneark. `values` skrives i første ark. | [src](../../../core/services/google_connector.py#L589) |
| function | `create_slides` | `(user_id, title)` | Opret en ny Google Slides-præsentation (tom, med titel). | [src](../../../core/services/google_connector.py#L608) |
| function | `write_sheet` | `(user_id, spreadsheet_id, cell_range, values)` | Skriv celler i et Google Sheets-regneark (overskriver range). values = liste af rækker. | [src](../../../core/services/google_connector.py#L621) |

## `core/services/google_login.py`
_Google app-login (§12) — kort-levende login-resultat-store + orkestrering._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_resolve_role` | `(user_id)` | Find brugerens faktiske rolle (SQLite-user_db → ellers users.json → member). | [src](../../../core/services/google_login.py#L28) |
| function | `_gc` | `(now)` | — | [src](../../../core/services/google_login.py#L47) |
| function | `begin_login` | `(app_id=…, *, now=…)` | Start et login. Returnerer (nonce, state_uid) — state_uid lægges i OAuth-state. | [src](../../../core/services/google_login.py#L52) |
| function | `begin_link` | `(user_id, *, now=…)` | Start en Google-linking for en EKSISTERENDE (indlogget) bruger. | [src](../../../core/services/google_login.py#L61) |
| function | `is_login_state` | `(state_uid)` | — | [src](../../../core/services/google_login.py#L70) |
| function | `complete` | `(state_uid, google_email, *, now=…)` | Kaldt af callbacken med den VERIFICEREDE Google-email. Returnerer en kort | [src](../../../core/services/google_login.py#L74) |
| function | `take_result` | `(nonce, *, now=…)` | Engangs-hent af login-resultatet (fjernes ved hentning når det er færdigt). | [src](../../../core/services/google_login.py#L132) |

## `core/services/google_tasks_mirror.py`
_Best-effort Google Tasks-spejl for Jarvis' lokale planlagte opgaver._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_token` | `(user_id)` | — | [src](../../../core/services/google_tasks_mirror.py#L26) |
| function | `_headers` | `(token)` | — | [src](../../../core/services/google_tasks_mirror.py#L31) |
| function | `_mapping` | `(user_id, local_task_id)` | — | [src](../../../core/services/google_tasks_mirror.py#L35) |
| function | `_record` | `(user_id, local_task_id, remote_task_id)` | — | [src](../../../core/services/google_tasks_mirror.py#L42) |
| function | `_forget` | `(user_id, local_task_id)` | — | [src](../../../core/services/google_tasks_mirror.py#L62) |
| function | `_http_error` | `(status_code)` | — | [src](../../../core/services/google_tasks_mirror.py#L77) |
| function | `create_task_mirror` | `(user_id, task)` | Opret en Google Task for en allerede gemt lokal opgave. | [src](../../../core/services/google_tasks_mirror.py#L85) |
| function | `update_task_mirror` | `(user_id, task)` | Opdatér Google-kopien efter en vellykket lokal redigering. | [src](../../../core/services/google_tasks_mirror.py#L125) |
| function | `cancel_task_mirror` | `(user_id, local_task_id)` | Slet Google-kopien efter en vellykket lokal annullering. | [src](../../../core/services/google_tasks_mirror.py#L157) |

## `core/services/governance_bootstrap.py`
_Governance bootstrap — idempotent setup of default windows, jobs handlers, automations._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `ensure_default_windows` | `()` | Ensure default scheduled job windows exist. Returns list of window_ids | [src](../../../core/services/governance_bootstrap.py#L15) |
| function | `ensure_default_job_handlers` | `()` | Register default job-type handlers. Returns list of job_type names registered. | [src](../../../core/services/governance_bootstrap.py#L73) |
| function | `ensure_default_automations` | `()` | Seed a couple of baseline automations so the DSL surface has examples. | [src](../../../core/services/governance_bootstrap.py#L431) |
| function | `ensure_warmup_job` | `()` | Enqueue a single low-priority warmup job on first boot so the | [src](../../../core/services/governance_bootstrap.py#L495) |
| function | `bootstrap_all` | `()` | Run all idempotent bootstrap helpers. Safe at any startup. | [src](../../../core/services/governance_bootstrap.py#L520) |

## `core/services/governance_policy.py`
_Owner-controlled switches for the standing Nexus-intake / agent-integration policy._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `get` | `()` | — | [src](../../../core/services/governance_policy.py#L31) |
| function | `_put` | `(update)` | — | [src](../../../core/services/governance_policy.py#L39) |
| function | `intake_allowed` | `(principal_id)` | — | [src](../../../core/services/governance_policy.py#L47) |
| function | `policy_integration_enabled` | `()` | — | [src](../../../core/services/governance_policy.py#L56) |
| function | `emergency_stop` | `(reason)` | — | [src](../../../core/services/governance_policy.py#L60) |
| function | `resume` | `(*, auto_intake=…, policy_integration=…)` | — | [src](../../../core/services/governance_policy.py#L68) |
| function | `gate_report` | `()` | What the owner can read: which gates changed, which still hold. | [src](../../../core/services/governance_policy.py#L73) |

## `core/services/graf_render.py`
_Tegn en graf til PNG — saa den kan leveres som en almindelig billed-blok._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `GrafFejl` | `` | En spec vi ikke kan tegne. Baerer en besked der kan vises til Jarvis. | [src](../../../core/services/graf_render.py#L42) |
| function | `_tal_liste` | `(v, navn)` | — | [src](../../../core/services/graf_render.py#L46) |
| function | `_validér` | `(spec)` | — | [src](../../../core/services/graf_render.py#L58) |
| function | `tegn_graf` | `(spec)` | Spec → PNG-bytes. Kaster `GrafFejl` paa en spec vi ikke kan tegne. | [src](../../../core/services/graf_render.py#L90) |

## `core/services/gratitude_tracker.py`
_Gratitude Tracker — accumulated appreciation over time._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `track_gratitude` | `(*, trigger_event, detail=…)` | — | [src](../../../core/services/gratitude_tracker.py#L20) |
| function | `detect_gratitude_from_interaction` | `(*, user_mood, outcome_status, was_corrected, autonomy_granted=…)` | — | [src](../../../core/services/gratitude_tracker.py#L44) |
| function | `build_gratitude_surface` | `()` | — | [src](../../../core/services/gratitude_tracker.py#L59) |

## `core/services/ground_truth_registry.py`
_Ground Truth Registry — Layer 3 of the Lying Engine._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_detect_host` | `()` | Detect which machine Jarvis runs on — hostname + primary IP. | [src](../../../core/services/ground_truth_registry.py#L146) |
| function | `_read_config_provider` | `()` | Read the current provider name from runtime.json. | [src](../../../core/services/ground_truth_registry.py#L169) |
| function | `_read_config_model` | `()` | Read the current model name from runtime.json. | [src](../../../core/services/ground_truth_registry.py#L186) |
| function | `_query_expression_count` | `()` | Count expressions from the DB. Returns None on failure. | [src](../../../core/services/ground_truth_registry.py#L204) |
| function | `_query_commit_count` | `()` | Count total commits in the repo. | [src](../../../core/services/ground_truth_registry.py#L220) |
| function | `_query_recent_commit_sha` | `()` | Get the current HEAD SHA (short). | [src](../../../core/services/ground_truth_registry.py#L234) |
| function | `_query_daemon_count` | `()` | Count active (enabled) daemons via daemon manager. | [src](../../../core/services/ground_truth_registry.py#L246) |
| function | `_query_gpu_info` | `()` | Quick GPU summary if available. | [src](../../../core/services/ground_truth_registry.py#L256) |
| function | `_query_uname` | `()` | Kernel/OS info. | [src](../../../core/services/ground_truth_registry.py#L271) |
| function | `collect_ground_truth` | `()` | Collect all available ground truth about Jarvis. Slow — call rarely. | [src](../../../core/services/ground_truth_registry.py#L284) |
| function | `refresh_ground_truth` | `()` | Force refresh the ground truth cache. Returns the fresh registry. | [src](../../../core/services/ground_truth_registry.py#L302) |
| function | `get_ground_truth` | `(key=…, force_refresh=…)` | Get ground truth from cache, auto-refreshing if stale. | [src](../../../core/services/ground_truth_registry.py#L317) |
| function | `ground_truth_summary` | `()` | Return a human-readable summary block for injection or repair. | [src](../../../core/services/ground_truth_registry.py#L345) |
| function | `verify_system_claim` | `(claim_text)` | Verify a system claim (IP, host, path) against ground truth. | [src](../../../core/services/ground_truth_registry.py#L372) |
| function | `lookup_infrastructure_fact` | `(key)` | Look up a known infrastructure fact (host/path/port) for ground-truth | [src](../../../core/services/ground_truth_registry.py#L440) |
| function | `verify_stats_claim` | `(claim_text)` | Verify a statistic claim (counts of expressions, daemons, commits) | [src](../../../core/services/ground_truth_registry.py#L457) |
| function | `ground_truth_daemon_tick` | `()` | Called by heartbeat daemon — refreshes cache and returns summary. | [src](../../../core/services/ground_truth_registry.py#L508) |

## `core/services/grounded_capability_followup.py`
_Grounded capability follow-up — det andet pas efter en udført evne._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_visible_runs` | `()` | Doven import. På modulniveau ville det være en cyklus — visible_runs | [src](../../../core/services/grounded_capability_followup.py#L30) |
| function | `_run_grounded_capability_followup` | `(run, *, capability_id, invocation, initial_model_text)` | — | [src](../../../core/services/grounded_capability_followup.py#L36) |
| function | `_build_grounded_capability_followup_message` | `(run, *, capability_id, invocation, initial_model_text)` | — | [src](../../../core/services/grounded_capability_followup.py#L72) |
| function | `_run_grounded_multi_capability_followup` | `(run, *, capability_results, initial_model_text)` | — | [src](../../../core/services/grounded_capability_followup.py#L119) |
| function | `_build_grounded_multi_capability_followup_message` | `(run, *, capability_results, initial_model_text)` | — | [src](../../../core/services/grounded_capability_followup.py#L153) |
| function | `_is_code_analysis_request` | `(user_message)` | — | [src](../../../core/services/grounded_capability_followup.py#L203) |
| function | `_is_memory_commit_request` | `(user_message)` | — | [src](../../../core/services/grounded_capability_followup.py#L222) |

## `core/services/guided_learning_runtime.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `build_guided_learning_runtime_surface` | `()` | — | [src](../../../core/services/guided_learning_runtime.py#L11) |
| function | `_build_guided_learning_runtime_surface_uncached` | `()` | — | [src](../../../core/services/guided_learning_runtime.py#L19) |
| function | `build_guided_learning_runtime_from_sources` | `(*, adaptive_planner, adaptive_reasoning, epistemic_runtime_state, prompt_evolution, dream_articulation, dream_influence, loop_runtime, council_runtime)` | — | [src](../../../core/services/guided_learning_runtime.py#L32) |
| function | `build_guided_learning_prompt_section` | `(surface=…)` | — | [src](../../../core/services/guided_learning_runtime.py#L150) |
| function | `_derive_learning_focus` | `(*, planner, reasoning, epistemic, prompt_summary, dream_summary, dream_influence, loop_summary, council)` | — | [src](../../../core/services/guided_learning_runtime.py#L177) |
| function | `_derive_learning_mode` | `(*, learning_focus, planner, reasoning, epistemic, prompt_summary, dream_summary, dream_influence, council)` | — | [src](../../../core/services/guided_learning_runtime.py#L214) |
| function | `_derive_learning_posture` | `(*, learning_mode, council, reasoning, dream_influence)` | — | [src](../../../core/services/guided_learning_runtime.py#L247) |
| function | `_derive_next_learning_bias` | `(*, learning_mode, learning_focus, planner, reasoning, epistemic, prompt_summary, dream_influence)` | — | [src](../../../core/services/guided_learning_runtime.py#L265) |
| function | `_derive_learning_pressure` | `(*, learning_mode, planner, epistemic, council, prompt_summary, dream_summary, dream_influence)` | — | [src](../../../core/services/guided_learning_runtime.py#L296) |
| function | `_derive_confidence` | `(*, learning_mode, learning_focus, learning_pressure, council, epistemic)` | — | [src](../../../core/services/guided_learning_runtime.py#L321) |
| function | `_source_contributors` | `(*, adaptive_planner, adaptive_reasoning, epistemic, prompt_summary, dream_summary, dream_influence, loop_summary, council)` | — | [src](../../../core/services/guided_learning_runtime.py#L340) |
| function | `_guidance_for_learning` | `(state)` | — | [src](../../../core/services/guided_learning_runtime.py#L427) |
| function | `_safe_adaptive_planner` | `()` | — | [src](../../../core/services/guided_learning_runtime.py#L442) |
| function | `_safe_adaptive_reasoning` | `()` | — | [src](../../../core/services/guided_learning_runtime.py#L450) |
| function | `_safe_epistemic_runtime_state` | `()` | — | [src](../../../core/services/guided_learning_runtime.py#L458) |
| function | `_safe_prompt_evolution` | `()` | — | [src](../../../core/services/guided_learning_runtime.py#L466) |
| function | `_safe_dream_articulation` | `()` | — | [src](../../../core/services/guided_learning_runtime.py#L474) |
| function | `_safe_dream_influence` | `()` | — | [src](../../../core/services/guided_learning_runtime.py#L482) |
| function | `_safe_loop_runtime` | `()` | — | [src](../../../core/services/guided_learning_runtime.py#L489) |
| function | `_safe_council_runtime` | `()` | — | [src](../../../core/services/guided_learning_runtime.py#L497) |

## `core/services/gut_calibration.py`
_Gut-calibration wiring — fodrer cognitive_gut_state fra run-livscyklussen._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `observe_run_event` | `(kind, payload)` | Dispatch fra run_closure_gate's listener. Kaster aldrig. | [src](../../../core/services/gut_calibration.py#L34) |
| function | `_on_started` | `(payload)` | — | [src](../../../core/services/gut_calibration.py#L45) |
| function | `_on_outcome` | `(payload, actual_outcome)` | — | [src](../../../core/services/gut_calibration.py#L79) |

## `core/services/gut_engine.py`
_Gut Engine — intuition and calibration tracking._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_gut_bias` | `()` | Læs Lag-4-bias'en (0.0 = shadow/ingen ændring). Én sætning, så kaldestedets try er | [src](../../../core/services/gut_engine.py#L23) |
| function | `_task_mapping` | `(task_description)` | Opgave → værktøjs-risiko. Kaster ALDRIG: en fejl her må ikke ændre en hunch. | [src](../../../core/services/gut_engine.py#L33) |
| function | `classify_outcome` | `(actual)` | «success» | «failure» | «neutral» — den ENESTE udfaldsdefinition i filen. | [src](../../../core/services/gut_engine.py#L110) |
| function | `_omkostnings_ratio` | `()` | (blok_pris, fejl_pris) fra runtime-kv, med de dokumenterede defaults. | [src](../../../core/services/gut_engine.py#L154) |
| function | `derive_gut_signal` | `(*, task_description, confidence=…, recent_error_count=…, recent_success_count=…)` | Generate a gut-feel hunch about a task. | [src](../../../core/services/gut_engine.py#L178) |
| function | `_consumer_mode` | `()` | — | [src](../../../core/services/gut_engine.py#L324) |
| function | `_gate_threshold` | `()` | — | [src](../../../core/services/gut_engine.py#L334) |
| function | `_safe_record` | `(ledger, nerve, decision, reason)` | Ét ledger-kald, indkapslet. En tæller må ALDRIG kunne blokere gaten. | [src](../../../core/services/gut_engine.py#L381) |
| function | `_record_gut_influence` | `(nerve, delta, crossed)` | Persistér ét confidence-delta. Bookkeeping må ALDRIG kaste ind i gate-stien. | [src](../../../core/services/gut_engine.py#L389) |
| function | `_read_gut_influence` | `(nerve)` | Læs påvirkningsrækken selv-sikkert; en manglende tabel svarer til nul data. | [src](../../../core/services/gut_engine.py#L424) |
| function | `_record_counterfactual` | `(conf, would_pass, no_bias_confidence, threshold, mode, hunch=…)` | Optæl gatens afgørelse MED og UDEN den lærte bias. Ren statistik — kaster ALDRIG. | [src](../../../core/services/gut_engine.py#L459) |
| function | `gut_gate` | `(proceed_confidence, *, context=…, no_bias_confidence=…, hunch=…)` | Beslut om et proceed-valg må fortsætte, gated på gut-confidence. | [src](../../../core/services/gut_engine.py#L504) |
| function | `_blok_budget_brugt` | `(no=…)` | True når blokerings-budgettet for den rullende time er brugt. Ren — kaster ikke. | [src](../../../core/services/gut_engine.py#L594) |
| function | `_record_backstop` | `(conf, hunch)` | Tæl en overkørsel: gaten ville stoppe, men bagkanten slap runnet igennem. | [src](../../../core/services/gut_engine.py#L602) |
| function | `_record_withheld_decision` | `(conf, hunch, task_description)` | A3: registrér en afvisning som BESLUTNING — adskilt fra enhver udfaldskalibrering. | [src](../../../core/services/gut_engine.py#L612) |
| function | `_recent_tick_signals` | `()` | (error_count, success_count) fra de seneste ticks. Fail-safe: (0, 0) ved fejl. | [src](../../../core/services/gut_engine.py#L646) |
| function | `_stash_preflight_prediction` | `(*, signal, udfald, task_description)` | Gem preflight'ens forudsigelse + beslutning, så livscyklussen kan evaluere DEN. | [src](../../../core/services/gut_engine.py#L699) |
| function | `take_preflight_prediction` | `()` | Tag den ældste ikke-forbrugte preflight-forudsigelse. None hvis ingen findes. | [src](../../../core/services/gut_engine.py#L734) |
| function | `_caution_har_evidens` | `()` | Måler om `caution` SKELNER — grundlaget for at advarslen må blokere et run. | [src](../../../core/services/gut_engine.py#L753) |
| function | `preflight_gut_gate` | `(*, task_description)` | PRE-FLIGHT: dan hunch og afgør om et autonomt run må starte. Kaster ALDRIG. | [src](../../../core/services/gut_engine.py#L875) |
| function | `preflight_allows` | `(message)` | Bekvemmeligheds-indpakning til run-start-stierne: True = start runnet. | [src](../../../core/services/gut_engine.py#L957) |
| function | `_bump_event_ledger` | `(*, confirmed=…)` | Tæl én udfaldshændelse — samme definition som eventloggen. Kaster aldrig. | [src](../../../core/services/gut_engine.py#L986) |
| function | `_event_ledger_state` | `()` | Livstidstælleren, eller None hvis den ikke findes. Kaster aldrig. | [src](../../../core/services/gut_engine.py#L1012) |
| function | `_dead_letter_gut_events` | `()` | Antal udfalds-events der ligger i eventbussens dead-letter, ikke i DB'en. | [src](../../../core/services/gut_engine.py#L1033) |
| function | `_publish_outcome` | `(payload)` | Udsend udfaldshændelsen og bekræft livstidstælleren på bussens KVITTERING. | [src](../../../core/services/gut_engine.py#L1072) |
| function | `record_gut_outcome` | `(*, hunch, actual_outcome)` | Record whether the gut hunch was correct. | [src](../../../core/services/gut_engine.py#L1097) |
| function | `_observed_baseline` | `()` | Mål maven mod en KONSTANT baseline (altid «proceed») på de events der findes. | [src](../../../core/services/gut_engine.py#L1152) |
| function | `build_gut_surface` | `()` | Kalibrerings-fladen — viser de tre lag ADSKILT (A3, 3/11-2026). | [src](../../../core/services/gut_engine.py#L1232) |
| function | `build_gut_counterfactual_surface` | `()` | Counterfactual decision delta: hvor ofte flyttede den lærte bias gatens afgørelse? | [src](../../../core/services/gut_engine.py#L1503) |

## `core/services/habit_tracker.py`
_Habit Tracker — detects recurring patterns and friction points._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `track_habit_from_run` | `(*, run_id, task_signature, outcome_status, attempt_count=…)` | Track habit pattern and friction from a visible run. | [src](../../../core/services/habit_tracker.py#L24) |
| function | `build_habit_surface` | `()` | — | [src](../../../core/services/habit_tracker.py#L69) |
| function | `_normalize_signature` | `(text)` | Create a stable signature from task description. | [src](../../../core/services/habit_tracker.py#L83) |

## `core/services/habits_pipeline.py`
_Habits Pipeline — detect → track → suggest automation._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_now_iso` | `()` | — | [src](../../../core/services/habits_pipeline.py#L54) |
| function | `_ensure_tables` | `()` | Tables exist from v2 db.py — this is idempotent no-op unless schema changes. | [src](../../../core/services/habits_pipeline.py#L58) |
| function | `_normalize_signature` | `(message)` | — | [src](../../../core/services/habits_pipeline.py#L111) |
| function | `_upsert_habit` | `(pattern_key, now)` | — | [src](../../../core/services/habits_pipeline.py#L125) |
| function | `_upsert_friction` | `(task_signature, now)` | — | [src](../../../core/services/habits_pipeline.py#L156) |
| function | `_maybe_create_suggestion` | `(*, source_type, source_id, suggestion_text, confidence, now)` | — | [src](../../../core/services/habits_pipeline.py#L187) |
| function | `record_habit_signal` | `(*, message)` | Main entry: record a habit signal from a chat message. | [src](../../../core/services/habits_pipeline.py#L219) |
| function | `list_habits` | `(*, limit=…)` | — | [src](../../../core/services/habits_pipeline.py#L306) |
| function | `list_friction` | `(*, limit=…)` | — | [src](../../../core/services/habits_pipeline.py#L318) |
| function | `list_suggestions` | `(*, status=…, limit=…)` | — | [src](../../../core/services/habits_pipeline.py#L330) |
| function | `format_pending_suggestions_for_heartbeat` | `(*, max_items=…)` | Kompakt linje af de øverste ventende automations-forslag til heartbeat. | [src](../../../core/services/habits_pipeline.py#L343) |
| function | `cleanup_polluted_suggestions` | `(*, older_than_days=…)` | Luk alle ``pending`` forslag ældre end ``older_than_days`` dage. | [src](../../../core/services/habits_pipeline.py#L384) |
| function | `accept_suggestion` | `(*, suggestion_id)` | — | [src](../../../core/services/habits_pipeline.py#L413) |
| function | `reject_suggestion` | `(*, suggestion_id)` | — | [src](../../../core/services/habits_pipeline.py#L440) |
| function | `build_habits_pipeline_surface` | `()` | — | [src](../../../core/services/habits_pipeline.py#L459) |

## `core/services/hallucination_guard.py`
_Hallucination Guard — forced memory-check before answering._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_word_present` | `(word, text_lower)` | Word-boundary check: True if `word` appears as a standalone token (with optional plural). | [src](../../../core/services/hallucination_guard.py#L110) |
| function | `_section_keywords_for_message` | `(message)` | Derive keywords from the message so we can find the right MEMORY section. | [src](../../../core/services/hallucination_guard.py#L126) |
| function | `classify_question` | `(message)` | Classify the message: 'factual' | 'casual' | 'tool_call'. | [src](../../../core/services/hallucination_guard.py#L140) |
| function | `_ws_has_content` | `(path)` | Eksistens-tjek encryption-aware: plaintext eller member .enc. | [src](../../../core/services/hallucination_guard.py#L170) |
| function | `_find_memory_path` | `()` | Find MEMORY.md — look in runtime workspace first, then repo. | [src](../../../core/services/hallucination_guard.py#L178) |
| function | `_find_curated_paths` | `()` | Locate all curated workspace files for hallucination-guard recall. | [src](../../../core/services/hallucination_guard.py#L207) |
| function | `_extract_relevant_sections` | `(memory_text, keywords, max_chars=…)` | Find MEMORY.md-sektioner der matcher keywords, returnér som tekst. | [src](../../../core/services/hallucination_guard.py#L241) |
| function | `_observe_guard_decision` | `(*, activated, reason)` | Egress-frit Central-observe af hallucination-guardens beslutning (§7.2). | [src](../../../core/services/hallucination_guard.py#L325) |
| function | `inject_memory_into_prompt` | `(message, chat_messages, *, memory_path=…)` | Inject relevant memory as a system-role message into the prompt. | [src](../../../core/services/hallucination_guard.py#L349) |

## `core/services/handover_tools.py`
_write_handover — værktøjet der lader mig skrive min egen overdragelse._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_exec_write_handover` | `(args)` | — | [src](../../../core/services/handover_tools.py#L20) |

## `core/services/hardware_body.py`
_Hardware body — collects CPU/GPU/RAM/VRAM/disk/temp signals._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `get_hardware_state` | `()` | Return current hardware state. Cached for 30s. Never raises. | [src](../../../core/services/hardware_body.py#L22) |
| function | `_collect` | `()` | — | [src](../../../core/services/hardware_body.py#L34) |
| function | `_somatic_overlay` | `(state)` | — | [src](../../../core/services/hardware_body.py#L98) |
| function | `_compute_pressure` | `(state)` | Compute overall pressure: low / medium / high / critical. | [src](../../../core/services/hardware_body.py#L121) |
| function | `_derive_energy_budget` | `(energy_level, drain_score, pressure)` | — | [src](../../../core/services/hardware_body.py#L172) |
| function | `_derive_circadian_preference` | `(clock_phase)` | — | [src](../../../core/services/hardware_body.py#L189) |
| function | `_derive_wake_state` | `(clock_phase, energy_level)` | — | [src](../../../core/services/hardware_body.py#L195) |
| function | `build_hardware_body_surface` | `()` | — | [src](../../../core/services/hardware_body.py#L204) |
| function | `run_hardware_body_tick` | `(*, trigger=…, last_visible_at=…)` | Cadence-producer: Jarvis mærker sin egen krop (rådets #1 — "start med kroppen"). | [src](../../../core/services/hardware_body.py#L213) |
| function | `register_hardware_body_producer` | `()` | Registrér krop-sansningen som cadence-producer (~hvert 60s — hardware ændrer sig | [src](../../../core/services/hardware_body.py#L270) |
| function | `_emit_body_event` | `(metric, value)` | — | [src](../../../core/services/hardware_body.py#L283) |

## `core/services/harness_profile.py`
_HarnessProfile — versionsstyret capability-lag pr. provider+model (MN-003)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `HarnessProfile` | `` | En routes capability. ``unknown`` er en gyldig og hyppig værdi. | [src](../../../core/services/harness_profile.py#L100) |
| method | `HarnessProfile.as_dict` | `(self)` | Logbar form — det der skrives ved request-dump og route-trace. | [src](../../../core/services/harness_profile.py#L127) |
| method | `HarnessProfile.unresolved_for` | `(self, *fields)` | Returnér de udpegede capability-felter som profilen ikke kan afgoere. | [src](../../../core/services/harness_profile.py#L131) |
| function | `_protocol_for` | `(provider)` | (protocol, kilde) for provideren — katalogets eller runtime-adapterens angivelse. | [src](../../../core/services/harness_profile.py#L141) |
| function | `_router_base_url` | `(provider)` | Base-URL fra provider-routerens registry — hvis provideren staar der. | [src](../../../core/services/harness_profile.py#L162) |
| function | `_reasoning_continuity` | `(provider, model)` | Bevarer route provider-native reasoning gennem tool-udvekslinger? | [src](../../../core/services/harness_profile.py#L177) |
| function | `_reasoning_replay_and_field` | `(provider, model, protocol, api_family, reasoning_continuity)` | Afgoer (requires_reasoning_replay, reasoning_field) fra verificeret metadata. | [src](../../../core/services/harness_profile.py#L194) |
| function | `_prompt_cache_and_usage` | `(provider, protocol, api_family)` | Afgoer (prompt_cache, usage_in_stream) ud fra maalte egenskaber. | [src](../../../core/services/harness_profile.py#L234) |
| function | `_tool_choice_none_honored` | `(provider, protocol)` | Afgoer om ``tool_choice='none'`` er maalt til at blive adlydt. | [src](../../../core/services/harness_profile.py#L243) |
| function | `_max_context` | `(provider, model)` | — | [src](../../../core/services/harness_profile.py#L257) |
| function | `resolve` | `(provider, model)` | Slå profilen op for en route. Ren laesning — ingen bivirkning. | [src](../../../core/services/harness_profile.py#L266) |
| function | `build_harness_profile_surface` | `()` | Mission Control-surface: hvilke routes kender vi, og hvad ved vi ikke? | [src](../../../core/services/harness_profile.py#L317) |

## `core/services/heartbeat_action_hints.py`
_Hvornår er en indre-livs-handling det rigtige valg? Vink til heartbeat-beslutningen._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_parse_iso` | `(value)` | — | [src](../../../core/services/heartbeat_action_hints.py#L34) |
| function | `chronicle_days_stale` | `()` | Døgn siden seneste kronik-post. ``None`` hvis ukendt. Self-safe. | [src](../../../core/services/heartbeat_action_hints.py#L45) |
| function | `chronicle_period_covered` | `()` | True når seneste kronik-post allerede dækker indeværende ISO-uge. | [src](../../../core/services/heartbeat_action_hints.py#L61) |
| function | `chronicle_hint` | `()` | Vink om at skrive kronik — kun når handlingen FAKTISK ville skrive noget. | [src](../../../core/services/heartbeat_action_hints.py#L83) |
| function | `inner_life_hints` | `()` | Alle aktive vink for indre-livs-handlinger. Tom liste når intet er forfaldent. | [src](../../../core/services/heartbeat_action_hints.py#L111) |
| function | `open_loop_backlog` | `()` | Antal åbne loops og den ældste post. ``None`` når lageret ikke kan læses. | [src](../../../core/services/heartbeat_action_hints.py#L156) |
| function | `open_loop_hint` | `()` | Vink om at følge et åbent loop op — kun når der er en reel ophobning. | [src](../../../core/services/heartbeat_action_hints.py#L178) |

## `core/services/heartbeat_boredom_action.py`
_Boredom-action input collection extracted from heartbeat_runtime.py._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_idle_hours_from_sessions` | `(sessions, now)` | Timer siden seneste samtale-aktivitet; None hvis ingen læsbar tid findes. | [src](../../../core/services/heartbeat_boredom_action.py#L10) |
| function | `execute_boredom_update` | `()` | Update boredom from current runtime truth and expose source counts. | [src](../../../core/services/heartbeat_boredom_action.py#L42) |

## `core/services/heartbeat_curriculum_cadence.py`
_Fast kadence for curriculum-materialisering — uden om action-vaelgeren._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_sidste_materialisering` | `(conn)` | Nyeste curriculum-task uanset origin, eller None hvis der ingen er. | [src](../../../core/services/heartbeat_curriculum_cadence.py#L42) |
| function | `_aktiv_db_sti` | `()` | — | [src](../../../core/services/heartbeat_curriculum_cadence.py#L60) |
| function | `_samme_base` | `(a, b)` | — | [src](../../../core/services/heartbeat_curriculum_cadence.py#L66) |
| function | `tick_curriculum_cadence` | `(*, now=…, db_path=…)` | Materialisér hvis der er gået mere end `CURRICULUM_INTERVAL_SECONDS`. | [src](../../../core/services/heartbeat_curriculum_cadence.py#L70) |
| function | `_desk_stempel_sti` | `()` | — | [src](../../../core/services/heartbeat_curriculum_cadence.py#L130) |
| function | `_laes_desk_stempel` | `()` | — | [src](../../../core/services/heartbeat_curriculum_cadence.py#L135) |
| function | `_skriv_desk_stempel` | `(nu)` | — | [src](../../../core/services/heartbeat_curriculum_cadence.py#L147) |
| function | `_maal_desk` | `()` | — | [src](../../../core/services/heartbeat_curriculum_cadence.py#L155) |
| function | `_spawn` | `(fn)` | Baggrundstraad: maalingen tager ~9 s og maa ikke blokere hjerteslaget. | [src](../../../core/services/heartbeat_curriculum_cadence.py#L208) |
| function | `tick_desk_measurement_cadence` | `(*, now=…)` | Kør `desk_render_capability.record()` hvis der er gået | [src](../../../core/services/heartbeat_curriculum_cadence.py#L213) |

## `core/services/heartbeat_daemon_ticks.py`
_Jarvis' indre daemoner — ét tik, uanset om han har travlt._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_forloebet_sekunder` | `()` | Sekunder siden forrige tik — maalt, ikke antaget. | [src](../../../core/services/heartbeat_daemon_ticks.py#L66) |
| function | `tik_indre_daemoner` | `()` | Tik alle indre daemoner én gang. Kaster aldrig. | [src](../../../core/services/heartbeat_daemon_ticks.py#L100) |
| function | `_tik_for_bruger` | `(arbejdsrum, bruger_id)` | Tik de arbejdsrums-bundne daemoner for ÉN bruger. | [src](../../../core/services/heartbeat_daemon_ticks.py#L433) |

## `core/services/heartbeat_delivery.py`
_Heartbeat-levering: de to veje et hjerteslag naar webchatten ad._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_recent_ping_history` | `(*, limit=…)` | Slaa op i `heartbeat_runtime` ved kaldetid — en modul-import ville vaere | [src](../../../core/services/heartbeat_delivery.py#L39) |
| function | `_owner_chat_session_id` | `(*, prefer_pinned)` | Vælg kun en session med ejerens kanoniske oprettelsesstempel. | [src](../../../core/services/heartbeat_delivery.py#L54) |
| function | `_deliver_heartbeat_proposal` | `(*, policy, tick_id, summary, proposed_action)` | — | [src](../../../core/services/heartbeat_delivery.py#L105) |
| function | `_deliver_heartbeat_ping_directly` | `(*, policy, tick_id, ping_text, summary)` | Deliver an LLM-authored ping straight to webchat. | [src](../../../core/services/heartbeat_delivery.py#L291) |

## `core/services/heartbeat_loop_runtime.py`
_Heartbeat consumers of the bounded loop-runtime attention surface._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `LoopRuntimeSurfaceUnavailable` | `` | The runtime surface did not provide its required item population. | [src](../../../core/services/heartbeat_loop_runtime.py#L19) |
| function | `active_attention_loops` | `(surface)` | Return active items from the bounded attention surface. | [src](../../../core/services/heartbeat_loop_runtime.py#L23) |
| function | `execute_compass_update` | `()` | Update Compass from active attention loops, preserving missing-data truth. | [src](../../../core/services/heartbeat_loop_runtime.py#L42) |

## `core/services/heartbeat_manage_runtime_work.py`
_Hjerteslagets `manage_runtime_work`-handling — udskilt fra heartbeat_runtime._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `execute_manage_runtime_work` | `(*, tick_id, workspace_dir)` | — | [src](../../../core/services/heartbeat_manage_runtime_work.py#L18) |

## `core/services/heartbeat_phases.py`
_Heartbeat phases — explicit Sense / Reflect / Act structure on top of existing tick._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_user_active_recently` | `(*, window_minutes=…)` | Cheap check: has any user-role chat message landed in the last N minutes? | [src](../../../core/services/heartbeat_phases.py#L40) |
| function | `_inner_tick_during_chat_enabled` | `()` | Skal de indre daemoner køre mens brugeren aktivt chatter (hans sind vågent mens I | [src](../../../core/services/heartbeat_phases.py#L65) |
| function | `_aktive_maal` | `(*, limit=…)` | Aktive mål fra BEGGE mål-butikker — de kan ikke være usynlige for sansningen. | [src](../../../core/services/heartbeat_phases.py#L77) |
| function | `sense_phase` | `(*, name=…)` | Gather signals for this tick. Pure-read — no side effects. | [src](../../../core/services/heartbeat_phases.py#L130) |
| function | `_classify_activity` | `(signals)` | Classify current activity level from signals. | [src](../../../core/services/heartbeat_phases.py#L208) |
| function | `_identify_priorities` | `(signals)` | Heuristic — what should this tick attend to? | [src](../../../core/services/heartbeat_phases.py#L218) |
| function | `reflect_phase` | `(signals)` | Synthesize reflection. Heuristic-only by default; LLM optional. | [src](../../../core/services/heartbeat_phases.py#L252) |
| function | `_collect_active_goals` | `()` | Fetch active goals for chain proposal targeting. | [src](../../../core/services/heartbeat_phases.py#L312) |
| function | `_propose_skill_chains_in_idle` | `(max_goals=…)` | Propose skill chains for active goals. Time-bounded, never blocks. | [src](../../../core/services/heartbeat_phases.py#L329) |
| function | `format_chain_proposals` | `(max_chars=…)` | Format recent chain proposals for awareness injection. | [src](../../../core/services/heartbeat_phases.py#L388) |
| function | `clear_chain_proposals` | `()` | Clear cached chain proposals (e.g. after execution or user dismiss). | [src](../../../core/services/heartbeat_phases.py#L411) |
| function | `get_chain_proposals` | `()` | Return current chain proposals for inspection. | [src](../../../core/services/heartbeat_phases.py#L416) |
| function | `productive_idle` | `(*, budget_seconds=…)` | Run light maintenance work when there's no clear action. Time-bounded. | [src](../../../core/services/heartbeat_phases.py#L421) |
| function | `act_phase` | `(*, signals, reflection, name=…, trigger=…)` | Either run normal heartbeat tick OR productive idle, based on reflection. | [src](../../../core/services/heartbeat_phases.py#L704) |
| function | `tick_with_phases` | `(*, name=…, trigger=…)` | Run all 3 phases in sequence, return structured result. | [src](../../../core/services/heartbeat_phases.py#L853) |
| function | `_exec_phased_tick` | `(args)` | — | [src](../../../core/services/heartbeat_phases.py#L929) |
| function | `_exec_sense_only` | `(args)` | Read-only: gather current signals without running reflection or action. | [src](../../../core/services/heartbeat_phases.py#L936) |

## `core/services/heartbeat_provider_fallback.py`
_Heartbeat provider fallback — cheap cloud lane when primary (Groq) fails._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `execute_openai_compat_heartbeat_prompt` | `(*, prompt, target, max_tokens=…, temperature=…, timeout=…, lane=…)` | Call an OpenAI-chat/completions-compatible provider for heartbeat. | [src](../../../core/services/heartbeat_provider_fallback.py#L62) |
| function | `try_heartbeat_cheap_fallback` | `(prompt, *, budget_s=…)` | Try cheap lane providers (skip groq + ollamafreeapi) as heartbeat fallback. | [src](../../../core/services/heartbeat_provider_fallback.py#L184) |

## `core/services/heartbeat_purpose.py`
_Hvad var heartbeat-slaget TIL? — én definition, fire formål._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `purpose_for_action` | `(action_type)` | Formålet med et slag ud fra dets handlingstype. | [src](../../../core/services/heartbeat_purpose.py#L154) |
| function | `known_action_types` | `()` | Alle klassificerede handlingstyper — til vagten mod tavs forældelse. | [src](../../../core/services/heartbeat_purpose.py#L167) |
| function | `action_types_in` | `(purpose)` | Handlingstyperne i én klasse. | [src](../../../core/services/heartbeat_purpose.py#L172) |
| function | `is_real_purpose` | `(purpose)` | True for de fire formål — False for bogføring, tomgang og ukendt. | [src](../../../core/services/heartbeat_purpose.py#L177) |
| function | `describe` | `()` | Klassificeringen som data — til docs, tests og værktøjer. | [src](../../../core/services/heartbeat_purpose.py#L182) |

## `core/services/heartbeat_runtime.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_inner_life_action_hints` | `()` | Tynd delegation til `heartbeat_action_hints` (Boy Scout: denne fil er 7.6k linjer). | [src](../../../core/services/heartbeat_runtime.py#L155) |
| function | `_scheduler_stop_event` | `()` | — | [src](../../../core/services/heartbeat_runtime.py#L210) |
| class | `HeartbeatExecutionResult` | `` | — | [src](../../../core/services/heartbeat_runtime.py#L256) |
| function | `start_heartbeat_scheduler` | `(*, name=…)` | Start planlægger-dæmonen. Selve tråden bor i heartbeat_scheduler. | [src](../../../core/services/heartbeat_runtime.py#L262) |
| function | `stop_heartbeat_scheduler` | `(*, name=…)` | — | [src](../../../core/services/heartbeat_runtime.py#L277) |
| function | `_heartbeat_scheduler_running` | `()` | Lever planlægger-tråden? Ét sted, så de fire kaldesteder ikke driver fra | [src](../../../core/services/heartbeat_runtime.py#L282) |
| function | `_cheap_heartbeat_schedule_state` | `(name)` | Compute just the schedule-state dict without touching sub-surfaces. | [src](../../../core/services/heartbeat_runtime.py#L289) |
| function | `poll_heartbeat_schedule` | `(*, name=…)` | — | [src](../../../core/services/heartbeat_runtime.py#L307) |
| function | `_advance_schedule_after_idle_beat` | `(*, name)` | Avancér skemaet let hvis det STADIG er 'due' efter en beat — dvs. beat'en landede i | [src](../../../core/services/heartbeat_runtime.py#L369) |
| function | `_run_heartbeat_tick_with_deadline` | `(*, name, trigger, deadline_seconds=…)` | Run a heartbeat tick on a background thread with a wall-clock deadline. | [src](../../../core/services/heartbeat_runtime.py#L401) |
| function | `_poll_heartbeat_schedule_with_trigger` | `(*, name, due_trigger)` | — | [src](../../../core/services/heartbeat_runtime.py#L462) |
| function | `heartbeat_runtime_surface` | `(name=…)` | — | [src](../../../core/services/heartbeat_runtime.py#L492) |
| function | `_heartbeat_runtime_surface_uncached` | `(name=…)` | — | [src](../../../core/services/heartbeat_runtime.py#L516) |
| function | `_build_cognitive_surfaces` | `()` | Build cognitive architecture surfaces safely (never raise). | [src](../../../core/services/heartbeat_runtime.py#L618) |
| function | `_safe_surface` | `(target, key, builder)` | Call builder and store result; swallow any errors. | [src](../../../core/services/heartbeat_runtime.py#L1203) |
| function | `run_heartbeat_tick` | `(*, name=…, trigger=…)` | — | [src](../../../core/services/heartbeat_runtime.py#L1261) |
| function | `_daemon_pool_worker` | `(task_q)` | Koer opgaver fra egen koe indtil TTL udloeber uden nyt arbejde. | [src](../../../core/services/heartbeat_runtime.py#L1304) |
| function | `_daemon_pool_dispatch` | `(runner, box)` | Giv opgaven til en ledig daemon-traad — eller foes en frisk. | [src](../../../core/services/heartbeat_runtime.py#L1337) |
| function | `_daemon_pool_release` | `(t, q)` | Laeg traaden tilbage i puljen, saa naeste kald kan genbruge den. | [src](../../../core/services/heartbeat_runtime.py#L1367) |
| function | `_daemon_tick_with_deadline` | `(name, fn, *args, deadline_seconds=…, **kwargs)` | Run a daemon tick on a background thread with a wall-clock deadline. | [src](../../../core/services/heartbeat_runtime.py#L1373) |
| function | `_run_heartbeat_tick_locked` | `(*, name=…, trigger=…)` | — | [src](../../../core/services/heartbeat_runtime.py#L1448) |
| function | `load_heartbeat_policy` | `(name=…)` | — | [src](../../../core/services/heartbeat_runtime.py#L2335) |
| function | `_build_heartbeat_context` | `(*, policy, merged_state, trigger)` | — | [src](../../../core/services/heartbeat_runtime.py#L2386) |
| function | `_build_heartbeat_cognitive_frame` | `(*, merged_state)` | — | [src](../../../core/services/heartbeat_runtime.py#L2606) |
| function | `_build_executive_visible_state` | `(*, merged_state, context)` | — | [src](../../../core/services/heartbeat_runtime.py#L2626) |
| function | `_decide_executive_action` | `(*, merged_state, context, now_iso)` | — | [src](../../../core/services/heartbeat_runtime.py#L2645) |
| function | `_execute_executive_decision` | `(executive_decision)` | — | [src](../../../core/services/heartbeat_runtime.py#L2712) |
| function | `_log_liveness_dedup` | `(signal, trigger)` | — | [src](../../../core/services/heartbeat_runtime.py#L2752) |
| function | `_build_heartbeat_liveness_signal` | `(*, merged_state, trigger)` | — | [src](../../../core/services/heartbeat_runtime.py#L2775) |
| function | `_select_heartbeat_target` | `(policy=…)` | — | [src](../../../core/services/heartbeat_runtime.py#L3379) |
| function | `_runtime_selected_local_target` | `(*, settings)` | — | [src](../../../core/services/heartbeat_runtime.py#L3504) |
| function | `_phase1_rule_based_decision` | `(*, policy, open_loops, liveness=…, prompt=…)` | Rule-based heartbeat decision for phase1-runtime or LLM-failure fallback. | [src](../../../core/services/heartbeat_runtime.py#L3527) |
| function | `_execute_heartbeat_model` | `(*, prompt, target, policy, open_loops, liveness=…)` | — | [src](../../../core/services/heartbeat_runtime.py#L3637) |
| function | `_recent_ping_history` | `(*, limit=…)` | Return the last N assistant ping_text strings already delivered. | [src](../../../core/services/heartbeat_runtime.py#L3748) |
| function | `_user_recently_active` | `(minutes)` | Return True if any user-role chat message landed within the window. | [src](../../../core/services/heartbeat_runtime.py#L3782) |
| function | `_active_chat_gate_blocked_result` | `(*, tick_id, decision_type, minutes)` | Build the blocked-result + emit deferred event for active-chat gate. | [src](../../../core/services/heartbeat_runtime.py#L3815) |
| function | `_heartbeat_prompt_text` | `(base_text)` | — | [src](../../../core/services/heartbeat_runtime.py#L3845) |
| function | `_parse_heartbeat_decision` | `(raw_text)` | — | [src](../../../core/services/heartbeat_runtime.py#L3972) |
| function | `_parse_heartbeat_decision_bounded` | `(raw_text)` | — | [src](../../../core/services/heartbeat_runtime.py#L3994) |
| function | `_bounded_heartbeat_failure_decision` | `(*, failure_kind, detail, target)` | — | [src](../../../core/services/heartbeat_runtime.py#L4008) |
| function | `_validate_heartbeat_decision` | `(*, decision, policy, workspace_dir, tick_id)` | — | [src](../../../core/services/heartbeat_runtime.py#L4034) |
| function | `_dispatch_runtime_hook_events_safely` | `(*, event_kinds=…, limit=…)` | — | [src](../../../core/services/heartbeat_runtime.py#L4626) |
| function | `_recover_bounded_heartbeat_liveness_decision` | `(*, decision, policy, liveness)` | — | [src](../../../core/services/heartbeat_runtime.py#L4646) |
| function | `_run_bounded_conflict_resolution` | `(*, decision, context, policy)` | Run conflict resolution using existing runtime signals. | [src](../../../core/services/heartbeat_runtime.py#L4704) |
| function | `_apply_conflict_resolution_to_decision` | `(*, decision, conflict_trace)` | Apply conflict resolution to modify or preserve the decision. | [src](../../../core/services/heartbeat_runtime.py#L4791) |
| function | `_execute_continue_internal` | `(*, conflict_trace, trigger)` | Execute a bounded internal continuation when conflict chose continue_internal. | [src](../../../core/services/heartbeat_runtime.py#L4807) |
| function | `_heartbeat_ping_candidate_ready` | `(*, policy)` | — | [src](../../../core/services/heartbeat_runtime.py#L4862) |
| function | `_execute_heartbeat_internal_action` | `(*, action_type, tick_id, workspace_dir)` | — | [src](../../../core/services/heartbeat_runtime.py#L4883) |
| function | `_summarize_heartbeat_capability_invocations` | `(invocations)` | — | [src](../../../core/services/heartbeat_runtime.py#L6264) |
| function | `_record_heartbeat_outcome` | `(*, policy, persisted, tick_id, trigger, tick_status, decision_type, decision_summary, decision_reason, blocked_reason, currently_ticking, last_trigger_source, provider, model, lane, budget_status, model_source=…, resolution_status=…, fallback_used=…, execution_status=…, parse_status=…, ping_eligible, ping_result, action_status, action_summary, action_type, action_artifact, raw_response, input_tokens, output_tokens, cost_usd, started_at, finished_at, workspace_dir)` | — | [src](../../../core/services/heartbeat_runtime.py#L6304) |
| function | `_merge_runtime_state` | `(*, policy, persisted, now)` | — | [src](../../../core/services/heartbeat_runtime.py#L6482) |
| function | `_tick_blocked_reason` | `(merged_state)` | — | [src](../../../core/services/heartbeat_runtime.py#L6572) |
| function | `_compute_next_tick_at` | `(*, interval_minutes, last_tick_at, enabled)` | — | [src](../../../core/services/heartbeat_runtime.py#L6586) |
| function | `_resolve_tick_activity_state` | `(*, persisted, now)` | — | [src](../../../core/services/heartbeat_runtime.py#L6596) |
| function | `_write_heartbeat_state_artifact` | `(*, workspace_dir, payload)` | — | [src](../../../core/services/heartbeat_runtime.py#L6632) |
| function | `_default_persisted_state` | `()` | — | [src](../../../core/services/heartbeat_runtime.py#L6647) |
| function | `_heartbeat_state_summary` | `(*, enabled, schedule_status, last_decision_type, last_result)` | — | [src](../../../core/services/heartbeat_runtime.py#L6686) |
| function | `_persist_runtime_state` | `(*, policy, persisted, now, overrides)` | — | [src](../../../core/services/heartbeat_runtime.py#L6700) |
| function | `_load_provider_api_key` | `(*, provider, profile)` | — | [src](../../../core/services/heartbeat_runtime.py#L6763) |
| function | `record_phased_tick` | `(*, name, trigger, result)` | Skriv et faset tik ind i uret — saa kadencen faktisk rykker. | [src](../../../core/services/heartbeat_runtime.py#L6790) |
| function | `_heartbeat_busy_result` | `(*, name, trigger)` | — | [src](../../../core/services/heartbeat_runtime.py#L6865) |
| function | `_detect_startup_drift` | `(*, name, phase, overrides, actual_state)` | Compare intended overrides against what SELECT-back actually returned. | [src](../../../core/services/heartbeat_runtime.py#L6916) |
| function | `_persist_runtime_state_with_diagnostics` | `(*, name, phase, policy, persisted, now, overrides)` | Wrapper around _persist_runtime_state that re-raises with stack trace | [src](../../../core/services/heartbeat_runtime.py#L6980) |
| function | `_prepare_scheduler_startup` | `(*, name)` | — | [src](../../../core/services/heartbeat_runtime.py#L7021) |
| function | `_mark_scheduler_health` | `(*, name, health)` | Sæt scheduler_health — kaldes af dæmon-tråden selv efter første iteration. | [src](../../../core/services/heartbeat_runtime.py#L7159) |
| function | `_mark_scheduler_stopped` | `(*, name)` | — | [src](../../../core/services/heartbeat_runtime.py#L7173) |
| function | `_emit_schedule_transitions` | `(state)` | — | [src](../../../core/services/heartbeat_runtime.py#L7198) |
| function | `_heartbeat_runtime_bias_from_recent_work` | `(*, kind)` | — | [src](../../../core/services/heartbeat_runtime.py#L7239) |
| function | `call_heartbeat_llm_simple` | `(prompt, *, max_tokens=…)` | Call the heartbeat model with a plain prompt. Returns the response text. | [src](../../../core/services/heartbeat_runtime.py#L7285) |

## `core/services/heartbeat_runtime_helpers.py`
_Pure leaf helpers extracted from ``heartbeat_runtime``._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_log_debug` | `(message, **fields)` | — | [src](../../../core/services/heartbeat_runtime_helpers.py#L25) |
| function | `_hours_since_iso` | `(value)` | — | [src](../../../core/services/heartbeat_runtime_helpers.py#L33) |
| function | `_detect_visible_language` | `()` | Detect the language Bjørn is currently using in webchat. | [src](../../../core/services/heartbeat_runtime_helpers.py#L47) |
| function | `_classify_heartbeat_execution_exception` | `(exc)` | — | [src](../../../core/services/heartbeat_runtime_helpers.py#L105) |
| function | `_http_error_detail` | `(exc)` | — | [src](../../../core/services/heartbeat_runtime_helpers.py#L114) |
| function | `_parse_heartbeat_key_values` | `(text)` | — | [src](../../../core/services/heartbeat_runtime_helpers.py#L124) |
| function | `_parse_bool` | `(value, *, default, truthy=…)` | — | [src](../../../core/services/heartbeat_runtime_helpers.py#L136) |
| function | `_parse_int` | `(value, *, default, minimum)` | — | [src](../../../core/services/heartbeat_runtime_helpers.py#L154) |
| function | `_extract_json_object` | `(text)` | — | [src](../../../core/services/heartbeat_runtime_helpers.py#L164) |
| function | `_extract_openai_text` | `(data)` | — | [src](../../../core/services/heartbeat_runtime_helpers.py#L192) |
| function | `_extract_openrouter_text` | `(data)` | — | [src](../../../core/services/heartbeat_runtime_helpers.py#L208) |
| function | `_parse_dt` | `(value)` | — | [src](../../../core/services/heartbeat_runtime_helpers.py#L219) |
| function | `_estimate_tokens` | `(text)` | — | [src](../../../core/services/heartbeat_runtime_helpers.py#L228) |
| function | `_value_drifted` | `(expected, actual)` | True if expected ≠ actual under tolerant comparison. | [src](../../../core/services/heartbeat_runtime_helpers.py#L232) |

## `core/services/heartbeat_runtime_influence.py`
_``_build_influence_trace`` extracted from ``heartbeat_runtime`` (Boy-Scout)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_build_influence_trace` | `(*, private_brain, liveness, self_knowledge_summary, embodied_state=…, affective_meta_state=…, epistemic_runtime_state=…, loop_runtime=…, prompt_evolution=…, subagent_ecology=…, council_runtime=…, adaptive_planner=…, adaptive_reasoning=…, dream_influence=…, guided_learning=…, adaptive_learning=…, self_system_code_awareness=…, tool_intent=…)` | Build a bounded trace of what cognitive inputs were available to heartbeat. | [src](../../../core/services/heartbeat_runtime_influence.py#L27) |

## `core/services/heartbeat_runtime_providers.py`
_Concrete heartbeat provider-executor bodies extracted from ``heartbeat_runtime``._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_bogfoer_ollama_kald` | `(*, provider, model, input_tokens, output_tokens, cache_hit_tokens, cache_miss_tokens, lane=…)` | Heartbeat-lanens indgang til den fælles Ollama-bogføring. | [src](../../../core/services/heartbeat_runtime_providers.py#L26) |
| function | `_execute_ollama_prompt` | `(*, prompt, target)` | — | [src](../../../core/services/heartbeat_runtime_providers.py#L60) |
| function | `_execute_openai_prompt` | `(*, prompt, target)` | — | [src](../../../core/services/heartbeat_runtime_providers.py#L125) |
| function | `_execute_openrouter_prompt` | `(*, prompt, target)` | — | [src](../../../core/services/heartbeat_runtime_providers.py#L151) |
| function | `_execute_groq_prompt` | `(*, prompt, target)` | — | [src](../../../core/services/heartbeat_runtime_providers.py#L195) |

## `core/services/heartbeat_scheduler.py`
_Hjerteslagets dæmon — tråden der spørger «er det tid?» hvert 30. sekund._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `is_running` | `()` | Lever planlægger-tråden? | [src](../../../core/services/heartbeat_scheduler.py#L49) |
| function | `iterations` | `()` | Antal gennemløb siden tråden startede. Står tallet stille, er løkken væk. | [src](../../../core/services/heartbeat_scheduler.py#L59) |
| function | `stop_event` | `()` | — | [src](../../../core/services/heartbeat_scheduler.py#L64) |
| function | `start` | `(*, name=…)` | Start dæmonen. Er den allerede i gang, sker der ingenting. | [src](../../../core/services/heartbeat_scheduler.py#L68) |
| function | `stop` | `(*, name=…)` | — | [src](../../../core/services/heartbeat_scheduler.py#L113) |
| function | `_parse_iso` | `(value)` | — | [src](../../../core/services/heartbeat_scheduler.py#L133) |
| function | `assess_liveness` | `(*, scheduler_active, scheduler_health, next_tick_at, last_tick_at=…, interval_minutes=…, thread_running, iterations_count, db_last_tick_started_at=…, now=…)` | Dom om dæmonen LEVER, ud fra målinger — ikke ud fra flaget alene. | [src](../../../core/services/heartbeat_scheduler.py#L150) |
| function | `watchdog_is_running` | `()` | Lever den uafhængige vagttråd i denne proces? | [src](../../../core/services/heartbeat_scheduler.py#L236) |
| function | `watchdog_check` | `(*, now=…)` | Én kontrol. Genstarter kun hvis STALLED OG iterations() ikke er steget | [src](../../../core/services/heartbeat_scheduler.py#L241) |
| function | `_watchdog_loop` | `()` | — | [src](../../../core/services/heartbeat_scheduler.py#L285) |
| function | `start_watchdog` | `()` | Idempotent. Stoppes ikke af stop() — et bevidst stop sætter | [src](../../../core/services/heartbeat_scheduler.py#L293) |
| function | `stop_watchdog` | `()` | — | [src](../../../core/services/heartbeat_scheduler.py#L306) |
| function | `_loop` | `(*, name, startup_recovery_requested)` | — | [src](../../../core/services/heartbeat_scheduler.py#L312) |

