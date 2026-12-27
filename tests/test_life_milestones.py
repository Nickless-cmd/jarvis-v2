"""Newest milestones must reach both prompt paths within the existing budget."""
from __future__ import annotations

import pytest


@pytest.fixture
def milestones(tmp_path, monkeypatch):
    from core.services import life_milestones as service

    path = tmp_path / "synthetic-history.md"
    monkeypatch.setattr(service, "_milestones_file", lambda: path)
    return service, path


def test_overflow_keeps_whole_recent_entries_in_order(milestones):
    service, path = milestones
    entries = [f"## Date {i}\n" + "detail " * 39 for i in range(7)]
    path.write_text("\n".join(entries), encoding="utf-8")
    result = service.get_milestones_for_prompt()
    assert result == "\n".join(entries[-4:]).strip()
    assert len(result) <= 1200


def test_long_latest_entry_keeps_its_heading_and_start(milestones):
    service, path = milestones
    path.write_text("## Old\n" + "x" * 1500 + "\n## Newest\nNew detail. " + "more " * 300,
                    encoding="utf-8")
    result = service.get_milestones_for_prompt()
    assert result.startswith("## Newest\nNew detail.")
    assert len(result) <= 1200


def test_new_entry_reaches_both_real_prompt_paths(isolated_runtime, milestones):
    service, path = milestones
    # Reproduce the measured layout using synthetic content only. The final
    # entry is larger than the entire budget, so a plain tail slice loses its title.
    offsets = [137, 428, 790, 1992, 3412, 6897, 7836]
    history = "# History"
    for i, offset in enumerate(offsets[:-1]):
        history = history.ljust(offset - 1, ".") + f"\n## Earlier {i}\n"
    history = history.ljust(offsets[-1] - 1, ".")
    path.write_text(history, encoding="utf-8")
    marker = "A NEW MILESTONE IN SYNTHETIC HISTORY"
    overhead = len("\n## YYYY-MM-DD\n\n")
    entry = (marker + "\n").ljust(9145 - len(history) - overhead, "x")
    assert service.append_milestone(entry)
    before = path.read_bytes()
    text = before.decode("utf-8")
    assert len(text) == 9145
    assert [i for i in range(len(text)) if text.startswith("## ", i)] == offsets
    section = service.get_milestones_for_prompt()
    latest_title = text[offsets[-1]:].splitlines()[0]
    assert section.startswith(latest_title + "\n" + marker) and len(section) <= 1200
    pc = isolated_runtime.prompt_contract
    kwargs = {"provider": "deepseek", "model": "deepseek-v4-flash"}
    warm = pc.build_visible_stable_prefix(**kwargs)
    live = pc.build_visible_chat_prompt_assembly(
        **kwargs, user_message="hej", session_id="milestone-fixture").text
    assert section in warm and section in live
    assert path.read_bytes() == before
