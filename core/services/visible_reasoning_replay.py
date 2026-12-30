"""Thinking mode and same-turn replay for the visible stream."""
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from core.services.visible_runs import VisibleRun


def _thinking_for_round(run: "VisibleRun", exchanges: list | None) -> str:
    """Tænknings-tilstand for en agentisk FØLGE-runde.

    2026-09-05: `resolve_thinking_mode` klassificerer på brugerens besked alene.
    Det var harmløst indtil 4/9, hvor tilstanden faktisk begyndte at nå DeepSeek
    — før da tænkte modellen på hver tur uanset hvad. Nu betyder «fast» reelt
    ingen tænkning, og et «1» der vælger mellem to muligheder klassificeres som
    samtale. Bjørns session 5/9 kl. 06:05 lavede 11 runders filkirurgi på en
    protected identitets-fil med nul ræsonnering.

    En tur der har kaldt værktøjer ER arbejde, uanset hvordan beskeden lød.
    Derfor: opgradér «fast» → «think» fra det øjeblik turen har brugt et
    værktøj — men KUN når tilstanden var et gæt. Vælger Bjørn selv ⚡ Fast,
    står det ved magt hele turen.
    """
    mode = str(getattr(run, "thinking_mode", "think") or "think").strip().lower()
    if mode != "fast" or not getattr(run, "thinking_adaptive", False):
        return mode
    for exchange in exchanges or []:
        if getattr(exchange, "tool_calls", None):
            return "think"
    return mode


def direct_trace(run, result, answer):
    """The direct branch has no ToolExchange. Bind only the returned answer."""
    from core.services.deepseek_modelnavne import kanoniser_model
    from core.services.reasoning_continuity import is_placeholder

    if run.provider != "deepseek" or not run.model or not answer:
        return ""
    if str(getattr(result, "text", "") or "").strip() != answer.strip():
        return ""
    observed = getattr(result, "observed_model", "")
    if observed and kanoniser_model(run.provider, observed) != kanoniser_model(run.provider, run.model):
        return ""
    text = str(getattr(result, "reasoning_content", "") or "")
    if not text.strip() or is_placeholder(text.strip()) or text.strip() == answer.strip():
        return ""
    return text


def report_gaps(log, provider, model, number, base, merged, report):
    """No payload edits. An empty field alone cannot establish loss in transit."""
    missing = set(report.lost_turns)
    history = sum(i < len(base) for i in missing)
    ack = sum(
        0 < i < min(len(base), 3)
        and base[i].get("content") == "Forstået."
        and base[i-1].get("role") == "user"
        and str(base[i-1].get("content", "")).startswith("[Komprimeret historik fra tidligere i samtalen:\n")
        for i in missing
    )
    tools = sum(i >= len(base) and bool(merged[i].get("tool_calls")) for i in missing)
    log.warning(
        "reasoning-replay provider=%s model=%s round=%d history_missing=%d compact_ack=%d "
        "exchange_missing=%d other_missing=%d preserved=%d translated=%d conflicts=%d",
        provider, model, number, history - ack, ack, tools, len(missing) - history - tools,
        report.preserved, report.translated, len(report.conflicts),
    )
