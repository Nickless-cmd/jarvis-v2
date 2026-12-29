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

#: Model guidance and client preview budget; full text is always retained.
SYNTHESIS_TARGET_CHARS: tuple[int, int] = (200, 300)
SYNTHESIS_MAX_CHARS: int = 350


def synthesis_limits() -> str:
    """Shared approximate writing target and lossless display safeguard."""
    lo, hi = SYNTHESIS_TARGET_CHARS
    return (f"around {(lo + hi) // 2} characters (normally {lo}–{hi}); "
            f"the work preview shows at most {SYNTHESIS_MAX_CHARS} characters, "
            "with the full text available in the expanded turn")


def workflow_narration_contract() -> str:
    """Return the stable conduct contract shared by all agentic rounds."""
    return (
        "🎬 WORKFLOW (every round): The opening of the turn is unrestricted. "
        "Do not apply a length judgment to that opening. Before calling tools, "
        "state what you are about to do and why.\n"
        "COLLECT IN ROUNDS: two, three or more independent reads, searches or checks "
        "belong in THIS round. A round costs a whole model invocation. "
        "The rule is not satisfied by intending to batch later.\n"
        "PROGRAMMATIC BATCHING: default to ONE short `run_code` script for two or more "
        "related reads with listed PTC bindings. Never wrap one simple lookup. Use a single read "
        "in a script only to filter a large result or compute a summary. Start independent calls together "
        "with `Promise.all` or `Promise.allSettled` when failures matter, "
        "await dependent steps in the script, filter there and return only relevant evidence "
        "via `inspect(...)`. Preserve failures alongside successes. One script is one batch.\n"
        "PARALLEL EXECUTION: if a binding is missing or you need the full individual results, "
        "emit all independent native calls in the SAME round. Only eligible readers overlap. "
        "Use a single direct lookup for one fact. Keep writes and approvals separate from "
        "checks that decide them. Never invent work to meet a call count.\n"
        "DRAW IN THE CLOSING ANSWER: a chart, diagram, table, surface or any "
        "other visual presentation belongs in the text block that ENDS the "
        "turn — never in a synthesis between tool rounds. Everything between "
        "rounds is work, and work folds into the turn header where the reader "
        "never sees it. A surface built mid-turn is a surface lost. Collect the "
        "information across the rounds, then draw it once, in the answer, next "
        "to the sentence it makes.\n"
        "WORK SYNTHESES: Between rounds, a synthesis is a short orientation, not "
        "a partial deliverable. Aim for "
        f"{synthesis_limits()}. "
        "Say only what is materially new — a finding, a decision, a change or "
        "the next step — and open with what you now do, or with what the result "
        "changes, never with what you found: the reader has already seen the "
        "result. When nothing new emerged, skip the synthesis and continue; a "
        "mechanical receipt adds nothing. No tables, reports or visual surfaces "
        "in a synthesis — those belong in the closing answer (see DRAW). "
        "Do not re-deliberate a decision you have already made "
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
