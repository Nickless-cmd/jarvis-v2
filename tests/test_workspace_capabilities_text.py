"""Bounded text formatting for workspace capability results."""
from core.tools import workspace_capabilities_text as wct
from core.tools.workspace_capabilities_const import (
    MAX_EXEC_OUTPUT_CHARS, MAX_FILE_OUTPUT_CHARS, MAX_MATCH_EXCERPT_CHARS, MAX_SEARCH_MATCHES,
)


def test_read_bounded_text_truncates_long_files(tmp_path):
    p = tmp_path / "f.txt"
    p.write_text("x" * (MAX_FILE_OUTPUT_CHARS + 100), encoding="utf-8")
    out = wct._read_bounded_text(p)
    assert len(out) <= MAX_FILE_OUTPUT_CHARS
    assert out.endswith("…")


def test_read_bounded_text_keeps_short_files(tmp_path):
    p = tmp_path / "f.txt"
    p.write_text("kort", encoding="utf-8")
    assert wct._read_bounded_text(p) == "kort"


def test_bounded_exec_output_joins_stdout_and_stderr():
    assert wct._bounded_exec_output(stdout="", stderr="") == "[no output]"
    out = wct._bounded_exec_output(stdout="  hej  ", stderr="fejl")
    assert "hej" in out and "[stderr]" in out and "fejl" in out


def test_bounded_exec_output_truncates():
    out = wct._bounded_exec_output(stdout="y" * (MAX_EXEC_OUTPUT_CHARS + 50), stderr="")
    assert len(out) <= MAX_EXEC_OUTPUT_CHARS
    assert out.endswith("…")


def test_bounded_excerpt_collapses_whitespace_and_truncates():
    assert wct._bounded_excerpt("  a   b \n c ") == "a b c"
    out = wct._bounded_excerpt("z" * (MAX_MATCH_EXCERPT_CHARS + 10))
    assert len(out) == MAX_MATCH_EXCERPT_CHARS
    assert out.endswith("…")


def test_search_file_matches_finds_case_insensitive_lines(tmp_path):
    p = tmp_path / "f.txt"
    p.write_text("linje en\nLINJE to\nnoget andet\n", encoding="utf-8")
    hits = wct._search_file_matches(p, "linje")
    assert [h["line"] for h in hits] == [1, 2]


def test_search_file_matches_caps_at_max(tmp_path):
    p = tmp_path / "f.txt"
    p.write_text("\n".join("hit" for _ in range(MAX_SEARCH_MATCHES + 20)), encoding="utf-8")
    hits = wct._search_file_matches(p, "hit")
    assert len(hits) == MAX_SEARCH_MATCHES
