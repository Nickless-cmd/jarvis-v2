"""Offline exercise of both the A/B SSE wire and run-bound SQLite evidence."""
import json
import sqlite3

import httpx
import pytest

from scripts import ab_contextual_resolution as driver


@pytest.mark.parametrize("problem", [
    "", "stale_cost", "run_owner", "cost_owner", "wrong_arm", "arm_changed", "zero", "same", "other_lane", "other_session", "missing_end", "zero_cost", "model",
    "recovering", "member", "prior_run", "locked",
    "missing_file", "malformed", "bad_id", "bad_role", "bad_workspace", "empty_name",
    "duplicate", "sql_member", "sql_missing", "external_id", "deleted",
])
@pytest.mark.parametrize("arm", ["baseline", "behandling"])
def test_ab_arm(tmp_path, monkeypatch, capsys, problem, arm):
    corpus = tmp_path / "synthetic.json"
    corpus.write_text(json.dumps({"messages": [
        {"id": i, "text": f"test {i}"} for i in range(7)
    ]}))
    monkeypatch.setattr(driver, "CORPUS", corpus)
    monkeypatch.delenv("JARVIS_SIMULATED_NOW_FILE", raising=False)
    db_path = tmp_path / "jarvis.db"
    out = tmp_path / "arm.jsonl"
    db = sqlite3.connect(db_path)
    db.executescript("""
        CREATE TABLE chat_sessions(session_id, locked, owner_user_id);
        CREATE TABLE users(user_id, role, workspace, discord_id_enc, deleted_at);
        INSERT INTO users VALUES('eval','owner','ab',x'',NULL);
        CREATE TABLE visible_runs(id INTEGER PRIMARY KEY, run_id, session_id, status, provider, model, lane, user_id);
        CREATE TABLE runtime_state_kv(key, value_json);
        CREATE TABLE costs(id INTEGER PRIMARY KEY, run_id, lane, input_tokens, output_tokens, provider, model, user_id);
    """)
    enabled = (arm == "behandling") != (problem == "wrong_arm")
    db.execute("INSERT INTO runtime_state_kv VALUES('contextual_resolution_enabled',?)", (json.dumps(enabled),))
    registry = tmp_path / "home" / ".jarvis-v2" / "config" / "users.json"
    registry.parent.mkdir(parents=True)
    identity = {"discord_id": "eval", "role": "owner", "workspace": "ab", "name": "Eval"}
    invalid = {
        "bad_id": {"discord_id": "other"}, "bad_role": {"role": "member"},
        "bad_workspace": {"workspace": "unrelated"}, "empty_name": {"name": ""},
    }
    sql_changes = {
        "sql_member": "UPDATE users SET role='member'",
        "sql_missing": "DELETE FROM users",
        "external_id": "UPDATE users SET discord_id_enc=x'01'",
        "deleted": "UPDATE users SET deleted_at='2026-01-01'",
    }
    if problem in sql_changes:
        db.execute(sql_changes[problem])
    payload = {"users": [identity | invalid.get(problem, {})] * (2 if problem == "duplicate" else 1)}
    if problem != "missing_file":
        registry.write_text("{" if problem == "malformed" else json.dumps(payload))
    requests, delays = [], []
    run_lane = "primary" if arm == "baseline" else "visible"

    if problem == "stale_cost":
        db.execute("INSERT INTO costs VALUES(NULL,'inner-2',?,12,0,'deepseek','deepseek-flash','eval')", (run_lane,))
    db.commit()

    def handler(request):
        assert request.headers["Authorization"] == "Bearer fixture"
        if request.url.path == "/chat/sessions":
            db.execute("INSERT INTO chat_sessions VALUES('fresh',?,'eval')", (problem == "locked",))
            db.commit()
            return httpx.Response(200, json={"session": {"id": "fresh"}})
        assert request.url.path == "/chat/stream/v2"
        assert json.loads(request.content)["session_id"] == "fresh"
        requests.append(request)
        turn = len(requests)
        rid = f"inner-{turn}"
        wrapper = f"wrapper-{turn}"
        second = problem if turn == 2 else ""
        provider = "ollama" if second == "member" else "deepseek"
        sid = "unrelated" if second == "other_session" else "fresh"
        status = "recovering" if second == "recovering" else "completed"
        lane = "cheap" if second == "other_lane" else run_lane
        db.execute("INSERT INTO visible_runs VALUES(NULL,?,?,?,?,'deepseek-flash',?,?)",
                   (rid, sid, status, provider, run_lane, "other" if second == "run_owner" else "eval"))
        if second == "arm_changed":
            db.execute("UPDATE runtime_state_kv SET value_json=?", (json.dumps(not enabled),))
        cost_tokens = 0 if second == "zero_cost" else 12
        model = "unexpected" if second == "model" else "deepseek-flash"
        if second != "stale_cost":
            db.execute("INSERT INTO costs VALUES(NULL,?,?,?,0,?,?,?)",
                       (rid, lane, cost_tokens, provider, model, "other" if second == "cost_owner" else "eval"))
        db.commit()
        chars = {"same": 1, "zero": 71}.get(second, turn)
        events = [
            ("message_start", {"message": {"id": wrapper}}),
            ("system_event", {"kind": "run", "payload": {
                "run_id": "inner-1" if second == "prior_run" else rid}}),
            ("content_block_delta", {"delta": {"text": "x" * chars}}),
            ("message_delta", {"usage": {"input_tokens": 0, "output_tokens": 0 if second == "zero" else 3}}),
        ]
        if second != "missing_end":
            events.append(("message_stop", {}))
        return httpx.Response(200, headers={"X-Run-Id": wrapper},
                              text="".join(f"event: {e}\ndata: {json.dumps(d)}\n\n" for e, d in events))

    real_client = httpx.Client
    monkeypatch.setattr(httpx, "Client", lambda **kw: real_client(transport=httpx.MockTransport(handler), **kw))
    monkeypatch.setattr(driver.time, "sleep", delays.append)
    args = ["--arm", arm, "--limit", "5", "--db", str(db_path), "--out", str(out), "--token", "fixture"]
    if arm == "behandling":
        args += ["--delay-seconds", "4.25"]
    try:
        if problem in invalid or problem in sql_changes or problem in {"missing_file", "malformed", "duplicate"}:
            out.write_text("previous evidence")
            before = registry.read_bytes() if registry.exists() else None
            with pytest.raises(SystemExit, match="A/B identity"):
                driver.main(args)
            assert not requests and not delays
            assert out.read_text() == "previous evidence"
            assert (registry.read_bytes() if registry.exists() else None) == before
            return
        if problem == "wrong_arm":
            out.write_text("previous evidence")
            with pytest.raises(SystemExit, match="A/B arm"):
                driver.main(args)
            assert not requests and not delays
            assert out.read_text() == "previous evidence"
            return
        if problem == "locked":
            with pytest.raises(SystemExit, match="locked"):
                driver.main(args)
            assert not requests
            return
        exit_code = driver.main(args)
    finally:
        db.close()
    records = [json.loads(line) for line in out.read_text().splitlines()]
    assert len(records) == len(requests)
    if problem:
        assert exit_code == 1 and len(records) == 2
        assert records[0]["ok"] and not records[1]["ok"]
        assert records[1]["error"] and "aborted" in capsys.readouterr().err
        assert records[1]["arm_visible_cost_rows"] == 1
        if problem == "arm_changed":
            assert "A/B arm" in records[1]["error"]
        if problem == "member":
            assert records[1]["visible_provider"] == "ollama"
            assert records[1]["error"] == "unexpected provider/model in visible_runs"
        if problem == "zero":
            assert records[1]["chars"] == 71
            assert records[1]["error"] == "zero or missing input/output tokens"
        if problem == "same":
            assert records[1]["error"] == "same response length as previous turn"
    else:
        assert exit_code == 0 and len(records) == 5
        assert all(r["ok"] and r["visible_cost_rows"] == 1 for r in records)
        assert records[-1]["arm_visible_cost_rows"] == 5
        assert records[-1]["run_id"] == "inner-5"
        assert records[-1]["stream_run_id"] == "wrapper-5"
        assert all(r["arm"] == arm and r["usage"]["output_tokens"] > 0 for r in records)
        assert [r["arm_visible_cost_rows"] for r in records] == [1, 2, 3, 4, 5]
        assert delays == [3.5 if arm == "baseline" else 4.25] * 4


@pytest.mark.parametrize(("problem", "error"), [
    ("relative", "must be absolute"),
    ("registry", "must not overwrite"),
    ("live_alias", "production user registry"),
])
def test_ab_registry_path_guards(monkeypatch, tmp_path, capsys, problem, error):
    from scripts import run_isolated_api

    fake_live = tmp_path / "synthetic-live" / ".jarvis-v2"
    monkeypatch.setattr(run_isolated_api, "production_db_path", lambda: fake_live / "state" / "jarvis.db")
    monkeypatch.setattr(httpx, "Client", lambda **kw: pytest.fail("unexpected HTTP client"))
    db = tmp_path / "isolated.db"
    db.touch()
    home = tmp_path / "home"
    registry = home / ".jarvis-v2" / "config" / "users.json"
    registry.parent.mkdir(parents=True)
    if problem == "live_alias":
        fake_live.mkdir(parents=True)
        registry.symlink_to(fake_live / "synthetic.json")
    registry.write_text("{}")
    with pytest.raises(SystemExit) as exc:
        driver.main(["--db", str(db), "--arm", "baseline", "--limit", "5", "--token", "fixture",
                     "--isolated-home", "relative" if problem == "relative" else str(home),
                     "--out", str(registry if problem == "registry" else tmp_path / "out.jsonl")])
    assert exc.value.code == 2 and error in capsys.readouterr().err
    assert registry.read_text() == "{}"
