"""Only fixed durations and correlation fields leave a visible inbox read."""
import asyncio
import hashlib
import json
import logging
from types import SimpleNamespace

import pytest

from core.identity import workspace_context as wc
from core.services import frame_timing as frame
from core.services import inbox_prompt_section as formatter
from core.services.visible_runs_sections import round_prompt
from tests.inbox_admission_support import register, world  # noqa: F401


def _records(caplog):
    return [json.loads(line.split(" ", 1)[1]) for line in caplog.messages
            if line.startswith("prompt-inbox-sources ")]


@pytest.mark.asyncio
async def test_live_and_followup_timings_only_identify_the_corresponding_build(world, caplog):
    sid = world[3]
    item = register(world, world[-1]())["post"]["id"]
    run = SimpleNamespace(user_id="owner", session_id=sid, run_id="hidden-run-99", autonomous=False)
    token = wc.set_session_id(sid)
    try:
        with caplog.at_level(logging.INFO, logger="uvicorn.error"):
            initial = formatter.inbox_prompt_section()
            assert item in initial and not _records(caplog)
            with frame.assembly("initial"):
                assert formatter.inbox_prompt_section() == initial
            base = [{"role": "system", "content": "core"},
                    {"role": "system", "content": "[AWARENESS]\n" + initial},
                    {"role": "user", "content": "question"}]
            # Exercise the actual round refresh, including asyncio.to_thread.
            await round_prompt._inbox_snapshot(base, run, 2, False)
            assert await asyncio.to_thread(formatter.inbox_prompt_section) == initial
    finally:
        wc.reset_context(token)
    first, later = _records(caplog)
    assert first["phase"] == "initial" and first["build"] and not first.get("round")
    assert later["phase"] == "refresh" and later["round"] == 3 and later["before_ms"] >= 0
    assert later["run_hash"] == hashlib.sha256(run.run_id.encode()).hexdigest()[:16]
    for event in (first, later):
        assert event["wall_ms"] >= event["cpu_ms"] - 0.1 and event["process_ms"] >= 0
        assert set(event["calls"]) == {"scope", "poster", "attention", "agent_results",
            "side_opgaver", "vaekninger", "jobs", "jobs_supervisor", "jobs_scout", "jobs_tool",
            "godkendelser", "planlagte", "gentagende", "render"}
        for label, numbers in event["calls"].items():
            assert len(numbers) == 3 and all(isinstance(v, (int, float)) and v >= 0 for v in numbers)
        assert event["calls"]["jobs"][0] >= event["calls"]["jobs_tool"][0]
        for secret in (sid, item, "read this inbox", run.run_id, "question", "owner"):
            assert secret not in json.dumps(event)


def test_failed_measurement_cannot_swallow_or_retry_a_source(monkeypatch, caplog):
    from core.services import inbox_timing as timing

    def broken(*args, **kwargs):
        raise RuntimeError("no journal")
    original_error = LookupError("private")
    calls = []
    def source():
        calls.append(True)
        raise original_error
    with frame.assembly("post_tool"), caplog.at_level(logging.INFO, logger="uvicorn.error"):
        with pytest.raises(LookupError) as err, timing.capture():
            timing.read("jobs", source)
        assert err.value is original_error and calls == [True]
        assert "private" not in str(_records(caplog))
        monkeypatch.setattr(timing._log, "info", broken)
        with timing.capture():
            assert timing.read("scope", lambda: 21) == 21
        monkeypatch.setattr(timing.time, "thread_time_ns", broken)
        with timing.capture():
            assert timing.read("scope", lambda: 22) == 22
    assert timing._calls.get() is None
