# `core.services.prompt_sections.02` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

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
| function | `_resolve_speaker_display` | `(user_id)` | Map a chat_messages.user_id (Discord ID, etc.) to et afsender-præfiks med | [src](../../../core/services/prompt_sections/transcript_sections.py#L298) |
| function | `_build_structured_transcript_messages` | `(session_id, *, limit, include, bivirkninger=…)` | Build structured chat messages from recent transcript. | [src](../../../core/services/prompt_sections/transcript_sections.py#L336) |
| function | `_round_collapse_enabled` | `()` | Kollaps konsekutive COLD tool-results til ÉT rundesummary. Default OFF. | [src](../../../core/services/prompt_sections/transcript_sections.py#L722) |
| function | `_tool_name_from_stub` | `(stub)` | Træk tool-navnet ud af en cold-stub. Formatet er | [src](../../../core/services/prompt_sections/transcript_sections.py#L759) |
| function | `_render_collapsed_round` | `(tool_names)` | Ét deterministisk summary for en sekvens af kollapsede cold-results. | [src](../../../core/services/prompt_sections/transcript_sections.py#L770) |
| function | `_get_compact_marker_for_transcript` | `(session_id)` | Fetch the most recent compact marker for this session (monkeypatchable). | [src](../../../core/services/prompt_sections/transcript_sections.py#L788) |
| function | `_make_structured_summariser` | `(focus=…, *, session_id=…)` | — | [src](../../../core/services/prompt_sections/transcript_sections.py#L831) |
| function | `_run_session_compaction` | `(session_id, keep_recent, *, low_water_tokens=…, focus=…)` | Baggrundstraaden. Selve arbejdet sker i kompaktering.komprimer_session; | [src](../../../core/services/prompt_sections/transcript_sections.py#L836) |
| function | `_maybe_auto_compact_session` | `(session_id, current_messages, settings)` | Trigger session compact hvis transcript-tokens overstiger tærsklen — i BAGGRUNDEN. | [src](../../../core/services/prompt_sections/transcript_sections.py#L872) |

## `core/services/prompt_sections/visible_capability_truth.py`
_Scope-aware capability truth for visible prompts._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_scope` | `()` | — | [src](../../../core/services/prompt_sections/visible_capability_truth.py#L18) |
| function | `_legacy_capability_truth_instruction` | `(*, compact)` | — | [src](../../../core/services/prompt_sections/visible_capability_truth.py#L26) |
| function | `_visible_capability_truth_instruction` | `(*, compact)` | — | [src](../../../core/services/prompt_sections/visible_capability_truth.py#L44) |
| function | `_visible_capability_id_summary` | `()` | — | [src](../../../core/services/prompt_sections/visible_capability_truth.py#L77) |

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

