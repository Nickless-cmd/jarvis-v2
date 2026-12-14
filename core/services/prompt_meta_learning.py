"""Chat projection of explicitly classified, actionable behavior hypotheses."""
from __future__ import annotations

from typing import Callable


def actionable_hypotheses() -> str:
    """Use memo provenance; unclassified history remains available in legacy views.

    Inspect at most the latest 100 active records and render at most three.
    Classification is descriptive model output, never authority or a mandate.
    No inference, state writes or reclassification occur during prompt assembly.
    """
    from core.services.meta_learning_hypotheses import list_active_hypotheses
    from core.services.meta_learning_retrospective import fetch_memo_by_id

    lines, memos = [], {}
    for row in list_active_hypotheses(limit=100, include_source=True):
        memo_id = row['source_memo_id']
        if memo_id not in memos:
            memos[memo_id] = fetch_memo_by_id(memo_id) or {}
        candidates = memos[memo_id].get('hypothesis_candidates') or []
        if not isinstance(candidates, list):
            continue
        idx = row['candidate_idx']
        if not isinstance(idx, int) or idx < 0 or idx >= len(candidates):
            continue
        candidate = candidates[idx]
        if not isinstance(candidate, dict) or candidate.get('subject') != 'jarvis_behavior':
            continue
        # A changed memo cannot silently relabel a previously registered hypothesis.
        observation = str(candidate.get('observation') or '')
        statement = str(candidate.get('statement') or '')
        correction = str(candidate.get('correction') or '').strip()
        if (not observation.strip() or not correction
                or observation[:600] != row['observation']
                or statement[:300] != row['statement']):
            continue
        action = ' '.join(correction.split())
        observed = ' '.join(observation.split())
        lines.append(f"  {row['hypothesis_id']}: observeret: {observed[:120]}; "
                     f"mulig rettelse: {action[:120]}")
        if len(lines) == 3:
            break
    return ('Adfærdshypoteser (ikke bekræftede regler):\n' + '\n'.join(lines)) if lines else ''


def append_meta_learning(*, mode: str, add: Callable, on_error: Callable) -> None:
    """Extracted awareness call; other modes and switches retain the original producer."""
    try:
        from core.services.prompt_chat_slim import use_slim_block
        from core.services.meta_learning_hypotheses import format_active_hypotheses_for_awareness
        text = (actionable_hypotheses() if use_slim_block('meta_learning', mode=mode)
                else format_active_hypotheses_for_awareness())
        add(41, 'active hypotheses (meta-learning)', text or None)
    except Exception as exc:
        on_error('active hypotheses (meta-learning)', exc)
