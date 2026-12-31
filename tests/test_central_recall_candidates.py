"""Unknown inputs and nonstandard resolvers must retain the live path."""
from types import SimpleNamespace

from core.services.prompt_sections import central_recall_candidates as raw


def test_missing_brain_entry_does_not_shift_later_ranks():
    one, three = object(), object()
    brain = SimpleNamespace(read_entry={"a": one, "c": three}.__getitem__)
    scored = [(0.8, "a"), (0.7, "missing"), (0.6, "c")]
    assert raw.brain_entries(brain, scored, "personal") == [one, None, three]


def test_batch_never_replaces_other_tables_or_custom_resolvers(monkeypatch):
    from core.runtime import db_private_brain as db

    calls = []
    monkeypatch.setattr(raw, "reading", lambda: True)
    monkeypatch.setattr(db, "scoped_private_brain_records", lambda ids: calls.append(ids) or {})
    table = "private_brain_records"
    rows = [(0.9, table, "blocked"), (0.8, table, "b"), (0.7, table, "a")]
    allowed = {table: {"b", "a"}}
    standard = {table: db.get_private_brain_record}
    assert raw.live_records(rows, allowed, 1, {table: lambda key: {}}) is None
    assert raw.live_records(rows + [(0.5, "sensory_memories", "s")], allowed, 1, standard) is None
    assert raw.live_records(rows, {}, 1, standard) is None
    assert not calls
    assert raw.live_records(rows, allowed, 1, standard) == {}
    assert calls == [["b"]]
