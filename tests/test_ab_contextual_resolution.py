"""Offline exercise of both the A/B SSE wire and run-bound SQLite evidence."""
import json
import sqlite3

import httpx
import pytest

from scripts import ab_contextual_resolution as driver


@pytest.mark.parametrize("problem", [
    "", "zero", "same", "other_lane", "other_session", "missing_end", "zero_cost", "model",
    "recovering", "member", "prior_run", "locked",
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
        CREATE TABLE chat_sessions(session_id, locked);
        CREATE TABLE visible_runs(id INTEGER PRIMARY KEY, run_id, session_id, status, provider, model, lane);
        CREATE TABLE costs(run_id, lane, input_tokens, output_tokens, provider, model);
    """)
    requests, delays = [], []
    run_lane = "primary" if arm == "baseline" else "visible"

    def handler(request):
        assert request.headers["Authorization"] == "Bearer fixture"
        if request.url.path == "/chat/sessions":
            db.execute("INSERT INTO chat_sessions VALUES('fresh',?)", (problem == "locked",))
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
        db.execute("INSERT INTO visible_runs VALUES(NULL,?,?,?,?,'deepseek-flash',?)",
                   (rid, sid, status, provider, run_lane))
        cost_tokens = 0 if second == "zero_cost" else 12
        model = "unexpected" if second == "model" else "deepseek-flash"
        db.execute("INSERT INTO costs VALUES(?,?,?,0,?,?)", (rid, lane, cost_tokens, provider, model))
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
