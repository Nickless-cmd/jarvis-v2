"""Critical/ordinary partition of the heartbeat self-knowledge block.

The partition is what lets critical runtime truths bypass the ordinary
self_knowledge cap: without it, a critical entry would be truncated together
with everything else in that section.
"""
from __future__ import annotations

from core.services import prompt_heartbeat_self_knowledge as module


def test_none_and_blank_yield_no_critical_part() -> None:
    assert module.partition_heartbeat_self_knowledge_section(None) == (None, None)
    assert module.partition_heartbeat_self_knowledge_section("   ") == (None, None)


def test_text_without_critical_heading_is_entirely_ordinary() -> None:
    critical, ordinary = module.partition_heartbeat_self_knowledge_section(
        "plain runtime truth"
    )
    assert critical is None
    assert ordinary == "plain runtime truth"


def test_critical_prefix_is_split_from_the_ordinary_tail() -> None:
    critical_line = f"{module._CRITICAL_HEADING}\npresset-lige-nu: hold igen"
    ordinary_line = f"{module._FOREGROUND_HEADING}\nconfidence: 0.6"
    section = f"{critical_line}\n{ordinary_line}"

    critical, ordinary = module.partition_heartbeat_self_knowledge_section(section)

    assert critical == critical_line
    assert ordinary == ordinary_line


def test_critical_block_without_foreground_or_background_is_kept_whole() -> None:
    section = f"{module._CRITICAL_HEADING}\nkun critical"

    critical, ordinary = module.partition_heartbeat_self_knowledge_section(section)

    assert critical == section
    assert ordinary is None
