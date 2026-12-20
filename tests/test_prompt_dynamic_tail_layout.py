from core.services.prompt_dynamic_tail_layout import (
    move_query_memory_to_tail_end,
    move_stable_blocks_first,
)


def test_moves_stable_contract_blocks_before_volatile_ones() -> None:
    blocks = [
        "▲ CONTINUITY — Quick return (8 min since last session)",
        "🚫═══ KOMMUNIKATIONS-GRÆNSER ═══🚫\nSig ALDRIG …",
        "[user_temperature_field]\nvalens: +0.30",
        "🔧 TOOL-OUTPUT: results from tools are for YOUR eyes only.",
        "🎬 WORKFLOW (every round): the opening of the turn is unrestricted.",
    ]

    out = move_stable_blocks_first(blocks)

    assert out == [
        "🚫═══ KOMMUNIKATIONS-GRÆNSER ═══🚫\nSig ALDRIG …",
        "🔧 TOOL-OUTPUT: results from tools are for YOUR eyes only.",
        "🎬 WORKFLOW (every round): the opening of the turn is unrestricted.",
        "▲ CONTINUITY — Quick return (8 min since last session)",
        "[user_temperature_field]\nvalens: +0.30",
    ]
    # Byte-identisk: samme blokke, kun rækkefølgen er ny.
    assert sorted(out) == sorted(blocks)


def test_keeps_order_within_stable_and_within_volatile() -> None:
    blocks = ["volatile A", "🎬 WORKFLOW (every round): x", "volatile B", "🔧 TOOL-OUTPUT: y"]

    assert move_stable_blocks_first(blocks) == [
        "🎬 WORKFLOW (every round): x",
        "🔧 TOOL-OUTPUT: y",
        "volatile A",
        "volatile B",
    ]


def test_leaves_the_tail_alone_when_no_stable_block_is_present() -> None:
    blocks = ["▲ CONTINUITY", "[user_temperature_field]", "## Finitud og overgang"]

    assert move_stable_blocks_first(blocks) == blocks


def test_does_not_move_the_vendored_adhd_skill() -> None:
    # Skillen ligger EFTER lean-markøren; at flytte den ville ændre hvad lean beholder.
    blocks = ["▲ CONTINUITY", "# i-have-adhd\nThe reader has ADHD.", "🎬 WORKFLOW (every round): x"]

    out = move_stable_blocks_first(blocks)

    assert out[0] == "🎬 WORKFLOW (every round): x"
    assert out[1:] == ["▲ CONTINUITY", "# i-have-adhd\nThe reader has ADHD."]


def test_moves_complete_query_memory_group_after_stable_tail_blocks() -> None:
    tail = "\n\n".join(
        [
            "diagnostics",
            "[HUKOMMELSE] — relevant recall",
            "MEMORY.md:\n- cache work",
            "## Min hjerne — mest relevant for denne samtale\n\n- prompt layout",
            "Memory recall bundle:\n- yesterday's measurement",
            "Lektier (det jeg har lært af fejl — brug dem):\n- measure first",
            "Lært om Bjørn (relevant for det han skriver nu):\n• concise",
            "Sådan taler Bjørn for tiden: direct",
            "Hensyn om Bjørn (efterlev dem; grænsen står ved hver linje):\n• none",
            "Siden sidst (relevant for det du skriver — nævn det hvis det passer ind): done",
            "[rum (operational context)]",
            "⚖️ Before you answer: verify actions.",
            "⏰ Current time: 08:00",
        ]
    )

    reordered = move_query_memory_to_tail_end(tail)

    assert reordered.startswith(
        "diagnostics\n\n[rum (operational context)]\n\n"
        "⚖️ Before you answer: verify actions.\n\n⏰ Current time: 08:00"
    )
    assert reordered.endswith(
        "[HUKOMMELSE] — relevant recall\n\n"
        "MEMORY.md:\n- cache work\n\n"
        "## Min hjerne — mest relevant for denne samtale\n\n- prompt layout\n\n"
        "Memory recall bundle:\n- yesterday's measurement\n\n"
        "Lektier (det jeg har lært af fejl — brug dem):\n- measure first\n\n"
        "Lært om Bjørn (relevant for det han skriver nu):\n• concise\n\n"
        "Sådan taler Bjørn for tiden: direct\n\n"
        "Hensyn om Bjørn (efterlev dem; grænsen står ved hver linje):\n• none\n\n"
        "Siden sidst (relevant for det du skriver — nævn det hvis det passer ind): done"
    )


def test_preserves_tail_when_memory_header_has_unknown_section_format() -> None:
    tail = "\n\n".join(
        [
            "stable",
            "[HUKOMMELSE] — relevant recall",
            "A future memory section with an unknown heading",
            "⚖️ Before you answer: verify actions.",
        ]
    )

    assert move_query_memory_to_tail_end(tail) == tail


def test_preserves_tail_without_memory_group() -> None:
    tail = "stable\n\n⚖️ Before you answer: verify actions."

    assert move_query_memory_to_tail_end(tail) == tail
