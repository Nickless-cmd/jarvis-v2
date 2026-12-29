"""Drive a fresh private routine through the real executor with no devices or live model."""

import json
from tests import test_routine_visible_fence

fence_world = test_routine_visible_fence.fence_world


def test_direct_sensory_round_trip(fence_world, monkeypatch):
    from core.runtime import db_core, db_routines
    from core.services import memory_write_queue as mq, sensory_archive as arc
    from core.services import scoped_recall_policy, visual_memory as vm
    from core.services.agentic_execution import AgenticTurn, ToolCall
    from core.services.routine_runner import RoutineRunner

    owner = fence_world[0]
    uid = owner["user_id"]
    scoped_recall_policy.set_recall_enabled(True)
    monkeypatch.setattr(vm, "_enabled", lambda: True)
    monkeypatch.setattr(vm, "_vision_model", lambda **kw: ("fixture", "fixture"))
    monkeypatch.setattr(vm, "_capture_image", lambda where: ("Zml4dHVyZQ==", where))
    monkeypatch.setattr(vm, "_billede_er_doedt", lambda img: {"doedt": False})
    monkeypatch.setattr(
        vm, "_describe_image", lambda img, **kw: "Synthetic visual fixture"
    )

    def audio(**kw):
        assert kw["duration"] == 2 and kw["save_recording"] is False
        return dict(
            status="ok", text="Synthetic audio fixture", backend="fixture", duration_s=2
        )

    monkeypatch.setattr("core.tools.mic_listen_tool.listen_and_transcribe", audio)
    routine = db_routines.create_routine(
        owner_user_id=uid,
        access_scope="user_private",
        name="Synthetic",
        instruction=b"Listen and see",
        capability_scope="chat",
        trigger_kind="manual",
        trigger_config={},
        permission_policy={},
        delivery_policy={},
        inbox_policy={},
        retention_policy={},
        failure_policy={},
    )
    run = db_routines.create_run(
        routine_id=routine["routine_id"], idempotency_key="direct"
    )
    catalog = {
        "look_around",
        "mic_listen",
        "record_sensory_memory",
        "recall_sensory_memories",
    }
    seen = []

    class Driver:
        def complete(self, req):
            seen.append(req)
            assert catalog <= {t["function"]["name"] for t in req.tools}
            if req.round_number == 1:
                return AgenticTurn(
                    tool_calls=(
                        ToolCall("hear", "mic_listen", {"duration": 2}),
                        ToolCall("see", "look_around", {"where": "stue"}),
                    )
                )
            if req.round_number == 2:
                data = str(req.prior_results)
                assert (
                    "Synthetic visual fixture" in data
                    and "Synthetic audio fixture" in data
                ), data
                assert arc.count() == 1
                stamp = json.loads(req.prior_results[-1].output)["captured_at"]
                assert stamp in data
                return AgenticTurn(
                    tool_calls=(
                        ToolCall(
                            "write",
                            "record_sensory_memory",
                            {
                                "source": "natrutine",
                                "modality": "mixed",
                                "metadata": {"captured_at": stamp},
                                "content": "Synthetic visual fixture and Synthetic audio fixture",
                            },
                        ),
                    )
                )
            if req.round_number == 3:
                assert "queued" in str(req.prior_results[-1])
                assert mq.process_queue()["succeeded"] == 1
                assert mq.process_queue()["processed"] == 0
                return AgenticTurn(
                    tool_calls=(
                        ToolCall("read", "recall_sensory_memories", {"limit": 4}),
                    )
                )
            assert req.round_number == 4 and "natrutine" in str(req.prior_results[-1])
            return AgenticTurn(text="Archive verified")

    result = RoutineRunner(driver=Driver()).run_once(
        run["run_id"], allow_user_private=True
    )
    assert result.status == "succeeded"
    assert len(seen) == 4
    rows = arc.list_recent(limit=4)
    assert len(rows) == 2
    assert len([row for row in rows if row["metadata"]["source"] == "look_around"]) == 1
    [record] = [row for row in rows if row["metadata"]["source"] == "natrutine"]
    assert (
        record["metadata"]["captured_at"]
        == json.loads(seen[1].prior_results[-1].output)["captured_at"]
    )
    with db_core.connect() as conn:
        assert (
            conn.execute(
                "SELECT user_id FROM sensory_memories WHERE id=?", (record["id"],)
            ).fetchone()[0]
            == uid
        )
        assert dict(
            conn.execute(
                "SELECT call_id,status FROM routine_tool_effects WHERE run_id=?",
                (run["run_id"],),
            ).fetchall()
        ) == {k: "succeeded" for k in ("hear", "see", "write", "read")}
    print(
        "DIRECT",
        "requests",
        len(seen),
        "catalog",
        len(seen[0].tools),
        "senses",
        len(catalog),
        "timestamp_matches",
        True,
        "rows",
        len(rows),
    )
