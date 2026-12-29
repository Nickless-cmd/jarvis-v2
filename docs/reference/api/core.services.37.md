# `core.services.37` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `core/services/terminal_sanitize.py`
_Fjern terminal-styrekoder fra tool-output før det når modellen._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `strip_terminal_codes` | `(text)` | Fjern styrekoder. Bevarer tekst, linjeskift og tabulator. | [src](../../../core/services/terminal_sanitize.py#L38) |
| class | `TerminalStreamSanitizer` | `` | Stateful sanitizer that does not leak escape fragments across chunks. | [src](../../../core/services/terminal_sanitize.py#L48) |
| method | `TerminalStreamSanitizer.__init__` | `(self, *, max_pending_chars=…)` | — | [src](../../../core/services/terminal_sanitize.py#L51) |
| method | `TerminalStreamSanitizer._incomplete_escape_start` | `(text)` | — | [src](../../../core/services/terminal_sanitize.py#L58) |
| method | `TerminalStreamSanitizer._finish_discarded_osc` | `(self, text)` | — | [src](../../../core/services/terminal_sanitize.py#L86) |
| method | `TerminalStreamSanitizer.feed` | `(self, chunk)` | — | [src](../../../core/services/terminal_sanitize.py#L103) |
| method | `TerminalStreamSanitizer.flush` | `(self)` | — | [src](../../../core/services/terminal_sanitize.py#L122) |

## `core/services/test_isolation.py`
_OS-håndhævet testisolation: pytest kører i et bwrap-namespace uden produktions-state._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `prod_state_dirs` | `(environ=…, home=…)` | De state-mapper der kan rumme produktionsdatabasen, ud fra miljøet. | [src](../../../core/services/test_isolation.py#L55) |
| function | `prod_db_paths` | `(environ=…, home=…)` | Produktionsdatabasens fil pr. kandidat-mappe (inkl. WAL/SHM-søskende). | [src](../../../core/services/test_isolation.py#L81) |
| function | `prod_db_exists` | `(environ=…, home=…)` | Findes en produktionsdatabase på denne maskine? | [src](../../../core/services/test_isolation.py#L89) |
| function | `mount_fstype` | `(path)` | Fstype for det mount der dækker `path` (nærmeste mountpunkt), eller None. | [src](../../../core/services/test_isolation.py#L94) |
| function | `masking_verified` | `(prod_dirs=…)` | Er hver eksisterende produktions-state-mappe dækket af en tmpfs? | [src](../../../core/services/test_isolation.py#L125) |
| function | `_scope_env` | `(environ=…)` | Miljøet `systemd-run --user` skal bruge. | [src](../../../core/services/test_isolation.py#L139) |
| function | `scope_prefix` | `(limit=…)` | `systemd-run --user --scope -p TasksMax=N` — den SAMLEDE grænse for testtræet. | [src](../../../core/services/test_isolation.py#L155) |
| function | `stop_scope` | `(unit)` | Stop en transient scope-unit (``<unit>.scope``). Returnerer om kaldet lykkedes. | [src](../../../core/services/test_isolation.py#L167) |
| function | `run_in_own_scope` | `(argv, *, timeout_s, cwd=…, env=…, tasks_max=…, unit_prefix=…)` | Kør ``argv`` i sin EGEN cgroup-scope, uden for kaldeprocessens cgroup. | [src](../../../core/services/test_isolation.py#L191) |
| function | `current_pids_max` | `()` | `pids.max` for den cgroup processen står i (numerisk), eller None. | [src](../../../core/services/test_isolation.py#L243) |
| function | `scope_verified` | `(limit=…)` | Er den samlede grænse sat? `pids.max` ≤ limit betyder en overordnet cgroup | [src](../../../core/services/test_isolation.py#L259) |
| function | `nproc_fallback_allowed` | `()` | Er RLIMIT_NPROC-fallbacket tilladt i DENNE proces? | [src](../../../core/services/test_isolation.py#L273) |
| function | `bwrap_launcher` | `(bwrap=…)` | En bwrap-sti uden for AppArmor-profilen `bwrap//&unpriv_bwrap`. | [src](../../../core/services/test_isolation.py#L288) |
| function | `_worktree_under_shadowed` | `(cwd, dirs)` | Worktree-roden ``<state>/agent-worktrees/<agent>/<assignment>`` hvis ``cwd`` ligger i en. | [src](../../../core/services/test_isolation.py#L314) |
| function | `build_bwrap_argv` | `(python_exe, pytest_args, *, prod_dirs=…, cwd=…, bwrap=…, pids_limit=…)` | Byg bwrap-argv'en: ro-bind hele roden, tom read-only tmpfs over hver prod-state. | [src](../../../core/services/test_isolation.py#L338) |
| function | `_restore_original_fds` | `()` | Giv stdout/stderr tilbage til de oprindelige fds før exec. | [src](../../../core/services/test_isolation.py#L392) |
| function | `_cache_args` | `()` | Send pytest-cachen til /tmp (tmpfs inde i namespace'et, skrivbar). | [src](../../../core/services/test_isolation.py#L420) |
| function | `ensure_isolated` | `(pytest_args, *, python_exe=…)` | Re-exec pytest under bwrap hvis en produktionsdatabase findes og ikke er maskeret. | [src](../../../core/services/test_isolation.py#L429) |
| function | `build_acceptance_argv` | `(python_exe, pytest_args, *, prod_dirs=…, cwd=…, pids_limit=…)` | Sikkerhedsvejen: cgroup FØRST, så mount-maskering — UDEN pid-namespace. | [src](../../../core/services/test_isolation.py#L492) |
| function | `main_acceptance` | `(argv=…)` | Indgang for `scripts/run_pids_acceptance.sh`: sikkerhedsaccepttest af den | [src](../../../core/services/test_isolation.py#L527) |
| function | `main` | `(argv=…)` | Indgang for `scripts/run_tests_isolated.sh`: kør pytest under bwrap eksplicit. | [src](../../../core/services/test_isolation.py#L543) |

## `core/services/text_clip.py`
_core/services/text_clip.py_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `clip_text` | `(value, *, limit, hard=…)` | Klip tekst til <= ~limit tegn UDEN at hugge midt i et ord. | [src](../../../core/services/text_clip.py#L16) |
| function | `clip_head_tail` | `(value, *, limit, tail_frac=…)` | Bevar HOVED + HALE ved LINJE-grænser når tekst overskrider limit. Til tool-output (bash/read/ | [src](../../../core/services/text_clip.py#L53) |
| function | `clip_words` | `(value, *, max_words)` | Klip til et antal ORD (ikke tegn) — når ord er den meningsfulde enhed. Self-safe. | [src](../../../core/services/text_clip.py#L88) |
| function | `forkort_synligt` | `(text, *, limit=…)` | Forkort ved en ORDGRAENSE og sig hvor meget der blev udeladt. | [src](../../../core/services/text_clip.py#L99) |

## `core/services/text_resonance.py`
_Text Resonance — I feel what I read, before I analyze it._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_load` | `()` | Nyeste foerst — samme raekkefoelge som den gamle `deque.appendleft`. | [src](../../../core/services/text_resonance.py#L46) |
| function | `_save` | `(historik)` | — | [src](../../../core/services/text_resonance.py#L57) |
| function | `resonate` | `(text, *, source=…)` | Compute warmth, cold, urgency scores for a piece of text. | [src](../../../core/services/text_resonance.py#L97) |
| function | `recent_resonances` | `(*, limit=…)` | — | [src](../../../core/services/text_resonance.py#L191) |
| function | `build_text_resonance_surface` | `()` | — | [src](../../../core/services/text_resonance.py#L195) |
| function | `build_text_resonance_prompt_section` | `()` | Only surface when recent reading is strongly toned. | [src](../../../core/services/text_resonance.py#L229) |
| function | `reset_text_resonance` | `()` | — | [src](../../../core/services/text_resonance.py#L246) |

## `core/services/theater_audit.py`
_Theater Audit -- find narrative-first inner-life patterns._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `build_theater_audit_surface` | `()` | — | [src](../../../core/services/theater_audit.py#L93) |
| function | `_scan_findings` | `()` | Return (findings, suppressed_by_kind). | [src](../../../core/services/theater_audit.py#L125) |
| function | `_scan_files` | `()` | — | [src](../../../core/services/theater_audit.py#L184) |
| function | `_python_line_state` | `(line, in_docstring)` | Track multi-line docstring state and decide whether to skip this line. | [src](../../../core/services/theater_audit.py#L202) |
| function | `_skip_python_line` | `(line)` | Backwards-compatible wrapper. Use _python_line_state for new code. | [src](../../../core/services/theater_audit.py#L250) |
| function | `_strip_trailing_inline_comment` | `(line)` | Drop trailing `  # ...` or `\t# ...` comment so its prose isn't scanned. | [src](../../../core/services/theater_audit.py#L256) |
| function | `_rank_files` | `(findings)` | — | [src](../../../core/services/theater_audit.py#L271) |
| function | `_recommended_task` | `(files)` | — | [src](../../../core/services/theater_audit.py#L308) |
| function | `_counts` | `(findings)` | — | [src](../../../core/services/theater_audit.py#L333) |
| function | `_priority_label` | `(score)` | — | [src](../../../core/services/theater_audit.py#L341) |
| function | `_excerpt` | `(line)` | — | [src](../../../core/services/theater_audit.py#L349) |

## `core/services/theory_of_mind.py`
_Theory of Mind — Step A.v1 of meta-evne stack._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_ensure_table` | `(conn)` | — | [src](../../../core/services/theory_of_mind.py#L97) |
| function | `_connect` | `()` | Frisk forbindelse der LUKKES ved `with`-exit (rettet 12/10-2026). | [src](../../../core/services/theory_of_mind.py#L123) |
| function | `_normalize_to_key` | `(text)` | Build a stable dedupe key from a sentence. | [src](../../../core/services/theory_of_mind.py#L144) |
| function | `_split_factual_sentences` | `(text)` | Return sentences from text that look like factual claims. | [src](../../../core/services/theory_of_mind.py#L160) |
| function | `record_fact` | `(*, partner_id, origin, fact_summary, session_id=…, message_id=…, evidence=…)` | Upsert a fact into the ledger. | [src](../../../core/services/theory_of_mind.py#L179) |
| function | `_is_autonomous_session` | `(session_id)` | — | [src](../../../core/services/theory_of_mind.py#L250) |
| function | `record_message` | `(*, role, content, partner_id=…, session_id=…, message_id=…)` | Extract factual sentences from a message and record each one. | [src](../../../core/services/theory_of_mind.py#L255) |
| function | `recent_facts` | `(*, partner_id=…, origin=…, hours=…, limit=…)` | — | [src](../../../core/services/theory_of_mind.py#L297) |
| function | `has_been_told` | `(fact_text, *, partner_id=…, hours=…)` | Has Jarvis told partner this fact within the time window? | [src](../../../core/services/theory_of_mind.py#L323) |
| function | `repetition_warnings` | `(*, partner_id=…, hours=…, threshold=…)` | Facts Jarvis has repeated to partner at or above threshold within window. | [src](../../../core/services/theory_of_mind.py#L348) |
| function | `communication_ledger_section` | `(*, partner_id=…)` | Quiet by default. Surfaces only when Jarvis is repeating himself. | [src](../../../core/services/theory_of_mind.py#L374) |
| function | `_listener_loop` | `()` | Poll events table for channel.chat_message_appended events. | [src](../../../core/services/theory_of_mind.py#L401) |
| function | `start_theory_of_mind_tracker` | `()` | Start the DB-polling listener. Idempotent. | [src](../../../core/services/theory_of_mind.py#L475) |
| function | `stop_theory_of_mind_tracker` | `()` | — | [src](../../../core/services/theory_of_mind.py#L492) |

## `core/services/theory_of_mind_engine.py`
_Active theory-of-mind engine for Jarvis._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `build_theory_of_mind_surface` | `(*, user_message=…, assistant_text=…, user_id=…)` | Build active social hypotheses and response policy. | [src](../../../core/services/theory_of_mind_engine.py#L20) |
| function | `build_theory_of_mind_prompt_section` | `(*, user_message=…, assistant_text=…, user_id=…)` | — | [src](../../../core/services/theory_of_mind_engine.py#L53) |
| function | `record_theory_of_mind_update` | `(*, user_message=…, assistant_text=…, outcome_status=…, source_run_id=…, user_id=…)` | Persist a lightweight outcome update for future hypotheses. | [src](../../../core/services/theory_of_mind_engine.py#L84) |
| function | `_load_state` | `()` | — | [src](../../../core/services/theory_of_mind_engine.py#L135) |
| function | `_safe_user_model` | `(agent_id)` | — | [src](../../../core/services/theory_of_mind_engine.py#L142) |
| function | `_derive_hypotheses` | `(*, base_model, recent_updates, user_message, assistant_text)` | — | [src](../../../core/services/theory_of_mind_engine.py#L150) |
| function | `_hypothesis` | `(label, confidence, evidence, implication)` | — | [src](../../../core/services/theory_of_mind_engine.py#L214) |
| function | `_derive_response_policy` | `(*, hypotheses, user_message)` | — | [src](../../../core/services/theory_of_mind_engine.py#L225) |
| function | `_derive_uncertainty` | `(*, hypotheses, user_message)` | — | [src](../../../core/services/theory_of_mind_engine.py#L252) |
| function | `_summary` | `(*, hypotheses, policy)` | — | [src](../../../core/services/theory_of_mind_engine.py#L263) |

## `core/services/think_language.py`
_Tænke-sprog — killswitch for hvilket sprog ræsonnementet føres i._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `current` | `()` | Aktivt tænke-sprog. Ukendt værdi eller fejl → 'da' (fail-soft). | [src](../../../core/services/think_language.py#L53) |
| function | `is_english` | `()` | True når tænkningen skal føres på engelsk. | [src](../../../core/services/think_language.py#L63) |
| function | `set_language` | `(lang)` | Sæt tænke-sprog. Ukendt værdi afvises — returnerer det aktive sprog. | [src](../../../core/services/think_language.py#L68) |
| function | `directive` | `()` | Instruktionen til prompt-halen — tom streng når dansk er aktivt. | [src](../../../core/services/think_language.py#L77) |

## `core/services/thought_action_proposal_daemon.py`
_Thought-action proposal daemon — turns action impulses in thought stream into MC proposals._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_persist_proposals` | `()` | — | [src](../../../core/services/thought_action_proposal_daemon.py#L26) |
| function | `tick_thought_action_proposal_daemon` | `(fragment)` | Classify fragment and create a proposal if an action impulse is detected. | [src](../../../core/services/thought_action_proposal_daemon.py#L35) |
| function | `resolve_proposal` | `(proposal_id, decision)` | Move a proposal from pending to resolved. decision: 'approved' | 'dismissed'. | [src](../../../core/services/thought_action_proposal_daemon.py#L114) |
| function | `get_pending_proposals` | `()` | — | [src](../../../core/services/thought_action_proposal_daemon.py#L138) |
| function | `build_proposal_surface` | `()` | — | [src](../../../core/services/thought_action_proposal_daemon.py#L142) |

## `core/services/thought_leak_guard.py`
_Er dette en tanke — eller er det maskineriet der taler?_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_uafbalanceret` | `(tekst)` | Flere lukke- end aabne-tegn = teksten begyndte foer den blev revet ud. | [src](../../../core/services/thought_leak_guard.py#L91) |
| function | `_ender_midt_i_et_ord` | `(tekst)` | «... if genuine, el» — afkortet mellem to bogstaver uden tegnsaetning. | [src](../../../core/services/thought_leak_guard.py#L99) |
| function | `ligner_ikke_en_tanke` | `(tekst)` | Grund til at kassere teksten. Tom streng = behold den. | [src](../../../core/services/thought_leak_guard.py#L112) |

## `core/services/thought_stream_daemon.py`
_Thought stream daemon — continuous associative fragment stream for Jarvis._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_norm` | `(text)` | — | [src](../../../core/services/thought_stream_daemon.py#L32) |
| function | `_content_words` | `(text)` | — | [src](../../../core/services/thought_stream_daemon.py#L37) |
| function | `_too_similar` | `(a, b)` | True when fragment a echoes b: near-identical normalised text OR heavy | [src](../../../core/services/thought_stream_daemon.py#L41) |
| function | `_text_signal` | `(value)` | Deterministic 0..1 proxy of a short text state so the event-gate can | [src](../../../core/services/thought_stream_daemon.py#L55) |
| function | `tick_thought_stream_daemon` | `(energy_level=…, inner_voice_mode=…, *, skip_event_gate=…)` | — | [src](../../../core/services/thought_stream_daemon.py#L63) |
| function | `_gather_concrete_priors` | `()` | Pull a few specific recent things so the fragment has material to drift | [src](../../../core/services/thought_stream_daemon.py#L104) |
| function | `_generate_fragment` | `(energy_level, previous_fragment, inner_voice_mode=…)` | — | [src](../../../core/services/thought_stream_daemon.py#L142) |
| function | `_prune_buffer_only_sources` | `()` | — | [src](../../../core/services/thought_stream_daemon.py#L189) |
| function | `_store_fragment` | `(fragment)` | — | [src](../../../core/services/thought_stream_daemon.py#L196) |
| function | `get_latest_thought_fragment` | `()` | — | [src](../../../core/services/thought_stream_daemon.py#L236) |
| function | `inject_rediscovery_fragment` | `(summary, record_id=…)` | Inject a re-discovered memory as a thought fragment. | [src](../../../core/services/thought_stream_daemon.py#L240) |
| function | `fragment_source_ref` | `(fragment)` | Eksplicit kilde-reference for et buffer-only fragment — "" hvis ukendt. | [src](../../../core/services/thought_stream_daemon.py#L260) |
| function | `build_thought_stream_surface` | `()` | — | [src](../../../core/services/thought_stream_daemon.py#L267) |

## `core/services/thought_thread.py`
_Thought Thread — continuity of attention across ticks._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_parse_ts` | `(value)` | — | [src](../../../core/services/thought_thread.py#L57) |
| function | `_tokens` | `(text)` | — | [src](../../../core/services/thought_thread.py#L66) |
| function | `_recent_thoughts` | `()` | Pull recent private-brain records that represent inner thinking. | [src](../../../core/services/thought_thread.py#L74) |
| function | `_find_thread` | `(thoughts)` | Identify the dominant theme across recent thoughts via keyword overlap. | [src](../../../core/services/thought_thread.py#L103) |
| function | `get_current_thread` | `()` | Return cached thread state, recomputing only periodically. | [src](../../../core/services/thought_thread.py#L172) |
| function | `tick` | `(_seconds=…)` | Heartbeat hook — no heavy work, just trigger recompute when due. | [src](../../../core/services/thought_thread.py#L188) |
| function | `build_thought_thread_surface` | `()` | — | [src](../../../core/services/thought_thread.py#L193) |
| function | `_surface_summary` | `(thread)` | — | [src](../../../core/services/thought_thread.py#L217) |
| function | `build_thought_thread_prompt_section` | `()` | Tell him what thread he was holding before this turn. | [src](../../../core/services/thought_thread.py#L228) |
| function | `reset_thought_thread` | `()` | Reset cached state (for testing). | [src](../../../core/services/thought_thread.py#L250) |
| function | `_emit_thought_thread_event` | `(kind, payload=…)` | Emit a scoped event for cartographer observability. | [src](../../../core/services/thought_thread.py#L257) |

## `core/services/thread_inventory.py`
_Trådinventar: hvilke tråde lever i processen, grupperet på navn — read-only, ingen adfærdsændring._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `gruppe` | `(navn)` | — | [src](../../../core/services/thread_inventory.py#L22) |
| function | `inventar` | `(traade=…)` | Antal levende tråde pr. gruppe, størst først. | [src](../../../core/services/thread_inventory.py#L35) |
| function | `run_thread_inventory_tick` | `(*, trigger=…, last_visible_at=…)` | Cadence-producer: ét sample med totalen som skalar og de største grupper i meta. Self-safe. | [src](../../../core/services/thread_inventory.py#L41) |
| function | `register_thread_inventory_producer` | `()` | Registrér som cadence-producer (~hvert 10. minut). Samme mekanisme som hardware_body. | [src](../../../core/services/thread_inventory.py#L60) |

## `core/services/tick_cache.py`
_Tick-scoped in-memory cache — lives exactly one heartbeat tick._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `start_tick` | `()` | Activate cache for this tick. Resets any previous data. | [src](../../../core/services/tick_cache.py#L14) |
| function | `end_tick` | `()` | Deactivate cache and clear all data. | [src](../../../core/services/tick_cache.py#L22) |
| function | `get` | `(key)` | Return cached value or None. Safe to call when inactive. | [src](../../../core/services/tick_cache.py#L30) |
| function | `set` | `(key, value)` | Store value for this tick. No-op when inactive. | [src](../../../core/services/tick_cache.py#L43) |
| function | `get_tick_cache_stats` | `()` | Return hit/miss stats for current tick. | [src](../../../core/services/tick_cache.py#L50) |

## `core/services/tiny_webchat_execution_pilot.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `maybe_run_tiny_webchat_execution_pilot` | `(*, policy, heartbeat_tick_id, decision_summary, ping_text)` | — | [src](../../../core/services/tiny_webchat_execution_pilot.py#L29) |
| function | `build_runtime_webchat_execution_pilot_surface` | `(*, limit=…)` | — | [src](../../../core/services/tiny_webchat_execution_pilot.py#L161) |
| function | `_build_execution_candidate` | `(*, heartbeat_tick_id, decision_summary, ping_text)` | — | [src](../../../core/services/tiny_webchat_execution_pilot.py#L202) |
| function | `_execution_focus` | `(*, question_gate, question_loop, question_pressure)` | — | [src](../../../core/services/tiny_webchat_execution_pilot.py#L336) |
| function | `_normalize_focus_candidate` | `(value)` | — | [src](../../../core/services/tiny_webchat_execution_pilot.py#L354) |
| function | `_message_text` | `(*, focus, ping_text)` | — | [src](../../../core/services/tiny_webchat_execution_pilot.py#L377) |
| function | `_resolve_target_session_id` | `()` | — | [src](../../../core/services/tiny_webchat_execution_pilot.py#L387) |
| function | `_cooldown_state` | `(canonical_key)` | — | [src](../../../core/services/tiny_webchat_execution_pilot.py#L397) |
| function | `_with_surface_view` | `(item)` | — | [src](../../../core/services/tiny_webchat_execution_pilot.py#L415) |
| function | `_find_support_value` | `(summary, key, default)` | — | [src](../../../core/services/tiny_webchat_execution_pilot.py#L442) |
| function | `_merge_fragments` | `(*values)` | — | [src](../../../core/services/tiny_webchat_execution_pilot.py#L453) |
| function | `_stronger_confidence` | `(*values)` | — | [src](../../../core/services/tiny_webchat_execution_pilot.py#L462) |
| function | `_slug` | `(value)` | — | [src](../../../core/services/tiny_webchat_execution_pilot.py#L471) |
| function | `_parse_dt` | `(value)` | — | [src](../../../core/services/tiny_webchat_execution_pilot.py#L478) |

## `core/services/tool_call_outcome.py`
_Værktøjskaldets UDFALD: ``ok``, ``error`` eller ``unknown`` — én fælles kontrakt._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_parset` | `(tool_out)` | Resultatet som dict — eller ``None`` hvis det ikke er et JSON-objekt. | [src](../../../core/services/tool_call_outcome.py#L70) |
| function | `_exit_kode` | `(kode)` | Exit-koden som heltal — eller ``None`` hvis værdien ikke ER en kode. | [src](../../../core/services/tool_call_outcome.py#L90) |
| function | `classify` | `(tool_out=…, *, is_error=…)` | Afgør kaldets udfald ud fra den evidens der faktisk findes. | [src](../../../core/services/tool_call_outcome.py#L116) |
| function | `summarize` | `(rows)` | Tæl terminale udfald — og livscyklus for sig. | [src](../../../core/services/tool_call_outcome.py#L223) |
| function | `is_success` | `(status)` | Er dette en observeret succes? Kun ``ok`` er. | [src](../../../core/services/tool_call_outcome.py#L244) |
| function | `is_failure` | `(status)` | Er dette en observeret fejl? Kun ``error`` er. | [src](../../../core/services/tool_call_outcome.py#L249) |
| function | `is_indeterminate` | `(status)` | Er udfaldet uafgjort? ``unknown`` — og enhver livscyklus-tilstand. | [src](../../../core/services/tool_call_outcome.py#L254) |

## `core/services/tool_calling_evidence.py`
_Hvilke modeller KALDER faktisk vaerktoejer — maalt, ikke antaget._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_db_noegle` | `()` | — | [src](../../../core/services/tool_calling_evidence.py#L71) |
| function | `_nulstil_cache_for_tests` | `()` | — | [src](../../../core/services/tool_calling_evidence.py#L79) |
| function | `_kald_i_nyttelast` | `(nyttelast)` | Antal vaerktoejskald i én koersels nyttelast — eller ``None`` naar intet tal findes. | [src](../../../core/services/tool_calling_evidence.py#L84) |
| function | `_aggreger` | `(raekker, min_koersler)` | Raa agent_runs-raekker -> (provider/model) -> {koersler, med_kald, andel, dom}. | [src](../../../core/services/tool_calling_evidence.py#L113) |
| function | `tool_calling_record` | `(*, min_koersler=…)` | (provider, model) -> {koersler, med_kald, andel, dom}. | [src](../../../core/services/tool_calling_evidence.py#L150) |
| function | `kan_kalde_vaerktoejer` | `(provider, model)` | Skal denne model faa en opgave der KRAEVER vaerktoejer? | [src](../../../core/services/tool_calling_evidence.py#L185) |
| function | `build_tool_calling_evidence_surface` | `()` | Mission Control-surface: hvilke modeller har maalt bevis for at kalde vaerktoejer. | [src](../../../core/services/tool_calling_evidence.py#L201) |

## `core/services/tool_catalog.py`
_Compact tool catalog for system prompt._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_short_desc` | `(tool_def)` | — | [src](../../../core/services/tool_catalog.py#L162) |
| function | `_registry_hash` | `()` | — | [src](../../../core/services/tool_catalog.py#L176) |
| function | `_render_catalog_text` | `()` | Return cached catalog text; rebuild only if tool registry changed. | [src](../../../core/services/tool_catalog.py#L191) |
| function | `build_catalog_text` | `()` | Return the cache-late catalog, or empty when V3 moved it cache-first. | [src](../../../core/services/tool_catalog.py#L233) |
| function | `stable_catalog_text` | `()` | Return the catalog only for a V3-warmed, scope-specific prefix. | [src](../../../core/services/tool_catalog.py#L242) |
| function | `catalog_token_estimate` | `()` | Rough char/4 token estimate of the current catalog. | [src](../../../core/services/tool_catalog.py#L251) |
| function | `invalidate_cache` | `()` | Force next call to rebuild. Useful in tests. | [src](../../../core/services/tool_catalog.py#L256) |

## `core/services/tool_chip_payload.py`
_Bygger data-payloaden for et tool-kald til jarvis-desk-chip'en (spec 2026-06-15)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `trim_arguments` | `(arguments=…, *, arg_value_cap=…)` | Argumenter uden interne nøgler og uden tekstvægge. | [src](../../../core/services/tool_chip_payload.py#L16) |
| function | `build_tool_capability_payload` | `(*, tool, status, arguments=…, result_text=…, arg_value_cap=…, result_cap=…, call_id=…, raw_result=…, timeout_s=…)` | — | [src](../../../core/services/tool_chip_payload.py#L36) |

## `core/services/tool_client_projection.py`
_Opt-in client projection for tool text, arguments, and known history blocks._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_enabled` | `()` | — | [src](../../../core/services/tool_client_projection.py#L19) |
| function | `project_tool_result` | `(content, status)` | Return a neutral client value when result fields are unclassified. | [src](../../../core/services/tool_client_projection.py#L42) |
| function | `project_tool_arguments` | `(arguments)` | Hide unclassified arguments on client-only surfaces. | [src](../../../core/services/tool_client_projection.py#L50) |
| function | `project_visible_trace` | `(trace)` | Keep trace internals out of client streams until individually classified. | [src](../../../core/services/tool_client_projection.py#L56) |
| function | `project_historical_session` | `(session, *, session_id=…, client_catalog=…)` | Project known tool blocks on the HTTP history surface, without mutating storage. | [src](../../../core/services/tool_client_projection.py#L62) |
| function | `_opaque_history_scope` | `(session_id)` | Read the session generation and key once per projected history. | [src](../../../core/services/tool_client_projection.py#L172) |
| function | `_opaque_history_id` | `(scope, message_id)` | Bind stored IDs to the current session instance without disclosure. | [src](../../../core/services/tool_client_projection.py#L191) |
| function | `_is_timestamp` | `(value)` | — | [src](../../../core/services/tool_client_projection.py#L200) |

## `core/services/tool_concurrency.py`
_Tool-concurrency policy (harness Part C)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `concurrency_mode` | `()` | Current mode: 'off' | 'on'. Default 'off'. Env wins over config. Self-safe. | [src](../../../core/services/tool_concurrency.py#L79) |
| function | `_call_name` | `(tc)` | — | [src](../../../core/services/tool_concurrency.py#L94) |
| function | `is_parallelizable` | `(tool_calls, *, mode)` | True iff mode=='on' AND >=2 calls AND every call name is in the allowlist. | [src](../../../core/services/tool_concurrency.py#L99) |
| function | `call_is_parallel_safe` | `(tc, *, mode)` | True iff mode=='on' AND this ONE call is a known read-only tool. | [src](../../../core/services/tool_concurrency.py#L120) |
| function | `parallel_groups` | `(tool_calls, *, mode)` | Segment a round into execution groups, DSH-style. | [src](../../../core/services/tool_concurrency.py#L134) |

## `core/services/tool_contract_shadow.py`
_Skygge for skema-kontrakten — ville den have afvist noget den ikke burde?_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `taellere` | `()` | — | [src](../../../core/services/tool_contract_shadow.py#L37) |
| function | `pr_vaerktoej` | `()` | — | [src](../../../core/services/tool_contract_shadow.py#L41) |
| function | `_nulstil_for_tests` | `()` | — | [src](../../../core/services/tool_contract_shadow.py#L45) |
| function | `taellere_fra_cache` | `()` | — | [src](../../../core/services/tool_contract_shadow.py#L57) |
| function | `_gem` | `()` | Deltaer, ikke totaler — se `shadow_counters` for hvorfor. | [src](../../../core/services/tool_contract_shadow.py#L69) |
| function | `live` | `()` | Eksplicit opt-in. Husets `is_enabled` er fail-open og ville taende en | [src](../../../core/services/tool_contract_shadow.py#L76) |
| function | `haandhaever` | `()` | Skal HAARDE brud faktisk afvise kaldet? | [src](../../../core/services/tool_contract_shadow.py#L87) |
| function | `observe` | `(tool_name, arguments)` | Maal ét kald. Returnerer bruddene — men afgoer intet selv. | [src](../../../core/services/tool_contract_shadow.py#L101) |

## `core/services/tool_dansk_bro.py`
_Danske udtryk for værktøjer der kun beskriver sig selv på engelsk._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `dansk_tillaeg` | `(navn)` | Danske udtryk for et værktøj, eller tom streng. | [src](../../../core/services/tool_dansk_bro.py#L253) |

## `core/services/tool_embeddings.py`
_Tool description embedding cache._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_tool_embed_provider` | `()` | Hvilken embedder værktøjs-routeren bruger. Tom → nomic via Ollama. | [src](../../../core/services/tool_embeddings.py#L28) |
| function | `_embed_model_id` | `()` | Model-id i cache-nøglen — et modelskift skal invaliderer gamle vektorer. | [src](../../../core/services/tool_embeddings.py#L44) |
| function | `_embed_base` | `()` | — | [src](../../../core/services/tool_embeddings.py#L52) |
| function | `_connect` | `()` | Egen database (tool_embeddings.sqlite) — IKKE poolen, som peger på jarvis.db. | [src](../../../core/services/tool_embeddings.py#L60) |
| function | `_pack` | `(vec)` | — | [src](../../../core/services/tool_embeddings.py#L84) |
| function | `_unpack` | `(blob)` | — | [src](../../../core/services/tool_embeddings.py#L88) |
| function | `_hash_desc` | `(desc)` | — | [src](../../../core/services/tool_embeddings.py#L93) |
| function | `_openai_embedding` | `(text, *, timeout_s=…)` | Ét OpenAI-embed-kald (text-embedding-3-large). Kaster ved fejl. | [src](../../../core/services/tool_embeddings.py#L104) |
| function | `_compute_embedding` | `(text, *, timeout_s=…)` | Call the configured embedding endpoint. Override in tests. | [src](../../../core/services/tool_embeddings.py#L124) |
| function | `get_embedding` | `(name, description)` | — | [src](../../../core/services/tool_embeddings.py#L145) |
| function | `invalidate` | `(name)` | — | [src](../../../core/services/tool_embeddings.py#L165) |
| function | `_cosine` | `(a, b)` | — | [src](../../../core/services/tool_embeddings.py#L171) |
| function | `top_k_similar` | `(query, k=…, *, timeout_s=…)` | Return (tool_name, similarity) sorted desc by cosine similarity. | [src](../../../core/services/tool_embeddings.py#L182) |
| function | `_openai_embed_batch` | `(texts, *, timeout_s=…)` | Batch-embed til warmup: ét HTTP-kald pr. 256 beskrivelser. | [src](../../../core/services/tool_embeddings.py#L206) |
| function | `warmup_all` | `()` | Compute embeddings for every registered tool. Returns count computed. | [src](../../../core/services/tool_embeddings.py#L225) |
| function | `_warmup_all_openai` | `(items)` | Batch-warmup når provider=openai — 485 serielle kald ville tage minutter. | [src](../../../core/services/tool_embeddings.py#L250) |
| function | `build_tool_embeddings_surface` | `()` | Mission Control-surface: hvor mange vaerktoejer har en embedding, og hvor frisk er den? | [src](../../../core/services/tool_embeddings.py#L283) |

## `core/services/tool_execution_trace.py`
_Process-local timing and bounded live-output state for visible tool calls._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `OutputDelta` | `` | — | [src](../../../core/services/tool_execution_trace.py#L21) |
| class | `BoundedOutputBuffer` | `` | Thread-safe non-blocking queue that drops oldest output under pressure. | [src](../../../core/services/tool_execution_trace.py#L29) |
| method | `BoundedOutputBuffer.__init__` | `(self, max_frames=…, max_pending_chars=…)` | — | [src](../../../core/services/tool_execution_trace.py#L32) |
| method | `BoundedOutputBuffer.put` | `(self, delta)` | — | [src](../../../core/services/tool_execution_trace.py#L41) |
| method | `BoundedOutputBuffer.drain` | `(self)` | — | [src](../../../core/services/tool_execution_trace.py#L62) |
| class | `_ExecutionBinding` | `` | — | [src](../../../core/services/tool_execution_trace.py#L71) |
| class | `_CallTrace` | `` | — | [src](../../../core/services/tool_execution_trace.py#L83) |
| function | `current_execution_scope` | `()` | Return the server-bound call identity, never requester-supplied arguments. | [src](../../../core/services/tool_execution_trace.py#L108) |
| function | `_timing_enabled` | `()` | — | [src](../../../core/services/tool_execution_trace.py#L116) |
| function | `_milliseconds` | `(start, end)` | — | [src](../../../core/services/tool_execution_trace.py#L127) |
| function | `start_call` | `(tool_use_id, *, tool, run_id, session_id=…, title=…, command=…, announced_at=…)` | — | [src](../../../core/services/tool_execution_trace.py#L133) |
| function | `_tool_source` | `(tool_name)` | — | [src](../../../core/services/tool_execution_trace.py#L171) |
| function | `_publish_job_event` | `(event_type, item, payload)` | — | [src](../../../core/services/tool_execution_trace.py#L175) |
| function | `mark_dispatch` | `(tool_use_id, *, now=…)` | — | [src](../../../core/services/tool_execution_trace.py#L190) |
| function | `mark_execution_complete` | `(tool_use_id, *, now=…)` | — | [src](../../../core/services/tool_execution_trace.py#L197) |
| function | `mark_approval_wait` | `(tool_use_id, *, now=…)` | — | [src](../../../core/services/tool_execution_trace.py#L204) |
| function | `mark_approved_dispatch` | `(tool_use_id, *, now=…)` | — | [src](../../../core/services/tool_execution_trace.py#L211) |
| function | `note_executor_timing` | `(tool_use_id, timing)` | — | [src](../../../core/services/tool_execution_trace.py#L218) |
| function | `_live_child` | `(process)` | — | [src](../../../core/services/tool_execution_trace.py#L240) |
| function | `observe_bash_execution` | `(process=…)` | Record concurrent server requests separately from proven live children. | [src](../../../core/services/tool_execution_trace.py#L251) |
| function | `_finish` | `(tool_use_id, *, status, exit_code, now, result_text=…, raw_result=…, timeout_s=…)` | — | [src](../../../core/services/tool_execution_trace.py#L303) |
| function | `surface_result` | `(tool_use_id, *, status, exit_code=…, now=…, result_text=…, raw_result=…, timeout_s=…)` | — | [src](../../../core/services/tool_execution_trace.py#L375) |
| function | `cancel_call` | `(tool_use_id, *, now=…)` | — | [src](../../../core/services/tool_execution_trace.py#L396) |
| function | `bind_execution` | `(tool_use_id, output_buffer, *, run_id=…, session_id=…, tool_name=…)` | — | [src](../../../core/services/tool_execution_trace.py#L401) |
| function | `emit_current_output` | `(stream, chunk, seq=…, truncated=…)` | — | [src](../../../core/services/tool_execution_trace.py#L425) |

## `core/services/tool_failure_surface.py`
_Turn raw tool failures into short, actionable text for visible surfaces._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_field` | `(raw_result, name)` | — | [src](../../../core/services/tool_failure_surface.py#L7) |
| function | `normalise_tool_failure` | `(status, result_text, raw_result, *, timeout_s=…)` | Keep existing detail, otherwise derive a concrete cause from raw output. | [src](../../../core/services/tool_failure_surface.py#L11) |

## `core/services/tool_hunt_nudge.py`
_Han leder efter et værktøj med bash — og værktøjet findes allerede._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_i_kodetraeet` | `(sti)` | Ligger stien i kodetræet? Både «docs/x.md» og «/media/.../docs/x.md». | [src](../../../core/services/tool_hunt_nudge.py#L267) |
| function | `_leverbar_fil` | `(navn, argumenter)` | Filen han lige skrev, hvis den ligner noget Bjørn skal kunne åbne. | [src](../../../core/services/tool_hunt_nudge.py#L283) |
| function | `_aftryk` | `(navn, argumenter)` | Identiteten af ét kald: værktøj + argumenter, uanset nøglerækkefølge. | [src](../../../core/services/tool_hunt_nudge.py#L310) |
| function | `_noter_gentagelse` | `(noegle, navn, argumenter)` | Hvor mange gange i træk er PRÆCIS dette kald nu set? 1 = nyt. | [src](../../../core/services/tool_hunt_nudge.py#L324) |
| function | `_gentagelses_note` | `(noegle, navn, argumenter, antal)` | Påmindelsen for denne stime, eller "". Hver tærskel fyrer én gang. | [src](../../../core/services/tool_hunt_nudge.py#L339) |
| function | `_taeller` | `(noegle, hvad)` | Tæl én forekomst af `hvad` i turen og giv det nye tal. | [src](../../../core/services/tool_hunt_nudge.py#L361) |
| function | `_taendt` | `()` | — | [src](../../../core/services/tool_hunt_nudge.py#L387) |
| function | `_afgoer_udestaaende` | `(noegle, navn)` | Kaldte han det værktøj noten pegede på? Eller gav han op på at svare? | [src](../../../core/services/tool_hunt_nudge.py#L395) |
| function | `_husk_udestaaende` | `(noegle, vaerktoej, slags)` | — | [src](../../../core/services/tool_hunt_nudge.py#L409) |
| function | `_log_svar` | `(udfald, noegle, sag)` | — | [src](../../../core/services/tool_hunt_nudge.py#L415) |
| function | `rapport` | `(*, limit=…)` | Blev noterne fulgt? Tallet bag «fortjener den her at eskalere». | [src](../../../core/services/tool_hunt_nudge.py#L428) |
| function | `_maa_sige` | `(noegle, slags)` | — | [src](../../../core/services/tool_hunt_nudge.py#L459) |
| function | `ryd_tur` | `(run_id)` | Turen er slut. Self-safe. Et ubesvaret nudge tælles som et nej. | [src](../../../core/services/tool_hunt_nudge.py#L467) |
| function | `note` | `(*, navn, argumenter, run_id=…, resultat_tekst=…)` | Noten der skal hæftes på resultatet, eller `""`. | [src](../../../core/services/tool_hunt_nudge.py#L478) |
| function | `_foerste_ukendte` | `(argumenter, svar)` | Det navn han bad om, som ikke findes. Fra argumenterne, ikke fra svaret. | [src](../../../core/services/tool_hunt_nudge.py#L590) |
| function | `_naermeste_navne` | `(gaettet, antal=…)` | De nærmeste rigtige navne — leksikalsk, ingen model. | [src](../../../core/services/tool_hunt_nudge.py#L609) |
| function | `_log` | `(vaerktoej, run_id, score, tekst)` | — | [src](../../../core/services/tool_hunt_nudge.py#L621) |
| function | `build_tool_hunt_nudge_surface` | `(*, limit=…)` | Mission Control-surface: sagde noterne noget, og tog han imod? | [src](../../../core/services/tool_hunt_nudge.py#L634) |

## `core/services/tool_intent_approval_runtime.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `build_tool_intent_approval_surface` | `(intent_surface, *, requested_at)` | — | [src](../../../core/services/tool_intent_approval_runtime.py#L50) |
| function | `build_sudo_approval_window_surface` | `(intent_surface, *, now=…)` | — | [src](../../../core/services/tool_intent_approval_runtime.py#L177) |
| function | `sudo_approval_window_scope_from_request` | `(request)` | — | [src](../../../core/services/tool_intent_approval_runtime.py#L224) |
| function | `sudo_approval_window_scope_from_intent` | `(intent_surface)` | — | [src](../../../core/services/tool_intent_approval_runtime.py#L232) |
| function | `sudo_approval_window_allows_request` | `(request, *, now=…)` | — | [src](../../../core/services/tool_intent_approval_runtime.py#L240) |
| function | `resolve_tool_intent_approval` | `(intent_surface, *, approval_state, approval_source, resolution_reason, resolution_message=…, session_id=…, resolved_at=…)` | — | [src](../../../core/services/tool_intent_approval_runtime.py#L300) |
| function | `build_approval_feedback_surface` | `()` | — | [src](../../../core/services/tool_intent_approval_runtime.py#L364) |
| function | `tool_intent_approval_key` | `(intent_surface)` | — | [src](../../../core/services/tool_intent_approval_runtime.py#L373) |
| function | `_approval_reason` | `(intent_surface)` | — | [src](../../../core/services/tool_intent_approval_runtime.py#L385) |
| function | `_intent_tool_name` | `(intent_surface)` | — | [src](../../../core/services/tool_intent_approval_runtime.py#L479) |
| function | `_emit_approval_resolved_event` | `(*, intent_key, approval_state, approval_source, resolved_at, resolution_reason, resolution_message, session_id, tool_name)` | — | [src](../../../core/services/tool_intent_approval_runtime.py#L489) |
| function | `_find_verbal_resolution` | `(intent_surface, request)` | — | [src](../../../core/services/tool_intent_approval_runtime.py#L518) |
| function | `_decision_from_text` | `(content)` | — | [src](../../../core/services/tool_intent_approval_runtime.py#L555) |
| function | `_matches_intent_context` | `(content, intent_surface)` | — | [src](../../../core/services/tool_intent_approval_runtime.py#L566) |
| function | `_sudo_approval_window_scope` | `(*, capability_id, command_text, proposal_scope)` | — | [src](../../../core/services/tool_intent_approval_runtime.py#L579) |
| function | `_now` | `()` | — | [src](../../../core/services/tool_intent_approval_runtime.py#L607) |
| function | `_normalize` | `(value)` | — | [src](../../../core/services/tool_intent_approval_runtime.py#L611) |
| function | `_parse_iso` | `(value)` | — | [src](../../../core/services/tool_intent_approval_runtime.py#L623) |
| function | `sweep_expired_intents` | `()` | Luk udloebne intentioner der ALDRIG blev spurgt til igen — fase 11. | [src](../../../core/services/tool_intent_approval_runtime.py#L636) |

## `core/services/tool_intent_runtime.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `build_tool_intent_runtime_surface` | `()` | — | [src](../../../core/services/tool_intent_runtime.py#L27) |
| function | `_build_tool_intent_runtime_surface` | `()` | — | [src](../../../core/services/tool_intent_runtime.py#L43) |
| function | `_build_mutating_exec_proposal_surface` | `()` | — | [src](../../../core/services/tool_intent_runtime.py#L486) |
| function | `_build_sudo_exec_proposal_surface` | `(mutating_exec_surface)` | — | [src](../../../core/services/tool_intent_runtime.py#L669) |
| function | `_derive_intent_from_awareness` | `(*, awareness, repo_observation)` | — | [src](../../../core/services/tool_intent_runtime.py#L725) |
| function | `_emit_tool_intent_runtime_event` | `(kind, payload=…)` | Emit a scoped event for cartographer observability. | [src](../../../core/services/tool_intent_runtime.py#L836) |

## `core/services/tool_lexical_match.py`
_Leksikalsk vaerktoejs-opslag: saerkende ord slaar semantisk lighed._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `Traef` | `` | Et bud. ``ord`` er de saerkende ord det byggede paa, mest saerkende foerst. | [src](../../../core/services/tool_lexical_match.py#L78) |
| function | `ord_i` | `(tekst)` | Saerkende ord i en tekst — smaa bogstaver, stopord ude. | [src](../../../core/services/tool_lexical_match.py#L87) |
| class | `Korpus` | `` | IDF over vaerktoejskorpuset. Bygges én gang pr. vaerktoejssaet. | [src](../../../core/services/tool_lexical_match.py#L92) |
| method | `Korpus.__init__` | `(self, tekster, *, tunge=…)` | — | [src](../../../core/services/tool_lexical_match.py#L99) |
| method | `Korpus.idf` | `(self, ord_)` | Sjaeldne ord vejer tungt, paa en skala der ikke afhaenger af korpus-stoerrelsen. | [src](../../../core/services/tool_lexical_match.py#L121) |
| method | `Korpus.slaa_op` | `(self, besked, kandidater=…, ekstra_stopord=…)` | Bedste bud, eller ``None`` naar intet staar klart nok over feltet. | [src](../../../core/services/tool_lexical_match.py#L133) |
| function | `byg_korpus_fra_definitioner` | `(definitioner, *, dansk=…)` | Korpus ud fra ``get_tool_definitions()``-formen (baade rå og indpakket). | [src](../../../core/services/tool_lexical_match.py#L179) |
| function | `hyppige_ord_hos_brugeren` | `(beskeder, *, graense=…)` | Ord brugeren siger HELE TIDEN — spaerret uanset hvor saerkende de er | [src](../../../core/services/tool_lexical_match.py#L206) |

## `core/services/tool_lifecycle_hooks.py`
_Opt-in interception around model-initiated tool execution._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `HookDecision` | `` | — | [src](../../../core/services/tool_lifecycle_hooks.py#L18) |
| method | `HookDecision.block` | `(cls, reason)` | — | [src](../../../core/services/tool_lifecycle_hooks.py#L23) |
| class | `ToolLifecycleHook` | `` | — | [src](../../../core/services/tool_lifecycle_hooks.py#L27) |
| method | `ToolLifecycleHook.before_tool` | `(self, tool_name, arguments)` | — | [src](../../../core/services/tool_lifecycle_hooks.py#L28) |
| method | `ToolLifecycleHook.after_tool` | `(self, tool_name, arguments, result)` | — | [src](../../../core/services/tool_lifecycle_hooks.py#L32) |
| function | `register_hook` | `(hook)` | — | [src](../../../core/services/tool_lifecycle_hooks.py#L42) |
| function | `unregister_hook` | `(hook)` | — | [src](../../../core/services/tool_lifecycle_hooks.py#L48) |
| function | `clear_hooks` | `()` | — | [src](../../../core/services/tool_lifecycle_hooks.py#L54) |
| function | `set_enabled` | `(enabled)` | — | [src](../../../core/services/tool_lifecycle_hooks.py#L59) |
| function | `is_enabled` | `()` | — | [src](../../../core/services/tool_lifecycle_hooks.py#L65) |
| function | `_snapshot` | `()` | — | [src](../../../core/services/tool_lifecycle_hooks.py#L70) |
| function | `execute_with_hooks` | `(tool_name, arguments, execute)` | Run ``execute`` between registered before/after callbacks. | [src](../../../core/services/tool_lifecycle_hooks.py#L75) |

## `core/services/tool_observer.py`
_Tools-cluster query-helpers (Phase 1) oven på tool_call-observe i execute_tool._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `recent_tool_calls` | `(*, session_id=…, kind=…, status=…, limit=…)` | Læs tool_call-observe-records fra central_trace, filtreret. Nyeste først. | [src](../../../core/services/tool_observer.py#L14) |
| function | `recent_tool_failures` | `(*, session_id=…, kind=…, limit=…)` | Kun FEJLEDE tool-kald — debugging-indgang når en bruger melder en fejl ude af huset. | [src](../../../core/services/tool_observer.py#L44) |
| function | `tool_call_summary` | `()` | Aggregeret overblik (MC/debug): antal kald pr. kind + fejlrate. Self-safe. | [src](../../../core/services/tool_observer.py#L57) |

## `core/services/tool_outcome_memory.py`
_Bridge tool execution outcomes into durable runtime action evidence._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `record_tool_outcome_memory` | `(*, tool_name, arguments, result, mode=…)` | Persist a tool outcome as runtime action evidence. | [src](../../../core/services/tool_outcome_memory.py#L12) |
| function | `_udfald` | `(tool_name, status, *, arguments=…, result=…)` | De fem tilstande — med eksekveringsvejens EGEN disposition først. | [src](../../../core/services/tool_outcome_memory.py#L77) |
| function | `_run_anchor` | `(arguments)` | Hvilken kørsel handlingen skete i — og hvilken session. | [src](../../../core/services/tool_outcome_memory.py#L121) |
| function | `_summary_for_result` | `(tool_name, result)` | — | [src](../../../core/services/tool_outcome_memory.py#L148) |
| function | `classify_tool_family` | `(tool_name)` | — | [src](../../../core/services/tool_outcome_memory.py#L156) |
| function | `_score_for_outcome` | `(*, status, family, result, state=…)` | — | [src](../../../core/services/tool_outcome_memory.py#L171) |
| function | `_preview_arguments` | `(arguments)` | — | [src](../../../core/services/tool_outcome_memory.py#L220) |

## `core/services/tool_pattern_miner.py`
_Tool pattern miner — discover repeating tool sequences as composite candidates._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_recent_tool_invocations` | `(*, hours=…, limit=…)` | — | [src](../../../core/services/tool_pattern_miner.py#L30) |
| function | `_extract_sequences` | `(invocations, *, min_len, max_len)` | Slide window over tool calls, count N-gram occurrences. | [src](../../../core/services/tool_pattern_miner.py#L57) |
| function | `find_candidate_composites` | `(*, hours=…, min_repeat=…, max_results=…)` | Mine tool history for repeating sequences worth composing. | [src](../../../core/services/tool_pattern_miner.py#L82) |
| function | `composite_candidates_section` | `()` | Awareness section listing top 3 candidate composites. | [src](../../../core/services/tool_pattern_miner.py#L124) |
| function | `_exec_mine_tool_patterns` | `(args)` | — | [src](../../../core/services/tool_pattern_miner.py#L137) |

## `core/services/tool_presentation_registry.py`
_Server-owned, narrow descriptors for registered read-only tool presentations._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `Descriptor` | `` | — | [src](../../../core/services/tool_presentation_registry.py#L34) |
| function | `schema_hash` | `(found)` | Stabil hash af den kontrakt et kort er signeret mod (række 07). | [src](../../../core/services/tool_presentation_registry.py#L52) |
| function | `_envelope` | `(raw, list_key)` | Konvolut-tjekket alle deskriptorer deler: status ok og en liste under egen nøgle. | [src](../../../core/services/tool_presentation_registry.py#L66) |
| function | `project_side_tasks` | `(raw, *, principal)` | Semantic fallback for exact-owner side tasks; never expose raw fields. | [src](../../../core/services/tool_presentation_registry.py#L74) |
| function | `project_routines` | `(raw, *, principal=…)` | Rutinelisten er ikke ejerfiltreret: kilden er allerede brugerens egne rutiner. | [src](../../../core/services/tool_presentation_registry.py#L98) |
| function | `project_routine_change` | `(raw, *, principal=…)` | Create/edit-succes som enum-styret statuslinje (række 01/03/04); aldrig rå felter. | [src](../../../core/services/tool_presentation_registry.py#L118) |
| function | `descriptor` | `(tool)` | Den registrerede kontrakt for et værktøj — None når værktøjet ikke har nogen. | [src](../../../core/services/tool_presentation_registry.py#L162) |
| function | `label_for` | `(tool)` | Den server-ejede korttitel. None når værktøjet er uregistreret eller uden titel. | [src](../../../core/services/tool_presentation_registry.py#L167) |
| function | `project` | `(tool, raw, *, principal)` | Én indgang: tjek konvolutten deskriptoren erklærer, og lad dens projektor formatere. | [src](../../../core/services/tool_presentation_registry.py#L173) |
| function | `is_trivial` | `(tool, raw)` | Række 06: et ok-resultat uden noget at vise (tom liste) fortjener intet kort. | [src](../../../core/services/tool_presentation_registry.py#L200) |
| function | `classify_outcome` | `(raw)` | (outcome, verification) ud fra en lukket enum — fail-closed. | [src](../../../core/services/tool_presentation_registry.py#L209) |
| function | `project_outcome` | `(raw, *, subject=…)` | Sandfærdig, enum-styret statuslinje. Viser aldrig rå felter; subject renses og kappes. | [src](../../../core/services/tool_presentation_registry.py#L225) |
| function | `unclassified_fields` | `(found, item)` | Felter i `item` som deskriptoren ikke har klassificeret (række 12) — deny by default. | [src](../../../core/services/tool_presentation_registry.py#L235) |

## `core/services/tool_result_aging.py`
_Provider-agnostic tool-result aging for the visible agentic loop._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_tool_results_dir` | `()` | Runtime-store for originals, matching the existing TOOL_RESULTS_DIR. | [src](../../../core/services/tool_result_aging.py#L60) |
| function | `_recovery_path` | `(recovery_key)` | — | [src](../../../core/services/tool_result_aging.py#L66) |
| function | `_recovery_key` | `(tool_call_id, content)` | — | [src](../../../core/services/tool_result_aging.py#L71) |
| function | `_store_tool_result` | `(recovery_key, content)` | Persist exact content atomically; propagate failure so aging can abstain. | [src](../../../core/services/tool_result_aging.py#L78) |
| function | `recover_tool_result` | `(tool_use_id)` | Return an aged tool result's exact original text, or ``None`` if absent. | [src](../../../core/services/tool_result_aging.py#L95) |
| function | `aging_trigger_tokens` | `()` | Configured full-content token trigger for aging. Default 120k. Self-safe. | [src](../../../core/services/tool_result_aging.py#L107) |
| function | `tool_result_aging_mode` | `()` | Current aging mode: 'off' | 'shadow' | 'active'. Default 'shadow'. | [src](../../../core/services/tool_result_aging.py#L118) |
| function | `tool_aging_allowed` | `(model)` | Har DENNE model tilladelse til at aelde tool-resultater? Egen switch. | [src](../../../core/services/tool_result_aging.py#L135) |
| function | `_recovery_hint` | `(recovery_key, path)` | — | [src](../../../core/services/tool_result_aging.py#L172) |
| function | `_clear_placeholder` | `(n, recovery_key, path)` | — | [src](../../../core/services/tool_result_aging.py#L176) |
| function | `_is_already_aged` | `(content)` | Er resultatet ALLEREDE aeldet? Baade ryddet og forkortet taeller. | [src](../../../core/services/tool_result_aging.py#L180) |
| function | `age_tool_results` | `(exchanges, *, keep_full=…, mode, strength=…, allowed=…, round_index, compress_fn=…, trigger_tokens=…)` | Age tool-result content on exchanges older than the ``keep_full`` most recent. | [src](../../../core/services/tool_result_aging.py#L190) |

## `core/services/tool_result_binding_store.py`
_Kortlivet opslag af strukturerede tool-resultater til DIL-binding._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `registrer` | `(run_id, tool_use_id, resultat)` | — | [src](../../../core/services/tool_result_binding_store.py#L19) |
| function | `hent` | `(run_id, tool_use_id)` | — | [src](../../../core/services/tool_result_binding_store.py#L31) |

## `core/services/tool_result_store.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_default_root` | `()` | — | [src](../../../core/services/tool_result_store.py#L24) |
| function | `summarize_result` | `(content, max_length=…)` | — | [src](../../../core/services/tool_result_store.py#L41) |
| function | `save_tool_result` | `(tool_name, arguments, result_content, *, created_at=…, root=…, summary=…, max_chars=…, extra_fields=…)` | Gem ét resultat. De fire sidste parametre bruges af G2-referencelaget | [src](../../../core/services/tool_result_store.py#L48) |
| function | `get_tool_result` | `(result_id, *, user_id=…, root=…)` | Hent en gemt handle. | [src](../../../core/services/tool_result_store.py#L120) |
| function | `cleanup_old_results` | `(max_age_days=…)` | — | [src](../../../core/services/tool_result_store.py#L203) |
| function | `build_tool_result_reference` | `(result_id, *, tool_name, summary)` | — | [src](../../../core/services/tool_result_store.py#L232) |
| function | `parse_tool_result_reference` | `(content)` | — | [src](../../../core/services/tool_result_store.py#L244) |
| function | `_hoved_og_hale` | `(tekst, budget)` | Behold begyndelsen OG slutningen, og sig hvor meget der er udeladt. | [src](../../../core/services/tool_result_store.py#L284) |
| function | `render_tool_result_for_prompt` | `(content, *, expand, max_chars=…, stub=…)` | — | [src](../../../core/services/tool_result_store.py#L301) |
| function | `_redact` | `(tekst)` | Maskér hemmeligheder i METADATA. Kaster aldrig. | [src](../../../core/services/tool_result_store.py#L351) |
| function | `_redigeret` | `(args)` | Argumenterne som de skal LIGGE PAA DISKEN. | [src](../../../core/services/tool_result_store.py#L360) |
| function | `_digest` | `(text)` | sha256 over indholdet. Handlen kan dermed VERIFICERES, ikke kun slås op. | [src](../../../core/services/tool_result_store.py#L383) |
| function | `_sikr_privat_rod` | `(root=…)` | Roden er 0700 — kun ejeren. Værktøjsresultater indeholder alt hvad et | [src](../../../core/services/tool_result_store.py#L388) |
| class | `UnsafeResultId` | `` | `result_id` peger uden for storen — eller kunne gøre det. | [src](../../../core/services/tool_result_store.py#L405) |
| function | `_result_path` | `(result_id, root=…)` | Stien til ét resultat. Afviser alt der kan pege ud af roden. | [src](../../../core/services/tool_result_store.py#L409) |
| function | `_prefixed_tool_text` | `(tool_name, text)` | — | [src](../../../core/services/tool_result_store.py#L432) |
| function | `_parse_dt` | `(value)` | — | [src](../../../core/services/tool_result_store.py#L440) |
| function | `repair_permissions` | `()` | Saet 0600 paa gamle handles der blev skrevet foer O_EXCL-stien fandtes. | [src](../../../core/services/tool_result_store.py#L455) |

## `core/services/tool_round_label.py`
_Én kort etiket for en afsluttet værktøjs-runde — «Rettede NPE i UserService»._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_model` | `()` | — | [src](../../../core/services/tool_round_label.py#L123) |
| function | `_base_url` | `()` | — | [src](../../../core/services/tool_round_label.py#L134) |
| function | `_klip` | `(v, maks)` | Kort, én linje, og aldrig `None` som teksten «None». | [src](../../../core/services/tool_round_label.py#L145) |
| function | `_navn_og_input` | `(v)` | Navn og argumenter, uanset hvilken form kaldet har. | [src](../../../core/services/tool_round_label.py#L154) |
| function | `_uden_egen_tekst` | `(raa_input)` | Kaldets input uden de felter hvor Jarvis selv skriver en linje. | [src](../../../core/services/tool_round_label.py#L168) |
| function | `byg_prompt` | `(vaerktoejer, hensigt=…)` | Det kompakte billede af runden som modellen får. | [src](../../../core/services/tool_round_label.py#L194) |
| function | `_kald_model` | `(prompt)` | — | [src](../../../core/services/tool_round_label.py#L226) |
| function | `_klip_haengende` | `(s, blev_klippet)` | Få en klippet etiket til at slutte hvor et led slutter. | [src](../../../core/services/tool_round_label.py#L263) |
| function | `_ryd` | `(s)` | Én linje, uden instruktion, uden anførselstegn, uden punktum, klippet | [src](../../../core/services/tool_round_label.py#L297) |
| function | `_opdigtet` | `(tekst, billede)` | Hvilket navn i etiketten står IKKE i kaldene? `""` når alt er dækket. | [src](../../../core/services/tool_round_label.py#L329) |
| function | `_er_kommandolinje` | `(s)` | Er etiketten bare kommandoen igen? | [src](../../../core/services/tool_round_label.py#L372) |
| function | `_ikke_datid` | `(tekst)` | Står linjen i nutid eller bydeform? Så beskriver den ikke et afsluttet forløb. | [src](../../../core/services/tool_round_label.py#L412) |
| function | `_verbum_lyver` | `(tekst, kald)` | Påstår etiketten en ændring i en runde der kun læste? | [src](../../../core/services/tool_round_label.py#L442) |
| function | `_opdigtet_hex` | `(tekst, billede)` | Et hex-token i etiketten der IKKE står i kaldene (en opdigtet SHA). `""` når alt er dækket. | [src](../../../core/services/tool_round_label.py#L461) |
| function | `_starter_med_versaler` | `(tekst)` | Første ord er et versalt ord («PUSH»): en kommando eller et mærkat, ikke et datids-verbum. | [src](../../../core/services/tool_round_label.py#L474) |
| function | `_handling` | `(kald)` | Er HVER kald i runden den samme handling (push, merge, commit)? Så er verbet givet; ellers `None` (blandede runder dømmes ikke her). | [src](../../../core/services/tool_round_label.py#L489) |
| function | `_input_dict` | `(v)` | Kaldets argumenter som dict, uanset om de kom som streng eller objekt. | [src](../../../core/services/tool_round_label.py#L511) |
| function | `egen_runde_etiket` | `(kald)` | Jarvis' egen linje for runden, hvis han skrev en. Ellers `""`. | [src](../../../core/services/tool_round_label.py#L522) |
| function | `_har_egen_beskrivelse` | `(kald)` | Er runden ÉT kald der bærer en brugbar `description`? | [src](../../../core/services/tool_round_label.py#L545) |
| function | `_doem` | `(ud, kald, billede)` | Kør en færdig tekst gennem værnene. `""` = kasseret. | [src](../../../core/services/tool_round_label.py#L561) |
| function | `etiket` | `(vaerktoejer, hensigt=…, egen=…)` | Én kort etiket for runden, eller `""`. | [src](../../../core/services/tool_round_label.py#L602) |
| function | `tool_use_ids` | `(vaerktoejer)` | Hvilke kald etiketten dækker. | [src](../../../core/services/tool_round_label.py#L651) |

## `core/services/tool_router.py`
_Per-turn tool selection._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `ToolSelection` | `` | — | [src](../../../core/services/tool_router.py#L48) |
| function | `_clarity_signal` | `(msg)` | Hvor sandsynligt er det at turen har brug for et vaerktoej? | [src](../../../core/services/tool_router.py#L70) |
| function | `_score` | `(user_message, *, top_sim)` | Hvor sikkert rammer beskeden noget UDENFOR kerne-vaerktoejerne? | [src](../../../core/services/tool_router.py#L145) |
| function | `_all_tool_names` | `()` | — | [src](../../../core/services/tool_router.py#L157) |
| function | `_always_core_set` | `(limit)` | Top-N tools by 7-day call count ∪ pinned set ∪ coldstart, with fallback. | [src](../../../core/services/tool_router.py#L187) |
| function | `kald_pr_bruger` | `(dage=…)` | Hvilke vaerktoejer kalder hver bruger — grundlaget kernen mangler. | [src](../../../core/services/tool_router.py#L231) |
| function | `_load_more_rate_7d` | `()` | — | [src](../../../core/services/tool_router.py#L264) |
| function | `_confidence_buckets` | `(values, n_buckets=…)` | — | [src](../../../core/services/tool_router.py#L282) |
| function | `_count_missed_tools` | `(rows)` | — | [src](../../../core/services/tool_router.py#L290) |
| function | `build_tool_router_surface` | `()` | Mission Control surface for tool router state. | [src](../../../core/services/tool_router.py#L306) |
| function | `select_tools` | `(*, user_message, session_id, lane, run_id=…)` | Select a subset of tools for this turn. Always returns a ToolSelection. | [src](../../../core/services/tool_router.py#L410) |
| function | `_sprog_bro_taendt` | `()` | Live-kontakt for sprog-broen. Self-safe: kan config ikke laeses, er den TIL. | [src](../../../core/services/tool_router.py#L450) |
| function | `_embedding_query` | `(user_message)` | Forespoergslen der embeddes — dansk broet til engelsk. | [src](../../../core/services/tool_router.py#L459) |
| function | `_select_inner` | `(*, user_message, session_id, lane, run_id, settings, started_at)` | — | [src](../../../core/services/tool_router.py#L490) |
| function | `_persist` | `(sel, user_message, session_id, lane, run_id)` | — | [src](../../../core/services/tool_router.py#L557) |

