"""Start only approved current-turn reads, before the existing Matrix wait when possible."""
from __future__ import annotations

import os

from core.services import prompt_assembly_runtime as runtime


def start(*, submit, resolve, relevance_future, fallback, select_memory, recall,
          workspace_dir, compact, user_message, session_id, support):
    """Use one relevance result and one future per selected producer."""
    relevance = resolve(relevance_future, "relevance", default=fallback(mode="visible_chat"))
    selected, bundle = runtime.submit_memory_reads(
        submit, relevance=relevance, select_memory=select_memory, recall=recall,
        workspace_dir=workspace_dir, compact=compact, user_message=user_message,
        session_id=session_id,
    )
    return relevance, selected, bundle, support(relevance)


def can_overlap(matrix, relevance, decision, session_id, message):
    """Avoid competing with an embedding or starting work without a current binding."""
    if (os.getenv("JARVIS_MATRIX_OVERLAP_READS") == "0" or matrix is None or matrix.done()
            or not relevance.done() or relevance.cancelled() or relevance.exception() is not None
            or (decision is not None and not decision.done())):
        return False
    from core.services.prompt_sections import central_prompt_recall as central

    return central.ready_for_memory_reads(session_id, message)
