"""Session-liste og søgning: uddrag og skjulte migrerede rækker."""
from core.services import chat_session_listing as lst


def test_make_snippet_centres_on_the_match():
    content = "a" * 100 + "NEEDLE" + "b" * 100
    snip = lst._make_snippet(content, "needle", width=30)
    assert "NEEDLE" in snip
    assert snip.startswith("…") and snip.endswith("…")


def test_make_snippet_without_query_is_a_prefix():
    assert lst._make_snippet("hej verden", "") == "hej verden"
    assert lst._make_snippet("x" * 50, "", width=10) == "x" * 10


def test_make_snippet_flattens_newlines():
    assert "\n" not in lst._make_snippet("a\nb", "")


def test_make_snippet_missing_match_falls_back_to_prefix():
    assert lst._make_snippet("hej verden", "findesikke") == "hej verden"


def test_search_with_blank_query_returns_nothing():
    assert lst.search_chat_sessions("   ") == []


def test_without_migrated_autonomous_sessions_drops_hidden_ids(monkeypatch):
    monkeypatch.setattr("core.runtime.db_routines.hidden_migrated_source_ids",
                        lambda source_kind, source_ids: ("s2",))
    rows = [{"session_id": "s1"}, {"session_id": "s2"}, {"session_id": "s3"}]
    assert [r["session_id"] for r in lst._without_migrated_autonomous_sessions(rows)] == ["s1", "s3"]
