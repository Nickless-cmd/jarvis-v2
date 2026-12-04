# `core.services.prompt_sections.02` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `core/services/prompt_sections/visible_capability_truth.py`
_Scope-aware capability truth for visible prompts._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_scope` | `()` | — | [src](../../../core/services/prompt_sections/visible_capability_truth.py#L18) |
| function | `_legacy_capability_truth_instruction` | `(*, compact)` | — | [src](../../../core/services/prompt_sections/visible_capability_truth.py#L26) |
| function | `_visible_capability_truth_instruction` | `(*, compact)` | — | [src](../../../core/services/prompt_sections/visible_capability_truth.py#L47) |
| function | `_visible_capability_id_summary` | `()` | — | [src](../../../core/services/prompt_sections/visible_capability_truth.py#L79) |

## `core/services/prompt_sections/workspace_files.py`
_Workspace file section helpers — udskilt fra prompt_contract.py (Boy Scout)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_effective_size` | `(path)` | Byte-størrelse af workspace-fil, encryption-aware. | [src](../../../core/services/prompt_sections/workspace_files.py#L31) |
| function | `_resolve_with_shared_fallback` | `(path)` | Brug kun shared/ som fallback for ejerens stub-tynde identitetsfil. | [src](../../../core/services/prompt_sections/workspace_files.py#L49) |
| function | `_development_section_text` | `(text)` | Body of a `## Udvikling` section, or "" when absent. | [src](../../../core/services/prompt_sections/workspace_files.py#L90) |
| function | `_core_section_text` | `(text)` | Body of a `## Kerne` (or `## Core`) section, or "" when absent. | [src](../../../core/services/prompt_sections/workspace_files.py#L110) |
| function | `_workspace_file_section` | `(path, *, label, max_lines, max_chars)` | — | [src](../../../core/services/prompt_sections/workspace_files.py#L130) |
| function | `_workspace_guidance_section` | `(path, *, label, max_lines, max_chars)` | — | [src](../../../core/services/prompt_sections/workspace_files.py#L187) |
| function | `_ws_exists` | `(path)` | Eksistens-tjek encryption-aware (.enc tæller for member-filer). | [src](../../../core/services/prompt_sections/workspace_files.py#L203) |
| function | `_workspace_optional_file_section` | `(path, *, fallback_path, label, max_lines, max_chars)` | — | [src](../../../core/services/prompt_sections/workspace_files.py#L211) |

