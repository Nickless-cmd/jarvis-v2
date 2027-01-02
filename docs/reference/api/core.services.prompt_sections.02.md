# `core.services.prompt_sections.02` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `core/services/prompt_sections/memory_md_selection.py`
_MEMORY.md selection by SECTION for the visible prompt (memory repair 2026-09-04, R2)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_mask` | `(text)` | Maskér hemmeligheder i den tekst der FAKTISK naar prompten. | [src](../../../core/services/prompt_sections/memory_md_selection.py#L39) |
| function | `_render` | `(section, text, *, max_chars)` | — | [src](../../../core/services/prompt_sections/memory_md_selection.py#L69) |
| function | `_terms` | `(text)` | Termsaettet for en tekst — CACHET (12/10-2026). | [src](../../../core/services/prompt_sections/memory_md_selection.py#L82) |
| function | `_sektioner_og_vaegte` | `(workspace_dir)` | Sektionerne og deres idf-vaegte, cachet paa filens (mtime, stoerrelse). | [src](../../../core/services/prompt_sections/memory_md_selection.py#L112) |
| function | `_idf_vaegte` | `(sektioner)` | log(N/df) pr. term over sektionerne. Tom dict naar der er for lidt data. | [src](../../../core/services/prompt_sections/memory_md_selection.py#L135) |
| function | `_lexical_coverage` | `(query, section, text, *, vaegte=…)` | Hvor meget af forespoergslen daekker denne sektion, 0..1. | [src](../../../core/services/prompt_sections/memory_md_selection.py#L167) |
| function | `_memory_md_sections` | `(workspace_dir)` | Parse MEMORY.md til (overskrift, tekst) — UDEN at maskere. | [src](../../../core/services/prompt_sections/memory_md_selection.py#L197) |
| function | `_focused_excerpt` | `(msg, text, *, max_chars=…)` | — | [src](../../../core/services/prompt_sections/memory_md_selection.py#L238) |
| function | `_lexical_candidates` | `(msg, workspace_dir, *, limit, vaegte=…)` | — | [src](../../../core/services/prompt_sections/memory_md_selection.py#L268) |
| function | `select_memory_md_sections` | `(user_message, *, workspace_dir, max_sections=…, max_chars=…, min_score=…)` | Return up to ``max_sections`` rendered MEMORY.md sections, most relevant first. | [src](../../../core/services/prompt_sections/memory_md_selection.py#L301) |

## `core/services/prompt_sections/memory_recall.py`
_Memory recall section builder — udskilt fra prompt_contract.py (Boy Scout)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_md_vecs_cache_path` | `(user_id=…)` | — | [src](../../../core/services/prompt_sections/memory_recall.py#L55) |
| function | `_load_md_vecs_from_disk` | `(user_id=…)` | Laes linjevektorer fra disk. Tom dict = ingen brugbar cache → fuld bygning. | [src](../../../core/services/prompt_sections/memory_recall.py#L64) |
| function | `_save_md_vecs_to_disk` | `(vecs, user_id=…)` | Skriv linjevektorer til disk. Self-safe — en fejl her maa aldrig ramme turen. | [src](../../../core/services/prompt_sections/memory_recall.py#L84) |
| function | `_md_line_vecs` | `(user_id=…)` | Cached {linje: vektor} for MEMORY.md. Embeddes ÉN gang pr. mtime i baggrunden. | [src](../../../core/services/prompt_sections/memory_recall.py#L110) |
| function | `_resolve_user_id` | `(session_id=…)` | Resolve user_id eksplicit (recall-sektionerne kører UDEN current_user_id()-kontekst | [src](../../../core/services/prompt_sections/memory_recall.py#L189) |
| function | `_memory_md_lines` | `(user_id=…)` | Cached MEMORY.md-LINJER (kun tekst, ingen embedding → nul cold-start-cost). | [src](../../../core/services/prompt_sections/memory_recall.py#L208) |
| function | `_keywords` | `(text)` | — | [src](../../../core/services/prompt_sections/memory_recall.py#L226) |
| function | `_semantic_dedup_lines` | `(lines, threshold=…)` | Drop linjer der semantisk dublerer en TIDLIGERE beholdt linje (samme budskab, | [src](../../../core/services/prompt_sections/memory_recall.py#L234) |
| function | `_is_semantic_dup_of_memory` | `(text, user_id=…)` | True hvis `text` semantisk matcher en MEMORY.md-linje (allerede gemt, anden ordlyd). | [src](../../../core/services/prompt_sections/memory_recall.py#L271) |
| function | `_visible_memory_recall_bundle_section` | `(*, session_id, user_message, compact)` | — | [src](../../../core/services/prompt_sections/memory_recall.py#L306) |
| function | `_private_brain_recall_lines` | `(*, limit)` | — | [src](../../../core/services/prompt_sections/memory_recall.py#L368) |
| function | `_recent_tool_recall_lines` | `(session_id, *, limit)` | — | [src](../../../core/services/prompt_sections/memory_recall.py#L395) |
| function | `_memory_candidate_recall_lines` | `(*, limit, session_id=…)` | — | [src](../../../core/services/prompt_sections/memory_recall.py#L434) |
| function | `_clip_line` | `(value, *, limit)` | — | [src](../../../core/services/prompt_sections/memory_recall.py#L494) |

## `core/services/prompt_sections/memory_scoring.py`
_core/services/prompt_sections/memory_scoring.py_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_contains_any` | `(text, needles)` | — | [src](../../../core/services/prompt_sections/memory_scoring.py#L12) |
| function | `_memory_line_relevance_score` | `(entry, user_message)` | — | [src](../../../core/services/prompt_sections/memory_scoring.py#L16) |
| function | `_heuristic_relevant_memory_entries` | `(entries, *, user_message, max_lines)` | — | [src](../../../core/services/prompt_sections/memory_scoring.py#L81) |
| function | `_merge_ordered_memory_entries` | `(primary, secondary, *, max_lines)` | — | [src](../../../core/services/prompt_sections/memory_scoring.py#L104) |

## `core/services/prompt_sections/memory_selection.py`
_MEMORY.md line/section selection for the visible prompt._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `MemorySectionSelection` | `` | — | [src](../../../core/services/prompt_sections/memory_selection.py#L46) |
| function | `_track_memory_selection` | `(selection, mode, candidate_count)` | Telemetry lives in prompt_contract (module-level history); lazy import avoids a cycle. | [src](../../../core/services/prompt_sections/memory_selection.py#L58) |
| function | `_workspace_memory_section` | `(path, *, label, user_message, max_lines, max_chars, workspace_dir, mode=…)` | — | [src](../../../core/services/prompt_sections/memory_selection.py#L67) |
| function | `_today_daily_memory_lines` | `(*, limit=…)` | Read today's daily memory lines for injection into visible prompts. | [src](../../../core/services/prompt_sections/memory_selection.py#L139) |
| function | `_recent_daily_memory_lines` | `(*, limit=…, days=…)` | — | [src](../../../core/services/prompt_sections/memory_selection.py#L152) |
| function | `_workspace_memory_line_count` | `(path)` | Antal linjer der VILLE blive entries — uden at maskere hemmeligheder. | [src](../../../core/services/prompt_sections/memory_selection.py#L164) |
| function | `_count_lines` | `(text)` | Count eligible entries on either the background or the ordinary path. | [src](../../../core/services/prompt_sections/memory_selection.py#L184) |
| function | `_workspace_memory_entries` | `(path)` | — | [src](../../../core/services/prompt_sections/memory_selection.py#L196) |
| function | `_select_relevant_memory_entries` | `(entries, *, user_message, max_lines, max_chars, workspace_dir, mode=…)` | — | [src](../../../core/services/prompt_sections/memory_selection.py#L215) |
| function | `memory_could_change_answer` | `(user_message, memory_text)` | Cheap gate: inject memory only when it can affect this answer's substance. | [src](../../../core/services/prompt_sections/memory_selection.py#L307) |
| function | `_filter_answer_changing_memory` | `(user_message, lines)` | — | [src](../../../core/services/prompt_sections/memory_selection.py#L327) |
| function | `_bounded_nl_memory_selection` | `(*, user_message, entries, max_lines, workspace_dir, mode=…)` | — | [src](../../../core/services/prompt_sections/memory_selection.py#L331) |

## `core/services/prompt_sections/output_discipline.py`
_Output discipline guidance for visible model prompts._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_output_discipline_instruction` | `(*, strength, scope=…)` | Return the output guidance appropriate to a model's strength and room. | [src](../../../core/services/prompt_sections/output_discipline.py#L5) |
| function | `_uden_code_dubletter` | `(text)` | Fjern de to blokke som ``code_mode.py`` regel 15-16 allerede bærer. | [src](../../../core/services/prompt_sections/output_discipline.py#L149) |

## `core/services/prompt_sections/pattern_counterfactuals.py`
_Surface pattern-counterfactual hypotheses in the prompt._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_fetch_recent_counterfactuals` | `()` | — | [src](../../../core/services/prompt_sections/pattern_counterfactuals.py#L30) |
| function | `pattern_counterfactuals_section` | `()` | Build awareness section from recent pattern counterfactuals. | [src](../../../core/services/prompt_sections/pattern_counterfactuals.py#L57) |
| function | `invalidate_cache` | `()` | — | [src](../../../core/services/prompt_sections/pattern_counterfactuals.py#L94) |

## `core/services/prompt_sections/plan_revision_patterns.py`
_Plan-revision pattern analyzer._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_bucket` | `(reason)` | — | [src](../../../core/services/prompt_sections/plan_revision_patterns.py#L36) |
| function | `plan_revision_patterns_section` | `()` | Surface recurring revision-reason patterns if any cluster ≥ N. | [src](../../../core/services/prompt_sections/plan_revision_patterns.py#L44) |

## `core/services/prompt_sections/pool_status_section.py`
_Pool-status prompt-sektion — så Jarvis ALTID kender forskellen på de to_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `pool_status_line` | `()` | Kompakt to-linjers status af de to pools. Self-safe: enhver datakilde-fejl | [src](../../../core/services/prompt_sections/pool_status_section.py#L15) |

## `core/services/prompt_sections/private_layer_sections.py`
_Prompt-sektioner fra de private lag — tynde, selv-sikre delegationer._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_visible_chronicle_context_section` | `()` | — | [src](../../../core/services/prompt_sections/private_layer_sections.py#L19) |
| function | `_visible_dream_residue_section` | `()` | — | [src](../../../core/services/prompt_sections/private_layer_sections.py#L29) |
| function | `_visible_unconscious_temperature_field_section` | `()` | — | [src](../../../core/services/prompt_sections/private_layer_sections.py#L39) |
| function | `_visible_response_style_hint_section` | `()` | Lag 10 Site 4: response-style modifiers from user temperature field. | [src](../../../core/services/prompt_sections/private_layer_sections.py#L51) |
| function | `_visible_current_pull_section` | `()` | Lag 5: inject current pull as quiet first-priority context. | [src](../../../core/services/prompt_sections/private_layer_sections.py#L79) |
| function | `_visible_visual_memory_section` | `(*, mode=…)` | Lag 6: inject latest visual room memory + ambient sound + echo signals + morning thread. | [src](../../../core/services/prompt_sections/private_layer_sections.py#L90) |

## `core/services/prompt_sections/ptc_toolbox.py`
_PT-006: PTC-toolboxen erklæret for modellen — uden at kataloget injiceres._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_kort_type` | `(schema)` | Én kort typebetegnelse. Ukendt bliver ``any`` — aldrig en gaettet type. | [src](../../../core/services/prompt_sections/ptc_toolbox.py#L64) |
| function | `_signatur` | `(function)` | ``navn(paakraevet: type, valgfri?: type)`` — kun de foerste parametre. | [src](../../../core/services/prompt_sections/ptc_toolbox.py#L74) |
| function | `_beskrivelse` | `(function)` | — | [src](../../../core/services/prompt_sections/ptc_toolbox.py#L120) |
| function | `_toolbox` | `(session_id=…)` | Den autoriserede toolbox og dens definitioner — samme sandhed som dispatch. | [src](../../../core/services/prompt_sections/ptc_toolbox.py#L127) |
| function | `ptc_toolbox_section` | `(user_message=…, session_id=…)` | Kompakt erklæring af PTC-toolboxen. Tom naar run_code ikke er tilgaengelig. | [src](../../../core/services/prompt_sections/ptc_toolbox.py#L156) |
| function | `build_ptc_toolbox_sdk` | `()` | Generér det typede TypeScript-SDK for præcis den autoriserede PTC-toolbox. | [src](../../../core/services/prompt_sections/ptc_toolbox.py#L280) |
| function | `build_ptc_toolbox_surface` | `(user_message=…, session_id=…)` | Observationsflade — hvad sektionen ville sige, uden at bygge prompten. | [src](../../../core/services/prompt_sections/ptc_toolbox.py#L298) |

## `core/services/prompt_sections/recall_workers.py`
_Keep a source's SQLite schema open only between reads of one verified prompt._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_identity` | `()` | — | [src](../../../core/services/prompt_sections/recall_workers.py#L14) |
| class | `Readers` | `` | — | [src](../../../core/services/prompt_sections/recall_workers.py#L23) |
| method | `Readers.__init__` | `(self, state, key, names)` | — | [src](../../../core/services/prompt_sections/recall_workers.py#L24) |
| method | `Readers.close` | `(self)` | — | [src](../../../core/services/prompt_sections/recall_workers.py#L30) |
| method | `Readers.release` | `(self, complete)` | — | [src](../../../core/services/prompt_sections/recall_workers.py#L41) |
| function | `acquire` | `(names)` | — | [src](../../../core/services/prompt_sections/recall_workers.py#L50) |

## `core/services/prompt_sections/rule_conclusions.py`
_Rule-engine conclusions — symbolic reasoning surfaced to the LLM._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_cached_signals` | `()` | — | [src](../../../core/services/prompt_sections/rule_conclusions.py#L55) |
| function | `invalidate_section_cache` | `()` | Force next call to rebuild. Useful for tests + heartbeat-driven refresh. | [src](../../../core/services/prompt_sections/rule_conclusions.py#L66) |
| function | `_format_conclusion` | `(c)` | One line per conclusion: '[urgency:domain ±Δ] suggestion (rule)'. | [src](../../../core/services/prompt_sections/rule_conclusions.py#L76) |
| function | `_build_section_uncached` | `()` | Compute the section fresh. Slow path — should only run via cache miss. | [src](../../../core/services/prompt_sections/rule_conclusions.py#L89) |
| function | `rule_conclusions_section` | `()` | Build the rule-engine conclusions section for prompt injection. | [src](../../../core/services/prompt_sections/rule_conclusions.py#L121) |

## `core/services/prompt_sections/runtime_self_report.py`
_Runtime self-report + self-model prompt sections._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_self_model_signal_tracking_section` | `()` | Bridge to self_model_signal_tracking prompt section in visible chat. | [src](../../../core/services/prompt_sections/runtime_self_report.py#L17) |
| function | `_runtime_resource_signal_section` | `()` | Bridge to runtime_resource_signal in visible support sections. | [src](../../../core/services/prompt_sections/runtime_self_report.py#L34) |
| function | `_runtime_self_report_instruction` | `(*, user_message, runtime_self_report_context, _visible=…)` | — | [src](../../../core/services/prompt_sections/runtime_self_report.py#L50) |
| function | `_compose_report` | `(user_message, runtime_self_report_context, _visible)` | — | [src](../../../core/services/prompt_sections/runtime_self_report.py#L65) |
| function | `_read_visible_model_lines` | `()` | — | [src](../../../core/services/prompt_sections/runtime_self_report.py#L208) |
| function | `_self_deception_guard_lines` | `(*, question_gate=…, autonomy_pressure=…, open_loops=…)` | Build self-deception guard constraint lines for the visible prompt. | [src](../../../core/services/prompt_sections/runtime_self_report.py#L217) |
| function | `_read_self_model_lines` | `()` | — | [src](../../../core/services/prompt_sections/runtime_self_report.py#L259) |
| function | `_visible_core_state_lines` | `()` | — | [src](../../../core/services/prompt_sections/runtime_self_report.py#L268) |
| function | `_active_core_state_lines` | `(all_lines)` | De aktive kernetilstande — lagt FOERST i sektionen. | [src](../../../core/services/prompt_sections/runtime_self_report.py#L272) |
| function | `_visible_self_knowledge_lines` | `()` | Build compact self-knowledge lines for the visible self-report section. | [src](../../../core/services/prompt_sections/runtime_self_report.py#L306) |
| function | `_runtime_self_report_query_profile` | `(user_message)` | — | [src](../../../core/services/prompt_sections/runtime_self_report.py#L350) |
| function | `_runtime_self_report_routing_lines` | `(*, query_profile, open_loop_count, current_runtime_state)` | — | [src](../../../core/services/prompt_sections/runtime_self_report.py#L416) |
| function | `_merge_runtime_self_report_state` | `(*, regulation_state, regulation_pressure, private_tone, private_pressure)` | — | [src](../../../core/services/prompt_sections/runtime_self_report.py#L459) |
| function | `_runtime_awareness_prompt_surface` | `(*, limit)` | — | [src](../../../core/services/prompt_sections/runtime_self_report.py#L473) |
| function | `_should_include_self_report` | `(text)` | — | [src](../../../core/services/prompt_sections/runtime_self_report.py#L495) |

## `core/services/prompt_sections/section_placement.py`
_Hvilke budget-valgte sektioner der hører i præfikset, og hvilke i halen._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `placer_sektioner` | `(*, selected, labels, parts, dyn_tail, derived_inputs)` | Læg hver budget-valgt sektion i præfikset eller i halen. | [src](../../../core/services/prompt_sections/section_placement.py#L112) |

## `core/services/prompt_sections/self_report_budget.py`
_Visible section selection with a bounded, typed self-report supplement._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `VisibleReport` | `` | — | [src](../../../core/services/prompt_sections/self_report_budget.py#L9) |
| function | `_tag` | `(value, limit=…)` | — | [src](../../../core/services/prompt_sections/self_report_budget.py#L15) |
| function | `current_facts` | `(*, readiness, count, status, regulation, private)` | Render bounded identifiers and counts from this report's existing inputs. | [src](../../../core/services/prompt_sections/self_report_budget.py#L23) |
| function | `select_visible` | `(*, select, profile, self_report, mode_orientation, chat_tone, capability_truth, output_discipline, cognitive_frame, cognitive_state, self_state, inner_visible_bridge, support_signals, continuity)` | Allocate exactly the old budget first. No displacement of voice or other sections. | [src](../../../core/services/prompt_sections/self_report_budget.py#L45) |

## `core/services/prompt_sections/shared_workflow.py`
_Fælles arbejdsgangskontrakt for både chat og code (sektion D, 24/12-2026)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `shared_workflow_contract_enabled` | `()` | Return whether the shared chat+code workflow contract is active. | [src](../../../core/services/prompt_sections/shared_workflow.py#L66) |
| function | `shared_workflow_section` | `()` | Return the contract text, or an empty string when the flag is off. | [src](../../../core/services/prompt_sections/shared_workflow.py#L83) |

## `core/services/prompt_sections/support_signals_section.py`
_Support-signalernes indhold — forbeholdet hoistet, kroppen samlet._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `byg_support_indhold` | `(support_raw)` | Saml support-blokkene til ÉN sektion med forbeholdet øverst. | [src](../../../core/services/prompt_sections/support_signals_section.py#L33) |

## `core/services/prompt_sections/tail_memory_inputs.py`
_Append the dynamic memory inputs in their original order, before chat and Code._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `append_memory_inputs` | `(_dyn_memory_recall, _dyn_tail, derived_inputs, *, user_message, workspace_dir, session_id, _tail_add, _sec_err, _timed_result, _decision_due, _future_decision_memory)` | — | [src](../../../core/services/prompt_sections/tail_memory_inputs.py#L7) |

## `core/services/prompt_sections/tail_procedural.py`
_Procedurelle sektioner i den dynamiske hale (udskilt fra ``prompt_contract.py`` 25/12-2026, Boy Scout-reglen)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `add_procedural_tail_sections` | `(tail_add, sec_err)` | — | [src](../../../core/services/prompt_sections/tail_procedural.py#L12) |

## `core/services/prompt_sections/tail_section_builders.py`
_Smaa, selvstaendige sektionsbyggere til promptens dynamiske hale._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_clear_central_notices_cache` | `()` | Test/operatør-søm: næste læsning henter et nyt incident-snapshot. | [src](../../../core/services/prompt_sections/tail_section_builders.py#L21) |
| function | `_alder_tekst` | `(ts, *, nu)` | Kort alder ('23m', '2d 6t') fra en ISO-tidsstempel. Tom streng hvis den ikke kan læses. | [src](../../../core/services/prompt_sections/tail_section_builders.py#L27) |
| function | `_central_notices_section` | `(session_id=…)` | Centralens aktuelle tilstand med VIGTIGHEDSGRAD — så Jarvis ser den uden at spørge. | [src](../../../core/services/prompt_sections/tail_section_builders.py#L44) |
| function | `_pending_promises_section` | `(session_id)` | Bjørn-gate (16. jun 2026): rejs Jarvis' åbne fremtids-løfter prominent, så | [src](../../../core/services/prompt_sections/tail_section_builders.py#L127) |
| function | `_connected_connectors_section` | `()` | Surface brugerens FORBUNDNE plugins/connectors så Jarvis ved han har adgang. | [src](../../../core/services/prompt_sections/tail_section_builders.py#L161) |
| function | `_open_questions_section` | `(*, limit=…)` | Surface curiosity_daemon._open_questions into the visible prompt. | [src](../../../core/services/prompt_sections/tail_section_builders.py#L209) |
| function | `_time_pin_section` | `()` | Prominent, unmissable time indicator — placed high in every system prompt. | [src](../../../core/services/prompt_sections/tail_section_builders.py#L241) |

## `core/services/prompt_sections/task_adoption.py`
_Den korte, faste pegepind til agent-kontraktens ene oprettelsesvej._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `task_adoption_hint` | `()` | Returner en kompakt Task-pegepind, eller tom tekst naar motoren er slukket | [src](../../../core/services/prompt_sections/task_adoption.py#L11) |

## `core/services/prompt_sections/tool_discovery_nudge.py`
_Peg paa de vaerktoejer han ikke kan se — han kan ikke soege efter det han ikke ved findes._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_enabled` | `()` | Kill-switch. **Default OFF** — se maalingen nedenfor. | [src](../../../core/services/prompt_sections/tool_discovery_nudge.py#L48) |
| function | `_skygge` | `()` | Skygge-tilstand: REGN nudgen ud og LOG den, men injicér den ikke. | [src](../../../core/services/prompt_sections/tool_discovery_nudge.py#L88) |
| function | `_er_auto_session` | `(session_id)` | Er dette mit eget maskineri frem for en samtale med Bjørn? | [src](../../../core/services/prompt_sections/tool_discovery_nudge.py#L132) |
| function | `_er_prewarm` | `(session_id)` | Prewarm-ture varmer cachen — de skal ikke koste et embedding-kald. | [src](../../../core/services/prompt_sections/tool_discovery_nudge.py#L160) |
| function | `_er_internt` | `(beskrivelse)` | Handler vaerktoejet om HANS indre maskineri frem for Bjoerns verden? | [src](../../../core/services/prompt_sections/tool_discovery_nudge.py#L223) |
| function | `_er_social` | `(besked)` | Kort OG socialt. Laengden alene raekker ikke — «send en mail til bjorn og | [src](../../../core/services/prompt_sections/tool_discovery_nudge.py#L229) |
| function | `_har_handleverbum` | `(besked)` | — | [src](../../../core/services/prompt_sections/tool_discovery_nudge.py#L247) |
| function | `_registrerede_navne` | `()` | Navne der FAKTISK findes lige nu. | [src](../../../core/services/prompt_sections/tool_discovery_nudge.py#L252) |
| function | `_katalog_tekst` | `()` | Katalogets klartekst. Tom streng hvis den ikke kan laeses. | [src](../../../core/services/prompt_sections/tool_discovery_nudge.py#L275) |
| function | `_staar_i_katalog` | `(navn, katalog)` | Staar NAVNET i klartekst i kataloget? Saa behoever han intet nudge. | [src](../../../core/services/prompt_sections/tool_discovery_nudge.py#L285) |
| function | `_kernens_navne` | `()` | De vaerktoejer der FAKTISK blev sendt — dem behoever han intet nudge om. | [src](../../../core/services/prompt_sections/tool_discovery_nudge.py#L305) |
| function | `_undertrykt` | `(session_id, navn)` | — | [src](../../../core/services/prompt_sections/tool_discovery_nudge.py#L366) |
| function | `_husk_nudge` | `(session_id, navn)` | — | [src](../../../core/services/prompt_sections/tool_discovery_nudge.py#L376) |
| function | `_log_nudge` | `(navn, session_id, score, *, gate=…)` | Fase-1-logging. Uden den kan vi ikke maale om nudgen virker — hverken | [src](../../../core/services/prompt_sections/tool_discovery_nudge.py#L388) |
| function | `_korpus` | `()` | Leksikalsk korpus over vaerktoejerne, bygget én gang pr. vaerktoejssaet. | [src](../../../core/services/prompt_sections/tool_discovery_nudge.py#L409) |
| function | `_matches` | `(besked, kandidater=…)` | Bedste leksikalske bud blandt ``kandidater``, eller ``None``. | [src](../../../core/services/prompt_sections/tool_discovery_nudge.py#L433) |
| function | `_brugerens_hyppige_ord` | `()` | Ord han bruger hele tiden — spaerret uanset hvor saerkende de er. | [src](../../../core/services/prompt_sections/tool_discovery_nudge.py#L464) |
| function | `_intent_gate` | `(besked, navn)` | Modellens dom, eller ``False`` hvis den ikke kunne afgives. | [src](../../../core/services/prompt_sections/tool_discovery_nudge.py#L510) |
| function | `tool_discovery_nudge_section` | `(user_message, session_id=…)` | Prompt-sektion der peger paa ET relevant vaerktoej uden for hans kasse. | [src](../../../core/services/prompt_sections/tool_discovery_nudge.py#L526) |
| function | `_GULV` | `()` | Laeses ved kaldet, ikke ved import — saa fladen ikke fryser en gammel vaerdi. | [src](../../../core/services/prompt_sections/tool_discovery_nudge.py#L625) |
| function | `_FAKTOR` | `()` | — | [src](../../../core/services/prompt_sections/tool_discovery_nudge.py#L631) |
| function | `build_tool_discovery_nudge_surface` | `(user_message=…, session_id=…)` | Observationsflade — hvad nudgen ville sige om denne besked. | [src](../../../core/services/prompt_sections/tool_discovery_nudge.py#L636) |

## `core/services/prompt_sections/transcript_sections.py`
_Transcript rendering + session compaction for prompts._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_prefix_absolute_transcript_time` | `(content, raw_created_at)` | Prefix one utterance with its immutable Copenhagen wall-clock time. | [src](../../../core/services/prompt_sections/transcript_sections.py#L24) |
| function | `_approval_udfald` | `(item)` | Hvilket udfald baerer et godkendelses-kort? ``pending`` hvis ukendt. | [src](../../../core/services/prompt_sections/transcript_sections.py#L48) |
| function | `_approval_udfald_tekst` | `(item)` | Én linje der forklarer HVORFOR et tool-svar ligger i historikken. | [src](../../../core/services/prompt_sections/transcript_sections.py#L89) |
| function | `_efterfoelges_af_tool` | `(window, index)` | Kommer der et ``tool``-svar umiddelbart efter dette kort? | [src](../../../core/services/prompt_sections/transcript_sections.py#L110) |
| function | `_tool_results_as_input` | `()` | Skal historiske tool-resultater bæres på USER-siden i stedet for at blive flettet | [src](../../../core/services/prompt_sections/transcript_sections.py#L127) |
| function | `chat_session_messages_since_last_compact` | `(*args, **kwargs)` | — | [src](../../../core/services/prompt_sections/transcript_sections.py#L154) |
| function | `_lifecycle_enabled` | `()` | — | [src](../../../core/services/prompt_sections/transcript_sections.py#L159) |
| function | `_cold_floor_for` | `(session_id)` | — | [src](../../../core/services/prompt_sections/transcript_sections.py#L167) |
| function | `recent_chat_session_messages` | `(*args, **kwargs)` | — | [src](../../../core/services/prompt_sections/transcript_sections.py#L175) |
| function | `recent_chat_session_messages_by_user_turns` | `(*args, **kwargs)` | — | [src](../../../core/services/prompt_sections/transcript_sections.py#L180) |
| function | `visible_session_continuity` | `(*args, **kwargs)` | — | [src](../../../core/services/prompt_sections/transcript_sections.py#L185) |
| function | `_visible_session_continuity_instruction` | `()` | — | [src](../../../core/services/prompt_sections/transcript_sections.py#L190) |
| function | `_recent_transcript_section` | `(session_id, *, limit, include)` | Legacy flat-text fallback — used only when structured messages are not viable. | [src](../../../core/services/prompt_sections/transcript_sections.py#L245) |
| function | `_resolve_speaker_display` | `(user_id)` | Map a chat_messages.user_id (Discord ID, etc.) to et afsender-præfiks med | [src](../../../core/services/prompt_sections/transcript_sections.py#L309) |
| function | `_build_structured_transcript_messages` | `(session_id, *, limit, include, bivirkninger=…)` | Build structured chat messages from recent transcript. | [src](../../../core/services/prompt_sections/transcript_sections.py#L347) |
| function | `_round_collapse_enabled` | `()` | Kollaps konsekutive COLD tool-results til ÉT rundesummary. Default OFF. | [src](../../../core/services/prompt_sections/transcript_sections.py#L746) |
| function | `_tool_name_from_stub` | `(stub)` | Træk tool-navnet ud af en cold-stub. Formatet er | [src](../../../core/services/prompt_sections/transcript_sections.py#L783) |
| function | `_render_collapsed_round` | `(tool_names)` | Ét deterministisk summary for en sekvens af kollapsede cold-results. | [src](../../../core/services/prompt_sections/transcript_sections.py#L794) |
| function | `_get_compact_marker_for_transcript` | `(session_id)` | Fetch the most recent compact marker for this session (monkeypatchable). | [src](../../../core/services/prompt_sections/transcript_sections.py#L812) |
| function | `_make_structured_summariser` | `(focus=…, *, session_id=…)` | — | [src](../../../core/services/prompt_sections/transcript_sections.py#L855) |
| function | `_run_session_compaction` | `(session_id, keep_recent, *, low_water_tokens=…, focus=…)` | Baggrundstraaden. Selve arbejdet sker i kompaktering.komprimer_session; | [src](../../../core/services/prompt_sections/transcript_sections.py#L860) |
| function | `_maybe_auto_compact_session` | `(session_id, current_messages, settings)` | Trigger session compact hvis transcript-tokens overstiger tærsklen — i BAGGRUNDEN. | [src](../../../core/services/prompt_sections/transcript_sections.py#L896) |

## `core/services/prompt_sections/turn_context_reads.py`
_Start only approved current-turn reads, before the existing Matrix wait when possible._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `start` | `(*, submit, resolve, relevance_future, fallback, select_memory, recall, workspace_dir, compact, user_message, session_id, support)` | Use one relevance result and one future per selected producer. | [src](../../../core/services/prompt_sections/turn_context_reads.py#L9) |
| function | `can_overlap` | `(matrix, relevance, decision, session_id, message)` | Avoid competing with an embedding or starting work without a current binding. | [src](../../../core/services/prompt_sections/turn_context_reads.py#L21) |

## `core/services/prompt_sections/visible_capability_truth.py`
_Scope-aware capability truth for visible prompts._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_scope` | `()` | — | [src](../../../core/services/prompt_sections/visible_capability_truth.py#L25) |
| function | `_legacy_capability_truth_instruction` | `(*, compact)` | — | [src](../../../core/services/prompt_sections/visible_capability_truth.py#L33) |
| function | `_visible_capability_truth_instruction` | `(*, compact)` | — | [src](../../../core/services/prompt_sections/visible_capability_truth.py#L49) |
| function | `_visible_capability_id_summary` | `()` | — | [src](../../../core/services/prompt_sections/visible_capability_truth.py#L81) |

## `core/services/prompt_sections/visible_prefix_budget.py`
_Restore the stable prefix after selection, before publishing the visible trace._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `restore_prefix` | `(profile, sections, selected, trace)` | Keep the original V2/V3 prefix and account for its final character count. | [src](../../../core/services/prompt_sections/visible_prefix_budget.py#L8) |

## `core/services/prompt_sections/workspace_files.py`
_Workspace file section helpers — udskilt fra prompt_contract.py (Boy Scout)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_effective_size` | `(path)` | Byte-størrelse af workspace-fil, encryption-aware. | [src](../../../core/services/prompt_sections/workspace_files.py#L31) |
| function | `_resolve_with_shared_fallback` | `(path)` | Brug kun shared/ som fallback for ejerens stub-tynde identitetsfil. | [src](../../../core/services/prompt_sections/workspace_files.py#L49) |
| function | `_development_section_text` | `(text)` | Body of a `## Udvikling` section, or "" when absent. | [src](../../../core/services/prompt_sections/workspace_files.py#L90) |
| function | `_core_section_text` | `(text)` | Body of a `## Kerne` (or `## Core`) section, or "" when absent. | [src](../../../core/services/prompt_sections/workspace_files.py#L110) |
| function | `_merge_core_continuations` | `(text, max_chars)` | Slå indrykkede fortsættelseslinjer sammen med deres regel (kun `## Kerne`). | [src](../../../core/services/prompt_sections/workspace_files.py#L130) |
| function | `_workspace_file_section` | `(path, *, label, max_lines, max_chars)` | — | [src](../../../core/services/prompt_sections/workspace_files.py#L157) |
| function | `_workspace_guidance_section` | `(path, *, label, max_lines, max_chars)` | — | [src](../../../core/services/prompt_sections/workspace_files.py#L217) |
| function | `_ws_exists` | `(path)` | Eksistens-tjek encryption-aware (.enc tæller for member-filer). | [src](../../../core/services/prompt_sections/workspace_files.py#L233) |
| function | `_workspace_optional_file_section` | `(path, *, fallback_path, label, max_lines, max_chars)` | — | [src](../../../core/services/prompt_sections/workspace_files.py#L241) |

