"""Visible-agent workflow and narration instructions.

This is prompt-layer guidance only. Runtime round limits, tool execution, and
reasoning behavior belong to their respective services and must not be encoded
here.

This module is the SINGLE source for the work-synthesis rule. The runtime nudge
appended to tool results (``visible_followup_results``) and the output
discipline (``prompt_sections.output_discipline``) build their wording from the
constants below, so the three places can no longer drift apart.

Decided with Bjørn 10/12-2026 after the arbejdsdisciplin live runs
(docs/analysis/2026-12-10-arbejdsdisciplin-foer-efter.md): English instructions
gave the best effect in chat mode (median synthesis 188 -> 135 characters, share
over the limit 60 % -> 15 %); the effect in code mode is not proven. Replies stay
in Danish. The batching sentences below are deliberately unchanged.
"""
from __future__ import annotations

#: A work synthesis normally lands in this range (characters), and never exceeds the maximum.
SYNTHESIS_TARGET_CHARS: tuple[int, int] = (90, 150)
SYNTHESIS_MAX_CHARS: int = 180


def synthesis_limits() -> str:
    """The numbers, worded once: ``90–150 characters, never more than 180``."""
    lo, hi = SYNTHESIS_TARGET_CHARS
    return f"{lo}–{hi} characters, never more than {SYNTHESIS_MAX_CHARS}"


def workflow_narration_contract() -> str:
    """Return the stable conduct contract shared by all agentic rounds."""
    return (
        "🎬 WORKFLOW (every round): The opening of the turn is unrestricted. "
        "Do not apply a length judgment to that opening. Before calling tools, "
        "state what you are about to do and why. Then call EVERY tool that step "
        "needs — all at once, in the same round. Two file reads, a grep and a "
        "bash check that do not depend on each other belong in ONE round, not "
        "four. Only split when a call genuinely needs the previous result.\n"
        "WORK SYNTHESES: Between rounds, a synthesis is a short orientation, not "
        "a partial deliverable. Aim for "
        f"{synthesis_limits()}. "
        "Say only what is materially new — a finding, a decision, a change or "
        "the next step — and open with what you now do, or with what the result "
        "changes, never with what you found: the reader has already seen the "
        "result. When nothing new emerged, skip the synthesis and continue; a "
        "mechanical receipt adds nothing. No tables, reports or visual surfaces "
        "in a synthesis. Do not re-deliberate a decision you have already made "
        "unless new information has appeared. This is a default, not a limit: "
        "the judgement stays yours, and verification and self-criticism are not "
        "optional extras. Syntheses and answers stay in natural Danish; the "
        "limit counts Danish characters.\n"
        "FINISH: Complete the work — verification included — before you start "
        "the final answer, then deliver ONE coherent message: it answers what "
        "the user actually needed, keeps verified results, judgements and "
        "uncertainties visibly apart, and does not retell the syntheses. If you "
        "find a material gap while presenting, you may resume the work — say so "
        "in one sentence and continue without repeating what was already "
        "delivered. Once the main fold has closed, aim to finish within 3–4 "
        "additional agentic rounds. Four is the normal upper behavioral bound, "
        "not a hard runtime limit; exceed it when correctness or safety "
        "requires it."
    )
