"""Transactional markers must not repair unknown schemas or hide revocations."""
import sqlite3

from core.services.prompt_sections import central_recall_versions as versions


def _db():
    db = sqlite3.connect(":memory:")
    for table in ("session_summaries", "chat_messages", "cognitive_chronicle_entries",
                  "recall_ownership_quarantine"):
        db.execute(f"CREATE TABLE {table}(id INTEGER PRIMARY KEY)")
    return db


def test_foreign_table_and_active_writer_untouched():
    db = _db()
    db.execute("INSERT INTO chat_messages VALUES (1)")
    assert not versions.install(db) and db.in_transaction
    db.rollback()
    db.execute("CREATE TABLE central_recall_revisions (other TEXT)")
    assert not versions.install(db)
    assert db.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='trigger'").fetchone()[0] == 0
    assert db.execute("PRAGMA table_info(central_recall_revisions)").fetchone()[1] == "other"
    db.close()


def test_markers_change_only_for_affected_group_on_all_writes():
    db = _db()
    assert versions.install(db)

    def generations():
        return dict(db.execute("SELECT source, generation FROM central_recall_revisions"))

    for name in ("session_summaries", "chat_messages", "recall_ownership_quarantine", "cognitive_chronicle_entries"):
        group = "chronicle" if name.startswith("cognitive") else "session_summary"
        for sql in (f"INSERT INTO {name} VALUES(1)", f"UPDATE {name} SET id=2", f"DELETE FROM {name}"):
            before = generations()
            db.execute(sql)
            db.commit()
            assert {k for k, v in generations().items() if v != before[k]} == {group}
    db.close()
