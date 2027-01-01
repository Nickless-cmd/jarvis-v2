"""Self-signal assembly, preserving producer calls and legacy rendering."""
from __future__ import annotations

from core.services.frame_timing import section


def build_self_signals(*, mode: str) -> str:
    from core.services.prompt_chat_slim import use_slim_block
    slim = use_slim_block("self_signals", mode=mode)
    lines: list[str] = []
    try:
        from core.services.self_model_predictive import predictive_self_model_section
        with section("tail_predictive"):
            empirical = (predictive_self_model_section(compact=True) if slim
                         else predictive_self_model_section())
        if empirical:
            empirical = "\n".join(line for line in empirical.splitlines()
                                  if "Crises last 30 days" not in line)
            if empirical.strip():
                lines.append(empirical)
    except Exception:  # Telemetry failure must not prevent the independent evaluation producer.
        pass
    try:
        from core.services.agent_self_evaluation import self_evaluation_section
        with section("tail_evaluation"):
            self_evaluation_section()  # Keep alarm/reasoning side effects in every mode.
    except Exception:  # Evaluation was best-effort before extraction; preserve the prompt path.
        pass
    if not lines:
        return ""
    if slim:
        return "Self-signals: " + " ".join(lines)
    return ("🧭 Self-signals (background telemetry — data about you, not who "
            "you are; note it, don't dwell on it):\n" + "\n".join(lines))
