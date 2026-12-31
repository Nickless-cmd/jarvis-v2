# `core.services.23` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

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
| function | `note_media_on_turn` | `(args, items)` | Læg genererede billeder/videoer på turen så Desk/PWA/mobil viser dem inline. | [src](../../../core/services/media_artifact.py#L443) |
| function | `visibility_warning` | `(attached, total, *, noun=…)` | — | [src](../../../core/services/media_artifact.py#L475) |
| function | `resolve_attachment_data_uri` | `(attachment_id, *, user_id=…, max_bytes=…)` | Opløs en autoriseret vedhæftning til en CSP-sikker ``data:``-URI til DIL/HTML. | [src](../../../core/services/media_artifact.py#L485) |
| function | `build_media_html_fragment` | `(attachment_id, *, user_id=…, alt=…, caption=…, poster_attachment_id=…, max_bytes=…)` | Byg et sikkert HTML-fragment (``<img>`` eller ``<video controls muted>``) til DIL/HTML. | [src](../../../core/services/media_artifact.py#L545) |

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

## `core/services/memory_consolidation_nudge.py`
_Memory consolidation nudge — unconditional prompt section._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `memory_consolidation_nudge_section` | `()` | Return a short prompt section that fires every turn unconditionally. | [src](../../../core/services/memory_consolidation_nudge.py#L13) |

## `core/services/memory_decay_daemon.py`
_Memory decay daemon — selective forgetting and re-discovery._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `tick_memory_decay_daemon` | `()` | Run daily decay cycle. Returns {decayed, records_updated}. | [src](../../../core/services/memory_decay_daemon.py#L58) |
| function | `hold_fast` | `(record_id)` | Prevent a memory from decaying by resetting its salience to 1.0. | [src](../../../core/services/memory_decay_daemon.py#L96) |
| function | `maybe_rediscover` | `(force=…)` | Possibly surface a near-forgotten memory into the re-discovery buffer. | [src](../../../core/services/memory_decay_daemon.py#L101) |
| function | `get_latest_rediscovery` | `()` | — | [src](../../../core/services/memory_decay_daemon.py#L142) |
| function | `build_memory_decay_surface` | `()` | — | [src](../../../core/services/memory_decay_daemon.py#L146) |

## `core/services/memory_density.py`
_Memory Density — memories with emotional weight, not just facts._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_storage_path` | `()` | — | [src](../../../core/services/memory_density.py#L41) |
| function | `_density_dir` | `()` | — | [src](../../../core/services/memory_density.py#L45) |
| function | `_load` | `()` | — | [src](../../../core/services/memory_density.py#L49) |
| function | `_save` | `(items)` | — | [src](../../../core/services/memory_density.py#L63) |
| function | `_slug` | `(text)` | — | [src](../../../core/services/memory_density.py#L75) |
| function | `write_density_note` | `(*, title, what_happened, what_it_meant, how_it_felt, what_it_changed, trigger_type=…, metadata=…)` | Record a density memory: what + meaning + feeling + change. | [src](../../../core/services/memory_density.py#L81) |
| function | `confirm_density_note` | `(note_id, *, by=…)` | Increment confirmation count when a density note is re-referenced. | [src](../../../core/services/memory_density.py#L162) |
| function | `list_promotable` | `()` | Return density notes confirmed >= threshold and not yet promoted. | [src](../../../core/services/memory_density.py#L175) |
| function | `mark_promoted` | `(note_id)` | — | [src](../../../core/services/memory_density.py#L185) |
| function | `list_recent` | `(*, limit=…)` | — | [src](../../../core/services/memory_density.py#L196) |
| function | `tick` | `(_seconds=…)` | No periodic work — memory_density is event-driven. | [src](../../../core/services/memory_density.py#L200) |
| function | `build_memory_density_surface` | `()` | — | [src](../../../core/services/memory_density.py#L206) |
| function | `_surface_summary` | `(items, promotable, promoted)` | — | [src](../../../core/services/memory_density.py#L237) |
| function | `build_memory_density_prompt_section` | `()` | — | [src](../../../core/services/memory_density.py#L252) |

## `core/services/memory_emotional_context.py`
_Backwards-compatible shim — emotional memory now lives in emotional_memory_engine._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_normalize` | `(heading)` | — | [src](../../../core/services/memory_emotional_context.py#L27) |
| function | `capture_mood_for_heading` | `(heading, *, source=…, notes=…)` | Snapshot mood for a MEMORY.md heading. Returns legacy dict shape. | [src](../../../core/services/memory_emotional_context.py#L31) |
| function | `get_mood_for_heading` | `(heading)` | — | [src](../../../core/services/memory_emotional_context.py#L61) |
| function | `enrich_headings_with_mood` | `(text)` | Annotate MEMORY.md headings with [felt: mood, intensity X.X] suffixes. | [src](../../../core/services/memory_emotional_context.py#L85) |
| function | `build_memory_emotional_context_surface` | `()` | Mission Control-surface: hvilke MEMORY.md-overskrifter bærer en følelse? | [src](../../../core/services/memory_emotional_context.py#L125) |

## `core/services/memory_graph.py`
_Lightweight graph memory layer over MEMORY.md and chat history._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_ensure_tables` | `()` | — | [src](../../../core/services/memory_graph.py#L41) |
| function | `_canonical` | `(name)` | — | [src](../../../core/services/memory_graph.py#L92) |
| function | `_upsert_entity` | `(name, kind=…, owner_user_id=…)` | Insert or refresh an entity. Returns its id, or None on failure. | [src](../../../core/services/memory_graph.py#L96) |
| function | `_add_edge` | `(src_id, dst_id, relation, *, evidence=…, weight=…, owner_user_id=…)` | Add a directed edge. Returns True on success. | [src](../../../core/services/memory_graph.py#L133) |
| function | `record_triple` | `(src_name, relation, dst_name, *, src_kind=…, dst_kind=…, evidence=…, owner_user_id=…)` | Convenience: upsert two entities and add the edge between them. | [src](../../../core/services/memory_graph.py#L170) |
| function | `extract_from_text` | `(text, *, max_chars=…)` | Use the cheap LLM lane to extract entity triples from text. | [src](../../../core/services/memory_graph.py#L208) |
| function | `ingest_text` | `(text, *, evidence_label=…, owner_user_id=…)` | Extract triples from text and persist them. Returns count of edges added. | [src](../../../core/services/memory_graph.py#L272) |
| function | `neighbors` | `(name, *, limit=…)` | Return everything directly connected to the named entity. | [src](../../../core/services/memory_graph.py#L290) |
| function | `related_facts` | `(name, *, limit=…)` | Return human-readable sentences for an entity's edges. | [src](../../../core/services/memory_graph.py#L333) |
| function | `stats` | `()` | Quick health check — entity count, edge count, top entities. | [src](../../../core/services/memory_graph.py#L344) |
| function | `build_memory_graph_surface` | `()` | Mission Control-surface: hvad står der faktisk i vidensgrafen? | [src](../../../core/services/memory_graph.py#L371) |

## `core/services/memory_hierarchy.py`
_Memory hierarchy — explicit hot/warm/cold tiers + recall-before-act._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_hot_tier_snapshot` | `()` | In-context-now: signals + active state. | [src](../../../core/services/memory_hierarchy.py#L33) |
| function | `_warm_tier_snapshot` | `(*, query=…)` | Curated, always-available: workspace files + active goals + chronicle excerpt + identity sketch. | [src](../../../core/services/memory_hierarchy.py#L49) |
| function | `_cold_tier_search` | `(*, query, max_results=…)` | Semantic-search across full archive with quality scoring. | [src](../../../core/services/memory_hierarchy.py#L93) |
| function | `recall_before_act` | `(*, query=…, include_cold=…, cold_max=…)` | Compose hot+warm+(optional cold) tier snapshot before an action. | [src](../../../core/services/memory_hierarchy.py#L174) |
| function | `recall_before_act_summary` | `(query=…)` | Compact text summary of recall-before-act for prompt awareness. | [src](../../../core/services/memory_hierarchy.py#L193) |
| function | `_exec_recall_before_act` | `(args)` | — | [src](../../../core/services/memory_hierarchy.py#L234) |
| function | `_exec_hot_tier` | `(args)` | — | [src](../../../core/services/memory_hierarchy.py#L248) |
| function | `_exec_warm_tier` | `(args)` | — | [src](../../../core/services/memory_hierarchy.py#L252) |
| function | `_exec_cold_tier` | `(args)` | — | [src](../../../core/services/memory_hierarchy.py#L256) |

## `core/services/memory_hygiene.py`
_Measured, reversible hygiene for per-user ``MEMORY.md`` files._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_now_iso` | `()` | — | [src](../../../core/services/memory_hygiene.py#L45) |
| function | `_section_key` | `(heading)` | — | [src](../../../core/services/memory_hygiene.py#L49) |
| function | `_ensure_tables` | `(conn)` | — | [src](../../../core/services/memory_hygiene.py#L54) |
| function | `record_section_selections` | `(workspace, headings, *, selected_at=…)` | Persist actual prompt selections; one transaction per prompt build. | [src](../../../core/services/memory_hygiene.py#L90) |
| function | `auto_write_allowed` | `(workspace, *, path=…)` | Backpressure only: candidates remain proposed when the file is over cap. | [src](../../../core/services/memory_hygiene.py#L125) |
| function | `_workspace_memory_path` | `(workspace)` | — | [src](../../../core/services/memory_hygiene.py#L152) |
| function | `_parse_h2_sections` | `(text)` | — | [src](../../../core/services/memory_hygiene.py#L158) |
| function | `_normalize_heading` | `(heading)` | — | [src](../../../core/services/memory_hygiene.py#L180) |
| function | `_usage_summary` | `(workspace)` | — | [src](../../../core/services/memory_hygiene.py#L184) |
| function | `_atomic_json` | `(path, payload)` | — | [src](../../../core/services/memory_hygiene.py#L204) |
| function | `audit_workspace` | `(workspace, *, path=…, publish_inbox=…)` | Create a read-only hygiene report.  Never moves or rewrites memory. | [src](../../../core/services/memory_hygiene.py#L220) |
| function | `_publish_inbox` | `(workspace, report)` | — | [src](../../../core/services/memory_hygiene.py#L310) |
| function | `build_memory_hygiene_surface` | `()` | Mission Control-surface: hvad fandt hygiejne-auditten sidst, pr. workspace? | [src](../../../core/services/memory_hygiene.py#L341) |

## `core/services/memory_maintenance_daemon.py`
_Memory maintenance daemon — periodic dedup and health of every user's MEMORY.md._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_memory_md` | `(workspace)` | Stien til ÉN brugers MEMORY.md. | [src](../../../core/services/memory_maintenance_daemon.py#L50) |
| function | `_target_workspaces` | `()` | Alle registrerede brugeres workspace-navne. | [src](../../../core/services/memory_maintenance_daemon.py#L61) |
| function | `tick_memory_maintenance_daemon` | `(now=…)` | Run the 12h maintenance cycle on EVERY registered user's MEMORY.md. | [src](../../../core/services/memory_maintenance_daemon.py#L97) |
| function | `_maintain_workspace` | `(workspace)` | Tier A + Tier B for ÉN brugers MEMORY.md. Tom dict = intet at gøre. | [src](../../../core/services/memory_maintenance_daemon.py#L162) |
| function | `build_memory_maintenance_surface` | `()` | — | [src](../../../core/services/memory_maintenance_daemon.py#L201) |
| function | `_read_memory` | `(workspace)` | — | [src](../../../core/services/memory_maintenance_daemon.py#L213) |
| function | `_parse_sections` | `(text)` | Parse MEMORY.md into sections: [{heading, level, content, start_line, end_line}]. | [src](../../../core/services/memory_maintenance_daemon.py#L220) |
| function | `_jaccard` | `(a, b)` | Word-level Jaccard similarity between two strings. | [src](../../../core/services/memory_maintenance_daemon.py#L258) |
| function | `_tier_a_duplicate_candidates` | `(sections)` | Find duplicate top-level headings without mutating ``MEMORY.md``. | [src](../../../core/services/memory_maintenance_daemon.py#L267) |
| function | `_tier_b_flag_overlaps` | `(sections)` | Flag sections with different headings but overlapping content. | [src](../../../core/services/memory_maintenance_daemon.py#L320) |

## `core/services/memory_md_update_proposal_tracking.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `track_runtime_memory_md_update_proposals_for_visible_turn` | `(*, session_id, run_id)` | — | [src](../../../core/services/memory_md_update_proposal_tracking.py#L27) |
| function | `_looks_like_sentence` | `(domain_key)` | A slugified user message ("det-er-fordi-du-prompt-er-rodet") — not a topic. | [src](../../../core/services/memory_md_update_proposal_tracking.py#L53) |
| function | `refresh_runtime_memory_md_update_proposal_statuses` | `()` | — | [src](../../../core/services/memory_md_update_proposal_tracking.py#L59) |
| function | `build_runtime_memory_md_update_proposal_surface` | `(*, limit=…)` | — | [src](../../../core/services/memory_md_update_proposal_tracking.py#L95) |
| function | `_extract_memory_md_update_proposals` | `()` | — | [src](../../../core/services/memory_md_update_proposal_tracking.py#L123) |
| function | `_persist_memory_md_update_proposals` | `(*, proposals, session_id, run_id)` | — | [src](../../../core/services/memory_md_update_proposal_tracking.py#L313) |
| function | `_with_runtime_view` | `(item, proposal)` | — | [src](../../../core/services/memory_md_update_proposal_tracking.py#L382) |
| function | `_with_surface_view` | `(item)` | — | [src](../../../core/services/memory_md_update_proposal_tracking.py#L392) |
| function | `_build_proposed_update` | `(*, proposal_type, domain_key, item=…)` | — | [src](../../../core/services/memory_md_update_proposal_tracking.py#L403) |
| function | `_build_proposal_reason` | `(*, proposal_type, source_summary, proposal_confidence)` | — | [src](../../../core/services/memory_md_update_proposal_tracking.py#L415) |
| function | `_build_proposal_confidence` | `(*, source_confidence, proposal_type)` | — | [src](../../../core/services/memory_md_update_proposal_tracking.py#L425) |
| function | `_build_source_anchor` | `(*, source_type, domain_key, support_summary)` | — | [src](../../../core/services/memory_md_update_proposal_tracking.py#L435) |
| function | `_build_status_reason` | `(*, proposal_type, source_status)` | — | [src](../../../core/services/memory_md_update_proposal_tracking.py#L440) |
| function | `_title_suffix` | `(domain_key)` | — | [src](../../../core/services/memory_md_update_proposal_tracking.py#L454) |
| function | `_domain_from_canonical_key` | `(canonical_key)` | Sidste led af witness-nøglen, foldet til en STABIL domæne-nøgle. | [src](../../../core/services/memory_md_update_proposal_tracking.py#L458) |
| function | `_raw_tail_from_canonical_key` | `(canonical_key)` | Sidste led af nøglen UDEN foldning — til sætnings-tjekket. | [src](../../../core/services/memory_md_update_proposal_tracking.py#L470) |
| function | `_memory_kind_from_canonical_key` | `(canonical_key)` | — | [src](../../../core/services/memory_md_update_proposal_tracking.py#L487) |
| function | `_source_anchor_from_support_summary` | `(support_summary)` | — | [src](../../../core/services/memory_md_update_proposal_tracking.py#L499) |
| function | `_merge_fragments` | `(*parts)` | — | [src](../../../core/services/memory_md_update_proposal_tracking.py#L506) |
| function | `_stronger_confidence` | `(left, right)` | — | [src](../../../core/services/memory_md_update_proposal_tracking.py#L516) |
| function | `_rank_confidence` | `(value)` | — | [src](../../../core/services/memory_md_update_proposal_tracking.py#L520) |
| function | `_parse_dt` | `(value)` | — | [src](../../../core/services/memory_md_update_proposal_tracking.py#L524) |

## `core/services/memory_pruning_daemon.py`
_Memory pruning daemon — arkiverer entries med meget lav salience._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `tick_memory_pruning_daemon` | `()` | Run pruning cycle if cadence elapsed. Returns stats dict. | [src](../../../core/services/memory_pruning_daemon.py#L53) |
| function | `_prune_brain_entries` | `(now)` | Find brain entries med effektiv salience under tærskel og arkivér dem. | [src](../../../core/services/memory_pruning_daemon.py#L103) |
| function | `_prune_private_brain_records` | `()` | Find private_brain_records med salience under tærskel og arkivér dem. | [src](../../../core/services/memory_pruning_daemon.py#L164) |
| function | `build_memory_pruning_surface` | `()` | — | [src](../../../core/services/memory_pruning_daemon.py#L210) |

## `core/services/memory_recall_engine.py`
_Unified memory recall — bridge across all memory sources with mood-weighting._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_current_mood` | `()` | — | [src](../../../core/services/memory_recall_engine.py#L79) |
| function | `_mood_keywords_for_boost` | `(mood, threshold=…)` | For each mood dimension above threshold, collect keywords to boost. | [src](../../../core/services/memory_recall_engine.py#L91) |
| function | `_apply_mood_boost` | `(text, base_score, boost_keywords, boost_factor=…)` | — | [src](../../../core/services/memory_recall_engine.py#L101) |
| function | `compute_recall_score` | `(*, query_embedding, record_embedding, created_at, importance=…, recall_freq=…, now=…, config=…)` | Composite quality score for cold-tier memory filtering. | [src](../../../core/services/memory_recall_engine.py#L114) |
| function | `_gather_private_brain_quality` | `(query, limit, quality_threshold=…)` | Embedding-based private brain search with quality scoring. | [src](../../../core/services/memory_recall_engine.py#L192) |
| function | `_gather_failed` | `(source, exc)` | Memory-cluster trace (2026-06-22): en recall-kilde fejlede. FØR sluttede | [src](../../../core/services/memory_recall_engine.py#L301) |
| function | `_gather_workspace` | `(query, limit)` | — | [src](../../../core/services/memory_recall_engine.py#L317) |
| function | `_gather_private_brain` | `(query, limit)` | — | [src](../../../core/services/memory_recall_engine.py#L336) |
| function | `_gather_chronicle` | `(query, limit)` | — | [src](../../../core/services/memory_recall_engine.py#L379) |
| function | `cold_tier_recall` | `(*, query, max_results=…, with_mood=…, quality_threshold=…, include_private_brain=…)` | Cold-tier recall across curated sources + quality-scored private brain. | [src](../../../core/services/memory_recall_engine.py#L413) |
| function | `unified_recall` | `(*, query, sources=…, limit_per_source=…, total_limit=…, with_mood=…)` | Search across all configured memory sources, mood-weighted. | [src](../../../core/services/memory_recall_engine.py#L538) |
| function | `unified_recall_section` | `(query, *, max_results=…)` | Format unified recall as a prompt-awareness section. Optional callsite. | [src](../../../core/services/memory_recall_engine.py#L627) |
| function | `_compute_multi_signal_scores` | `(query, records, recency_fn=…)` | Re-score gathered records with BM25 + entity fusion + embedding. | [src](../../../core/services/memory_recall_engine.py#L646) |
| function | `_observe_recall_quality` | `(top, sources)` | Fase 3 (§23.3 #4): meld recall-KVALITET til Centralen — kun scalar-metadata, aldrig | [src](../../../core/services/memory_recall_engine.py#L711) |
| function | `multi_signal_recall` | `(*, query, sources=…, limit_per_source=…, total_limit=…, with_mood=…, min_score=…)` | Multi-signal recall: BM25 + entity fusion + embedding + recency. | [src](../../../core/services/memory_recall_engine.py#L739) |
| function | `multi_signal_recall_section` | `(query, *, max_results=…)` | Format multi-signal recall as a prompt-awareness section. | [src](../../../core/services/memory_recall_engine.py#L931) |
| function | `_exec_unified_recall` | `(args)` | — | [src](../../../core/services/memory_recall_engine.py#L978) |
| function | `build_memory_recall_engine_surface` | `()` | Mission Control-surface: hvad har recall-motoren faktisk hentet frem? | [src](../../../core/services/memory_recall_engine.py#L1024) |

## `core/services/memory_recall_provenance.py`
_Compact source identity for already-authorized same-turn recall results._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `source_label` | `(item)` | Preserve available lineage without inventing timestamps or authorship. | [src](../../../core/services/memory_recall_provenance.py#L4) |

## `core/services/memory_recall_telemetry.py`
_Memory recall telemetry — Phase 2 data collection for Lag 11 forgetting._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `emit_recall_empty` | `(*, tool, query, workspace_id=…)` | Publish a memory.recall_empty event. Best-effort — never raises. | [src](../../../core/services/memory_recall_telemetry.py#L38) |
| function | `count_recent_recall_empty` | `(*, hours=…, by_tool=…)` | Aggregate recall-empty events over the last N hours. | [src](../../../core/services/memory_recall_telemetry.py#L62) |
| function | `build_memory_recall_telemetry_surface` | `()` | MC surface — read-only meta-projection. | [src](../../../core/services/memory_recall_telemetry.py#L109) |
| function | `_emit_memory_recall_telemetry_event` | `(kind, payload=…)` | Defensive scoped event emitter. | [src](../../../core/services/memory_recall_telemetry.py#L124) |

## `core/services/memory_resurfacing.py`
_Proactive memory resurfacing — pull old MEMORY.md headings back into focus._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_memory_md` | `()` | MEMORY.md for den kontekst der er bundet — ellers owner'ens. | [src](../../../core/services/memory_resurfacing.py#L40) |
| function | `_ensure_table` | `()` | — | [src](../../../core/services/memory_resurfacing.py#L58) |
| function | `_normalize` | `(heading)` | — | [src](../../../core/services/memory_resurfacing.py#L76) |
| function | `_list_memory_headings` | `()` | Return [(level_str, heading_text), ...] from MEMORY.md. | [src](../../../core/services/memory_resurfacing.py#L80) |
| function | `_recently_touched_headings` | `()` | Headings touched in the last _FRESH_DAYS days — skip these for resurfacing. | [src](../../../core/services/memory_resurfacing.py#L96) |
| function | `_recently_resurfaced_headings` | `()` | Last N resurfaced headings — don't repeat them. | [src](../../../core/services/memory_resurfacing.py#L114) |
| function | `_content_for_heading` | `(heading)` | Return the content under the matching heading (up to next heading or EOF). | [src](../../../core/services/memory_resurfacing.py#L129) |
| function | `_log_resurfacing` | `(heading, trigger=…)` | — | [src](../../../core/services/memory_resurfacing.py#L145) |
| function | `pick_resurfacing_candidate` | `(*, trigger=…, seed=…)` | Choose a stale heading to surface, log the choice, return its detail. | [src](../../../core/services/memory_resurfacing.py#L160) |
| function | `format_for_prompt` | `(candidate)` | Render a resurfacing candidate as a single soft prompt line. | [src](../../../core/services/memory_resurfacing.py#L211) |
| function | `build_memory_resurfacing_surface` | `()` | Mission Control-surface: hvilke minder har der faktisk været resurfacet? | [src](../../../core/services/memory_resurfacing.py#L233) |

## `core/services/memory_search.py`
_Semantic memory search — embeddings-based search over Jarvis's workspace memory files._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_model_tag` | `()` | Modellen indekset er bygget med: nomic som standard, OpenAI (1024-dim) naar ``memory_search_embed_provider=openai``. | [src](../../../core/services/memory_search.py#L28) |
| function | `_ollama_base` | `()` | Hvor embeddings skal hen — SAMME sandhed som resten af systemet. | [src](../../../core/services/memory_search.py#L32) |
| class | `Chunk` | `` | — | [src](../../../core/services/memory_search.py#L74) |
| function | `_workspace_dir` | `()` | Workspace for the current user, falling back to the owner's workspace. | [src](../../../core/services/memory_search.py#L80) |
| function | `_memory_files` | `(ws=…)` | — | [src](../../../core/services/memory_search.py#L162) |
| function | `_file_mtime` | `(path)` | — | [src](../../../core/services/memory_search.py#L197) |
| function | `_chunk_fakta` | `(text, source)` | Del en fakta-fil i chunks pr. PUNKT, så én fakta bliver én vektor. | [src](../../../core/services/memory_search.py#L227) |
| function | `_chunk_markdown` | `(text, source)` | Del markdown i chunks der hver BÆRER sin overskrifts-sti i teksten. | [src](../../../core/services/memory_search.py#L279) |
| function | `_embed_ollama` | `(texts)` | Embed a list of texts via Ollama. Returns (N, D) array or None on failure. | [src](../../../core/services/memory_search.py#L351) |
| function | `_embed_single` | `(text)` | Query-vektor i SAMME rum som memory_search-indekset (OpenAI eller nomic efter flade-nøglen). | [src](../../../core/services/memory_search.py#L427) |
| function | `_embed_corpus` | `(texts)` | — | [src](../../../core/services/memory_search.py#L433) |
| function | `_embed_single_nomic` | `(text)` | — | [src](../../../core/services/memory_search.py#L438) |
| function | `_cosine_sim` | `(query_vec, matrix)` | Cosine similarity between query (D,) and matrix (N, D). | [src](../../../core/services/memory_search.py#L450) |
| function | `_normalized_rows` | `(matrix)` | — | [src](../../../core/services/memory_search.py#L456) |
| function | `_fit_tfidf` | `(texts)` | — | [src](../../../core/services/memory_search.py#L471) |
| function | `_tfidf_model` | `(texts)` | (vectorizer, matrix) for ``texts``; fittes kun naar korpus er nyt. | [src](../../../core/services/memory_search.py#L477) |
| function | `_tfidf_search` | `(query, chunks, limit, *, prepared=…)` | Fallback TF-IDF search when Ollama is unavailable. | [src](../../../core/services/memory_search.py#L500) |
| function | `_cache_path` | `(ws=…)` | — | [src](../../../core/services/memory_search.py#L530) |
| function | `_chunk_all_files` | `(files, ws=…)` | Læs + chunk alle memory-filer. HURTIGT — kun fil-I/O, INGEN embedding. | [src](../../../core/services/memory_search.py#L541) |
| function | `_load_cached_vectors` | `(ws=…)` | chunk-tekst → vektor fra den eksisterende cache, til INKREMENTEL reindex. | [src](../../../core/services/memory_search.py#L563) |
| function | `_progress_path` | `(ws=…)` | Checkpoint-fil for en rebuild der ikke er færdig. Ligger ved siden af cachen, | [src](../../../core/services/memory_search.py#L586) |
| function | `_load_progress_vectors` | `(ws=…)` | Vektorer fra en AFBRUDT rebuild, så den genoptages i stedet for at starte forfra. | [src](../../../core/services/memory_search.py#L593) |
| function | `_save_progress_vectors` | `(vecs, ws=…)` | Atomisk checkpoint, så en afbrudt rebuild højst mister én portion. | [src](../../../core/services/memory_search.py#L617) |
| function | `_clear_progress_vectors` | `(ws=…)` | Fjern checkpointet når cachen er skrevet — ellers vokser det ubrugt. | [src](../../../core/services/memory_search.py#L636) |
| function | `_build_and_cache_index` | `(files, current_mtimes, ws=…)` | Byg indeks og skriv cache. Kaldes KUN fra baggrunds-tråden. | [src](../../../core/services/memory_search.py#L645) |
| function | `_schedule_background_rebuild` | `(files, current_mtimes, ws=…)` | Kør en fuld re-embed i BAGGRUNDEN (fire-and-forget, kun én ad gangen). Så en bruger-søgning | [src](../../../core/services/memory_search.py#L751) |
| function | `_index_version` | `(info)` | — | [src](../../../core/services/memory_search.py#L789) |
| function | `_load_or_build_index` | `(ws=…)` | Returnér (chunks, embeddings, mtimes). BLOKERER ALDRIG på et fuldt re-embed: | [src](../../../core/services/memory_search.py#L793) |
| function | `_is_quarantined` | `(text)` | True if a chunk has been marked as retracted/false. | [src](../../../core/services/memory_search.py#L849) |
| function | `_candidate_er_primaer` | `(text)` | True når `[CANDIDATE→`-markøren er chunkens PRIMÆRE indhold. | [src](../../../core/services/memory_search.py#L868) |
| function | `_source_matches` | `(chunk_source, sources)` | — | [src](../../../core/services/memory_search.py#L905) |
| function | `search_memory` | `(query, *, limit=…, sources=…, workspace_dir=…)` | Search workspace memory files by semantic similarity. | [src](../../../core/services/memory_search.py#L912) |
| function | `invalidate_index` | `()` | Force index rebuild on next search (call after memory file writes). | [src](../../../core/services/memory_search.py#L1000) |
| function | `get_index_stats` | `()` | Return stats about the current index (without rebuilding). | [src](../../../core/services/memory_search.py#L1009) |

## `core/services/memory_state_surface.py`
_Samlet flade for hukommelses-lagene — de build_*_surface ingen rute kaldte._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `producer_names` | `()` | Navnene i kald-rækkefølge — til test og introspektion. | [src](../../../core/services/memory_state_surface.py#L49) |
| function | `_is_live` | `(surface)` | — | [src](../../../core/services/memory_state_surface.py#L54) |
| function | `build_memory_state_surface` | `()` | Kald alle producenter og returnér deres egne signaler. Kaster ALDRIG. | [src](../../../core/services/memory_state_surface.py#L64) |

## `core/services/memory_tattoos.py`
_Memory Tattoos — de mærker der bliver siddende._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_load` | `()` | — | [src](../../../core/services/memory_tattoos.py#L65) |
| function | `_save` | `(maerker)` | — | [src](../../../core/services/memory_tattoos.py#L75) |
| function | `create_tattoo` | `(event, emotion, intensity, anchor_id=…, captured_at=…)` | Saet et maerke. `intensity` skal komme fra et maalt anker. | [src](../../../core/services/memory_tattoos.py#L79) |
| function | `_laeseligt` | `(notes, kontekst)` | Ankrets egen note naar den findes; ellers dens udloeser. | [src](../../../core/services/memory_tattoos.py#L98) |
| function | `tick` | `(_seconds=…)` | Hjerteslags-krog: saet hoejst ét maerke i doegnet. Kaster aldrig. | [src](../../../core/services/memory_tattoos.py#L111) |
| function | `describe_tattoo` | `()` | — | [src](../../../core/services/memory_tattoos.py#L156) |
| function | `format_tattoo_for_prompt` | `()` | — | [src](../../../core/services/memory_tattoos.py#L164) |
| function | `reset_memory_tattoos` | `()` | — | [src](../../../core/services/memory_tattoos.py#L169) |
| function | `build_memory_tattoos_surface` | `()` | — | [src](../../../core/services/memory_tattoos.py#L173) |

## `core/services/memory_write_policy.py`
_Memory Write Policy — gating + review queue for inferred memory writes._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_storage_path` | `()` | — | [src](../../../core/services/memory_write_policy.py#L34) |
| function | `_load_queue` | `()` | — | [src](../../../core/services/memory_write_policy.py#L39) |
| function | `_save_queue` | `(queue)` | — | [src](../../../core/services/memory_write_policy.py#L53) |
| function | `_prune_rate_window` | `()` | — | [src](../../../core/services/memory_write_policy.py#L70) |
| function | `_rate_limit_block` | `()` | — | [src](../../../core/services/memory_write_policy.py#L77) |
| function | `_cooldown_block` | `(key)` | — | [src](../../../core/services/memory_write_policy.py#L84) |
| class | `PolicyDecision` | `` | — | [src](../../../core/services/memory_write_policy.py#L95) |
| function | `evaluate_write` | `(*, key, content, confidence=…, write_reason=…, metadata=…)` | Decide whether to allow, block, or queue this memory candidate. | [src](../../../core/services/memory_write_policy.py#L102) |
| function | `_enqueue_for_review` | `(*, key, content, confidence, write_reason, metadata)` | — | [src](../../../core/services/memory_write_policy.py#L150) |
| function | `list_pending_reviews` | `(*, limit=…)` | — | [src](../../../core/services/memory_write_policy.py#L176) |
| function | `approve_review` | `(item_id, *, decided_by=…)` | — | [src](../../../core/services/memory_write_policy.py#L182) |
| function | `reject_review` | `(item_id, *, decided_by=…)` | — | [src](../../../core/services/memory_write_policy.py#L194) |
| function | `build_memory_write_policy_surface` | `()` | — | [src](../../../core/services/memory_write_policy.py#L206) |
| function | `build_memory_write_policy_prompt_section` | `()` | — | [src](../../../core/services/memory_write_policy.py#L230) |
| function | `_emit_memory_write_policy_event` | `(kind, payload=…)` | Emit a scoped event for cartographer observability. | [src](../../../core/services/memory_write_policy.py#L241) |

## `core/services/memory_write_queue.py`
_Memory Write Queue — async write queue for sensory/brain memories._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_ensure_table` | `(conn)` | — | [src](../../../core/services/memory_write_queue.py#L62) |
| function | `enqueue_write` | `(queue_type, payload, priority=…)` | Enqueue a memory write for async processing. | [src](../../../core/services/memory_write_queue.py#L98) |
| function | `process_queue` | `(batch_size=…)` | Process pending write queue items. Called by the daemon tick. | [src](../../../core/services/memory_write_queue.py#L158) |
| function | `requeue_orphaned_processing` | `(now=…)` | Frigoer `processing`-poster hvis ejer er vaek. → `pending` eller `failed`. | [src](../../../core/services/memory_write_queue.py#L261) |
| function | `queue_size` | `()` | Return counts by status. | [src](../../../core/services/memory_write_queue.py#L337) |
| function | `build_memory_write_queue_surface` | `()` | Mission Control surface. | [src](../../../core/services/memory_write_queue.py#L359) |
| function | `_run_queue_drain` | `(started_at)` | Drain the queue outside the heartbeat thread, one worker at a time. | [src](../../../core/services/memory_write_queue.py#L382) |
| function | `tick_memory_write_queue_daemon` | `(now=…)` | Start one non-blocking queue drain at most every 120 seconds. | [src](../../../core/services/memory_write_queue.py#L416) |
| function | `_max_retries_for` | `(queue_type)` | — | [src](../../../core/services/memory_write_queue.py#L461) |
| function | `_process_item` | `(queue_type, payload, retry_count)` | Execute one write. Returns (ok, error_message). | [src](../../../core/services/memory_write_queue.py#L469) |
| function | `_process_sensory` | `(payload, retry_count)` | Process a sensory memory write. | [src](../../../core/services/memory_write_queue.py#L503) |
| function | `_process_brain` | `(payload, retry_count)` | Process a brain entry write. | [src](../../../core/services/memory_write_queue.py#L522) |
| function | `_process_sidecar` | `(payload, retry_count)` | Process a MEMORY.md sidecar: mood capture + graph ingestion. | [src](../../../core/services/memory_write_queue.py#L555) |
| function | `retry_failed` | `(limit=…)` | Reset failed items back to pending for retry. | [src](../../../core/services/memory_write_queue.py#L598) |
| function | `clean_old_done` | `(hours=…)` | Delete 'done' items older than N hours. | [src](../../../core/services/memory_write_queue.py#L622) |

## `core/services/mermaid_render.py`
_Mermaid → PNG bag én defensiv servergrænse._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `MermaidFejl` | `` | — | [src](../../../core/services/mermaid_render.py#L90) |
| method | `MermaidFejl.__init__` | `(self, message, *, retry_after=…)` | — | [src](../../../core/services/mermaid_render.py#L96) |
| class | `MermaidUgyldig` | `` | — | [src](../../../core/services/mermaid_render.py#L101) |
| class | `MermaidOptaget` | `` | — | [src](../../../core/services/mermaid_render.py#L106) |
| class | `MermaidUtilgaengelig` | `` | — | [src](../../../core/services/mermaid_render.py#L112) |
| class | `MermaidTimeout` | `` | — | [src](../../../core/services/mermaid_render.py#L118) |
| class | `MermaidAnnulleret` | `` | — | [src](../../../core/services/mermaid_render.py#L124) |
| function | `find_chrome` | `()` | — | [src](../../../core/services/mermaid_render.py#L130) |
| function | `find_mermaid` | `()` | — | [src](../../../core/services/mermaid_render.py#L137) |
| function | `_asset_hash` | `(path)` | — | [src](../../../core/services/mermaid_render.py#L148) |
| function | `_minimal_env` | `()` | — | [src](../../../core/services/mermaid_render.py#L165) |
| function | `_scope_argv` | `(unit)` | — | [src](../../../core/services/mermaid_render.py#L175) |
| function | `_prlimit_argv` | `(cpu_seconds)` | — | [src](../../../core/services/mermaid_render.py#L188) |
| function | `_bwrap_base_argv` | `()` | — | [src](../../../core/services/mermaid_render.py#L199) |
| function | `_sandbox_probe` | `(*, force=…)` | — | [src](../../../core/services/mermaid_render.py#L229) |
| function | `_sandbox_probe_locked` | `(*, force=…)` | Faktisk isoleret renderprøve — ikke kun /usr/bin/true i bwrap. | [src](../../../core/services/mermaid_render.py#L241) |
| function | `readiness` | `()` | — | [src](../../../core/services/mermaid_render.py#L281) |
| function | `tilgaengelig` | `()` | — | [src](../../../core/services/mermaid_render.py#L303) |
| function | `_json_for_html_script` | `(value)` | — | [src](../../../core/services/mermaid_render.py#L311) |
| function | `_csp_hash` | `(script)` | — | [src](../../../core/services/mermaid_render.py#L320) |
| function | `_side` | `(kilde)` | — | [src](../../../core/services/mermaid_render.py#L325) |
| function | `_svg_side` | `(svg)` | — | [src](../../../core/services/mermaid_render.py#L351) |
| function | `rens_gantt_kolonner` | `(kilde)` | Uescapede koloner i gantt-titler/sektioner/opgavenavne → fuldbredde. | [src](../../../core/services/mermaid_render.py#L401) |
| function | `_utf8_len` | `(value)` | — | [src](../../../core/services/mermaid_render.py#L483) |
| function | `valider_kilde` | `(kilde)` | Rå bytes først, så normalisering; begge under samme loft. | [src](../../../core/services/mermaid_render.py#L490) |
| class | `_SvgValidator` | `` | — | [src](../../../core/services/mermaid_render.py#L522) |
| method | `_SvgValidator.__init__` | `(self)` | — | [src](../../../core/services/mermaid_render.py#L523) |
| method | `_SvgValidator._check` | `(self, tag, attrs)` | — | [src](../../../core/services/mermaid_render.py#L529) |
| method | `_SvgValidator.handle_starttag` | `(self, tag, attrs)` | — | [src](../../../core/services/mermaid_render.py#L553) |
| method | `_SvgValidator.handle_startendtag` | `(self, tag, attrs)` | — | [src](../../../core/services/mermaid_render.py#L564) |
| method | `_SvgValidator.handle_endtag` | `(self, tag)` | — | [src](../../../core/services/mermaid_render.py#L572) |
| method | `_SvgValidator.handle_data` | `(self, data)` | — | [src](../../../core/services/mermaid_render.py#L584) |
| function | `_maal` | `(svg)` | — | [src](../../../core/services/mermaid_render.py#L594) |
| function | `valider_svg` | `(svg)` | — | [src](../../../core/services/mermaid_render.py#L612) |
| function | `valider_png` | `(png)` | — | [src](../../../core/services/mermaid_render.py#L636) |
| function | `_strict_json_object` | `(text)` | — | [src](../../../core/services/mermaid_render.py#L677) |
| function | `_parse_result_dom` | `(dom)` | — | [src](../../../core/services/mermaid_render.py#L692) |
| function | `_emit` | `(kind, payload)` | Metadata-only lifecycle; aldrig kilde/SVG/token/sti/stderr. | [src](../../../core/services/mermaid_render.py#L723) |
| function | `_lock_dir` | `()` | — | [src](../../../core/services/mermaid_render.py#L735) |
| class | `_Permit` | `` | — | [src](../../../core/services/mermaid_render.py#L751) |
| method | `_Permit.__init__` | `(self, fds)` | — | [src](../../../core/services/mermaid_render.py#L752) |
| method | `_Permit.release` | `(self)` | — | [src](../../../core/services/mermaid_render.py#L755) |
| method | `_Permit.__enter__` | `(self)` | — | [src](../../../core/services/mermaid_render.py#L764) |
| method | `_Permit.__exit__` | `(self, *exc)` | — | [src](../../../core/services/mermaid_render.py#L767) |
| function | `_try_lock` | `(path)` | — | [src](../../../core/services/mermaid_render.py#L771) |
| function | `_acquire_permit` | `(principal)` | Host-global fail-fast admission: 2 jobs, 1 pr. principal, kø=0. | [src](../../../core/services/mermaid_render.py#L784) |
| function | `_rate_check` | `(principal, kind, limit)` | — | [src](../../../core/services/mermaid_render.py#L803) |
| function | `_reset_rate_for_tests` | `()` | — | [src](../../../core/services/mermaid_render.py#L821) |
| class | `_StageResult` | `` | — | [src](../../../core/services/mermaid_render.py#L827) |
| function | `_dir_size` | `(path)` | — | [src](../../../core/services/mermaid_render.py#L833) |
| function | `_kill_job` | `(proc, unit)` | TERM hele jobbet, kort grace, derefter KILL; reap altid direkte barn. | [src](../../../core/services/mermaid_render.py#L847) |
| function | `_run_bounded` | `(argv, *, unit, deadline, cancel_event, job_dir, stdout_cap=…, stderr_cap=…)` | — | [src](../../../core/services/mermaid_render.py#L893) |
| function | `_browser_argv` | `(*, chrome, mermaid, job_dir, unit, deadline, stage_args)` | — | [src](../../../core/services/mermaid_render.py#L973) |
| function | `_run_stage` | `(*, html_text, stage_args, deadline, cancel_event, output_name=…, _skip_probe=…)` | — | [src](../../../core/services/mermaid_render.py#L1008) |
| function | `_render_svg_locked` | `(normalized, *, deadline, cancel_event, _skip_probe=…)` | — | [src](../../../core/services/mermaid_render.py#L1049) |
| function | `_rasterise_locked` | `(svg, *, bredde, maks_hoejde, deadline, cancel_event, _skip_probe=…)` | — | [src](../../../core/services/mermaid_render.py#L1066) |
| class | `_CacheEntry` | `` | — | [src](../../../core/services/mermaid_render.py#L1100) |
| class | `_Flight` | `` | — | [src](../../../core/services/mermaid_render.py#L1108) |
| function | `_cache_key` | `(principal, generation, normalized, bredde, maks_hoejde)` | — | [src](../../../core/services/mermaid_render.py#L1123) |
| function | `_cache_get` | `(key)` | — | [src](../../../core/services/mermaid_render.py#L1132) |
| function | `_cache_put` | `(key, entry)` | — | [src](../../../core/services/mermaid_render.py#L1147) |
| function | `_clear_cache_for_tests` | `()` | — | [src](../../../core/services/mermaid_render.py#L1162) |
| function | `_detach_flight` | `(key, flight)` | — | [src](../../../core/services/mermaid_render.py#L1172) |
| function | `render_png` | `(kilde, *, principal, caller, generation=…, bredde=…, maks_hoejde=…, cancel_event=…)` | Én facade for API og tool: auth-principal ind, PNG ud. | [src](../../../core/services/mermaid_render.py#L1179) |
| function | `render` | `(kilde, *, timeout=…)` | Kompatibilitetsvej; samme sandbox/admission/deadline som facaden. | [src](../../../core/services/mermaid_render.py#L1322) |
| function | `rasteriser` | `(svg, *, bredde, maks_hoejde, timeout=…)` | Kompatibilitetsvej; samme sandbox/admission/deadline som facaden. | [src](../../../core/services/mermaid_render.py#L1330) |

## `core/services/message_feedback.py`
_Ros og ris på Jarvis' svar — og hvad de bliver til._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_sikr_tabel` | `(conn)` | — | [src](../../../core/services/message_feedback.py#L50) |
| function | `sæt_stemme` | `(*, message_id, session_id=…, user_id=…, vote)` | Gem (eller fjern) en stemme. `vote=''` fortryder. | [src](../../../core/services/message_feedback.py#L114) |
| function | `stemmer_for_session` | `(*, session_id, user_id=…)` | Brugerens stemmer i én samtale: ``{message_id: 'up' | 'down'}``. | [src](../../../core/services/message_feedback.py#L152) |
| function | `sæt_reaktion` | `(*, message_id, session_id, user_id, reaction, expected_revision=…)` | Set, replace or retract one supported reaction on a message. | [src](../../../core/services/message_feedback.py#L186) |
| function | `registrer_jarvis_reaktion` | `(*, message_id, session_id, scope_user_id, reaction)` | Record Jarvis' expressive reaction to an authenticated user's message. | [src](../../../core/services/message_feedback.py#L263) |
| function | `reaktioner_for_session` | `(*, session_id, user_id=…)` | Read the authenticated user's current reactions for one session. | [src](../../../core/services/message_feedback.py#L320) |
| function | `reaction_state_for_session` | `(*, session_id, user_id)` | One snapshot of current human reactions and removal versions for CAS. | [src](../../../core/services/message_feedback.py#L339) |
| function | `jarvis_reaktioner_for_session` | `(*, session_id, user_id)` | Project latest assistant expressions, scoped to existing user messages. | [src](../../../core/services/message_feedback.py#L365) |
| function | `reaktionshistorik_for_session` | `(*, session_id, user_id=…, actor_kind=…)` | Return this user's revision history, including retraction tombstones. | [src](../../../core/services/message_feedback.py#L390) |
| function | `ugennemgåede` | `(limit=…)` | Stemmer der endnu ikke er set på, ældste først. | [src](../../../core/services/message_feedback.py#L418) |
| function | `markér_gennemgået` | `(message_ids)` | — | [src](../../../core/services/message_feedback.py#L438) |
| function | `byg_review_prompt` | `(poster)` | Den tekst Jarvis vågner op til. | [src](../../../core/services/message_feedback.py#L454) |
| function | `tick_feedback_review` | `(now=…)` | Én gang om måneden: giv Jarvis månedens stemmer at tænke over. | [src](../../../core/services/message_feedback.py#L483) |
| function | `_nu` | `()` | — | [src](../../../core/services/message_feedback.py#L537) |
| function | `_nulstil_for_tests` | `()` | — | [src](../../../core/services/message_feedback.py#L541) |
| function | `_sikr_flade_tabel` | `(conn)` | — | [src](../../../core/services/message_feedback.py#L557) |
| function | `sæt_flade_stemme` | `(*, message_id, session_id, surface_id, user_id, vote, revision=…, surface_type=…)` | Gem/fjern en stemme på ÉN flade i en besked. ``vote=''`` fortryder. | [src](../../../core/services/message_feedback.py#L582) |
| function | `flade_stemmer_for_session` | `(*, session_id, user_id)` | ``{message_id: {surface_id: 'up'|'down'}}`` for brugerens egne stemmer. | [src](../../../core/services/message_feedback.py#L634) |
| function | `flade_praeferencer_for_bruger` | `(*, user_id, min_netto=…)` | Read-only, bruger-scopet flade-præference udledt af ``surface_feedback``. | [src](../../../core/services/message_feedback.py#L653) |

## `core/services/message_feedback_inbox_adapter.py`
_Inbox-adapter for den månedlige `message_feedback`-gennemgang._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `build_occurrence` | `(nu_iso, message_ids)` | — | [src](../../../core/services/message_feedback_inbox_adapter.py#L17) |
| function | `_har_stemmer` | `()` | — | [src](../../../core/services/message_feedback_inbox_adapter.py#L21) |
| function | `resolve_authority` | `(source_id, occurrence_id)` | — | [src](../../../core/services/message_feedback_inbox_adapter.py#L33) |
| function | `wake_gate` | `(auth)` | — | [src](../../../core/services/message_feedback_inbox_adapter.py#L44) |

## `core/services/meta_cognition_daemon.py`
_Meta-Cognition Daemon — first-person reflection on own state (Experiment 4: HOT)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `tick_meta_cognition_daemon` | `()` | Run one meta-cognition pass. Returns generated/reason/meta_depth. | [src](../../../core/services/meta_cognition_daemon.py#L26) |
| function | `build_meta_cognition_surface` | `()` | MC surface for meta-cognition experiment. | [src](../../../core/services/meta_cognition_daemon.py#L82) |
| function | `_gather_state` | `()` | Collect cognitive + emotional state for meta-observation input. | [src](../../../core/services/meta_cognition_daemon.py#L108) |
| function | `_call_meta_llm` | `(prompt)` | Call cheap lane (Groq/etc.) first, Ollama fallback. Timeout 15s. | [src](../../../core/services/meta_cognition_daemon.py#L148) |
| function | `_compute_meta_depth` | `(meta_obs, meta_meta_obs)` | Return 2 if meta_meta diverges >70% from meta_obs (Jaccard distance), else 1. | [src](../../../core/services/meta_cognition_daemon.py#L221) |

## `core/services/meta_learning_aggregator.py`
_Meta-læring aggregator — Phase 1 (AGI track #3)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_in_window` | `(ts_iso, since, until)` | Defensive: parse ts and check if it's within [since, until]. | [src](../../../core/services/meta_learning_aggregator.py#L18) |
| function | `_bucket_confidence` | `(c)` | — | [src](../../../core/services/meta_learning_aggregator.py#L31) |
| function | `_confidence_score` | `(value, *, default=…)` | Normalize numeric and world-model textual confidence to 0..1. | [src](../../../core/services/meta_learning_aggregator.py#L39) |
| function | `_prediction_id` | `(prediction)` | — | [src](../../../core/services/meta_learning_aggregator.py#L52) |
| function | `aggregate_world_model` | `(*, since, until)` | Aggregate world-model prediction activity in [since, until]. | [src](../../../core/services/meta_learning_aggregator.py#L60) |
| function | `_completion_seconds` | `(rec)` | Seconds between created_at and updated_at; None if either missing. | [src](../../../core/services/meta_learning_aggregator.py#L136) |
| function | `aggregate_plan_revision` | `(*, since, until)` | Aggregate plan-proposal activity in [since, until]. | [src](../../../core/services/meta_learning_aggregator.py#L150) |
| function | `aggregate_curiosity` | `(*, since, until)` | Aggregate curiosity-tool activity in [since, until]. | [src](../../../core/services/meta_learning_aggregator.py#L222) |
| function | `aggregate_skill_chain_phase2` | `(*, since, until)` | Aggregate skill_chain Phase 2 events in [since, until]. | [src](../../../core/services/meta_learning_aggregator.py#L282) |
| function | `aggregate_tool_invention` | `(*, since, until)` | Aggregate tool-invention activity in [since, until]. | [src](../../../core/services/meta_learning_aggregator.py#L361) |

## `core/services/meta_learning_hypotheses.py`
_Meta-læring Phase 2: hypothesis registration + sample tracking._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `ensure_schema` | `()` | Idempotently create hypothesis + sample tables. | [src](../../../core/services/meta_learning_hypotheses.py#L37) |
| function | `register_hypothesis` | `(*, memo_id, candidate_idx)` | Promote a memo's hypothesis_candidate at index `candidate_idx` to | [src](../../../core/services/meta_learning_hypotheses.py#L79) |
| function | `record_hypothesis_sample` | `(*, hypothesis_id, supports, note=…)` | Append a sample. If the hypothesis has reached sample_size_needed, | [src](../../../core/services/meta_learning_hypotheses.py#L124) |
| function | `list_active_hypotheses` | `(*, limit=…, include_source=…)` | — | [src](../../../core/services/meta_learning_hypotheses.py#L217) |
| function | `format_active_hypotheses_for_awareness` | `()` | Awareness section showing active hypotheses + progress. | [src](../../../core/services/meta_learning_hypotheses.py#L245) |
| function | `_safe_publish` | `(family_event, payload)` | — | [src](../../../core/services/meta_learning_hypotheses.py#L262) |

## `core/services/meta_learning_retrospective.py`
_Meta-læring retrospective generator — Phase 1 (AGI track #3)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `ensure_schema` | `()` | Idempotently create learning_memos table + index. | [src](../../../core/services/meta_learning_retrospective.py#L34) |
| function | `_strip_markdown_fence` | `(text)` | — | [src](../../../core/services/meta_learning_retrospective.py#L71) |
| function | `_build_retrospective_prompt` | `(*, period_start, period_end, aggregator_snapshot)` | Build the cheap-lane prompt for weekly retrospective memo. | [src](../../../core/services/meta_learning_retrospective.py#L79) |
| function | `_parse_memo_markdown` | `(text)` | Parse cheap-lane markdown output into narrative + hypothesis_candidates. | [src](../../../core/services/meta_learning_retrospective.py#L128) |
| function | `_persist_memo` | `(*, memo_id, ts, period_start, period_end, narrative, hypothesis_candidates, aggregator_snapshot, model_used)` | Insert a new memo row. Returns memo_id. | [src](../../../core/services/meta_learning_retrospective.py#L209) |
| function | `fetch_latest_unacknowledged_memo` | `()` | Return the most recent memo with acknowledged_at IS NULL, or None. | [src](../../../core/services/meta_learning_retrospective.py#L247) |
| function | `fetch_memo_by_id` | `(memo_id)` | — | [src](../../../core/services/meta_learning_retrospective.py#L266) |
| function | `list_recent_memos` | `(limit=…)` | — | [src](../../../core/services/meta_learning_retrospective.py#L282) |
| function | `acknowledge_memo` | `(memo_id)` | Mark memo as acknowledged. Returns True if a row was updated. | [src](../../../core/services/meta_learning_retrospective.py#L295) |
| function | `_meta_learning_enabled` | `()` | — | [src](../../../core/services/meta_learning_retrospective.py#L313) |
| function | `_safe_publish` | `(family_event, payload)` | — | [src](../../../core/services/meta_learning_retrospective.py#L320) |
| function | `generate_weekly_retrospective` | `(*, now)` | Generate a weekly retrospective memo for the 7 days ending at `now`. | [src](../../../core/services/meta_learning_retrospective.py#L328) |
| function | `_format_period_for_display` | `(period_start, period_end)` | Render period as 'YYYY-MM-DD to YYYY-MM-DD' for awareness display. | [src](../../../core/services/meta_learning_retrospective.py#L421) |
| function | `format_latest_unacknowledged_memo_for_awareness` | `()` | Render a short teaser for the most recent unacknowledged memo. | [src](../../../core/services/meta_learning_retrospective.py#L431) |

## `core/services/meta_reflection_daemon.py`
_Meta-reflection daemon — cross-signal pattern insight every 30 minutes._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `run_credit_assignment` | `(cross_snapshot)` | Public wrapper over the Lag-1 credit-assignment pass (:func:`_check_outcomes`). | [src](../../../core/services/meta_reflection_daemon.py#L30) |
| function | `tick_meta_reflection_daemon` | `(cross_snapshot, *, skip_event_gate=…, skip_credit=…)` | Generate cross-signal meta-insight if cadence allows. Also checks for | [src](../../../core/services/meta_reflection_daemon.py#L45) |
| function | `_check_outcomes` | `(cross_snapshot)` | Check for unreviewed model_tier and response_style decisions and score them. | [src](../../../core/services/meta_reflection_daemon.py#L104) |
| function | `_expire_decision` | `(decision_id, reason)` | Mark a stale pending decision as expired so it drops from the | [src](../../../core/services/meta_reflection_daemon.py#L190) |
| function | `_get_turns_after` | `(created_at, min_turns=…)` | Get subsequent chat turns after a decision timestamp (any session). | [src](../../../core/services/meta_reflection_daemon.py#L209) |
| function | `_get_next_user_message` | `(created_at)` | Get the first user message after a decision timestamp (any session). | [src](../../../core/services/meta_reflection_daemon.py#L245) |
| function | `_generate_meta_insight` | `(cross_snapshot)` | — | [src](../../../core/services/meta_reflection_daemon.py#L270) |
| function | `_store_meta_insight` | `(insight)` | — | [src](../../../core/services/meta_reflection_daemon.py#L304) |
| function | `get_latest_meta_insight` | `()` | — | [src](../../../core/services/meta_reflection_daemon.py#L336) |
| function | `build_meta_reflection_surface` | `()` | — | [src](../../../core/services/meta_reflection_daemon.py#L340) |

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
| function | `start_metacognition_tracker` | `()` | Start DB-polling listener. Idempotent. | [src](../../../core/services/metacognition_signal_tracker.py#L362) |
| function | `stop_metacognition_tracker` | `()` | — | [src](../../../core/services/metacognition_signal_tracker.py#L379) |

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

