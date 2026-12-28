"""Five offline turns through the actual role resolver, SSE relay and cost ledger."""

import asyncio
import json
from types import SimpleNamespace

import httpx
import pytest


@pytest.mark.strikt_session_ejer
@pytest.mark.parametrize("arm", ["baseline", "behandling"])
def test_five_turns(isolated_runtime, tmp_path, monkeypatch, arm):
    from apps.api.jarvis_api import sse_v2_events as sse
    from apps.api.jarvis_api.routes import chat, chat_session_routes, chat_stream_v2
    from core.costing.ledger import record_cost
    from core.identity import workspace_context
    from core.runtime import db_core, db_users
    from core.services import central_router_adapt, run_event_log
    from core.services.visible_runs_sections import detached_run
    from scripts import ab_contextual_resolution as driver

    config = isolated_runtime.config
    db_path = db_core.DB_PATH
    assert db_path.is_relative_to(tmp_path) and config.CONFIG_DIR.is_relative_to(tmp_path)
    settings = {
        "visible_model_provider": "deepseek",
        "visible_model_name": "deepseek-flash",
        "server_authoritative_runs": True,
    }
    config.SETTINGS_FILE.write_text(json.dumps(settings), encoding="utf-8")
    db_core.set_runtime_state_value("contextual_resolution_enabled", arm == "behandling")
    uid = "synthetic-ab"
    db_users.insert_user_row(
        user_id=uid,
        email_hash="synthetic",
        email_enc=b"",
        name="Eval",
        role="owner",
        workspace="eval",
        password_hash="",
        discord_id_enc=b"",
        totp_seed_enc=b"",
        created_at="2026-12-24T21:50:16Z",
        updated_at="2026-12-24T21:50:16Z",
    )
    registry = config.CONFIG_DIR / "users.json"
    registry.write_text(
        json.dumps({"users": [{"discord_id": uid, "name": "Eval", "role": "owner", "workspace": "eval"}]}),
        encoding="utf-8",
    )
    expected = ("deepseek", "deepseek-flash")
    calls, delays, sessions = [], [], []

    def synthetic_worker(**kwargs):
        assert kwargs["force_user_id"] == uid
        effective = kwargs["eff_provider"], kwargs["eff_model"]
        selected = central_router_adapt.resolve_visible_model(
            provider_override=kwargs["provider_override"],
            model_override=kwargs["model_override"],
            default_provider="ollama",
            default_model="unused",
        )
        from core.services.contextual_resolution import contextual_resolution_enabled
        assert contextual_resolution_enabled() is (arm == "behandling")
        assert effective == selected == expected
        calls.append(selected)
        turn = len(calls)
        sid, lane = kwargs["session_id"], kwargs["lane"]
        assert sid == sessions[0] and lane in ("primary", "visible")
        wrapper, rid = f"synthetic-stream-{arm}-{turn}", f"synthetic-run-{arm}-{turn}"
        with db_core.connect() as db:
            db.execute(
                """INSERT INTO visible_runs
                (run_id,lane,provider,model,status,finished_at,user_id,session_id)
                VALUES (?,?,?,?,'completed','2026-12-24T21:51:00Z',?,?)""",
                (rid, lane, *selected, uid, sid),
            )
        record_cost(
            lane=lane,
            provider=selected[0],
            model=selected[1],
            user_id=uid,
            run_id=rid,
            input_tokens=100 + turn,
            output_tokens=turn,
        )
        run_event_log.create(wrapper, sid)
        events = [
            sse.MessageStart(wrapper, selected[1], selected[0], lane, sid),
            sse.SystemEvent("run", {"run_id": rid}),
            sse.ContentBlockStart(0, "text"),
            sse.ContentBlockDelta(0, "text_delta", "x" * turn),
            sse.ContentBlockStop(0),
            sse.MessageDelta("end_turn", input_tokens=100 + turn, output_tokens=turn),
            sse.MessageStop(),
        ]
        for event in events:
            run_event_log.append(wrapper, event.to_sse_line())
        run_event_log.mark_done(wrapper)
        return wrapper, False

    async def stream(payload):
        response = await chat_stream_v2.chat_stream_v2(chat.ChatStreamRequest(**payload))
        body = [frame.encode() if isinstance(frame, str) else frame async for frame in response.body_iterator]
        return httpx.Response(response.status_code, headers=dict(response.headers), content=b"".join(body))

    def send(request):
        payload = json.loads(request.content)
        if request.url.path == "/chat/sessions":
            response = chat_session_routes.chat_create_session(
                chat_session_routes.ChatSessionCreateRequest(**payload)
            )
            sessions.append(response["session"]["id"])
            return httpx.Response(200, json={"session": {"id": sessions[-1]}})
        assert request.url.path == "/chat/stream/v2"
        assert (payload["provider_choice"], payload["model"]) == expected
        return asyncio.run(stream(payload))

    monkeypatch.setattr(detached_run, "start_or_attach_user_run", synthetic_worker)
    monkeypatch.setattr(chat_stream_v2, "_ollama_model_tags", lambda: set())
    real_client = httpx.Client
    monkeypatch.setattr(httpx, "Client", lambda **kw: real_client(transport=httpx.MockTransport(send), **kw))
    monkeypatch.setattr(
        driver, "time", SimpleNamespace(perf_counter=driver.time.perf_counter, sleep=delays.append)
    )
    monkeypatch.delenv("JARVIS_SIMULATED_NOW_FILE", raising=False)
    out = tmp_path / "result.jsonl"
    context = workspace_context.set_context(workspace_name="eval", user_id=uid, role="owner")
    try:
        code = driver.main(
            [
                "--db",
                str(db_path),
                "--arm",
                arm,
                "--out",
                str(out),
                "--token",
                "synthetic",
                "--limit",
                "5",
                "--isolated-home",
                str(tmp_path / "home"),
            ]
        )
    finally:
        workspace_context.reset_context(context)
    rows = [json.loads(row) for row in out.read_text().splitlines()]
    assert code == 0 and len(sessions) == 1
    assert calls == [expected] * 5 and delays == [3.5] * 4
    assert [r["id"] for r in rows] == ["m01", "m02", "m03", "m04", "m05"]
    with db_core.connect() as db:
        costs = db.execute(
            """SELECT c.run_id,c.input_tokens,c.output_tokens,c.lane
            FROM costs c JOIN visible_runs r ON r.run_id=c.run_id AND c.lane=r.lane
            WHERE r.session_id=? AND r.user_id=? AND r.status='completed'
              AND c.provider=r.provider AND c.model=r.model AND c.provider=? AND c.model=?
            ORDER BY c.id""",
            (sessions[0], uid, *expected),
        ).fetchall()
    assert len(costs) == 5
    for i, row in enumerate(rows, 1):
        assert (row["visible_provider"], row["visible_model"]) == expected
        assert tuple(costs[i - 1]) == (row["run_id"], 100 + i, i, row["visible_lane"])
        assert row["contextual_resolution_enabled"] is (arm == "behandling")
        assert row["ok"] and row["arm"] == arm and row["session_id"] == sessions[0]
        assert row["chars"] == row["usage"]["output_tokens"] == i and row["usage"]["input_tokens"] == 100 + i
        assert row["visible_cost_rows"] == 1 and row["arm_visible_cost_rows"] == i
        assert row["run_id"] == f"synthetic-run-{arm}-{i}"
        assert row["stream_run_id"] == f"synthetic-stream-{arm}-{i}"
