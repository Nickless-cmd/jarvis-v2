from __future__ import annotations

from unittest.mock import patch

from core.services.prompt_sections.visible_capability_truth import (
    _visible_capability_id_summary,
    _visible_capability_truth_instruction,
)


def test_capability_truth_is_scoped_to_chat_or_code(monkeypatch):
    monkeypatch.setenv("JARVIS_PROMPT_MODE_LAYOUT_V2", "1")

    with patch("core.tools.tool_scoping.current_tool_scope", return_value="chat"):
        chat = _visible_capability_truth_instruction(compact=False) or ""
        chat_ids = _visible_capability_id_summary() or ""
    with patch("core.tools.tool_scoping.current_tool_scope", return_value="code"):
        code = _visible_capability_truth_instruction(compact=False) or ""
        code_ids = _visible_capability_id_summary() or ""

    # Saetningen er siden B+ afledt af det faktiske Chat-katalog
    # (`chat_capability_lines_en`), ikke haandskrevet. Vagten maaler derfor det
    # den skal maale — at chat benaegter shell og mutation, og at code lover
    # begge — og ikke en bestemt ordlyd der aendrer sig med kataloget.
    assert "no generic shell" in chat
    assert "file write/edit" in chat
    assert "no generic shell" in chat_ids
    assert "file write/edit" in chat_ids
    assert "native file, search, shell" in code
    assert "CODE MODE does not itself grant tools" in code_ids

    # Og den anden vej: de to scopes maa ikke laekke ind i hinanden. Uden dette
    # ville en tekst med BEGGE paastande bestaa testen ovenfor.
    assert "inspect and mutate" not in chat
    assert "no generic shell" not in code
