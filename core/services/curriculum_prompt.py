"""Bounded prompt projection of the generated learning curriculum."""

from __future__ import annotations

from core.services.self_experiments import (
    UKENDT_FEJL_DOMAENE,
    generate_learning_curriculum,
)
from core.services.text_clip import clip_text


def build_learning_curriculum_prompt_section(*, limit: int = 3) -> str | None:
    """Render classified curriculum items for the visible prompt.

    The curriculum generator remains the source of truth. Unknown mistake
    domains stay excluded instead of turning arbitrary text into guidance.
    """
    plan = generate_learning_curriculum()
    items = list(plan.get("curriculum") or [])
    classified = [
        item
        for item in items
        if str(item.get("domain") or "").strip() not in ("", UKENDT_FEJL_DOMAENE)
    ]
    if not classified:
        return None

    lines: list[str] = []
    for item in classified[: max(1, limit)]:
        domain = str(item.get("domain") or "").strip()
        guidance = str(item.get("suggestion") or item.get("focus") or "").strip()
        if guidance:
            lines.append(f"{domain}: {clip_text(guidance, limit=180)}")
    if not lines:
        return None
    return "[LEARNING CURRICULUM] " + " | ".join(lines)
