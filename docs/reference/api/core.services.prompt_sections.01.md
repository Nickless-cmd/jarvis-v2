# `core.services.prompt_sections.01` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `core/services/prompt_sections/__init__.py`
_Prompt-sections udskilt fra prompt_contract.py for læselighed._

_(no top-level classes or functions)_

## `core/services/prompt_sections/active_runs.py`
_Active runs — hvad der kører lige nu, ud over mig selv._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_alder_minutter` | `(streng)` | Alder i minutter fra en ISO-streng, eller None hvis den ikke kan læses. | [src](../../../core/services/prompt_sections/active_runs.py#L56) |
| function | `_kort_alder` | `(minutter)` | — | [src](../../../core/services/prompt_sections/active_runs.py#L69) |
| function | `_kort_titel` | `(titel, session_id)` | — | [src](../../../core/services/prompt_sections/active_runs.py#L76) |
| function | `_aktive_kandidater` | `()` | SQLite vedligeholder den aktive del af indekset i samme transaktion. | [src](../../../core/services/prompt_sections/active_runs.py#L112) |
| function | `active_runs_section` | `(session_id=…)` | Andre sessioner der kører lige nu, eller ``None`` når der ikke gør. | [src](../../../core/services/prompt_sections/active_runs.py#L153) |

## `core/services/prompt_sections/agent_orchestration.py`
_Jarvis' orkestratorprompt for agenter (leverance F3, spec 7.3)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `peer_section` | `(peer_ids)` | Peer-reglen til en agents prompt. Altid ikke-tom for en kontraktagent. | [src](../../../core/services/prompt_sections/agent_orchestration.py#L86) |
| function | `_render_orchestrator_section` | `()` | Render den konstante instruktion, hvis motoren er aktiv. | [src](../../../core/services/prompt_sections/agent_orchestration.py#L97) |
| function | `orchestrator_section` | `()` | Den cache-sene kontrakt; tom når V3 har flyttet eller scope-fravalgt den. | [src](../../../core/services/prompt_sections/agent_orchestration.py#L109) |
| function | `stable_orchestrator_section` | `()` | Den konstante kontrakt i V3-prefixet; kun code har agentværktøjerne. | [src](../../../core/services/prompt_sections/agent_orchestration.py#L121) |
| function | `orchestrator_state` | `(*, owner_user_id, session_id)` | Levende, ren LAESE-status for netop denne ejers og sessions agentarbejde, eller "". | [src](../../../core/services/prompt_sections/agent_orchestration.py#L135) |

## `core/services/prompt_sections/assembly_inputs.py`
_Resolve the prompt's effective query and model budget, keeping separate timings._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `anchored_query` | `(message, session_id)` | Bind short replies to the previous offer, without changing the saved turn. | [src](../../../core/services/prompt_sections/assembly_inputs.py#L7) |
| function | `compact_model` | `(provider, model)` | Only small local models need the trimmed identity, awareness and history. | [src](../../../core/services/prompt_sections/assembly_inputs.py#L18) |

## `core/services/prompt_sections/attention_frame.py`
_Cognitive-frame cache + attention-budget selection for prompts._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `invalidate_cognitive_frame_cache` | `()` | Force next call to rebuild. For tests + heartbeat-driven refresh. | [src](../../../core/services/prompt_sections/attention_frame.py#L30) |
| function | `_cognitive_frame_section` | `()` | Rammen til prompten. Chat B+: uden «Question gate»-linjen når ingen godkendelse venter. | [src](../../../core/services/prompt_sections/attention_frame.py#L38) |
| function | `_cognitive_frame_section_cached` | `()` | Build a compact cognitive frame section for prompt inclusion. | [src](../../../core/services/prompt_sections/attention_frame.py#L49) |
| function | `_micro_cognitive_frame_section` | `()` | Build a micro cognitive frame for compact visible prompts (~150 chars). | [src](../../../core/services/prompt_sections/attention_frame.py#L109) |
| function | `get_last_attention_traces` | `()` | Return the last attention trace summaries for each prompt path. | [src](../../../core/services/prompt_sections/attention_frame.py#L125) |
| function | `_run_budget_selection` | `(*, profile, sections)` | Run budget-controlled section selection. | [src](../../../core/services/prompt_sections/attention_frame.py#L139) |

## `core/services/prompt_sections/capability_markup.py`
_Capability markup parsing — udskilt fra visible_runs.py (Boy Scout)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_extract_capability_call` | `(text)` | — | [src](../../../core/services/prompt_sections/capability_markup.py#L49) |
| function | `_parse_capability_call_markup` | `(text)` | — | [src](../../../core/services/prompt_sections/capability_markup.py#L56) |
| function | `_extract_content_after_capability_tag` | `(raw, capability_id)` | Extract markdown/text content after a self-closing capability tag. | [src](../../../core/services/prompt_sections/capability_markup.py#L75) |
| function | `_parse_capability_attrs` | `(attrs_text)` | — | [src](../../../core/services/prompt_sections/capability_markup.py#L110) |
| function | `_capability_call_state` | `(text)` | — | [src](../../../core/services/prompt_sections/capability_markup.py#L117) |
| function | `_strip_capability_markup` | `(text)` | — | [src](../../../core/services/prompt_sections/capability_markup.py#L143) |
| function | `_try_match_tool_text_markup` | `(text)` | Return length of a leading tool-text-markup block, or 0 if no match, | [src](../../../core/services/prompt_sections/capability_markup.py#L149) |
| function | `_strip_tool_call_text_markup` | `(text)` | Non-streaming variant: strip all occurrences from a finished string. | [src](../../../core/services/prompt_sections/capability_markup.py#L204) |
| class | `_CapabilityMarkupBuffer` | `` | Buffer that holds back streaming deltas that may be capability-call markup. | [src](../../../core/services/prompt_sections/capability_markup.py#L244) |
| method | `_CapabilityMarkupBuffer.__init__` | `(self)` | — | [src](../../../core/services/prompt_sections/capability_markup.py#L256) |
| method | `_CapabilityMarkupBuffer.feed` | `(self, text)` | Accept new text; return any content safe to send to the client. | [src](../../../core/services/prompt_sections/capability_markup.py#L259) |
| method | `_CapabilityMarkupBuffer.flush` | `(self)` | Return any remaining buffered content (call at end-of-stream). | [src](../../../core/services/prompt_sections/capability_markup.py#L264) |
| method | `_CapabilityMarkupBuffer._drain` | `(self)` | Return sendable prefix, keeping potential markup buffered. | [src](../../../core/services/prompt_sections/capability_markup.py#L272) |
| method | `_CapabilityMarkupBuffer._is_capability_prefix` | `(text)` | — | [src](../../../core/services/prompt_sections/capability_markup.py#L320) |
| function | `_visible_text_without_capability_markup` | `(text, *, had_markup)` | — | [src](../../../core/services/prompt_sections/capability_markup.py#L326) |

## `core/services/prompt_sections/causal_alerts.py`
_Causal alerts — surface failure-event chains in the prompt._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_fetch_recent_failures` | `(limit)` | — | [src](../../../core/services/prompt_sections/causal_alerts.py#L35) |
| function | `_format_chain_for_failure` | `(failure_event)` | — | [src](../../../core/services/prompt_sections/causal_alerts.py#L48) |
| function | `causal_alerts_section` | `()` | Build the causal-alerts awareness section. Returns "" if no alerts. | [src](../../../core/services/prompt_sections/causal_alerts.py#L74) |

## `core/services/prompt_sections/causal_narrative.py`
_Causal narrative — surface "how you landed here" in the prompt._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_fetch_recent_anchor` | `()` | Return the most narrative-worthy event in the lookback window. | [src](../../../core/services/prompt_sections/causal_narrative.py#L84) |
| function | `_format_chain` | `(anchor)` | Render the backward chain from anchor as a compact narrative. | [src](../../../core/services/prompt_sections/causal_narrative.py#L109) |
| function | `_fetch_llm_summary` | `()` | Return latest ``narrative.summary`` event payload if fresh, else "". | [src](../../../core/services/prompt_sections/causal_narrative.py#L140) |
| function | `causal_narrative_section` | `()` | Build the causal-narrative awareness section. Returns "" if no anchor. | [src](../../../core/services/prompt_sections/causal_narrative.py#L165) |
| function | `invalidate_cache` | `()` | Force next call to rebuild. Useful in tests. | [src](../../../core/services/prompt_sections/causal_narrative.py#L214) |

## `core/services/prompt_sections/causal_patterns.py`
_Causal patterns — surface recurring (parent_kind → child_kind) flows._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_is_plumbing` | `(kind)` | — | [src](../../../core/services/prompt_sections/causal_patterns.py#L81) |
| function | `_fetch_patterns` | `()` | Return aggregated (parent_kind, child_kind) pairs over the lookback. | [src](../../../core/services/prompt_sections/causal_patterns.py#L87) |
| function | `_render` | `(patterns)` | — | [src](../../../core/services/prompt_sections/causal_patterns.py#L128) |
| function | `causal_patterns_section` | `()` | Build the recurring-causal-patterns awareness section. ``""`` if none. | [src](../../../core/services/prompt_sections/causal_patterns.py#L141) |
| function | `invalidate_cache` | `()` | Force next call to rebuild. Useful in tests. | [src](../../../core/services/prompt_sections/causal_patterns.py#L167) |

## `core/services/prompt_sections/central_chat_recall.py`
_One ranked list of authorized chat IDs inside a verified prompt assembly._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_index_stamp` | `(conn)` | — | [src](../../../core/services/prompt_sections/central_chat_recall.py#L16) |
| function | `_live_rows` | `(conn, ranks, principals)` | — | [src](../../../core/services/prompt_sections/central_chat_recall.py#L22) |
| function | `ranked_rows` | `(conn, live, params, owner, principals)` | Reuse only eligible IDs and rank, preserving the original tie order. | [src](../../../core/services/prompt_sections/central_chat_recall.py#L42) |

## `core/services/prompt_sections/central_memory_source.py`
_Prepare MEMORY.md line counts and owner file masking ranges on the API worker._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `_Index` | `` | — | [src](../../../core/services/prompt_sections/central_memory_source.py#L20) |
| function | `_digest` | `(text)` | — | [src](../../../core/services/prompt_sections/central_memory_source.py#L34) |
| function | `_rules` | `()` | — | [src](../../../core/services/prompt_sections/central_memory_source.py#L38) |
| function | `_binding` | `(path, uid, workspace)` | — | [src](../../../core/services/prompt_sections/central_memory_source.py#L45) |
| function | `_version` | `(path)` | — | [src](../../../core/services/prompt_sections/central_memory_source.py#L49) |
| function | `_enabled` | `()` | — | [src](../../../core/services/prompt_sections/central_memory_source.py#L56) |
| function | `_ranges` | `(raw, masked)` | Include adjacent lines for labels and values separated by a newline. | [src](../../../core/services/prompt_sections/central_memory_source.py#L63) |
| function | `prepare` | `()` | Stage MEMORY.md without invalidating the profile during a busy turn. | [src](../../../core/services/prompt_sections/central_memory_source.py#L85) |
| function | `prepare_profile` | `()` | Stage masking ranges only. Every consumer still opens USER.md on its own. | [src](../../../core/services/prompt_sections/central_memory_source.py#L95) |
| function | `_prepare` | `(filename, ready)` | — | [src](../../../core/services/prompt_sections/central_memory_source.py#L105) |
| function | `_match` | `(path, raw)` | — | [src](../../../core/services/prompt_sections/central_memory_source.py#L151) |
| function | `line_count` | `(path, raw)` | Use only the count for the current authorized source, including zero. | [src](../../../core/services/prompt_sections/central_memory_source.py#L174) |
| function | `masked_text` | `(path, raw)` | Reapply masking to live ranges and require full-output equivalence. | [src](../../../core/services/prompt_sections/central_memory_source.py#L183) |

## `core/services/prompt_sections/central_prompt_recall.py`
_Centralen owns raw reads for exactly one prompt assembly._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_query` | `(value)` | — | [src](../../../core/services/prompt_sections/central_prompt_recall.py#L22) |
| function | `_binding` | `(session)` | — | [src](../../../core/services/prompt_sections/central_prompt_recall.py#L26) |
| function | `_checked` | `(fn, *args)` | — | [src](../../../core/services/prompt_sections/central_prompt_recall.py#L51) |
| class | `_Assembly` | `` | — | [src](../../../core/services/prompt_sections/central_prompt_recall.py#L58) |
| method | `_Assembly.__init__` | `(self, query, session, message)` | — | [src](../../../core/services/prompt_sections/central_prompt_recall.py#L59) |
| function | `assembly` | `(query, session, latest_message_id, *, initial=…)` | The executor copies this context. Discard its storage even on cancellation. | [src](../../../core/services/prompt_sections/central_prompt_recall.py#L74) |
| class | `_Read` | `` | — | [src](../../../core/services/prompt_sections/central_prompt_recall.py#L100) |
| method | `_Read.__init__` | `(self, state, binding, limit, number)` | — | [src](../../../core/services/prompt_sections/central_prompt_recall.py#L101) |
| function | `_bound_read` | `(query, session_id, limit, *, index_only=…)` | Require the current message and access proof before opening a reader. | [src](../../../core/services/prompt_sections/central_prompt_recall.py#L113) |
| function | `start_fact_vector` | `(submit, message, session_id)` | Overlap just the original query embedding with first-pass assembly. | [src](../../../core/services/prompt_sections/central_prompt_recall.py#L136) |
| function | `take_fact_vector` | `(text)` | Only the live facts reader of this exact build may await the operation. | [src](../../../core/services/prompt_sections/central_prompt_recall.py#L178) |
| function | `decision_index` | `(message, session_id)` | Keep the original decision reader separate from the prompt facts reader. | [src](../../../core/services/prompt_sections/central_prompt_recall.py#L200) |
| function | `index_only` | `(message, session_id, *, facts=…)` | Prove the full assembly input but only expose query-independent index rows. | [src](../../../core/services/prompt_sections/central_prompt_recall.py#L206) |
| function | `lookup` | `(query, *, limit, session_id)` | Collect once per matching input. Each caller still gets an independent recall. | [src](../../../core/services/prompt_sections/central_prompt_recall.py#L227) |
| function | `_finish` | `(current, result, started)` | — | [src](../../../core/services/prompt_sections/central_prompt_recall.py#L244) |
| function | `_reader` | `(index)` | Index-only readers never see the source workers or their query results. | [src](../../../core/services/prompt_sections/central_prompt_recall.py#L267) |
| function | `reading_facts` | `()` | — | [src](../../../core/services/prompt_sections/central_prompt_recall.py#L272) |
| function | `reading` | `(*, index=…)` | True only in a live, bound request from one of the prompt consumers. | [src](../../../core/services/prompt_sections/central_prompt_recall.py#L277) |
| function | `verified_read_binding` | `(*, index=…)` | Prove the current reader again without activating a live tool session. | [src](../../../core/services/prompt_sections/central_prompt_recall.py#L283) |
| function | `collect` | `(source, stamp, read)` | Share only a successful raw operation with equal source proofs on both sides. | [src](../../../core/services/prompt_sections/central_prompt_recall.py#L294) |
| function | `database_source` | `(source, read, *, inputs=…)` | Authorization and row changes participate in the same source generation. | [src](../../../core/services/prompt_sections/central_prompt_recall.py#L333) |

## `core/services/prompt_sections/central_recall_candidates.py`
_Raw candidate operations. Final scores, access checks and filtering run live._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_vector` | `(vec)` | — | [src](../../../core/services/prompt_sections/central_recall_candidates.py#L12) |
| function | `workspace_scores` | `(rows, query, compute)` | Only for the immutable matrix checked against current rows by Centralen. | [src](../../../core/services/prompt_sections/central_recall_candidates.py#L16) |
| function | `private_candidates` | `(index, query, *, source_tables, modalities, owner_ids, keep)` | Only share the numerical search. Authorize and resolve every hit again. | [src](../../../core/services/prompt_sections/central_recall_candidates.py#L28) |
| function | `live_records` | `(raw, allowed, keep, resolvers)` | Batch only the stock private resolver, after live authorization, on every call. | [src](../../../core/services/prompt_sections/central_recall_candidates.py#L47) |
| function | `_file_proof` | `(root, row, levels, ceiling)` | — | [src](../../../core/services/prompt_sections/central_recall_candidates.py#L62) |
| function | `_files` | `(brain, ids, visibility)` | — | [src](../../../core/services/prompt_sections/central_recall_candidates.py#L78) |
| function | `_aligned` | `(ids, reader)` | — | [src](../../../core/services/prompt_sections/central_recall_candidates.py#L89) |
| function | `brain_entries` | `(brain, scored, visibility)` | Check the live index and each file on both sides of a single batch. | [src](../../../core/services/prompt_sections/central_recall_candidates.py#L100) |

## `core/services/prompt_sections/central_recall_versions.py`
_Transactional source revisions for the three scoped prompt reads._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_triggers` | `(group)` | — | [src](../../../core/services/prompt_sections/central_recall_versions.py#L25) |
| function | `_schema` | `(conn)` | — | [src](../../../core/services/prompt_sections/central_recall_versions.py#L33) |
| function | `_complete` | `(schema, group)` | — | [src](../../../core/services/prompt_sections/central_recall_versions.py#L39) |
| function | `install` | `(conn)` | Add missing markers atomically. Do not repair or replace foreign objects. | [src](../../../core/services/prompt_sections/central_recall_versions.py#L43) |
| function | `prepare` | `()` | Only during idle API preparation. Never block a prompt or an active writer. | [src](../../../core/services/prompt_sections/central_recall_versions.py#L70) |
| function | `stamp` | `(group)` | Check all trigger definitions and the current generation on the source connection. | [src](../../../core/services/prompt_sections/central_recall_versions.py#L88) |
| function | `connection_stamp` | `(conn, group, *, chat=…)` | Verify on the caller's own connection without changing transaction state. | [src](../../../core/services/prompt_sections/central_recall_versions.py#L99) |

## `core/services/prompt_sections/central_self_report.py`
_Centralen prepares model dependencies and computes only the live Desk view._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `enabled` | `()` | Allow live projection unless the full-model fallback has been requested. | [src](../../../core/services/prompt_sections/central_self_report.py#L17) |
| function | `_emit` | `(fields)` | — | [src](../../../core/services/prompt_sections/central_self_report.py#L22) |
| function | `timing` | `()` | Record one visible build without user text, model output or state values. | [src](../../../core/services/prompt_sections/central_self_report.py#L30) |
| function | `measure` | `(name, fn, *args, **kwargs)` | Time a producer inside a report and leave its value or exception untouched. | [src](../../../core/services/prompt_sections/central_self_report.py#L44) |
| function | `resolve` | `(future, timeout)` | Measure only the blocking wait using the caller’s existing deadline. | [src](../../../core/services/prompt_sections/central_self_report.py#L59) |
| function | `visible_lines` | `()` | Fresh values in the assembly worker's existing user and workspace scope. | [src](../../../core/services/prompt_sections/central_self_report.py#L75) |

## `core/services/prompt_sections/central_self_source.py`
_Prepare counts and decay scores at idle, never the material they describe._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `_Input` | `` | — | [src](../../../core/services/prompt_sections/central_self_source.py#L23) |
| function | `visible` | `()` | Limit eligibility to the current live model in its existing worker context. | [src](../../../core/services/prompt_sections/central_self_source.py#L34) |
| function | `_enabled` | `()` | — | [src](../../../core/services/prompt_sections/central_self_source.py#L43) |
| function | `_read` | `(path, version)` | — | [src](../../../core/services/prompt_sections/central_self_source.py#L50) |
| function | `prepare` | `()` | Refresh only on a new stable generation and outside visible streaming. | [src](../../../core/services/prompt_sections/central_self_source.py#L63) |
| function | `current` | `()` | Revalidate the live owner's input. A miss always uses the ordinary reader. | [src](../../../core/services/prompt_sections/central_self_source.py#L108) |

## `core/services/prompt_sections/central_wakeup_source.py`
_Locate wakeup records for prompt rebuilds without storing their contents._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `_Index` | `` | — | [src](../../../core/services/prompt_sections/central_wakeup_source.py#L23) |
| function | `_key` | `(source_id, occurrence_id)` | — | [src](../../../core/services/prompt_sections/central_wakeup_source.py#L31) |
| function | `_identity` | `(row)` | — | [src](../../../core/services/prompt_sections/central_wakeup_source.py#L35) |
| function | `prepare` | `()` | Prepare offsets while idle on the existing API prewarm worker. | [src](../../../core/services/prompt_sections/central_wakeup_source.py#L40) |
| function | `read_row` | `(source_id, occurrence_id)` | Read the exact current candidate or defer to the normal full scan. | [src](../../../core/services/prompt_sections/central_wakeup_source.py#L76) |

## `core/services/prompt_sections/central_workspace_recall.py`
_Hand off workspace vectors at publication and fit lexical search while idle._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `_Prepared` | `` | — | [src](../../../core/services/prompt_sections/central_workspace_recall.py#L23) |
| function | `_version` | `(path)` | — | [src](../../../core/services/prompt_sections/central_workspace_recall.py#L35) |
| function | `_enabled` | `()` | — | [src](../../../core/services/prompt_sections/central_workspace_recall.py#L43) |
| function | `_owner_index` | `()` | — | [src](../../../core/services/prompt_sections/central_workspace_recall.py#L48) |
| function | `_numeric` | `(matrix)` | — | [src](../../../core/services/prompt_sections/central_workspace_recall.py#L64) |
| function | `_markers` | `(chunks)` | — | [src](../../../core/services/prompt_sections/central_workspace_recall.py#L76) |
| function | `replace_index` | `(tmp, path, fh, data)` | Prepare before renaming. Only the API writing the owner's file may publish. | [src](../../../core/services/prompt_sections/central_workspace_recall.py#L82) |
| function | `_adopt` | `(root, matrix)` | Use the first bound search's normalisation when another process wrote the file. | [src](../../../core/services/prompt_sections/central_workspace_recall.py#L119) |
| function | `prepare` | `()` | Never hold a foreground search or fitting lock while doing heavy work. | [src](../../../core/services/prompt_sections/central_workspace_recall.py#L157) |
| function | `_match` | `(root)` | — | [src](../../../core/services/prompt_sections/central_workspace_recall.py#L217) |
| function | `normalized_rows` | `(root, matrix)` | Check the actual numerical inputs, including in-place changes. | [src](../../../core/services/prompt_sections/central_workspace_recall.py#L234) |
| function | `penalty_indices` | `(root, rows, chunks)` | Only reuse marker positions for the verified matrix and exact ordered texts. | [src](../../../core/services/prompt_sections/central_workspace_recall.py#L247) |
| function | `lexical_model` | `(root, texts)` | Use only the exact ordered text corpus. Return no cached hits. | [src](../../../core/services/prompt_sections/central_workspace_recall.py#L271) |

## `core/services/prompt_sections/chat_capability.py`
_Chat Mode B+: kapabilitetssætningen GENERERES fra det faktiske Chat-katalog._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `chat_catalog_names` | `()` | Det faktiske Chat-katalog for den aktuelle rolle (samme gate som schemas). | [src](../../../core/services/prompt_sections/chat_capability.py#L36) |
| function | `_has_operator_shell` | `(catalog)` | — | [src](../../../core/services/prompt_sections/chat_capability.py#L51) |
| function | `chat_capability_facts` | `()` | — | [src](../../../core/services/prompt_sections/chat_capability.py#L55) |
| function | `chat_capability_sentence_da` | `()` | Én dansk linje til mode-orienteringen: hvad Chat kan, og hvad den ikke kan. | [src](../../../core/services/prompt_sections/chat_capability.py#L71) |
| function | `chat_capability_lines_en` | `()` | To engelske linjer til «Runtime capability truth» — samme kilde som ovenfor. | [src](../../../core/services/prompt_sections/chat_capability.py#L91) |

## `core/services/prompt_sections/chat_mode.py`
_Stable, scope-specific orientation and conversational baseline._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_chat_flere_kald` | `()` | — | [src](../../../core/services/prompt_sections/chat_mode.py#L22) |
| function | `_chat_flere_kald_kompakt` | `()` | — | [src](../../../core/services/prompt_sections/chat_mode.py#L27) |
| function | `_scope` | `()` | — | [src](../../../core/services/prompt_sections/chat_mode.py#L46) |
| function | `_scope_stable_blocks` | `()` | V3 blocks proven stable inside the separately warmed mode prefix. | [src](../../../core/services/prompt_sections/chat_mode.py#L54) |
| function | `_visible_mode_orientation_instruction` | `(*, compact)` | Describe the effective room without inventing capabilities. | [src](../../../core/services/prompt_sections/chat_mode.py#L73) |
| function | `_chat_tone_content` | `(*, compact)` | Build the stable chat baseline without deciding its placement. | [src](../../../core/services/prompt_sections/chat_mode.py#L126) |
| function | `_visible_chat_tone_instruction` | `(*, compact)` | Legacy standalone tone block; V2 folds it into mode orientation. | [src](../../../core/services/prompt_sections/chat_mode.py#L162) |

## `core/services/prompt_sections/code_mode.py`
_Code-mode-only working contract for the visible engineering lane._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_limit_sentence` | `()` | — | [src](../../../core/services/prompt_sections/code_mode.py#L47) |
| function | `base_section` | `(*, compact=…)` | Return the stable engineering contract for an explicit code scope. | [src](../../../core/services/prompt_sections/code_mode.py#L52) |
| function | `section` | `(*, compact=…)` | Return the complete legacy contract, including current plan state. | [src](../../../core/services/prompt_sections/code_mode.py#L326) |

## `core/services/prompt_sections/cognitive.py`
_Cognitive and self-state producers for the visible prompt._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_safe_build_cognitive_state_for_prompt` | `(*, compact, session_id=…, fresh=…)` | — | [src](../../../core/services/prompt_sections/cognitive.py#L5) |
| function | `_safe_build_self_state_block` | `()` | — | [src](../../../core/services/prompt_sections/cognitive.py#L19) |

## `core/services/prompt_sections/continuity_handoff.py`
_Continuity-v1 inkrement 4: kontinuitets-projektionen som en prompt-sektion (spec §8, §11)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `is_enabled` | `()` | — | [src](../../../core/services/prompt_sections/continuity_handoff.py#L30) |
| function | `_now` | `()` | — | [src](../../../core/services/prompt_sections/continuity_handoff.py#L40) |
| function | `_audience` | `()` | Publikum for en prompt: altid destination ``provider``; ejer/workspace/mode fra konteksten. | [src](../../../core/services/prompt_sections/continuity_handoff.py#L44) |
| function | `_store` | `()` | — | [src](../../../core/services/prompt_sections/continuity_handoff.py#L57) |
| function | `build_continuity_handoff_section` | `(user_message, *, partition=…)` | Kontinuitets-blokken til modellen, eller None. Self-safe: en fejl her må aldrig vælte en prompt. | [src](../../../core/services/prompt_sections/continuity_handoff.py#L71) |

## `core/services/prompt_sections/cross_session_arc.py`
_Cross-session arc — surface recent named conversations as a temporal arc._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_is_noise_title` | `(title)` | — | [src](../../../core/services/prompt_sections/cross_session_arc.py#L69) |
| function | `_humanize_dt` | `(iso, now)` | Return short Danish relative time for the arc render. | [src](../../../core/services/prompt_sections/cross_session_arc.py#L81) |
| function | `_fetch_recent_arc` | `()` | (de viste raekker, HVOR MANGE der fandtes i vinduet). | [src](../../../core/services/prompt_sections/cross_session_arc.py#L103) |
| function | `cross_session_arc_section` | `()` | Render last N user-facing sessions as a chronological arc. | [src](../../../core/services/prompt_sections/cross_session_arc.py#L145) |
| function | `invalidate_cache` | `()` | — | [src](../../../core/services/prompt_sections/cross_session_arc.py#L194) |

## `core/services/prompt_sections/dead_skills.py`
_Dead-skill detector: installed skills never invoked._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `dead_skills_section` | `()` | — | [src](../../../core/services/prompt_sections/dead_skills.py#L23) |

## `core/services/prompt_sections/emotion_sections.py`
_Prompt-sektioner for foelelses-signaler: emotion-koncept-tone og emotion-signal._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_emotion_concept_tone_section` | `()` | Affect-relevant runtime substrate (replaces tone-hint injection). | [src](../../../core/services/prompt_sections/emotion_sections.py#L35) |
| function | `_emotion_signal_section` | `()` | Aktive emotion concepts som data — giver Jarvis sit eget følelsespanel. | [src](../../../core/services/prompt_sections/emotion_sections.py#L84) |

## `core/services/prompt_sections/flade_render_feedback.py`
_Struktureret, kompakt feedback om en SEN render-fejl — tilgængelig i første modelrequest i næste tur (25/12-2026)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_linjer` | `(raekker)` | — | [src](../../../core/services/prompt_sections/flade_render_feedback.py#L32) |
| function | `enabled` | `()` | Udrulnings-flag, DEFAULT FRA: env (hvis sat) ellers runtime-state; enhver laesefejl = FRA (fail-closed). | [src](../../../core/services/prompt_sections/flade_render_feedback.py#L60) |
| function | `flade_render_feedback_section` | `()` | Noten til halen, eller ``None`` naar der intet relevant er (eller flaget er FRA). | [src](../../../core/services/prompt_sections/flade_render_feedback.py#L80) |

## `core/services/prompt_sections/forgetting_nudge.py`
_Forgetting nudge — reminds Jarvis to consider transience during conversation._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_conversation_is_substantial` | `(session_id)` | Return True if there are enough user-turns OR brain-writes | [src](../../../core/services/prompt_sections/forgetting_nudge.py#L33) |
| function | `forgetting_nudge_section` | `(session_id=…)` | Return forgetting nudge text when the conversation is substantial. | [src](../../../core/services/prompt_sections/forgetting_nudge.py#L69) |

## `core/services/prompt_sections/formative_state.py`
_Det han selv har dannet, og det han bærer uafsluttet._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_kort` | `(text, n)` | — | [src](../../../core/services/prompt_sections/formative_state.py#L35) |
| function | `_vaerdier` | `()` | Værdier han selv har dannet, stærkeste først. | [src](../../../core/services/prompt_sections/formative_state.py#L40) |
| function | `_graenser` | `()` | Hans egen model af hvad krop, hukommelse og bevidsthed ER for ham. | [src](../../../core/services/prompt_sections/formative_state.py#L61) |
| function | `_uafsluttet` | `()` | Anger og brud der aldrig blev lukket. | [src](../../../core/services/prompt_sections/formative_state.py#L89) |
| function | `_om_bjoern` | `()` | — | [src](../../../core/services/prompt_sections/formative_state.py#L135) |
| function | `formative_state_section` | `()` | Én kompakt sektion. "" når alle kilder er tomme. | [src](../../../core/services/prompt_sections/formative_state.py#L148) |
| function | `build_formative_state_surface` | `()` | Observationsflade — hvad sektionen ville sige, og hvor meget den fylder. | [src](../../../core/services/prompt_sections/formative_state.py#L156) |

## `core/services/prompt_sections/heartbeat_budget.py`
_Budget-controlled heartbeat prompt sections._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `append_heartbeat_budget_sections` | `(*, context, parts, derived_inputs, capability_truth_builder, continuity_builder, liveness_builder, private_brain_builder, self_knowledge_builder, cognitive_frame_builder, run_budget_selection)` | — | [src](../../../core/services/prompt_sections/heartbeat_budget.py#L11) |

## `core/services/prompt_sections/heartbeat_sections.py`
_Heartbeat + future-agent + epistemic prompt sections._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_build_epistemic_layers_line` | `()` | Build compact line summarizing epistemic layer-distribution + wrongness. | [src](../../../core/services/prompt_sections/heartbeat_sections.py#L20) |
| function | `_heartbeat_capability_truth_instruction` | `(context)` | — | [src](../../../core/services/prompt_sections/heartbeat_sections.py#L51) |
| function | `_future_agent_runtime_truth_instruction` | `(context)` | — | [src](../../../core/services/prompt_sections/heartbeat_sections.py#L66) |
| function | `_heartbeat_runtime_truth_instruction` | `(context)` | — | [src](../../../core/services/prompt_sections/heartbeat_sections.py#L80) |
| function | `_heartbeat_living_context_line` | `(context=…)` | Add living heartbeat cycle phase + user mood + intermittence + trust-autonomy to heartbeat prompt. | [src](../../../core/services/prompt_sections/heartbeat_sections.py#L214) |
| function | `_lane_identity_clause` | `(lane)` | 0.5 Multi-model identity contract — who is the entity in each lane? | [src](../../../core/services/prompt_sections/heartbeat_sections.py#L680) |
| function | `_heartbeat_due_summary` | `(context)` | — | [src](../../../core/services/prompt_sections/heartbeat_sections.py#L703) |
| function | `_heartbeat_continuity_summary` | `(context)` | — | [src](../../../core/services/prompt_sections/heartbeat_sections.py#L721) |
| function | `_heartbeat_liveness_summary` | `(context)` | — | [src](../../../core/services/prompt_sections/heartbeat_sections.py#L749) |
| function | `_heartbeat_self_knowledge_section` | `()` | Heartbeat self-knowledge collector. | [src](../../../core/services/prompt_sections/heartbeat_sections.py#L768) |
| function | `_heartbeat_private_brain_section` | `(context)` | Build a bounded private brain excerpt for the heartbeat prompt. | [src](../../../core/services/prompt_sections/heartbeat_sections.py#L781) |
| function | `format_journal_for_heartbeat` | `(*, max_words=…)` | Format the latest creative journal entry for awareness-block injection. | [src](../../../core/services/prompt_sections/heartbeat_sections.py#L816) |

## `core/services/prompt_sections/jarvis_brain.py`
_Always-on Jarvis Brain summary injection for prompt_contract._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_approx_tokens` | `(text)` | Crude estimate: ~4 chars per token. Good enough for budget trim. | [src](../../../core/services/prompt_sections/jarvis_brain.py#L12) |
| function | `build_jarvis_brain_section` | `(*, token_budget=…)` | Returnerer summary som markdown-sektion, eller "" hvis intet at vise. | [src](../../../core/services/prompt_sections/jarvis_brain.py#L17) |

## `core/services/prompt_sections/jarvis_brain_facts.py`
_Auto-inject of relevant brain fakta into prompt awareness._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_is_contentless_greeting` | `(message)` | True hvis beskeden kun er hilsen/pleasantry uden noget emne at være relevant til. | [src](../../../core/services/prompt_sections/jarvis_brain_facts.py#L34) |
| function | `_ceiling_from_session_id` | `(session_id)` | Map session_id → visibility ceiling. | [src](../../../core/services/prompt_sections/jarvis_brain_facts.py#L46) |
| function | `build_brain_facts_section` | `(*, user_message, session_id, top_k=…, threshold=…)` | Return markdown section with top-K relevant fakta, or "" if none. | [src](../../../core/services/prompt_sections/jarvis_brain_facts.py#L89) |

## `core/services/prompt_sections/jarvis_brain_nudge.py`
_Post-web-search nudge — encourages remember_this after Jarvis uses web tools._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `build_brain_post_web_nudge` | `(*, recent_tool_messages)` | Returnér nudge-tekst hvis seneste tool-message har URL-indhold, ellers "". | [src](../../../core/services/prompt_sections/jarvis_brain_nudge.py#L24) |

## `core/services/prompt_sections/learned_about_user.py`
_Det Jarvis har LÆRT om Bjørn — læsesiden (lærings-sløjfe 2026-09-04, blok A)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_terms` | `(text)` | — | [src](../../../core/services/prompt_sections/learned_about_user.py#L71) |
| function | `lexical_coverage` | `(query, text)` | Andel af beskedens betydningsbærende ord der findes i linjen (0-1). | [src](../../../core/services/prompt_sections/learned_about_user.py#L83) |
| function | `_read_user_md` | `(workspace_dir)` | — | [src](../../../core/services/prompt_sections/learned_about_user.py#L91) |
| function | `section_body` | `(text, headings)` | Brødteksten under den første overskrift i ``headings`` — "" hvis ingen. | [src](../../../core/services/prompt_sections/learned_about_user.py#L110) |
| function | `parse_line` | `(raw)` | Én Lært-linje → {text, date, source}. Suffikset er valgfrit. | [src](../../../core/services/prompt_sections/learned_about_user.py#L130) |
| function | `learned_lines` | `(workspace_dir)` | Alle linjer i `## Lært`, nyeste sidst (filens rækkefølge). | [src](../../../core/services/prompt_sections/learned_about_user.py#L142) |
| function | `core_lines` | `(workspace_dir)` | Linjerne i `## Kerne` — dem der altid er i prompten. | [src](../../../core/services/prompt_sections/learned_about_user.py#L155) |
| function | `note_selected` | `(texts)` | Tæl at disse linjer blev valgt ind. Kuratorens signal. Self-safe. | [src](../../../core/services/prompt_sections/learned_about_user.py#L165) |
| function | `selection_counts` | `()` | — | [src](../../../core/services/prompt_sections/learned_about_user.py#L184) |
| function | `select_learned_lines` | `(user_message, *, workspace_dir, max_lines=…, max_chars=…, min_coverage=…, count_selection=…)` | De mest relevante `## Lært`-linjer for det Bjørn lige skrev. | [src](../../../core/services/prompt_sections/learned_about_user.py#L195) |
| function | `build_profile_section` | `(*, workspace_dir, max_chars=…)` | Biografien: `## Personal` + `## People` — fast i prompten, "" hvis tom. | [src](../../../core/services/prompt_sections/learned_about_user.py#L242) |
| function | `build_learned_section` | `(user_message, *, workspace_dir, max_lines=…, max_chars=…, header=…)` | Prompt-linjen til `[HUKOMMELSE]` — "" når intet er relevant. | [src](../../../core/services/prompt_sections/learned_about_user.py#L283) |

## `core/services/prompt_sections/loop_compliance.py`
_Loop-compliance self-check section._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_decision_signal` | `()` | Return (adherence_score, directive) for the loop-nudge decision, or (None, ''). | [src](../../../core/services/prompt_sections/loop_compliance.py#L38) |
| function | `_r2_telemetry_signal` | `()` | Return (heed_rate, surfaced_total, heeded_total) over last 24h. | [src](../../../core/services/prompt_sections/loop_compliance.py#L54) |
| function | `loop_compliance_section` | `()` | Render the compliance self-check when warnings are being ignored. | [src](../../../core/services/prompt_sections/loop_compliance.py#L80) |

## `core/services/prompt_sections/matrix_voices.py`
_Matrix-stemmernes livscyklus og visning i én synlig prompt._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `submit_matrix` | `(submit)` | Queue only the observation and carry a monotonic timestamp to its worker. | [src](../../../core/services/prompt_sections/matrix_voices.py#L7) |
| function | `observe_matrix` | `(*, queued=…)` | Mål kilder én gang pr. prompt uden at flytte visning eller aldring. | [src](../../../core/services/prompt_sections/matrix_voices.py#L12) |
| function | `build_matrix_voices_section_from_future` | `(future, resolve, insert)` | Resolve at the original position. A timeout must not trigger a second read. | [src](../../../core/services/prompt_sections/matrix_voices.py#L20) |
| function | `build_matrix_voices_section_for_prompt` | `(*, grundlag=…)` | Opdatér behov før visning, også for stemmer uden plads i prompten. | [src](../../../core/services/prompt_sections/matrix_voices.py#L29) |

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

