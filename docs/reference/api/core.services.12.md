# `core.services.12` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `core/services/curiosity_budget.py`
_Curiosity-budget service — Phase 1 (AGI track #6 Åben udforskning)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `ensure_schema` | `()` | Idempotently create curiosity_observations table + indexes. | [src](../../../core/services/curiosity_budget.py#L32) |
| function | `_today_iso` | `()` | — | [src](../../../core/services/curiosity_budget.py#L71) |
| function | `load_or_reset_budget` | `()` | Return current budget state. Resets to 5/5 if stored date != today. | [src](../../../core/services/curiosity_budget.py#L75) |
| function | `decrement_budget` | `(*, action, observation_id)` | Reduce remaining by 1, append to used_today, persist. | [src](../../../core/services/curiosity_budget.py#L92) |
| function | `remaining_today` | `()` | — | [src](../../../core/services/curiosity_budget.py#L121) |
| function | `record_observation` | `(action, args_json, observation_text, follow_up_hint)` | Persist an observation row; return the generated obs_id. | [src](../../../core/services/curiosity_budget.py#L129) |
| function | `fetch_recent_observations` | `(*, limit=…)` | Return newest-first list of recent observations (for awareness). | [src](../../../core/services/curiosity_budget.py#L156) |
| function | `_safe_publish` | `(family_event, payload)` | — | [src](../../../core/services/curiosity_budget.py#L173) |
| function | `curiosity_enabled` | `()` | Read killswitch from settings. Fail-open: settings errors → True. | [src](../../../core/services/curiosity_budget.py#L185) |
| function | `idle_window_open` | `()` | — | [src](../../../core/services/curiosity_budget.py#L197) |
| function | `open_idle_window` | `()` | Mark window open IF there's still budget. No-op if budget exhausted. | [src](../../../core/services/curiosity_budget.py#L202) |
| function | `close_idle_window` | `(*, reason)` | Close the window. Reason is logged for diagnostics. | [src](../../../core/services/curiosity_budget.py#L212) |
| function | `format_curiosity_window_for_awareness` | `()` | Render the curiosity window text for prompt_contract injection. | [src](../../../core/services/curiosity_budget.py#L225) |

## `core/services/curiosity_consolidation.py`
_Curiosity-observations weekly consolidation._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `ensure_schema` | `()` | — | [src](../../../core/services/curiosity_consolidation.py#L27) |
| function | `_fetch_observations` | `(since, until)` | — | [src](../../../core/services/curiosity_consolidation.py#L51) |
| function | `_build_prompt` | `(observations)` | — | [src](../../../core/services/curiosity_consolidation.py#L66) |
| function | `run_consolidation` | `(*, now=…)` | Build a consolidation note from last 7d observations. | [src](../../../core/services/curiosity_consolidation.py#L83) |
| function | `latest_consolidation_for_awareness` | `()` | Awareness section showing the most recent consolidation (≤7d old). | [src](../../../core/services/curiosity_consolidation.py#L127) |

## `core/services/curiosity_daemon.py`
_Curiosity daemon — detects gaps in Jarvis' thought stream and generates curiosity signals._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_persist_open_questions` | `()` | — | [src](../../../core/services/curiosity_daemon.py#L22) |
| function | `tick_curiosity_daemon` | `(fragments)` | Scan thought stream fragments for gaps. fragments: recent fragment buffer (latest first). | [src](../../../core/services/curiosity_daemon.py#L36) |
| function | `_detect_gap` | `(fragments)` | Return the FULL source fragment (not clipped) so the signal can point | [src](../../../core/services/curiosity_daemon.py#L58) |
| function | `_clip_topic` | `(text, limit=…)` | Clip the topic label at a word boundary — never mid-word. | [src](../../../core/services/curiosity_daemon.py#L69) |
| function | `_generate_curiosity_signal` | `(topic, gap_type)` | Compose a short curiosity-signal label from the detected gap. | [src](../../../core/services/curiosity_daemon.py#L81) |
| function | `_curiosity_cue` | `(*, topic, gap_type)` | — | [src](../../../core/services/curiosity_daemon.py#L95) |
| function | `_source_fragment_ref` | `(source_fragment)` | Resolve the source reference for the fragment the signal came from. | [src](../../../core/services/curiosity_daemon.py#L112) |
| function | `_store_curiosity` | `(signal, source_fragment=…)` | — | [src](../../../core/services/curiosity_daemon.py#L139) |
| function | `get_latest_curiosity` | `()` | — | [src](../../../core/services/curiosity_daemon.py#L174) |
| function | `build_curiosity_surface` | `()` | — | [src](../../../core/services/curiosity_daemon.py#L178) |

## `core/services/curiosity_hypothesis_debt.py`
_Active curiosity with hypothesis debt._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `register_hypothesis_debt` | `(*, hypothesis, why_it_matters, resolving_observation, source=…, priority=…)` | — | [src](../../../core/services/curiosity_hypothesis_debt.py#L16) |
| function | `maybe_register_from_text` | `(*, text, source=…)` | Registrér en aaben hypotese hvis teksten rummer en. | [src](../../../core/services/curiosity_hypothesis_debt.py#L64) |
| function | `build_curiosity_debt_surface` | `(*, limit=…)` | — | [src](../../../core/services/curiosity_hypothesis_debt.py#L100) |
| function | `build_curiosity_debt_prompt_section` | `()` | — | [src](../../../core/services/curiosity_hypothesis_debt.py#L113) |
| function | `_load` | `()` | — | [src](../../../core/services/curiosity_hypothesis_debt.py#L124) |
| function | `_save` | `(state)` | — | [src](../../../core/services/curiosity_hypothesis_debt.py#L129) |

## `core/services/current_pull.py`
_Current pull — Jarvis' weekly self-set desire field._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `tick_current_pull_daemon` | `()` | Weekly daemon tick. Generates a new pull if none active, expired, or stale. | [src](../../../core/services/current_pull.py#L44) |
| function | `_collect_appetite_texts` | `(*, days_back)` | Pull active appetite labels for landscape embedding. | [src](../../../core/services/current_pull.py#L142) |
| function | `_collect_chronicle_texts` | `(*, days_back)` | Pull chronicle narratives from the last `days_back` days. | [src](../../../core/services/current_pull.py#L163) |
| function | `_collect_journal_texts` | `(*, days_back)` | Pull journal entry bodies from the last `days_back` days. | [src](../../../core/services/current_pull.py#L191) |
| function | `_compute_landscape_embedding` | `()` | Build a mean-pooled embedding from the last 3 days of desire signals. | [src](../../../core/services/current_pull.py#L236) |
| function | `_pull_is_stale` | `(pull_text)` | Return (is_stale, cos_score). | [src](../../../core/services/current_pull.py#L264) |
| function | `_staleness_check_enabled` | `()` | — | [src](../../../core/services/current_pull.py#L291) |
| function | `_should_run_staleness_check` | `(state, *, interval_hours)` | Throttle: only run the embedding check every `interval_hours`. | [src](../../../core/services/current_pull.py#L298) |
| function | `_archive_refresh_event` | `(*, state, refreshed_at, reason, stale_score, previous_pull)` | Append a refresh event to state['refresh_history'], capped at 5 (FIFO). | [src](../../../core/services/current_pull.py#L312) |
| function | `get_current_pull_for_prompt` | `()` | Return prompt fragment for visible chat injection — or empty string. | [src](../../../core/services/current_pull.py#L333) |
| function | `build_current_pull_surface` | `()` | — | [src](../../../core/services/current_pull.py#L360) |
| function | `_generate_pull` | `()` | Ask Jarvis what pulls at him right now. Returns one Danish sentence. | [src](../../../core/services/current_pull.py#L386) |
| function | `_sanitize` | `(raw)` | — | [src](../../../core/services/current_pull.py#L431) |
| function | `_expire_if_stale` | `()` | — | [src](../../../core/services/current_pull.py#L438) |
| function | `_load_state` | `()` | — | [src](../../../core/services/current_pull.py#L459) |
| function | `_enabled` | `()` | — | [src](../../../core/services/current_pull.py#L464) |

## `core/services/curriculum_prompt.py`
_Bounded prompt projection of the generated learning curriculum._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `build_learning_curriculum_prompt_section` | `(*, limit=…)` | Render classified curriculum items for the visible prompt. | [src](../../../core/services/curriculum_prompt.py#L12) |

## `core/services/daemon_health.py`
_Daemon-helbred (Fase 1) — gør de standalone daemon-tråde + silent eventbus-listeners_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `note_error` | `(daemon, error, **data)` | En daemon/listener fejlede. → observe (cluster=system, nerve=daemon_health, ok=False). | [src](../../../core/services/daemon_health.py#L17) |
| function | `note_tick` | `(daemon, *, ok=…, **data)` | En daemon kørte en cyklus. Valgfri helbreds-puls (brug sparsomt — fejl er hovedsignalet). | [src](../../../core/services/daemon_health.py#L30) |
| function | `daemon_health_summary` | `(*, window=…)` | Read-only: hvilke daemons har fejlet i seneste trace (til MC/debug). Self-safe. | [src](../../../core/services/daemon_health.py#L42) |

## `core/services/daemon_lane_switch.py`
_Live kill switch for daemon-lanens public-safe-rute._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_som_bool` | `(value, *, default)` | Tolk en JSON/env-værdi som bool. | [src](../../../core/services/daemon_lane_switch.py#L74) |
| function | `_read_live` | `()` | Læs flaget fra env → runtime.json → default. Kaster aldrig. | [src](../../../core/services/daemon_lane_switch.py#L94) |
| function | `public_safe_free_first` | `()` | True = public-safe-daemons må bruge den gratis balancer. | [src](../../../core/services/daemon_lane_switch.py#L112) |
| function | `set_public_safe_free_first` | `(enabled)` | Flip flaget i runtime.json (atomisk, med backup) og invalider cachen. | [src](../../../core/services/daemon_lane_switch.py#L130) |
| function | `invalidate_cache` | `()` | Tving næste ``public_safe_free_first()`` til at læse filen igen. | [src](../../../core/services/daemon_lane_switch.py#L152) |
| function | `_main` | `(argv)` | — | [src](../../../core/services/daemon_lane_switch.py#L158) |

## `core/services/daemon_llm.py`
_Shared LLM call for daemons — cheap lane first, heartbeat model fallback._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_note_call` | `(daemon_name, hit)` | Registrér ét daemon_llm-kald + om det ramte cachen → central_timeseries. Self-safe. | [src](../../../core/services/daemon_llm.py#L25) |
| function | `daemon_llm_cache_snapshot` | `()` | Read-only: pr. daemon kald + cache-hits + hit-rate. Lav hit-rate + højt kald = | [src](../../../core/services/daemon_llm.py#L58) |
| function | `_get_cache_ttl` | `(daemon_name)` | Return TTL in seconds for a daemon. 0 means no caching. | [src](../../../core/services/daemon_llm.py#L99) |
| function | `_check_cache` | `(cache_key)` | Return cached response if present and not expired, else None. | [src](../../../core/services/daemon_llm.py#L104) |
| function | `_store_cache` | `(cache_key, text, daemon_name)` | Store response in cache with daemon-specific TTL. | [src](../../../core/services/daemon_llm.py#L116) |
| function | `daemon_llm_call` | `(prompt, *, max_len=…, fallback=…, daemon_name=…)` | Call LLM for daemon output. Tries cache first, then cheap lane (Groq), | [src](../../../core/services/daemon_llm.py#L129) |
| function | `tegn_for_tokens` | `(tokens)` | Oversaet et token-budget til den TEGN-graense `max_len` klipper paa. | [src](../../../core/services/daemon_llm.py#L166) |
| function | `quality_daemon_llm_call` | `(prompt, *, max_len=…, fallback=…, daemon_name=…)` | Call path for QUALITY-CRITICAL daemons (self-review, decision-review, | [src](../../../core/services/daemon_llm.py#L184) |
| function | `daemon_public_safe_llm_call` | `(prompt, *, max_len=…, fallback=…, daemon_name=…)` | Call path reserved for PUBLIC-SAFE prompts. | [src](../../../core/services/daemon_llm.py#L308) |
| function | `_gratis_balancer_foerst` | `()` | Live kill switch for public-safe-daemons. Fejler ALDRIG. | [src](../../../core/services/daemon_llm.py#L330) |
| function | `_estimer_tokens` | `(text)` | Grov token-estimat når provideren ikke returnerer et tal. | [src](../../../core/services/daemon_llm.py#L347) |
| function | `_daemon_llm_call_impl` | `(prompt, *, max_len, fallback, daemon_name, public_safe)` | — | [src](../../../core/services/daemon_llm.py#L362) |

## `core/services/daemon_manager.py`
_Daemon Manager — registry, lifecycle control, and state persistence for all daemons._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_state_file` | `()` | — | [src](../../../core/services/daemon_manager.py#L20) |
| function | `get_daemon_names` | `()` | — | [src](../../../core/services/daemon_manager.py#L856) |
| function | `_load_state` | `()` | — | [src](../../../core/services/daemon_manager.py#L860) |
| function | `_save_state` | `(state)` | — | [src](../../../core/services/daemon_manager.py#L870) |
| function | `_get_daemon_state` | `(name)` | — | [src](../../../core/services/daemon_manager.py#L876) |
| function | `_set_daemon_state` | `(name, updates)` | — | [src](../../../core/services/daemon_manager.py#L880) |
| function | `_require_known` | `(name)` | — | [src](../../../core/services/daemon_manager.py#L888) |
| function | `is_enabled` | `(name)` | Return True if the named daemon should run. Unknown daemons return True (safe default). | [src](../../../core/services/daemon_manager.py#L894) |
| function | `set_daemon_enabled` | `(name, enabled)` | — | [src](../../../core/services/daemon_manager.py#L903) |
| function | `get_effective_cadence` | `(name)` | Return interval in minutes: override if set, else default. | [src](../../../core/services/daemon_manager.py#L908) |
| function | `_tick_resume` | `(result)` | Et resumé der kan svare på om et medlem kørte. | [src](../../../core/services/daemon_manager.py#L928) |
| function | `_tick_fejl` | `(result)` | Udled om et tick-resultat bærer en fejl — og hvad den siger. | [src](../../../core/services/daemon_manager.py#L970) |
| function | `_rapportér_tick_fejl` | `(name, fejl)` | Send tick-fejlen til Centralen gennem daemon_health. | [src](../../../core/services/daemon_manager.py#L993) |
| function | `record_daemon_tick` | `(name, result)` | Record last_run_at and a summary of the tick result. Called by heartbeat_runtime. | [src](../../../core/services/daemon_manager.py#L999) |
| function | `_hours_since` | `(iso)` | — | [src](../../../core/services/daemon_manager.py#L1014) |
| function | `get_all_daemon_states` | `()` | Return status for all registered daemons. | [src](../../../core/services/daemon_manager.py#L1026) |
| function | `control_daemon` | `(name, action, *, interval_minutes=…)` | Control a daemon. Actions: enable, disable, restart, set_interval. | [src](../../../core/services/daemon_manager.py#L1051) |
| function | `_restart_daemon` | `(name)` | Clear the module-level state variable so the daemon fires on next heartbeat tick. | [src](../../../core/services/daemon_manager.py#L1082) |

## `core/services/daemon_memory_safeguard.py`
_Daemon memory safeguard — post-hoc check that Jarvis saved what mattered._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `build_memory_safeguard_surface` | `()` | Mission Control surface for the memory safeguard daemon. | [src](../../../core/services/daemon_memory_safeguard.py#L41) |
| function | `run` | `(**kwargs)` | Check last assistant turn for missed saves. Called by heartbeat. | [src](../../../core/services/daemon_memory_safeguard.py#L101) |

## `core/services/daemon_state_surface.py`
_Samlet flade for daemon- og runtime-lagene — de build_*_surface ingen indgang havde._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `producer_names` | `()` | Navnene i kald-raekkefoelge, paa tvaers af grupperne — til test. | [src](../../../core/services/daemon_state_surface.py#L151) |
| function | `group_names` | `()` | Gruppe-navnene i definitions-raekkefoelge. | [src](../../../core/services/daemon_state_surface.py#L156) |
| function | `_call` | `(name, mod_path, fn_attr)` | Kald én producent. En defekt maa ikke skjule de oevrige. | [src](../../../core/services/daemon_state_surface.py#L161) |
| function | `build_daemon_state_surface` | `()` | Kald alle producenter og returnér deres egne signaler, grupperet. Kaster ALDRIG. | [src](../../../core/services/daemon_state_surface.py#L175) |

## `core/services/daily_journal.py`
_Daily journal synthesizer._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_connect` | `()` | Frisk forbindelse der LUKKES ved `with`-exit (rettet 12/10-2026). | [src](../../../core/services/daily_journal.py#L50) |
| function | `_journal_path_for` | `(day)` | — | [src](../../../core/services/daily_journal.py#L68) |
| function | `journal_exists_for` | `(day)` | Findes der allerede en journal for denne dato? | [src](../../../core/services/daily_journal.py#L73) |
| function | `_fetch_chat_pairs_for_day` | `(day, limit=…)` | Hent user/assistant beskeder fra visible-chat sessions for denne dag. | [src](../../../core/services/daily_journal.py#L80) |
| function | `_fetch_brain_carries_for_day` | `(day, limit=…)` | Hent private_brain_records carry-snapshots fra dagen. | [src](../../../core/services/daily_journal.py#L112) |
| function | `_render_chat_excerpt` | `(pairs)` | — | [src](../../../core/services/daily_journal.py#L173) |
| function | `_render_brain_excerpt` | `(carries)` | — | [src](../../../core/services/daily_journal.py#L183) |
| function | `synthesize_daily_journal` | `(day=…, *, force=…)` | Generér og skriv dagens journal. | [src](../../../core/services/daily_journal.py#L195) |
| function | `_should_synthesize_now` | `(now=…)` | Returnér True hvis vi er i sengetids-vinduet og dagens journal mangler. | [src](../../../core/services/daily_journal.py#L265) |
| function | `_daemon_loop` | `()` | Wakes hver time, syntesizer dagens journal hvis vi er i vinduet. | [src](../../../core/services/daily_journal.py#L275) |
| function | `start_daily_journal_daemon` | `()` | Start daemon. Idempotent. | [src](../../../core/services/daily_journal.py#L294) |
| function | `stop_daily_journal_daemon` | `()` | — | [src](../../../core/services/daily_journal.py#L311) |

## `core/services/daily_journal_entry.py`
_Dagbøger som rigtige brain-poster._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_dag` | `(path)` | — | [src](../../../core/services/daily_journal_entry.py#L28) |
| function | `_oprettet` | `(tekst, path)` | Dagbogens egen stempel; ellers filens ændringstid. Aldrig «nu» — en gammel | [src](../../../core/services/daily_journal_entry.py#L38) |
| function | `_markdown` | `(dag, tekst, oprettet, entry_id)` | — | [src](../../../core/services/daily_journal_entry.py#L51) |
| function | `ensure_frontmatter` | `(path)` | Giv én dagbog frontmatter. «added» | «present» | «skipped:<grund>». Idempotent. | [src](../../../core/services/daily_journal_entry.py#L64) |
| function | `write_journal` | `(path, dag, tekst, *, nu=…)` | Skriv en dagbog som brain-post. Overskriver (force) beholder det gamle id, så | [src](../../../core/services/daily_journal_entry.py#L82) |
| function | `backfill` | `(directory=…)` | Giv alle dagbøger uden frontmatter en. Idempotent; reindex-løkken indekserer dem. | [src](../../../core/services/daily_journal_entry.py#L94) |
| function | `_datoer` | `(spec)` | «YYYY-MM-DD» eller «YYYY-MM-DD..YYYY-MM-DD» → datoer. ValueError med en grund. | [src](../../../core/services/daily_journal_entry.py#L115) |
| function | `_uddrag` | `(content)` | Dagbogens indhold uden de to meta-linjer foran; det er dét der fortæller dagen. | [src](../../../core/services/daily_journal_entry.py#L131) |
| function | `find_journals` | `(spec, *, ceiling)` | Dagbøgerne for en dato eller et interval. Arkiverede tælles med; `ceiling` er | [src](../../../core/services/daily_journal_entry.py#L139) |

## `core/services/dark_edge_reachability.py`
_Transitiv nåelighed til cartographer-dark-edge-kriteriet._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_module_name` | `(path, repo_root)` | — | [src](../../../core/services/dark_edge_reachability.py#L41) |
| function | `parse_imports` | `(tree, module, known, *, is_package=…)` | Alle kendte moduler et AST importerer (også lazy imports inde i funktioner og | [src](../../../core/services/dark_edge_reachability.py#L48) |
| function | `has_route_decorator` | `(tree)` | — | [src](../../../core/services/dark_edge_reachability.py#L81) |
| function | `ops_service_modules` | `(tree, known)` | Moduler nævnt i `service="modul.funktion"` (ops-registry). | [src](../../../core/services/dark_edge_reachability.py#L96) |
| function | `daemon_registry_modules` | `(tree, known)` | — | [src](../../../core/services/dark_edge_reachability.py#L109) |
| function | `classify_reachability` | `(graph, roots, *, event_publishers=…, event_readers=…)` | Ren funktion: mængden af moduler nåelige fra `roots` via `graph` (modul→importerede). | [src](../../../core/services/dark_edge_reachability.py#L123) |
| function | `classify_dark_candidates` | `(candidates, reached, *, pkg=…)` | Del kandidater (ingen lokal surface + indflydelse) i de tre klasser. | [src](../../../core/services/dark_edge_reachability.py#L156) |
| function | `build_repo_reachability` | `(repo_root)` | IO-skal: parse repoet, find rødder, returnér {'reached': set, 'roots': set}. | [src](../../../core/services/dark_edge_reachability.py#L171) |

## `core/services/data_erasure.py`
_GDPR Art. 17 (ret til at blive glemt) — orkestrering._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_user_id_tables` | `(conn)` | Tabeller der HAR en user_id-kolonne (minus beskyttede). Eksplicit opdaget, | [src](../../../core/services/data_erasure.py#L23) |
| function | `_sweep_user_tables` | `(user_id, *, connect=…)` | — | [src](../../../core/services/data_erasure.py#L41) |
| function | `_wipe_workspace` | `(user_id)` | Slet brugerens workspace-mappe — med STRAM sti-sikkerhed (kun en undermappe | [src](../../../core/services/data_erasure.py#L52) |
| function | `erase_user` | `(user_id, *, mode=…, actor=…, connect=…)` | Slet en brugers data. mode='soft' (reversibel) | 'hard' (permanent). | [src](../../../core/services/data_erasure.py#L67) |
| function | `_invalidate_after_erasure` | `(uid)` | — | [src](../../../core/services/data_erasure.py#L85) |
| function | `_erase_user_steps` | `(user_id, *, mode=…, actor=…, connect=…)` | Slet en brugers data. mode='soft' (reversibel) | 'hard' (permanent). | [src](../../../core/services/data_erasure.py#L90) |

## `core/services/day_shape_memory.py`
_Day Shape Memory — sensory depth over time._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_storage_path` | `()` | — | [src](../../../core/services/day_shape_memory.py#L31) |
| function | `_load` | `()` | — | [src](../../../core/services/day_shape_memory.py#L36) |
| function | `_save` | `(data)` | — | [src](../../../core/services/day_shape_memory.py#L54) |
| function | `_today_iso` | `()` | — | [src](../../../core/services/day_shape_memory.py#L66) |
| function | `_empty_day` | `(date_iso)` | — | [src](../../../core/services/day_shape_memory.py#L70) |
| function | `capture_sample` | `()` | Add one sample to today's accumulating shape. | [src](../../../core/services/day_shape_memory.py#L82) |
| function | `tick` | `(_seconds=…)` | Heartbeat hook — capture one shape sample per tick. | [src](../../../core/services/day_shape_memory.py#L165) |
| function | `_finalize_day` | `(day)` | Collapse raw sample arrays into summary stats for storage. | [src](../../../core/services/day_shape_memory.py#L170) |
| function | `_compute_today_shape` | `()` | — | [src](../../../core/services/day_shape_memory.py#L188) |
| function | `_median_historical_shape` | `(days)` | — | [src](../../../core/services/day_shape_memory.py#L196) |
| function | `detect_today_anomaly` | `()` | Compare today's running shape to recent-days median. | [src](../../../core/services/day_shape_memory.py#L215) |
| function | `build_day_shape_surface` | `()` | — | [src](../../../core/services/day_shape_memory.py#L261) |
| function | `_surface_summary` | `(current, history, anomaly)` | — | [src](../../../core/services/day_shape_memory.py#L277) |
| function | `build_day_shape_prompt_section` | `()` | Surfaces only when today differs noticeably from baseline. | [src](../../../core/services/day_shape_memory.py#L292) |

## `core/services/db_schema_capability.py`
_database-skema opslag — fra selvrapport til måling._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_quoted` | `(name)` | Tabelnavn som dobbelt-citeret identifier, med intern citering escaped. | [src](../../../core/services/db_schema_capability.py#L54) |
| function | `measure` | `(*, conn=…)` | Mål om skema-opslaget giver samme svar ad to uafhængige veje. | [src](../../../core/services/db_schema_capability.py#L59) |
| function | `record` | `(*, conn=…)` | Mål og skriv resultatet ind i domænet. Ét kald = én målt sandhed. | [src](../../../core/services/db_schema_capability.py#L152) |

## `core/services/db_sentinel.py`
_DB-cluster — observabilitet + flag for jarvis.db's helbred. IKKE en blokerende gate og_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_list_tables` | `()` | — | [src](../../../core/services/db_sentinel.py#L27) |
| function | `census` | `()` | Row-count pr. tabel. Best-effort; en fejlende tabel udelades. | [src](../../../core/services/db_sentinel.py#L40) |
| function | `dead_table_candidates` | `()` | Tabeller med 0 rækker = KANDIDATER til oprydning. KUN til menneskelig review — | [src](../../../core/services/db_sentinel.py#L57) |
| function | `_load_prev` | `()` | — | [src](../../../core/services/db_sentinel.py#L64) |
| function | `_save` | `(c)` | — | [src](../../../core/services/db_sentinel.py#L73) |
| function | `scan` | `()` | Census + vækst-delta vs forrige snapshot + flag egregious vækst. Returnér rapport. | [src](../../../core/services/db_sentinel.py#L81) |
| function | `observe` | `()` | Kør scan + central.observe(summary) + flag egregious vækst som incident (review). | [src](../../../core/services/db_sentinel.py#L105) |
| function | `build_db_health_surface` | `()` | MC-surface — read-only meta-projektion af DB-helbred + kandidat-død-liste til review. | [src](../../../core/services/db_sentinel.py#L131) |

## `core/services/decision_action_gate.py`
_Current-turn opportunities for three low-adherence behavioral decisions._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_turn_text` | `(user_message)` | Discard the transport's attachment instructions before classifying words. | [src](../../../core/services/decision_action_gate.py#L59) |
| function | `_correction_excerpt` | `(user_message)` | Use the challenged claim, not a long paste's unrelated opening words. | [src](../../../core/services/decision_action_gate.py#L67) |
| function | `opportunities` | `(user_message)` | Return only triggers with a concrete observable opportunity. | [src](../../../core/services/decision_action_gate.py#L77) |
| function | `query_current_memory` | `(user_message, session_id)` | Read current-turn memory; the caller gives this a bounded future. | [src](../../../core/services/decision_action_gate.py#L98) |
| function | `action_section` | `(user_message, *, recall_text)` | A short volatile prompt tail, immediately before the current answer. | [src](../../../core/services/decision_action_gate.py#L108) |
| function | `evaluate_turn` | `(*, user_message, answer_text, memory_recalled, tool_names)` | Count proven actions; absence of proof stays unconfirmed. | [src](../../../core/services/decision_action_gate.py#L131) |
| function | `_ensure_table` | `(conn)` | — | [src](../../../core/services/decision_action_gate.py#L154) |
| function | `record_opportunities` | `(run_id, user_message, *, memory_recalled)` | Persist each actual trigger once, without storing conversation text. | [src](../../../core/services/decision_action_gate.py#L171) |
| function | `record_outcomes` | `(run_id, user_message, answer_text, *, tool_names)` | Finalize observations at the persisted assistant message boundary. | [src](../../../core/services/decision_action_gate.py#L196) |
| function | `opportunity_summary` | `(*, days=…)` | Observed kept / all triggered opportunities, with uncertainty explicit. | [src](../../../core/services/decision_action_gate.py#L225) |

## `core/services/decision_adherence_gate.py`
_Gate 1: Decision-adherence gate._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `decision_adherence_section` | `()` | Build an escalation prompt section based on current decision adherence. | [src](../../../core/services/decision_adherence_gate.py#L33) |
| function | `registrer_i_indbakken` | `(bruger_id)` | Giv hver beslutning under tærsklen en post i indbakken. | [src](../../../core/services/decision_adherence_gate.py#L251) |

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

