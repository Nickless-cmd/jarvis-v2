"""Recovery and final observation of empty post-tool completions."""


def real_answer(text: str) -> str:
    """Strip protocol placeholders before assessing a visible answer."""
    text = str(text or "").strip()
    return "" if text in ("[tool calls only]", "[Completed]", "[tool calls only].") else text


def record_empty_completion(run, exchanges, rounds: int) -> str:
    """Observe the exhausted run and choose its existing user-facing fallback."""
    tools_count = sum(len(getattr(ex, "tool_calls", None) or []) for ex in exchanges)
    try:
        from core.services import followup_observer as _fu_obs
        _fu_obs.note_empty_completion(
            run.run_id, provider=run.provider, model=run.model,
            rounds=rounds,
            tools_executed=tools_count,
            session_id=run.session_id or "", path="agentic_block")
    except Exception:  # Telemetry cannot suppress the visible fallback.
        pass
    # KORRELATION: loop-lag ved cutoff (samme spørgsmål — sultning?).
    try:
        from core.services.central_loop_lag import recent_peak_ms as _lag_ag
        from core.services.central_core import central as _c_ag
        _c_ag().observe({
            "cluster": "stream", "nerve": "cutoff_at_loop_lag",
            "run_id": str(run.run_id or ""), "provider": str(run.provider or ""),
            "model": str(run.model or ""), "path": "agentic_block",
            "loop_lag_peak_ms": round(_lag_ag(10.0), 1),
        })
    except Exception:  # Telemetry cannot suppress the visible fallback.
        pass
    if tools_count:
        return ("Jeg kørte værktøjerne, men nåede ikke at formulere et "
                "færdigt svar. Sig til, så fortsætter jeg derfra.")
    return "Jeg fik ikke formuleret et svar den gang — spørg mig gerne igen."


def empty_completion_fallback(run, exchanges, rounds: int, *, pending_ask, answer: str, status: str) -> str:
    """Observe exhausted work and reserve the note for an empty interactive delivery."""
    if pending_ask or answer or status != "completed":
        return ""
    note = record_empty_completion(run, exchanges, rounds)
    return "" if run.autonomous else note


def empty_reply_nudge(*, text: str, after_tools: bool, already_tried: bool,
                      last_round: bool, pending: bool, finish_reason: str) -> str:
    """One model opportunity, never a tool replay or extension of the run budget."""
    if (already_tried or last_round or pending or not after_tools or real_answer(text)
            or finish_reason not in ("", "stop", "end_turn")):
        return ""
    return (
        "Din sidste runde gav intet svar. Brug de resultater, du allerede har. "
        "Giv brugeren et konkret svar nu, eller forklar, hvad der mangler. "
        "Gentag ikke udførte handlinger. Hvis et opslag var tomt, kan du prøve en anden kilde."
    )
