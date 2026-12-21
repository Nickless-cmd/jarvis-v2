"""One read-only operational inbox projection at the dynamic prompt boundary."""
from __future__ import annotations


def add_inbox_attention(add, on_error):
    try:
        from core.services.inbox_prompt_section import inbox_prompt_section
        add(0, "indbakke", inbox_prompt_section())
    except Exception as exc:
        on_error("indbakke", exc)
