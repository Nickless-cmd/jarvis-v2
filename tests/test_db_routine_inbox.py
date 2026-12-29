"""Isolated session wakeups, no provider, device, bridge, or service connections."""
from datetime import datetime, UTC
import json
from types import SimpleNamespace
import pytest
from tests.test_routine_visible_fence import fence_world as fence_world
from tests.test_followup_adapters_routine_fence import _FakeStreamResp


@pytest.fixture
def night(request, monkeypatch, tmp_path):
    world = request.getfixturevalue("fence_world")
    from core.runtime import runtime_json_io as io
    from core.services import routine_visible_fence as rvf, turens_vaerktoejer as tv
    from core.services import session_tool_pin as pins
    from core.services import scoped_recall_policy as config, sensory_archive as arc
    from core.services.routine_runner import _rutine_tools_payload
    from core.services.tool_execution_trace import bind_execution
    from core.tools.simple_tools import execute_tool, get_tool_definitions
    from core.tools.tool_scoping import tool_scope
    from core.services import visual_memory as vm

    monkeypatch.setattr(io, "SETTINGS_FILE", tmp_path/"runtime.json")
    owner, chat, code, ctx, service, _ = world
    config.set_recall_enabled(True)
    assert arc.count() == 0
    monkeypatch.setattr(vm, "_enabled", lambda: True)
    monkeypatch.setattr(vm, "_vision_model", lambda **kwargs: ("fixture", "fixture"))
    monkeypatch.setattr(vm, "_capture_image", lambda where: ("Zml4dHVyZQ==", where))
    monkeypatch.setattr(vm, "_billede_er_doedt", lambda img: {"doedt": False})
    analysis = []
    def describe(img, **kwargs):
        analysis.append(datetime.now(UTC))
        import time
        time.sleep(.015)
        return "Synthetic visual fixture"
    monkeypatch.setattr(vm, "_describe_image", describe)
    def mic(*, duration, backend, language, save_recording):
        assert duration == 2 and save_recording is False
        return dict(status="ok", text="Synthetic audio fixture", backend="fixture", duration_s=duration)
    monkeypatch.setattr("core.tools.mic_listen_tool.listen_and_transcribe", mic)
    def admit(*, domain="code", home_choice="NEW_DEDICATED_SESSION", tools=None, vrun="vrun-fence-1"):
        from uuid import uuid4
        from core.runtime import db_inbox_admission as adm, db_routines
        from core.services.routine_types import RoutineCreate
        from core.services import inbox_idle_waker as waker
        from core.services import routine_dispatch, routine_runner

        sid = code if domain == "code" else chat
        perm = {"tools": list(tools)} if tools is not None else {}
        t = ctx.set_session_id(sid)
        try:
            view = service.create_and_activate(RoutineCreate(
                name="Fenced routine", instruction=b"Check the room and record the time.", capability_scope=domain,
                trigger_kind="interval", trigger_config={"seconds": 600, "timezone": "Europe/Copenhagen"},
                permission_policy=perm, inbox_policy={"created": True, "succeeded": True, "failed": True},
                home_choice=home_choice, booking_key=f"bk-{uuid4().hex[:8]}",
                wake_allowed=True, origin_session_id=sid,
            ))
        finally:
            ctx.reset_context(t)
        run = db_routines.create_run(
            routine_id=view.id, idempotency_key=f"occ-{uuid4().hex[:8]}", trigger_source="schedule",
        )
        assert routine_dispatch.route_next(routine_runner.RoutineRunner()).path == "session"
        kid = adm.occurrence_key(owner["user_id"], "routine", view.id, run["run_id"])
        post = db_routines.find_inbox_post_readonly(owner["user_id"], kid)
        claimed = adm.claim_item(post)
        assert claimed["status"] == "ok"
        claim = claimed["claim"]
        received = []
        def start(message, **kwargs):
            assert kwargs["force_user_id"] == owner["user_id"]
            assert kwargs["tool_scope"] == "chat"
            home = kwargs["session_id"]
            assert kwargs["permission_session"] == home
            assert home == view.delivery_policy["booking"]["scope"]["session_id"]
            assert kwargs["required_admission"](visible_run_id=vrun, session_id=home)
            kwargs["started_callback"](visible_run_id=vrun, session_id=home)
            received.append(message)
            return True

        monkeypatch.setattr("core.services.visible_autonomous_run.start_autonomous_run", start)
        ok = waker._start_run(
            "untrusted source text", session_id=claim["session_id"], user_id=owner["user_id"],
            task_id=claim["task_id"], permission_session=claim["session_id"], origin=claim["origin"],
            max_tool_calls=claim["max_tool_calls"], max_seconds=claim["max_seconds"],
            tool_scope=claim["tool_scope"], kilde_id=kid, kildetype=claim["kildetype"],
            admission_claim=claim,
        )
        assert ok is True
        [prompt] = received
        assert prompt.startswith("[ROUTINE WAKEUP]")
        assert prompt.endswith("Check the room and record the time.")
        assert "untrusted source text" not in prompt
        return view, run["run_id"], claim["session_id"], vrun, prompt

    def admit_session(vid="visible-night"):
        view, rid, sid, vid, prompt = admit(domain="chat", vrun=vid)
        f = rvf.build_visible_routine_fence(
            routine_run_id=rid, visible_run_id=vid, session_id=sid, owner_user_id=owner["user_id"])
        assert f is not None
        data = dict(routine_id=f.routine_id, owner_user_id=f.owner_user_id, version=f.routine_version)
        io.write_runtime_merged({"chat_sensory_routine": data})
        initial = ["web_fetch", "web_search"]
        pins.pin(sid, initial)
        senses = {"look_around", "mic_listen", "record_sensory_memory", "recall_sensory_memories"}
        direct = _rutine_tools_payload(SimpleNamespace(permission_policy={}, capability_scope="chat"))
        assert senses <= {d["function"]["name"] for d in direct}
        def call(name, cid, args):
            with tool_scope("chat"), rvf.activate_visible_routine_fence(f):
                with bind_execution(cid, None, run_id=vid, session_id=sid, tool_name=name):
                    return execute_tool(name, args.copy())
        with tool_scope("chat"), rvf.activate_visible_routine_fence(f):
            tools = tv.vaerktoejer_for_session(get_tool_definitions(), session_id=sid)
        assert senses <= {d["function"]["name"] for d in tools}
        assert pins.get_pinned(sid) == initial
        return SimpleNamespace(f=f, call=call, tools=tools, senses=senses, prompt=prompt,
                               describe=analysis, next_session=admit_session, initial=initial)
    return admit_session()


def _write(stamp=None, source="natrutine"):
    record = dict(modality="mixed", source=source, content="Synthetic visual fixture / Synthetic audio fixture")
    if stamp:
        record["metadata"] = {"captured_at": stamp}
    return record


def test_timestamp_matches_camera_boundary(night):
    start = datetime.now(UTC)
    visual = night.call("look_around", "see", {"where": "stue"})
    assert visual["status"] == "ok"
    assert start <= datetime.fromisoformat(visual["captured_at"]) <= night.describe[0]


@pytest.mark.parametrize("case", ["missing", "stale", "other-run", "multiple", "camera-failure"])
def test_failed_capture_does_not_queue_an_unverified_observation(night, case, monkeypatch):
    from core.services import memory_write_queue as mq, sensory_archive as arc, visual_memory as vm
    from core.runtime import db_core

    expected = 0
    stamp = None
    if case == "camera-failure":
        monkeypatch.setattr(vm, "_capture_image", lambda where: (_ for _ in ()).throw(ValueError("no image")))
        assert night.call("look_around", "see", {"where": "stue"})["status"] == "error"
    elif case != "missing":
        seen = night.call("look_around", "see", {"where": "stue"})
        assert seen["status"] == "ok"
        expected = 1
        if case == "other-run":
            stamp = seen["captured_at"]
            night = night.next_session("other-session")
        elif case == "stale":
            stamp = "2025-04-05T19:00:00+00:00"
        elif case == "multiple":
            assert night.call("look_around", "again", {"where": "stue"})["status"] == "ok"
            expected = 2
    rejected = night.call("record_sensory_memory", "write", _write(stamp, source="night routine"))
    assert rejected["status"] == "error" and "look_around" in rejected["error"], rejected
    assert mq.process_queue()["processed"] == 0
    assert arc.count() == expected
    with db_core.connect() as conn:
        assert conn.execute("SELECT status FROM routine_tool_effects WHERE run_id=? AND call_id='write'",
                            (night.f.run_id,)).fetchone()[0] == "failed"
    print("REJECTED", case, "no queued write, no new archive entry")


@pytest.mark.parametrize("supply_time", [True, False])
def test_session_exchange(night, monkeypatch, supply_time):
    from core.services import routine_visible_fence as rvf, visible_followup_adapters as adapter
    from core.services import visible_followup as vf, memory_write_queue as mq, sensory_archive as arc
    from core.services import session_tool_pin as pins
    from core.services.visible_followup_results import med_react_nudge, to_followup_results
    from core.tools.tool_result_format import format_tool_result_for_model
    from core.tools.tool_scoping import tool_scope
    from core.runtime import db_core
    monkeypatch.setattr("core.services.ollama_model_names.resolve_model_name", lambda m: m)
    monkeypatch.setattr("core.services.ollama_usage.bogfoer_ollama_kald", lambda **kwargs: None)

    wire = []
    results = {}
    def scripted(req, timeout=90):
        assert req.full_url.endswith("/api/chat")
        body = json.loads(req.data)
        assert night.senses <= {t["function"]["name"] for t in body["tools"]}
        messages = body["messages"]
        wire.append(messages)
        def tool(name, args):
            return dict(id=name, function=dict(name=name, arguments=args))
        if len(wire) == 1:
            assert any(night.prompt in row["content"] for row in messages)
            calls = [tool("mic_listen", {"duration": 2}), tool("look_around", {"where": "stue"})]
        elif len(wire) == 2:
            stamp = results["look_around"]["captured_at"]
            assert stamp in str(messages)
            assert all(t in str(messages) for t in ("Synthetic audio fixture", "Synthetic visual fixture"))
            calls = [tool("record_sensory_memory", _write(stamp if supply_time else None))]
        elif len(wire) == 3:
            assert "queued" in str(messages)
            calls = [tool("recall_sensory_memories", {"limit": 10})]
        elif len(wire) == 4:
            assert "natrutine" in str(messages)
            calls = []
        else:
            pytest.fail("unexpected follow-up")
        response = dict(role="assistant", content="" if calls else "Arkivpost fundet.", tool_calls=calls)
        return _FakeStreamResp([json.dumps(dict(message=response, done=False)).encode(),
                                json.dumps(dict(done=True, prompt_eval_count=40, eval_count=8)).encode()])
    monkeypatch.setattr(adapter.urllib_request, "urlopen", scripted)
    history = []
    for step in range(4):
        with tool_scope("chat"), rvf.activate_visible_routine_fence(night.f):
            events = list(adapter.OllamaFollowupAdapter().stream_followup(
                model="synthetic", base_messages=[{"role": "user", "content": night.prompt}],
                exchanges=history, tool_definitions=night.tools))
        if step == 3:
            assert any(isinstance(ev, vf.FollowupDone) and ev.text == "Arkivpost fundet." for ev in events)
            break
        [calls] = [e.tool_calls for e in events if isinstance(e, vf.FollowupToolCalls)]
        rows = []
        for c in calls:
            name = c["function"]["name"]
            result = night.call(name, name, c["function"]["arguments"])
            assert result["status"] == "ok", result
            results[name] = result
            rows.append(dict(call_id=name, tool_name=name, status=result["status"], result=result,
                             result_text=format_tool_result_for_model(name, result)))
        if step == 1:
            assert mq.process_queue()["succeeded"] == 1
            assert mq.process_queue()["processed"] == 0
        prompt = med_react_nudge(to_followup_results(calls, rows[::-1], {}))
        history.append(vf.ToolExchange(text="", tool_calls=calls, results=prompt))
    assert len(wire) == 4
    assert pins.get_pinned(night.f.session_id) == night.initial
    assert results["recall_sensory_memories"]["items"] == arc.list_recent(limit=2)
    assert arc.count() == 2
    [item] = [r for r in arc.list_recent(limit=2) if r["metadata"]["source"] == "natrutine"]
    stamp = results["look_around"]["captured_at"]
    assert item["metadata"]["captured_at"] == stamp
    with db_core.connect() as conn:
        rows = conn.execute("SELECT call_id,status FROM routine_tool_effects WHERE run_id=?",
                            (night.f.run_id,)).fetchall()
        assert {r[0]:r[1] for r in rows} == {t:"succeeded" for t in night.senses}
        assert conn.execute("SELECT user_id FROM sensory_memories WHERE id=?", (item["id"],)).fetchone()[0] == night.f.owner_user_id
    print("SESSION", "model_sent_stamp", supply_time, "requests", len(wire), "senses", len(results),
          "timestamp_matches", stamp == item["metadata"]["captured_at"], "rows", arc.count())


def test_receipt_selects_exact_call_and_rejects_another_lease(night):
    from core.runtime import db_core, db_routine_inbox, db_routines
    from core.services import memory_write_queue as mq, sensory_archive as arc

    first = night.call("look_around", "first", {"where": "stue"})
    later = night.call("look_around", "later", {"where": "stue"})
    assert first["captured_at"] != later["captured_at"]
    request = _write(first["captured_at"])
    request["metadata"]["capture_event"] = "model-claim"
    write = night.call("record_sensory_memory", "write", request)
    assert write["status"] == "ok" and write["queued"]
    assert mq.process_queue()["succeeded"] == 1
    [item] = [r for r in arc.list_recent(limit=3) if r["metadata"]["source"] == "natrutine"]
    key = item["metadata"]["capture_event"]
    with db_core.connect() as conn:
        [row] = conn.execute(
            "SELECT e.payload_enc, t.call_id FROM routine_run_events e JOIN routine_tool_effects t "
            "ON e.event_id='receipt_'||t.effect_id WHERE e.run_id=? AND e.event_id=?",
            (night.f.run_id, key)).fetchall()
        assert row[1] == "first"
        assert first["captured_at"].encode() not in bytes(row[0])
    events = db_routines.read_run_events(night.f.run_id, decrypt_for=night.f.owner_user_id)
    [receipt] = [event for event in events if event["event_id"] == key]
    assert receipt["payload"] == {"tool": "look_around", "captured_at": first["captured_at"]}
    filters = dict(run_id=night.f.run_id, owner=night.f.owner_user_id,
                   generation=night.f.lease_generation, visible_run_id=night.f.visible_run_id)
    assert len(db_routine_inbox.read_fenced_camera_times(**filters)) == 2
    for changes in ({"generation": night.f.lease_generation + 1}, {"owner": "other"}, {"visible_run_id": "other"}):
        assert db_routine_inbox.read_fenced_camera_times(**{**filters, **changes}) == []


def test_receipt_failure_never_commits_tool_success(night):
    import sqlite3
    from core.runtime import db_core
    from core.services import memory_write_queue as mq

    with db_core.connect() as conn:
        conn.execute("CREATE TRIGGER reject_receipt BEFORE INSERT ON routine_run_events "
                     "WHEN NEW.kind='effect_receipt' BEGIN SELECT RAISE(FAIL,'receipt failed'); END")
        conn.commit()
    try:
        outcome = night.call("look_around", "first", {"where":"stue"})
    except sqlite3.IntegrityError as exc:
        assert "receipt failed" in str(exc)
    else:
        assert outcome["status"] == "error", outcome
    with db_core.connect() as conn:
        assert conn.execute("SELECT status FROM routine_tool_effects WHERE run_id=? AND call_id='first'",
                            (night.f.run_id,)).fetchone()[0] == "dispatching"
        assert not conn.execute("SELECT 1 FROM routine_run_events WHERE kind='effect_receipt'").fetchall()
    assert night.call("record_sensory_memory", "write", _write())["status"] == "error"
    assert mq.process_queue()["processed"] == 0


def test_audio_only_is_not_a_camera_claim(night):
    from core.services import memory_write_queue as mq, sensory_archive as arc
    heard = night.call("mic_listen", "hear", {"duration": 2})
    assert heard["status"] == "ok"
    write = night.call("record_sensory_memory", "write", {
        "source": "natrutine", "modality": "audio", "content": heard["text"]})
    assert write["status"] == "ok" and write["queued"]
    assert mq.process_queue()["succeeded"] == 1
    assert "captured_at" not in arc.list_recent(limit=1)[0]["metadata"]


@pytest.mark.parametrize("case", ["missing", "camera-failure", "stale"])
def test_failed_camera_is_not_an_observation(night, monkeypatch, case):
    from core.services import visual_memory, memory_write_queue, sensory_archive
    from core.services.visible_followup_results import to_followup_results
    from core.tools.tool_result_format import format_tool_result_for_model

    def missing(where):
        raise ValueError("synthetic capture unavailable")

    if case == "camera-failure":
        monkeypatch.setattr(visual_memory, "_capture_image", missing)
        result = night.call("look_around", "camera", {"where": "stue"})
        assert result["status"] == "error"
        assert not result.get("captured_at")
    elif case == "stale":
        assert night.call("look_around", "camera", {"where": "stue"})["status"] == "ok"

    name = "record_sensory_memory"
    result = night.call(name, "record", _write("2025-04-05T19:00:00+00:00" if case == "stale" else None))
    assert result["status"] == "error" and not result.get("queued")
    calls = [dict(id="record", function=dict(name=name))]
    rows = [dict(call_id="record", tool_name=name, status=result["status"], result=result,
                 result_text=format_tool_result_for_model(name, result))]
    [model_reply] = to_followup_results(calls, rows, {})
    assert model_reply.status == "error"
    assert "look_around" in model_reply.content and "captured_at" in model_reply.content
    assert memory_write_queue.process_queue()["processed"] == 0
    assert sensory_archive.count() == int(case == "stale")
    print("NO DATA", case, "error visible to model, no natrutine write")


@pytest.mark.parametrize("first", ["db_routine_inbox", "db_routines", "db_routine_schema"])
def test_routine_modules_can_start_independently(first, tmp_path):
    """Match the deploy probe, without relying on imports in pytest's process."""
    import os
    from pathlib import Path
    import subprocess
    import sys

    env = dict(os.environ, JARVIS_HOME=str(tmp_path), JARVIS_STATE_DIR=str(tmp_path / "state"),
               JARVIS_DB_PATH=str(tmp_path / "state" / "jarvis.db"))
    result = subprocess.run(
        [sys.executable, "-B", "-c", (
            "from importlib import import_module\n"
            "import sys\n"
            "import_module('core.runtime.' + sys.argv[1])\n"
            "from core.runtime import db_routine_inbox, db_routines\n"
            "assert db_routines.accept_inbox_run is db_routine_inbox.accept_inbox_run\n"
            "assert db_routines.settle_inbox_run is db_routine_inbox.settle_inbox_run\n"
        ), first],
        cwd=Path(__file__).resolve().parents[1], env=env, capture_output=True, text=True, timeout=20,
    )
    assert result.returncode == 0, result.stderr
