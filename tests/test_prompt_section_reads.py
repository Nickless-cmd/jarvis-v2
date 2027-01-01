"""Indbakkens jobkilder ved promptbygning med rigtige SQLite-planer."""
import json
import sqlite3

from core.services import background_jobs as jobs


def test_jobvaerktoejer_fletter_samme_vindue_uden_sortering(monkeypatch):
    from core.runtime import db

    conn = sqlite3.connect(":memory:")
    conn.executescript("""
        CREATE TABLE events(id INTEGER PRIMARY KEY, kind TEXT, payload_json TEXT, created_at TEXT);
        CREATE INDEX idx_events_kind_id ON events(kind,id);
    """)
    for n, (kind, key) in enumerate([("invoked", "old"), ("invoked", "a"), ("skip", "x"),
                                    ("invoked", "b"), ("completed", "a")]):
        payload = dict(tool="bash", tool_use_id=key, run_id="run", session_id="s",
                       arguments={"_runtime_tool_use_id": key})
        conn.execute("INSERT INTO events VALUES(?,?,?,?)",
                     (n, "tool."+kind, json.dumps(payload), "2027-01-01T10:00:00+00:00"))
    conn.commit()
    monkeypatch.setattr(db, "connect", lambda: conn)
    monkeypatch.setattr(jobs, "_TOOL_VINDUE", 3)
    monkeypatch.setattr(jobs, "_nu", lambda: jobs._iso_ts("2027-01-01T10:00:02+00:00"))
    queries = []
    conn.set_trace_callback(queries.append)
    result = jobs._tool_jobs()
    conn.set_trace_callback(None)
    assert len(result) == 1 and "b" in result[0]["id"]
    actual = next(q for q in queries if "FROM events" in q)
    assert [r[0] for r in conn.execute(actual)] == [4, 3, 1]
    assert not any("TEMP B-TREE" in r[3] for r in conn.execute("EXPLAIN QUERY PLAN "+actual))
    conn.close()


def test_agentoversigt_samme_raekkeorden_uden_sortering(monkeypatch):
    from core.runtime import db_agent_runtime as agents

    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    monkeypatch.setattr(agents, "connect", lambda: conn)
    agents._ensure_agent_runtime_tables(conn)
    for name in ("b", "a", "c"):
        agents.create_agent_registry_entry(agent_id=name, role="researcher", goal=name)
    conn.execute("UPDATE agent_registry SET created_at='t', updated_at='t'")
    conn.execute("UPDATE agent_registry SET updated_at='z' WHERE agent_id='c'")
    conn.commit()
    queries = []
    conn.set_trace_callback(queries.append)
    got = agents.list_agent_registry_entries(limit=2, read_only=True)
    conn.set_trace_callback(None)
    assert [r["agent_id"] for r in got] == ["c", "b"]
    q = next(q for q in queries if "SELECT * FROM agent_registry" in q)
    assert not any("TEMP B-TREE" in r[3] for r in conn.execute("EXPLAIN QUERY PLAN "+q))
    conn.close()
