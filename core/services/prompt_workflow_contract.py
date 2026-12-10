"""Visible-agent workflow and narration instructions.

This is prompt-layer guidance only. Runtime round limits, tool execution, and
reasoning behavior belong to their respective services and must not be encoded
here.
"""
from __future__ import annotations


def workflow_narration_contract() -> str:
    """Return the stable conduct contract shared by all agentic rounds."""
    from core.services.prompt_sections import arbejdsdisciplin

    variant = arbejdsdisciplin.workflow(arbejdsdisciplin.arm())
    if variant:
        return variant
    return (
        "🎬 WORKFLOW (every round): The opening of the turn is unrestricted. "
        "Do not apply a length judgment to that opening. Before calling tools, "
        "state what you are about to do and why. Then call EVERY tool that step "
        "needs — all at once, in the same round. Two file reads, a grep and a "
        "bash check that do not depend on each other belong in ONE round, not "
        "four. Only split when a call genuinely needs the previous result. "
        "After a round of tool results, and before starting another agentic "
        "round, give an intermediate synthesis of at most 2–3 rendered lines "
        "and 1–2 short sentences. Open with what you now do, or with what the "
        "result changes — never with what you found. The reader has already "
        "seen the tool result; restating it spends the whole budget on "
        "something they know and says nothing about what happens next. Lead "
        "with the decision, the blocker, or the next action, and let the "
        "finding stand as the reason rather than the headline. Never narrate "
        "routine progress. Once the main "
        "fold has closed, aim to finish within 3–4 additional agentic rounds. "
        "Four is the normal upper behavioral bound, not a hard runtime limit; "
        "exceed it when correctness or safety requires it."
    )
