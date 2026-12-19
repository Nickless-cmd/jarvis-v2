"""Discord markdown formatting and legacy preview helpers."""
from core.services import discord_text as dt


def test_table_row_requires_two_pipes():
    assert dt._is_table_row("| a | b |")
    assert not dt._is_table_row("| a")
    assert not dt._is_table_row("tekst | mere")


def test_table_separator_only_matches_gfm_separators():
    assert dt._is_table_separator("| --- | :--: |")
    assert not dt._is_table_separator("| a | b |")
    assert not dt._is_table_separator("---")


def test_gfm_table_is_wrapped_in_a_code_fence():
    text = "| a | b |\n| --- | --- |\n| 1 | 2 |"
    out = dt._wrap_tables_for_discord(text)
    assert out.startswith("```")
    assert out.endswith("```")
    assert "| 1 | 2 |" in out


def test_a_table_inside_an_existing_fence_is_left_alone():
    text = "```\n| a | b |\n| --- | --- |\n```"
    assert dt._wrap_tables_for_discord(text) == text


def test_text_without_pipes_is_untouched():
    assert dt._wrap_tables_for_discord("bare tekst") == "bare tekst"


def test_thematic_break_becomes_a_rule():
    assert dt._downgrade_unsupported_for_discord("a\n---\nb") == "a\n" + "─" * 30 + "\nb"


def test_deep_heading_is_capped_at_three_hashes():
    assert dt._downgrade_unsupported_for_discord("##### dyb") == "### dyb"


def test_fenced_content_is_not_downgraded():
    text = "```\n---\n##### dyb\n```"
    assert dt._downgrade_unsupported_for_discord(text) == text


def test_short_message_is_not_split():
    assert dt._split_message("kort", 100) == ["kort"]


def test_split_respects_the_limit():
    chunks = dt._split_message("\n".join("linje %d" % i for i in range(50)), 60)
    assert all(len(c) <= 60 for c in chunks)
    assert len(chunks) > 1


def test_split_closes_and_reopens_an_open_fence():
    text = "```\n" + "\n".join("kode %d" % i for i in range(20)) + "\n```"
    chunks = dt._split_message(text, 40)
    assert len(chunks) > 1
    assert chunks[0].endswith("```")
    assert chunks[1].startswith("```")


def test_a_single_long_line_is_hard_split():
    assert dt._split_message("x" * 25, 10) == ["x" * 10, "x" * 10, "x" * 5]


def test_extract_text_deltas_ignores_thinking_and_non_json():
    frames = [
        'event: content_block_delta\ndata: {"delta":{"type":"text_delta","text":"Hej"}}',
        'data: {"delta":{"type":"thinking_delta","thinking":"tank"}}',
        'data: ikke-json',
        'event: message_stop',
    ]
    assert dt._extract_text_deltas(frames) == "Hej"


def test_tail_window_keeps_the_end_of_a_long_text():
    text = "\n".join("linje %d" % i for i in range(200))
    out = dt._tail_window(text, 100)
    assert out.startswith("…\n")
    assert out.endswith("linje 199")
    assert len(out) <= 100


def test_tail_window_short_text_is_untouched():
    assert dt._tail_window("kort", 100) == "kort"


def test_tail_window_reopens_a_code_block():
    text = "```\n" + "\n".join("kode %d" % i for i in range(200))
    out = dt._tail_window(text, 120)
    assert out.startswith("…\n```\n")


def test_strip_fenced_removes_code_blocks():
    assert dt._strip_fenced("a\n```\nkode\n```\nb") == "a\nb"


def test_stream_preview_closes_an_open_bold_marker():
    assert dt._stabilize_stream_preview("**halv") == "**halv**"


def test_stream_preview_closes_an_open_code_block():
    assert dt._stabilize_stream_preview("```\nkode") == "```\nkode\n```"


def test_stream_preview_leaves_balanced_text_alone():
    assert dt._stabilize_stream_preview("**fed** og `kode`") == "**fed** og `kode`"
