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


def test_recheck_active_files_visibility_and_ids_with_or_without_sharing(tmp_path, monkeypatch):
    from contextlib import closing
    from datetime import datetime, timezone

    from core.services import jarvis_brain as jb, recall
    from core.services.prompt_sections import central_prompt_recall as central

    monkeypatch.setattr(jb, "_state_root", lambda: tmp_path)
    monkeypatch.setattr(jb, "_workspace_root", lambda: tmp_path)
    monkeypatch.setattr(central, "_binding", lambda session: (1, "principal", "epoch"))
    now = datetime.now(timezone.utc)
    path = tmp_path / "entry.md"

    def write(eid="a", visibility="personal", status="active"):
        entry = jb.BrainEntry(eid, "fakta", visibility, "test", "title", "body",
                              now, now, None, 1., 0, status=status)
        path.write_text(jb.render_entry_markdown(entry))

    def change(field, value):
        with closing(jb.connect_index()) as db:
            db.execute("UPDATE brain_index SET " + field + "=?", (value,))
            db.commit()

    def read():
        value = raw.brain_entries(jb, [(1., "a"), (.9, "missing"), (.8, "a")], "personal")
        assert len(value) == 3 and value[1] is None
        return value[0]

    with closing(jb.connect_index()) as db:
        db.execute("""INSERT INTO brain_index
            (id,path,kind,visibility,domain,title,created_at,updated_at,file_hash,embedding,embedding_dim,indexed_at)
            VALUES('a','entry.md','fakta','personal','test','title','t','t','h',X'00',1,'t')""")
        db.commit()

    monkeypatch.setattr(recall, "recall", lambda *a, **k: {"value": read()})
    for scoped in (False, True):
        def hit():
            return central.lookup("query", limit=3, session_id="s")["value"] if scoped else read()

        with central.assembly("query", "s", 1):
            write()
            assert hit().id == "a"
            change("visibility", "intimate")
            assert hit() is None
            change("visibility", "personal")
            change("status", "archived")
            assert hit() is None
            change("status", "active")
            for kw in (dict(eid="different"), dict(visibility="intimate"), dict(status="archived")):
                write(**kw)
                assert hit() is None
            write()
            original = jb.parse_frontmatter

            def switch_file(file):
                result = original(file)
                change("visibility", "intimate")
                return result

            with monkeypatch.context() as m:
                m.setattr(jb, "parse_frontmatter", switch_file)
                assert hit() is None
            change("visibility", "personal")
            assert hit().id == "a"
