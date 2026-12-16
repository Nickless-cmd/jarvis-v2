"""jarvis-ui diagnostics: empty fence, bare block, valid block, fail-open."""
from core.services.jarvis_ui_errors import fejl_i_flader


def test_no_jarvis_ui_returns_empty():
    assert fejl_i_flader("bare tekst uden blok") == []


def test_empty_text_returns_empty():
    assert fejl_i_flader("") == []


def test_empty_fenced_block_is_reported():
    fejl = fejl_i_flader("```jarvis-ui\n\n```")
    assert any("tom" in f for f in fejl)


def test_bare_block_without_fence_is_reported():
    fejl = fejl_i_flader('jarvis-ui {"type":"stats","items":[]}')
    assert any("uden ```-hegn" in f for f in fejl)


def test_bare_block_invalid_json_is_reported_as_parse_error():
    fejl = fejl_i_flader('jarvis-ui {"type":"stats","items":[]}')
    assert any("kan ikke parses" in f for f in fejl)


def test_valid_fenced_block_has_no_errors():
    fejl = fejl_i_flader('```jarvis-ui\n{"type":"stats","items":[{"label":"a","value":"1"}]}\n```')
    assert fejl == []


def test_fail_open_on_internal_error(monkeypatch):
    import core.services.jarvis_ui_guard as guard
    monkeypatch.setattr(guard, "_FENCE_BLOK", None)
    assert fejl_i_flader("```jarvis-ui\n{}\n```") == []
