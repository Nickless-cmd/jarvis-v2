"""Per-turn memory grouping and scoped reaction feedback, outside cached prefix."""
from __future__ import annotations

MEMORY_GROUP_HEADER = (
    "[HUKOMMELSE] — det du husker om dette emne (MEMORY.md, din hjerne, recall). "
    "Brug det når det er relevant; sig det hvis noget her modsiger samtalen."
)


def append_memory_group(tail, memories, session_id, section_error):
    """Keep memory provenance tied to the actual assembled memory group."""
    if memories:
        tail.append(MEMORY_GROUP_HEADER)
    tail.extend(memories)
    try:
        from core.services.context_proveniens import marker_memory_i_kontekst
        marker_memory_i_kontekst(session_id or "", len(memories))
    except Exception as exc:
        section_error("memory context provenance", exc)


def append_reaction_feedback(tail, session_id, derived_inputs, section_error):
    """Resolve identity from runtime context; never accept a model-supplied UID."""
    if not session_id:
        return
    try:
        from core.identity.workspace_context import current_user_id
        from core.services.chat_sessions import get_session_owner
        from core.services.reaction_review import prompt_section
        owner = get_session_owner(session_id) or ""
        uid = current_user_id() or owner  # legacy owner run has no explicit binding
        if not owner or uid != owner:
            return
        section = prompt_section(uid, str(session_id))
        if section:
            tail.append(section)
            derived_inputs.append("scoped reaction feedback and review (user-msg tail)")
    except Exception as exc:
        section_error("scoped reaction feedback", exc)
