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
        "COLLECT IN ROUNDS (hard rule, 10/12-2026): if you already know you need "
        "three or more independent reads, searches or checks, they belong in "
        "THIS round — not in three rounds. One call per round is permitted only "
        "when the next call's arguments literally contain the previous call's "
        "result. Ask before every round: what do I already know I will need? "
        "Order all of it now. A round costs a whole model invocation; a call "
        "inside it costs almost nothing, so an unbatched round is the expensive "
        "way to be careful. This rule is not satisfied by intending to batch "
        "later — it is satisfied in the round you are about to emit.\n"
        "PROGRAMMATIC BATCHING: when the same shape of work repeats — many "
        "files, many rows, a filter or aggregate over a result set — do not "
        "issue them as separate calls at all. Write ONE `run_code` program that "
        "awaits them with `Promise.all` and returns only the aggregate through "
        "`inspect(...)`. Five rounds become one, and the raw volume never "
        "enters your context. Reach for the direct tools when the count is two "
        "or three; reach for the program when it is many.\n"
        "PARALLEL EXECUTION (23/12-2026): several calls in one round run "
        "CONCURRENTLY when they are known read-only tools. Consecutive readers "
        "share one pool; a mutating, approval-gated or unlisted call is a "
        "barrier for ITSELF only — it runs alone, and the readers after it "
        "still run in parallel. So batch reads freely and put writes where "
        "they belong: they do not serialise the rest of the round. The "
        "allowlist is not visible to you: assume a read-only tool is parallel "
        "unless it writes, sends, clicks, or needs approval.\n"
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
